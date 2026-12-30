"""M3 offline tests (the Enemy Maker's AI compiled to PowerPC: aicomp.py, ailib.py, m3.py, aidiff.py, m3world.py), and
the S1 review's own-build check; run through `python -m hodlib.scratch.selftest` or directly:

  python -m hodlib.scratch.selftest_m3 [test ...]     (from tools/; no names: the M3 tests)

  m3ppcasm   the instructions M3 added, encoded, against capstone; the interpreter runs them as IEEE doubles
  m3fmod     the library's ai_fmod against Python's % (bit for bit, signs of zero, NaN and infinities)
  m3check    the AI check for own enemies: shoot / attack own / spawn refused ("no projectiles yet"), "extend" refused
  m3diffpre  differential test: every preset an own enemy can run, compiled PPC against the reference VM, 600 frames
  m3diffgen  differential test: 300 generated scripts x 600 frames; and two deliberate compiler bugs are caught; the
             2000-instruction frame budget (loops with no wait) within its documented difference
  m3lib      the library in the game-rules world: moves, facing, jump height, walls / gravity, attack, leash, say,
             sensors against the truth, RandInt, jump_speed against hodai_game.h's rule (enemyai.jump_speed)
  m3example  Snort's script in its level's room: patrol, notice, chase, bite, rest, home; the penned copy stays in its
             pen at the block; the platform copy never falls off
  m3module   Snort's module: XEX and subset checks, harness.run's life cycle, the object's size; M1 / M2 builds kept
  m3codegen  both recomps' codegen logs of Snort's build (skipped when its modules were not built)
  m3package  the M3 level built into a package, finalized (its AI recorded), a changed AI refused, the proxy's plan
  s1own      (S1 review) two builds of one own enemy in two installed levels: the proxy's plan flags the second,
             finalize refuses it, the stage refuses a module from another build; identical builds are fine
"""
import json
import math
import os
import random
import shutil
import struct
import tempfile

from .. import library
from . import ppcasm


def _prog(src):
    from . import aicomp
    return aicomp.compile(src)


def t_m3ppcasm():
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_PPC, capstone.CS_MODE_32 | capstone.CS_MODE_BIG_ENDIAN)
    m = ppcasm.Module()
    f = m.func("t")
    want = []

    def e(text, fn, *a):
        fn(*a)
        want.append(text)
    e("fadd f1, f2, f3", f.fadd, 1, 2, 3)
    e("fsub f1, f2, f3", f.fsub, 1, 2, 3)
    e("fmul f1, f2, f3", f.fmul, 1, 2, 3)
    e("fdiv f1, f2, f3", f.fdiv, 1, 2, 3)
    e("fsqrt f1, f2", f.fsqrt, 1, 2)
    e("fcfid f1, f1", f.fcfid, 1, 1)
    e("frsp f1, f2", f.frsp, 1, 2)
    e("lfd f0, 0x60(r1)", f.lfd, 0, 0x60, 1)
    e("stfd f3, 0x68(r1)", f.stfd, 3, 0x68, 1)
    e("std r3, 0x50(r1)", f.std, 3, 0x50, 1)
    L = m.link(0x86000000, 0x1000, 0x10000, 0x20000)
    got = ["%s %s" % (i.mnemonic, i.op_str) for i in md.disasm(L["text"], 0x86010000)]
    assert got == want, [(a, b) for a, b in zip(got, want) if a != b][:5]
    from .ppcsim import CPU, Memory
    mem = Memory()
    mem.map(0x7F000000, 0x10000)
    t = ppcasm.Module()
    g = t.func("g")
    g.fdiv(1, 1, 2)
    g.blr()
    h = t.func("h")
    h.std(3, 0, 4)
    h.lfd(1, 0, 4)
    h.fcfid(1, 1)
    h.fsqrt(1, 1)
    h.blr()
    L = t.link(0x7F000000, 0x8000, 0x1000, 0x9000)
    mem.write(0x7F001000, L["text"])
    cpu = CPU(mem)
    cpu.r[1] = 0x7F00F000
    for a, b, w in ((1.0, 0.0, math.inf), (-1.0, 0.0, -math.inf), (1.0, -0.0, -math.inf), (1e308, 1e-308, math.inf),
                    (6.0, 4.0, 1.5)):
        cpu.call(0x7F001000, fargs=(a, b))
        assert cpu.f[1] == w, (a, b, cpu.f[1])
    cpu.call(0x7F001000, fargs=(0.0, 0.0))
    assert cpu.f[1] != cpu.f[1]
    cpu.call(L["symbols"]["h"], 49, 0x7F00A000)
    assert cpu.f[1] == 7.0
    return "%d encodings equal capstone's; fdiv by zero, overflow, fcfid and fsqrt run as IEEE doubles" % len(want)


