"""Our enemy library as real PowerPC guest code (FROM_SCRATCH_ENEMY_DESIGN.md P0.2, P0.7; user decisions 2026-11-15).

The exe drives a DLC-style enemy object through a 309-slot vtable (docs/research/enemy_contract.json): it pushes its
state in through setters, calls one hook, pulls the state back through getters, and does movement, collision,
animation, damage, the kill and drawing itself. This module writes that object's code, all of it ours:

  * accessors: generated from the contract's field descriptions (one-line getters, setters, part accessors,
    vector getters, service setters "first non-null wins", ...). generic() turns a slot's "fields" lines into code;
  * hand-written routines (in this file, as assembler calls): the factory (export 1), the base constructor's state,
    the destructor (every vector buffer and each part's hitbox vector freed through the free pointer the exe gave),
    AddPart with its vector growth through the exe's allocator, ShouldSync over the six sync masks, the mailbox
    takes, the shape iterators and queue clears, the resistances copy, the part state pushes, Release (s10 destroys
    the object) and Delete (s307);
  * the enemy's own hooks from an EnemySpec: Init (its parts, its attack descriptor = its body box, gravity), Think,
    OnDied, and its resource paths (s92) and name (s11).

The generated code follows the Xbox 360 ABI exactly (ppcasm). Nothing is copied from a DLC module: the slot meanings
come from the contract, which was read from the exe's call sites and the library's behaviour.
"""
import json
import os
import re
import struct

from .ppcasm import Module

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
CONTRACT = os.path.join(ROOT, "docs", "research", "enemy_contract.json")
SLOTS = 309
MAX_SHOTS = 8                # (M5) own shots per enemy (one shot module; the request's +32 picks one)
SHOT_REQ, SHOT_VEC, MAX_QUEUED = 60, 456, 16   # the 60-byte request; std::vector<ShotReq> at +456 (ENEMY_AI.md §2.1)
BASE_SIZE = 17600            # the base class; the enemy's own fields follow
OWN_FIELDS = 64              # bytes reserved for the enemy's own state (M2+ uses them)
OBJ_SIZE = BASE_SIZE + OWN_FIELDS
PART = 132
LIST_OFF = {1: 692, 2: 708}  # std::vector<Part132> {+0 unused, +4 first, +8 last, +12 end}
# every std::vector in the object (their buffers come from the exe's allocator and are freed by the destructor)
VECTORS = (220, 236, 252, 268, 284, 300, 316, 332, 348, 364, 380, 396, 416, 436, 456, 724, 17436, 17544)
MAILBOX = {65: (640, 684), 67: (648, 685), 69: (656, 686), 71: (664, 687), 73: (668, 688)}   # slot: (data, pending)
SHAPES = {104: (396, 36, 412), 105: (416, 32, 432), 106: (436, 52, 452)}   # slot: (vector, element size, cursor)
SYNC_MASK = {0: 17572, 1: 17576, 2: 17580, 3: 17584, 4: 17568, 5: 17588}   # phase -> mask (9: always)
# exe services the exe passes to export 1 (FROM_SCRATCH_ENEMY_DESIGN.md 1.2): only used by the harness
EXE_ALLOCATE, EXE_FREE = 0x82441500, 0x8245BE70
F32 = {-1.0: 0xBF800000, 1.0: 0x3F800000, 100.0: 0x42C80000, 0.0: 0}


def contract(path=CONTRACT):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class SpecError(ValueError):
    pass


