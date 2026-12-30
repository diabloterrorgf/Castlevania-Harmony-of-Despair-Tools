"""An enemy's AI in the old language (HoD Script, hodlib/enemyai.py) -> the same AI in Lua for OpenHoD's script enemies
(T-em-script-enemies step 4, docs/research/SCRIPT_ENEMIES_PLAN.md 4.4).

    convert(src, "snort", anims=[...]) -> Converted: .lua, .notes, .states, .values

The Lua does the same calls in the same frames, random numbers included: tools/enemyrun/runner.cpp runs both side by side
(hodlib/test_enemylua.py does it for the 85 presets and every other AI in the repository). What keeps that exact:
  * a written number is a 32-bit float in both (the engine reads an enemy's script so: bh_enemyscript.h es_numeral);
  * 0 counts as no, an unset value is 0 (`values`), dividing by 0 gives 0 (a small `div` where the divisor can be 0);
  * the old pair `state x` (does something, goes on) / `state x__loop` becomes one state with on_enter and each_frame.
What makes it readable: speeds in pixels a second, names for animations, sounds and settings, yes / no values as true and
false, values that only one run of a state needs as locals, and every comment of the old text at its place."""
import os
import re
import struct

from . import enemyai, soundnames

KEYWORDS = set("and break do else elseif end false for function goto if in local nil not or repeat return then true until while".split())
TAKEN = {"me", "enemy", "hod", "math", "string", "table", "div", "mod", "sign", "angle", "numbered", "randint", "print", "type", "next", "pairs", "ipairs",
         "select", "error", "assert", "pcall"}
WIDTH = 118
YESNO = {"facing_player": "facing_player", "on_ground": "on_ground", "wall_ahead": "wall_ahead", "ledge_ahead": "ledge_ahead",
         "anim_done": "animation_done"}
YESNO_EXT = {"hard_mode": "hard_mode", "hit": "was_hit", "in_water": "in_water", "sees_player": "sees_player", "has_path": "has_path",
             "own_running": "own_state_running"}
NUMBERS = {"hp": "hp", "hp_percent": "hp_percent", "time_in_state": "time_in_state", "players": "players"}
NUMBERS_EXT = {"frame_time": "frame_time", "anim_frame": "animation_frame", "room_left": "room_left", "room_right": "room_right"}
NOT_BELOW_0 = {"distance(player)", "distance(home)", "time_in_state", "players"} | set(YESNO)
MOVES = {0: "stop", 1: "walk_toward", 2: "walk_away", 3: "walk_forward", 4: "go_home", 5: "patrol", 6: "fly_toward", 7: "hover"}
SIDES = {v: k for k, v in enemyai.FACES.items()}
LOOP_NOTE = "this loop has no wait: all its rounds run in one frame here; the old language cut it after 2,000 steps and went on in the next"
OR, AND, CMP, ADD, MUL, UNARY, ATOM = range(1, 8)


class Converted:
    """lua: the script's text. notes: [(line of the old text, what to know)]. For the proof: states [(old name, new name,
    True: it is that state's on_enter)], values [(old name, new name, what it can be)] of the values kept in `me`: "yesno",
    "number", "whole" (only whole numbers), each with "+" behind it when it is never below 0."""
    def __init__(self):
        self.lua, self.notes, self.states, self.values = "", [], [], []


def f32(v):
    return struct.unpack("<f", struct.pack("<f", v))[0]


def number(v):
    """The number as Lua text: the digits the old text had."""
    s = repr(float(v))
    return s[:-2] if s.endswith(".0") else s


def game_sounds():
    """The game's sound names in the order of its table: a name's place is its number ("": the game's files are not there to say it)."""
    return soundnames.names()


def anim_names(names):
    """The author's names of an enemy's animations as a script gives them: small letters, digits and _, each once; an
    animation without a name is animation_<number>."""
    out = []
    for i, n in enumerate(names or ()):
        n = re.sub(r"[^a-z0-9]+", "_", str(n or "").lower()).strip("_")
        n = "animation_%d" % i if not n else n if n[0].isalpha() else "a_" + n
        k, m = n, 2
        while k in out:
            k, m = "%s_%d" % (n, m), m + 1
        out.append(k)
    return out


ANIMS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ai_animations.json")
_anims = None


def base_anims(base):
    """The names of the animations of one of the game's enemies (ai_animations.json), as far as anyone wrote them down; [] when
    nothing is known. A name's place is its number; the ones without a name are animation_<number>, up to more than any has."""
    global _anims
    if _anims is None:
        import json
        with open(ANIMS_FILE, encoding="utf-8") as f:
            _anims = json.load(f)
    known = {int(k): v for k, v in _anims.get(base or "", {}).items()}
    return [known.get(i, "animation_%d" % i) for i in range(max(max(known) + 1, 128))] if known else []


def base_settings(base):
    """[(name, expression)] of the values a copy of `base` can ask for with me:setting: the level editor's placement
    settings in its order, then the base's own values. What EnemyScriptDef::settings takes."""
    import json
    out = []
    p = os.path.join(enemyai.PLACEMENT_DIR, "%s.json" % base)
    if base and os.path.basename(p)[:-5] == base and os.path.isfile(p):
        with open(p, encoding="utf-8") as f:
            for k in json.load(f)["settings"]:
                name, n = str(k["label"]), 2
                while name in [o[0] for o in out]:   # (two boxes with one label)
                    name, n = "%s %d" % (k["label"], n), n + 1
                out.append((name, str(k["expr"])))
    for name, (off, kind, _) in enemyai.OWN_VALUES.get(base, {}).items():
        out.append((name, "field(%d, %s) != 0" % (off, kind)))
    return out


# ------------------------------------------------------------------------------------------------ the old script's tree
def _is_num(e):
    return e[0] == "num" or (e[0] == "neg" and _is_num(e[1]))


def _const(e):
    return e[1] if e[0] == "num" else -_const(e[1])


