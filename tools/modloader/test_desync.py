"""Desync check (desync.py) without the game or Steam: the fingerprint read from a fake guest memory, the message
format, the compare rules over time, and the bridge's control channel on a fake transport.

  .venv/Scripts/python.exe -I tools/modloader/test_desync.py
"""
import os
import struct
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from modloader import desync as ds  # noqa: E402
from modloader import steamtunnel as st  # noqa: E402

FAILS = []


def check(what, ok):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


class FakeMemory:
    """Guest memory as {address: bytes}; reads that cross a missing byte fail, as ReadProcessMemory does."""

    def __init__(self):
        self.mem = {}

    def put(self, a, b):
        for i, x in enumerate(b):
            self.mem[a + i] = x

    def u32(self, a, v):
        self.put(a, struct.pack(">I", v))

    def read(self, a, n):
        try:
            return bytes(self.mem[a + i] for i in range(n))
        except KeyError:
            return None

    def close(self):
        pass


def game(enemies, presence=5, chapter=3, diff=1):
    """A fake stage: enemies = [(net id, hp, max hp, pending)]."""
    m = FakeMemory()
    m.put(ds.PRESENCE, bytes([presence]))
    m.put(ds.CHAPTER, bytes([chapter, diff]))
    mgr, table, tbl, vec = 0x40000000, 0x40001000, 0x40100000, 0x40002000
    m.u32(ds.ENEMY_MANAGER, mgr)
    m.u32(ds.HANDLE_TABLE, table)
    m.u32(table + 172, tbl)
    m.u32(mgr + 20, vec)
    m.u32(mgr + 24, vec + 4 * len(enemies))
    for k, (nid, hp, top, pend) in enumerate(enemies):
        h = 0x00010000 | (k + 1)   # (a generation in the high bits; the table index is (h << 4) & 0xFFFF0)
        obj = 0x41000000 + k * 0x1000
        m.u32(vec + 4 * k, h)
        m.u32(tbl + ((h << 4) & 0xFFFF0), h)
        m.u32(tbl + ((h << 4) & 0xFFFF0) + 4, obj)
        m.put(obj + ds.E_HP, struct.pack(">ff", hp, top))
        m.put(obj + ds.E_ID, struct.pack(">H", nid))
        m.put(obj + ds.E_PENDING, struct.pack(">f", pend))
    return m


# ---------------------------------------------------------------- reading
fp = ds.read_fingerprint(game([(1, 50.0, 80.0, 0.0), (2, 0.0, 120.0, 0.0), (ds.NO_ID, 5.0, 5.0, 0.0)]))
check("reads the stage and its enemies", fp == {"stage": (3, 1), "enemies": {1: (50.0, 80.0, 0.0), 2: (0.0, 120.0, 0.0)}})
check("outside a stage: no enemies", ds.read_fingerprint(game([(1, 5.0, 5.0, 0.0)], presence=2)) == {"stage": None, "enemies": {}})
broken = game([(1, 50.0, 80.0, 0.0)])
broken.u32(0x40000000 + 24, 0x40002000 + 4 * 100000)   # (a torn vector: far too many)
check("a torn enemy list is skipped, not read", ds.read_fingerprint(broken) is None)
check("an unreadable game gives None", ds.read_fingerprint(FakeMemory()) is None)
nan = game([(1, float("nan"), 80.0, 0.0), (2, 10.0, 20.0, 0.0)])
check("garbage HP is left out", ds.read_fingerprint(nan)["enemies"] == {2: (10.0, 20.0, 0.0)})

# ---------------------------------------------------------------- the message
msg = ds.encode({"stage": (3, 1), "enemies": {7: (12.5, 40.0, 3.0), 2: (0.0, 9.0, 0.0)}})
back = ds.decode(msg)
check("encode/decode round trip", back == {"stage": (3, 1), "enemies": {2: (0.0, 9.0, 0.0), 7: (12.5, 40.0, 1.0)}})
check("decode rejects a short or padded message", ds.decode(msg[:-1]) is None and ds.decode(msg + b"x") is None)
check("decode rejects other control messages", ds.decode(b"\x00" + msg[1:]) is None)
check("no stage round trip", ds.decode(ds.encode({"stage": None, "enemies": {}})) == {"stage": None, "enemies": {}})