def t_m3fmod():
    from . import aidiff, harness
    xex, info = aidiff.build(_prog("state a:\n    move stop\n"))
    m = harness.Module(xex)
    fn = info["symbols"]["ai_fmod"]
    rnd = random.Random(4)
    vals = [0.0, -0.0, 1.0, -1.0, 2.5, -2.5, 3.0, 7.0, -7.0, 0.1, 1e-300, 5e-324, 1e300, -1e300, 360.0, 1e6, 0.3,
            math.inf, -math.inf, math.nan]
    pairs = [(a, b) for a in vals for b in vals]
    pairs += [(rnd.uniform(-1e4, 1e4), rnd.choice([-1, 1]) * rnd.uniform(1e-3, 300)) for _ in range(3000)]
    pairs += [(rnd.uniform(-1, 1) * 10 ** rnd.randint(-30, 30), rnd.uniform(-1, 1) * 10 ** rnd.randint(-30, 30))
              for _ in range(1500)]
    n = 0
    for a, b in pairs:
        m.cpu.r[1] = harness.STACK - 0x100
        m.cpu.call(fn, fargs=(a, b), limit=100000)
        got = m.cpu.f[1]
        if b == 0:
            want = 0.0
        else:
            try:
                want = a % b
            except (ValueError, ZeroDivisionError):
                want = math.nan
        same = (got != got and want != want) or (got == want and math.copysign(1, got) == math.copysign(1, want))
        assert same, (a, b, got, want)
        n += 1
    return "%d pairs equal Python's %% bit for bit (zeros' signs, NaN, infinities, ratios up to 1e60)" % n


def t_m3check():
    from .. import enemyai as EA
    from . import aicomp, ownkind
    from .. import customenemies as ce
    for src, word in (('state a:\n    shoot "fireball"\n', "shoot"), ("state a:\n    if 1:\n        attack own\n", "attack own"),
                      ('state a:\n    every 2:\n        spawn "x"\n', None)):
        try:
            aicomp.compile(src)
            raise AssertionError("not refused: " + src)
        except EA.ScriptError as e:
            if word:
                assert "no projectiles yet" in str(e) and word in str(e), e
            else:
                assert "no projectiles yet" in str(e) or "spawn" in str(e), e
    for pid in ("turret", "dracula", "legion"):
        try:
            aicomp.compile(dict(EA.PRESETS[pid][1], mode="replace"))
            raise AssertionError(pid)
        except EA.ScriptError as e:
            assert "no projectiles yet" in str(e), e
    try:
        aicomp.check_ai({"mode": "extend", "level": "script", "script": "state a:\n    move stop\n"})
        raise AssertionError("extend accepted")
    except EA.ScriptError as e:
        assert "only my AI" in str(e)
    try:
        ownkind.check_ai("X", {"mode": "replace", "level": "script", "script": 'state a:\n    shoot "axe"\n'})
        raise AssertionError("ownkind accepted a shot")
    except ce.CustomEnemyError as e:
        assert "no projectiles yet" in str(e)
    assert ownkind.check_ai("X", {"mode": "original"}) is None
    # bytecode whose last instruction is a WAIT (the editor never makes it): refused; with an END after it, fine
    def blob(code):
        return EA.MAGIC + bytes([EA.FORMAT, 1, 0, 0]) + struct.pack(">H", 0) + b"\0" + struct.pack(">H", len(code)) + code
    wait1 = bytes([EA.OP["NUM"]]) + struct.pack(">f", 1.0) + bytes([EA.OP["WAIT"]])
    try:
        aicomp.Program(blob(wait1))
        raise AssertionError("a wait as the last instruction accepted")
    except aicomp.CompileError as e:
        assert "very last instruction" in str(e), e
    ok = aicomp.Program(blob(wait1 + bytes([EA.OP["END"]])))
    assert ok.resume == [0, 6], ok.resume
    big = "".join("state s%d:\n    goto s0\n" % i for i in range(EA.MAX_STATES + 1))
    try:
        aicomp.compile(big)
        raise AssertionError("33 states accepted")
    except EA.ScriptError:
        pass
    return "shoot / attack own / spawn refused with \"no projectiles yet\" (scripts and presets), extend refused, limits kept, a wait as the last instruction refused"


def t_m3diffpre():
    from . import aidiff
    ok, refused = aidiff.presets()
    out = []
    for pid, prog in ok:
        n, prob, note = aidiff.run(prog, 600, 1)
        assert prob is None and note is None, (pid, prob, note)
        out.append(pid)
    assert len(ok) >= 18 and all("no projectiles yet" in w for _, w in refused), refused
    return "%d presets x 600 frames: 0 differences (%d refused: they shoot)" % (len(ok), len(refused))