def _exprs(st):
    """The statement's own expressions, in the order they are worked out (not those of the blocks in it)."""
    k = st[0]
    if k == "if":
        return [c for c, _ in st[2]]
    if k in ("while", "every", "wait"):
        return [st[2]]
    if k == "set":
        return [st[3]]
    if k == "action":
        a = st[3]
        return [x for key in ("speed", "angle", "value", "arg") for x in [a.get(key)] if isinstance(x, tuple)] + list(a.get("args") or [])
    return []


def _blocks(st):
    if st[0] == "if":
        return [b for _, b in st[2]] + ([st[3]] if st[3] else [])
    return [st[3]] if st[0] in ("while", "every") else []


def _walk(body):
    for st in body:
        yield st
        for b in _blocks(st):
            yield from _walk(b)


def _walk_live(body):
    for st in _live(body):
        yield st
        for b in _blocks(st):
            yield from _walk_live(b)


def _vars(e):
    if e[0] == "var":
        yield e[1]
    elif e[0] in ("func", "ext"):
        for a in e[2]:
            yield from _vars(a)
    elif e[0] == "bin":
        yield from _vars(e[2])
        yield from _vars(e[3])
    elif e[0] in ("not", "neg"):
        yield from _vars(e[1])


def _plain(body):
    """The block without an `if 1:` around lines that always run (the Rules and State machine pages write those)."""
    out = []
    for st in body:
        if st[0] == "if":
            if len(st[2]) == 1 and not st[3] and _is_num(st[2][0][0]) and _const(st[2][0][0]) != 0:
                out += _plain(st[2][0][1])
                continue
            st = ("if", st[1], [(c, _plain(b)) for c, b in st[2]], _plain(st[3]) if st[3] else st[3])
        elif st[0] in ("while", "every"):
            st = st[:3] + (_plain(st[3]),)
        out.append(st)
    return out


def _live(body):
    """The statements that can run: nothing behind a goto or stop in the same block."""
    for i, st in enumerate(body):
        if st[0] in ("goto", "stop"):
            return body[:i + 1]
    return body


def _open_reads(body, known):
    """(the values the block may read before it has set them, the ones set when it is through; None: it never is)."""
    out, known = set(), set(known)
    for st in _live(body):
        for e in _exprs(st):
            out |= set(_vars(e)) - known
        if st[0] == "set":
            known.add(st[2])
        elif st[0] in ("goto", "stop"):
            return out, None
        elif st[0] == "if":
            ends = []
            for b in _blocks(st):
                o, k = _open_reads(b, known)
                out |= o
                if k is not None:
                    ends.append(k)
            if not st[3]:
                ends.append(known)
            if not ends:
                return out, None
            known = set.intersection(*ends)
        elif st[0] in ("while", "every"):
            out |= _open_reads(st[3], known)[0]
    return out, known


def _uses(st, var):
    return any(var in _vars(e) for e in _exprs(st)) or (st[0] == "set" and st[2] == var)


def _inside(st, var):
    return any(_uses(s, var) for b in _blocks(st) for s in _walk(b))


class _Comments:
    """The old text's comments: behind a line, and the ones on lines of their own above it."""
    def __init__(self, src):
        self.behind, self.above, self.arms, self.end = {}, {}, {}, []
        lines = src.replace("\t", "    ").split("\n")
        own, last, col = [], None, 0   # last: the line whose comment goes on in the next lines, when they stand under it
        heads = []                     # (indent, line of the if) of the open ifs
        for n, raw in enumerate(lines, 1):
            code, sign, text = raw.partition("#")
            text = text.strip()
            if code.strip():
                if own:
                    self.above[n] = own
                own, last = [], None
                if sign and text:
                    self.behind[n], last, col = text, n, len(code)
                ind = len(code) - len(code.lstrip(" "))
                word = code.split()[0].rstrip(":")
                heads = [h for h in heads if h[0] < ind or (h[0] == ind and word in ("elif", "else"))]
                if word == "if":
                    heads.append((ind, n))
                elif word in ("elif", "else") and heads:
                    self.arms.setdefault(heads[-1][1], []).append(n)
            elif sign:
                if last is not None and len(code) >= max(col - 2, 12) and text:
                    self.behind[last] += " " + text
                else:
                    own.append(text)
                    last = None
            else:
                last = None
                if own and own[-1] is not None:
                    own.append(None)   # (an empty line: the comment above it stands alone)
        self.end = own


