"""Offline checks for the fork's room features over the control channel (forkroom.py, F7_ONLINE.md §9 item 6): the pipe
client's {"ctl"} / {"ctlfail"} lines, and two rooms wired back to back (A's send_ctl delivers to B's on_ctl through a
queue and a thread, as the game would) exchanging setups and a list transfer with roomshare. No network, no game.
  py -3 -I tools/modloader/test_forkroom.py"""
import base64
import json
import os
import queue
import shutil
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from modloader import forkonline as F  # noqa: E402
from modloader import forkroom as R  # noqa: E402
from modloader import roomshare  # noqa: E402

FAILS = []
PA, PB = "a" * 16, "b" * 16


def check(c, what, extra=""):
    print(("ok   " if c else "FAIL ") + what + ("" if c else "  [%s]" % (extra,)))
    if not c:
        FAILS.append(what)


def wait(cond, secs=10):
    end = time.time() + secs
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


class FakeWin:
    def __init__(self):
        self.written = []

    def write(self, h, data):
        self.written.append(json.loads(data))

    def close(self, h):
        pass


def pipe_ctl():
    win = FakeWin()
    c = F.PipeClient(1, "id", lambda: True, win=win)
    got, fails = [], []
    c.on_ctl = lambda peer, data: got.append((peer, data))
    c.on_ctlfail = fails.append
    c.handle({"ctl": PA.upper() + ":" + base64.b64encode(b"\x55hello").decode()})
    check(got == [(PA, b"\x55hello")], "ctl line -> on_ctl(peer lower-cased, bytes)", got)
    for bad in ({"ctl": "nocolon"}, {"ctl": "zz:AAAA"}, {"ctl": PA + ":!!!"}, {"ctl": PA + ":"}, {"ctl": 5}, {"ctl": None}, 7, "x"):
        c.handle(bad)
    check(len(got) == 1, "bad ctl lines are ignored, nothing raised", got)
    c.handle({"ctlfail": PB})
    c.handle({"ctlfail": "all"})
    c.handle({"ctlfail": "nonsense"})
    check(fails == [PB, "all"], "ctlfail -> on_ctlfail(to)", fails)
    c.on_ctl = lambda *a: 1 / 0
    c.handle({"ctl": PA + ":" + base64.b64encode(b"x").decode(), "notice": "still read"})
    check([n["text"] for n in c.view()["notices"]] == ["still read"], "a failing callback never stops the line's other parts")
    check(not c.send_ctl(PB, b"x"), "send_ctl: false while the link is down")
    c.h, c.connected = 1, True
    check(c.send_ctl(PB, b"\x55abc") and win.written[-1] == {"ctl": PB + ":" + base64.b64encode(b"\x55abc").decode()},
          "send_ctl: {\"ctl\": \"<to>:<base64>\"}", win.written)
    check(c.send_ctl("all", b"x") and win.written[-1]["ctl"].startswith("all:"), "send_ctl: all")
    n = len(win.written)
    check(not c.send_ctl("short", b"x") and not c.send_ctl(PB, b"") and not c.send_ctl(PB, b"x" * (256 * 1024 + 1)) and
          not c.send_ctl(PB, "text") and len(win.written) == n, "send_ctl: bad address, empty, over 256 KB, not bytes: false")
    check(c.send_ctl(PB, b"x" * (256 * 1024)), "send_ctl: 256 KB goes")


class BlockingWin:
    """A pipe whose write waits until the (stand-in) game has read: nothing is written until `release` is set."""
    def __init__(self):
        self.release, self.in_write, self.written = threading.Event(), threading.Event(), []

    def write(self, h, data):
        self.in_write.set()
        self.release.wait(10)
        self.written.append(data)

    def close(self, h):
        pass