class EnemySpec:
    """What makes one enemy different from another, for the generator.

    name: the object's name (s11, +56), e.g. "DLL_Gloop" (the clone-style 5-character name);
    resources: [path] by resource index (s92): "data/enemy/<folder>/p_<stem>.opd" (a part's +42 = 1 makes the exe put
               the package drive in front);
    parts: [(list 1|2, anim, mode, resource)] added in Init (mode: 1 loops, 0 plays once; list 1 is the drawn body);
    body: (list, part index) whose current frame's hitbox 0 is the enemy's box: it hurts on touch and is what players
          hit (the attack descriptor, P0.2); None: no box;
    attack_flags: +476 (0 = the exe's default 0x40000009: hurts on touch and can be hit);
    gravity: True to let the exe apply gravity (+553; it needs a collision box, M2);
    think: "idle" (nothing: the exe plays the looping animation) or "patrol" (M2, walker.py: walk, turn at walls and
           ledges, pause now and then; needs a box, gravity and a walker.Patrol);
    on_died: "hide" (the body part is hidden when it dies) or "none";
    box: (l, t, r, b) the collision box (M2: ints, px from the pivot, y down) the exe stands on floors and stops at walls
         with (walker.box_from_hitbox makes one from a frame's hitbox 0), or None (no collision: M1);
    patrol: a walker.Patrol for think "patrol";
    ai: (M3) an aicomp.Program for think "ai" (the Enemy Maker's AI compiled to PowerPC: ailib + aicomp; it needs a box
        and gravity like a patrol). The object then grows by the AI's fields (aicomp.Program.obj_size);
    anim_modes: (M4 step 3) None, or the mode (1 loops, 0 plays once) of each animation for the AI's `anim` / `attack`
        (ailib.ai_play reads it from a table; None: part 0's own mode, as M3 builds, so their XEX stays the same);
    ghost: (M5, the attack box) None, or (list-1 part index, animation offset G): a second list-1 part drawn invisible
        (a fully transparent palette row) whose animation is always the body's + G, so its current frame's hitbox 0 is
        the body frame's attack box. Init gives it an extra attack descriptor (+17432 = 1, one 52-byte element in the
        +17436 vector, from the exe's allocator); the library's SetPart1Anim (s199) sets it with the body; OnDied hides it;
    part_flags: {list-1 part index: flags} written to the parts' +124 (the exe's sprite +0x3C, ORed into each box's
        flags by sub_82256B88 with sprite +0x40 and the enemy's +476: SHOT_MODULE / M5 notes in
        FROM_SCRATCH_ENEMY_DESIGN.md). With a ghost, +476 is 0x40000000 (the category alone) so the body part's 8
        (can be hit) | 1 (hurts on touch, optional) and the ghost's 1 (hurts, can't be hit) decide;
    shots: (M5, own projectiles) None, or {"type", "id": the enemy's own shot module's registry key, "at": [(dx, dy)]
        per shot: where it starts, px from the position (dx ahead of its facing)}: s1 pushes one request of that key
        (the stand-in constructor drains it as a preload, sub_8248A690) and the AI's `shoot` fills 60-byte requests
        (ailib.ai_shoot; the request's +32 argument is the shot's index, which the shot module reads);
    sounds: (own sounds, 2026-12-01) None, or {"tag", "count", "hurt", "death", "shots"} (soundlib.check_sounds): its
        own bank VX_ENEMY_<tag> with `count` cues (s103 answers its name once a stage: soundlib), and the sound played
        on a hit that leaves it alive (s31), on its death (s32) and when each shot is fired (ai_shoot): None,
        ("own", i) or ("game", n). The script's `sound` words need it too (aicomp);
    boss: (2026-12-02) True makes it a boss to the game, as a DLC clone made a boss (enemyclone.clone_fixes and
        hodai_engine.cpp HODAI_MADE_BOSS): +61 = 1 from the base constructor (the IsBoss getter s12, which the stand-in
        constructor stores at its +0xEC: the spawn makes the first such enemy the stage's boss), and the events its
        boss code would send, from the getters the exe reads every frame: s13 raises +62 (boss start: its music) once a
        player's room is its own (+544 == +545) while it lives; s14 / s35 raise +63 (the music fades) and +65 (-> the
        exe's +467 on that pull: the stage clear) once it is dead (+64). Default False: the XEX stays as before."""

    def __init__(self, name, resources, parts, body=(1, 0), attack_flags=0, gravity=False, think="idle",
                 on_died="hide", box=None, patrol=None, ai=None, anim_modes=None, ghost=None, part_flags=None,
                 shots=None, sounds=None, boss=False):
        if not re.fullmatch(r"DLL_[A-Za-z0-9]{5}", name):
            raise SpecError("the name must be DLL_ and 5 letters or digits")
        if not resources or not all(isinstance(r, str) and re.fullmatch(r"data/enemy/[A-Za-z0-9_]{1,24}/[a-z0-9_]{1,24}\.opd", r)
                                    for r in resources):
            raise SpecError("resource paths look like data/enemy/<folder>/p_<stem>.opd")
        if not parts:
            raise SpecError("an enemy needs at least one part")
        for lst, anim, mode, res in parts:
            if lst not in (1, 2) or not 0 <= anim < 0x10000 or mode not in (0, 1, 2) or not 0 <= res < len(resources):
                raise SpecError("bad part %r" % ((lst, anim, mode, res),))
        if body is not None:
            n = sum(1 for p in parts if p[0] == body[0])
            if not 0 <= body[1] < n:
                raise SpecError("the body box names a part that Init does not add")
        if think not in ("idle", "patrol", "ai") or on_died not in ("hide", "none"):
            raise SpecError("unknown behaviour")
        if box is not None:
            if not (len(box) == 4 and all(isinstance(v, int) and -256 < v < 256 for v in box)
                    and box[0] < box[2] and box[1] < box[3]):
                raise SpecError("the collision box is (l, t, r, b): ints, l < r, t < b, within 256 px")
        if think == "patrol":
            from .walker import Patrol
            if box is None or not gravity or not isinstance(patrol, Patrol):
                raise SpecError("a patrol needs a collision box, gravity on and its walker.Patrol settings")
        elif patrol is not None:
            raise SpecError("patrol settings without think \"patrol\"")
        if think == "ai":
            from .aicomp import Program
            if box is None or not gravity or not isinstance(ai, Program):
                raise SpecError("an AI needs a collision box, gravity on and its compiled program (aicomp.Program)")
        elif ai is not None:
            raise SpecError("a compiled AI without think \"ai\"")
        if anim_modes is not None:
            if think != "ai" or not isinstance(anim_modes, (list, tuple)) or not 1 <= len(anim_modes) <= 0xFFFF or                     any(isinstance(v, bool) or v not in (0, 1) for v in anim_modes):
                raise SpecError("anim_modes: a mode (0 or 1) per animation, for an AI")
            anim_modes = tuple(int(v) for v in anim_modes)
        n1 = sum(1 for p in parts if p[0] == 1)
        if ghost is not None:
            if not (isinstance(ghost, tuple) and len(ghost) == 2 and body is not None and body[0] == 1
                    and 0 <= ghost[0] < n1 and ghost[0] != body[1] and 0 < ghost[1] < 0x8000):
                raise SpecError("the attack box part must be another list-1 part, with an animation offset")
        part_flags = dict(part_flags or {})
        for i, v in part_flags.items():
            if not (isinstance(i, int) and 0 <= i < n1 and isinstance(v, int) and 0 <= v <= 0xFFFFFFFF):
                raise SpecError("bad part flags %r" % ((i, v),))
        if shots is not None:
            if not (isinstance(shots, dict) and isinstance(shots.get("type"), int) and isinstance(shots.get("id"), int)
                    and 0 <= shots["type"] < 0x10000 and 0 <= shots["id"] < 0x80000000 and 1 <= len(shots.get("at") or ()) <= MAX_SHOTS
                    and all(len(a) == 2 and all(isinstance(v, (int, float)) and abs(v) <= 4096 for v in a) for a in shots["at"])):
                raise SpecError("bad shots %r" % (shots,))
            shots = {"type": shots["type"], "id": shots["id"], "at": [tuple(float(v) for v in a) for a in shots["at"]]}
        if sounds is not None:
            from . import soundlib
            try:
                sounds = soundlib.check_sounds(sounds, len(shots["at"]) if shots else 0)
            except soundlib.SoundSpecError as ex:
                raise SpecError(str(ex))
            if ai is not None and getattr(ai, "own_sounds", False) and not sounds["count"]:
                raise SpecError("its AI plays sounds of its own but it has none")
        elif ai is not None and (getattr(ai, "own_sounds", False) or getattr(ai, "game_sounds", False)):
            raise SpecError("its AI plays sounds but the spec has no sounds")
        if not isinstance(boss, bool):
            raise SpecError("boss: True or False")
        self.boss = boss
        self.sounds = sounds
        self.ghost, self.part_flags, self.shots = ghost, part_flags, shots
        self.anim_modes = anim_modes
        self.ai = ai
        self.obj_size = ai.obj_size if ai is not None else OBJ_SIZE
        self.box, self.patrol = (tuple(box) if box is not None else None), patrol
        self.name, self.resources, self.parts, self.body = name, list(resources), list(parts), body
        self.attack_flags, self.gravity, self.think, self.on_died = attack_flags, bool(gravity), think, on_died