# ---------------------------------------------------------------- comparing
def run(steps):
    """steps: [(time, local enemies, remote enemies)] -> the warnings' keys."""
    got = []
    c = ds.Checker(lambda peer, key, text: got.append((key, text)))
    for t, a, b in steps:
        c.local_update({"stage": (3, 1), "enemies": a}, t)
        c.remote_update("P", {"stage": (3, 1), "enemies": b}, t)
        c.compare(t)
    return got


same = {1: (50.0, 80.0, 0.0)}
check("same state: nothing", run([(t, same, same) for t in range(30)]) == [])
w = run([(t, {1: (50.0, 80.0, 0.0)}, {1: (50.0, 99.0, 0.0)}) for t in range(3)])
check("different max HP: a different enemy, warned at once and once", [k for k, _ in w] == [("enemy", 1)])
w = run([(t, {1: (0.0, 80.0, 0.0)}, {1: (30.0, 80.0, 0.0)}) for t in range(10)])
check("dead here, alive there: warned after 5 s", [k for k, _ in w] == [("life", 1)])
w = run([(t, {1: (0.0, 80.0, 0.0)}, {1: (30.0 if t < 3 else 0.0, 80.0, 0.0)}) for t in range(10)])
check("a death that reaches the other side within 5 s: nothing", w == [])
w = run([(t, {1: (40.0, 80.0, 0.0)}, {1: (60.0, 80.0, 0.0)}) for t in range(10)])
check("different HP while quiet: warned", [k for k, _ in w] == [("hp", 1)])
fight = [(t, {1: (80.0 - 5 * t, 80.0, 1.0 if t % 2 else 0.0)}, {1: (80.0 - 5 * t + (5 if t % 2 else 0), 80.0, 0.0)})
         for t in range(12)]
check("HP that keeps changing in a fight: not compared", run(fight) == [])
w = run([(t, {1: (40.0, 80.0, 0.0), 2: (9.0, 9.0, 0.0)}, {1: (40.0, 80.0, 0.0)}) for t in range(15)])
check("an enemy only here: warned after 10 s", [k for k, _ in w] == [("only", 2)])
w = run([(t, {1: (40.0, 80.0, 0.0)}, {}) for t in range(15)])
check("the other side still loading (no enemies): nothing", w == [])
c = ds.Checker(lambda *a: FAILS.append("warned across stages"))
for t in range(10):
    c.local_update({"stage": (3, 1), "enemies": {1: (0.0, 80.0, 0.0)}}, t)
    c.remote_update("P", {"stage": (4, 1), "enemies": {1: (30.0, 80.0, 0.0)}}, t)
    c.compare(t)
check("different stages are not compared", "warned across stages" not in FAILS)
c = ds.Checker(lambda *a: FAILS.append("warned on a stale peer"))
c.remote_update("P", {"stage": (3, 1), "enemies": {1: (30.0, 80.0, 0.0)}}, 0)
for t in range(20):   # (dead here only from 9 s on: by then the peer's last fingerprint is over 8 s old)
    c.local_update({"stage": (3, 1), "enemies": {1: (0.0 if t >= 9 else 30.0, 80.0, 0.0)}}, t)
    c.compare(t)
check("a peer that stopped sending is not compared", "warned on a stale peer" not in FAILS)
w = run([(t, {1: (0.0, 80.0, 0.0)}, {1: (30.0, 80.0, 0.0)}) for t in range(70)])
check("a lasting problem is repeated once a minute, not every check", len(w) == 2)

# ---------------------------------------------------------------- the bridge's control channel
hub = st.FakeHub()
a, b = st.Bridge(hub.transport("A"), 1), st.Bridge(hub.transport("B"), 2)
a.set_peers({2: "B"})
b.set_peers({1: "A"})
got = []
b.on_control = lambda peer, data: got.append((peer, data))
a.send_control(b"hello")
b.pump()
check("control message reaches the other bridge, reliable", got == [("A", b"hello")] and hub.sent[-1][3] is True)
hub.transport("X").send("B", st.pack(st.CONTROL_PORT, b"spoof"), True)
b.pump()
check("control messages from someone not in the room are dropped", got == [("A", b"hello")])
b.on_control = None
a.send_control(b"again")
b.pump()
check("no handler (check off): the control message is just dropped", got == [("A", b"hello")] and b.stats["in"] == 0)