def no_stall():
    win = BlockingWin()
    c = F.PipeClient(1, "id", lambda: True, win=win)
    c.h, c.connected = 1, True
    got = []
    c.on_ctl = lambda peer, data: got.append(data)
    c._ctlq = None
    t = threading.Thread(target=lambda: c.send_ctl(PB, b"x" * 200000), daemon=True)
    t.start()
    check(win.in_write.wait(5), "a big write is in progress (the game isn't reading yet)")
    done = []
    r = threading.Thread(target=lambda: (c.handle({"online": {"state": "in"}, "ctl": PA + ":" + base64.b64encode(b"\x55a").decode()}),
                                          c.view(), done.append(1)), daemon=True)
    r.start()
    check(wait(lambda: done, 3) and got == [b"\x55a"] and c.view()["online"] == {"state": "in"},
          "the reader handles lines and view() works while a write is blocked (no shared lock)")
    win.release.set()
    t.join(5)
    check(len(win.written) == 1, "the blocked write finishes once the game reads")
    # with start(): ctl callbacks run on a worker thread, never the reader's (a callback may send)
    c2 = F.PipeClient(2, "id", lambda: False, win=FakeWin())
    c2._ctlq = __import__("queue").Queue()
    threading.Thread(target=c2._ctl_worker, daemon=True).start()
    ids = []
    c2.on_ctl = lambda peer, data: ids.append(threading.current_thread().name)
    c2.handle({"ctl": PA + ":" + base64.b64encode(b"x").decode()})
    check(wait(lambda: ids) and ids[0] != threading.current_thread().name, "queued ctl callbacks run off the caller's thread")
    c2.stop()


class Link:
    """One direction: A's send_ctl(to, data) -> B's on_ctl(A's peer, data) from a thread, in order."""
    def __init__(self, peer_from):
        self.q, self.peer, self.dst, self.drop = queue.Queue(), peer_from, None, False
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        while True:
            data = self.q.get()
            if data is not None and self.dst is not None and not self.drop:
                self.dst.on_ctl(self.peer, data)


class FakeClient:
    def __init__(self, me, other, host_peer, link_out):
        self.me, self.other, self.host_peer, self.link, self.sent = me, other, host_peer, link_out, []
        self.on_ctl = self.on_ctlfail = None
        self.mode = "ip-host"

    def view(self):
        ms = [{"name": "Me", "peer": self.me, "self": True, "host": self.me == self.host_peer, "link": ""},
              {"name": "Them", "peer": self.other, "host": self.other == self.host_peer, "link": "relay"}]
        return {"ended": False, "online": {"state": "in", "mode": self.mode, "members": ms}}

    def send_ctl(self, to, data):
        self.sent.append((to, data[:1]))
        if to in ("all", self.other):
            self.link.q.put(bytes(data))
            return True
        return False


def summary(chapters=((1, "h1", "One"),), mods=()):
    return {"c": [list(c) for c in chapters], "m": [list(m) for m in mods], "ch": []}


def room_pair(tmp, host_is_a=True):
    la, lb = Link(PA), Link(PB)
    ca = FakeClient(PA, PB, PA if host_is_a else PB, la)
    cb = FakeClient(PB, PA, PA if host_is_a else PB, lb)

    def game(name, setup):
        d = os.path.join(tmp, name)
        os.makedirs(d, exist_ok=True)
        checked, exported = [], []

        def export(with_files):
            path = os.path.join(d, "export_%d_%s.hodlist" % (len(exported), "files" if with_files else "list"))
            with open(path, "wb") as f:
                f.write(os.urandom(300 * 1024) if with_files else b"LIST" * 1000)
            exported.append(with_files)
            return path

        def check_list(token):
            checked.append(token)
            return {"same": False, "complete": False, "missing": 1, "titles": ["Two"], "host_code": "x", "cant": [], "rows": []}
        g = {"setup": lambda: setup, "export_list": export, "check_list": check_list, "share_dir": lambda: os.path.join(d, "in")}
        return g, exported, checked
    ga, ea, cha = game("a", ("codeA-1111", summary()))
    gb, eb, chb = game("b", ("codeB-2222", summary([(1, "h1", "One"), (2, "h2", "Two")])))
    ra, rb = R.ForkRoom(ca, ga, print), R.ForkRoom(cb, gb, print)
    la.dst, lb.dst = rb, ra
    ca.on_ctl, ca.on_ctlfail, cb.on_ctl, cb.on_ctlfail = ra.on_ctl, ra.on_ctlfail, rb.on_ctl, rb.on_ctlfail
    return ra, rb, ca, cb, (ea, eb, cha, chb)


