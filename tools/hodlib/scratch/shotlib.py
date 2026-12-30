"""M5: an own shot module, as real PowerPC guest code (FROM_SCRATCH_ENEMY_DESIGN.md "M5"; the contract:
docs/research/SHOT_MODULE_CONTRACT.md and shot_contract.json).

An enemy made from scratch fires its own projectiles: all of them live in ONE shot module of its own,
dll/shot/dllshot<its letters>.dll, which the game registers at boot under one key (type, id) (sub_82486B28: every
package file whose name holds "dllshot"). The enemy's AI pushes the game's 60-byte request with that key and the
shot's index in +32 (ailib.ai_shoot); the exe makes the shot (the 460-byte wrapper with this module's object at
+0x180), moves it (pos += vel * dt), draws it from our parts, submits every box of its current opd frame as an attack
area while +0x208 is on, runs the map probes we enable, and removes it when +0x1F0 says so. The module decides only
when it ends: after its life, at a wall, or when it hits a player.

As guestlib does for enemies, nothing is copied from a DLC module: the slot meanings come from the contract (read from
the exe's call sites); the trivial accessors are generated from each slot's "role" line; the rest is hand-written:

  factory (export 1)  the allocate / free pointers kept, the object (0x340 bytes) with the base state of §4
  s0 / s355           destroy: every vector buffer (each part's +0x6C one too) and the object freed through free
  s1 / s2 / s25       one resource: the enemy's own .opd, package-relative (kind 3, part +0x2A = 1)
  s24                 GetInfo: the key, the attribute word, power 1, the display name
  s4                  Setup: the shot's index from +0x284 (clamped), its animation as part 0 (looping), flipped
                      when it flies right (+0x21C == 0: our art faces left), the attack on (+0x208), the map
                      probes on for "walls": "end", the timer 0
  s9                  Update(dt): the timer; its life over, or a probe reporting a wall, ends it (Kill)
  s17                 our attack hit a body (a player): ends it for "hit": "end"; s16 (a guard) and s18 (struck) too.
                      The factory turns on the exe's owner filter (+0x2D5 / +0x2D7, CONTACT_FILTER_U8), or s17 would
                      also fire on the shooter's own body and end the shot at spawn
  s14                 the exe's terrain contact (wall / floor): ends it for "walls": "end" (CONTACT_ENDS)
  s86                 Kill: +0x1F0 = 1 (and the attack off, the velocity 0)
  s139 / s140, s144 / s164, s179 / s180 (AddPart), s209 / s210 / s238, s211 / s239, s264 / s265, s272..s275,
  s333 (ShouldSync), the services "first non-null wins", the 4-float and 8-byte pairs.
Every slot the exe never calls returns 0.
"""
import json
import os
import re
import struct

from .ppcasm import Module

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
CONTRACT = os.path.join(ROOT, "docs", "research", "shot_contract.json")
SLOTS = 356
OBJ_SIZE = 0x340
OWN = 0x318                          # our own fields
F_TIMER, F_INDEX = OWN, OWN + 4      # f32 seconds lived; u32 the shot's index (clamped)
PART = 0x84
LIST_OFF = {1: 0x254, 2: 0x264}      # std::vector<Part84> {+0 unused, +4 first, +8 last, +12 end}
PART_VEC = 0x6C                      # each part's own vector (the reference frees it with the part)
VECTORS = (0xC0, 0x104, 0x114, 0x124, 0x134, 0x144, 0x154, 0x164, 0x174, 0x184, 0x194, 0x1A4, 0x1B4, 0x1C8,
           0x1DC, 0x274)
SHAPES = {272: (0x1B4, 0x24, 0x1C4), 273: (0x1C8, 0x20, 0x1D8), 274: (0x1DC, 0x34, 0x1EC)}   # pop iterators
CLEARS = {264: (0x124, 12), 265: (0x114, 12)}
SYNC = {0: 0x2DC, 1: 0x2E0, 2: 0x2EC, 3: 0x2F0, 6: 0x2D8, 7: 0x2E4, 8: 0x2E8}   # 4, 5 never; 9 always
SERVICES = (276, 277, 278, 302, 303, 304, 305)
# the base state (the reference factory run in ppcsim: every other byte 0)
DEFAULT_U8 = {0x1F3: 1, 0x1F4: 1, 0x1F5: 1, 0x20B: 1, 0x2B8: 1, 0x2F5: 1}
DEFAULT_U32 = {0x0E4: 0xBF800000, 0x298: 0xFFFFFFFF, 0x2B4: 0xFFFFFFFF, 0x2C8: 0xFFFFFFFF,
               **{m: 0xFFFFFFFF for m in (0x2D8, 0x2DC, 0x2E0, 0x2E4, 0x2E8, 0x2EC, 0x2F0)}}