# ---------------------------------------------------------------- the switch is remembered
d = tempfile.mkdtemp()
o = st.Online(d, lambda: None, {"running": lambda: False, "exe": lambda: ""})
check("off by default", o.desync_on is False and o.state({})["desync"]["on"] is False)
o.set_desync(True)
check("on, and remembered", st.Online(d, lambda: None, {"running": lambda: False, "exe": lambda: ""}).desync_on)

# ---------------------------------------------------------------- a Watch on a fake game, two machines
sent = []
wa = ds.Watch(d, lambda: game([(1, 0.0, 80.0, 0.0)]), sent.append, lambda p: "Bo")
wa.received("B", ds.encode({"stage": (3, 1), "enemies": {1: (30.0, 80.0, 0.0)}}))
check("a peer's fingerprint is queued", len(wa._inbox) == 1)

# ---------------------------------------------------------------- the heartbeat (steadiness)
logs = []
hb = st.Heartbeat(logs.append)
check("first heartbeat is due at once, the next after a second", hb.due(0.0) is not None and hb.due(0.5) is None
      and hb.due(1.0) is not None)
check("no heartbeat heard yet: blank state", hb.status("P", 0.0)["state"] == "")
sender = st.Heartbeat()
for t in range(30):
    msg = sender.due(float(t))
    if t % 5 != 0:   # (every 5th lost: 6 of 30)
        hb.received("P", msg, float(t))
s = hb.status("P", 29.5, "Bo")
check("20% loss: unstable, logged", s["state"] == "unstable" and 15 <= round(s["loss"] * 100) <= 25
      and any("Bo: unstable" in x for x in logs))
s = hb.status("P", 40.0, "Bo")
check("silent for 10 s: no answer", s["state"] == "no answer" and s["silent"] >= 10)
clean = st.Heartbeat()
src = st.Heartbeat()
for t in range(30):
    clean.received("Q", src.due(float(t)), float(t))
check("nothing lost: ok, 0%", clean.status("Q", 29.5)["state"] == "ok" and clean.status("Q", 29.5)["loss"] == 0)
clean.received("Q", b"junk", 30.0)
clean.received("Q", b"H\x02\x00\x00\x00\x01", 30.0)
check("junk and other versions are ignored", clean.status("Q", 30.0)["state"] == "ok")
clean.keep_only(set())
check("a player who left is forgotten", clean.status("Q", 30.0)["state"] == "")

# ---------------------------------------------------------------- the steadier connection switch
o = st.Online(d, lambda: None, {"running": lambda: False, "exe": lambda: ""})
check("steadier connection: on by default", o.steady_on is True and o.state({})["steady"] is True)
o.set_steady(False)
o2 = st.Online(d, lambda: None, {"running": lambda: False, "exe": lambda: ""})
check("steadier connection: off is remembered", o2.steady_on is False)
o2._control("P", st.Heartbeat().due(0.0))
check("switched off: heartbeats are ignored, the Route column shows no state",
      not o2.heartbeat.status("P", time.monotonic())["heard"] and "link" not in o2._link("P"))
o2.set_steady(True)

# ---------------------------------------------------------------- Online's control dispatch
o = st.Online(d, lambda: None, {"running": lambda: False, "exe": lambda: ""})
o._control("P", st.Heartbeat().due(0.0))
check("a heartbeat on the control channel reaches the heartbeat", o.heartbeat.status("P", time.monotonic())["heard"])
o._control("P", ds.encode({"stage": None, "enemies": {}}))   # (no check running: dropped, no error)
o._control("P", b"")
check("fingerprints with the check off, and empty messages, are dropped quietly", True)

# ---------------------------------------------------------------- the mod-mismatch notice (information only)
chs = [{"chapter": 33, "game_sha256": "aa" * 32, "title": "Catacombs"}, {"chapter": 1, "game_sha256": "bb" * 32,
                                                                        "title": "Prologue"}]
mods = [{"id": "shieldrod", "sha256": "cc" * 32, "title": "Shield Rod", "online": "same-set", "options": {}},
        {"id": "music", "sha256": "dd" * 32, "title": "Music", "online": "safe", "options": {}},
        {"id": "kick", "sha256": "ee" * 32, "title": "Charlotte's kick", "online": "same-set", "options": {"x": 1}}]