class _Convert:
    def __init__(self, src, id, anims, sounds, base, own_shots, whole=False):
        self.is_whole_shape = whole
        self.id, self.anims, self.sounds, self.base, self.own_shots = id, anims, [str(s) for s in sounds or []], base, own_shots
        self.out = Converted()
        # (the old compiler first: a script it refuses is no AI, and its message names the line)
        enemyai.compile_script(src, base=base, sounds=sounds, own_shots=own_shots)
        self.states = [(n, b if whole else _plain(b), ln) for n, b, ln in enemyai.parse(src)]
        led = {s[2] for _, b, _ in self.states for s in _walk_live(b) if s[0] == "goto"}
        # (a state that does nothing and that nothing leads to: the pages write such ones)
        self.states = [s for i, s in enumerate(self.states) if whole or i == 0 or s[0] in led or [x[0] for x in s[1]] != ["stop"]]
        self.comments = _Comments(src)
        self.settings = base_settings(base)
        self.helpers = set()
        self.lines = []
        self.facts = []   # (values known to be above 0 here)
        names = {v for _, b, _ in self.states for s in _walk(b) for e in _exprs(s) for v in _vars(e)}
        self.sets = {}
        for _, b, _ in self.states:
            for s in _walk(b):
                if s[0] == "set":
                    self.sets.setdefault(s[2], []).append(s[3])
        self.names = {}
        from . import luaenemy
        calls = set(luaenemy.data()["calls"])
        for v in sorted(names | set(self.sets)):
            n = v
            while n in KEYWORDS or n in TAKEN or n in calls or n in self.names.values():
                n += "_"
            self.names[v] = n
        kept = set()
        for _, b, _ in self.states:
            kept |= _open_reads(b, ())[0]
        self.kept = kept   # (values that live from one run to the next: me.<name>; the others are locals)
        self.flags = self.find_flags(names | set(self.sets))
        self.good = self.fix(self.is_not_below_0)
        self.above = self.fix(self.is_above_0, kept)
        self.whole = self.fix(self.is_whole)
        self.pairs = {} if whole else self.find_pairs()

    # ---- what is known of the values
    def fix(self, test, never=()):
        """The values all of whose settings pass the test (which may ask about these values again)."""
        ok = set(self.sets) - set(never)
        if test == self.is_not_below_0 or test == self.is_whole:
            ok |= {v for v in self.names if v not in self.sets}   # (never set: 0)
        while True:
            bad = {v for v in ok if v in self.sets and not all(test(e, ok) for e in self.sets[v])}
            if not bad:
                return ok
            ok -= bad

    def is_not_below_0(self, e, ok):
        k = e[0]
        if _is_num(e):
            return _const(e) >= 0
        if k == "var":
            return e[1] in ok or e[1] in self.flags or any(e[1] in f for f in self.facts)
        if k == "sensor":
            return e[1] in NOT_BELOW_0
        if k == "ext":
            return e[1] in YESNO_EXT or e[1] in ("frame_time", "anim_frame")
        if k == "func":
            a = [self.is_not_below_0(x, ok) for x in e[2]]
            return e[1] in ("abs", "sqrt", "chance") or (e[1] == "max" and any(a)) or (e[1] in ("min", "random", "randint", "floor", "round") and all(a))
        if k == "bin":
            if e[1] in ("+", "*", "/"):
                return self.is_not_below_0(e[2], ok) and self.is_not_below_0(e[3], ok) or (e[1] == "*" and e[2] == e[3] and e[2][0] == "var")
            return e[1] not in ("-", "%")
        return k == "not"

    def is_above_0(self, e, ok):
        k = e[0]
        if _is_num(e):
            return f32(_const(e)) > 0
        if k == "var":
            return e[1] in ok or any(e[1] in f for f in self.facts)
        if k == "func":
            a = [self.is_above_0(x, ok) for x in e[2]]
            return (e[1] == "max" and any(a)) or (e[1] in ("min", "random", "sqrt", "abs") and all(a))
        if k == "bin" and e[1] == "+":
            good = getattr(self, "good", set())
            return (self.is_above_0(e[2], ok) and self.is_not_below_0(e[3], good)) or (self.is_above_0(e[3], ok) and self.is_not_below_0(e[2], good))
        return k == "bin" and e[1] in ("*", "/") and self.is_above_0(e[2], ok) and self.is_above_0(e[3], ok)

    def is_whole(self, e, ok):
        k = e[0]
        if _is_num(e):
            return _const(e) == int(_const(e))
        if k == "var":
            return e[1] in ok
        if k == "func":
            return e[1] in ("floor", "round", "randint", "sign", "chance") or (e[1] in ("min", "max", "abs") and all(self.is_whole(x, ok) for x in e[2]))
        if k == "neg":
            return self.is_whole(e[1], ok)
        return k == "not" or (k == "bin" and (e[1] not in ("+", "-", "*", "/", "%") or (e[1] in "+-*" and self.is_whole(e[2], ok) and self.is_whole(e[3], ok))))

    def yesno(self, e, flags=None):
        """The expression is only ever 0 or 1, and reads well as no / yes."""
        flags = self.flags if flags is None else flags
        k = e[0]
        if k == "num":
            return e[1] in (0, 1)
        if k == "var":
            return e[1] in flags
        if k == "bin":
            return e[1] not in ("+", "-", "*", "/", "%") or (e[1] == "-" and e[2] == ("num", 1.0) and e[3][0] == "var" and e[3][1] in flags)
        return k in ("not", "own_value") or (k == "sensor" and e[1] in YESNO) or (k == "ext" and e[1] in YESNO_EXT) or (k == "func" and e[1] == "chance")

    def find_flags(self, names):
        """The values that are only ever yes or no."""
        flags = {v for v in names if v in self.sets}

        def scan(e, how, bad):   # how: "yes" its truth is asked, "num" its number
            k = e[0]
            if k == "var":
                if how == "num":
                    bad.add(e[1])
            elif k == "bin":
                if e[1] in ("and", "or"):
                    scan(e[2], "yes", bad)
                    scan(e[3], "yes", bad)
                elif e[1] in ("==", "!=") and self.yesno(e[2], flags) and self.yesno(e[3], flags):
                    scan(e[2], "yes", bad)
                    scan(e[3], "yes", bad)
                elif how == "yes" and self.yesno(e, flags) and e[1] == "-":
                    pass
                else:
                    scan(e[2], "num", bad)
                    scan(e[3], "num", bad)
            elif k == "not":
                scan(e[1], "yes", bad)
            elif k == "neg":
                scan(e[1], "num", bad)
            elif k in ("func", "ext"):
                for a in e[2]:
                    scan(a, "num", bad)
        while True:
            bad = {v for v in flags if not all(self.yesno(e, flags) for e in self.sets[v])}
            for _, b, _ in self.states:
                for s in _walk(b):
                    for e in _exprs(s):
                        scan(e, "yes" if s[0] in ("if", "while") or (s[0] == "set" and s[2] in flags) else "num", bad)
            if not bad & flags:
                return flags
            flags -= bad

    def find_pairs(self):
        """{x: y}: state x does something once and goes on to y, where only x leads: x's on_enter and each_frame."""
        body = {n: _live(b) for n, b, _ in self.states}
        frm = {}
        for n, b in body.items():
            for s in _walk_live(b):
                if s[0] == "goto":
                    frm.setdefault(s[2], set()).add(n)
        first, out = self.states[0][0], {}
        for x, b in body.items():
            if b[-1][0] != "goto" or any(s[0] == "stop" for s in _walk(b)) or x in out.values():
                continue
            y = b[-1][2]
            if y not in (x, first) and frm[y] == {x} and (body[y][-1][0] != "goto" or y == x + "__loop") and y not in out:
                out[x] = y
        return out

    # ---- expressions: (text, how tightly it holds together)
    def par(self, r, least):
        return r[0] if r[1] >= least else "(" + r[0] + ")"

    def name(self, v):
        n = self.names[v]
        return "me." + n if v in self.kept else n

    def two(self, op, a, b, level):
        right = self.par(b, level + 1)
        return "%s %s %s" % (self.par(a, level), op, right), level

    def num(self, e):
        k = e[0]
        if k == "num":
            v = e[1]
            if v == int(v) and abs(v) > 1 << 24:
                v = f32(v)
            return number(v), ATOM
        if k == "neg":
            r = self.num(e[1])
            return "-" + (self.par(r, UNARY) if not r[0].startswith("-") else "(" + r[0] + ")"), UNARY
        if self.yesno(e):
            return "(%s and 1 or 0)" % self.par(self.cond(e), AND), ATOM
        if k == "var":
            return self.name(e[1]), ATOM
        if k == "sensor":
            m = re.match(r"(\w+)\((\w+)\)\Z", e[1])
            return ('me:%s("%s")' % m.groups() if m else "me:%s()" % NUMBERS[e[1]]), ATOM
        if k == "placement":
            return "me:setting(%s)" % quote(self.settings[e[1] - 1][0]), ATOM
        if k == "ext":
            if e[1] in ("vx", "vy"):
                return "me:%s() / 60" % e[1], MUL
            if e[1] == "room":
                n = int(e[2][0][1])
                return "me:room(%s)" % ("", '"player"', '"home"')[n], ATOM
            return "me:%s()" % NUMBERS_EXT[e[1]], ATOM
        if k == "func":
            return self.func(e)
        op, a, b = e[1], e[2], e[3]
        if op in ("/", "%") and not self.is_above_0(b, self.above) and not (_is_num(b) and _const(b) != 0):
            h = "div" if op == "/" else "mod"
            self.helpers.add(h)
            return "%s(%s, %s)" % (h, self.num(a)[0], self.num(b)[0]), ATOM
        if op == "*" and (r := self.a_second(e)):
            return r
        return self.two(op, self.num(a), self.num(b), ADD if op in "+-" else MUL)

    def a_second(self, e):
        """`vx * 60` and `2 * vx * 60`: the speed in pixels a second, as me:vx() has it. None: it is not that."""
        parts = []

        def flat(x):
            if x[0] == "bin" and x[1] == "*":
                flat(x[2])
                flat(x[3])
            else:
                parts.append(x)
        flat(e)
        if ("num", 60.0) not in parts:
            return None
        speed = next((p for p in parts if p[0] == "ext" and p[1] in ("vx", "vy")), None)
        if speed is None:
            return None
        parts.remove(("num", 60.0))
        out = ["me:%s()" % p[1] if p is speed else self.par(self.num(p), MUL + (i > 0)) for i, p in enumerate(parts)]
        return " * ".join(out), MUL if len(out) > 1 else ATOM

    def func(self, e):
        n = e[1]
        a = [self.num(x) for x in e[2]]
        t = [x[0] for x in a]
        if n == "random":
            return "me:random(%s, %s)" % tuple(t), ATOM
        if n in ("abs", "min", "max", "floor"):
            return "math.%s(%s)" % (n, ", ".join(t)), ATOM
        if n in ("sin", "cos"):
            return "math.%s(math.rad(%s))" % (n, t[0]), ATOM
        if n == "sqrt":
            inner = t[0] if self.is_not_below_0(e[2][0], self.good) else "math.max(%s, 0)" % t[0]
            return "math.sqrt(%s)" % inner, ATOM
        if n == "atan2":
            if any(self.is_above_0(x, self.above) for x in e[2]):
                return "math.deg(math.atan(%s, %s))" % tuple(t), ATOM
            self.helpers.add("angle")   # (atan(0, -0) is 180 in Lua, the old language gave 0)
            return "angle(%s, %s)" % tuple(t), ATOM
        if n == "round":
            return "math.floor(%s + 0.5)" % self.par(a[0], ADD), ATOM
        if n == "sign":
            self.helpers.add("sign")
            return "sign(%s)" % t[0], ATOM
        lo, hi = e[2]   # randint: from lo up to hi - 1
        if self.is_whole(lo, self.whole) and self.is_whole(hi, self.whole):
            top = number(_const(hi) - 1) if _is_num(hi) else self.two("-", self.num(hi), ("1", ATOM), ADD)[0]
            return "me:random_int(%s, %s)" % (t[0], top), ATOM
        self.helpers.add("randint")
        return "randint(me, %s, %s)" % tuple(t), ATOM

    def cond(self, e):
        k = e[0]
        if k == "num":
            return ("false" if f32(e[1]) == 0 else "true"), ATOM
        if k == "not":
            return self.no(e[1])
        if k == "sensor" and e[1] in YESNO:
            return "me:%s()" % YESNO[e[1]], ATOM
        if k == "sensor" and e[1] == "players":
            return "me:has_player()", ATOM
        if k == "ext" and e[1] in YESNO_EXT:
            return "me:%s()" % YESNO_EXT[e[1]], ATOM
        if k == "own_value":
            return "me:setting(%s) ~= 0" % quote(e[1]), CMP
        if k == "func" and e[1] == "chance":
            return "me:chance(%s)" % self.num(e[2][0])[0], ATOM
        if k == "var" and e[1] in self.flags:
            return self.name(e[1]), ATOM
        if k == "bin":
            op, a, b = e[1], e[2], e[3]
            if op in ("and", "or"):
                return self.two(op, self.cond(a), self.cond(b), AND if op == "and" else OR)
            if op == "-" and self.yesno(e):
                return self.no(b)
            if op in ("==", "!="):
                for x, y in ((a, b), (b, a)):
                    if self.yesno(x) and not _is_num(x) and _is_num(y) and _const(y) in (0, 1):
                        return self.cond(x) if (_const(y) == 1) == (op == "==") else self.no(x)
                if self.yesno(a) and self.yesno(b):
                    return self.two("==" if op == "==" else "~=", self.cond(a), self.cond(b), CMP)
            if a == ("sensor", "players") and _is_num(b):
                n = _const(b)
                if (op, n) in ((">", 0), (">=", 1), ("!=", 0)):
                    return "me:has_player()", ATOM
                if (op, n) in (("==", 0), ("<", 1), ("<=", 0)):
                    return "not me:has_player()", UNARY
            if op in ("==", "!=", "<", "<=", ">", ">="):
                return self.two("~=" if op == "!=" else op, self.num(a), self.num(b), CMP)
        return "%s ~= 0" % self.par(self.num(e), ADD), CMP

    def no(self, e):
        """The opposite of the condition."""
        if e[0] == "not":
            return self.cond(e[1])
        if e[0] == "bin" and e[1] in ("==", "!="):
            return self.cond(("bin", "!=" if e[1] == "==" else "==", e[2], e[3]))
        r = self.cond(e)
        if r[0] in ("true", "false"):
            return ("true" if r[0] == "false" else "false"), ATOM
        if r[0].startswith("not ") and r[1] == UNARY:
            return r[0][4:], ATOM
        if r[1] == CMP and r[0].endswith(" ~= 0"):
            return r[0][:-5] + " == 0", CMP
        return "not " + self.par(r, UNARY), UNARY

    # ---- speeds: pixels a 1/60 s there, pixels a second here
    def exact60(self, e):
        """The expression times 60 without a trace of it, as (text, level), or None."""
        k = e[0]
        if k == "num":
            v = f32(e[1]) * 60
            return (number(v), ATOM) if f32(v) == v and len(number(v)) < 9 else None
        if k == "neg":
            r = self.exact60(e[1])
            return r and ("-" + (self.par(r, UNARY) if not r[0].startswith("-") else "(" + r[0] + ")"), UNARY)
        if k == "ext" and e[1] in ("vx", "vy"):
            return "me:%s()" % e[1], ATOM
        if k == "func" and e[1] in ("abs", "min", "max"):
            a = [self.exact60(x) for x in e[2]]
            return ("math.%s(%s)" % (e[1], ", ".join(x[0] for x in a)), ATOM) if all(a) else None
        if k != "bin":
            return None
        op, a, b = e[1], e[2], e[3]
        if op == "/" and b == ("num", 60.0):
            return self.num(a)
        if op in "+-":
            x, y = self.exact60(a), self.exact60(b)
            return self.two(op, x, y, ADD) if x and y else None
        if op == "*":
            x = self.exact60(a)
            if x:
                return self.two("*", x, self.num(b), MUL)
            y = self.exact60(b)
            return self.two("*", self.num(a), y, MUL) if y else None
        if op == "/" and (self.is_above_0(b, self.above) or _is_num(b) and _const(b) != 0):
            x = self.exact60(a)
            return self.two("/", x, self.num(b), MUL) if x else None
        return None

    def speed(self, e, signed=False, line=0):
        """A speed argument. signed: a direction counts (velocity); else the game takes it without its sign."""
        if _is_num(e):
            v = _const(e)
            if v < 0 and not signed:
                self.out.notes.append((line, "a speed below 0 counts as one above 0 here (it always did): to go backwards use me:velocity"))
                v = -v
            for digits in range(0, 9):   # (the shortest number that gives the very same speed)
                d = round(v * 60, digits)
                if f32(f32(d) / 60) == f32(v):
                    return number(d)
            return number(v) + " * 60"   # (no written number a second gives the very same speed)
        r = self.exact60(e) or self.two("*", self.num(e), ("60", ATOM), MUL)
        if not signed and e[0] == "neg":   # (without its sign: so without the minus)
            return self.speed(e[1], line=line)
        return r[0] if signed or self.is_not_below_0(e, self.good) else "math.abs(%s)" % r[0]

    def seconds(self, e):
        if _is_num(e):
            return number(max(_const(e), 0))
        return self.num(e)[0] if self.is_not_below_0(e, self.good) else "math.max(%s, 0)" % self.num(e)[0]

    # ---- names
    def anim(self, e, line):
        if not _is_num(e):
            if self.is_not_below_0(e, self.good):
                return self.num(e)[0]
            return self.num(e)[0]
        n = _const(e)
        n = int(n) if 0 <= n < 1e6 else -1
        if n < 0:
            self.out.notes.append((line, "there is no animation %s: it plays nothing" % number(_const(e))))
            return None
        if self.anims and not n < len(self.anims):
            self.out.notes.append((line, "the enemy has no animation %d" % n))
            return str(n)
        return quote(self.anims[n] if self.anims and n < len(self.anims) else "animation_%d" % n)

    # ---- lines
    def emit(self, ind, text):
        self.lines.append("  " * ind + text if text else "")

    def comment(self, ind, text):
        room = WIDTH + 4 - 2 * ind   # (the old lines stay lines where they can)
        words, ln = text.split(), ""
        for w in words:
            if ln and len(ln) + 1 + len(w) > room:
                self.emit(ind, "-- " + ln)
                ln = w
            else:
                ln = ln + " " + w if ln else w
        if ln:
            self.emit(ind, "-- " + ln)

    def above_line(self, ind, line):
        for c in self.comments.above.pop(line, ()):
            if c:
                self.comment(ind, c)

    def emit_code(self, ind, text):
        """The line, a condition that is too long on several: broken before an `and` or `or` of its outermost level."""
        if len("  " * ind + text) <= WIDTH or not text.startswith(("if ", "elseif ", "while ")):
            return self.emit(ind, text)
        cuts, depth, quoted = [], 0, False
        for i, c in enumerate(text):
            quoted ^= c == '"'
            depth += 0 if quoted else (c in "({") - (c in ")}")
            if not quoted and c == " " and (text.startswith(" and ", i) or text.startswith(" or ", i)):
                cuts.append((depth, i))
        at, pad = 0, 0
        while len("  " * ind) + pad + len(text) - at > WIDTH:
            fit = [(d, -i) for d, i in cuts if at < i and len("  " * ind) + pad + i - at <= WIDTH and i - at > 20]
            if not fit:
                break
            i = -min(fit)[1]
            self.emit(ind, " " * pad + text[at:i])
            at, pad = i + 1, 4
        self.emit(ind, " " * pad + text[at:])

    def with_comment(self, ind, text, line, drop=""):
        """The line with the old line's comment: behind it when there is room, else above it."""
        c = self.comments.behind.pop(line, "")
        if drop and c.startswith(drop):   # (the sound's name: it stands in the call now)
            c = c[len(drop):].lstrip(" ;:,.")
        if not c:
            return self.emit_code(ind, text)
        if len("  " * ind + text) + 4 + len(c) <= WIDTH:
            pad = max(1, 40 - len("  " * ind + text)) if len("  " * ind + text) < 40 else 2
            return self.emit(ind, text + " " * max(pad, 2) + "-- " + c)
        self.comment(ind, c)
        self.emit_code(ind, text)

    def go(self, ind, target, line, here):
        """goto: the next state's name; the way from on_enter to its own each_frame needs none."""
        if self.pairs.get(here) == target:
            return self.with_comment(ind, "return", line)
        to = next((x for x, y in self.pairs.items() if y == target), target)
        self.with_comment(ind, "return " + quote(to), line)

    def block(self, body, ind, known, here):
        """known: the locals that are declared where the block stands."""
        live = _live(body)
        if len(live) < len(body):
            self.out.notes.append((body[len(live)][1], "nothing behind a goto or stop ever ran: left out"))
        known, before, at_set = set(known), {}, {}
        for v in sorted({v for s in _walk(live) for e in _exprs(s) for v in _vars(e)} | {s[2] for s in _walk(live) if s[0] == "set"}):
            if v in self.kept or v in known:
                continue
            first = next(i for i, s in enumerate(live) if _uses(s, v) or _inside(s, v))
            if not any(_uses(s, v) for s in live) and not any(v in _open_reads(b, ())[0] for s in live for b in _blocks(s)):
                continue   # (each block in this one has its own)
            s = live[first]
            if s[0] == "set" and s[2] == v and v not in _vars(s[3]):
                at_set[first] = v
            else:
                before.setdefault(first, []).append(v)
            known.add(v)
        for i, s in enumerate(live):
            self.above_line(ind, s[1])
            if i in before:
                self.emit(ind, "local " + ", ".join(self.names[v] for v in before[i]))
            self.statement(s, ind, known, here, at_set.get(i), last=i == len(live) - 1)

    def sure(self, c):
        """The values a condition shows to be above 0."""
        if c[0] == "bin" and c[1] == "and":
            return self.sure(c[2]) | self.sure(c[3])
        if c[0] == "bin" and c[2][0] == "var" and ((c[1] == ">" and self.is_not_below_0(c[3], self.good)) or (c[1] == ">=" and self.is_above_0(c[3], self.above))):
            return {c[2][1]}
        return set()

    def inner(self, c, body, ind, known, here):
        """A block that runs only when c holds."""
        self.facts.append(self.sure(c))
        # (what the block sets again is no longer known in it: simply not used when it does)
        self.facts[-1] -= {x[2] for x in _walk(body) if x[0] == "set"}
        self.block(body, ind, known, here)
        self.facts.pop()

    def statement(self, s, ind, known, here, local, last):
        k, ln = s[0], s[1]
        if k == "if":
            arms = self.comments.arms.get(ln, [])
            for i, (c, b) in enumerate(s[2]):
                at = ln if i == 0 else arms[i - 1] if i - 1 < len(arms) else 0
                if i:
                    self.above_line(ind + 1, at)
                self.with_comment(ind, "%s %s then" % ("if" if i == 0 else "elseif", self.cond(c)[0]), at)
                self.inner(c, b, ind + 1, known, here)
            if s[3]:
                at = arms[len(s[2]) - 1] if len(s[2]) - 1 < len(arms) else 0
                self.above_line(ind + 1, at)
                self.with_comment(ind, "else", at)
                self.block(s[3], ind + 1, known, here)
            self.emit(ind, "end")
        elif k == "while":
            c = s[2]
            few = (c[0] == "bin" and c[1] in ("<", "<=") and c[2][0] == "var" and _is_num(c[3]) and _const(c[3]) <= 100   # (it counts up to a small number)
                   and any(x[0] == "set" and x[2] == c[2][1] and x[3] == ("bin", "+", c[2], ("num", 1.0)) for x in _live(s[3])))
            if not few and not any(x[0] in ("wait", "goto", "stop") or (x[0] == "action" and x[2] == "own_state") for x in _live(s[3])):
                self.out.notes.append((ln, LOOP_NOTE))
            self.with_comment(ind, "while %s do" % self.cond(s[2])[0], ln)
            self.inner(s[2], s[3], ind + 1, known, here)
            self.emit(ind, "end")
        elif k == "every":
            self.with_comment(ind, "if me:every(%s) then" % self.seconds(s[2]), ln)
            self.block(s[3], ind + 1, known, here)
            self.emit(ind, "end")
        elif k == "goto":
            if last and ind == self.base_ind and self.pairs.get(here) == s[2]:   # (on_enter is through: each_frame follows by itself)
                c = self.comments.behind.pop(ln, "")
                return self.comment(ind, c) if c else None
            self.go(ind, s[2], ln, here)
        elif k == "stop":
            self.with_comment(ind, "return", ln)
        elif k == "wait":
            self.with_comment(ind, "me:wait(%s)" % self.seconds(s[2]), ln)
        elif k == "set":
            v = self.cond(s[3]) if s[2] in self.flags else self.num(s[3])
            self.with_comment(ind, "%s%s = %s" % ("local " if local else "", self.name(s[2]), v[0]), ln)
        else:
            self.action(s[2], s[3], ind, ln)

    def action(self, n, a, ind, ln):
        drop = ""
        if n == "move":
            call = MOVES[a["mode"]]
            to = {"walk_toward": '"player", ', "walk_away": '"player", ', "fly_toward": '"player", '}.get(call, "")
            args = "" if call in ("stop", "hover") else to + self.speed(a["speed"], line=ln)
        elif n in ("gravity", "walls"):
            call, args = n, "true" if a["on"] else "false"
        elif n == "face":
            call, args = "face", quote(SIDES[a["to"]])
        elif n == "turn":
            call, args = "turn", ""
        elif n in ("leash", "jump"):
            call, args = n, self.num(a["value"])[0]
        elif n in ("anim", "attack"):
            call, args = {"anim": "play"}.get(n, n), self.anim(a["value"], ln)
            if args is not None and not _is_num(a["value"]) and not self.is_not_below_0(a["value"], self.good):
                return self.numbered(ind, call, args, ln)
            if args is None:
                return self.with_comment(ind, "-- %s %s" % (n, number(_const(a["value"]))), ln)
        elif n == "attack_own":
            call, args = "own_attack", str(a["n"])
        elif n == "own_state":
            call, args = "own_state", str(a["n"]) + (", " + self.num(a["arg"])[0] if a["arg"] else "")
        elif n == "say":
            call, args = "say", quote(a["name"])
        elif n == "shoot":
            opts = []
            if "speed" in a:
                opts.append("speed = " + self.speed(a["speed"], True))   # (below 0: backwards)
            if "angle" in a:
                opts.append("angle = " + self.num(a["angle"])[0])
            if a.get("from") is not None:
                opts += ["x = " + number(a["from"][0]), "y = " + number(a["from"][1])]
            call, args = "shoot", quote(a["name"]) + (", {%s}" % ", ".join(opts) if opts else "")
        else:
            x = a["args"][0] if a["id"] == "sound" else None
            if x and not self.is_not_below_0(x, self.good):   # (no sound has a number below 0)
                if _is_num(x):
                    self.out.notes.append((ln, "there is no sound %s: it plays nothing" % number(_const(x))))
                    return self.with_comment(ind, "-- sound %s" % number(_const(x)), ln)
                return self.numbered(ind, "sound", self.num(x)[0], ln)
            call, args, drop = self.ext(a, ln)
        self.with_comment(ind, "me:%s(%s)" % (call, args), ln, drop)

    def numbered(self, ind, call, n, ln):
        """An animation or a sound by a number that may be below 0: then nothing plays."""
        self.helpers.add("numbered")
        self.with_comment(ind, 'numbered(me, "%s", %s)' % (call, n), ln)

    def ext(self, a, ln):
        i, x = a["id"], a["args"]
        n = lambda k: self.num(x[k])[0]   # noqa: E731
        if i == "velocity":
            return i, "%s, %s" % (self.speed(x[0], True), self.speed(x[1], True)), ""
        if i == "show":
            return ("show" if x[0][1] else "hide"), "", ""
        if i == "harmless":
            return i, "true" if x[0][1] else "false", ""
        if i == "path_move":
            return "follow_path", "" if x[0] == ("num", 0.0) else self.speed(x[0], line=ln), ""
        if i == "own_sound":
            return "sound", quote(next(s for s in self.sounds if s.lower() == str(a["sound"]).lower())), ""
        if i == "teleport" and x == [("sensor", "dx(home)"), ("sensor", "dy(home)")]:
            return "teleport_home", "", ""
        if i in ("sound", "voice"):
            names = game_sounds()
            if _is_num(x[0]) and 0 <= _const(x[0]) < len(names):
                s = names[int(_const(x[0]))]
                if s:
                    return i, quote(s), s
                self.out.notes.append((ln, "the name of %s %s stands in the game's own sound files, which are not there: a script needs the name" % (i, n(0))))
            elif _is_num(x[0]):
                self.out.notes.append((ln, "the game has no sound %s: it plays nothing" % n(0)))
            return i, n(0), ""
        if i == "effect":
            at = "" if x[1] == x[2] == ("num", 0.0) else ", {x = %s, y = %s}" % (n(1), n(2))
            return i, n(0) + at, ""
        call = {"hitbox": "attack_box", "hitbox_frame": "attack_box_of_frame"}.get(i, i)
        return call, ", ".join(n(k) for k in range(len(x))), ""

    # ---- the whole script
    def run(self):
        head = self.comments.above.pop(self.states[0][2], [])
        cut = max((i for i, c in enumerate(head) if c is None), default=-1)   # (behind the last empty line: the first state's)
        own_first = head[cut + 1:] if cut >= 0 else []
        chunks = []
        skip = set(self.pairs.values())
        by_name = {n: (b, ln) for n, b, ln in self.states}
        for n, b, ln in self.states:
            if n in skip:
                continue
            self.lines = []
            if n == self.states[0][0]:
                for c in own_first:
                    if c:
                        self.comment(0, c)
            self.above_line(0, ln)
            at = "enemy.states." + n if n not in KEYWORDS else "enemy.states[%s]" % quote(n)
            y = self.pairs.get(n)
            if y is None:
                self.with_comment(0, at + " = function(me)", ln)
                self.base_ind = 1
                self.block(b, 1, (), n)
                self.emit(0, "end")
                self.out.states.append((n, n, False))
            else:
                self.with_comment(0, at + " = {", ln)
                yb, yln = by_name[y]
                self.base_ind = 2
                self.emit(1, "on_enter = function(me)")
                self.block(b, 2, (), n)
                self.emit(1, "end,")
                self.above_line(1, yln)
                self.with_comment(1, "each_frame = function(me)", yln)
                self.block(yb, 2, (), y)
                self.emit(1, "end,")
                self.emit(0, "}")
                self.out.states += [(n, n, True), (y, n, False)]
            chunks.append(self.lines)
        self.lines = []
        for c in head[:cut] if cut >= 0 else head:
            self.comment(0, c) if c else self.emit(0, "--")
        while self.lines and self.lines[-1] == "--":
            self.lines.pop()
        self.comment(0, "Speeds are pixels a second, lengths pixels, times seconds.")
        self.emit(0, "local enemy = hod.enemy(%s)" % quote(self.id))
        self.emit(0, "enemy.first = %s" % quote(self.states[0][0]))
        kept = [v for v in self.order() if v in self.kept]
        if kept:
            self.values(kept)
            self.out.values = [(v, self.names[v], "yesno" if v in self.flags else ("whole" if v in self.whole else "number") + "+" * (v in self.good)) for v in kept]
        if self.helpers:
            self.emit(0, "")
        for h, text in (("div", "local function div(a, b) return b ~= 0 and a / b or 0 end          -- (by 0: 0)"),
                        ("mod", "local function mod(a, b) return b ~= 0 and a % b or 0 end          -- (by 0: 0)"),
                        ("sign", "local function sign(x) return x > 0 and 1 or x < 0 and -1 or 0 end  -- 1, -1 or 0"),
                        ("numbered", "local function numbered(me, call, n) if n >= 0 then me[call](me, n) end end  -- (below 0: nothing)"),
                        ("angle", "local function angle(y, x) return (x ~= 0 or y ~= 0) and math.deg(math.atan(y, x)) or 0 end"),
                        ("randint", "local function randint(me, a, b)   -- a whole number from a up to b, never b\n"
                                    "  return b > a and math.floor(me:random(a, b)) or math.floor(a)\nend")):
            if h in self.helpers:
                self.emit(0, text)
        for c in chunks:
            self.lines += [""] + c
        if any(self.comments.end):
            self.emit(0, "")
            for c in self.comments.end:
                if c:
                    self.comment(0, c)
        self.out.lua = "\n".join(self.lines) + "\n"
        self.out.notes.sort()
        order = {n: i for i, (n, _, _) in enumerate(self.states)}
        self.out.states.sort(key=lambda s: order[s[0]])
        return self.out

    def order(self):
        """The values in the order the script names them."""
        seen = []
        for _, b, _ in self.states:
            for s in _walk(b):
                for v in [v for e in _exprs(s) for v in _vars(e)] + ([s[2]] if s[0] == "set" else []):
                    if v not in seen:
                        seen.append(v)
        return seen

    def values(self, kept):
        parts = ["%s = %s" % (self.names[v], "false" if v in self.flags else "0") for v in kept]
        self.emit(0, "-- its own values (me.<name>) and what they start as")
        one = "enemy.values = {%s}" % ", ".join(parts)
        if len(one) <= WIDTH:
            return self.emit(0, one)
        self.emit(0, "enemy.values = {")
        ln = ""
        for p in parts:
            if ln and len(ln) + len(p) + 5 > WIDTH:
                self.emit(1, ln)
                ln = ""
            ln = (ln + " " if ln else "") + p + ","
        self.emit(1, ln)
        self.emit(0, "}")


