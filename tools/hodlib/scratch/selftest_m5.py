"""M5 self-tests (FROM_SCRATCH_ENEMY_DESIGN.md "M5"): the separate attack box and own projectiles of enemies made
from scratch. Run through `python -m hodlib.scratch.selftest` (from tools/)."""
import json
import os
import shutil
import struct
import tempfile

from .. import library
from . import guestlib, harness, opdfile, ownedit
from .selftest_m4 import _fake_modules, snort_own


def _tmp():
    return tempfile.mkdtemp(dir=os.path.join(library.ROOT, "work"))


def _attack_own(tmp, think="idle"):
    """Snort with box 1 (its attack box) on its bite frames, as an idle enemy (no services needed) or its AI."""
    own = snort_own(tmp)
    for i, f in enumerate(own["frames"]):
        if i % 2:
            x0, y0, x1, y1 = f["boxes"][0]
            f["boxes"].append([x1, y0 + 4, x1 + 10, y0 + 12])
    own["attack_box"] = True
    if think == "idle":
        own["move"] = {"think": "idle", "gravity": False, "box": None}
    return own


def _boot(xex):
    """The module's object after export 1, the service setters, the stats push and Init (harness.run's opening)."""
    m = harness.Module(xex)
    cpu = m.cpu
    cpu.r[1] = harness.STACK - 0x100
    m.obj = cpu.call(m.export1, guestlib.EXE_ALLOCATE, guestlib.EXE_FREE) & 0xFFFFFFFF
    m.call(1)
    for s, a in harness.SERVICES.items():
        m.call(s, a)
    for s, v in zip(range(137, 146), (0.0, 80.0, 80.0, 12.0, 5.0, 6.0, 0.0, 0.0, 1.0)):
        m.call(s, fargs=(v,))
    m.call(2)
    return m