mine = st.setup_summary(chs, mods)
check("summary: chapters sorted, only same-set mods", [c[0] for c in mine["c"]] == [1, 33]
      and [m[0] for m in mine["m"]] == ["kick", "shieldrod"])
check("summary round trip through the lobby text", st.read_summary(__import__("json").dumps(mine)) == mine)
check("a malformed summary is ignored", st.read_summary('{"c": 5}') is None and st.read_summary("") is None
      and st.read_summary("not json") is None)
check("hostile summaries are ignored (infinity, huge numbers, deep nesting)",
      st.read_summary('{"c":[[1e999,"a","b"]],"m":[]}') is None
      and st.read_summary('{"c":[[%s,"a","b"]],"m":[]}' % ("9" * 5000)) is None
      and st.read_summary("[" * 100000) is None)
check("same setup: no differences", st.setup_diff(mine, mine) == [])
mods2 = [dict(mods[0]), dict(mods[2], options={"x": 2}), {"id": "fam", "sha256": "ff" * 32, "title": "Familiars",
                                                          "online": "same-set"}]
chs2 = [dict(chs[0], game_sha256="11" * 32, title="Other level"), {"chapter": 40, "game_sha256": "22" * 32, "title": "X"}]
d2 = st.setup_diff(mine, st.setup_summary(chs2, mods2))
check("differences in words: missing, extra, other settings, other levels",
      d2 == ["you don't have Familiars", "a different version or settings of Charlotte's kick",
             "different levels at chapter 33 (theirs: Other level)", "you don't have chapter 40",
             "they don't have chapter 1"])
big = st.setup_summary([{"chapter": n, "game_sha256": "%064x" % n, "title": "T" * 40} for n in range(1, 400)], [])
check("a huge setup is cut to fit Steam's member data",
      len(__import__("json").dumps(big, separators=(",", ":"))) <= st.SETUP_MAX)


class Room:
    """Two Onlines' view of member data: what _setups reads."""

    def __init__(self, data):
        self.data = data

    def get_member_data(self, lobby, m, k):
        return self.data.get((m, k), "")

    def owner(self, lobby):   # (_setups asks for the host; with no lacks given here, who it is changes nothing)
        return "ME"


o = st.Online(d, lambda: None, {"running": lambda: False, "exe": lambda: ""})
o.lobby, o.names = 5, {"ME": "me", "P": "Bo", "Q": "Cy", "R": "Old"}
o.my_setup = ("AAAA-AAAA", mine)
o.steam = Room({("P", "set"): "BBBB-BBBB", ("P", "setup"): __import__("json").dumps(st.setup_summary(chs2, mods2)),
                ("Q", "set"): "AAAA-AAAA", ("Q", "setup"): __import__("json").dumps(mine)})
got = o._setups("ME")
check("only players with a different set are named; older Mod Loaders (no set) aren't",
      [g["name"] for g in got] == ["Bo"] and got[0]["differences"] == d2)


class TinySteam:
    """Just what Online._beat uses."""

    def __init__(self, inbox):
        self.inbox, self.sent = inbox, []

    def my_id(self):
        return "ME"

    def send(self, peer, data, reliable):
        self.sent.append((peer, data, reliable))
        return True

    def receive(self, limit=64):
        out, self.inbox = self.inbox, []
        return out


o = st.Online(d, lambda: None, {"running": lambda: False, "exe": lambda: ""})
o.names = {"ME": "me", "P": "Bo"}
lobby_search = st.pack(st.LOBBY_PORT, b"search")
o.steam = TinySteam([("P", st.pack(st.CONTROL_PORT, st.Heartbeat().due(0.0))), ("P", lobby_search),
                     ("X", lobby_search)])
o._beat()
check("in the room before Start: heartbeat sent unreliable to the others only",
      [(p, r) for p, _, r in o.steam.sent] == [("P", False)])
check("a heartbeat that came in is heard", o.heartbeat.status("P", time.monotonic())["heard"])
check("game packets before Start are let go (our game isn't running to take them); strangers' too",
      not hasattr(o, "held"))

print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
sys.exit(1 if FAILS else 0)
