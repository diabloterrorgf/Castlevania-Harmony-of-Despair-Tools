"""Milestone M3: the Enemy Maker's AI compiled to PowerPC for from-scratch enemies (FROM_SCRATCH_ENEMY_DESIGN.md
"M3 results"). No interpreter: each bytecode instruction becomes straight guest code.

The front end is the editor's own (hodlib/enemyai.py): rules, state machine and HoD Script all become HoD Script, which
its compiler turns into the VM's bytecode. That bytecode is the IR compiled here, so the language is never forked and
the reference VM (enemyai.Vm / tools/enemyai/hodai_vm.h) stays the specification.

How each part maps (aicomp.compile -> Program; emit(m, prog) adds ai_step and ai_enter to a module):
  the stack       its depth is static at every instruction (a data-flow pass checks it): stack slot k is the double at
                  r1 + 0x60 + 8k in ai_step's frame
  numbers         doubles (the VM's double stack; its f32 constants exactly), arithmetic inline (fadd/fsub/fmul/fdiv,
                  `/` by 0 is 0 as the VM), `%` through the library's ai_fmod (Python's %, exact)
  comparisons     1.0 / 0.0, NaN as the VM (unordered compares are false; != is true)
  variables       doubles in the enemy object (ailib.AI_VARS + 8 i)
  control flow    branches; GOTO calls ai_enter and ends the frame; WAIT stores wait_until and the next pc; END stores
                  the state's start; each frame starts at the stored pc (a compare chain over the few places it can
                  stop: state starts, after each WAIT, loop heads); no jump tables
  every           the timers (ailib.AI_VARS + 8 nvars + 8 slot), due at once in a new state, as the VM
  sensors, actions, chance / random: calls into the library (ailib: our engine), `this` in r3
  the frame budget  the VM stops a frame after 2000 instructions (a loop with no wait); here the count is kept per
                  straight run of code and checked at each loop's jump back: the frame stops at that loop head once
                  2000 are reached and goes on from there next frame. The VM can stop mid-iteration, or inside a state
                  whose straight code alone runs over 2000 instructions in one frame (which runs to its end here): the
                  one place the two may differ
`sound N` and `sound "NAME"` (format 2's EXT 38 / 43, own sounds 2026-12-01) call ailib's ai_gsound / ai_osound; the
other format-2 words stay refused. Refused for enemies made from scratch (check_ai): attack own and spawn; shoot unless the enemy has projectiles of its
own (M5: `shoot` then names one of them, ailib.ai_shoot); the AI mode "extend" (there is no AI of its own to run
beside).
"""
import re
import struct

from .. import enemyai as EA
from . import ailib

OPS = EA.OPS
OP = EA.OP
SLOT0 = 0x60
BUDGET = EA.OPS_PER_FRAME
# (bytecode format 2, enemyai.EXT and the functions after max: not in the PPC an own enemy's AI is compiled to yet)
NO_FORMAT2 = ("%s: enemies made from scratch can't use the newer AI words yet (velocity, room, offset, sin, ...; `sound` "
              "they have): only clones of DLC enemies and copies of base-game enemies have them")
SOUND_EXT = {38: "game", 43: "own"}   # (own sounds, 2026-12-01: `sound N` / `sound "NAME"`, the only EXT words compiled)
NO_PROJECTILES = ("no projectiles yet: an enemy made from scratch can't %s until it has projectiles of its own "
                  "(add one in its Shots tab; playing an attack animation with `attack N` works: its frames' hitbox 0 "
                  "hurts)")
NO_OWN_KIND = ("an enemy made from scratch can't %s: that needs a game enemy's own code (give it projectiles of its own "
               "in its Shots tab and `shoot` them)")


class CompileError(EA.ScriptError):
    pass


# ---------------------------------------------------------------------- the AI check for own enemies
def _scan(body, out, shots=False):
    for st in body:
        k = st[0]
        if k == "action" and st[2] in ("shoot", "attack_own", "spawn") and not (st[2] == "shoot" and shots):
            out.append((st[1], st[2]))
        elif k == "if":
            for _, b in st[2]:
                _scan(b, out, shots)
            if st[3]:
                _scan(st[3], out, shots)
        elif k in ("while", "every"):
            _scan(st[3], out, shots)


