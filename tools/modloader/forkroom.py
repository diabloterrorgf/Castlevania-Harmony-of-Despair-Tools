"""The fork's room features over the game's control channel (F7.5, docs/research/F7_ONLINE.md §9 item 6).

The game owns the network and carries bytes between the Mod Loaders (pipe lines {"ctl": "<peer>:<base64>"}, vnet app
channel 3); players see each other's setups and get the host's mod list and its files that way, per running game:
  - 'U' (0x55) + JSON {"set", "setup", "share", "ask"}: this player's set code and summary, and (host only) whether
    downloads are allowed. Sent to "all" on a change and to each newly seen member. Information only: nothing refuses a
    joiner. The game drops a message when no Mod Loader is linked to it yet, and the sender never hears of it: "ask" says
    "I don't have yours", and whoever reads it sends its own again.
  - roomshare.Share (0x53 'S' messages) moves the host's mod list (LIST) to every member, and (host allows it) the list
    with its files (BUNDLE) to a player who asks. Received files go through the Mod Loader's own Import list; what
    they match takes effect at the next start of the game (this one already runs).
The words about setups are in roomsetup.py, the files' way in roomshare.py; only the glue to the pipe is here."""
import json
import os
import re
import threading
import time

from modloader import roomsetup, roomshare

KIND = 0x55                    # "U": the first byte of a setup message
MAX_U = 2 * roomsetup.SETUP_MAX + 512
PEER_RE = re.compile(r"^[0-9a-f]{16}$")
FAIL_BACKOFF = 30.0            # s before a member whose message failed (no route) is tried again
SETUP_EVERY = roomsetup.SETUP_EVERY
LIST_CHECK_EVERY = roomsetup.LIST_CHECK_EVERY
ASKED = "asked the host for the files (it packs them first)..."
ASK_COOLDOWN = roomsetup.ASK_COOLDOWN


def pack_setup(code, summary, share, ask=False):
    return bytes([KIND]) + json.dumps({"set": code, "setup": summary, "share": bool(share), "ask": bool(ask)},
                                      separators=(",", ":")).encode("utf-8")


def read_setup(data):
    """A member's 'U' message -> {"set", "summary", "share", "ask"}, or None (their bytes are not trusted).
    ask: the sender has no setup of this player (None: a Mod Loader from before "ask")."""
    try:
        if not data or data[0] != KIND or len(data) > MAX_U:
            return None
        v = json.loads(data[1:].decode("utf-8"))
        code = v["set"]
        if not isinstance(code, str) or len(code) > 64:
            return None
        summary = roomsetup.read_summary(json.dumps(v["setup"]))
        if summary is None:
            return None
        return {"set": code, "summary": summary, "share": v.get("share") is True,
                "ask": v["ask"] is True if "ask" in v else None}
    except Exception:  # noqa: BLE001  (anything malformed)
        return None
NO_FILES = "chapters and game mods are not sent in a room with a room code: get them in a Steam room, or as a file from the host"


