"""What today's enemies made from scratch do, frame by frame, for OpenHoD's script enemies to be compared with
(SCRIPT_ENEMIES_PLAN.md step 3; the fork's src/hod/tests/test_enemyhost.cpp reads the file).

Each case is an AI script, a room and a player. The script is compiled to PowerPC and built into a real enemy module, which
runs on our interpreter in the room under the game's own rules (m3world). Written for every frame: what the game hands the
enemy before its think, and what the enemy has set after it. The test gives the same to OpenHoD's own body and lets the same
bytecode drive its host (hodai_vm.h).

  py -3 -m hodlib.scratch.hosttrace OUT.txt

The file (text, one case after another; floats as their 32 bits in hex):
  case NAME
  ai HEX                      the bytecode
  box L T R B
  grid W H, then H lines      a row of collision codes, each CODE*HOW-MANY in hex and decimal; "=": as the row above
  f X Y VX VY AIR GRAV FACE TX TY > X Y VX VY GRAV FLIP ANIM RESTART WALLS TOUCH
      before the think > after it. FLIP 2: faces right; RESTART 1: the animation begins again; WALLS 1: its box is on;
      TOUCH 1: its body hurts
  data JSON                   (after box, some cases) what the enemy has besides: "shots", "attack_box" as openhod_enemies.json
                              has them; its animations are four, a to d
  s 15 WORDS                  after a frame's f line: a shot it asked the game for (type and id: 0, they differ)
  g ANIM FLIP SHOWN RESTART   (with "attack_box") after a frame's f line: the part with the attack boxes
      In an f line a value of "." is the same as in the frame before
"""
import itertools
import json
import random
import struct
import sys

from .. import aiscenarios as A
from . import aicomp, aidiff, ailib, guestlib, m3world, xexwrite

FRAMES, ROUGH_FRAMES = 420, 260
DT = struct.unpack(">f", struct.pack(">f", 1 / 60))[0]     # (the game hands the think a 32-bit float)


def bits(v):
    return "%08X" % struct.unpack(">I", struct.pack(">f", v))[0]


class World(m3world.World):
    """The world, noting both sides of each think."""

    def __init__(self, *a, track=None, ghost=False, **kw):
        self.ghost = ghost
        self.log, self.track, self.pre = None, track, None
        super().__init__(*a, **kw)
        self.log = []
        self.m.mem.w32(self.m.obj + 464, self.m.u32(460))   # (what it asked to preload is no shot: the constructor takes it)

    def _push(self):
        super()._push()
        if self.log is not None:
            m = self.m
            f = lambda off: "%08X" % m.u32(off)   # noqa: E731
            self.pre = [f(164), f(168), f(172), f(176), str(m.u8(67)), str(m.u8(553)), f(188), f(156), f(160)]
            self.before = self.restarts

    def _pull(self):
        super()._pull()
        if self.log is not None:
            m = self.m
            f = lambda off: "%08X" % m.u32(off)   # noqa: E731
            self.log.append("f " + " ".join(self.pre) + " > " + " ".join(
                [f(164), f(168), f(172), f(176), str(m.u8(553)), str(self.flip), str(self.anim),
                 str(self.restarts - self.before), "1" if self.points else "0", str(1 - m.u8(ailib.DESCR_OFF))]))
            for r in range(m.u32(460), m.u32(464), 60):   # (the game takes them at the start of its next frame)
                w = [m.mem.u32(r + 4 * i) for i in range(15)]
                w[4] = w[5] = 0
                self.log.append("s " + " ".join("%08X" % v for v in w))
            m.mem.w32(m.obj + 464, m.u32(460))
            if self.ghost:
                p = m.part(1, 1)
                self.log.append("g %d %d %d %d" % (m.mem.u32(p), m.mem.u32(p + 48), m.mem.u8(p + 41), m.mem.u8(p + 28)))
                m.mem.w8(p + 28, 0)

    def frame(self, dt=DT):
        if self.track:
            self.player = self.track(self.n, self.x, self.y)
        return super().frame(dt)