# module fields the hand-written slots use
KILLED, ATTACK_ON, DIR, ARG, VEL = 0x1F0, 0x208, 0x21C, 0x284, 0x64
PROBE_ON, PROBE_OFF, PROBE_RES = 0x230, 0x84, 0x234   # 4 enables (u8), 4 offset pairs (f32), 4 results (s32)
EXE_ALLOCATE, EXE_FREE = 0x82441500, 0x8245BE70
END_WALL, END_HIT = 1, 2
# Which contact callback ends the shot for which "ends" bit (traced in the exe 2026-11-30, SHOT_MODULE_CONTRACT.md §2):
#   s14  wrapper s27, from the exe's own terrain test in the move step (sub_824823A0: the collision cell at the shot,
#        the floor / wall push-outs, then sub_82482AC0 -> wrapper s27 with the cell bits): a wall or floor
#   s16  wrapper s31 (sub_82484918): the other record has bit 0x10 (a guard)
#   s17  wrapper s32 (sub_82484918, kind 2 "our attack area connected"): the other record is a body (bit 0x08), i.e.
#        the shot hit a player. This is the hit; it was a blr before, so "hit": "end" never ended a shot in game
#   s18  wrapper s33 (sub_82484918, kind 1): struck by the other's attack, still standing
CONTACT_ENDS = {14: END_WALL, 16: END_HIT, 17: END_HIT, 18: END_HIT}
# s17 also fires on the shooter's OWN body: our attack record (+20 = the owner's handle) and the enemy's body record
# (0x40000008, registered by sub_82256B88 with +16 = +20 = the stand-in's handle) are both in the collision world, so
# a "hit": "end" shot died at the mouth (game test 2026-11-30). The exe has the filter: wrapper s12 (sub_82490CF0)
# runs sub_8224FDD0(kind, pair, owner = wrapper+0xA4, s353, s354) before any contact when s352 (+0x2D5) is set, and
# drops the contact when it returns 0. With +0x2D6 = 0 and +0x2D7 = 1 that test:
#   kind 2 (our attack touched a record): a guard (0x10) passes; a record whose +20 is our owner is dropped (the
#          shooter's own body); any other body (0x08, a player) passes
#   kind 1 (an attack touched us): a guard passes; the owner's own attack is dropped; an attack whose object has
#          flag 0x02 / 0x08 / 0x20 (0x02 = a player, as s12's kill-stats test reads it) passes, and so does a
#          body (0x18) record; others are dropped
# The reference factories leave the three bytes 0 (every contact goes through), so this is ours, set by the factory.
CONTACT_FILTER_U8 = {0x2D5: 1, 0x2D7: 1}             # +0x2D6 stays 0


def contract(path=CONTRACT):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class ShotError(ValueError):
    pass


class Shot:
    """One of the enemy's projectiles: anim (its animation in the enemy's opd), life (s), ends (END_WALL | END_HIT),
    box (l, t, r, b) the hit box of its first frame from the pivot (where the wall probes go), or None."""

    def __init__(self, anim, life, ends, box=None):
        if not (isinstance(anim, int) and 0 <= anim < 0x8000 and 0.0 < life <= 3600.0 and 0 <= ends <= 3):
            raise ShotError("bad shot %r" % ((anim, life, ends),))
        self.anim, self.life, self.ends = anim, float(life), ends
        self.box = tuple(box) if box else (-4, -4, 4, 4)


class ShotSpec:
    """name: the module's own name (dllshot + 5 letters or digits); resource: the enemy's .opd
    ("data/enemy/<folder>/p_<stem>.opd", relative to the package); type, id: its registry key; shots: [Shot] by index;
    attrs: the attribute word GetInfo gives (the requests carry their own); title: the display name."""

    def __init__(self, name, resource, type_, id_, shots, attrs=0x4000002A, title=None):
        if not re.fullmatch(r"dllshot[A-Za-z0-9]{5}", name):
            raise ShotError("the shot module's name is dllshot and 5 letters or digits")
        if not re.fullmatch(r"data/enemy/[A-Za-z0-9_]{1,24}/[a-z0-9_]{1,24}\.opd", resource):
            raise ShotError("its resource is data/enemy/<folder>/p_<stem>.opd")
        if not (0 <= type_ < 0x10000 and 0 <= id_ < 0x80000000 and 1 <= len(shots) <= 8
                and all(isinstance(s, Shot) for s in shots)):
            raise ShotError("bad key or shots")
        self.name, self.resource, self.type, self.id, self.shots = name, resource, type_, id_, list(shots)
        self.attrs, self.title = attrs, (title or name)[:31]