def quote(s):
    out = '"'
    for c in str(s):
        out += "\\" + c if c in '"\\' else "\\%03d" % ord(c) if ord(c) < 32 or ord(c) == 127 else c
    return out + '"'


LUA_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ai_originals", "lua")


def originals():
    """[(file name without its end, Lua)]: the game's enemies' own AIs (ai_originals/*.json) in Lua, as they are kept in
    ai_originals/lua: made from the old ones, never written by hand while those are there."""
    from . import aioriginals
    out = []
    for p in aioriginals.files():
        d = aioriginals._read(p)
        out.append((os.path.basename(p)[:-5], convert(d["script"], d["base"], base_anims(d["base"]), base=d["base"]).lua))
    return out


def write_originals(only_check=False):
    """ai_originals/lua brought up to date -> the names that were not."""
    want = {n + ".lua": t for n, t in originals()}
    have = {f for f in os.listdir(LUA_FOLDER) if f.endswith(".lua")} if os.path.isdir(LUA_FOLDER) else set()
    old = []
    for n, t in want.items():
        if n in have:
            with open(os.path.join(LUA_FOLDER, n), encoding="utf-8") as f:
                if f.read() == t:
                    continue
        old.append(n)
        if not only_check:
            os.makedirs(LUA_FOLDER, exist_ok=True)
            with open(os.path.join(LUA_FOLDER, n), "w", encoding="utf-8", newline="\n") as f:
                f.write(t)
    return old + sorted(have - set(want))