def t_m3diffgen(count=300, frames=600):
    from .. import enemyai as EA
    from . import aicomp, aidiff
    rnd = random.Random(11)
    seen_ops = set()
    n = budget = 0
    progs = []
    for i in range(count):
        prog = aicomp.compile(aidiff.gen_script(rnd))
        seen_ops |= {op for _, op, _, _ in prog.ins}
        fr, prob, note = aidiff.run(prog, frames, i)
        assert prob is None, (i, prob)
        budget += note == "budget"
        n += fr
        progs.append(prog)
    missing = set(EA.OPS) - seen_ops - {"SHOOT", "SPAWN", "ATTACK_OWN", "POP", "EXT"}   # (EXT: refused, format 2)
    assert not missing, missing
    # a long script: its step is over 30 000 bytes, so the far-branch form is used; still no difference
    from .ppcasm import Module
    big = "state a:\n" + "".join("    if dx(player) > %d:\n        v%d = v%d + %d * dy(player)\n"
                                  % (100000 + i, i % 30, i % 30, i) for i in range(400)) + "    v31 = v31 + 1\n    wait 0.1\n"
    bp = aicomp.compile(big)
    assert aicomp.emit(Module(), bp), "the far-branch form was not chosen"
    fr, prob, note = aidiff.run(bp, 120, 3)
    assert prob is None and note is None, (prob, note)
    # the frame budget: loops with no wait (a counted one that ends, then a wait, then one that never ends), the
    # counters within the documented difference, everything else exact; a wrong budget is caught
    budp = aicomp.compile(aidiff.BUDGET_SCRIPT)
    cnt = {1, 3}   # (i and k)
    bfr, prob, sv, so = aidiff.run_budget(budp, 60, cnt)
    assert prob is None, prob
    assert sv["state"] == so["state"] == 1 and sv["vars"][1] == so["vars"][1] == 1000.0, (sv, so)
    assert sv["vars"][0] == so["vars"][0] == 1.0 and sv["vars"][2] == so["vars"][2] == 1.0, (sv, so)
    assert 1000 < sv["vars"][3] <= so["vars"][3], (sv, so)
    aicomp.BUDGET = 2 * EA.OPS_PER_FRAME
    try:
        bad = aidiff.run_budget(budp, 10, cnt)[1]
    finally:
        aicomp.BUDGET = EA.OPS_PER_FRAME
    assert bad and "counter" in bad, "the budget check missed a doubled budget"
    # two deliberate compiler bugs must be caught
    caught = []
    for what, patch, undo in (("<= compiled as <", lambda: aicomp.CMP.__setitem__("<=", ["lt"]),
                               lambda: aicomp.CMP.__setitem__("<=", ["lt", "eq"])),
                              ("min and max swapped", lambda: aicomp.FUNC_NAMES.reverse(),
                               lambda: aicomp.FUNC_NAMES.reverse())):
        patch()
        try:
            hits = 0
            for i, prog in enumerate(progs[:120]):
                if aidiff.run(prog, 300, i)[1]:
                    hits += 1
        finally:
            undo()
        assert hits, "the differential test missed: " + what
        caught.append("%s (%d scripts)" % (what, hits))
    return ("%d scripts, %d frames compared, 0 differences (%d stopped by the VM's frame budget); every instruction kind "
            "ran; a %d-byte script in the far-branch form agrees; the frame budget %d frames within its documented "
            "difference (k: VM %d, compiled %d), a doubled budget caught; caught on purpose: %s"
            % (count, n, budget, len(bp.code), bfr, sv["vars"][3], so["vars"][3], ", ".join(caught)))


