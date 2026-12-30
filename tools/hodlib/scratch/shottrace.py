"""What today's own shot module (shotlib.py) does, call by call, for the shots of OpenHoD's script enemies to be compared with
(SCRIPT_ENEMIES_PLAN.md step 6; the fork's src/hod/tests/test_scriptenemy_shot.cpp reads the file).

Each case is one shot: the module's factory, what the game's constructor and frames hand it (SHOT_MODULE_CONTRACT.md §2, §3),
and how it ends. Written: every call, its answer, and every word of the object, its parts and the caller's buffers it changed.

  py -3 -m hodlib.scratch.shottrace OUT.txt

The file (text; numbers in hex):
  case NAME
  data JSON                 the kind's "shots" (openhod_enemies.json); its animations are three, a to c; INDEX of the shot after it
  w OFFSET WORD             the caller's buffer before the next call (the buffer is at 7F000000)
  c SLOT R4..R10 F1 > R3 | WHERE=WORD ...      R3 "-": it gives no answer
  C SLOT ...                the same for a function that writes its answer to r3 (the buffer's 180) and has the object in r4 ("O")
      WHERE: oOFFSET the object, pOFFSET its first part list's memory, bOFFSET the buffer. WORD "*": a pointer, not 0
"""
import json
import struct
import sys

from . import guestlib, harness, shotlib

BUF, BUF_SIZE = 0x7F000000, 0x400
SHOTS = [{"name": "spit", "anim": "c", "life": 1.0, "walls": "end", "hit": "end", "box": [-6, -10, 8, 2]},
         {"name": "rock", "anim": "a", "life": 0.5, "walls": "pass", "hit": "pass"},
         {"name": "orb", "anim": "b", "life": 0.75, "walls": "pass", "hit": "end", "box": [-3, -9, 4, 0]},
         {"name": "disc", "anim": "b", "life": 2.5, "walls": "end", "hit": "pass", "box": [-12, -7, 5, 8]}]
DT = struct.unpack(">f", struct.pack(">f", 1 / 60))[0]


def spec():
    ends = lambda s: (shotlib.END_WALL if s["walls"] == "end" else 0) | (shotlib.END_HIT if s["hit"] == "end" else 0)   # noqa: E731
    return shotlib.ShotSpec("dllshotAbcde", "data/enemy/t/p_t.opd", 11, 0x6005,
                            [shotlib.Shot("abc".index(s["anim"]), s["life"], ends(s), s.get("box")) for s in SHOTS])


class Trace:
    def __init__(self, xex, name, index):
        self.m = m = harness.Module(xex)
        m.cpu.r[1] = harness.STACK - 0x100
        m.obj = m.cpu.call(m.export1, guestlib.EXE_ALLOCATE, guestlib.EXE_FREE) & 0xFFFFFFFF
        self.out = ["case " + name, "data %d %s" % (index, json.dumps(SHOTS, separators=(",", ":")))]
        self.changes({}, "made")

    def words(self):
        m, w = self.m, {}
        for o in range(4, shotlib.OWN, 4):   # (its own fields after that; +0 its table)
            w["o%X" % o] = m.u32(o)
        first, last = m.u32(shotlib.LIST_OFF[1] + 4), m.u32(shotlib.LIST_OFF[1] + 8)
        for o in range(0, last - first, 4):
            w["p%X" % o] = m.mem.u32(first + o)
        for o in range(0, BUF_SIZE, 4):
            w["b%X" % o] = m.mem.u32(BUF + o)
        return w

    def pointer(self, v):
        return any(a <= v <= a + n for a, n in self.m.heap.live.items()) or self.m.base <= v < self.m.base + self.m.size

    def changes(self, before, head):
        now = self.words()
        self.out.append(head + " |" + "".join(" %s=%s" % (k, "*" if self.pointer(v) else "%X" % v) for k, v in now.items()
                                               if v != before.get(k, 0)))

    def put(self, off, *values):
        for i, v in enumerate(values):
            w = struct.unpack(">I", struct.pack(">f", v))[0] if isinstance(v, float) else v & 0xFFFFFFFF
            self.m.mem.w32(BUF + off + 4 * i, w)
            self.out.append("w %X %X" % (off + 4 * i, w))

    def call_out(self, s, i):
        before, m = self.words(), self.m
        m.cpu.r[1] = harness.STACK - 0x100
        r = m.cpu.call(m.slot_addr(s), BUF + 0x180, m.obj, i, 0, 0, 0, 0, 0) & 0xFFFFFFFF
        self.changes(before, "C %d O %X 0 0 0 0 0 00000000 > *" % (s, i))

    def call(self, s, *args, f=0.0):
        before = self.words()
        a = list(args) + [0] * (7 - len(args))
        try:
            r = self.m.call(s, *a, fargs=(f,)) & 0xFFFFFFFF
        except harness.SimError as e:
            raise harness.HarnessError("slot %d: %s" % (s, e)) from None
        self.changes(before, "c %d %s %s > %s" % (s, " ".join("%X" % (v & 0xFFFFFFFF) for v in a),
                                                  "%08X" % struct.unpack(">I", struct.pack(">f", f))[0],
                                                  "-" if s not in ANSWERS else "*" if self.pointer(r) else "%X" % r))
        return r


