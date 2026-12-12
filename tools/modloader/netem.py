"""Fake network conditions for the Steam tunnel's bridge, for tests only (docs/research/ONLINE_SYNC_AND_DESYNC.md
section 6). Off unless HOD_TUNNEL_NETEM names a profile file; never on by default, with real Steam or without.

The bridge hands every datagram it would send (to another player over the transport, or to another copy of the game
on this PC) to Netem.submit with its link (source slot, target slot), and Netem sends it later, or twice, or never,
the way a real connection would. Steam's own delivery is modelled, so the Mod Loader's "Steadier connection" switch
(the transport's `gentle`: UnreliableNoNagle instead of UnreliableNoDelay, steamapi.py) matters here as it does there:

  reliable (lobby port, control channel)  never lost, never doubled, in order on its link: a "lost" one is resent
                                          after resend_ms, and every later one on the link waits behind it
  unreliable (the game port)              lost with `loss`, doubled with `dup`, held back by `reorder_ms` with
                                          `reorder` (so a later one passes it), and jittered on its own
  an outage (the link is down)            reliable ones wait until it is up; unreliable ones are dropped, unless the
                                          sender is gentle (Steadier connection on): then they wait too, up to
                                          gentle_hold_ms, as Steam's send queue keeps a NoNagle message

The profile file (JSON), reread whenever it changes (a test switches conditions without restarting anything):

  {"seed": 1,
   "default": {"delay_ms": 50, "jitter_ms": 30, "loss": 0.05, "dup": 0.0, "reorder": 0.0, "reorder_ms": 40,
               "resend_ms": 0, "outage_at_s": 10, "outage_s": 2, "gentle_hold_ms": 2000},
   "links": {"1>2": {...}, "2>1": {...}}}

delay_ms is one way (a round trip is twice it). resend_ms 0 means 2 x delay_ms + 20. outage_at_s counts from when the
file was (re)read; outage_s 0 means none. A link's own entry replaces the default for that link, key by key. A bad
file is ignored (conditions off) and logged once per change.
"""
import heapq
import json
import os
import random
import time

ENV = "HOD_TUNNEL_NETEM"
KEYS = {"delay_ms": (0, 5000), "jitter_ms": (0, 5000), "loss": (0.0, 1.0), "dup": (0.0, 1.0), "reorder": (0.0, 1.0),
        "reorder_ms": (0, 5000), "resend_ms": (0, 10000), "outage_at_s": (0, 86400), "outage_s": (0, 3600),
        "gentle_hold_ms": (0, 60000)}
DEFAULTS = {"delay_ms": 0, "jitter_ms": 0, "loss": 0.0, "dup": 0.0, "reorder": 0.0, "reorder_ms": 40, "resend_ms": 0,
            "outage_at_s": 0, "outage_s": 0, "gentle_hold_ms": 2000}
MAX_QUEUE = 20000   # (datagrams waiting at once: past this the newest unreliable ones are dropped, as a full buffer)


class ProfileError(ValueError):
    pass


def parse_profile(obj):
    """A profile's JSON value -> {"seed": int, "default": {key: value}, "links": {(s, t): {key: value}}}."""
    if not isinstance(obj, dict):
        raise ProfileError("the profile is not a JSON object")

    def cond(v, what, base):
        if not isinstance(v, dict):
            raise ProfileError("%s is not an object" % what)
        out = dict(base)
        for k, x in v.items():
            if k not in KEYS:
                raise ProfileError("%s: unknown key %r" % (what, k))
            lo, hi = KEYS[k]
            if isinstance(x, bool) or not isinstance(x, (int, float)) or not lo <= x <= hi:
                raise ProfileError("%s: %s must be a number from %s to %s" % (what, k, lo, hi))
            out[k] = x
        return out

    seed = obj.get("seed", 1)
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ProfileError("seed must be a whole number")
    default = cond(obj.get("default", {}), "default", DEFAULTS)
    links = {}
    for key, v in (obj.get("links") or {}).items():
        try:
            s, t = (int(x) for x in str(key).split(">"))
        except ValueError:
            raise ProfileError("link %r is not \"source>target\" (slots)" % key) from None
        links[(s, t)] = cond(v, "link %s" % key, default)
    return {"seed": seed, "default": default, "links": links}