def t_m3lib():
    from .. import aiscenarios as A
    from .. import enemyai as EA
    from . import ailib, aidiff, harness, m3world
    out = []
    r = A.build("flat")
    x, fl = r["enemy"]["x"], r["enemy"]["floor"]

    def world(src, player=None, face=-1, room=r, x0=None, y0=None):
        prog = _prog(src)
        xex, info = aidiff.build(prog)
        g = room if isinstance(room, A.Grid) else A.grid_of(room)
        xx = x0 if x0 is not None else room["enemy"]["x"]
        return m3world.World(xex, room, xx, (y0 if y0 is not None else g.surface(int(xx)) - 1), face=face,
                             player=player), info
    P = (x - 200, fl - 21)
    w, _ = world("state a:\n    move toward player 1\n", P)
    fr = w.run(60)
    assert abs(fr[-1].vx + 60) < 1e-3 and fr[-1].flip == 0 and fr[-1].ai["dir"] == -1 and abs(fr[-1].x - (x - 59)) < 1.5
    w, _ = world("state a:\n    move away player 1\n", P)
    fr = w.run(60)
    assert abs(fr[-1].vx - 60) < 1e-3 and fr[-1].flip == 2 and fr[-1].ai["dir"] == 1
    w, _ = world("state a:\n    move toward player 2\n", (x - 1, fl - 21))
    assert abs(w.run(5)[-1].vx) < 1e-6, "toward: within sp + 1 px it stops"
    w, _ = world("state a:\n    face right\n    move forward 2\n")
    fr = w.run(60)
    assert abs(fr[-1].vx - 120) < 1e-3 and fr[-1].flip == 2
    w, _ = world("state a:\n    move forward 9\n")
    assert abs(w.run(3)[-1].vx + ailib.STEP_CAP) < 0.01, "the step cap"
    w, _ = world("state a:\n    turn\n    wait 1\n    turn\n    wait 1\n")
    fr = w.run(90)
    assert fr[0].ai["dir"] == 1 and fr[70].ai["dir"] == -1
    w, _ = world("state a:\n    face player\n", P, face=1)
    assert w.run(2)[-1].ai["dir"] == -1
    w, _ = world("state a:\n    face away\n", P, face=-1)
    assert w.run(2)[-1].ai["dir"] == 1
    w, _ = world("state a:\n    face player\n", None, face=1)
    assert w.run(2)[-1].ai["dir"] == 1, "face player with no player keeps the facing"
    out.append("moves, step cap, face, turn")
    for h in (16, 48, 96):
        w, _ = world("state a:\n    jump %d\n    wait 5\n" % h)
        fr = w.run(150)
        rise = fr[0].y - min(f.y for f in fr)
        assert abs(rise - h) <= 1.5, (h, rise)
        assert 0 <= fr[-1].y - fr[0].y < 2.0 and not fr[-1].air   # (it lands within the floor push: as the game)
    for h, vx in ((48, 0.0), (100, 120.0), (5, 400.0), (1700, 0.0), (300, 470.0)):
        xex, info = aidiff.build(_prog("state a:\n    move stop\n"))
        m = harness.Module(xex)
        m.cpu.r[1] = harness.STACK - 0x100
        m.cpu.call(info["symbols"]["ai_jump_speed"], fargs=(h, vx), limit=5_000_000)
        want = EA.jump_speed(h, 1.0, vx)
        assert abs(m.cpu.f[1] - want) < 1e-6 * max(1, want), (h, vx, m.cpu.f[1], want)
    out.append("jump 16/48/96 px rise within 1.5 px; jump_speed equals hodai_game.h's rule")
    w, _ = world("state a:\n    walls off\n    gravity on\n")
    fr = w.run(40)
    assert not fr[-1].ai["collide"] and fr[-1].ai["box"] == 0 and fr[-1].y > fr[0].y + 20, "walls off: it falls"
    w, _ = world("state a:\n    walls off\n    wait 0.2\n    walls on\n    wait 9\n")
    fr = w.run(60)
    assert fr[-1].ai["collide"] and fr[-1].ai["box"] == 1, "walls on: the box again"
    w, _ = world("state a:\n    gravity off\n    move fly toward player 1\n", (x - 200, fl - 120))
    fr = w.run(60)
    assert fr[-1].ai["gravity553"] == 0 and fr[-1].vy < -10 and fr[-1].vx < -40, fr[-1]
    w, _ = world("state a:\n    gravity off\n    move hover 1\n")
    assert w.run(10)[-1].vx == 0 and w.run(1)[-1].vy == 0
    out.append("walls off/on, gravity off, fly, hover")
    w, _ = world("state a:\n    attack 3\n    wait 5\n")
    w.m.mem.w8(w.m.obj + ailib.DESCR_OFF, 1)   # (a box off before the attack: on for 0.6 s, then off again)
    fr = w.run(50)
    assert fr[0].anim == 3 and fr[1].ai["descr"] == 0 and fr[30].ai["descr"] == 0 and fr[40].ai["descr"] == 1
    w, _ = world('state a:\n    say "hello"\n    say "x"\n    wait 9\n')
    fr = w.run(3)
    assert fr[-1].ai["sayn"] == 2 and fr[-1].ai["say"] == 1
    w, _ = world("state a:\n    leash 40\n    move forward 1\n")
    fr = w.run(200)
    assert abs(fr[-1].x - (x - 40)) < 1.5 and fr[-1].vx == 0
    out.append("attack box 0.6 s, say, leash")
    # patrol: turns at the wall and at the ledge
    for sc in ("wall", "ledge"):
        rr = A.build(sc)
        w, _ = world("state a:\n    move patrol 0.6\n", room=rr)
        fr = w.run(500)
        turns = sum(1 for a, b in zip(fr, fr[1:]) if a.ai["dir"] != b.ai["dir"])
        assert turns >= 1 and not any(f.air for f in fr), (sc, turns)
    w, _ = world("state a:\n    move forward 1\n    wait 1\n    move home 1\n    wait 9\n")
    fr = w.run(200)
    assert abs(fr[-1].x - x) < 2 and fr[-1].vx == 0
    out.append("patrol turns at a wall and a ledge; home")
    # sensors against the truth (set position, target, HP; call each sensor directly)
    w, info = world("state a:\n    move stop\n", P)
    w.run(2)
    m, sym = w.m, info["symbols"]
    rnd = random.Random(2)
    for _ in range(200):
        ex, ey = rnd.uniform(100, 700), rnd.uniform(900, 1007)
        tx, ty = rnd.choice([(0.0, 0.0), (rnd.uniform(0, 800), rnd.uniform(850, 1010))])
        hp, hpm = rnd.uniform(0, 40), rnd.choice([0.0, 40.0])
        d = rnd.choice([-1, 1])
        for off, v in ((164, ex), (168, ey), (156, tx), (160, ty), (488, hp), (492, hpm)):
            m.mem.wf32(m.obj + off, v)
        m.mem.w32(m.obj + ailib.F_DIR, d)
        m.mem.w8(m.obj + 67, rnd.choice([0, 1]))
        f32 = lambda off: m.mem.f32(m.obj + off)   # noqa: E731
        X, Y, TX, TY = f32(164), f32(168), f32(156), f32(160)
        hx, hy = w.f64(ailib.AI_HOMEX), w.f64(ailib.AI_HOMEY)
        t = TX != 0 or TY != 0
        truth = {0: math.sqrt((TX - X) ** 2 + (TY - Y) ** 2) if t else 1e6, 1: math.sqrt((hx - X) ** 2 + (hy - Y) ** 2),
                 2: TX - X if t else 0.0, 3: hx - X, 4: TY - Y if t else 0.0, 5: hy - Y,
                 6: 1.0 if t and (TX - X) * d > 0 else 0.0, 7: 0.0 if m.mem.u8(m.obj + 67) else 1.0,
                 10: f32(488), 11: (100.0 * f32(488) / f32(492)) if f32(492) > 0 else 0.0,
                 12: w.f64(ailib.AI_TIME) - w.f64(ailib.AI_ENTERED), 14: 1.0 if t else 0.0}
        for sid, want in truth.items():
            m.cpu.r[1] = harness.STACK - 0x100
            m.cpu.call(sym["ai_s%d" % sid], m.obj)
            assert m.cpu.f[1] == want, (sid, m.cpu.f[1], want)
    out.append("sensors 0-7, 10-12, 14 equal the truth (200 states)")
    # 13 anim_done: the parts list (+696 begin, +700 end); part 0's byte +40 is set when its animation has ended
    pb, pe = m.mem.u32(m.obj + 696), m.mem.u32(m.obj + 700)
    part = harness.STACK - 0x80000   # (a fake part 0 in the stack's unused low end)
    for begin, end, flag, want in ((part, part + 4, 1, 1.0), (part, part + 4, 0, 0.0), (part, part + 4, 0x80, 1.0),
                                   (part, part, 1, 0.0), (part + 4, part, 1, 0.0)):
        m.mem.w32(m.obj + 696, begin)
        m.mem.w32(m.obj + 700, end)
        m.mem.w8(begin + 40, flag)
        m.cpu.r[1] = harness.STACK - 0x100
        m.cpu.call(sym["ai_s13"], m.obj)
        assert m.cpu.f[1] == want, (hex(begin), hex(end), flag, m.cpu.f[1], want)
    m.mem.w32(m.obj + 696, pb)
    m.mem.w32(m.obj + 700, pe)
    out.append("sensor 13 (anim_done) equals the truth: flag set / clear, empty and reversed parts lists")
    w.calls["rand"] = 0
    m.cpu.r[1] = harness.STACK - 0x100
    m.cpu.call(sym["ai_random01"], m.obj)
    assert w.calls["rand"] == 1 and 0 <= m.cpu.f[1] < 1 and m.cpu.f[1] * 65536 == int(m.cpu.f[1] * 65536)
    out.append("random01 through the exe's RandInt")
    return "; ".join(out)


