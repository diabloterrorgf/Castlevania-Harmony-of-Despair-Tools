"""M2 offline tests (movement: walker.py, m2.py, m2world.py); run through `python -m hodlib.scratch.selftest`.

  m2ppcasm   the instructions M2 added, encoded, against capstone's decoding
  m2module   the M2 module: XEX checks, the PowerPC subset, no addi with rA = 0 in the generators, harness.run's life
             cycle with the box mailbox taken after Init and s3; the M1 build unchanged
  m2probes   the module's own wall / ledge routines (real PowerPC calling the exe's map services) against the DLC
             engine's rules (aiscenarios.wall_ahead / ledge_ahead) in every preview room
  m2walk     the game-rules model: floor, wall, ledge, pit, slopes both ways, walking off when told, pauses, death,
             release
  m2level    projects/zz_test_scratch_m2.json's room with its four placed walkers, and the level file itself
  m2codegen  both recomps' codegen logs of the M2 build (skipped when its modules were not built)
  m2perch    (after the M2 game test, part 17) a walker never starts a pause while a side foot holds it up at a slope's
             foot (the game's 3-feet rule keeps a stopped walker there, up to its half width above the floor)

  python -m hodlib.scratch.selftest_m2 [test ...]     (from tools/; no names: the M2 tests)
"""
import base64
import itertools
import json
import os
import re

import numpy as np

from .. import library
from . import harness, ppcasm, xexcheck


def _m2(**patrol):
    from . import m2
    return m2.build_xex(m2.spec(**patrol))


def t_m2ppcasm():
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_PPC, capstone.CS_MODE_32 | capstone.CS_MODE_BIG_ENDIAN)
    m = ppcasm.Module()
    f = m.func("t")
    want = []

    def e(text, fn, *a):
        fn(*a)
        want.append(text)
    e("fctiwz f0, f3", f.fctiwz, 0, 3)
    e("extsw r3, r4", f.extsw, 3, 4)
    e("fneg f1, f1", f.fneg, 1, 1)
    e("fabs f2, f1", f.fabs, 2, 1)
    e("fdivs f1, f2, f3", f.fdivs, 1, 2, 3)
    e("fadds f3, f1, f2", f.fadds, 3, 1, 2)
    e("fsubs f3, f1, f2", f.fsubs, 3, 1, 2)
    e("fcmpu cr6, f1, f2", f.fcmpu, 6, 1, 2)
    e("stfd f0, 0x50(r1)", f.stfd, 0, 0x50, 1)
    e("lbzx r3, r10, r3", f.lbzx, 3, 10, 3)
    e("clrlwi r3, r3, 0x18", f.clrlwi, 3, 3, 24)
    e("cmpw cr6, r0, r4", f.cmpw, 6, 0, 4)
    e("neg r4, r4", f.neg, 4, 4)
    L = m.link(0x86000000, 0x1000, 0x10000, 0x20000)
    got = ["%s %s" % (i.mnemonic, i.op_str) for i in md.disasm(L["text"], 0x86010000)]
    assert got == want, [(a, b) for a, b in zip(got, want) if a != b][:5]
    # and the interpreter runs them as the hardware does (fctiwz toward zero, saturated; extsw)
    from .ppcsim import CPU, Memory
    mem = Memory()
    mem.map(0x7F000000, 0x10000)
    t = ppcasm.Module()
    g = t.func("g")
    g.fctiwz(0, 1)
    g.stfd(0, 0, 3)
    g.lwz(3, 4, 3)
    g.extsw(3, 3)
    g.blr()
    L = t.link(0x7F000000, 0x8000, 0x1000, 0x9000)
    mem.write(0x7F001000, L["text"])
    cpu = CPU(mem)
    cpu.r[1] = 0x7F00F000
    for v, w in ((339.9, 339), (-2.7, -2), (1e12, 0x7FFFFFFF), (-1e12, -0x80000000)):
        r = cpu.call(0x7F001000, 0x7F00A000, fargs=(v,))
        r = r - (1 << 64) if r >> 63 else r
        assert r == w, (v, r)
    return "%d encodings equal capstone's decoding; fctiwz/extsw run as on the hardware" % len(want)


def t_m2module():
    from . import m1, m2, m2world
    from .selftest import _m1_xex
    for fn in ("walker.py", "guestlib.py"):
        src = open(os.path.join(os.path.dirname(__file__), fn), encoding="utf-8").read()
        bad = re.findall(r"\.addi\((\d+), 0, ", src)
        assert not bad, "%s: addi with rA = 0 (it reads 0, not r0): use li or another register" % fn
    xex, info, how = _m2()
    probs = xexcheck.check(xex, [a for _, a, _ in info["funcs"]])
    assert not probs, probs
    sub = ppcasm.check_subset(info["text"], min(a for _, a, _ in info["funcs"]))
    assert not sub, sub[:5]
    rep = harness.run(xex, m2.expect(), services=m2world.no_stage_services())
    for s in (2, 3, 7, 32, 81):
        assert how[s] == "hand", s
    m1x, _, _ = _m1_xex()
    stored = os.path.join(library.ROOT, "projects", "enemymods", m1.NAME, "own", m1.NAME + ".xex")
    assert not os.path.exists(stored) or open(stored, "rb").read() == m1x, "the M1 build changed"
    stored2 = os.path.join(library.ROOT, "projects", "enemymods", m2.NAME, "own", m2.NAME + ".xex")
    same = os.path.exists(stored2) and open(stored2, "rb").read() == xex
    return ("XEX %d bytes, %d functions, %d code bytes, checks and subset clean; harness: %s; M1 unchanged%s"
            % (len(xex), len(info["funcs"]), len(info["text"]), ", ".join(rep["steps"]),
               "; the stored M2 build is this one" if same else ""))