def check_script(script, own_shots=None):
    """Refuse what a from-scratch enemy can't do (ScriptError with the line), else None. own_shots: (M5) {name: (type,
    id)} of its own projectiles (then `shoot` is allowed, for those names only: the front end checks them)."""
    found = []
    for _, body, _ in EA.parse(script):
        _scan(body, found, bool(own_shots))
    if found:
        ln, what = min(found)
        if what == "shoot" or not own_shots:   # (no shots of its own: as before M5)
            raise EA.ScriptError(NO_PROJECTILES % {"shoot": "shoot", "attack_own": "use \"attack own\"",
                                                   "spawn": "spawn"}[what], ln)
        raise EA.ScriptError(NO_OWN_KIND % {"attack_own": "use \"attack own\"", "spawn": "spawn"}[what], ln)


def check_ai(ai, own_shots=None, sounds=None):
    """An own enemy's AI description checked -> (clean dict, script, bytecode or None). Mode "original" keeps its
    built-in behaviour; "replace" is the AI; "extend" is refused. own_shots: (M5) {name: (type, id)} of its own
    projectiles, the only ones `shoot` may name. sounds: the names of its own sounds (`sound "NAME"`). Raises
    ScriptError."""
    if isinstance(ai, dict) and ai.get("mode") == "extend":
        raise EA.ScriptError("an enemy made from scratch has no AI of its own to run beside yours: pick \"only my AI\"")
    try:
        clean, script, blob = EA.check(ai, sounds=list(sounds) if sounds else None,
                                       own_shots=dict(own_shots) if own_shots else None)
    except EA.ScriptError as ex:   # (no shots of its own: any shoot is "no projectiles yet", whatever it names)
        if not own_shots and str(ex).split(": ", 1)[-1].startswith("there is no projectile"):
            raise EA.ScriptError(NO_PROJECTILES % "shoot", ex.line)
        raise
    if blob is None:
        return clean, script, None
    try:
        check_script(script, own_shots)
        _check_format2(blob)
    except EA.ScriptError as ex:
        if clean.get("level") != "lua":
            raise
        raise _in_lua(clean, ex, list(sounds) if sounds else None)
    return clean, script, blob


def _in_lua(ai, ex, sounds):
    """A refusal of the script made from an AI in Lua, said for the Lua: its line, its word."""
    text = re.sub(r"^line \d+: ", "", str(ex))
    if ex.line:
        lines = EA.from_lua(ai, None, sounds)[1]
        return EA.ScriptError(text, lines[min(ex.line, len(lines)) - 1])
    m = re.match(r"(\w+): ", text)
    word = m.group(1) if m else ""
    call = {"hitbox": "attack_box", "hitbox_frame": "attack_box_of_frame", "path_move": "follow_path", "own_running": "own_state", "hit": "was_hit",
            "anim_frame": "animation_frame", "show": "(?:show|hide)", "teleport": "teleport\\w*", "randint": "random_int"}.get(word, word)
    for n, ln in enumerate(str(ai.get("lua") or "").split("\n"), 1):
        got = re.search(r"\bme:(%s)\b|\bmath\.(%s)\b" % (call, call), ln.split("--")[0]) if word else None
        if got:
            return EA.ScriptError("%s: an enemy made from scratch can't do that in the game yet" % got.group(0), n)
    return EA.ScriptError(text)


def _check_format2(blob):
    """Refuse the format-2 words the build (Program._analyse) refuses, with its message: every EXT but the two sound
    words, and the functions after max (velocity, room, offset, sin, ...)."""
    for _, op, arg, _ in decode(EA.load(blob)["code"]):
        if op == "EXT" and not (arg[0] in SOUND_EXT and arg[1] == 1):
            raise EA.ScriptError(NO_FORMAT2 % EA.EXT_NAMES.get(arg[0], "?"))
        if op == "FUNC" and FUNC_NAMES[arg] in EA.FORMAT2_FUNCTIONS:
            raise EA.ScriptError(NO_FORMAT2 % FUNC_NAMES[arg])