def t_m3example():
    from .. import aiscenarios as A
    from . import m3, m3world
    xex, info, _ = m3.build_xex()
    g = A.Grid(m3.level_cells())
    names = {n: i for i, n in enumerate(["patrol", "pace", "notice", "chase", "run", "bite", "rest", "decide", "home",
                                          "trot"])}
    out = []
    # A on the open floor
    x0 = m3.SNORTS[1][0]
    w = m3world.World(xex, g, x0, g.surface(x0) - 1, face=-1, player=(160, 987))
    fr = w.run(600)
    assert {f.ai["state"] for f in fr[5:]} == {names["pace"]} and max(abs(f.x - x0) for f in fr) < 100
    w.player = (x0 - 140, 987)
    fr = w.run(240)
    seen = [f.ai["state"] for f in fr]
    for s in ("notice", "run", "bite", "rest"):
        assert names[s] in seen, s
    assert fr[-1].ai["sayn"] >= 1 and any(f.anim == m3.ANIM_BITE for f in fr) and any(f.anim == m3.ANIM_RUN for f in fr)
    w.player = (200, 987)
    fr = w.run(900)
    seen = [f.ai["state"] for f in fr]
    assert names["trot"] in seen and fr[-1].ai["state"] == names["pace"] and abs(fr[-1].x - x0) < 100
    out.append("A: paces, notices, chases, bites, rests, trots home and paces again")
    # P in its pen: it chases to the block and stays inside
    xp = m3.SNORTS[0][0]
    w = m3world.World(xex, g, xp, g.surface(xp) - 1, face=-1, player=(m3.PEN[0] * 16 - 8, 987))
    fr = w.run(900)
    lo, hi = m3.PEN[0] * 16 + 16, m3.PEN[1] * 16
    assert all(lo <= f.x <= hi for f in fr) and not any(f.air for f in fr)
    assert min(f.x for f in fr[-300:]) < lo + 14, "it should come to the block nearest the player"
    out.append("P stays in its pen (x %d-%d), at the block by the player" % (min(f.x for f in fr), max(f.x for f in fr)))
    # B on the platform: the player below never draws it off; standing on it, it chases and rests at the edge
    xb = m3.SNORTS[2][0]
    top = g.surface(xb)
    w = m3world.World(xex, g, xb, top - 1, face=1, player=(m3.PLAT[0] * 16 - 60, 987))
    fr = w.run(600)
    assert not any(f.air for f in fr) and all(abs(f.y - (top - 1)) < 1 for f in fr)
    w.player = (m3.PLAT[0] * 16 + 40, top - 21)
    fr = w.run(900)
    assert not any(f.air for f in fr) and min(f.x for f in fr) >= m3.PLAT[0] * 16, "it fell off the platform"
    out.append("B never leaves its platform (x %d-%d)" % (min(f.x for f in fr), max(f.x for f in fr)))
    return "; ".join(out)