def convert(src, id, anims=None, sounds=None, base=None, own_shots=None, whole=False):
    """The old language's `src` as Lua for the enemy `id` (what hod.enemy names).
    anims: its animations' names, a name's place its number (None: "animation_<number>"); sounds: its own sounds' names, in
    order; base: the enemy it is a copy of (its settings: placement(N)); own_shots: as enemyai.compile_script.
    whole: every state stays one of its own (the Timeline page: its lanes).
    Raises enemyai.ScriptError, with the line, for a script the old compiler refuses: it has no Lua then."""
    try:
        return _Convert(src, id, anims, sounds, base, own_shots, whole).run()
    except RecursionError:
        raise enemyai.ScriptError("an expression is too long or nested too deeply: split it over several lines (with values)")


def main(argv):
    """python -m hodlib.enemylua FILE [id]: prints the Lua, the notes on the error output. --originals: writes
    ai_originals/lua again; --originals --check: exit 1 when it is not up to date."""
    import sys
    if argv and argv[0] == "--originals":
        old = write_originals("--check" in argv)
        print("\n".join(old) if old else "up to date")
        return 1 if old and "--check" in argv else 0
    with open(argv[0], encoding="utf-8") as f:
        c = convert(f.read(), argv[1] if len(argv) > 1 else "enemy")
    sys.stdout.write(c.lua)
    for ln, text in c.notes:
        sys.stderr.write("line %d: %s\n" % (ln, text))
    return 0



if __name__ == "__main__":   # (python -m hodlib.enemylua FILE [id], from the tools folder)
    import sys
    sys.exit(main(sys.argv[1:]))
