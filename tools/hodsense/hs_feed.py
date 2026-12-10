"""Game-sense's room read for the hitbox overlay's AI layer (docs/research/AI_VIEW_OVERLAY_DESIGN.md §3): the nav map
(hs_nav.NavMap) as a debug feed, <game copy>\\hodmods\\debug\\gamesense.txt, which the HoD proxy's hod.debug_feed reads
and the overlay draws (spec v0.65). Lines (bh_feed.h's format): each room's extent as a rect labelled "ROOM n", each
stand spot as a point (coloured: plain, low ceiling, water, one-way floor), and each move the planner has worked out so
far as a line from spot to spot, coloured by its kind. At most 1200 lines (rooms, then spots, then moves). Only with
`play --overlay-feed`; nothing is written otherwise.
"""
import ctypes
import os
import threading
import time
from ctypes import wintypes as wt

NAME = "gamesense"
MAX_LINES = 1200   # (the overlay builds and looks at 1200 a frame: its handler budget)
SPOT_COLORS = {"plain": "40FF80", "low": "FFC040", "water": "4080FF", "oneway": "40E0FF"}
MOVE_COLORS = {"walk": "80FF80", "jump": "FFFF40", "drop": "FF8040", "fall": "FF8040", "warp": "FF40FF",
               "break": "FF4040", "dive": "40FFFF", "swim": "4080FF", "slide": "C080FF", "hidden": "FFFFFF"}
ROOM_COLOR = "C0C0FF"
OTHER_COLOR = "C0C0C0"


def _spot_color(n):
    return SPOT_COLORS["water" if n.get("water") else "low" if n.get("low") else
                       "oneway" if n.get("oneway") else "plain"]


def feed_lines(nm, max_lines=MAX_LINES):
    """The feed's lines for nav map nm: rooms, spots, then the moves in its edge cache (those worked out so far)."""
    nodes = dict(nm.nodes)
    rooms = {}
    for n in nodes.values():
        r = n.get("room")
        if not r:
            continue
        top = n["y"] - n.get("clear", 16)
        b = rooms.get(r)
        rooms[r] = [n["x"] - 8, top, n["x"] + 8, n["y"]] if not b else \
            [min(b[0], n["x"] - 8), min(b[1], top), max(b[2], n["x"] + 8), max(b[3], n["y"])]
    out = ["# Game-sense nav map (hs_feed.py): rooms, stand spots, moves worked out so far"]
    for r in sorted(rooms):
        x0, y0, x1, y1 = rooms[r]
        out.append("rect %g %g %g %g %s ROOM %d" % (x0, y0, x1, y1, ROOM_COLOR, r))
    for k in sorted(nodes):
        n = nodes[k]
        out.append("point %g %g %s" % (n["x"], n["y"], _spot_color(n)))
    for k, edges in sorted(dict(nm.cache).items(), key=lambda kv: kv[0]):
        a = nodes.get(k)
        if not a:
            continue
        for dest, _cost, mv in list(edges):
            b = nodes.get(dest)
            if not b or dest == k:
                continue
            kind = (mv or {}).get("kind", "?")
            out.append("line %g %g %g %g %s" % (a["x"], a["y"] - 4, b["x"], b["y"] - 4, MOVE_COLORS.get(kind, OTHER_COLOR)))
    return out[:max_lines]


def exe_dir_of_pid(pid):
    """The folder of process pid's exe (None: not readable)."""
    k32 = ctypes.WinDLL("kernel32")
    k32.OpenProcess.restype = wt.HANDLE
    h = k32.OpenProcess(0x1000, False, int(pid))   # (PROCESS_QUERY_LIMITED_INFORMATION)
    if not h:
        return None
    try:
        buf, n = ctypes.create_unicode_buffer(1024), wt.DWORD(1024)
        if not k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
            return None
        return os.path.dirname(buf.value)
    finally:
        k32.CloseHandle(h)