def t_m3module():
    from . import harness, m1, m2, m2world, m3, xexcheck, ailib
    from .selftest import _m1_xex
    xex, info, how = m3.build_xex()
    assert not xexcheck.check(xex, [a for _, a, _ in info["funcs"]])
    sub = ppcasm.check_subset(info["text"], info["text_at"])
    assert not sub, sub[:5]
    rep = harness.run(xex, m3.expect(), services=m2world.no_stage_services())
    prog = m3.program()
    assert rep["object_size"] == prog.obj_size == (ailib.AI + ailib.area_size(prog.nvars, prog.neverys) + 15) & ~15
    for s in (2, 3, 7, 32, 81):
        assert how[s] == "hand", s
    m1x, _, _ = _m1_xex()
    for name, x in ((m1.NAME, m1x), (m2.NAME, m2.build_xex()[0])):
        stored = os.path.join(library.ROOT, "projects", "enemymods", name, "own", name + ".xex")
        assert not os.path.exists(stored) or open(stored, "rb").read() == x, "the %s build changed" % name
    stored = os.path.join(library.ROOT, "projects", "enemymods", m3.NAME, "own", m3.NAME + ".xex")
    same = os.path.exists(stored) and open(stored, "rb").read() == xex
    return ("XEX %d bytes, %d functions, %d code bytes, checks and subset clean; object %d bytes (%d states, %d variables, "
            "%d every timers); harness: %s; M1 / M2 builds unchanged%s"
            % (len(xex), len(info["funcs"]), len(info["text"]), prog.obj_size, len(prog.starts), prog.nvars,
               prog.neverys, ", ".join(rep["steps"]), "; the stored M3 build is this one" if same else ""))