# ---------------------------------------------------------------------- decoding and analysis
def decode(code):
    """[(pc, op name, operand or None, next pc)] of the bytecode."""
    out, pc = [], 0
    while pc < len(code):
        op = OPS[code[pc]] if code[pc] < len(OPS) else None
        if op is None:
            raise CompileError("bad opcode %d at %d" % (code[pc], pc))
        n = pc + 1
        arg = None
        if op == "NUM":
            arg = struct.unpack_from(">f", code, n)[0]
            n += 4
        elif op in ("JMP", "JZ", "GOTO"):
            arg = struct.unpack_from(">H", code, n)[0]
            n += 2
        elif op in ("VAR", "SETVAR", "SENSOR", "FUNC", "BIN", "EVERY", "MOVE", "GRAVITY", "WALLS", "FACE", "SHOOT",
                    "SPAWN", "SAY", "ATTACK_OWN"):
            arg = code[n]
            n += 1
        elif op == "EXT":   # (format 2: its id and argument count; refused by Program._analyse)
            arg = (code[n], code[n + 1])
            n += 2
        out.append((pc, op, arg, n))
        pc = n
    return out


FUNC_NAMES = list(EA.FUNC_IDS)
# the cr6 conditions of each comparison (true when any holds; NaN sets none, so only != is true then)
CMP = {"<": ["lt"], "<=": ["lt", "eq"], ">": ["gt"], ">=": ["gt", "eq"], "==": ["eq"], "!=": ["ne"]}
EFFECT = {"NUM": 1, "VAR": 1, "SENSOR": 1, "SETVAR": -1, "BIN": -1, "NOT": 0, "NEG": 0, "JZ": -1, "JMP": 0, "EVERY": 0,
          "POP": -1, "MOVE": -1, "GRAVITY": 0, "WALLS": 0, "FACE": 0, "TURN": 0, "LEASH": -1, "JUMP": -1, "ANIM": -1,
          "ATTACK": -1, "SAY": 0, "WAIT": -1, "GOTO": 0, "END": 0, "SHOOT": -2}
ENDS = ("GOTO", "WAIT", "END")