def lost_offer():
    """The host offers its list before the player's Mod Loader has ticked once (it takes no file yet): the offer is lost.
    The player asks for the list at its first tick; the host then sends it anew at once, not after its 30 s wait for the
    lost one's answer."""
    tmp = tempfile.mkdtemp(prefix="forkroom_test_")
    try:
        ra, rb, ca, cb, _ = room_pair(tmp)
        t = [time.monotonic()]

        def host_tick():
            t[0] += 1.0
            ra.tick(t[0])
        host_tick()
        check(wait(lambda: ra.my_setup), "lost offer: the host reads its setup")
        host_tick()
        check(wait(lambda: ra.my_list), "lost offer: the host made its list")
        host_tick()
        out = bytes([roomshare.KIND])
        check(wait(lambda: sum(s[1] == out for s in ca.sent) == 2 and ca.link.q.empty()) and rb.share is None,   # (offer, chunk)
              "lost offer: the list went out before the player's first tick")
        t0 = time.monotonic()
        while rb.host_list is None and time.monotonic() - t0 < 20:
            rb.tick(t[0])
            host_tick()
            time.sleep(0.1)
        check(rb.host_list is not None, "lost offer: the player asked and the list came at once", time.monotonic() - t0)
        ra.stop()
        rb.stop()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def rooms():
    tmp = tempfile.mkdtemp(prefix="forkroom_test_")
    try:
        ra, rb, ca, cb, (ea, eb, cha, chb) = room_pair(tmp)
        t = [time.monotonic()]

        def step():
            t[0] += 1.0
            ra.tick(t[0])
            rb.tick(t[0])
        step()   # (reads the setups in threads)
        check(wait(lambda: ra.my_setup and rb.my_setup), "each room reads its own setup")
        step()
        check(wait(lambda: PB in ra.setups and PA in rb.setups), "setups are exchanged", (ra.setups, rb.setups))
        check(ca.sent[0] == ("all", b"\x55") and ca.sent.count(("all", b"\x55")) == 1, "a change goes to 'all' once", ca.sent)
        n = len(ca.sent)
        step()
        step()
        check(len(ca.sent) == n or all(s[1] != b"\x55" for s in ca.sent[n:]), "no change: no resend", ca.sent[n:])
        sa, sb = ra.state(), rb.state()
        mb = sb["members"][PA]
        check(mb["known"] and not mb["same"] and mb["host"] and any("they don't have" in d or "you don't have" in d
                                                                       for d in mb["differences"]),
              "B sees how A's setup differs (the host)", mb)
        ma = sa["members"][PB]
        check(any("chapter 2" in d for d in ma["differences"]), "A sees B's extra chapter", ma)
        # the same set code, but another copy of a level (its uuid): said, though the set code can't tell
        keep, mine = rb.setups[PA], rb.my_setup
        both = dict(mine[1], id=[[c[0], "a" * 12] for c in mine[1]["c"]])
        rb.my_setup = (mine[0], both)
        for u, same in (("a" * 12, True), ("b" * 12, False)):
            rb.setups[PA] = dict(keep, set=mine[0], summary=dict(both, id=[[c[0], u] for c in mine[1]["c"]]))
            row = rb.state()["members"][PA]
            check(row["same"] is same and len(row["differences"]) == (not same), "the same setup, level uuid %s...: same is %s" % (u[:2], same), row)
        rb.setups[PA], rb.my_setup = keep, mine
        check(sa["host"] and not sb["host"], "host flag from the online state")
        # the host's list reaches the player by LIST, checked with check_list
        check(wait(lambda: ea == [False] and ra.my_list), "the host made its list (once)", ea)
        end = time.monotonic() + 10
        while rb.host_list is None and time.monotonic() < end:   # (both tick on, as their loops do each second)
            step()
            wait(lambda: rb.share.progress(roomshare.LIST) is None, 0.1)
            time.sleep(0.05)
        check(rb.host_list is not None, "the host's list arrived at the player", rb.host_list)
        for _ in range(3):
            step()
            if rb.state()["list"] and rb.state()["list"]["report"]:
                break
            time.sleep(0.2)
        check(wait(lambda: rb.state()["list"] and rb.state()["list"]["report"] is not None), "the player checked the host's list",
              rb.state()["list"])
        check(len(chb) == 1 and os.path.isfile(os.path.join(tmp, "b", "in", rb.host_list["token"] + ".hodlist")),
              "the list is a file in the player's share dir (Import flow token)")
        check(ra.offered.get(PB) == "codeA-1111", "offered once per list code", ra.offered)
        loops = len(ea)
        step()
        step()
        check(len(ea) == loops and len(cha) == 0, "no second export for the same code")
        # downloads are off: fetch is refused; the host's switch is re-sent with 'U'
        try:
            rb.fetch()
            check(False, "fetch refused while the host has not allowed it")
        except RuntimeError as e:
            check("allowed" in str(e), "fetch refused while the host has not allowed it", e)
        try:
            rb.set_share(True)
            check(False, "only the host can switch")
        except RuntimeError:
            check(True, "only the host can switch")
        ra.set_share(True)
        before = ca.sent.count(("all", b"\x55"))
        step()
        check(ca.sent.count(("all", b"\x55")) == before + 1, "the switch re-sends 'U' to all")
        check(wait(lambda: rb.state()["share_on"]), "the player sees the host allows downloads")
        rb.fetch()
        check(rb.state()["asked"], "fetch: asked", rb.state())
        for _ in range(50):
            step()
            if rb.host_files or wait(lambda: rb.host_files, 0.2):
                break
        check(rb.host_files is not None and ea == [False, True], "the BUNDLE came after the host packed it", (rb.host_files, ea))
        f = os.path.join(tmp, "b", "in", str(rb.host_files) + ".hodlist")
        check(os.path.isfile(f) and os.path.getsize(f) == 300 * 1024, "the files list is whole in the share dir")
        check(not rb.state()["asked"] and rb.state()["files"] == rb.host_files, "state: files token, no longer asking")
        # a ctlfail makes the next tick send to that member again
        before = len(ca.sent)
        ra.on_ctlfail(PB)
        step()
        check(len(ca.sent) == before, "a failed member is not retried at once (backoff)")
        ra.failed.clear()
        step()
        check(len(ca.sent) > before and (PB, b"\x55") in ca.sent[before:], "...and after the backoff it is sent again", ca.sent[before:])
        # bad data never raises
        rb.on_ctl(PA, b"\x55{not json")
        rb.on_ctl(PA, b"\x55" + b"x" * 100000)
        rb.on_ctl("short", b"\x55")
        rb.on_ctl(PA, b"")
        rb.on_ctl(PA, b"\x53\x01")
        rb.on_ctl(PA, bytes([R.KIND]) + json.dumps({"set": "x", "setup": {"c": "no", "m": []}, "share": True}).encode())
        check(rb.setups[PA]["set"] == "codeA-1111", "bad 'U' messages change nothing")
        ra.stop()
        rb.stop()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def no_files_by_code():
    """A room with a room code goes over Cloudflare: only the setups go, which name what somebody lacks. The sender refuses a file, also to
    a player whose tools don't keep to it; and a player takes none from a host whose tools don't."""
    tmp = tempfile.mkdtemp(prefix="forkroom_code_")
    try:
        ra, rb, ca, cb, (ea, _eb, _cha, _chb) = room_pair(tmp, host_is_a=False)   # (B, who has a chapter more, is the host)
        t = [time.monotonic()]

        def on(sec, until=lambda: False):
            end = time.monotonic() + sec
            while not until() and time.monotonic() < end:
                t[0] += 1.0
                ra.tick(t[0])
                rb.tick(t[0])
                time.sleep(0.05)
        on(10, lambda: ra.share and rb.share)   # (first in another kind of room: both have their way for files)
        old_a, old_b = ra.share, rb.share
        ca.mode, cb.mode, rb.share_on = "code-join", "code-host", True
        n = len(cb.sent)
        on(2.0)
        row = ra.state()["members"][PB]
        check(any(d == "you don't have chapter 2 (Two)" for d in row["differences"]), "what is missing is named", row)
        check(not rb.share_on and ra.state()["no_files"] and rb.state()["no_files"] and ra.state()["list"] is None, "the switch goes off, both pages are told, no list")
        check(all(k != bytes([roomshare.KIND]) for _to, k in cb.sent[n:]) and ra.share is None, "nothing of a list or a file is sent", cb.sent[n:])
        for what, fn in (("the host's switch", lambda: rb.set_share(True)), ("the player's asking", ra.fetch)):
            try:
                fn()
                check(False, what + " is refused")
            except RuntimeError as e:
                check("room code" in str(e), what + " is refused, with the reason", e)
        # tools that don't keep to it: the asking goes unheard, the sender's own part refuses before it reads the file
        n = len(cb.sent)
        rb.on_ctl(PA, roomshare._msg(roomshare.ASK, roomshare._ASK.pack(roomshare.BUNDLE)))
        on(0.5)
        check(True not in _eb and all(k != bytes([roomshare.KIND]) for _to, k in cb.sent[n:]), "asked all the same: nothing packed or sent")
        check(old_b.offer(PA, roomshare.BUNDLE, os.path.join(tmp, "not there")) is False, "the sender's own part offers no file there")
        old_a.set_source(PB)
        old_a.want(roomshare.BUNDLE)
        old_a.handle(PB, roomshare._msg(roomshare.OFFER, roomshare._OFFER.pack(7, roomshare.BUNDLE, 10, b"x" * 32)))
        check(old_a.progress(roomshare.BUNDLE) is None, "and a player's takes none")
        ra.stop()
        rb.stop()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def no_space():
    """Files that don't fit on this player's disk: turned down before a byte of them comes, the sender told, the player too."""
    tmp = tempfile.mkdtemp(prefix="forkroom_test_")
    real = roomshare.shutil.disk_usage
    try:
        ra, rb, ca, cb, _ = room_pair(tmp)
        kept = []
        rb.game["take_files"] = lambda path: kept.append(os.path.getsize(path))
        t = [time.monotonic()]

        def until(cond, secs=15):
            end = time.time() + secs
            while time.time() < end and not cond():
                t[0] += 1.0
                ra.tick(t[0])
                rb.tick(t[0])
                time.sleep(0.05)
            return cond()
        until(lambda: rb.host_list)
        ra.set_share(True)
        until(lambda: rb.state()["share_on"])
        roomshare.shutil.disk_usage = lambda path: real(path)._replace(free=roomshare.SPARE)
        rb.fetch()
        check(until(lambda: "1 MB more" in rb.state()["msg"]), "no space: the player reads how much is missing", rb.state()["msg"])
        check(until(lambda: not ra.share.outgoing, 5) and not rb.share.incoming and rb.host_files is None, "no space: the host stops at once, nothing came")
        check(not rb.state()["asked"], "no space: the player can ask again")
        roomshare.shutil.disk_usage = real
        ra._asked_at.clear()   # (its half minute between two asks)
        rb.fetch()
        check(until(lambda: rb.host_files) and kept == [300 * 1024], "with space they come, and are handed over (take_files)", kept)
        ra.stop()
        rb.stop()
    finally:
        roomshare.shutil.disk_usage = real
        shutil.rmtree(tmp, ignore_errors=True)