def t_m2probes():
    from .. import aiscenarios as A
    from . import m2world
    xex, info, _ = _m2()
    n, bad = m2world.probes_vs_model(xex, info["symbols"], [(s, A.build(s)) for s in A.SCENARIO_IDS], samples=150)
    assert not bad, bad[:5]
    return "%d probes (wall and ledge, both ways, %d rooms) equal the engine's rules" % (n, len(A.SCENARIO_IDS))


def _turns(fr):
    return [(f.n, round(f.x)) for a, f in zip(fr, fr[1:]) if a.dir != f.dir]


def t_m2walk():
    from .. import aiscenarios as A
    from . import m2world
    xex, _, _ = _m2(pause_chance=0)
    out = []

    def world(sc, face, x=None, xx=xex, seed=7):
        r = A.build(sc)
        return m2world.World(xx, r, r["enemy"]["x"] if x is None else x, r["enemy"]["floor"] - 1, face=face,
                             seed=seed), r
    # a floor: 2 s at 40 px/s, level, the walk animation, facing as placed
    w, r = world("flat", -1)
    fr = w.run(120)
    assert abs((r["enemy"]["x"] - fr[-1].x) - 80) < 1.5 and all(f.y == fr[0].y and not f.air for f in fr), fr[-1]
    assert fr[-1].anim == 1 and fr[-1].flip == 0 and not _turns(fr)
    w, r = world("flat", 1)
    fr = w.run(60)
    assert fr[-1].x > r["enemy"]["x"] + 38 and fr[-1].flip == 2 and fr[-1].dir == 1
    out.append("floor (40 px/s, level)")
    # wall, ledge, pit: one turn, never falls
    for sc in ("wall", "ledge", "pit"):
        w, r = world(sc, -1)
        fr = w.run(400)
        t = _turns(fr)
        assert len(t) == 1, (sc, t)
        assert all(not f.air for f in fr) and len({round(f.y) for f in fr}) == 1, (sc, "fell")
        assert fr[-1].dir == 1 and fr[-1].flip == 2 and fr[-1].turns == 1
        out.append("%s: turn at x %d" % (sc, t[0][1]))
    g = A.grid_of(A.build("wall"))
    wall_r = max(c * 16 + 16 for c in range(g.w) if g.cell(c * 16, 1000) == 3 and c * 16 < 440)
    w, _ = world("wall", -1)
    assert min(f.x for f in w.run(400)) >= wall_r + 9 - 1, "it walked into the wall"
    # slopes: crossed both ways without a turn (until the room's far edge)
    for sc in ("slope45_up", "slope45_down", "slope2_up", "slope2_down"):
        for face in (-1, 1):
            w, r = world(sc, face)
            fr = w.run(600)
            ys = {round(f.y) for f in fr}
            assert not [t for t in _turns(fr) if 30 < t[1] < g.w * 16 - 30], (sc, face, _turns(fr))
            if face == -1:
                assert max(ys) - min(ys) >= 30, (sc, "did not cross the slope")
    out.append("slopes 45 and two-cell, up and down")
    # walk off when told: falls, lands, walks on
    xo, _, _ = _m2(pause_chance=0, ledges="walk off")
    for sc in ("ledge", "pit"):
        w, r = world(sc, -1, xx=xo)
        fr = w.run(400)
        assert any(f.air for f in fr) and not fr[-1].air, sc
        assert fr[-1].y - fr[0].y >= 47, (sc, fr[0].y, fr[-1].y)
        out.append("%s walked off (%d px down)" % (sc, round(fr[-1].y - fr[0].y)))
    # pauses: RandInt through the exe's service; still in the idle animation, then walking again
    xp, _, _ = _m2()
    w, r = world("flat", -1, x=1000, xx=xp, seed=3)
    fr = w.run(1800)
    still = [f for f in fr if f.vx == 0]
    assert fr[-1].pauses >= 2 and still and all(f.anim == 0 for f in still), fr[-1]
    runs = [(k, len(list(gr))) for k, gr in itertools.groupby(fr, key=lambda f: f.vx == 0)]
    assert any(k for k, _ in runs[:-1]) and not runs[-1][0] or len([k for k, _ in runs if k]) >= 2, runs
    assert max(len(list(gr)) for k, gr in itertools.groupby(fr, key=lambda f: f.vx == 0) if k) <= 86
    out.append("%d pauses in 30 s" % fr[-1].pauses)
    # death and release
    w.die()
    assert w.vx == 0 and w.m.mem.u8(w.m.part(1, 0) + 41) == 0
    w.release()
    out.append("death stops and hides it; release frees all")
    return "; ".join(out)