# ---------------------------------------------------------------------- generic accessors from the role lines
RE_SET = re.compile(r"^(?:set: )?this\+0x([0-9A-Fa-f]+) = (r4|f1) \((u8|u16|u32|f32)\)$")
RE_GET = re.compile(r"^(?:get: )?return (u8|u16|u32|f32) this\+0x([0-9A-Fa-f]+)$")
RE_ADDR = re.compile(r"^(?:addr: )?return &this\+0x([0-9A-Fa-f]+)$")
RE_SETP = re.compile(r"^this\+0x([0-9a-f]+), \+0x([0-9a-f]+) = \*r4, \*r5 \(f32\)$")
RE_GETP = re.compile(r"^\*r4, \*r5 = this\+0x([0-9a-f]+), \+0x([0-9a-f]+)$")
RE_SETP8 = re.compile(r"^this\+0x([0-9a-f]+), \+0x([0-9a-f]+) = \*r4, \*r4\+4 \(8 bytes\)$")
RE_GETP8 = re.compile(r"^\*r4, \*r4\+4 = this\+0x([0-9a-f]+), \+0x([0-9a-f]+)$")
RE_SETPF = re.compile(r"^this\+0x([0-9a-f]+), \+0x([0-9a-f]+) = f1, f2$")
RE_PART = re.compile(r"^return part([12])\[r4\]\+(0x[0-9a-f]+|0) \((lbz|lhz|lwz|lfs|u32 animation)\)$")
RE_PARTP = re.compile(r"^\*r3 \(8 bytes\) = part([12])\[r5\]\+0x([0-9a-f]+) \(returns r3\)$")
RE_FROMPTR = re.compile(r"^set: this\+0x([0-9a-f]+) = \*r4 \((?:f32|u32)\)$")
RE_FLAG = re.compile(r"^set: this\+0x([0-9a-f]+) = 1 \(u8\)$")
LOAD = {"u8": "lbz", "u16": "lhz", "u32": "lwz", "f32": "lfs"}
STORE = {"u8": "stb", "u16": "sth", "u32": "stw", "f32": "stfs"}


class NotGeneric(Exception):
    pass


def generic(f, slot):
    """Emit a slot's accessor from its role line (or its library-body summary); NotGeneric when it needs a hand."""
    role = (slot.get("role") or "").strip()
    body = slot.get("library_body") or ""
    if body.startswith("nop:") and slot["slot"] not in (4, 9, 14, 16, 18):
        return f.blr()
    m = re.match(r"const: return (-?\d+)$", body)
    if m:
        f.li(3, int(m.group(1)))
        return f.blr()
    m = RE_SET.match(role) or RE_SET.match(body)
    if m:
        off, src, t = int(m.group(1), 16), m.group(2), m.group(3)
        getattr(f, STORE[t])(1 if src == "f1" else 4, off, 3)
        return f.blr()
    m = RE_GET.match(role) or RE_GET.match(body)
    if m:
        t, off = m.group(1), int(m.group(2), 16)
        getattr(f, LOAD[t])(1 if t == "f32" else 3, off, 3)
        return f.blr()
    m = RE_ADDR.match(role) or RE_ADDR.match(body)
    if m:
        f.addi(3, 3, int(m.group(1), 16))
        return f.blr()
    for rx, kind in ((RE_SETP, "setp"), (RE_GETP, "getp"), (RE_SETP8, "setp8"), (RE_GETP8, "getp8"),
                     (RE_SETPF, "setpf")):
        m = rx.match(role)
        if not m:
            continue
        a, b = int(m.group(1), 16), int(m.group(2), 16)
        if kind == "setp":
            f.lwz(10, 0, 4); f.lwz(11, 0, 5); f.stw(10, a, 3); f.stw(11, b, 3)
        elif kind == "getp":
            f.lwz(10, a, 3); f.lwz(11, b, 3); f.stw(10, 0, 4); f.stw(11, 0, 5)
        elif kind == "setp8":
            f.lwz(10, 0, 4); f.lwz(11, 4, 4); f.stw(10, a, 3); f.stw(11, b, 3)
        elif kind == "getp8":
            f.lwz(10, a, 3); f.lwz(11, b, 3); f.stw(10, 0, 4); f.stw(11, 4, 4)
        else:
            f.stfs(1, a, 3); f.stfs(2, b, 3)
        return f.blr()
    m = RE_PART.match(role)
    if m:
        lst, off, op = int(m.group(1)), int(m.group(2), 16), m.group(3).replace("u32 animation", "lwz")
        f.lwz(10, LIST_OFF[lst] + 4, 3)
        f.mulli(11, 4, PART)
        f.add(11, 10, 11)
        getattr(f, op)(1 if op == "lfs" else 3, off, 11)
        return f.blr()
    m = RE_PARTP.match(role)
    if m:
        lst, off = int(m.group(1)), int(m.group(2), 16)
        f.lwz(10, LIST_OFF[lst] + 4, 4)
        f.mulli(11, 5, PART)
        f.add(11, 10, 11)
        f.lwz(10, off, 11)
        f.lwz(11, off + 4, 11)
        f.stw(10, 0, 3)
        f.stw(11, 4, 3)
        return f.blr()
    m = RE_FROMPTR.match(body)
    if m:
        f.lwz(10, 0, 4)
        f.stw(10, int(m.group(1), 16), 3)
        return f.blr()
    m = RE_FLAG.match(body)
    if m:   # (s20 / s22 notifications, s86 kill is hand-written)
        f.li(10, 1)
        f.stb(10, int(m.group(1), 16), 3)
        return f.blr()
    raise NotGeneric(role or body)