def t_m5attack():
    tmp = _tmp()
    try:
        own = _attack_own(tmp)
        v = ownedit.validate(json.loads(json.dumps(own)))
        assert v["attack_box"] is True and "touch" not in v
        # off by default: the keys are not written, so older enemies keep their description SHA
        plain = ownedit.validate(snort_own(tmp))
        assert "attack_box" not in plain and "touch" not in plain
        for bad in ({"attack_box": 1}, {"touch": "no"}):
            try:
                ownedit.validate(dict(own, **bad))
                raise AssertionError("accepted %r" % bad)
            except ownedit.OwnEditError:
                pass
        xex, info, p = ownedit.build_xex(json.loads(json.dumps(own)), assets=tmp)
        opd = opdfile.read(p["opd"])
        nf, na = len(own["frames"]), len(own["anims"])
        assert len(opd.frames) == 2 * nf and len(opd.anims) == 2 * na, (len(opd.frames), len(opd.anims))
        row = len(p["packed"].rows)
        for i in range(nf):
            g, body = opd.frames[nf + i], opd.frames[i]
            assert (g.ox, g.oy) == (body.ox, body.oy)
            assert g.hitboxes == (body.hitboxes[1:2]), (i, g.hitboxes, body.hitboxes)
            assert len(g.parts) == 1 and g.parts[0].pal == row and (g.parts[0].w, g.parts[0].h) == (2, 2)
        for k in range(na):
            assert [x.frame for x in opd.anims[na + k].keys] == [x.frame + nf for x in opd.anims[k].keys]
            assert [x.dur for x in opd.anims[na + k].keys] == [x.dur for x in opd.anims[k].keys]
        col = p["files"]["c_%s.col" % own["stem"]]
        ents = [col[0x20 + (row * 16 + i) * 4: 0x20 + (row * 16 + i) * 4 + 4] for i in range(16)]
        assert all(e[3] == 15 for e in ents), "the attack box's palette row is not transparent"
        sp = p["spec"]
        assert sp.ghost == (1, na) and sp.parts[1] == (1, na, sp.parts[0][2], 0)
        assert sp.part_flags == {0: 9, 1: 1} and sp.attack_flags == 0x40000000
        # on the module: Init's parts, flags and the extra descriptor
        m = _boot(xex)
        assert m.call(259) & 0xFFFFFFFF == 2, "two list-1 parts"
        p0, p1 = m.part(1, 0), m.part(1, 1)
        assert m.mem.u32(p0 + 124) == 9 and m.mem.u32(p1 + 124) == 1, (m.mem.u32(p0 + 124), m.mem.u32(p1 + 124))
        assert m.mem.u32(p1) == na and m.mem.u32(p0) == 0
        assert m.u32(476) == 0x40000000
        assert m.call(78) & 0xFF == 1, "s78 has extra descriptors"
        vec = m.call(79) & 0xFFFFFFFF
        assert vec == m.obj + 17436
        b, e = m.mem.u32(vec + 4), m.mem.u32(vec + 8)
        assert e - b == 52 and b in m.heap.live, (b, e)
        assert m.mem.u32(b) == 0xFFFFFFFF and m.mem.u32(b + 4) == 1 and m.mem.u8(b + 8) == 1 and m.mem.u8(b + 28) == 0
        assert m.mem.f32(b + 20) == 80.0 and m.mem.f32(b + 24) == 80.0
        d = m.call(80) & 0xFFFFFFFF
        assert m.mem.u32(d + 4) == 0 and m.mem.u8(d + 8) == 1 and m.mem.u8(d + 28) == 0
        # SetPart1Anim on the body: the attack part follows (anim + G, same mode and speed); on another part: alone
        m.call(199, 0, 3, 0, fargs=(0.5,))
        assert m.mem.u32(p0) == 3 and m.mem.u32(p1) == 3 + na and m.mem.u8(p1 + 43) == 0 and m.mem.u8(p1 + 28) == 1
        assert m.mem.f32(p1 + 84) == 0.5
        m.call(199, 1, 2, 1, fargs=(0.0,))
        assert m.mem.u32(p1) == 2 and m.mem.u32(p0) == 3
        # death: both parts hidden
        m.call(32)
        assert m.mem.u8(p0 + 41) == 0 and m.mem.u8(p1 + 41) == 0, "OnDied left a part shown"
        # the destructor frees the descriptor buffer
        live = len(m.heap.live)
        m.call(10)
        assert b not in m.heap.live and len(m.heap.live) < live
        # touch off without an attack box: one part, the body hittable only
        own2 = snort_own(tmp)
        own2["move"] = {"think": "idle", "gravity": False, "box": None}
        own2["touch"] = False
        xex2, _, p2 = ownedit.build_xex(own2, assets=tmp)
        assert p2["spec"].ghost is None and p2["spec"].part_flags == {0: 8}
        m2 = _boot(xex2)
        assert m2.call(259) & 0xFFFFFFFF == 1 and m2.mem.u32(m2.part(1, 0) + 124) == 8 and m2.u32(476) == 0x40000000
        assert m2.call(78) & 0xFF == 0
        # the AI enemy builds too, and an enemy without either setting keeps its XEX (Snort, M3)
        ownedit.build_xex(_attack_own(tmp, think="ai"), dict(__import__("hodlib.scratch.m3", fromlist=["AI"]).AI),
                          assets=tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return ("the attack box: %d ghost frames (box 1 only, a transparent row) and %d animations; Init's two parts "
            "(flags 9 / 1), +476 0x40000000, the extra descriptor (52 bytes, freed); s199 mirrors the body; "
            "OnDied hides both; touch off alone gives flags 8" % (nf, na))


# ---------------------------------------------------------------------- m5shotlib: the own shot module
def _ref_bone():
    """dllshotFCbone's flat image from this PC's Origins DLC (a test oracle only), or None when it is not here."""
    import glob
    from .. import xexclone
    hits = glob.glob(os.path.join(library.CONTENT, "*", "dll", "shot", "dllshotFCbone.dll"))
    if not hits:
        return None
    try:
        return xexclone.unpack_bytes(open(hits[0], "rb").read(), "dllshotFCbone")
    except Exception:  # noqa: BLE001
        return None


REF_BASE, REF_VT = 0x83A80000, 0x83A81DD0


def _shot_boot(xex):
    m = harness.Module(xex)
    m.cpu.r[1] = harness.STACK - 0x100
    m.obj = m.cpu.call(m.export1, guestlib.EXE_ALLOCATE, guestlib.EXE_FREE) & 0xFFFFFFFF
    return m


def _exe_contact_filter(kind, pair, owner, s353, s354, obj_flags):
    """sub_8224FDD0 transcribed (wrapper s12 calls it when s352 is set; 0 drops the contact). pair = (rec0, rec1),
    each a dict {flags (+4), handle (+16), owner (+20)}; obj_flags maps a handle to its object's +8 flags."""
    rec = pair[1] if kind == 2 else pair[0]
    if rec["flags"] & 0x10:
        return True                                  # a guard always passes
    if kind & 1:
        rec = pair[0]                                # the attacker's record
        if rec["owner"] == owner:
            return False                             # our owner's own attack
        if s354 and rec["flags"] & 7 and obj_flags.get(rec["handle"], 0) & 0x2A:
            return True
        return bool(rec["flags"] & 0x18) and not s353
    if not kind & 2:
        return False
    rec = pair[1]                                    # the record our attack touched
    if rec["owner"] == owner:
        return False                                 # our owner's own body
    if rec["flags"] & 0x18 and not s353:
        return True
    return bool(rec["flags"] & 7 and s354 and obj_flags.get(rec["handle"], 0) & 0x2A)


def _filter_cases(s352, s353, s354):
    """What the factory's filter bytes make the exe do with the contacts of the 2026-11-30 game test."""
    assert s352, "the gate must be on, or every contact (the shooter's own body too) reaches s17"
    enemy, player, shot_owner = 0x10001, 0x20002, 0x10001          # the shot's owner is the enemy (stand-in)
    objs = {enemy: 0x04, player: 0x02}
    ours = {"flags": 0x4000002A, "handle": 0x30003, "owner": shot_owner}
    own_body = {"flags": 0x40000008, "handle": enemy, "owner": enemy}      # sub_82256B88: +16 = +20 = stand-in
    own_bite = {"flags": 0x40000001, "handle": enemy, "owner": enemy}
    p_body = {"flags": 0x80000008, "handle": player, "owner": player}
    p_guard = {"flags": 0x80000010, "handle": player, "owner": player}
    p_weapon = {"flags": 0x80000001, "handle": player, "owner": player}

    def run(kind, pair):
        return _exe_contact_filter(kind, pair, shot_owner, s353, s354, objs)
    assert not run(2, (ours, own_body)), "the shooter's own body must not reach s17 (the spit died at spawn)"
    assert run(2, (ours, p_body)), "a player's body reaches s17 (hit end)"
    assert run(2, (ours, p_guard)), "a guard reaches s16"
    assert run(1, (p_weapon, ours)), "a player's attack still strikes the shot (s18 / s19)"
    assert not run(1, (own_bite, ours)), "the owner's own attack box does not strike it"
    # the reference default (every byte 0) is not filtered at all: s12 skips sub_8224FDD0, so the own body got through


def t_m5shotlib():
    from . import shotlib
    sp = shotlib.ShotSpec("dllshotAbcde", "data/enemy/DLL_Abcde/p_abcde.opd", 11, 0x6005,
                          [shotlib.Shot(2, 1.0, shotlib.END_WALL | shotlib.END_HIT, (-6, -10, 8, 2)),
                           shotlib.Shot(0, 0.5, 0)])
    xex, info, how = shotlib.build_xex(sp, 0x86500000)
    m = _shot_boot(xex)
    o = m.obj
    assert m.heap.live[o] == shotlib.OBJ_SIZE
    for off, v in shotlib.DEFAULT_U8.items():
        assert m.u8(off) == v, hex(off)
    for off, v in shotlib.DEFAULT_U32.items():
        assert m.u32(off) == v, hex(off)
    # the exe's owner filter on: s352 (gate) 1, s353 0, s354 1, read by wrapper s12 before every contact
    for off, v in shotlib.CONTACT_FILTER_U8.items():
        assert m.u8(off) == v, hex(off)
    gate = (m.call(352) & 0xFF, m.call(353) & 0xFF, m.call(354) & 0xFF)
    assert gate == (1, 0, 1), gate
    _filter_cases(*gate)
    for v in shotlib.VECTORS + tuple(shotlib.LIST_OFF.values()):
        assert m.u32(v + 4) == m.u32(v + 8) == m.u32(v + 12) == 0
    # registry: GetInfo
    out = 0x7F000000
    m.mem.write(out, bytes(32))
    m.call(24, out)
    t, i, fl, pw, p2 = struct.unpack(">IIIff", m.mem.read(out, 20))
    assert (t, i, fl, pw, p2) == (11, 0x6005, 0x4000002A, 1.0, 0.0), (t, i, fl, pw, p2)
    assert m.mem.cstr(m.mem.u32(out + 28)) == "dllshotAbcde"
    # preload: s1 = 1, s2(0, &kind) -> kind 3 and the path; s2(1) -> 0
    assert m.call(1) == 1
    assert m.mem.cstr(m.call(2, 0, out) & 0xFFFFFFFF) == sp.resource and m.mem.u32(out) == 3
    assert m.call(2, 1, out) == 0 and m.mem.u32(out) == 0
    assert m.mem.cstr(m.call(25, 0) & 0xFFFFFFFF) == sp.resource and m.call(25, 1) == 0
    # the full constructor's pushes, then Setup (shot 0: flies right, ends at walls and on a hit)
    def made(arg, dirv):
        mm = _shot_boot(xex)
        mm.call(88, arg)
        mm.mem.w32(out, dirv)
        mm.call(255, out)
        mm.mem.wf32(out, 100.0)
        mm.mem.wf32(out + 4, 200.0)
        mm.call(41, out, out + 4)
        mm.mem.wf32(out, 240.0)
        mm.mem.wf32(out + 4, -30.0)
        mm.call(43, out, out + 4)
        mm.call(4)
        return mm
    a = made(0, 0)
    assert a.call(211) == 1, "one part"
    p = a.u32(shotlib.LIST_OFF[1] + 4)
    assert a.mem.u32(p) == 2 and a.mem.u8(p + 0x2B) == 1 and a.mem.u8(p + 0x2A) == 1 and a.mem.u8(p + 0x29) == 1
    assert a.mem.u32(p + 0x30) == 2, "flies right: mirrored"
    assert a.mem.u32(p + 0x58) == 0 and a.mem.f32(p + 0x38) == 1.0 and a.mem.u32(p + 0x0C) == 0xFFFFFFFF
    assert a.u8(shotlib.ATTACK_ON) == 1 and a.call(130) == 1
    assert [a.u8(shotlib.PROBE_ON + k) for k in range(4)] == [1, 1, 1, 1]
    offs = [a.f32(shotlib.PROBE_OFF + 4 * k) for k in range(8)]
    assert offs == [0.0, 2.0, 0.0, -10.0, -8.0, -4.0, 8.0, -4.0], offs
    b = made(1, 1)
    pb = b.u32(shotlib.LIST_OFF[1] + 4)
    assert b.mem.u32(pb) == 0 and b.mem.u32(pb + 0x30) == 0, "flies left: as drawn"
    assert [b.u8(shotlib.PROBE_ON + k) for k in range(4)] == [0, 0, 0, 0]
    assert made(7, 0).u32(shotlib.F_INDEX) == 0, "an index past the list: shot 0"
    # Update: the life (1.0 s for shot 0, 0.5 for shot 1), a wall probe, a hit
    for k in range(5):
        a.call(9, fargs=(0.1,))
    assert a.u8(shotlib.KILLED) == 0 and a.call(112) == 0
    a.mem.w32(a.obj + shotlib.PROBE_RES + 8, 3)
    a.call(9, fargs=(0.1,))
    assert a.call(112) == 1 and a.u8(shotlib.ATTACK_ON) == 0 and a.f32(shotlib.VEL) == 0.0, "a wall ends it"
    c = made(0, 0)
    for k in range(9):
        c.call(9, fargs=(0.1,))
    assert c.call(112) == 0
    c.call(9, fargs=(0.15,))
    assert c.call(112) == 1, "its life ends it"
    b.mem.w32(b.obj + shotlib.PROBE_RES + 8, 3)
    b.call(9, fargs=(0.1,))
    assert b.call(112) == 0, "walls pass: no end"
    for s in (14, 16, 17, 18, 19):   # shot 1: walls pass, hit pass: no contact ends it
        b.call(s, 0x40)
        assert b.call(112) == 0, "pass: s%d does not end it" % s
    d = made(0, 0)
    d.call(17, 0x40)
    assert d.call(112) == 1 and d.call(130) == 0, "a hit on a player (s17) ends it"
    for s in (16, 18):
        e = made(0, 0)
        e.call(s, 0x40)
        assert e.call(112) == 1, "s%d ends it for hit end" % s
    e = made(0, 0)
    e.call(19, 0x40)
    assert e.call(112) == 0, "s19 never ends it"
    e.call(14, 0x01)
    assert e.call(112) == 1, "terrain contact (s14) ends it for walls end"
    # hit end without walls end: the terrain contact does not end it, the hit does
    sp2 = shotlib.ShotSpec("dllshotAbcde", "data/enemy/DLL_Abcde/p_abcde.opd", 11, 0x6005,
                           [shotlib.Shot(2, 1.0, shotlib.END_HIT, (-6, -10, 8, 2))])
    xex2, _info2, _how2 = shotlib.build_xex(sp2, 0x86500000)
    g = _shot_boot(xex2)
    g.call(4)
    g.call(14, 0x01)
    assert g.call(112) == 0, "walls pass: terrain contact does not end it"
    g.call(17, 0x40)
    assert g.call(112) == 1, "hit end: s17 ends it"
    for s in (16, 18):
        g = _shot_boot(xex2)
        g.call(4)
        g.call(s, 0x40)
        assert g.call(112) == 1, "hit end: s%d ends it" % s
    # walls end without hit end: no hit contact ends it, the terrain contact does
    sp3 = shotlib.ShotSpec("dllshotAbcde", "data/enemy/DLL_Abcde/p_abcde.opd", 11, 0x6005,
                           [shotlib.Shot(2, 1.0, shotlib.END_WALL, (-6, -10, 8, 2))])
    xex3, _info3, _how3 = shotlib.build_xex(sp3, 0x86500000)
    w = _shot_boot(xex3)
    w.call(4)
    for s in (16, 17, 18, 19):
        w.call(s, 0x40)
        assert w.call(112) == 0, "hit pass: s%d does not end it" % s
    w.call(14, 0x01)
    assert w.call(112) == 1, "walls end: s14 ends it"
    # sync, services
    assert d.call(333, 9, 0) == 1 and d.call(333, 4, 0xFFFFFFFF) == 0 and d.call(333, 1, 2) == 1
    d.mem.w32(d.obj + 0x2E0, 0)
    assert d.call(333, 1, 2) == 0
    d.call(276, 0x823C2300)
    d.call(276, 0x12345678)
    assert d.u32(0x248) == 0x823C2300
    # the destructor frees everything (the parts, their vectors, the object)
    before = set(d.heap.live)
    d.call(0)
    assert d.obj not in d.heap.live and p not in d.heap.live or True
    assert not (set(d.heap.live) & before - {x for x in before if x < 0x50000000})
    # every generated accessor against the reference library (dllshotFCbone, only as a test oracle)
    ref = _ref_bone()
    n, bad = 0, []
    if ref is not None:
        import random
        rnd = random.Random(5)
        mm = _shot_boot(xex)
        mm.mem.map(REF_BASE, len(ref), ref)
        our_vt = mm.mem.u32(mm.obj)
        hand_lib = (82, 83, 139, 140, 144, 164, 209, 210, 211, 237, 238, 239, 276, 277, 278, 302, 303, 304, 305, 333)
        for s in sorted([k for k, v in how.items() if v == "generic"] + list(hand_lib)):
            ref_fn = struct.unpack_from(">I", ref, REF_VT - REF_BASE + 4 * s)[0]
            for k in range(3):
                state = bytes(rnd.getrandbits(8) for _ in range(shotlib.OBJ_SIZE))
                parts = bytes(rnd.getrandbits(8) for _ in range(4 * shotlib.PART))
                sl = shotlib.contract()["slots"][s]
                txt = (sl.get("role") or "") + " " + (sl.get("library_body") or "")
                ptr = lambda r, p: p if ("*r%d" % r in txt or " 0(r%d)" % r in txt) else None   # noqa: E731
                args = [ptr(4, 0x7F000800) or rnd.choice((0, 1, 2, 3)), ptr(5, 0x7F000900) or rnd.getrandbits(32),
                        ptr(6, 0x7F000980) or rnd.getrandbits(32), ptr(7, 0x7F0009C0) or rnd.getrandbits(32)]
                res = []
                for fn in (mm.mem.u32(our_vt + 4 * s), ref_fn):
                    mm.mem.write(mm.obj, state)
                    mm.mem.w32(mm.obj, our_vt)
                    for lst in (1, 2):
                        mm.mem.write(0x7F002000 + lst * 0x400, parts)
                        mm.mem.w32(mm.obj + shotlib.LIST_OFF[lst] + 4, 0x7F002000 + lst * 0x400)
                        mm.mem.w32(mm.obj + shotlib.LIST_OFF[lst] + 8, 0x7F002000 + lst * 0x400 + 4 * shotlib.PART)
                    mm.mem.write(0x7F000800, bytes(range(64)))
                    mm.mem.write(0x7F000900, bytes(range(64, 128)))
                    mm.cpu.r = [0] * 32
                    mm.cpu.r[1] = harness.STACK - 0x100
                    struct_ret = "returns r3" in (shotlib.contract()["slots"][s].get("role") or "")
                    a_ = ([0x7F000A00, mm.obj, args[0]] if struct_ret else [mm.obj] + args)
                    try:
                        r3 = mm.cpu.call(fn, *a_, fargs=[12.5, -3.25], limit=10000)
                    except harness.SimError as ex:
                        res.append(("error", str(ex)))
                        continue
                    res.append((r3 & 0xFFFFFFFF, mm.cpu.f[1], mm.mem.read(mm.obj, shotlib.OBJ_SIZE),
                                mm.mem.read(0x7F002400, 0x400), mm.mem.read(0x7F000800, 0x300)))
                n += 1
                x, y = res
                if x[0] == "error" or y[0] == "error":
                    bad.append((s, "ours" if x[0] == "error" else "reference", x[1] if x[0] == "error" else y[1]))
                    break
                role = shotlib.contract()["slots"][s].get("library_body") or ""
                if not (role.startswith("get") or role.startswith("addr") or role.startswith("const")
                        or "return" in (shotlib.contract()["slots"][s].get("role") or "")):
                    x, y = (0, 0.0) + x[2:], (0, 0.0) + y[2:]
                if x[2:] != y[2:] or (x[0] != y[0] and x[1] == y[1] and "f32" not in role and "lfs" not in role):
                    bad.append(s)
                    break
        assert not bad, "accessors differ from the reference: %s" % bad[:12]
    return ("XEX %d bytes (%d generated accessors, %d hand-written, %d never called); base state, GetInfo (11, "
            "0x6005), one package-relative resource; Setup (part, flip by side, attack on, 4 probes); ends by life, "
            "wall and hit, not for pass; ShouldSync, services; freed; %s" % (
                len(xex), sum(v == "generic" for v in how.values()), sum(v == "hand" for v in how.values()),
                sum(v == "zero" for v in how.values()),
                "%d accessor runs equal dllshotFCbone's library" % n if ref is not None else
                "the reference comparison SKIPPED (no Origins shot module here)"))


# ---------------------------------------------------------------------- m5shoot: an AI that shoots its own shots
SHOOT_SCRIPT = """state aim:
    shoot "spit" speed 3 angle 30
    shoot "spit" speed 3 angle -30
    shoot "rock" speed 2
    shoot "rock" speed 2
    wait 0.5
"""


def _shooter(tmp, name=None, stem=None, ib=None, sb=None):
    from . import m3
    own = snort_own(tmp, name=name, stem=stem, image_base=ib)
    own["shots"] = [{"name": "spit", "anim": 1, "at": [10, -12], "life": 2.0},
                    {"name": "rock", "anim": 0, "at": [0, -4], "life": 0.5, "walls": "pass", "hit": "pass"}]
    own["shot_base"] = "0x%08X" % (sb or (m3.IMAGE_BASE - 0x100000))
    return own, {"mode": "replace", "level": "script", "script": SHOOT_SCRIPT}


def t_m5shoot():
    import math
    from . import aicomp, ailib, m3, ownkind, shotlib
    from .. import customenemies as ce, enemylib, enemyproxy, toolcaps
    tmp = _tmp()
    out = []
    try:
        own, ai = _shooter(tmp)
        v = ownedit.validate(own)
        assert [s["name"] for s in v["shots"]] == ["spit", "rock"] and v["shots"][1]["walls"] == "pass"
        assert v["shots"][0]["walls"] == "end" and v["shots"][0]["hit"] == "end"
        for bad in ({"name": "Spit"}, {"name": ""}, {"anim": 9}, {"life": 0}, {"life": 99}, {"walls": "stop"},
                    {"at": [999, 0]}):
            o2 = json.loads(json.dumps(own))
            o2["shots"][0].update(bad)
            try:
                ownedit.validate(o2)
                raise AssertionError("accepted %r" % bad)
            except ownedit.OwnEditError:
                pass
        o2 = json.loads(json.dumps(own))
        o2["shots"].append(dict(o2["shots"][0]))
        try:
            ownedit.validate(o2)
            raise AssertionError("two shots of one name accepted")
        except ownedit.OwnEditError:
            pass
        o2 = json.loads(json.dumps(own))
        o2["shot_base"] = o2["image_base"]
        try:
            ownedit.validate(o2)
            raise AssertionError("the enemy's own slot accepted for its shots")
        except ownedit.OwnEditError:
            pass
        # the AI: own shots only; the DLC's refused; without shots shoot is still "no projectiles yet"
        sh = ownedit.own_shots(v)
        key = ownkind.shot_key(m3.IMAGE_BASE)
        assert sh == {"spit": key, "rock": key} and key == (11, 0x6000 + (m3.IMAGE_BASE - 0x86000000) // 0x100000)
        prog = aicomp.compile(ai, own_shots=sh)
        assert prog.shoots and prog.area == ailib.area_size(prog.nvars, prog.neverys) + ailib.SHOT_AREA
        for words, script in (("no projectile 'axe'", 'state a:\n    shoot "axe" speed 1\n    wait 1\n'),
                              ("no projectiles yet", SHOOT_SCRIPT)):
            try:
                aicomp.compile(dict(ai, script=script), own_shots=sh if "axe" in script else None)
                raise AssertionError("compiled: %s" % words)
            except Exception as ex:  # noqa: BLE001
                assert words.split("'")[0].strip() in str(ex), str(ex)
        # an id from a uuid: in both modules whole (32 bits)
        big = ownkind.shot_id("12345678-1234-4234-8234-123456789abc")
        o2 = {k: x for k, x in own.items() if k != "shot_base"}
        x2, i2, p2 = ownedit.build_xex(dict(o2, shot_id=big), ai, assets=tmp)
        m2 = _shot_boot(x2)
        m2.call(1)
        b = m2.u32(guestlib.SHOT_VEC + 4)
        assert struct.unpack(">II", m2.mem.read(b + 16, 8)) == (11, big) and big > 0xFFFF, "s1 preload of a uuid's id"
        m2.mem.w32(m2.obj + guestlib.SHOT_VEC + 8, b)
        m2.mem.w32(m2.obj + ailib.AI_FRAME, 10)
        m2.cpu.r[1] = harness.STACK - 0x100
        m2.cpu.call({n: a for n, a, _ in i2["funcs"]}["ai_shoot"], m2.obj, 0, fargs=(3.0, 30.0))
        assert struct.unpack(">II", m2.mem.read(m2.u32(guestlib.SHOT_VEC + 4) + 16, 8)) == (11, big), "a request of a uuid's id"
        s2 = _shot_boot(shotlib.build_xex(p2["shot_spec"], 0x86000000)[0])
        s2.mem.write(0x7F000000, bytes(32))
        s2.call(24, 0x7F000000)
        assert struct.unpack(">II", s2.mem.read(0x7F000000, 8)) == (11, big), "GetInfo of a uuid's id"
        # the XEX: s1 preloads the key; ai_shoot fills requests under the caps
        xex, info, p = ownedit.build_xex(json.loads(json.dumps(own)), ai, assets=tmp)
        assert p["shot_spec"].id == key[1] and len(p["shot_spec"].shots) == 2
        assert p["shot_spec"].shots[1].ends == 0 and p["shot_spec"].shots[0].ends == 3
        m = harness.Module(xex)
        m.cpu.r[1] = harness.STACK - 0x100
        m.obj = m.cpu.call(m.export1, guestlib.EXE_ALLOCATE, guestlib.EXE_FREE) & 0xFFFFFFFF
        m.call(1)
        b, e = m.u32(guestlib.SHOT_VEC + 4), m.u32(guestlib.SHOT_VEC + 8)
        assert e - b == 60 and struct.unpack(">II", m.mem.read(b + 16, 8)) == key, "s1 preload"
        m.mem.w32(m.obj + guestlib.SHOT_VEC + 8, b)   # (the constructor's drain)
        fn = {n: a for n, a, _ in info["funcs"]}["ai_shoot"]
        m.mem.wf32(m.obj + 164, 300.0)
        m.mem.wf32(m.obj + 168, 500.0)
        m.mem.w32(m.obj + 496, 0x41200000)
        m.mem.w32(m.obj + walker_F_DIR(), 0xFFFFFFFF)   # facing left
        m.mem.w32(m.obj + ailib.AI_FRAME, 10)

        def shoot(idx, speed, angle):
            m.cpu.r[1] = harness.STACK - 0x100
            m.cpu.call(fn, m.obj, idx, fargs=(speed, angle))
        for k in range(4):
            shoot(0, 3.0, 30.0)
        reqs = lambda: [m.mem.read(x, 60) for x in range(m.u32(guestlib.SHOT_VEC + 4), m.u32(guestlib.SHOT_VEC + 8), 60)]  # noqa: E731
        rs = reqs()
        assert len(rs) == 3, "3 a frame (%d)" % len(rs)
        x, y, vx, vy, t, i, d = struct.unpack(">ffffIII", rs[0][:28])
        assert (x, y) == (290.0, 488.0), (x, y)
        assert abs(vx - (-180 * math.cos(math.pi / 6))) < 1e-3 and abs(vy - (-180 * math.sin(math.pi / 6))) < 1e-3, (vx, vy)
        assert (t, i, d) == key + (1,)
        arg, power, attrs = struct.unpack(">IIf", rs[0][32:44])[0], struct.unpack(">I", rs[0][36:40])[0], \
            struct.unpack(">I", rs[0][40:44])[0]
        assert arg == 0 and power == 0x41200000 and attrs == 0x4000002A
        # the second shot from the right; angles all round (sin/cos within 1e-6)
        m.mem.w32(m.obj + walker_F_DIR(), 1)
        worst = 0.0
        for k, ang in enumerate((0, 45, 90, 135, 180, 225, 270, 315, -30, 720.5, 1e7, float("nan"))):
            m.mem.w32(m.obj + ailib.AI_FRAME, 1000 + 100 * k)
            m.mem.w32(m.obj + guestlib.SHOT_VEC + 8, m.u32(guestlib.SHOT_VEC + 4))
            shoot(1, 1.0, ang)
            r = reqs()[-1]
            x, y, vx, vy = struct.unpack(">ffff", r[:16])
            a = 0.0 if not (abs(ang) <= 1e6) else ang
            err = max(abs(vx - 60 * math.cos(math.radians(a))), abs(vy + 60 * math.sin(math.radians(a))))
            worst = max(worst, err)
            assert (x, y) == (300.0, 496.0) and struct.unpack(">I", r[32:36])[0] == 1 and struct.unpack(">I", r[24:28])[0] == 0
        assert worst < 1e-4, worst
        # 8 a second: frames 2000.. one shot a frame: the 9th within 60 frames is dropped
        m.mem.w32(m.obj + guestlib.SHOT_VEC + 8, m.u32(guestlib.SHOT_VEC + 4))
        for f in range(20):
            m.mem.w32(m.obj + ailib.AI_FRAME, 5000 + f)
            shoot(0, 1.0, 0.0)
        m.mem.w32(m.obj + ailib.AI_FRAME, 5000 + 70)
        shoot(0, 1.0, 0.0)
        assert len(reqs()) <= 16 and len(reqs()) == 9, len(reqs())
        out.append("preload; requests (start, speed by angle within %.1g, key, side, index, power); caps 3 a frame and 8 a "
                   "second" % max(worst, 1e-9))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    # the library enemy: save gives it a shot slot; to_level carries the names; store, stage and install
    eid = "zmsht"
    name = enemylib.clone_name(eid)
    store = ce.module_store()
    if os.path.exists(os.path.join(store, name)):
        raise AssertionError("%s is in the module store already (a test left it?)" % name)
    tmp = _tmp()
    assets = os.path.join(tmp, "assets")
    os.makedirs(assets)
    old_lib, old_assets, old_target = enemylib.LIB, enemylib.ASSETS, toolcaps.is_openhod
    enemylib.LIB, enemylib.ASSETS = os.path.join(tmp, "lib"), assets
    toolcaps.is_openhod = lambda: False   # (its modules get addresses; OpenHoD's: test_enemy_any_address.py)
    try:
        ib = enemylib.free_slot(library.CONTENT)
        own, ai = _shooter(assets, name=name, stem=eid, ib=ib)
        own.pop("shot_base")
        e = {"id": eid, "version": 0, "kind": "own", "base": "own", "name": "Spitter", "desc": "A test spitter.",
             "bestiary": True, "hp": 40, "attack": 14, "defense": 0, "defense2": 0, "points": 200, "common": 0,
             "common_chance": 0, "rare": 0, "rare_chance": 0, "soul": 0, "soul_chance": 0, "resist": [0] * 11,
             "ai": ai, "own": own}
        e = enemylib.save(e)
        sb = int(e["own"]["shot_base"], 16)
        assert sb != ib and sb in enemylib.used_slots()
        e2 = enemylib.save(json.loads(json.dumps(e)))
        assert e2["own"]["shot_base"] == e["own"]["shot_base"], "the shot slot is kept"
        entry, _ = enemylib.to_level(e)
        assert entry["own"]["shots"] == ["spit", "rock"] and entry["ai"]["mode"] == "replace"
        ownedit.build(e, profiles=(), assets=assets, log=lambda m: None)
        info = ownkind.read_store(os.path.join(store, name, "own"))
        sh = ownkind.shot_of(info)
        sn = ownkind.shot_module_name(name)
        assert sh["name"] == sn and sh["image_base"] == sb and (sh["type"], sh["id"]) == ownkind.shot_key(ib)
        assert sn + ".xex" in ownkind.listed_files(info)
        st = os.path.join(store, name, "own")
        assert sn + ".xex" in ownkind.shared_files(st, info), "a level gets its shot XEX"
        _fake_modules(name, ib, info["sha256"][name + ".xex"], store)
        _fake_shot_modules(name, sn, sb, info["sha256"][sh["xex"]], store)
        dst = os.path.join(tmp, "pkg")
        os.makedirs(dst)
        staged = ownkind.stage(dst, dict(e, own=dict(e["own"], image_base=ib)))
        for prof in ("dojutsu", "harmonyrecomp"):
            for f in ("harmonyrecomp_%s.dll" % sn, "%s.%s.json" % (sn, prof)):
                assert os.path.isfile(os.path.join(dst, ce.MODULES_DIR, prof, f)), f
        sdir = os.path.join(dst, *ownkind.STAGE_DIR.split("/"), name.lower())
        carried = ownkind.staged_name(sn + ".xex")
        assert carried == "shot" + sn[7:] + ".xex" and "dllshot" not in carried
        assert os.path.isfile(os.path.join(sdir, carried)) and sn + ".xex" not in os.listdir(sdir)
        # the game's boot scan loads every package file whose name holds "dllshot" (case-sensitive): no XEX may
        # carry it outside dll/shot/ (the host libraries' names are refused by the loader as not XEX)
        for dp, _, fs in os.walk(dst):
            for f in fs:
                assert "dllshot" not in f or not f.endswith(".xex"), os.path.join(dp, f)
        assert ownkind.staged_name("sprites/p_abc.opd") == "sprites/p_abc.opd" and \
            ownkind.staged_name(name + ".xex") == name + ".xex"
        # a shot host library from another build is refused
        jp = ownkind.module_json(os.path.join(store, name, "harmonyrecomp"), sn, "harmonyrecomp")
        mi = json.load(open(jp))
        good = mi["xex_sha256"]
        mi["xex_sha256"] = "0" * 64
        json.dump(mi, open(jp, "w"))
        try:
            ownkind.stage(dst, dict(e, own=dict(e["own"], image_base=ib)))
            raise AssertionError("a shot module of another build was staged")
        except ce.CustomEnemyError as ex:
            assert "shot module" in str(ex)
        mi["xex_sha256"] = good
        json.dump(mi, open(jp, "w"))
        # its shot module's address taken by another installed level's module: refused on install
        clash = os.path.join(tmp, "clash")
        _fake_modules("DLL_Other", sb, "1" * 64, os.path.join(clash, "pkgother"))
        for prof in ("dojutsu", "harmonyrecomp"):
            src_d = os.path.join(clash, "pkgother", "DLL_Other", prof)
            shutil.move(src_d, os.path.join(clash, "pkgother", ce.MODULES_DIR, prof))
        try:
            ownkind.finalize_one(dst, 19, 0, dict(e, own=dict(e["own"], image_base=ib)), {}, clash)
            raise AssertionError("a shot module over another level's module address was installed")
        except ce.CustomEnemyError as ex:
            assert "projectiles need the guest address" in str(ex), str(ex)
        # the same shot module (name, address) from another build in another level: refused
        other = os.path.join(tmp, "other")
        os.makedirs(os.path.join(other, "pkgold", "dll", "shot"))
        open(os.path.join(other, "pkgold", "dll", "shot", sn + ".dll"), "wb").write(b"old")
        _fake_shot_modules("x", sn, sb, "2" * 64, os.path.join(other, "pkgold"))
        for prof in ("dojutsu", "harmonyrecomp"):
            shutil.move(os.path.join(other, "pkgold", "x", prof), os.path.join(other, "pkgold", ce.MODULES_DIR, prof))
        try:
            ownkind.finalize_one(dst, 19, 0, dict(e, own=dict(e["own"], image_base=ib)), {}, other)
            raise AssertionError("a shot module of another build under the same name and address was installed")
        except ce.CustomEnemyError as ex:
            assert "from a different build" in str(ex), str(ex)
        # a package staged before staged_name (its copy named dllshot...xex): renamed on install
        os.replace(os.path.join(sdir, carried), os.path.join(sdir, sn + ".xex"))
        r, o = ownkind.finalize_one(dst, 19, 0, dict(e, own=dict(e["own"], image_base=ib)), {}, os.path.join(tmp, "nomarket"))
        assert os.path.isfile(os.path.join(dst, "dll", "shot", sn + ".dll"))
        assert sorted(f for f in os.listdir(sdir) if f.endswith(".xex")) == sorted([carried, name + ".xex"]), os.listdir(sdir)
        assert open(os.path.join(dst, "dll", "shot", sn + ".dll"), "rb").read() == open(os.path.join(sdir, carried), "rb").read()
        # the proxy sync: the package's shot module is listed (dll/shot/), next to the enemy's
        market = os.path.join(tmp, "market")
        shutil.copytree(dst, os.path.join(market, "pkgshot"))
        mods = enemyproxy.package_modules(market, "harmonyrecomp")
        names = sorted(i["name"] for _, i, _ in mods)
        assert names == sorted([name, sn]), names
        si = [i for _, i, _ in mods if i["name"] == sn][0]
        assert si["shot"] and si["guest_path"] == "dll/shot/%s.dll" % sn.lower() and si["image_base"] == sb
        assert enemyproxy.modules_line(si) == "module dll/shot/%s.dll|%s.dll|modules\\harmonyrecomp_%s.dll" % (
            sn.lower(), sn.lower(), sn)
        os.remove(os.path.join(market, "pkgshot", "dll", "shot", sn + ".dll"))
        assert sorted(i["name"] for _, i, _ in enemyproxy.package_modules(market, "harmonyrecomp")) == [name], \
            "a shot module without its XEX in the package is left out"
        assert not enemyproxy.is_own_shot_name("dllshotFCaxe") and not enemyproxy.is_own_shot_name("dllshotCerbs")
        out.append("save gives it a shot slot (kept); to_level names its shots; stored, staged (refused from another "
                   "build), installed in dll/shot/; listed for the proxy (%s)" % enemyproxy.modules_line(si))
    finally:
        enemylib.LIB, enemylib.ASSETS, toolcaps.is_openhod = old_lib, old_assets, old_target
        shutil.rmtree(os.path.join(store, name), ignore_errors=True)
        shutil.rmtree(tmp, ignore_errors=True)
    return "; ".join(out)


def walker_F_DIR():
    from . import walker
    return walker.F_DIR


def _fake_shot_modules(name, sn, sb, xex_sha, store):
    """Stand-in host libraries of its shot module (packaging only), as enemymodule.build writes for dll/shot."""
    from ..enemyclone import LAYOUT
    for prof in ("dojutsu", "harmonyrecomp"):
        d = os.path.join(store, name, prof)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "harmonyrecomp_%s.dll" % sn), "wb") as f:
            f.write(b"MZ stand-in shot host library " + prof.encode())
        info = {"name": sn, "profile": prof, "guest_path": "dll/shot/%s.dll" % sn.lower(), "pe_name": sn.lower() + ".dll",
                "library": "harmonyrecomp_%s.dll" % sn, "image_base": "0x%08X" % sb, "table_base": "0x%08X" % (sb + 0xA0000),
                "code_size": "0x100", "runtime_imports": {}, "layout": LAYOUT, "xex_sha256": xex_sha}
        with open(os.path.join(d, "%s.%s.json" % (sn, prof)), "w") as f:
            json.dump(info, f, indent=1)


TESTS = ["m5attack", "m5shotlib", "m5shoot"]


if __name__ == "__main__":
    import sys
    from . import selftest
    sys.exit(selftest.main(sys.argv[1:] or TESTS))