def t_m3codegen():
    from . import m3
    from .selftest import codegen_report
    xex, info, _ = m3.build_xex()
    done = []
    for prof in ("dojutsu", "harmonyrecomp"):
        w = os.path.join(library.ROOT, "work", "enemy_modules", prof, m3.NAME)
        log = os.path.join(w, "codegen.log")
        if not os.path.exists(log):
            continue
        assert open(os.path.join(w, m3.NAME + ".dll"), "rb").read() == xex, "%s: the build is of an older XEX" % prof
        probs = codegen_report(log, m3.IMAGE_BASE, info["image_size"])
        assert not probs, (prof, probs[:5])
        assert "done   %s.dll" % m3.NAME in open(log, encoding="utf-8", errors="replace").read()
        gen = os.path.join(w, "generated", m3.NAME.lower())
        src = "".join(open(os.path.join(gen, f), encoding="utf-8", errors="replace").read()
                      for f in os.listdir(gen) if f.endswith(".cpp"))
        missing = [a for _, a, _ in info["funcs"] if ("%08X" % a) not in src]
        assert not missing, (prof, ["%08X" % a for a in missing[:5]])
        lib = os.path.join(library.ROOT, "projects", "enemymods", m3.NAME, prof, "harmonyrecomp_%s.dll" % m3.NAME)
        assert os.path.exists(lib), "%s: no host library" % prof
        mj = json.load(open(os.path.join(os.path.dirname(lib), "%s.%s.json" % (m3.NAME, prof)), encoding="utf-8"))
        import hashlib
        assert mj.get("xex_sha256") == hashlib.sha256(xex).hexdigest(), "%s: the module records another XEX" % prof
        done.append("%s: 0 problems in our range, %d functions generated, host library %d bytes"
                    % (prof, len(info["funcs"]), os.path.getsize(lib)))
    return "; ".join(done) if done else "SKIPPED (M3's modules were not built here)"


def _built_package(level, tmp):
    from .. import build_package
    project = level
    if isinstance(level, str):
        with open(level, encoding="utf-8") as f:
            project = json.load(f)
    return project, build_package.build(project, install=False, out_dir=tmp)