def rough(seed):
    """A random room of small things: steps up and down of a cell, half blocks, gaps of one to three cells, single
    blocks, slopes between them and a low ceiling here and there."""
    rnd = random.Random("rough %d" % seed)
    w, h = 90, 30
    g = [[0] * w for _ in range(h)]
    c, top = 0, 20
    while c < w:
        kind = rnd.choice(("flat", "flat", "up", "down", "down2", "half", "gap", "block", "slope up", "slope down"))
        n = rnd.randint(2, 5)
        if kind == "up" and top > 14:
            top -= 1
        elif kind == "down" and top < 25:
            top += 1
        elif kind == "down2" and top < 24:
            top += 2
        for i in range(n):
            if c >= w:
                break
            slope = kind.startswith("slope") and i == 0 and 14 < top < 25 and 0 < c < w - 1
            if slope and kind == "slope up":
                top -= 1
                g[top][c] = 0x45
                fill = top + 1
            elif slope:
                g[top][c] = 0x41
                top += 1
                fill = top
            else:
                fill = top
            if not (kind == "gap" and i < n - 1 and n < 5):
                for r in range(fill, h):
                    g[r][c] = 3
                if kind == "half" and i == 0:
                    g[top][c] = rnd.choice((0x23, 0x33))   # (its upper or lower half)
            if kind == "block" and i == 1:
                g[top - 1][c] = 3
            if rnd.random() < 0.06:
                g[top - 4][c] = 3
            c += 1
    for r in range(h):
        g[r][0] = g[r][w - 1] = 3
    x = next(i for i in range(w // 2, w) if g[h - 1][i] == 3) * 16 + 8
    return {"cells": g, "enemy": {"x": x, "floor": 0}, "face": rnd.choice((-1, 1))}


def cases():
    """(name, script, scenario, start x offset from the scenario's enemy, player track or None)"""
    def at(dx, dy=-21):
        return lambda x0, fl: lambda n, x, y: (x0 + dx, fl + dy)

    def around(span, dy, period):   # a player who walks from side to side, now and then gone
        def make(x0, fl):
            def t(n, x, y):
                if n % 200 > 170:
                    return None
                k = (n % period) / period
                return (x0 - span + 4 * span * (k if k < 0.5 else 1 - k), fl + dy)
            return t
        return make
    out = []
    for sc in A.SCENARIO_IDS:
        out.append(("patrol on " + sc, "state a:\n    move patrol 1.3\n", sc, None))
        out.append(("jumps while pacing on " + sc,
                    "state a:\n    move patrol 2.5\n    wait 0.7\n    jump 40\n    wait 0.9\n", sc, None))
    for i in range(24):
        out.append(("patrol in rough room %d" % i, "state a:\n    move patrol 1.6\n", lambda i=i: rough(i), None))
    for i in range(24, 40):
        out.append(("jumps in rough room %d" % i, "state a:\n    move patrol 2.2\n    wait 0.5\n    jump 28\n    wait 0.7\n",
                    lambda i=i: rough(i), None))
    out += [
        ("chases", "state a:\n    move toward player 1.7\n    if distance(player) < 30:\n        anim 2\n        wait 0.3\n",
         "flat", around(180, -21, 300)),
        ("runs away on a leash", "state a:\n    leash 90\n    move away player 1.1\n", "flat", around(120, -21, 260)),
        ("paces on a leash", "state a:\n    leash 60\n    move patrol 1.3\n", "flat", None),
        ("paces on a leash, slowly, then farther", "state a:\n    leash 20\n    move patrol 0.4\n    wait 3\n    leash 45\n    move patrol 2.1\n"
                                                   "    wait 1\n", "flat", None),
        ("walks to the leash's end", "state a:\n    leash 60\n    move forward 1.3\n", "flat", None),
        ("goes home", "state a:\n    move forward 1.5\n    wait 1\n    turn\n    move home 0.8\n    wait 2\n", "flat", None),
        ("flies", "state a:\n    gravity off\n    move fly toward player 1.4\n    wait 2\n    move home 1.2\n    wait 1.5\n"
                  "    move hover 0\n    wait 0.5\n    move stop\n    wait 0.3\n    gravity on\n    wait 1\n", "flat", around(150, -90, 280)),
        ("walls off and on", "state a:\n    walls off\n    move forward 1\n    wait 0.6\n    jump 50\n    wait 0.2\n    gravity off\n"
                             "    move hover 0\n    wait 0.4\n    walls on\n    gravity on\n    wait 1\n", "flat", None),
        ("jumps", "state a:\n    jump 16\n    wait 0.8\n    face right\n    move forward 3\n    jump 48\n    wait 1.2\n    jump 96\n"
                  "    wait 1.6\n    move stop\n    jump 70\n    wait 1.4\n    turn\n", "flat", None),
        ("faster than the game allows", "state a:\n    move patrol 20\n    wait 0.5\n    jump 80\n    wait 1.5\n", "flat", None),
        ("faces and bites", "state a:\n    face player\n    if distance(player) < 80:\n        attack 1\n        wait 1\n    if wall_ahead:\n"
                            "        turn\n    if ledge_ahead:\n        anim 3\n        wait 0.5\n    move forward 0.7\n    wait 0.3\n    face away\n    wait 0.3\n",
         "flat", around(140, -21, 340)),
        ("nobody there", "state a:\n    move toward player 1\n    wait 0.5\n    move away player 1\n    wait 0.5\n    move fly toward player 1\n"
                         "    wait 0.5\n    face player\n    move forward 1\n    wait 0.5\n", "flat", None),
        ("senses", "state a:\n    if on_ground and not ledge_ahead:\n        move forward 1.2\n    else:\n        move stop\n        wait 0.4\n        turn\n"
                   "        wait 0.1\n    if dx(player) > 60 and facing_player:\n        jump 24\n        wait 0.6\n", "ledge", around(100, -21, 320)),
        ("shoots", "state a:\n    face player\n    shoot \"spit\" speed 3 angle 30\n    shoot \"spit\" speed 3 angle -30\n    shoot \"rock\" speed 2\n"
                   "    move toward player 1\n    wait 0.4\n    shoot \"rock\" speed 9.5 angle 90\n    shoot \"spit\" speed 80 angle 171.5\n    wait 0.7\n",
         "flat", around(150, -21, 300), {"shots": SHOTS}),
        ("bites with an attack box", "state a:\n    move patrol 1\n    anim 1\n    wait 0.5\n    turn\n    attack 2\n    wait 0.8\n    anim 0\n    wait 0.3\n",
         "flat", None, {"attack_box": True}),
    ]
    return out


SHOTS = [{"name": "spit", "anim": "b", "at": [10, -12], "life": 2.0}, {"name": "rock", "anim": "a", "at": [-3, -4], "life": 0.5}]


def build(script, data):
    """The module of an enemy with this script and `data` (SHOTS, an attack box)."""
    shots = data.get("shots")
    prog = aicomp.compile(script, own_shots={s["name"]: (11, 0x6005) for s in shots} if shots else None)
    if not data:
        return prog, aidiff.build(prog)[0]
    kw = {}
    parts = [(1, 0, 1, 0)]
    if shots:
        kw["shots"] = {"type": 11, "id": 0x6005, "at": [tuple(s["at"]) for s in shots]}
    if data.get("attack_box"):
        parts.append((1, 4, 1, 0))
        kw.update(ghost=(1, 4), part_flags={0: 9, 1: 1}, attack_flags=0x40000000)
    sp = guestlib.EnemySpec("DLL_Aitst", [aidiff.RESOURCE], parts, body=(1, 0), gravity=True, think="ai", box=aidiff.BOX, ai=prog, **kw)
    return prog, xexwrite.write(guestlib.build(sp)[0], aidiff.BASE, "DLL_Aitst.dll")[0]


def run(name, script, scenario, track, data=None):
    data = data or {}
    prog, xex = build(script, data)
    room = scenario() if callable(scenario) else A.build(scenario)
    g = A.grid_of(room)
    x = room["enemy"]["x"]
    fl = g.surface(int(x), max(0, room["enemy"]["floor"] - 40))
    w = World(xex, room, x, fl - 1, face=room["face"], track=track(x, fl) if track else None,
              ghost=bool(data.get("attack_box")))
    lines = ["case " + name, "ai " + bytes(prog.blob).hex(), "box %d %d %d %d" % aidiff.BOX,
             "data " + json.dumps(data, separators=(",", ":")),
             "grid %d %d" % (g.w, g.h)]
    above = None
    for row in g.g:
        lines.append("=" if row == above else " ".join("%02X*%d" % (c, len(list(n))) for c, n in itertools.groupby(row)))
        above = row
    w.run(ROUGH_FRAMES if callable(scenario) else FRAMES)
    before = [None] * 32
    for line in w.log:
        if line[0] != "f":
            lines.append(line)
            continue
        now = line.split()[1:]
        lines.append("f " + " ".join("." if a == b and a != ">" else a for a, b in zip(now, before)))
        before = now
    return lines


def main(argv):
    out = []
    for c in cases():
        out += run(*c)
        print(c[0])
    with open(argv[1], "w", encoding="ascii", newline="\n") as f:
        f.write("\n".join(out) + "\n")
    print("%d cases, %d frames, %d bytes" % (len(cases()), sum(1 for l in out if l.startswith("f ")), sum(len(l) + 1 for l in out)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