ANSWERS = {s["slot"] for s in shotlib.contract()["slots"] if "return" in (s.get("role") or "") + (s.get("library_body") or "")
           and "f32" not in (s.get("role") or "") + (s.get("library_body") or "")} | {1, 2, 25, 112, 129, 130, 209, 211, 239, 272, 273, 274, 310, 333}
OUT_FIRST = [s["slot"] for s in shotlib.contract()["slots"] if s["exe_calls"] and "returns r3" in (s.get("role") or "")
             and "part1" in s["role"]]


def life(xex, name, index, left, frames, end=None):
    """One shot: made, set up, frames; end: (frame, slot, r4) a contact, or (frame, "probe", k, value)."""
    t = Trace(xex, name, index)
    c = t.call
    for s, a in ((276, 0x823C2300), (277, 0x823C2148), (278, 0x823C2178), (304, 0x825C0958), (303, 0x825C08C8), (302, 0x825C0818)):
        c(s, a)
        c(s, 0x12345678)
    c(310)
    c(87, 0), c(88, index), c(89, 0x4000002A), c(90, f=14.0), c(91, f=2.0), c(312, 0), c(350, 0), c(3), c(300)
    x, y, vx, vy = 100.0, 200.0, -240.0 if left else 240.0, -30.0

    def push(phase):
        for bit in (2, 4, 8, 0x10, 0x40, 0x80):
            c(333, phase, bit)
        t.put(0, x, y, vx, vy, 1 if left else 0)
        c(41, BUF, BUF + 4), c(43, BUF + 8, BUF + 12), c(255, BUF + 16)

    def pull(phase):
        for bit in (0x4000, 0x10000, 0x20000, 0x100000):
            c(333, phase, bit)
        c(52, BUF + 0x40, BUF + 0x44), c(54, BUF + 0x48, BUF + 0x4C)
        for s in (125, 130, 113, 115, 116, 114, 121, 122, 123, 132, 134, 135, 124, 131, 136, 137, 112, 129):
            c(s)
        for i in range(c(211)):
            for s in OUT_FIRST:
                t.call_out(s, i)
            for s in (181, 184, 185, 186, 187, 188, 189, 190, 191, 192, 194, 195, 196, 202, 203, 209):
                if s not in OUT_FIRST:
                    c(s, i)
            c(144, i, 0)
    push(9)
    c(4)
    c(239), c(240), c(26)
    pull(9)
    c(25, 0), c(25, 1), c(2, 0, BUF + 0x80), c(2, 1, BUF + 0x80), c(1)
    c(5)
    for n in range(frames):
        if n > 2 and not (end and end[0] - 1 <= n <= end[0]):   # (nothing new in between: its time only)
            c(9, f=DT)
            if c(112):
                pull(1)
                break
            continue
        x, y = x + vx * DT, y + vy * DT
        push(1)
        c(139, 0, 2 if not left else 0, 1, n, n % 3, 0, 0xFFFFFFFF)
        for k in range(4):
            if c(251 + k):
                c(72 + 2 * k, BUF + 0x100, BUF + 0x104)
                t.put(0x110, end[3] if end and end[:3] == (n, "probe", k) else 0)
                c(247 + k, BUF + 0x110)
        c(9, f=DT)
        if end and end[0] == n and end[1] != "probe":
            c(end[1], end[2])
        pull(1)
        for s in (300, 279, 280, 281, 282, 283, 246):
            c(s)
        for s in (272, 273, 274):
            c(s, BUF + 0x200)
        c(275), c(264), c(265)
        if t.m.u8(shotlib.KILLED):
            break
    c(352), c(353), c(354), c(127), c(126)
    c(6)
    t.m.call(0)
    t.out.append("left %d" % len(t.m.heap.live))
    return t.out


def main(argv):
    xex = shotlib.build_xex(spec(), 0x86500000)[0]
    out = []
    for i, s in enumerate(SHOTS):
        for left in (False, True):
            who = "%s to the %s" % (s["name"], "left" if left else "right")
            out += life(xex, who + ": its time", i, left, 200)
            for slot in (14, 16, 17, 18, 19):
                out += life(xex, who + ": contact %d" % slot, i, left, 8, (3, slot, 0x40))
            for k, v in enumerate((-2, 3, 16, -1)):
                out += life(xex, who + ": probe %d" % k, i, left, 8, (4, "probe", k, v))
    with open(argv[1], "w", encoding="ascii", newline="\n") as f:
        f.write("\n".join(out) + "\n")
    print("%d cases, %d calls, %d bytes" % (sum(l.startswith("case") for l in out), sum(l.startswith("c ") for l in out), sum(len(l) + 1 for l in out)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