def write_feed(lines, game_dir, name=NAME, last=None):
    """Writes the feed into <game_dir>/hodmods/debug/<name>.txt when its text differs from last (whole: a temp file
    then a replace, so the proxy never reads half a file). Returns the text written (or last when unchanged)."""
    text = "\n".join(lines) + "\n"
    if text == last:
        return last
    d = os.path.join(game_dir, "hodmods", "debug")
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, name + ".txt")
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="ascii", errors="replace", newline="\n") as f:
        f.write(text)
    os.replace(tmp, p)
    return text


class FeedWriter:
    """Writes body.nm's feed every `every` s while a play runs (a daemon thread; a map changing while it is read is
    read again at the next tick). stop() writes it once more."""

    def __init__(self, get_nm, game_dir, every=2.0, log=print):
        self.get_nm, self.dir, self.every, self.log = get_nm, game_dir, every, log
        self.last, self.writes = None, 0
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self.tick()
        self._t.start()
        return self

    def tick(self):
        try:
            text = write_feed(feed_lines(self.get_nm()), self.dir, last=self.last)
        except Exception:   # (a map changing under the read: again at the next tick; never stops the play)
            return False
        if text != self.last:
            self.writes += 1
        self.last = text
        return True

    def _run(self):
        while not self._stop.wait(self.every):
            self.tick()

    def stop(self):
        self._stop.set()
        self._t.join(timeout=5)
        self.tick()
        self.log("play: overlay feed written %d times into %s" % (self.writes, os.path.join(self.dir, "hodmods", "debug",
                                                                                         NAME + ".txt")))


def selftest():
    import tempfile

    class NM:
        nodes = {(1, 5): dict(key=(1, 5), x=24, y=80, room=3, clear=48, low=False, water=False, oneway=False),
                 (2, 5): dict(key=(2, 5), x=40, y=80, room=3, clear=20, low=True, water=False, oneway=False),
                 (9, 2): dict(key=(9, 2), x=152, y=32, room=4, clear=32, low=False, water=True, oneway=False),
                 (7, 7): dict(key=(7, 7), x=120, y=112, room=0, clear=32, low=False, water=False, oneway=True)}
        cache = {(1, 5): [((2, 5), 0.2, dict(kind="walk")), ((9, 2), 1.0, dict(kind="jump")), ((1, 5), 0, dict(kind="x"))],
                 (8, 8): [((1, 5), 1.0, dict(kind="drop"))]}
    ls = feed_lines(NM())
    assert ls[1] == "rect 16 32 48 80 C0C0FF ROOM 3", ls[1]
    assert ls[2] == "rect 144 0 160 32 C0C0FF ROOM 4", ls[2]
    assert ls[3:7] == ["point 24 80 40FF80", "point 40 80 FFC040", "point 120 112 40E0FF", "point 152 32 4080FF"], ls[3:7]
    assert ls[7:] == ["line 24 76 40 76 80FF80", "line 24 76 152 28 FFFF40"], ls[7:]
    assert len(feed_lines(NM(), max_lines=3)) == 3
    with tempfile.TemporaryDirectory() as d:
        t = write_feed(ls, d)
        p = os.path.join(d, "hodmods", "debug", "gamesense.txt")
        assert open(p, encoding="ascii").read() == t and t.endswith("\n")
        m = os.path.getmtime(p)
        time.sleep(0.05)
        assert write_feed(ls, d, last=t) == t and os.path.getmtime(p) == m   # (unchanged: not written)
        assert not os.path.exists(p + ".tmp")
        w = FeedWriter(lambda: NM(), d, every=60, log=lambda s: None).start()
        w.stop()
        assert w.writes == 1   # (the same text as before the writer: written once by it, then unchanged)
    assert exe_dir_of_pid(os.getpid()) and os.path.isdir(exe_dir_of_pid(os.getpid()))
    print("hs_feed: selftest ok")


if __name__ == "__main__":
    selftest()