class Program:
    """A compiled AI: its bytecode facts and what the module needs."""

    def __init__(self, blob, script=None, shots=None, sounds=None):
        self.blob = blob
        self.sounds = list(sounds or [])   # (own sounds: their names, by cue index)
        self.script = script
        self.shots = list(shots or [])   # (M5) its own projectiles' names, by shot index
        p = EA.load(blob)
        self.starts, self.nvars, self.neverys, self.strings = p["states"], p["nvars"], p["neverys"], p["strings"]
        self.code = p["code"]
        self.ins = decode(self.code)
        self.at = {pc: i for i, (pc, _, _, _) in enumerate(self.ins)}
        self.state_of = {}
        bounds = sorted(self.starts) + [len(self.code)]
        for s, st in enumerate(self.starts):
            end = min(b for b in bounds if b > st)
            for pc, _, _, _ in self.ins:
                if st <= pc < end:
                    self.state_of[pc] = s
        self._analyse()

    @property
    def area(self):
        return ailib.area_size(self.nvars, self.neverys, self.shoots, self.game_sounds or self.own_sounds)

    @property
    def obj_size(self):
        return (ailib.AI + self.area + 15) & ~15

    def _analyse(self):
        self.shoots, self.shot_of = False, {}
        self.game_sounds = self.own_sounds = False
        for pc, op, arg, n in self.ins:
            if op == "SHOOT" and self.shots:   # (M5: "type:id:name", the name one of its own)
                nm = self.strings[arg].split(":", 2)[-1] if arg < len(self.strings) else None
                if nm not in self.shots:
                    raise CompileError("shoot %r: not one of its own projectiles" % nm)
                self.shoots = True
                self.shot_of[pc] = self.shots.index(nm)
                continue
            if op in ("SHOOT", "SPAWN", "ATTACK_OWN"):
                raise CompileError(NO_PROJECTILES % op.lower().replace("_", " "))
            if op == "EXT" and arg[0] in SOUND_EXT and arg[1] == 1:
                if SOUND_EXT[arg[0]] == "own":
                    if not self.sounds:
                        raise CompileError('sound "...": this enemy has no sounds of its own')
                    self.own_sounds = True
                else:
                    self.game_sounds = True
                continue
            if op == "EXT" or (op == "FUNC" and FUNC_NAMES[arg] in EA.FORMAT2_FUNCTIONS):
                raise CompileError(NO_FORMAT2 % (EA.EXT_NAMES.get(arg[0], "?") if op == "EXT" else FUNC_NAMES[arg]))
            if op == "BIN" and EA.BINOPS[arg] in ("and", "or"):
                raise CompileError("a BIN and/or (never emitted by the editor's compiler)")
            if op in ("JMP", "JZ") and arg not in self.at:
                raise CompileError("a jump into the middle of an instruction")
            if op == "GOTO" and arg >= len(self.starts):
                raise CompileError("goto to no state")
            if op in ("VAR", "SETVAR") and arg >= self.nvars:
                raise CompileError("a variable out of range")
            if op == "EVERY" and arg >= self.neverys:
                raise CompileError("an every block out of range")
        # static stack depth at each instruction (from each state start at depth 0)
        depth = {}
        work = [(st, 0) for st in self.starts]
        while work:
            pc, d = work.pop()
            if pc in depth:
                if depth[pc] != d:
                    raise CompileError("the stack depth differs at %d" % pc)
                continue
            if pc not in self.at:
                raise CompileError("code runs off its end at %d" % pc)
            depth[pc] = d
            _, op, arg, n = self.ins[self.at[pc]]
            if op == "FUNC":
                eff = 0 if FUNC_NAMES[arg] in ("chance", "abs") else -1
                need = 1 if eff == 0 else 2
            elif op == "EXT":   # (pops its n arguments, pushes its answer: a statement pops that)
                eff, need = 1 - arg[1], arg[1]
            else:
                eff = EFFECT[op]
                need = {"SETVAR": 1, "BIN": 2, "NOT": 1, "NEG": 1, "JZ": 1, "EVERY": 1, "POP": 1, "MOVE": 1,
                        "LEASH": 1, "JUMP": 1, "ANIM": 1, "ATTACK": 1, "WAIT": 1, "SHOOT": 2}.get(op, 0)
            if d < need:
                raise CompileError("the stack runs out at %d" % pc)
            if op == "WAIT" and d != 1:
                raise CompileError("a wait with values left on the stack at %d" % pc)
            nd = d + eff
            if op == "WAIT":   # (the next frame after the wait goes on from here, stack empty)
                if n not in self.at:
                    raise CompileError("a wait as the very last instruction at %d: nothing to go on with after it "
                                       "(the VM would run off the code's end; the editor's compiler never makes this)"
                                       % pc)
                work.append((n, nd))
            if op in ENDS:
                continue
            if op == "JMP":
                work.append((arg, nd))
                continue
            if op == "JZ":
                work.append((arg, nd))
            work.append((n, nd))
        self.depth = depth
        self.max_depth = max([d + 1 for d in depth.values()] + [1])
        if self.max_depth > 64:
            raise CompileError("the stack is too deep")
        # where a frame can go on from: state starts, after each WAIT, loop heads (backward jump targets)
        resume = set(self.starts)
        self.loop_heads = set()
        for pc, op, arg, n in self.ins:
            if op == "WAIT" and n in self.at and pc in depth:
                resume.add(n)
            if op == "JMP" and arg <= pc and pc in depth:
                if depth.get(arg) != 0:
                    raise CompileError("a loop head with values on the stack at %d" % arg)
                self.loop_heads.add(arg)
                resume.add(arg)
        for r in resume:   # (every resume point was reached by the depth pass: anything else is a compiler bug)
            if r not in depth or r not in self.at:
                raise CompileError("internal error: resume point %d has no analysed code" % r)
        self.resume = sorted(resume)
        # blocks: leaders and how many instructions each one runs (for the frame budget)
        leaders = set(self.starts) | set(self.resume)
        for pc, op, arg, n in self.ins:
            if op in ("JMP", "JZ"):
                leaders.add(arg)
                leaders.add(n)
            if op in ENDS:
                leaders.add(n)
        self.leaders = {l for l in leaders if l in self.at}
        self.block_ops = {}
        for l in self.leaders:
            i, c = self.at[l], 0
            while i < len(self.ins):
                c += 1
                pc, op, _, n = self.ins[i]
                if op in ("JMP", "JZ") or op in ENDS or n in self.leaders:
                    break
                i += 1
            self.block_ops[l] = c
        # the constants (doubles of the f32 numbers, as the VM reads them)
        self.consts = []
        for pc, op, arg, n in self.ins:
            if op == "NUM" and arg not in self.consts and not (arg != arg):
                self.consts.append(arg)