def t_m3package():
    from . import m3, ownkind
    from .. import build_package, chapterpack, customenemies as ce, enemyproxy
    if not ce.module_profiles(m3.NAME):
        return "SKIPPED (M3's modules were not built here)"
    tmp = tempfile.mkdtemp(dir=os.path.join(library.ROOT, "work"))
    try:
        project, res = _built_package(m3.level(), tmp)
        dst = res["path"]
        recipe = json.load(open(os.path.join(dst, *ce.RECIPE.split("/")), encoding="utf-8"))
        e = recipe["enemies"][0]
        assert e["base"] == "own" and e["ai"]["mode"] == "replace" and e["own"]["profiles"] == ["dojutsu", "harmonyrecomp"]
        st = os.path.join(dst, "data", "enemy", "own", m3.NAME.lower())
        info = ownkind.read_store(st)
        assert info["ai_sha256"] == ownkind.ai_sha(e["ai"])
        assert chapterpack.recipe_format(dst) == chapterpack.FORMAT_OWN
        out = ce.finalize(dst, 19, library.CONTENT)
        gn = ce.clone_game_name(m3.NAME, 19)
        assert out[0]["own"] and out[0]["game_name"] == gn
        x = open(os.path.join(dst, "dll", "enemy", gn + ".dll"), "rb").read()
        assert x == open(os.path.join(st, m3.NAME + ".xex"), "rb").read()
        # a level whose AI changed after the build is refused until it is built again
        p2 = json.loads(json.dumps(project))
        p2["custom_enemies"][0]["ai"]["script"] = m3.SCRIPT.replace("move patrol 0.6", "move patrol 0.7")
        try:
            build_package.build(p2, install=False, out_dir=os.path.join(tmp, "b2"))
            raise AssertionError("a changed AI was accepted")
        except Exception as ex:   # noqa: BLE001
            assert "build it again" in str(ex), ex
        # a shot in its AI is refused when the level is checked
        p3 = json.loads(json.dumps(project))
        p3["custom_enemies"][0]["ai"]["script"] = 'state a:\n    shoot "fireball"\n'
        try:
            ce.check_project(p3) if hasattr(ce, "check_project") else ce._check_project(p3)
            raise AssertionError("a shot was accepted")
        except ce.CustomEnemyError as ex:
            assert "no projectiles yet" in str(ex), ex
        market = os.path.join(tmp, "market")
        os.makedirs(market)
        shutil.copytree(dst, os.path.join(market, "HoDEditor_19"))
        exe = os.path.join(library.ROOT, "runtime", "release", "HarmonyRecomp-windows-amd64", "harmonyrecomp.exe")
        if os.path.exists(exe):
            lib = enemyproxy.package_modules(market, "dojutsu")[0][2]
            old = enemyproxy.approved
            enemyproxy.approved = lambda: {enemyproxy._sha(lib): os.path.basename(lib)}
            try:
                plan = enemyproxy.plan(exe, market)
            finally:
                enemyproxy.approved = old
            assert [i["name"] for _, i, _ in plan["modules"]] == [m3.NAME] and not plan["problems"], plan["problems"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return "built (AI recorded), finalized for package 19 as %s, a changed AI and a shot refused, the proxy plan clean" % gn


def t_s1own():
    """Two builds of the same own enemy (Gloop: same name and address) installed in two levels."""
    from . import m1, ownkind
    from .. import customenemies as ce, enemyproxy
    if not ce.module_profiles(m1.NAME):
        return "SKIPPED (M1's modules were not built here)"
    tmp = tempfile.mkdtemp(dir=os.path.join(library.ROOT, "work"))
    out = []
    try:
        project, res = _built_package(m1.LEVEL, tmp)
        dst = res["path"]
        market = os.path.join(tmp, "market")
        os.makedirs(market)
        a = os.path.join(market, "HoDEditor_18")
        shutil.copytree(dst, a)
        ce.finalize(a, 18, market)
        # the same build in a second level: fine
        b = os.path.join(market, "HoDEditor_20")
        shutil.copytree(dst, b)
        ce.finalize(b, 20, market)
        # another build (a different XEX for the same name and address) in a third level: refused on install
        c = os.path.join(tmp, "HoDEditor_17")
        shutil.copytree(dst, c)
        st = os.path.join(c, "data", "enemy", "own", m1.NAME.lower())
        xp = os.path.join(st, m1.NAME + ".xex")
        x = bytearray(open(xp, "rb").read())
        x[-1] ^= 0xFF
        open(xp, "wb").write(bytes(x))
        info = ownkind.read_store(st)
        import hashlib
        info["sha256"][m1.NAME + ".xex"] = hashlib.sha256(bytes(x)).hexdigest()
        json.dump(info, open(os.path.join(st, "own.json"), "w", encoding="utf-8"))
        try:
            ce.finalize(c, 17, market)
            raise AssertionError("a package whose modules are from another build was installed")
        except ce.CustomEnemyError as ex:
            assert "another build" in str(ex), ex
        out.append("its own modules from another build: refused")
        for prof in ("dojutsu", "harmonyrecomp"):   # (its modules said to be from this build: then the other level is the clash)
            jp = ownkind.module_json(os.path.join(c, ce.MODULES_DIR, prof), m1.NAME, prof)
            mj = json.load(open(jp, encoding="utf-8"))
            mj["xex_sha256"] = info["sha256"][m1.NAME + ".xex"]
            json.dump(mj, open(jp, "w", encoding="utf-8"))
        try:
            ce.finalize(c, 17, market)
            raise AssertionError("two builds of one enemy were installed together")
        except ce.CustomEnemyError as ex:
            assert "different build" in str(ex), ex
        out.append("a second build of the same enemy: refused on install")
        # the proxy's plan with both builds installed anyway (copied in by hand): the later one is flagged
        exe = os.path.join(library.ROOT, "runtime", "release", "HarmonyRecomp-windows-amd64", "harmonyrecomp.exe")
        if os.path.exists(exe):
            gn = ce.clone_game_name(m1.NAME, 20)
            bx = os.path.join(b, "dll", "enemy", gn + ".dll")
            y = bytearray(open(bx, "rb").read())
            y[-1] ^= 0xFF
            open(bx, "wb").write(bytes(y))
            libs = [l for _, _, l in enemyproxy.package_modules(market, "dojutsu")]
            old = enemyproxy.approved
            enemyproxy.approved = lambda: {enemyproxy._sha(l): os.path.basename(l) for l in libs}
            try:
                plan = enemyproxy.plan(exe, market)
            finally:
                enemyproxy.approved = old
            assert "HoDEditor_20" in plan["unusable"] and "HoDEditor_18" not in plan["unusable"], plan
            assert any("another build of the same enemy" in p for p in plan["why"]["HoDEditor_20"]), plan["why"]
            out.append("the proxy plan flags the level with the other build")
            # and a clone's module is never asked (no own entry): unchanged behaviour
            open(bx, "wb").write(bytes(y[:-1] + bytes([y[-1] ^ 0xFF])))
            enemyproxy.approved = lambda: {enemyproxy._sha(l): os.path.basename(l) for l in libs}
            try:
                plan = enemyproxy.plan(exe, market)
            finally:
                enemyproxy.approved = old
            assert not plan["unusable"] and not plan["problems"], plan["problems"]
            out.append("identical builds in two levels: fine")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return "; ".join(out)


TESTS = ["m3ppcasm", "m3fmod", "m3check", "m3diffpre", "m3diffgen", "m3lib", "m3example", "m3module", "m3codegen",
         "m3package", "s1own"]


if __name__ == "__main__":
    import sys
    from . import selftest
    sys.exit(selftest.main(sys.argv[1:] or TESTS))