# ---------------------------------------------------------------------- generic accessors from the contract
TYPES = {"u8": ("lbz", "stb"), "u16": ("lhz", "sth"), "u32": ("lwz", "stw"), "ptr": ("lwz", "stw"),
         "f32": ("lfs", "stfs"), "u64": ("ld", "std")}
RE_LINE = re.compile(r"^(read|write) (u8|u16|u32|f32|u64) (\S+?)\+(-?\d+)(?: (->|<-) (\S+))?$")
RE_PART = re.compile(r"^(part|PART)([12])\[(r4|r5|i)\]$")


class NotGeneric(Exception):
    pass


def _reg(tok):
    m = re.fullmatch(r"([rf])(\d+)", tok) or re.fullmatch(r"(A)(\d+)", tok)
    if not m:
        raise NotGeneric(tok)
    return ("f" if m.group(1) == "f" else "r"), int(m.group(2))


def generic(f, slot):
    """Emit a slot's accessor from its contract fields; raises NotGeneric when the slot needs a hand-written body.
    this = r3 (r4 when the slot's args say "r4 = this": struct returns), out = r3, a part index r4 (r5 when "i")."""
    kind, fields, args, ret = slot["kind"], slot["fields"], slot.get("args") or "", slot.get("ret") or ""
    # (struct returns: r3 = out, r4 = this, r5 = the part index; some slots' args name only the registers)
    this = 4 if "r4 = this" in args or any(re.search(r"part[12]\[i\]|out\+", x) for x in fields) else 3
    if kind == "part pointer getter":   # &part[i]+N (the part's hitbox vector)
        mm = re.search(r"&part\+(\d+)", ret)
        lst = 2 if "list 2" in ret else 1
        if not mm or fields:
            raise NotGeneric("part pointer")
        f.lwz(12, LIST_OFF[lst] + 4, 3)
        f.mulli(0, 4, PART)
        f.add(12, 12, 0)
        f.addi(3, 12, int(mm.group(1)))
        return f.blr()
    if not fields:
        m = re.search(r"at \+(\d+)", ret) or re.search(r"&this\+(\d+)", ret)
        if m and ("getter" in kind or kind == "pointer getter"):
            f.addi(3, 3, int(m.group(1)))
            return f.blr()
        raise NotGeneric("no fields")
    if kind.startswith("service setter") or kind.startswith("setter (only while -1)"):
        mm = re.fullmatch(r"read u32 this\+(\d+) -> r11", fields[0])
        if not mm or len(fields) != 2:
            raise NotGeneric("service")
        off = int(mm.group(1))
        f.lwz(11, off, 3)
        if kind.startswith("service"):
            f.cmplwi(6, 11, 0)
        else:
            f.cmpwi(6, 11, -1)
        f.bclr("ne", 6)
        f.stw(4, off, 3)
        return f.blr()
    held = {}           # "where" -> (kind, reg) loaded from it
    partbase = {}       # "part1[r4]" -> register holding the part's address (r12)

    def base_of(where):
        if where == "this":
            return this
        if where == "out":
            return 3
        pm = RE_PART.match(where)
        if pm:
            lst, idx = int(pm.group(2)), pm.group(3)
            idx = 5 if idx == "i" else int(idx[1:])
            key = "part%d[%d]" % (lst, idx)
            if key not in partbase:
                if partbase:
                    raise NotGeneric("two part bases")
                f.lwz(12, LIST_OFF[lst] + 4, this)
                f.mulli(0, idx, PART)
                f.add(12, 12, 0)
                partbase[key] = 12
            return partbase[key]
        rm = re.fullmatch(r"r(\d+)|A(\d+)", where)
        if rm:
            return int(rm.group(1) or rm.group(2))
        raise NotGeneric("where " + where)

    def norm(where):
        pm = RE_PART.match(where)
        if pm:
            return "part%s[%s]" % (pm.group(2), "r5" if pm.group(3) == "i" else pm.group(3))
        return where

    for line in fields:
        mm = RE_LINE.match(line)
        if not mm:
            raise NotGeneric(line)
        op, typ, where, off, arrow, val = mm.groups()
        off = int(off)
        b = base_of(where)
        ld, st = TYPES[typ]
        if op == "read":
            if arrow != "->":
                raise NotGeneric(line)
            k, r = _reg(val)
            if (k == "f") != (typ == "f32"):
                raise NotGeneric("float/int mismatch: " + line)
            if r == this and line is not fields[-1]:
                raise NotGeneric("reads over this")
            getattr(f, ld)(r, off, b)
            held["%s+%d" % (norm(where), off)] = (k, r)
            continue
        if arrow != "<-":
            raise NotGeneric(line)
        if val in ("-1", "0", "1"):
            if typ == "f32":
                raise NotGeneric("float constant")
            f.li(0, int(val))
            getattr(f, st)(0, off, b)
            continue
        src = None
        sm = re.fullmatch(r"\[(\S+?)\+(\d+)\]", val)
        pm = re.fullmatch(r"(PART[12])\[(r\d|i)\]\+(\d+)", val)
        if sm:
            src = "%s+%s" % (norm(sm.group(1)), sm.group(2))
        elif pm:
            src = "%s+%s" % (norm("%s[%s]" % (pm.group(1), pm.group(2))), pm.group(3))
        if src is not None:
            if src not in held:
                raise NotGeneric("store of an unread value: " + line)
            k, r = held[src]
            getattr(f, st)(r, off, b)
            continue
        k, r = _reg(val)
        if (k == "f") != (typ == "f32"):
            raise NotGeneric("float/int mismatch: " + line)
        getattr(f, st)(r, off, b)
    return f.blr()