def compile(ai_or_script, own=True, own_shots=None, sounds=None):
    """An AI description (dict) or HoD Script text -> Program (checked for an own enemy). own_shots: (M5) its own
    projectiles {name: (type, id)}, in shot-index order (dicts keep it): `shoot NAME` fires shot index k. sounds: its
    own sounds' names, in cue order (`sound "NAME"` plays cue k)."""
    sh = dict(own_shots or {})
    sn = list(sounds or [])
    if isinstance(ai_or_script, str):
        script = ai_or_script
        if own:
            check_script(script, sh)
        blob, _ = EA.compile_script(script, sounds=sn or None, own_shots=sh if own and sh else None)
    else:
        clean, script, blob = check_ai(ai_or_script, sh, sn) if own else EA.check(ai_or_script, sounds=sn or None)
        if blob is None:
            raise CompileError("this AI is \"original\": the enemy keeps its built-in behaviour")
    return Program(blob, script, list(sh), sn)


# ---------------------------------------------------------------------- code generation
def _kc(prog, v):
    return 8 * prog.consts.index(v)


def emit(m, prog, long_branches=None):
    """Add ai_enter and ai_step (and their data) for prog to module m. long_branches None: chosen by size."""
    _enter(m, prog)
    if long_branches is None:
        from .ppcasm import Module
        probe = Module()
        f = _step(probe, prog, False)
        long_branches = 4 * len(f.code) > 30000
    _step(m, prog, long_branches)
    m.ro("k_aic", struct.pack(">%dd" % len(prog.consts), *prog.consts) if prog.consts else b"\0" * 8, align=8)
    m.ro("t_aistarts", struct.pack(">%dI" % len(prog.starts), *prog.starts))
    return long_branches


def _enter(m, prog):
    """ai_enter(this, r4 state): hodai::enter (pc = the state's start, entered = time, no wait, every timers due)."""
    f = m.func("ai_enter")
    f.stw(4, ailib.AI_STATE, 3)
    f.slwi(9, 4, 2)
    f.la(10, "t_aistarts")
    f.lwzx(9, 10, 9)
    f.stw(9, ailib.AI_PC, 3)
    f.lfd(0, ailib.AI_TIME, 3)
    f.stfd(0, ailib.AI_ENTERED, 3)
    f.la(12, "k_ai")
    f.lfd(0, ailib.K["zero"], 12)
    f.stfd(0, ailib.AI_WAIT, 3)
    if prog.neverys:
        f.lfd(0, ailib.K["m1e9"], 12)
        last = ailib.AI_VARS + 8 * prog.nvars
        for i in range(prog.neverys):
            f.stfd(0, last + 8 * i, 3)
    f.blr()