# ---------------------------------------------------------------------- hand-written routines
def _factory(m):
    f = m.func("factory")
    f.enter(saves=(31,))
    f.la(11, "g_allocate")
    f.stw(3, 0, 11)
    f.la(11, "g_free")
    f.stw(4, 0, 11)
    f.mtctr(3)
    f.li32(3, OBJ_SIZE)
    f.bctrl()
    f.cmplwi(6, 3, 0)
    f.bc("eq", 6, ".out")
    f.mr(31, 3)
    f.li(0, 0)
    f.li(10, OBJ_SIZE // 4)
    f.mtctr(10)
    f.addi(9, 31, -4)
    f.label(".z")
    f.stwu(0, 4, 9)
    f.bdnz(".z")
    f.la(10, "vtable")
    f.stw(10, 0, 31)
    f.li(10, 1)
    for off in sorted({**DEFAULT_U8, **CONTACT_FILTER_U8}):
        f.stb(10, off, 31)
    for off, v in sorted(DEFAULT_U32.items()):
        f.li32(10, v)
        f.stw(10, off, 31)
    f.mr(3, 31)
    f.label(".out")
    f.leave()
    f = m.func("dllmain")
    f.li(3, 1)
    f.blr()


def _vfree(m):
    f = m.func("_vfree")                 # (r3 = &vector: frees its buffer, empties it)
    f.enter(saves=(31,))
    f.mr(31, 3)
    f.lwz(3, 4, 31)
    f.cmplwi(6, 3, 0)
    f.bc("eq", 6, ".done")
    f.la(11, "g_free")
    f.lwz(11, 0, 11)
    f.call_ptr(11)
    f.label(".done")
    f.li(0, 0)
    f.stw(0, 4, 31)
    f.stw(0, 8, 31)
    f.stw(0, 12, 31)
    f.leave()
    f = m.func("_pfree")                 # (r3 = &part list: each part's own vector, then the list's buffer)
    f.enter(saves=(31, 30, 29))
    f.mr(31, 3)
    f.lwz(30, 4, 31)
    f.lwz(29, 8, 31)
    f.label(".each")
    f.cmplw(6, 30, 29)
    f.bc("ge", 6, ".list")
    f.addi(3, 30, PART_VEC)
    f.bl("_vfree")
    f.addi(30, 30, PART)
    f.b(".each")
    f.label(".list")
    f.mr(3, 31)
    f.bl("_vfree")
    f.leave()


def _destroy(m):
    f = m.func("s355")                   # (this, flags): every vector, the parts, then the object when flags & 1
    f.enter(saves=(31, 30))
    f.mr(31, 3)
    f.mr(30, 4)
    for off in VECTORS:
        f.addi(3, 31, off)
        f.bl("_vfree")
    for off in LIST_OFF.values():
        f.addi(3, 31, off)
        f.bl("_pfree")
    f.andi_(0, 30, 1)
    f.bc("eq", 0, ".keep")
    f.mr(3, 31)
    f.la(11, "g_free")
    f.lwz(11, 0, 11)
    f.call_ptr(11)
    f.label(".keep")
    f.mr(3, 31)
    return f.leave()


def _destroy_call(m):
    """s0 as a normal call (ppcasm has no bctr): enter, call s355 through the vtable, leave."""
    f = m.func("s0")
    f.enter()
    f.cmplwi(6, 3, 0)
    f.bc("eq", 6, ".out")
    f.lwz(11, 0, 3)
    f.lwz(11, 4 * 355, 11)
    f.li(4, 1)
    f.call_ptr(11)
    f.label(".out")
    return f.leave()


def _addpart(m, lst):
    """AddPart(this, r4 anim, r5 loop, r6 resource): a part of the reference's defaults pushed on list lst, the vector
    grown through the allocator (capacity doubles, at least 2). Nothing is added if the allocation fails."""
    f = m.func("s%d" % (179 if lst == 1 else 180))
    vec = LIST_OFF[lst]
    f.enter(saves=(31, 30, 29, 28, 27, 26, 25))
    f.mr(31, 3)
    f.addi(30, 3, vec)
    f.mr(29, 4)
    f.mr(28, 5)
    f.mr(27, 6)
    f.lwz(11, 8, 30)
    f.lwz(10, 12, 30)
    f.lwz(9, 4, 30)
    f.cmplwi(6, 9, 0)
    f.bc("eq", 6, ".grow")
    f.addi(9, 11, PART)
    f.cmplw(6, 9, 10)
    f.bc("le", 6, ".room")
    f.label(".grow")
    f.lwz(10, 4, 30)
    f.lwz(9, 12, 30)
    f.subf(9, 10, 9)
    f.li(8, PART)
    f.divwu(26, 9, 8)
    f.slwi(26, 26, 1)
    f.cmplwi(6, 26, 2)
    f.bc("ge", 6, ".cap")
    f.li(26, 2)
    f.label(".cap")
    f.mulli(3, 26, PART)
    f.la(11, "g_allocate")
    f.lwz(11, 0, 11)
    f.call_ptr(11)
    f.cmplwi(6, 3, 0)
    f.bc("eq", 6, ".out")
    f.mr(25, 3)
    f.lwz(4, 4, 30)
    f.lwz(5, 8, 30)
    f.mr(6, 25)
    f.label(".copy")
    f.cmplw(6, 4, 5)
    f.bc("ge", 6, ".copied")
    f.lwz(0, 0, 4)
    f.stw(0, 0, 6)
    f.addi(4, 4, 4)
    f.addi(6, 6, 4)
    f.b(".copy")
    f.label(".copied")
    f.lwz(3, 4, 30)
    f.cmplwi(6, 3, 0)
    f.bc("eq", 6, ".nofree")
    f.la(11, "g_free")
    f.lwz(11, 0, 11)
    f.call_ptr(11)
    f.label(".nofree")
    f.lwz(9, 8, 30)
    f.lwz(10, 4, 30)
    f.subf(9, 10, 9)
    f.add(9, 25, 9)
    f.stw(25, 4, 30)
    f.stw(9, 8, 30)
    f.mulli(10, 26, PART)
    f.add(10, 25, 10)
    f.stw(10, 12, 30)
    f.label(".room")
    f.lwz(11, 8, 30)
    f.li(0, 0)
    f.li(10, PART // 4)
    f.mtctr(10)
    f.addi(9, 11, -4)
    f.label(".zero")
    f.stwu(0, 4, 9)
    f.bdnz(".zero")
    f.stw(29, 0x00, 11)                  # animation
    f.li(10, -1)
    f.stw(10, 0x0C, 11)
    f.sth(10, 0x68, 11)
    f.lis(10, 0x3F80)                    # 1.0
    f.stw(10, 0x10, 11)
    f.stw(10, 0x38, 11)
    f.stw(10, 0x3C, 11)
    f.li(10, 3)
    f.stw(10, 0x18, 11)
    f.li(10, 1)
    f.stb(10, 0x29, 11)                  # visible
    f.stb(10, 0x2A, 11)                  # package-relative path
    f.stb(10, 0x2C, 11)
    f.stb(28, 0x2B, 11)                  # loop mode
    f.stw(27, 0x58, 11)                  # resource index
    f.addi(11, 11, PART)
    f.stw(11, 8, 30)
    f.label(".out")
    return f.leave()


def _hand(m, s, spec):
    name = "s%d" % s
    if s in (179, 180):
        return _addpart(m, 1 if s == 179 else 2)
    if s == 0:
        return _destroy_call(m)
    if s == 355:
        return _destroy(m)
    if s == 1:
        f = m.func(name)
        f.li(3, 1)
        return f.blr()
    if s == 25:   # GetResourcePath(i)
        f = m.func(name)
        f.cmplwi(6, 4, 0)
        f.bc("ne", 6, ".none")
        f.la(3, "s_path")
        f.blr()
        f.label(".none")
        f.li(3, 0)
        return f.blr()
    if s == 2:    # GetResource(i, &kind): i < 1 -> kind 3 (package-relative), the path; else kind 0, 0
        f = m.func(name)
        f.cmplwi(6, 4, 0)
        f.bc("ne", 6, ".none")
        f.li(10, 3)
        f.stw(10, 0, 5)
        f.la(3, "s_path")
        f.blr()
        f.label(".none")
        f.li(10, 0)
        f.stw(10, 0, 5)
        f.li(3, 0)
        return f.blr()
    if s == 24:   # GetInfo(&info)
        f = m.func(name)
        f.li32(10, spec.type)
        f.stw(10, 0, 4)
        f.li32(10, spec.id)
        f.stw(10, 4, 4)
        f.li32(10, spec.attrs)
        f.stw(10, 8, 4)
        f.lis(10, 0x3F80)
        f.stw(10, 12, 4)
        f.li(10, 0)
        f.stw(10, 16, 4)
        f.stb(10, 20, 4)
        f.stw(10, 24, 4)
        f.la(10, "s_title")
        f.stw(10, 28, 4)
        return f.blr()
    if s == 86:   # Kill: +0x1F0 = 1, the attack off, the velocity 0
        f = m.func(name)
        f.li(10, 1)
        f.stb(10, KILLED, 3)
        f.li(10, 0)
        f.stb(10, ATTACK_ON, 3)
        f.stw(10, VEL, 3)
        f.stw(10, VEL + 4, 3)
        return f.blr()
    if s == 4:
        return _setup(m, spec)
    if s == 9:
        return _update(m, spec)
    if s in CONTACT_ENDS:   # the exe's contact callbacks (CONTACT_ENDS says which "ends" bit each one obeys)
        f = m.func(name)
        f.lwz(9, F_INDEX, 3)
        f.slwi(9, 9, 5)
        f.la(10, "t_shots")
        f.add(10, 10, 9)
        f.lwz(9, 8, 10)
        f.andi_(9, 9, CONTACT_ENDS[s])
        f.bclr("eq", 0)
        f.enter()
        f.bl("s86")
        f.leave()
        return f
    if s in (139, 140):   # PushPartState(i, flip, visible, +4, +8, finished, +0xC)
        f = m.func(name)
        f.lwz(11, LIST_OFF[1 if s == 139 else 2] + 4, 3)
        f.mulli(12, 4, PART)
        f.add(11, 11, 12)
        f.stw(5, 0x30, 11)
        f.stb(6, 0x29, 11)
        if s == 139:
            f.stw(7, 0x04, 11)
            f.stw(8, 0x08, 11)
            f.stb(9, 0x28, 11)
            f.stw(10, 0x0C, 11)
        else:
            f.stw(7, 0x0C, 11)
        return f.blr()
    if s in (144, 164):   # SetPartRestart(i, v)
        f = m.func(name)
        f.lwz(10, LIST_OFF[1 if s == 144 else 2] + 4, 3)
        f.mulli(11, 4, PART)
        f.add(11, 10, 11)
        f.stb(5, 0x1C, 11)
        return f.blr()
    if s in (209, 237):   # anim change pending
        f = m.func(name)
        f.lwz(10, LIST_OFF[1 if s == 209 else 2] + 4, 3)
        f.mulli(11, 4, PART)
        f.add(11, 10, 11)
        f.lbz(3, 0x65, 11)
        return f.blr()
    if s in (210, 238):   # TakePartAnim(i, &u16, &f32) -> +0x64, +0x65 cleared
        f = m.func(name)
        f.lwz(10, LIST_OFF[1 if s == 210 else 2] + 4, 3)
        f.mulli(11, 4, PART)
        f.add(11, 10, 11)
        f.li(10, 0)
        f.lhz(9, 0x5E, 11)
        f.sth(9, 0, 5)
        f.lwz(9, 0x60, 11)
        f.stw(9, 0, 6)
        f.lbz(3, 0x64, 11)
        f.stb(10, 0x65, 11)
        return f.blr()
    if s in (211, 239):   # part counts
        f = m.func(name)
        off = LIST_OFF[1 if s == 211 else 2]
        f.lwz(11, off + 8, 3)
        f.lwz(9, off + 4, 3)
        f.subf(11, 9, 11)
        f.li(10, PART)
        f.divwu(3, 11, 10)
        return f.blr()
    if s in CLEARS:   # clear a 12-byte queue (last = first)
        vec, _ = CLEARS[s]
        f = m.func(name)
        f.lwz(11, vec + 4, 3)
        f.stw(11, vec + 8, 3)
        return f.blr()
    if s in SHAPES:   # pop iterator (r3 this, r4 out): the next element copied out, or 0
        vec, size, cur = SHAPES[s]
        f = m.func(name)
        f.lwz(11, vec + 4, 3)
        f.lwz(10, vec + 8, 3)
        f.lwz(9, cur, 3)
        f.subf(10, 11, 10)
        f.li(8, size)
        f.divwu(10, 10, 8)
        f.cmplw(6, 10, 9)
        f.bc("gt", 6, ".have")
        f.li(3, 0)
        f.blr()
        f.label(".have")
        f.mulli(8, 9, size)
        f.add(11, 11, 8)
        for k in range(0, size, 4):
            f.lwz(0, k, 11)
            f.stw(0, k, 4)
        f.addi(9, 9, 1)
        f.stw(9, cur, 3)
        f.li(3, 1)
        return f.blr()
    if s == 275:   # clear the three shape queues and their cursors
        f = m.func(name)
        f.li(0, 0)
        for vec, _, cur in SHAPES.values():
            f.lwz(11, vec + 4, 3)
            f.stw(11, vec + 8, 3)
            f.stw(0, cur, 3)
        return f.blr()
    if s in SERVICES:   # first non-null wins
        off = {276: 0x248, 277: 0x24C, 278: 0x250, 302: 0x28C, 303: 0x290, 304: 0x294, 305: 0x298}[s]
        f = m.func(name)
        f.lwz(11, off, 3)
        if s == 305:   # (the handle: the base value is -1, "unset")
            f.cmpwi(6, 11, -1)
            f.bclr("ne", 6)
        else:
            f.cmplwi(6, 11, 0)
            f.bclr("ne", 6)
        f.stw(4, off, 3)
        return f.blr()
    if s in (82, 83):   # 4 floats in / out through r4..r7
        f = m.func(name)
        for k, r in enumerate((4, 5, 6, 7)):
            if s == 82:
                f.lwz(10, 0, r)
                f.stw(10, 0xAC + 4 * k, 3)
            else:
                f.lwz(10, 0xAC + 4 * k, 3)
                f.stw(10, 0, r)
        return f.blr()
    if s == 333:   # ShouldSync(phase, mask)
        f = m.func(name)
        f.cmplwi(6, 4, 9)
        f.bc("ne", 6, ".n9")
        f.li(3, 1)
        f.blr()
        f.label(".n9")
        for ph, off in SYNC.items():
            f.cmplwi(6, 4, ph)
            f.bc("eq", 6, ".p%d" % ph)
        f.li(3, 0)
        f.blr()
        for ph, off in SYNC.items():
            f.label(".p%d" % ph)
            f.lwz(11, off, 3)
            f.b(".and")
        f.label(".and")
        f.and_(11, 11, 5)
        f.li(3, 0)
        f.cmplwi(6, 11, 0)
        f.bclr("eq", 6)
        f.li(3, 1)
        return f.blr()
    return None


def _setup(m, spec):
    """s4 Setup: the shot's index (clamped), its animation as part 0, flipped when it flies right, the attack on, the
    probes for "walls end", the timer 0."""
    n = len(spec.shots)
    f = m.func("s4")
    f.enter(saves=(31, 30))
    f.mr(31, 3)
    f.lwz(9, ARG, 31)
    f.cmplwi(6, 9, n)
    f.bc("lt", 6, ".idx")
    f.li(9, 0)
    f.label(".idx")
    f.stw(9, F_INDEX, 31)
    f.slwi(9, 9, 5)
    f.la(30, "t_shots")
    f.add(30, 30, 9)                     # r30 = its row
    f.mr(3, 31)
    f.lwz(4, 0, 30)
    f.li(5, 1)
    f.li(6, 0)
    f.bl("s179")
    f.lwz(11, LIST_OFF[1] + 4, 31)
    f.lwz(10, LIST_OFF[1] + 8, 31)
    f.cmplw(6, 11, 10)
    f.bc("ge", 6, ".nopart")
    f.lwz(9, DIR, 31)                    # (request +24: 1 when the enemy faces left; our art faces left)
    f.li(10, 0)
    f.cmpwi(6, 9, 0)
    f.bc("ne", 6, ".left")
    f.li(10, 2)
    f.label(".left")
    f.stw(10, 0x30, 11)
    f.label(".nopart")
    f.li(10, 1)
    f.stb(10, ATTACK_ON, 31)
    f.li(10, 0)
    f.stw(10, F_TIMER, 31)
    f.lwz(9, 8, 30)
    f.andi_(9, 9, END_WALL)
    f.bc("eq", 0, ".out")
    # offsets: floor (0, bottom), ceiling (0, top), walls (-half, middle) and (+half, middle)
    f.lwz(10, 12, 30)                    # f32 bottom
    f.lwz(9, 16, 30)                     # f32 top
    f.lwz(8, 20, 30)                     # f32 half width
    f.lwz(7, 24, 30)                     # f32 middle
    f.lwz(6, 28, 30)                     # f32 -half width
    f.li(0, 0)
    f.stw(0, PROBE_OFF + 0, 31)
    f.stw(10, PROBE_OFF + 4, 31)
    f.stw(0, PROBE_OFF + 8, 31)
    f.stw(9, PROBE_OFF + 12, 31)
    f.stw(6, PROBE_OFF + 16, 31)
    f.stw(7, PROBE_OFF + 20, 31)
    f.stw(8, PROBE_OFF + 24, 31)
    f.stw(7, PROBE_OFF + 28, 31)
    f.li(10, 1)
    for k in range(4):
        f.stb(10, PROBE_ON + k, 31)
    f.label(".out")
    return f.leave()


def _update(m, spec):
    """s9 Update(dt): the timer; past its life, or (walls "end") a probe that reports something, it ends."""
    f = m.func("s9")
    f.enter(saves=(31,))
    f.mr(31, 3)
    f.lbz(9, KILLED, 31)
    f.cmplwi(6, 9, 0)
    f.bc("ne", 6, ".out")
    f.lfs(0, F_TIMER, 31)
    f.fadds(0, 0, 1)
    f.stfs(0, F_TIMER, 31)
    f.lwz(9, F_INDEX, 31)
    f.slwi(9, 9, 5)
    f.la(10, "t_shots")
    f.add(10, 10, 9)
    f.lfs(13, 4, 10)                     # its life
    f.fcmpu(6, 0, 13)
    f.bc("ge", 6, ".end")
    f.lwz(9, 8, 10)
    f.andi_(9, 9, END_WALL)
    f.bc("eq", 0, ".out")
    for k in range(4):
        f.lwz(9, PROBE_RES + 4 * k, 31)
        f.cmpwi(6, 9, 0)
        f.bc("ne", 6, ".end")
    f.b(".out")
    f.label(".end")
    f.mr(3, 31)
    f.bl("s86")
    f.label(".out")
    return f.leave()


# ---------------------------------------------------------------------- the module
def build(spec, contract_data=None):
    """-> (Module, {slot: "generic" | "hand" | "zero"})."""
    c = contract_data or contract()
    slots = {s["slot"]: s for s in c["slots"]}
    if len(slots) != SLOTS:
        raise ShotError("the shot contract lists %d slots" % len(slots))
    m = Module()
    _factory(m)
    _vfree(m)
    how = {}
    for s in range(SLOTS):
        if _hand(m, s, spec) is not None:
            how[s] = "hand"
            continue
        sl = slots[s]
        f = m.func("s%d" % s)
        if not sl.get("exe_calls"):
            f.li(3, 0)
            f.blr()
            how[s] = "zero"
            continue
        try:
            generic(f, sl)
            how[s] = "generic"
        except NotGeneric as e:
            raise ShotError("shot slot %d (%s) has no generator: %s" % (s, sl["name"], e))
    m.ro("vtable", lambda sym: struct.pack(">%dI" % SLOTS, *(sym["s%d" % s] for s in range(SLOTS))), size=4 * SLOTS)
    p = spec.resource.encode("ascii") + b"\0"
    m.ro("s_path", p.ljust((len(p) + 3) & ~3, b"\0"))
    t = spec.title.encode("ascii", "replace") + b"\0"
    m.ro("s_title", t.ljust((len(t) + 3) & ~3, b"\0"))
    rows = b""
    for sh in spec.shots:   # 32 bytes: anim, life, ends, bottom, top, half, middle, -half (f32 px from the pivot)
        l, t_, r, b = sh.box
        half = float(max(-l, r, 1))
        rows += struct.pack(">IfIfffff", sh.anim, sh.life, sh.ends, float(b), float(t_), half, (t_ + b) / 2.0, -half)
    m.ro("t_shots", rows, align=8)
    m.rw("g_allocate", 4, align=8)
    m.rw("g_free", 4, align=4)
    return m, how


def build_xex(spec, image_base):
    """The shot module's XEX, checked -> (xex, info, how)."""
    from . import xexcheck, xexwrite
    m, how = build(spec)
    xex, info = xexwrite.write(m, image_base, spec.name + ".dll")
    probs = xexcheck.check(xex, [a for _, a, _ in info["funcs"]], slot_rules=False)
    if probs:
        raise ShotError("%s: the shot module failed the XEX check: %s" % (spec.name, probs[:3]))
    return xex, info, how