class ForkRoom:
    """One running fork game's room. client: the PipeClient (view(), send_ctl(to, data)); game: the callables
    {setup, export_list, check_list, share_dir} (modloader.ROOM_GAME), and take_files(path) where the host's files are to stay after
    the room (phone_room.py). start() runs tick once a second in a thread; tests call
    tick(now) themselves."""

    def __init__(self, client, game, log=None):
        self.client, self.game = client, game
        self.log = log or (lambda m: None)
        self.lock = threading.RLock()
        self.share = None
        self.share_on = False        # (host: the "let players download" switch, this game only)
        self.my_setup = None         # (set code, summary)
        self.setups = {}             # peer -> {"set", "summary", "share"} received
        self.sent_to, self.sent_ver = set(), None   # (peers that got the current 'U')
        self.failed = {}             # peer -> when its message last failed
        self.offered = {}            # (host) peer -> the set code of the list sent
        self.my_list = None          # (host) (set code, path)
        self._bundle = None          # (host) (set code, path)
        self._bundle_lock = threading.Lock()
        self.host_list, self.host_files, self.msg = None, None, ""   # (player)
        self._checked_at = self._list_asked_at = self._setup_at = float("-inf")
        self._asked_at = {}
        self._setup_thread = None
        self._list_thread = None
        self._list_lock = threading.Lock()
        self._events, self._ev_lock = [], threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self._host_peer = None
        self._names = {}

    # -- plumbing
    def start(self):
        self._thread = threading.Thread(target=self._loop, name="fork-room", daemon=True)
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        if self.share is not None:
            self.share.close()

    def _loop(self):
        while not self._stop.wait(1.0):
            try:
                if self.client.view().get("ended"):
                    self.stop()
                    return
                self.tick(time.monotonic())
            except Exception as e:  # noqa: BLE001  (one bad tick never ends the room)
                self.log("fork room: %s" % e)

    def _send(self, to, data):
        try:
            return bool(self.client.send_ctl(to, data))
        except Exception:  # noqa: BLE001
            return False

    def _no_files(self):
        """A room with a room code: the game's data goes over Cloudflare there, and chapters and mods never do (user, 2026-12-26;
        OPENHOD_ROOM_CODE_INTERFACE.md section 7). The setups go, and name what somebody lacks; no list and no file does. This side
        neither asks for one nor sends any, whatever the other's says."""
        return str((self.client.view().get("online") or {}).get("mode") or "").startswith("code-")

    def _members(self):
        """(me, host, others): peers of this game's members, from its online state (lower-case 16 hex digits)."""
        ms = (self.client.view().get("online") or {}).get("members") or []
        me = host = None
        others, names = [], {}
        for m in ms:
            if not isinstance(m, dict):
                continue
            p = str(m.get("peer") or "").lower()
            if m.get("self"):
                me = p or "self"
            elif PEER_RE.match(p):
                others.append(p)
                names[p] = str(m.get("name") or "")
            if m.get("host") and PEER_RE.match(p):
                host = p
        self._names = names
        return me, host, others

    def _ensure_share(self):
        if self.share is None and "share_dir" in self.game:
            q = lambda fn: (lambda *a: self._queue(fn, a))   # noqa: E731  (callbacks come on the pipe thread)
            self.share = roomshare.Share(self._send, self.game["share_dir"](), q(self._got_file),
                                         lambda *a: self._queue(self._asked, a + (time.monotonic(),)),
                                         q(self._refused), self.log)
            self.share.on_full = q(self._full)
            self.share.no_files = self._no_files
        return self.share

    def _queue(self, fn, args):
        with self._ev_lock:
            if len(self._events) < 64:
                self._events.append((fn, args))

    # -- control messages in and out
    def on_ctl(self, peer, data):
        """A control message from a member (the pipe's thread). Never raises."""
        try:
            peer = str(peer).lower()
            if not data or not PEER_RE.match(peer):
                return
            if data[0] == KIND:
                s = read_setup(data)
                if s is not None:   # (kept even from a peer the game's state doesn't list yet: it may be just joining)
                    s["at"] = time.monotonic()
                    ask = s.pop("ask")
                    with self.lock:
                        if ask or (ask is None and peer not in self.setups):   # (mine never got there: the next tick
                            self.sent_to.discard(peer)                         #  sends it again)
                            self.failed.pop(peer, None)
                        if peer in self.setups or len(self.setups) < 32:
                            self.setups[peer] = s
            elif data[0] == roomshare.KIND:
                share = self.share
                if share is not None:
                    share.handle(peer, data)
        except Exception as e:  # noqa: BLE001
            self.log("fork room: a message could not be read: %s" % e)

    def on_ctlfail(self, to):
        """The game could not deliver to `to` (not a member, no route for 30 s, outbox full): try again later."""
        with self.lock:
            if to == "all":
                self.sent_to.clear()
                self.failed.update({p: time.monotonic() for p in self._names})
            else:
                to = str(to).lower()
                self.sent_to.discard(to)
                self.failed[to] = time.monotonic()
                self.offered.pop(to, None)
        self.log("a message to %s did not get through" % (self._names.get(str(to).lower()) or to))

    # -- this player's setup
    def recheck(self):
        self._setup_at = float("-inf")

    def _look_setup(self, now):
        if "setup" not in self.game or now - self._setup_at < SETUP_EVERY or \
                (self._setup_thread and self._setup_thread.is_alive()):
            return
        self._setup_at = now

        def run():
            try:
                got = self.game["setup"]()
            except Exception as e:  # noqa: BLE001
                self.log("could not read the setup for the room: %s" % e)
                return
            with self.lock:
                self.my_setup = got
                if self.host_list:   # (this player's setup changed: check the host's list again)
                    self.host_list["report"] = None
            self._make_list(got[0])

        self._setup_thread = threading.Thread(target=run, name="fork-room-setup", daemon=True)
        self._setup_thread.start()

    def _make_list(self, code):
        """(host) the list the players match, made again when the setup changed (one at a time, once per code)."""
        if "export_list" not in self.game or not self._is_host():
            return
        with self._list_lock:
            if (self.my_list or ("",))[0] == code and os.path.isfile(self.my_list[1]):
                return
            try:
                path = self.game["export_list"](False)
            except Exception as e:  # noqa: BLE001
                self.log("could not make the room's list: %s" % e)
                return
            with self.lock:
                self.my_list = (code, path)

    def _need_list(self, i_host):
        """A host with a setup but no list for its code (it became host after the setup was read, or the file is gone):
        make it now, in a thread, one at a time."""
        ms = self.my_setup
        if not i_host or ms is None or "export_list" not in self.game or \
                (self._list_thread and self._list_thread.is_alive()):
            return
        if (self.my_list or ("",))[0] == ms[0] and os.path.isfile(self.my_list[1]):
            return
        self._list_thread = threading.Thread(target=self._make_list, args=(ms[0],), name="fork-room-list", daemon=True)
        self._list_thread.start()

    def _is_host(self):
        ms = (self.client.view().get("online") or {}).get("members") or []
        return any(isinstance(m, dict) and m.get("self") and m.get("host") for m in ms)

    # -- the tick
    def tick(self, now):
        me, host, others = self._members()
        if me is None:
            return
        i_host = self._is_host()
        if self._no_files():
            self.share_on = False
        with self.lock:
            for p in [p for p in self.sent_to | set(self.offered) if p not in others]:   # (left: a rejoin is new)
                self.sent_to.discard(p)
                self.offered.pop(p, None)
            for p in [p for p, v in self.setups.items() if p not in others and now - v["at"] > 60.0]:
                del self.setups[p]
            self.failed = {p: t for p, t in self.failed.items() if p in others and now - t < FAIL_BACKOFF}
        self._look_setup(now)
        self._need_list(i_host)
        self._send_setups(others, now)
        if self._no_files():
            if self.share is not None:   # ("Restart now" can take a game from another kind of room into this one)
                self.share.close()
                self.share = None
            self.offered, self.host_list, self.host_files, self.msg = {}, None, None, ""
            return
        share = self._ensure_share()
        if share is None:
            return
        self._host_peer = None if i_host else host
        if share.accept_from != self._host_peer:   # (a new host: what came from the old one is stale)
            self.host_list, self.host_files, self.msg = None, None, ""
        share.set_source(self._host_peer)
        share.tick()
        self._events_run()
        if self.msg == ASKED and not share.expecting(roomshare.BUNDLE) and share.progress(roomshare.BUNDLE) is None:
            self.msg = "the host's files stopped coming: ask for them again"
        if not i_host:
            self.offered = {}
            self.share_on = False   # (not the host: a switch set as host does not come back if it is again)
            self._check_round()
            if host is not None and self.host_list is None and share.progress(roomshare.LIST) is None and \
                    now - self._list_asked_at > 15.0:
                self._list_asked_at = now   # (no list yet: an offer may have come before we knew the host; ask)
                share.ask(host, roomshare.LIST)
            return
        if self.my_list and os.path.isfile(self.my_list[1]):
            for m in others:
                if m not in self.failed and self.offered.get(m) != self.my_list[0] and \
                        share.offer(m, roomshare.LIST, self.my_list[1]) is not False:
                    self.offered[m] = self.my_list[0]

    def _send_setups(self, others, now):
        if self.my_setup is None:
            return
        ver = (self.my_setup[0], self.share_on if self._is_host() else False, self.my_setup[1].get("id"))
        with self.lock:
            def msg(to):   # (asks for the setups this player doesn't have; a member that has no Mod Loader never answers)
                return pack_setup(self.my_setup[0], self.my_setup[1], ver[1], any(p not in self.setups for p in to))
            if ver != self.sent_ver and others:   # (changed: everyone gets it, in one message to "all")
                self.sent_ver = ver
                if self._send("all", msg(others)):
                    self.sent_to = set(others)
                else:
                    self.sent_to.clear()
                return
            new = [p for p in others if p not in self.sent_to and p not in self.failed]
            for p in new:
                if self._send(p, msg([p])):
                    self.sent_to.add(p)

    # -- matching the host 
    def _events_run(self):
        with self._ev_lock:
            evs, self._events = self._events, []
        for fn, args in evs:
            fn(*args)

    def _got_file(self, peer, purpose, token, path):
        with self.lock:
            if purpose == roomshare.LIST:
                self.host_list = {"token": token, "report": None}
                return
            self.host_files, self.msg = token, ""
        if "take_files" in self.game:   # (they outlive this room: the share removes its own when it closes)
            try:
                self.game["take_files"](path)
            except OSError as e:
                self.log("could not keep the host's files: %s" % e)
                self.host_files, self.msg = None, "the host's files could not be kept: ask for them again"

    def _full(self, purpose, short):
        self.msg = roomshare.no_space(short)

    def _refused(self, peer, purpose, why):
        if self.share is not None and peer == self.share.accept_from:
            self.share.unwant(purpose)
            self.msg = "the host said no: " + why

    def _check_round(self):
        hl = self.host_list
        if not hl or hl["report"] is not None or hl.get("checking") or "check_list" not in self.game:
            return
        now = time.monotonic()
        if now - self._checked_at < LIST_CHECK_EVERY:
            return
        self._checked_at, hl["checking"] = now, True
        threading.Thread(target=self._check_host_list, args=(hl["token"],), name="fork-room-check", daemon=True).start()

    def _check_host_list(self, token):
        try:
            report = self.game["check_list"](token)
        except Exception as e:  # noqa: BLE001
            report = {"error": str(e)}
        with self.lock:
            if self.host_list and self.host_list["token"] == token:
                self.host_list["report"] = report
                self.host_list["checking"] = False

    def _asked(self, peer, purpose, at):
        """A member asks the host for its list, or its list with files (at: when the message came)."""
        if not self._is_host() or peer not in self._names or self.share is None:
            return
        share, now = self.share, time.monotonic()
        if purpose != roomshare.LIST and share.sending(peer, purpose):
            share.refuse(peer, purpose, "it is still on its way from the host: ask again once that ends")
            return
        if purpose == roomshare.LIST:
            if now - self._asked_at.get((peer, purpose), float("-inf")) >= LIST_CHECK_EVERY:
                self._asked_at[(peer, purpose)] = now
                share.stop_sending(peer, purpose, at)   # (they ask only with none on its way: an older offer still waiting
                if not share.sending(peer, purpose, at):   # for its answer came before they took files. The tick offers
                    self.offered.pop(peer, None)           # it anew; one made after they asked is the answer already)
            return
        if not self.share_on:
            share.refuse(peer, purpose, "the host hasn't allowed downloads")
            return
        if now - self._asked_at.get((peer, purpose), float("-inf")) < ASK_COOLDOWN:
            share.refuse(peer, purpose, "asked again too soon: try again in half a minute")
            return
        self._asked_at[(peer, purpose)] = now
        threading.Thread(target=self._serve_bundle, args=(peer,), name="fork-room-serve", daemon=True).start()

    def _serve_bundle(self, peer):
        with self._bundle_lock:   # (one export at a time; the same setup is exported once)
            code = (self.my_setup or ("",))[0]
            if not self._bundle or self._bundle[0] != code or not os.path.isfile(self._bundle[1]):
                try:
                    self._bundle = (code, self.game["export_list"](True))
                except Exception as e:  # noqa: BLE001
                    self.log("could not make the list with files: %s" % e)
                    self.share.refuse(peer, roomshare.BUNDLE, "the host's files could not be packed (%s)" % e)
                    return
            path = self._bundle[1]
        if not self.share_on or peer not in self._names:
            self.share.refuse(peer, roomshare.BUNDLE, "the host stopped downloads")
            return
        self.log("sending my chapters and game mods to %s" % (self._names.get(peer) or "a player"))
        self.share.offer(peer, roomshare.BUNDLE, path)

    def set_share(self, on):
        """The host's "let players download my chapters and game mods" switch (this game only)."""
        if not self._is_host():
            raise RuntimeError("only the host can allow downloads")
        if on and self._no_files():
            raise RuntimeError(NO_FILES)
        self.share_on = bool(on)   # (re-sent to everyone in the next tick: the players ask only when it says yes)

    def fetch(self):
        """A player asks the host for the list with its files (only when the host's last 'U' allows it)."""
        me, host, _ = self._members()
        if me is None or host is None:
            raise RuntimeError("the game isn't in an online game with a host yet")
        if self._is_host():
            raise RuntimeError("you are the host")
        if self._no_files():
            raise RuntimeError(NO_FILES)
        if not (self.setups.get(host) or {}).get("share"):
            raise RuntimeError("the host hasn't allowed downloads")
        share = self._ensure_share()
        if share is None:
            raise RuntimeError("no folder for received files")
        share.set_source(host)
        if share.expecting(roomshare.BUNDLE) or share.progress(roomshare.BUNDLE):
            return   # (asked already: on its way)
        share.want(roomshare.BUNDLE)
        share.ask(host, roomshare.BUNDLE)
        self.host_files, self.msg = None, ASKED

    # -- for the page
    def state(self):
        me, host, others = self._members()
        i_host = self._is_host()
        share = self.share
        mine = self.my_setup
        with self.lock:
            setups = dict(self.setups)
            hl = self.host_list
            out = {"host": i_host, "no_files": self._no_files(), "ready": mine is not None, "set": mine[0][:9] if mine else "",
                   "share_on": self.share_on if i_host else bool((setups.get(host) or {}).get("share")),
                   "asked": bool(share and share.expecting(roomshare.BUNDLE)),
                   "list": None if not hl else {"token": hl["token"], "report": hl["report"]},
                   "files": self.host_files,
                   "progress": list(p) if share and (p := share.progress(roomshare.BUNDLE)) else None,
                   "list_progress": list(p) if share and (p := share.progress(roomshare.LIST)) else None,
                   "msg": self.msg, "members": {}}
        for p in others:
            s = setups.get(p)
            row = {"name": self._names.get(p) or "a player", "host": p == host, "known": s is not None,
                   "same": False, "differences": [], "chars": []}
            if s is not None and mine is not None:
                row["set"] = s["set"][:9]
                copies = roomsetup.identity_lines(mine[1], s["summary"])   # (what the set code can't tell)
                same = s["set"] == mine[0]
                row["same"] = same and not copies
                if not row["same"]:
                    row["differences"] = ([] if same else roomsetup.setup_diff(mine[1], s["summary"]) or [
                        "the same chapters and game mods, but not in the same order"]) + copies
                row["chars"] = roomsetup.char_lines(mine[1], s["summary"])
            out["members"][p] = row
        return out