def _step(m, prog, long_br):
    f = m.func("ai_step")
    f.enter(saves=(31, 30, 29, 28), extra=SLOT0 - 0x50 + 8 * prog.max_depth)
    f.mr(31, 3)
    f.la(28, "k_ai")
    f.la(29, "k_aic")
    K = ailib.K
    last_off = ailib.AI_VARS + 8 * prog.nvars
    n = [0]

    def new():
        n[0] += 1
        return ".x%d" % n[0]

    def slot(k):
        return SLOT0 + 8 * k

    def jcond(cond, target):
        if not long_br:
            return f.bc(cond, 6, target)
        inv = {"eq": "ne", "ne": "eq", "lt": "ge", "ge": "lt", "gt": "le", "le": "gt"}[cond]
        skip = new()
        f.bc(inv, 6, skip)
        f.b(target)
        f.label(skip)

    def boolset(conds, d):
        """slot d = 1.0 when any of the cr6 conditions holds, else 0.0."""
        t, e = new(), new()
        for c in conds:
            f.bc(c, 6, t)
        f.lfd(3, K["zero"], 28)
        f.b(e)
        f.label(t)
        f.lfd(3, K["one"], 28)
        f.label(e)
        f.stfd(3, slot(d), 1)

    def call(fn):
        f.mr(3, 31)
        f.bl(fn)

    # the frame: frame++, time += 1/60; within a wait: nothing more
    f.lwz(9, ailib.AI_FRAME, 31)
    f.addi(9, 9, 1)
    f.stw(9, ailib.AI_FRAME, 31)
    f.lfd(1, ailib.AI_TIME, 31)
    f.lfd(2, K["dt"], 28)
    f.fadd(1, 1, 2)
    f.stfd(1, ailib.AI_TIME, 31)
    f.lfd(2, ailib.AI_WAIT, 31)
    f.fcmpu(6, 1, 2)
    jcond("lt", ".ret")
    f.li(30, 0)
    f.lwz(0, ailib.AI_PC, 31)
    for r in prog.resume:
        f.cmplwi(6, 0, r)
        jcond("eq", ".p%d" % r)
    f.mr(3, 31)                          # (a pc it can't go on from: state 0 again)
    f.li(4, 0)
    f.bl("ai_enter")
    f.b(".ret")
    for pc, op, arg, nxt in prog.ins:
        if pc not in prog.depth:
            continue                     # (unreachable)
        d = prog.depth[pc]
        f.label(".p%d" % pc)
        if pc in prog.leaders:
            f.addi(30, 30, prog.block_ops[pc])
        if op == "NUM":
            if arg != arg:
                f.lfd(0, K["zero"], 28)
                f.fsub(0, 0, 0)          # (never: the editor's numbers are finite)
            else:
                f.lfd(0, _kc(prog, arg), 29)
            f.stfd(0, slot(d), 1)
        elif op == "VAR":
            f.lfd(0, ailib.AI_VARS + 8 * arg, 31)
            f.stfd(0, slot(d), 1)
        elif op == "SETVAR":
            f.lfd(0, slot(d - 1), 1)
            f.stfd(0, ailib.AI_VARS + 8 * arg, 31)
        elif op == "SENSOR":
            call("ai_s%d" % arg)
            f.stfd(1, slot(d), 1)
        elif op == "FUNC":
            name = FUNC_NAMES[arg]
            if name == "chance":         # random01() * 100 < p
                call("ai_random01")
                f.lfd(2, K["c100"], 28)
                f.fmul(1, 1, 2)
                f.lfd(2, slot(d - 1), 1)
                f.fcmpu(6, 1, 2)
                boolset(["lt"], d - 1)
            elif name == "random":       # a + (b - a) * random01()
                call("ai_random01")
                f.lfd(2, slot(d - 2), 1)
                f.lfd(3, slot(d - 1), 1)
                f.fsub(3, 3, 2)
                f.fmul(3, 3, 1)
                f.fadd(3, 2, 3)
                f.stfd(3, slot(d - 2), 1)
            elif name == "abs":
                f.lfd(0, slot(d - 1), 1)
                f.fabs(0, 0)
                f.stfd(0, slot(d - 1), 1)
            else:                        # min: a < b ? a : b; max: a > b ? a : b
                f.lfd(1, slot(d - 2), 1)
                f.lfd(2, slot(d - 1), 1)
                f.fcmpu(6, 1, 2)
                keep = new()
                f.bc("lt" if name == "min" else "gt", 6, keep)
                f.fmr(1, 2)
                f.label(keep)
                f.stfd(1, slot(d - 2), 1)
        elif op == "BIN":
            o = EA.BINOPS[arg]
            f.lfd(1, slot(d - 2), 1)
            f.lfd(2, slot(d - 1), 1)
            if o in "+-*":
                {"+": f.fadd, "-": f.fsub}.get(o, lambda a, b, c: f.fmul(a, b, c))(1, 1, 2)
                f.stfd(1, slot(d - 2), 1)
            elif o == "/":               # b != 0 ? a / b : 0 (NaN b: divided, as the VM)
                f.lfd(0, K["zero"], 28)
                f.fcmpu(6, 2, 0)
                z, e = new(), new()
                f.bc("eq", 6, z)
                f.fdiv(1, 1, 2)
                f.b(e)
                f.label(z)
                f.fmr(1, 0)
                f.label(e)
                f.stfd(1, slot(d - 2), 1)
            elif o == "%":
                f.bl("ai_fmod")
                f.stfd(1, slot(d - 2), 1)
            else:
                f.fcmpu(6, 1, 2)
                boolset(CMP[o], d - 2)
        elif op == "NOT":
            f.lfd(1, slot(d - 1), 1)
            f.lfd(0, K["zero"], 28)
            f.fcmpu(6, 1, 0)
            boolset(["eq"], d - 1)
        elif op == "NEG":
            f.lfd(1, slot(d - 1), 1)
            f.fneg(1, 1)
            f.stfd(1, slot(d - 1), 1)
        elif op == "JZ":
            f.lfd(1, slot(d - 1), 1)
            f.lfd(0, K["zero"], 28)
            f.fcmpu(6, 1, 0)
            jcond("eq", ".p%d" % arg)
        elif op == "JMP":
            if arg <= pc:                # a loop's jump back: the frame budget
                f.cmpwi(6, 30, BUDGET)
                jcond("lt", ".p%d" % arg)
                f.li32(0, arg)
                f.stw(0, ailib.AI_PC, 31)
                f.b(".ret")
            else:
                f.b(".p%d" % arg)
        elif op == "GOTO":
            f.mr(3, 31)
            f.li(4, arg)
            f.bl("ai_enter")
            f.b(".ret")
        elif op == "WAIT":               # wait_until = time + (w > 0 ? w : 0); on from the next instruction
            f.lfd(1, slot(d - 1), 1)
            f.lfd(0, K["zero"], 28)
            f.fcmpu(6, 1, 0)
            pos = new()
            f.bc("gt", 6, pos)
            f.fmr(1, 0)
            f.label(pos)
            f.lfd(2, ailib.AI_TIME, 31)
            f.fadd(1, 2, 1)
            f.stfd(1, ailib.AI_WAIT, 31)
            f.li32(0, nxt)
            f.stw(0, ailib.AI_PC, 31)
            f.b(".ret")
        elif op == "EVERY":              # due = time - last >= period; then last = time
            off = last_off + 8 * arg
            f.lfd(1, ailib.AI_TIME, 31)
            f.lfd(2, off, 31)
            f.fsub(1, 1, 2)
            f.lfd(2, slot(d - 1), 1)
            f.fcmpu(6, 1, 2)
            due, e = new(), new()
            f.bc("gt", 6, due)
            f.bc("eq", 6, due)
            f.lfd(3, K["zero"], 28)
            f.b(e)
            f.label(due)
            f.lfd(1, ailib.AI_TIME, 31)
            f.stfd(1, off, 31)
            f.lfd(3, K["one"], 28)
            f.label(e)
            f.stfd(3, slot(d - 1), 1)
        elif op == "END":
            f.li32(0, prog.starts[prog.state_of[pc]])
            f.stw(0, ailib.AI_PC, 31)
            f.b(".ret")
        elif op == "POP":
            pass
        elif op == "MOVE":
            f.lfd(1, slot(d - 1), 1)
            f.mr(3, 31)
            f.li(4, arg)
            f.bl("ai_move")
        elif op in ("GRAVITY", "WALLS"):
            f.mr(3, 31)
            f.li(4, 1 if arg else 0)
            f.bl("ai_" + op.lower())
        elif op == "FACE":
            f.mr(3, 31)
            f.li(4, arg)
            f.bl("ai_face")
        elif op == "TURN":
            call("ai_turn")
        elif op in ("LEASH", "JUMP", "ANIM", "ATTACK"):
            f.lfd(1, slot(d - 1), 1)
            call("ai_" + op.lower())
        elif op == "SAY":
            f.mr(3, 31)
            f.li(4, arg)
            f.bl("ai_say")
        elif op == "EXT":     # (own sounds: `sound N` / `sound "NAME"`, one argument; the answer 0)
            f.lfd(1, slot(d - 1), 1)
            f.mr(3, 31)
            f.bl("ai_osound" if SOUND_EXT[arg[0]] == "own" else "ai_gsound")
            f.lfd(0, K["zero"], 28)
            f.stfd(0, slot(d - 1), 1)
        elif op == "SHOOT":   # (M5: speed, angle on the stack; its own shot's index)
            f.lfd(1, slot(d - 2), 1)
            f.lfd(2, slot(d - 1), 1)
            f.mr(3, 31)
            f.li(4, prog.shot_of[pc])
            f.bl("ai_shoot")
        else:
            raise CompileError("no code for %s" % op)
    f.label(".ret")
    f.leave()
    return f


def layout_doc(prog=None):
    """The AI's object fields as a table (for the design doc)."""
    rows = [(off, name, typ) for name, off, typ in ailib.FIELDS]
    if prog:
        rows.append((ailib.AI_VARS, "variables (%d)" % prog.nvars, "f64 each"))
        rows.append((ailib.AI_VARS + 8 * prog.nvars, "every timers (%d)" % prog.neverys, "f64 each"))
    return rows