def t_m2level():
    from .. import aiscenarios as A
    from . import m2, m2world
    xex, _, _ = _m2(pause_chance=0)
    cells = m2.level_cells()
    g = A.Grid(cells)
    out = []
    for i, (x, face) in enumerate(m2.WALKERS):
        w = m2world.World(xex, g, x, g.surface(x) - 1, face=face)
        fr = w.run(4800 if i == 3 else 1800)   # (D: 80 s, across both slopes to the pit and back to its wall)
        assert not any(f.air for f in fr), ("walker", "ABCD"[i], "fell")
        xs = [f.x for f in fr]
        assert fr[-1].turns >= 2, ("ABCD"[i], fr[-1].turns)
        if i == 3:
            ys = {round(f.y) for f in fr}
            assert max(ys) - min(ys) >= 40, "walker D never crossed the slopes"
        out.append("%s x %d-%d, %d turns" % ("ABCD"[i], min(xs), max(xs), fr[-1].turns))
    p = m2.level()
    hit = np.frombuffer(base64.b64decode(p["hit"]), "<u2").reshape(p["height"], p["width"]) & 0xFF
    assert hit.tolist() == cells, "the level's collision differs from m2.level_cells"
    assert [e["name"] for e in p["normal"]["enemies"]] == ["@fungo"] * len(m2.WALKERS)
    assert p["custom_enemies"][0]["own"] == {"name": m2.NAME, "image_base": "0x%08X" % m2.IMAGE_BASE}
    out.append("level matches")
    return "; ".join(out)


def t_m2codegen():
    from . import m2
    from .selftest import codegen_report
    xex, info, _ = _m2()
    done = []
    for prof in ("dojutsu", "harmonyrecomp"):
        w = os.path.join(library.ROOT, "work", "enemy_modules", prof, m2.NAME)
        log = os.path.join(w, "codegen.log")
        if not os.path.exists(log):
            continue
        assert open(os.path.join(w, m2.NAME + ".dll"), "rb").read() == xex, "%s: the build is of an older XEX" % prof
        probs = codegen_report(log, m2.IMAGE_BASE, info["image_size"])
        assert not probs, (prof, probs[:5])
        assert "done   %s.dll" % m2.NAME in open(log, encoding="utf-8", errors="replace").read()
        gen = os.path.join(w, "generated", m2.NAME.lower())
        src = "".join(open(os.path.join(gen, f), encoding="utf-8", errors="replace").read()
                      for f in os.listdir(gen) if f.endswith(".cpp"))
        missing = [a for _, a, _ in info["funcs"] if ("%08X" % a) not in src]
        assert not missing, (prof, ["%08X" % a for a in missing[:5]])
        lib = os.path.join(library.ROOT, "projects", "enemymods", m2.NAME, prof, "harmonyrecomp_%s.dll" % m2.NAME)
        assert os.path.exists(lib), "%s: no host library" % prof
        done.append("%s: 0 problems in our range, %d functions generated, host library %d bytes"
                    % (prof, len(info["funcs"]), os.path.getsize(lib)))
    return "; ".join(done) if done else "SKIPPED (M2's modules were not built here)"


def t_m2perch():
    from .. import aiscenarios as A
    from . import m2, m2world
    g = A.Grid(m2.level_cells())
    xex, info, _ = m2.build_xex(m2.spec(pause_chance=60))

    def run(old):
        n = bad = 0
        for seed in range(4):
            x, face = m2.WALKERS[3]
            w = m2world.World(xex, g, x, g.surface(x) - 1, face=face, seed=seed)
            if old:   # (the rule before the fix: no centre-foot test)
                def yes(cpu):
                    cpu.r[3] = 1
                w.m.cpu.host[info["symbols"]["m2_centre_down"]] = yes
            for f in w.run(2400):
                if f.vx == 0 and f.state == 2:
                    n += 1
                    q = g.floor_q(int(f.x), int(f.y) + 1)
                    bad += not (-16 <= q < 0)
        return n, bad
    n, bad = run(False)
    assert n > 1000 and bad == 0, (n, bad)
    n0, bad0 = run(True)
    assert bad0 > 0, "the test no longer tells the old rule apart"
    return ("walker D, 4 x 40 s, pause chance 6%%: %d paused frames, none held up by a side foot (the old rule: %d of %d)"
            % (n, bad0, n0))


TESTS = ["m2ppcasm", "m2module", "m2probes", "m2walk", "m2level", "m2codegen", "m2perch"]


if __name__ == "__main__":   # (S1 review: run directly, it ran nothing)
    import sys
    from . import selftest
    sys.exit(selftest.main(sys.argv[1:] or TESTS))