def late_host():
    tmp = tempfile.mkdtemp(prefix="forkroom_test_")
    try:
        ra, rb, ca, cb, (ea, eb, cha, chb) = room_pair(tmp, host_is_a=False)
        t = time.monotonic()
        ra.tick(t)
        check(wait(lambda: ra.my_setup), "late host: setup read")
        check(ea == [] and ra.my_list is None, "late host: not host, no list made")
        ca.host_peer = PA   # (the host flag arrives later: this player is the host now)
        ra.tick(t + 1)
        check(wait(lambda: ra.my_list is not None), "late host: the list is made at the next tick, not after SETUP_EVERY", ea)
        ra.stop()
        rb.stop()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def late_loader():
    """The joiner's Mod Loader links to its game after the host sent its setup: the game dropped that message and the host
    was never told (the online kit's FR1, 2026-12-19). The setup still arrives, and nothing is sent for ever."""
    def setups_of(c):
        return sum(1 for _to, kind in c.sent if kind == b"\x55")

    for old in (False, True):   # (old: the joiner's Mod Loader is from before "ask")
        what = "late loader%s: " % (" (older version)" if old else "")
        tmp = tempfile.mkdtemp(prefix="forkroom_test_")
        try:
            ra, rb, ca, cb, _ = room_pair(tmp)
            if old:
                send = cb.send_ctl

                def send_old(to, data, send=send):
                    if data[:1] == b"\x55":
                        v = json.loads(data[1:].decode())
                        v.pop("ask", None)
                        data = b"\x55" + json.dumps(v).encode()
                    return send(to, data)
                cb.send_ctl = send_old
            t = [time.monotonic()]
            ca.link.drop = True   # (B's game has no Mod Loader yet)

            def step(*rooms_):
                t[0] += 1.0
                for r in rooms_:
                    r.tick(t[0])
                time.sleep(0.05)   # (the links deliver from their threads)
            step(ra)
            check(wait(lambda: ra.my_setup), what + "the host reads its setup")
            step(ra)
            check(wait(lambda: ca.link.q.empty()) and setups_of(ca) == 1 and not rb.setups, what + "the host's setup is lost")
            time.sleep(0.1)
            ca.link.drop = False
            step(ra, rb)
            check(wait(lambda: rb.my_setup), what + "the joiner reads its setup")
            for _ in range(4):
                step(ra, rb)
            check(wait(lambda: PA in rb.setups) and rb.state()["members"][PA]["known"],
                  what + "the joiner knows the host's setup", rb.state()["members"])
            check(PB in ra.setups, what + "the host knows the joiner's setup")
            n = setups_of(ca), setups_of(cb)
            for _ in range(5):
                step(ra, rb)
            check((setups_of(ca), setups_of(cb)) == n and max(n) <= 3, what + "then nobody sends again", n)
            if not old:   # the joiner's Mod Loader is restarted in the same game: its new room knows nothing
                rb2 = R.ForkRoom(cb, rb.game, print)
                ca.link.dst = rb2
                for _ in range(2):
                    step(ra, rb2)
                    wait(lambda: rb2.my_setup)
                for _ in range(4):
                    step(ra, rb2)
                check(wait(lambda: PA in rb2.setups), what + "a restarted Mod Loader gets the host's setup too")
                n = setups_of(ca)
                for _ in range(3):
                    step(ra, rb2)
                check(setups_of(ca) == n, what + "...and that ends too")
                rb2.stop()
            ra.stop()
            rb.stop()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