class Netem:
    """Delays, drops, doubles and reorders the bridge's datagrams per link. One thread at a time: submit() and
    run_due() are never called at once (the bridge holds a lock around both). `clock` returns seconds (monotonic)."""

    def __init__(self, path, log=None, clock=time.monotonic):
        self.path, self.log, self.clock = path, log or (lambda m: None), clock
        self.profile = None
        self.loaded_at = 0.0
        self._sig = None
        self._checked = float("-inf")
        self.rng = random.Random(1)
        self.queue = []   # (due time, sequence, link, action)
        self.seq = 0
        self.last_reliable = {}   # link -> the due time of its last reliable datagram (they stay in order)
        self.stats = {"sent": 0, "lost": 0, "doubled": 0, "reordered": 0, "resent": 0, "outage_dropped": 0,
                      "outage_held": 0, "overflow": 0}
        self.reload()

    # -- the profile
    def reload(self, force=False):
        """Reread the file when it changed (checked at most every 0.25 s). Returns whether a profile is in force."""
        now = self.clock()
        if not force and now - self._checked < 0.25:
            return self.profile is not None
        self._checked = now
        try:
            st = os.stat(self.path)
            sig = (st.st_mtime_ns, st.st_size)
        except OSError:
            sig = None
        if sig == self._sig and not force:
            return self.profile is not None
        self._sig = sig
        if sig is None:
            self.profile = None
            self.log("netem: off (%s is not there)" % self.path)
            return False
        try:
            with open(self.path, encoding="utf-8") as f:
                self.profile = parse_profile(json.load(f))
        except (OSError, ValueError) as e:
            self.profile = None
            self.log("netem: off (%s: %s)" % (self.path, e))
            return False
        self.rng = random.Random(self.profile["seed"])
        self.loaded_at = now
        self.last_reliable = {}
        d = self.profile["default"]
        self.log("netem: on (%s): default %s; %d link(s) of their own" % (
            self.path, ", ".join("%s=%s" % (k, d[k]) for k in sorted(d)), len(self.profile["links"])))
        return True

    def conditions(self, link):
        p = self.profile
        return p["links"].get(link, p["default"]) if p else None

    def down(self, c, now):
        """Whether the link (its conditions c) is in its outage now; and when the outage ends."""
        if not c or not c["outage_s"]:
            return False, 0.0
        start = self.loaded_at + c["outage_at_s"]
        end = start + c["outage_s"]
        return start <= now < end, end

    # -- datagrams
    def submit(self, link, reliable, gentle, action):
        """Send `action()` (the real send) later as the conditions of `link` say. Without a profile: at once."""
        self.reload()
        c = self.conditions(link)
        if c is None:
            action()
            return
        now = self.clock()
        if len(self.queue) >= MAX_QUEUE and not reliable:
            self.stats["overflow"] += 1
            return
        is_down, up_at = self.down(c, now)
        at = now
        if is_down:
            if reliable:
                at = up_at
                self.stats["outage_held"] += 1
            elif gentle and (up_at - now) * 1000.0 <= c["gentle_hold_ms"]:
                at = up_at
                self.stats["outage_held"] += 1
            else:
                self.stats["outage_dropped"] += 1
                return
        delay = c["delay_ms"] + (self.rng.uniform(-c["jitter_ms"], c["jitter_ms"]) if c["jitter_ms"] else 0.0)
        at += max(0.0, delay) / 1000.0
        if reliable:
            if c["loss"] and self.rng.random() < c["loss"]:   # (resent: arrives a resend later)
                at += (c["resend_ms"] or 2 * c["delay_ms"] + 20) / 1000.0
                self.stats["resent"] += 1
            at = max(at, self.last_reliable.get(link, 0.0))   # (in order behind the link's earlier reliable ones)
            self.last_reliable[link] = at
            self._push(at, link, action)
            return
        if c["loss"] and self.rng.random() < c["loss"]:
            self.stats["lost"] += 1
            return
        if c["reorder"] and self.rng.random() < c["reorder"]:
            at += c["reorder_ms"] / 1000.0
            self.stats["reordered"] += 1
        self._push(at, link, action)
        if c["dup"] and self.rng.random() < c["dup"]:
            self.stats["doubled"] += 1
            self._push(at + self.rng.uniform(0, max(c["jitter_ms"], 1)) / 1000.0, link, action)

    def _push(self, at, link, action):
        self.seq += 1
        heapq.heappush(self.queue, (at, self.seq, link, action))

    def run_due(self):
        """Send every datagram whose time has come. Returns how many."""
        now = self.clock()
        n = 0
        while self.queue and self.queue[0][0] <= now:
            _at, _s, _link, action = heapq.heappop(self.queue)
            try:
                action()
            except OSError:
                pass
            n += 1
        self.stats["sent"] += n
        return n

    def waiting(self):
        return len(self.queue)