# ---------------------------------------------------------------------- hand-written routines
def _vfree(m):
    """_vfree(r3 = &vector): free its buffer through the stored free pointer (leaf-safe when empty)."""
    f = m.func("_vfree")
    f.enter()
    f.lwz(3, 4, 3)
    f.cmplwi(6, 3, 0)
    f.bc("eq", 6, ".done")
    f.la(11, "g_free")
    f.lwz(11, 0, 11)
    f.call_ptr(11)
    f.label(".done")
    f.leave()


def _pfree(m):
    """_pfree(r3 = &part vector): free each part's +108 hitbox vector, then the vector's own buffer."""
    f = m.func("_pfree")
    f.enter(saves=(31, 30, 29))
    f.mr(31, 3)
    f.lwz(30, 4, 31)
    f.lwz(29, 8, 31)
    f.label(".loop")
    f.cmplw(6, 30, 29)
    f.bc("ge", 6, ".end")
    f.addi(3, 30, 108)
    f.bl("_vfree")
    f.addi(30, 30, PART)
    f.b(".loop")
    f.label(".end")
    f.mr(3, 31)
    f.bl("_vfree")
    f.leave()


def _addpart(m):
    """_addpart(r3 = this, r4 = list offset, r5 = anim, r6 = mode, r7 = resource): push a default 132-byte part
    (contract part_record_ctor) onto the list, growing the vector through the exe's allocator (capacity doubles,
    at least 4). On an allocation failure nothing is added."""
    f = m.func("_addpart")
    f.enter(saves=(31, 30, 29, 28, 27, 26, 25))
    f.mr(31, 3)
    f.add(30, 3, 4)          # the vector
    f.mr(29, 5)
    f.mr(28, 6)
    f.mr(27, 7)
    f.lwz(11, 8, 30)
    f.lwz(10, 12, 30)
    f.addi(9, 11, PART)
    f.cmplw(6, 9, 10)
    f.bc("le", 6, ".room")
    # grow
    f.lwz(10, 4, 30)
    f.subf(9, 10, 11)
    f.li(8, PART)
    f.divwu(26, 9, 8)
    f.slwi(26, 26, 1)
    f.cmplwi(6, 26, 4)
    f.bc("ge", 6, ".cap")
    f.li(26, 4)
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
    f.stw(29, 0, 11)                     # +0 animation
    f.li(10, -1)
    f.stw(10, 12, 11)                    # +12 frame time -1
    f.sth(10, 104, 11)                   # +104 hitbox frame none
    f.lis(10, 0x3F80)
    f.stw(10, 16, 11)                    # +16 1.0
    f.stw(10, 56, 11)                    # +56, +60 scale 1.0
    f.stw(10, 60, 11)
    f.li(10, 3)
    f.stw(10, 24, 11)                    # +24 3
    f.li(10, 1)
    f.stb(10, 41, 11)                    # visible
    f.stb(10, 42, 11)                    # path inside our package (drive prefix)
    f.stb(10, 44, 11)
    f.stb(28, 43, 11)                    # mode
    f.stw(27, 88, 11)                    # resource index
    f.addi(11, 11, PART)
    f.stw(11, 8, 30)
    f.label(".out")
    f.leave()