def forkonline_state():
    store = {}
    made = []

    class C(FakeClient):
        def __init__(self, n, lid, alive):
            super().__init__(PA, PB, PA, Link(PA))
            made.append(self)

        def start(self):
            return self

        def stop(self):
            pass

        def send(self, o):
            return True

    fo = F.ForkOnline(lambda n, d: store.get(n, d), lambda n, o: store.__setitem__(n, o), client_factory=C,
                      game={"setup": lambda: ("code", summary())})
    fo.started(1, {"mode": "ip-host"}, "id", lambda: True)
    g = fo.games[1]
    check(g["room"] is not None and made[0].on_ctl == g["room"].on_ctl, "a started online game gets a room wired to its client")
    st = fo.state()["games"]["1"]
    check(st["room"]["host"] is True and st["room"]["members"][PB]["name"] == "Them", "state() carries the room", st["room"])
    fo.started(2, {"mode": "off"}, "id2", lambda: True)
    check(fo.games[2]["room"] is None and fo.state()["games"]["2"]["room"] is None, "an offline start has no room")
    fo.set_share(1, True)
    check(g["room"].share_on, "ForkOnline.set_share reaches the room")
    try:
        fo.fetch(1)
        check(False, "fetch on the host is refused")
    except RuntimeError as e:
        check("host" in str(e), "fetch on the host is refused", e)
    g["room"].stop()