def from_env(log=None, env=None):
    """A Netem when HOD_TUNNEL_NETEM names a file (even one not written yet: it turns on once it is), else None."""
    path = (env if env is not None else os.environ).get(ENV, "").strip()
    if not path:
        return None
    (log or (lambda m: None))("netem: TEST CONDITIONS ARE ACTIVE (%s=%s): this bridge delays and drops packets on "
                              "purpose" % (ENV, path))
    return Netem(path, log=log)


# ---------------------------------------------------------------- a Steam room on this PC alone (tests only)
FAKE_ENV = "HOD_FAKE_STEAM"


class LocalSteam:
    """A stand-in for steamapi.Steam with one member (this PC): rooms are made at once and nobody else is in them.
    With the Mod Loader's Start Instance 2-6 ("Add a local guest") every copy of the game gets its own slot in the
    room and the bridge carries copy-to-copy traffic on this PC (STEAM_TUNNEL_SPEC.md section 8), so a test can run 2-6
    copies over the tunnel (and HOD_TUNNEL_NETEM) with no Steam and no room server. On only with HOD_FAKE_STEAM=1."""

    ME = 76561190000000001
    _next = 109775240000000001

    def __init__(self, name="Local player"):
        self.name = name
        self.lobbies = {}
        self.events = []
        self.gentle = False

    def poll(self):
        out, self.events = self.events, []
        return out

    def create_lobby(self, n):
        lid = LocalSteam._next
        LocalSteam._next += 1
        self.lobbies[lid] = {"data": {}, "mdata": {}}
        self.events.append({"kind": "entered", "ok": True, "lobby": lid})
        self.events.append({"kind": "created", "ok": True, "lobby": lid})

    def join_lobby(self, lid):
        self.events.append({"kind": "entered", "ok": False, "lobby": lid, "why": "a test room on this PC: host only"})

    def leave_lobby(self, lid):
        self.lobbies.pop(lid, None)

    def members(self, lid):
        return [self.ME] if lid in self.lobbies else []

    def owner(self, lid):
        return self.ME if lid in self.lobbies else 0

    def get_lobby_data(self, lid, k):
        return self.lobbies.get(lid, {}).get("data", {}).get(k, "")

    def set_lobby_data(self, lid, k, v):
        if lid not in self.lobbies:
            return False
        self.lobbies[lid]["data"][k] = str(v)
        return True

    def delete_lobby_data(self, lid, k):
        self.lobbies.get(lid, {}).get("data", {}).pop(k, None)
        return True

    def lobby_data(self, lid):
        return dict(self.lobbies.get(lid, {}).get("data", {}))

    def get_member_data(self, lid, member, k):
        return self.lobbies.get(lid, {}).get("mdata", {}).get((member, k), "")

    def set_member_data(self, lid, k, v):
        if lid in self.lobbies:
            self.lobbies[lid]["mdata"][(self.ME, k)] = str(v)

    def my_id(self):
        return self.ME

    def persona(self, sid):
        return self.name if sid == self.ME else ""

    def allow_peers(self, ids):
        pass

    channels = True

    def send(self, peer, data, reliable, channel=0):
        return False   # (nobody else is in the room)

    def receive(self, limit=64, channel=0):
        return []

    def ping(self, peer):
        return 0

    def shutdown(self):
        pass


def fake_steam_on(env=None):
    return (env if env is not None else os.environ).get(FAKE_ENV, "") == "1"