def _base_ctor(m, size=OBJ_SIZE, boss=False):
    """_base_ctor(r3 = this): the whole object zeroed, then the base state (contract initial_state); boss: +61 = 1."""
    f = m.func("_base_ctor")
    f.li(0, 0)
    f.li32(10, size // 4)
    f.mtctr(10)
    f.addi(9, 3, -4)
    f.label(".zero")
    f.stwu(0, 4, 9)
    f.bdnz(".zero")
    f.la(10, "vtable")
    f.stw(10, 0, 3)
    f.la(10, "s_name")
    f.stw(10, 56, 3)
    f.lis(10, 0xBF80)
    f.stw(10, 20, 3)                     # -1.0
    f.li(10, -1)
    for off in (52, 17404, 17452, 17532, 17596, 17568, 17572, 17576, 17580, 17584, 17588):
        f.stw(10, off, 3)
    f.li(10, 1)
    f.stb(10, 484, 3)                    # use attack descriptors
    if boss:
        f.stb(10, 61, 3)                 # a boss (s12 IsBoss; EnemySpec.boss)
    f.lis(10, 0x3F80)
    f.stw(10, 564, 3)                    # damage cap 1.0
    f.lis(10, 0x42C8)
    f.stw(10, 17388, 3)                  # 100.0
    f.addi(10, 3, 740)
    f.stw(10, 17380, 3)
    f.addi(10, 3, 9060)
    f.stw(10, 17384, 3)
    # one byte 1 per entry of tables 0..7 of the second half: +9060 + t*1040 + e*64 + 72
    f.addi(9, 3, 9060 + 72)
    f.li(8, 8)
    f.li(11, 1)
    f.label(".table")
    f.li(7, 16)
    f.mtctr(7)
    f.mr(6, 9)
    f.label(".entry")
    f.stb(11, 0, 6)
    f.addi(6, 6, 64)
    f.bdnz(".entry")
    f.addi(9, 9, 1040)
    f.addi(8, 8, -1)
    f.cmpwi(6, 8, 0)
    f.bc("ne", 6, ".table")
    f.blr()


def _factory(m, size=OBJ_SIZE):
    """Export 1: (r3 = allocate, r4 = free) -> the object or 0. The two pointers are kept before allocating: every
    vector growth and the destructor use them."""
    f = m.func("factory")
    f.enter(saves=(31,))
    f.la(11, "g_allocate")
    f.stw(3, 0, 11)
    f.la(11, "g_free")                   # (by its own symbol, not as g_allocate + 4: S1 review)
    f.stw(4, 0, 11)
    f.mtctr(3)
    f.li32(3, size)
    f.bctrl()
    f.cmplwi(6, 3, 0)
    f.bc("eq", 6, ".out")
    f.mr(31, 3)
    f.bl("_base_ctor")
    f.mr(3, 31)
    f.label(".out")
    f.leave()


def _dllmain(m):
    f = m.func("dllmain")
    f.li(3, 1)
    f.blr()


def _hand(m, slot, spec):
    """The hand-written body of a slot, or None."""
    s = slot
    name = "s%d" % s
    if s == 0:   # DeletingDtor(this, flags)
        f = m.func(name)
        f.enter(saves=(31, 30))
        f.mr(31, 3)
        f.mr(30, 4)
        f.la(10, "vtable")
        f.stw(10, 0, 31)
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
        f.leave()
        return f
    if s == 307:   # Delete: if (this) vt[0](this, 1)
        f = m.func(name)
        f.enter()
        f.cmplwi(6, 3, 0)
        f.bc("eq", 6, ".out")
        f.lwz(11, 0, 3)
        f.lwz(11, 0, 11)
        f.li(4, 1)
        f.call_ptr(11)
        f.label(".out")
        f.leave()
        return f
    if s == 199 and spec.ghost:   # SetPart1Anim (the contract's body), and the attack-box part follows the body (M5)
        f = m.func(name)
        gi, g = spec.ghost
        for k in range(2):
            if k:
                f.cmpwi(6, 4, spec.body[1])
                f.bclr("ne", 6)
                f.li(4, gi)
                f.addi(5, 5, g)
            f.lwz(10, LIST_OFF[1] + 4, 3)
            f.mulli(11, 4, PART)
            f.add(11, 10, 11)
            f.li(10, 0)
            f.li(9, 1)
            f.stfs(1, 84, 11)
            f.stw(5, 0, 11)
            f.stb(6, 43, 11)
            f.stb(10, 40, 11)
            f.stb(9, 28, 11)
        return f.blr()
    if s in BOSS_EVENTS and spec.boss:   # (a boss: its events from the getters, EnemySpec.boss)
        return _boss_getter(m, s)
    if s == 10:   # Release: destroys the object (through s307, as every DLC module does)
        f = m.func(name)
        f.enter()
        f.bl("s307")
        f.leave()
        return f
    if s == 2:
        return _init(m, spec)
    if s == 7:   # Think: the idle dummy does nothing (the exe loops its animation)
        f = m.func(name)
        return f.blr()
    if s == 32 and (spec.patrol or spec.ai):   # OnDied of a walker (or an AI): hidden as below, and it stops (M2)
        from . import walker
        f = m.func(name)
        f.enter(saves=(31,))
        f.mr(31, 3)
        if spec.on_died == "hide" and spec.body:
            lst, i = spec.body
            f.lwz(11, LIST_OFF[lst] + 4, 31)
            f.lwz(10, LIST_OFF[lst] + 8, 31)
            f.addi(12, 11, PART * i)
            f.cmplw(6, 12, 10)
            f.bc("ge", 6, ".hidden")
            f.li(0, 0)
            f.stb(0, 41, 12)
            f.label(".hidden")
        _hide_ghost(f, spec, 31)
        walker.died_tail(f, spec)
        _death_sound(f, spec, 31)
        f.leave()
        return f
    if s == 32 and spec.sounds and spec.sounds["death"]:   # OnDied with a death sound (a frame for the call)
        f = m.func(name)
        f.enter(saves=(31,))
        f.mr(31, 3)
        _hide_ghost(f, spec, 31)
        if spec.on_died == "hide" and spec.body:
            lst, i = spec.body
            f.lwz(11, LIST_OFF[lst] + 4, 31)
            f.lwz(10, LIST_OFF[lst] + 8, 31)
            f.addi(12, 11, PART * i)
            f.cmplw(6, 12, 10)
            f.bc("ge", 6, ".hid")
            f.li(0, 0)
            f.stb(0, 41, 12)
            f.label(".hid")
        _death_sound(f, spec, 31)
        f.leave()
        return f
    if s == 31 and spec.sounds and spec.sounds["hurt"]:   # OnDamaged: its hurt sound while it lives (HP > 0)
        from . import soundlib
        f = m.func(name)
        f.enter(saves=(31,), extra=8)
        f.mr(31, 3)
        f.lfs(1, soundlib.HP, 31)
        f.li(0, 0)
        f.stw(0, 0x50, 1)
        f.lfs(0, 0x50, 1)
        f.fcmpu(6, 1, 0)
        f.bc("le", 6, ".dead")
        f.bc("lt", 6, ".dead")
        soundlib.play(f, spec.sounds["hurt"], 31)
        f.label(".dead")
        f.leave()
        return f
    if s == 5 and spec.sounds and spec.sounds["count"]:   # UpdatePhase4: the stage's elapsed time kept (soundlib)
        f = m.func(name)
        f.enter()
        f.bl("snd_s5")
        f.leave()
        return f
    if s == 103 and spec.sounds and spec.sounds["count"]:   # GetSoundBankName: its own bank, once a stage (soundlib)
        f = m.func(name)
        f.enter()
        f.bl("snd_s103")
        f.leave()
        return f
    if s == 32:   # OnDied: the body part hidden (the exe has already run the kill: drops, count, score)
        f = m.func(name)
        _hide_ghost(f, spec, 3)
        if spec.on_died == "hide" and spec.body:
            lst, i = spec.body
            f.lwz(11, LIST_OFF[lst] + 4, 3)
            f.lwz(10, LIST_OFF[lst] + 8, 3)
            f.addi(12, 11, PART * i)
            f.cmplw(6, 12, 10)
            f.bclr("ge", 6)
            f.li(0, 0)
            f.stb(0, 41, 12)
        return f.blr()
    if s == 92:   # GetResourcePath(index) -> path or 0
        f = m.func(name)
        f.cmplwi(6, 4, len(spec.resources))
        f.bc("ge", 6, ".none")
        f.slwi(11, 4, 2)
        f.la(10, "t_paths")
        f.lwzx(3, 10, 11)
        f.blr()
        f.label(".none")
        f.li(3, 0)
        return f.blr()
    if s in (38, 93, 103):   # base returns 0 (no link target; no sound bank)
        f = m.func(name)
        f.li(3, 0)
        return f.blr()
    if s == 302:   # ShouldSync(phase, bit)
        f = m.func(name)
        f.cmplwi(6, 4, 9)
        f.bc("eq", 6, ".yes")
        f.cmplwi(6, 4, 5)
        f.bc("gt", 6, ".no")
        f.bc("eq", 6, ".p5")
        f.cmplwi(6, 4, 4)
        f.bc("eq", 6, ".p4")
        f.slwi(11, 4, 2)
        f.add(11, 3, 11)
        f.lwz(11, SYNC_MASK[0], 11)
        f.b(".test")
        f.label(".p4")
        f.lwz(11, SYNC_MASK[4], 3)
        f.b(".test")
        f.label(".p5")
        f.lwz(11, SYNC_MASK[5], 3)
        f.label(".test")
        f.and_(11, 11, 5)
        f.cntlzw(11, 11)
        f.srwi(11, 11, 5)
        f.xori(3, 11, 1)
        f.blr()
        f.label(".yes")
        f.li(3, 1)
        f.blr()
        f.label(".no")
        f.li(3, 0)
        return f.blr()
    if s == 22:   # TakeVoice: +52, then -1
        f = m.func(name)
        f.mr(11, 3)
        f.lwz(3, 52, 11)
        f.li(10, -1)
        f.stw(10, 52, 11)
        return f.blr()
    if s in MAILBOX:   # take: pointer to the data, pending byte cleared
        data, pend = MAILBOX[s]
        f = m.func(name)
        f.li(0, 0)
        f.stb(0, pend, 3)
        f.addi(3, 3, data)
        return f.blr()
    if s in (259, 288):   # part count
        off = LIST_OFF[1 if s == 259 else 2]
        f = m.func(name)
        f.lwz(11, off + 8, 3)
        f.lwz(10, off + 4, 3)
        f.subf(11, 10, 11)
        f.li(10, PART)
        f.divw(3, 11, 10)
        return f.blr()
    if s in (257, 287):   # TakePartEvent(i, u16* out, float* out) -> pending byte (+100), +101 cleared
        off = LIST_OFF[1 if s == 257 else 2]
        f = m.func(name)
        f.lwz(12, off + 4, 3)
        f.mulli(0, 4, PART)
        f.add(12, 12, 0)
        f.lhz(9, 94, 12)
        f.sth(9, 0, 5)
        f.lfs(0, 96, 12)
        f.stfs(0, 0, 6)
        f.lbz(3, 100, 12)
        f.li(0, 0)
        f.stb(0, 101, 12)
        return f.blr()
    if s == 204:   # Get_part2_104 -> (u16 +104 != 0)
        f = m.func(name)
        f.lwz(12, LIST_OFF[2] + 4, 3)
        f.mulli(0, 4, PART)
        f.add(12, 12, 0)
        f.lhz(11, 104, 12)
        f.cntlzw(11, 11)
        f.srwi(11, 11, 5)
        f.xori(3, 11, 1)
        return f.blr()
    if s == 172:   # PushPart1State(i, flip, visible, anim data, frame, finished, frame time)
        f = m.func(name)
        f.lwz(12, LIST_OFF[1] + 4, 3)
        f.mulli(0, 4, PART)
        f.add(12, 12, 0)
        f.stw(5, 48, 12)
        f.stb(6, 41, 12)
        f.stw(7, 4, 12)
        f.stw(8, 8, 12)
        f.stb(9, 40, 12)
        f.stw(10, 12, 12)
        return f.blr()
    if s == 173:   # PushPart2State(i, flip, visible, frame time)
        f = m.func(name)
        f.lwz(12, LIST_OFF[2] + 4, 3)
        f.mulli(0, 4, PART)
        f.add(12, 12, 0)
        f.stw(5, 48, 12)
        f.stb(6, 41, 12)
        f.stw(7, 12, 12)
        return f.blr()
    if s == 146:   # SetResists: 22 bytes by value in r4..r6 (64-bit registers, big endian)
        f = m.func(name)
        f.std(4, 520, 3)
        f.std(5, 528, 3)
        f.srdi(11, 6, 32)
        f.stw(11, 536, 3)
        f.srdi(11, 6, 16)
        f.sth(11, 540, 3)
        return f.blr()
    if s == 158:   # GetResists(out r3, this r4): 22 bytes copied
        f = m.func(name)
        for k in range(11):
            f.lhz(11, 520 + 2 * k, 4)
            f.sth(11, 2 * k, 3)
        return f.blr()
    if s in SHAPES:   # Pop*Shape(out) -> 1 with the next element copied, else 0
        vec, size, cur = SHAPES[s]
        f = m.func(name)
        f.lwz(9, vec + 4, 3)
        f.lwz(10, vec + 8, 3)
        f.lwz(11, cur, 3)
        f.mulli(12, 11, size)
        f.add(12, 9, 12)
        f.addi(0, 12, size)
        f.cmplw(6, 0, 10)
        f.bc("gt", 6, ".none")
        for k in range(0, size, 4):
            f.lwz(0, k, 12)
            f.stw(0, k, 4)
        f.addi(11, 11, 1)
        f.stw(11, cur, 3)
        f.li(3, 1)
        f.blr()
        f.label(".none")
        f.li(3, 0)
        return f.blr()
    if s == 107:   # ClearShapes
        f = m.func(name)
        f.li(0, 0)
        for vec, _, cur in SHAPES.values():
            f.lwz(11, vec + 4, 3)
            f.stw(11, vec + 8, 3)
            f.stw(0, cur, 3)
        return f.blr()
    clears = {98: (252, 220, 236, 268), 99: (252,), 100: (236,), 101: (220,), 102: (268,)}
    if s in clears:
        f = m.func(name)
        for vec in clears[s]:
            f.lwz(11, vec + 4, 3)
            f.stw(11, vec + 8, 3)
        return f.blr()
    if s in (226, 227):   # AddPart1(anim, mode, res) / AddPart2(anim, res)
        f = m.func(name)
        f.enter()
        if s == 226:
            f.mr(7, 6)
            f.mr(6, 5)
        else:
            f.mr(7, 5)
            f.li(6, 0)
        f.mr(5, 4)
        f.li(4, LIST_OFF[1 if s == 226 else 2])
        f.bl("_addpart")
        f.leave()
        return f
    return None


def _death_sound(f, spec, this):
    if spec.sounds and spec.sounds["death"]:
        from . import soundlib
        soundlib.play(f, spec.sounds["death"], this)


def _hide_ghost(f, spec, this):
    """The attack-box part hidden (a hidden part registers no box: sub_82256B88), whatever on_died says."""
    if not spec.ghost:
        return
    f.lwz(11, LIST_OFF[1] + 4, this)
    f.lwz(10, LIST_OFF[1] + 8, this)
    f.addi(12, 11, PART * spec.ghost[0])
    f.cmplw(6, 12, 10)
    f.bc("ge", 6, ".noghost")
    f.li(0, 0)
    f.stb(0, 41, 12)
    f.label(".noghost")


def _pushreq(m):
    """_pushreq(r3 = this, r4 = &request): push a 60-byte shot request onto +456 (begin +460, end +464, capacity
    +468), growing it through the exe's allocator (capacity doubles, at least 4), as each DLC base's own push_back and
    the DLC engine's push_shot do. Dropped when 16 are already queued or the allocation fails."""
    f = m.func("_pushreq")
    f.enter(saves=(31, 30, 29, 28))
    f.mr(31, 3)
    f.mr(30, 4)
    f.lwz(11, SHOT_VEC + 4, 31)
    f.lwz(10, SHOT_VEC + 8, 31)
    f.subf(9, 11, 10)
    f.cmplwi(6, 9, MAX_QUEUED * SHOT_REQ)
    f.bc("ge", 6, ".out")
    f.lwz(8, SHOT_VEC + 12, 31)
    f.addi(9, 10, SHOT_REQ)
    f.cmplwi(6, 11, 0)
    f.bc("eq", 6, ".grow")
    f.cmplw(6, 9, 8)
    f.bc("le", 6, ".room")
    f.label(".grow")
    f.subf(9, 11, 8)                     # capacity in elements * 2, at least 4
    f.li(8, SHOT_REQ)
    f.divwu(29, 9, 8)
    f.slwi(29, 29, 1)
    f.cmplwi(6, 29, 4)
    f.bc("ge", 6, ".cap")
    f.li(29, 4)
    f.label(".cap")
    f.mulli(3, 29, SHOT_REQ)
    f.la(11, "g_allocate")
    f.lwz(11, 0, 11)
    f.call_ptr(11)
    f.cmplwi(6, 3, 0)
    f.bc("eq", 6, ".out")
    f.mr(28, 3)
    f.lwz(4, SHOT_VEC + 4, 31)
    f.lwz(5, SHOT_VEC + 8, 31)
    f.mr(6, 28)
    f.label(".copy")
    f.cmplw(6, 4, 5)
    f.bc("ge", 6, ".copied")
    f.lwz(0, 0, 4)
    f.stw(0, 0, 6)
    f.addi(4, 4, 4)
    f.addi(6, 6, 4)
    f.b(".copy")
    f.label(".copied")
    f.lwz(3, SHOT_VEC + 4, 31)
    f.cmplwi(6, 3, 0)
    f.bc("eq", 6, ".nofree")
    f.la(11, "g_free")
    f.lwz(11, 0, 11)
    f.call_ptr(11)
    f.label(".nofree")
    f.lwz(9, SHOT_VEC + 8, 31)
    f.lwz(10, SHOT_VEC + 4, 31)
    f.subf(9, 10, 9)
    f.add(9, 28, 9)
    f.stw(28, SHOT_VEC + 4, 31)
    f.stw(9, SHOT_VEC + 8, 31)
    f.mulli(10, 29, SHOT_REQ)
    f.add(10, 28, 10)
    f.stw(10, SHOT_VEC + 12, 31)
    f.label(".room")
    f.lwz(11, SHOT_VEC + 8, 31)
    for k in range(0, SHOT_REQ, 4):
        f.lwz(0, k, 30)
        f.stw(0, k, 11)
    f.addi(11, 11, SHOT_REQ)
    f.stw(11, SHOT_VEC + 8, 31)
    f.label(".out")
    f.leave()


def _preload(m, spec):
    """s1 (vt+4) with own shots: one request of the shot module's key, which the stand-in constructor drains right
    after this call as a preload (sub_8248A690(type, id): ENEMY_AI.md §2.2, as Legion's init pushes its three)."""
    f = m.func("s1")
    f.enter(extra=0x50)
    f.li(0, 0)
    for k in range(0, SHOT_REQ, 4):
        f.stw(0, 0x60 + k, 1)
    f.li32(0, spec.shots["type"])
    f.stw(0, 0x60 + 16, 1)
    f.li32(0, spec.shots["id"])
    f.stw(0, 0x60 + 20, 1)
    f.addi(4, 1, 0x60)
    f.bl("_pushreq")
    f.leave()


def _init(m, spec):
    """s2 Init: the enemy's parts, its attack descriptor (its body box), its flags and gravity."""
    f = m.func("s2")
    f.enter(saves=(31,))
    f.mr(31, 3)
    for lst, anim, mode, res in spec.parts:
        f.mr(3, 31)
        f.li(4, LIST_OFF[lst])
        f.li(5, anim)
        f.li(6, mode)
        f.li(7, res)
        f.bl("_addpart")
    for i, v in sorted(spec.part_flags.items()):   # (M5) each part's own box flags (+124 -> sprite +0x3C)
        f.lwz(11, LIST_OFF[1] + 4, 31)
        f.lwz(10, LIST_OFF[1] + 8, 31)
        f.addi(12, 11, PART * i)
        f.cmplw(6, 12, 10)
        f.bc("ge", 6, ".pf%d" % i)
        f.li32(0, v)
        f.stw(0, 124, 12)
        f.label(".pf%d" % i)
    if spec.ghost:   # (M5) the extra attack descriptor: one 52-byte element, list 1, the ghost part
        f.li(3, 52)
        f.la(11, "g_allocate")
        f.lwz(11, 0, 11)
        f.call_ptr(11)
        f.cmplwi(6, 3, 0)
        f.bc("eq", 6, ".nodesc")
        f.li(0, 0)
        f.li(10, 13)
        f.mtctr(10)
        f.addi(9, 3, -4)
        f.label(".dzero")
        f.stwu(0, 4, 9)
        f.bdnz(".dzero")
        f.li(10, -1)
        f.stw(10, 0, 3)
        f.li(10, spec.ghost[0])
        f.stw(10, 4, 3)
        f.li(10, 1)
        f.stb(10, 8, 3)
        f.lfs(0, 492, 31)
        f.stfs(0, 20, 3)
        f.lfs(0, 488, 31)
        f.stfs(0, 24, 3)
        f.stw(3, 17440, 31)
        f.addi(10, 3, 52)
        f.stw(10, 17444, 31)
        f.stw(10, 17448, 31)
        f.li(10, 1)
        f.stb(10, 17432, 31)
        f.label(".nodesc")
    if spec.body:   # the main descriptor (+17452): part index, list, max HP / HP from the pushed stats, enabled
        lst, i = spec.body
        f.li(10, i)
        f.stw(10, 17456, 31)
        f.li(10, 1 if lst == 1 else 0)
        f.stb(10, 17460, 31)
        f.lfs(0, 492, 31)
        f.stfs(0, 17472, 31)
        f.lfs(0, 488, 31)
        f.stfs(0, 17476, 31)
        f.li(10, 0)
        f.stb(10, 17480, 31)
    else:
        f.li(10, 1)
        f.stb(10, 17480, 31)
    f.li32(10, 0x40000000 if spec.ghost else spec.attack_flags)
    f.stw(10, 476, 31)
    if spec.box is None:
        f.li(10, 1 if spec.gravity else 0)
        f.stb(10, 553, 31)
    else:   # (M2: gravity through the library's s163 and the box request: walker.py)
        from . import walker
        walker.init_tail(f, spec)
    f.leave()
    return f


# (EnemySpec.boss) getter slot: (its byte, raised while alive (False) or once dead (True))
BOSS_EVENTS = {13: (62, False), 14: (63, True), 35: (65, True)}


def _boss_getter(m, s):
    """s13 TakeBossStart / s14 TakeBossEvent63 / s35 GetFlag65 of a boss: the byte is raised (and kept: the stand-in
    latches +62 itself) when its condition holds, then returned, as hodai_engine.cpp's HODAI_MADE_BOSS sets them for a
    clone made a boss: +62 once a player is in its room (+544 target room == +545 own room) while it lives (+64 == 0),
    +63 and +65 once it is dead."""
    off, dead = BOSS_EVENTS[s]
    f = m.func("s%d" % s)
    f.lbz(10, 64, 3)
    f.cmpwi(6, 10, 0)
    if dead:
        f.bc("eq", 6, ".out")
    else:
        f.bc("ne", 6, ".out")
        f.lbz(10, 544, 3)
        f.lbz(11, 545, 3)
        f.cmpw(6, 10, 11)
        f.bc("ne", 6, ".out")
    f.li(10, 1)
    f.stb(10, off, 3)
    f.label(".out")
    f.lbz(3, off, 3)
    return f.blr()


def _empty(m, s):
    f = m.func("s%d" % s)
    return f.blr()


# ---------------------------------------------------------------------- the module
HOOKS = {1, 3, 4, 5, 6, 8, 9, 25, 31, 81, 83}   # empty in the base library: a static dummy keeps them empty


def build(spec, contract_data=None):
    """-> (Module, {slot: how}) with every routine and the 309 slots; how is "generic", "hand", "hook" or "zero"."""
    c = contract_data or contract()
    slots = {s["slot"]: s for s in c["slots"]}
    if len(slots) != SLOTS:
        raise SpecError("the contract lists %d slots" % len(slots))
    m = Module()
    _factory(m, spec.obj_size)
    _dllmain(m)
    _base_ctor(m, spec.obj_size, spec.boss)
    _vfree(m)
    _pfree(m)
    _addpart(m)
    if spec.shots:
        _pushreq(m)
    if spec.sounds:   # (own sounds: soundlib)
        from . import soundlib
        soundlib.add_library(m, spec)
    if spec.box is not None:   # (M2: movement; walker.py)
        from . import walker
        walker.add_library(m, spec)
    if spec.ai is not None:   # (M3: the AI's engine side and the compiled AI; ailib.py, aicomp.py)
        from . import ailib, aicomp
        ailib.add_library(m, spec)
        aicomp.emit(m, spec.ai)
    how = {}
    for s in range(SLOTS):
        if spec.patrol is not None:
            from . import walker
            if walker.add_hook(m, s, spec) is not None:
                how[s] = "hand"
                continue
        if spec.ai is not None:
            from . import ailib
            if ailib.add_hook(m, s, spec) is not None:
                how[s] = "hand"
                continue
        if s == 1 and spec.shots:
            _preload(m, spec)
            how[s] = "hand"
            continue
        if s in HOOKS and not (spec.sounds and ((s == 31 and spec.sounds["hurt"]) or (s == 5 and spec.sounds["count"]))):
            _empty(m, s)
            how[s] = "hook"
            continue
        if _hand(m, s, spec) is not None:
            how[s] = "hand"
            continue
        f = m.func("s%d" % s)
        try:
            generic(f, slots[s])
            how[s] = "generic"
        except NotGeneric as e:
            raise SpecError("slot %d (%s) has no generator: %s" % (s, slots[s]["name"], e))
    # data: the vtable, the name, the resource paths, module globals
    m.ro("vtable", lambda sym: struct.pack(">%dI" % SLOTS, *(sym["s%d" % s] for s in range(SLOTS))), size=4 * SLOTS)
    nm = spec.name.encode("ascii") + b"\0"
    m.ro("s_name", nm.ljust((len(nm) + 3) & ~3, b"\0"))
    for i, p in enumerate(spec.resources):
        b = p.encode("ascii") + b"\0"
        m.ro("s_path%d" % i, b.ljust((len(b) + 3) & ~3, b"\0"))
    m.ro("t_paths", lambda sym: struct.pack(">%dI" % len(spec.resources), *(sym["s_path%d" % i] for i in range(len(spec.resources)))),
         size=4 * len(spec.resources))
    m.rw("g_allocate", 4, align=8)
    m.rw("g_free", 4, align=4)
    return m, how