def real_pipe():
    """A real named pipe: the stand-in game writes a 300 KB line (it waits until the client reads), then does not read for
    2 s, while the client writes 1 MB. The client's reader must still get the line (overlapped I/O: a pending write
    doesn't block reads), and the game then gets the whole 1 MB line."""
    import ctypes
    import uuid
    from ctypes import wintypes as w
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateNamedPipeW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.DWORD, w.DWORD, w.DWORD, w.DWORD, ctypes.c_void_p]
    k.CreateNamedPipeW.restype = w.HANDLE
    k.ConnectNamedPipe.argtypes = [w.HANDLE, ctypes.c_void_p]
    k.ReadFile.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD), ctypes.c_void_p]
    k.WriteFile.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD), ctypes.c_void_p]
    k.CloseHandle.argtypes = [w.HANDLE]
    name = r"\\.\pipe\hodfork-test-%s" % uuid.uuid4().hex[:8]
    h = k.CreateNamedPipeW(name, 0x3 | 0x00080000, 0x8, 1, 65536, 65536, 0, None)
    res = {"got": 0, "hello": b""}

    def server():
        k.ConnectNamedPipe(h, None)
        buf = b""
        while not buf.endswith(b"\n"):
            b, n = ctypes.create_string_buffer(1), w.DWORD(0)
            k.ReadFile(h, b, 1, ctypes.byref(n), None)
            buf += b.raw[:1]
        res["hello"] = buf
        line = (json.dumps({"online": {"pad": "x" * 300000}}) + "\n").encode()
        done = 0
        while done < len(line):   # (blocks until the client reads)
            n = w.DWORD(0)
            k.WriteFile(h, line[done:], len(line) - done, ctypes.byref(n), None)
            done += n.value
        time.sleep(2)
        total = 0
        while total < 1000000:
            b, n = ctypes.create_string_buffer(65536), w.DWORD(0)
            if not k.ReadFile(h, b, 65536, ctypes.byref(n), None) or not n.value:
                break
            total += n.value
        res["got"] = total
        k.CloseHandle(h)
    threading.Thread(target=server, daemon=True).start()
    alive = [True]
    c = F.PipeClient(9, "realid", lambda: alive[0], name=name).start()
    check(wait(lambda: c.view()["connected"]), "real pipe: connected")
    t0 = time.time()
    ok = []
    threading.Thread(target=lambda: ok.append(c.send({"big": "x" * 1000000})), daemon=True).start()
    check(wait(lambda: len(c.view()["online"].get("pad", "")) == 300000, 8) and time.time() - t0 < 1.9,
          "real pipe: the reader gets the game's line while a 1 MB write waits for the game to read", time.time() - t0)
    check(wait(lambda: ok == [True], 15) and wait(lambda: res["got"] >= 1000000, 10),
          "real pipe: the 1 MB write completes once the game reads", (ok, res["got"]))
    alive[0] = False
    c.stop()


def main():
    pipe_ctl()
    no_stall()
    real_pipe()
    lost_offer()
    rooms()
    no_files_by_code()
    no_space()
    late_host()
    late_loader()
    forkonline_state()
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
