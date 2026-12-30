"""An enemy's Lua script -> the old AI language, as long as enemies are built the old way (T-em-script-enemies step 5 to 12):
so what a person changes in Lua runs in today's game, too. What the old language can't say is named with its line; nothing is
left out silently.

    to_old(lua, anims=None, sounds=None, base=None) -> Old: .script, .lines (a line of the script -> the Lua line it came from),
                                                       .states and .values as hodlib/enemylua.Converted has them
    raises NotYet: .problems [(Lua line, text)]

It reads what the converter (enemylua.py) writes and what a person is likely to write by hand: constants, locals, own values,
helper functions (put in where they are called), if / while / for with numbers, `return a and "b" or "c"`. enemyrun.compare
shows for each result that both do the same; `prove` does that for one script."""
import bisect
import re

from . import enemyai, enemylua, luaast
from .enemylua import f32

OR, AND, NOT, CMP, ADD, MUL, UNARY, ATOM = range(1, 9)
OWN_LINES = ("Speeds are pixels a second, lengths pixels, times seconds.", "its own values (me.<name>) and what they start as")
MOVES = {"stop": "stop", "walk_toward": "toward player", "walk_away": "away player", "walk_forward": "forward", "go_home": "home",
         "patrol": "patrol", "fly_toward": "fly toward player", "hover": "hover"}
YESNO = {v: k for k, v in list(enemylua.YESNO.items()) + list(enemylua.YESNO_EXT.items())}
YESNO["has_player"] = "players"
NUMBERS = {v: k for k, v in list(enemylua.NUMBERS.items()) + list(enemylua.NUMBERS_EXT.items())}
MAX_LINES, MAX_STEPS, MAX_TEXT, MAX_ALL, MAX_BAD = 5000, 1000000, 4000, 2000000, 1000   # (what a script may grow to: it may come from a stranger's file)
MAX_NAMES = 100   # (the old language has 32)
MAX_ROUNDS = 1000   # (a for with numbers: more rounds than that in one frame are no AI)


class NotYet(Exception):
    """The game can't run this Lua yet."""
    def __init__(self, problems):
        self.problems = problems
        super().__init__("; ".join("line %d: %s" % p for p in problems[:3]))


class _No(Exception):
    def __init__(self, line, text):
        super().__init__(text)
        self.line, self.text = line, luaast.short(text)


class Old:
    def __init__(self):
        self.script, self.lines, self.states, self.values = "", [], [], []


def comments_of(src):
    """{line: (text, whether the line holds nothing else)} of the -- comments."""
    out, i, line, n = {}, 0, 1, len(src)
    dashes, long = re.compile(r"--\[(=*)\["), re.compile(r"\[(=*)\[")
    fresh = True   # (nothing but spaces on this line so far)
    while i < n:
        luaast.tick()
        c = src[i]
        if c == "\n":
            line, fresh, i = line + 1, True, i + 1
        elif c in " \t\r":
            i += 1
        elif src.startswith("--", i):
            m = dashes.match(src, i)
            if m:
                end = src.find("]" + m.group(1) + "]", i)
                end = n if end < 0 else end + 2 + len(m.group(1))
                for k, t in enumerate(src[i + len(m.group(0)):end - 2 - len(m.group(1))].split("\n")):
                    if t.strip():
                        out[line + k] = (t.strip(), fresh or k > 0)
                line += src.count("\n", i, end)
            else:
                end = src.find("\n", i)
                end = n if end < 0 else end
                out[line] = (src[i + 2:end].strip(), fresh)
            i = end
        elif c in "\"'":
            j = i + 1
            while j < n and src[j] != c and src[j] != "\n":
                j += 2 if src[j] == "\\" else 1
            i, fresh = j + 1, False
        elif c == "[" and long.match(src, i):
            m = long.match(src, i)
            end = src.find("]" + m.group(1) + "]", i)
            end = n if end < 0 else end + 2 + len(m.group(1))
            line += src.count("\n", i, end)
            i, fresh = end, False
        else:
            i, fresh = i + 1, False
    return out


def _dump(node):
    """The tree without its lines, to compare two pieces of code."""
    if isinstance(node, luaast.Node):
        return (node.kind,) + tuple((k, _dump(v)) for k, v in sorted(vars(node).items()) if k not in ("kind", "line"))
    if isinstance(node, (list, tuple)):
        return tuple(_dump(x) for x in node)
    return getattr(node, "name", node) if not isinstance(node, (str, int, float, bool, type(None))) else node


_helpers = None


def _known_helpers():
    """{name: tree} of the small functions the converter writes at the top of a script."""
    global _helpers
    if _helpers is None:
        src = "state s:\n    jump hp / dx(player) + hp % dx(player) + sign(vx) + atan2(vx, vy) + randint(vx, vy)\n    anim vx\n"
        _helpers = {}
        for n in luaast.parse(enemylua.convert(src, "e").lua):
            if n.kind == "Local" and n.values and n.values[0].kind == "Func":
                _helpers[n.vars[0].name] = _dump(n.values[0])
    return _helpers


def decimal(v):
    """A number as the old language reads it: plain digits, no exponent."""
    s = enemylua.number(v)
    if "e" in s or "inf" in s or "nan" in s:
        s = ("%.30f" % v).rstrip("0").rstrip(".")
    return s


class _Back:
    def __init__(self, src, anims, sounds, base):
        self.src, self.anims, self.sounds, self.base = src, list(anims or ()), [str(s) for s in sounds or ()], base
        self.body = luaast.parse(src)
        self.comments, self.src_lines = comments_of(src), src.split("\n")
        self.bad, self.out = [], []       # out: (text, Lua line)
        self.consts, self.funcs, self.known = {}, {}, set()
        self.enemy, self.first, self.states, self.start = None, None, [], []
        self.start_at, self.state_names, self.elses = {}, set(), None
        self.names, self.used, self.shared, self.owner = {}, set(), {}, {}
        self.sub, self.me, self.depth = {}, set(), []
        self.maybe, self.set_first = set(), set()   # (locals that may have no value yet; own values that have one from the start on)
        self.everys, self.steps, self.randoms, self.uses, self.size = set(), 0, {}, {}, 0
        self.own_lines = sorted((k for k, (_, own) in self.comments.items() if own), reverse=True)
        self.changed = {t.var for n in luaast.walk(self.body) if n.kind == "Assign" for t in n.targets if t.kind == "Name"}

    def no(self, node, text):
        raise _No(node if isinstance(node, int) else node.line, text)

    def step(self, line=1):
        luaast.tick()
        self.steps += 1
        if self.steps > MAX_STEPS:
            raise NotYet([(line, "the script is too much work to turn into what today's game runs: helper functions that call each other many times, or very long lines")])

    # ---- the top of the script
    def top(self):
        for n in self.body:
            try:
                self.top_line(n)
            except _No as e:
                self.bad.append((e.line, e.text))
        if self.enemy is None and not self.bad:
            self.bad.append((1, "the script has no enemy: local enemy = hod.enemy(...)"))

    def is_enemy(self, n, key=None):
        if key is None:
            return n.kind == "Name" and n.var is self.enemy
        return n.kind == "Index" and self.is_enemy(n.obj) and n.key.kind == "Str" and n.key.value == key

    def top_line(self, n):
        if n.kind == "Local":
            for i, v in enumerate(n.vars):
                x = n.values[i] if i < len(n.values) else None
                if v in self.changed:
                    self.no(n, "`%s` stands outside the states and is changed later: all enemies of this kind would share it. Put it into enemy.values and "
                               "write me.%s" % (v.name, v.name))
                if x is not None and x.kind == "Call" and x.fn.kind == "Index" and x.fn.key.kind == "Str" and x.fn.key.value == "enemy":
                    self.enemy = v
                elif x is not None and x.kind == "Func":
                    if _known_helpers().get(v.name) == _dump(x):
                        self.known.add(v)
                    else:
                        self.funcs[v] = x
                elif x is not None and self.constant(x) is not None:
                    self.consts[v] = x
                else:
                    self.no(n, "a value outside the states that is no plain number, text, true or false: put it into enemy.values")
            return
        if n.kind != "Assign":
            self.no(n, "a line outside the states")
        for t, v in zip(n.targets, n.values):
            if self.is_enemy(t, "first") and v.kind == "Str":
                self.first = v.value
            elif self.is_enemy(t, "values") and v.kind == "Table":
                self.start, self.start_at = [], {}   # (a second table takes the first one's place)
                for key, x in v.items:
                    if key is None or key.kind != "Str" or self.constant(x) is None:
                        self.no(x, "a start value must be a plain number, true or false")
                    self.starts(key.value, x)
            elif t.kind == "Index" and self.is_enemy(t.obj, "values") and t.key.kind == "Str" and self.constant(v) is not None:
                self.starts(t.key.value, v)
            elif t.kind == "Index" and self.is_enemy(t.obj, "states") and t.key.kind == "Str":
                self.state(t.key.value, v, n.line)
            elif self.is_enemy(t, "states") and v.kind == "Table" and all(k is not None and k.kind == "Str" for k, _ in v.items):
                for k, x in v.items:
                    self.state(k.value, x, x.line)
            else:
                self.no(n, "a line outside the states")

    def starts(self, name, x):
        if name in self.start_at:
            self.start[self.start_at[name]] = (name, x)
        else:
            self.start_at[name] = len(self.start)
            self.start.append((name, x))

    def func(self, x):
        x = self.funcs.get(x.var) if x.kind == "Name" else x
        return x if x is not None and x.kind == "Func" else None

    def state(self, name, v, line):
        if name in self.state_names:
            self.no(line, "the state \"%s\" is written twice" % name)
        self.state_names.add(name)
        if v.kind == "Table":
            parts = {}
            for k, x in v.items:
                if k is None or k.kind != "Str" or k.value not in ("on_enter", "each_frame") or self.func(x) is None:
                    self.no(x, "a state made of more than on_enter and each_frame")
                parts[k.value] = self.func(x)
            self.states.append((name, parts.get("on_enter"), parts.get("each_frame"), line))
        elif self.func(v) is not None:
            self.states.append((name, None, self.func(v), line))
        else:
            self.no(v, "a state that is no function")

    def constant(self, x):
        """A plain value: ("n", number), ("b", yes / no), ("s", text); None: it is worked out."""
        luaast.tick()   # (a value may be a chain of names, asked for again at each place it stands)
        if x.kind == "Paren":
            return self.constant(x.a)
        if x.kind == "Num":
            v = luaast.number(x.value)
            if v - v != 0:
                self.no(x, "a number that is too large")
            return "n", int(v) if v == int(v) and abs(v) < 1 << 53 else v
        if x.kind == "Str":
            return "s", x.value
        if x.kind in ("True", "False"):
            return "b", x.kind == "True"
        if x.kind == "Name" and x.var in self.consts:
            return self.constant(self.consts[x.var])
        if x.kind == "Name" and x.var in self.sub:
            node, sub = self.sub[x.var]
            keep, self.sub = self.sub, sub
            try:
                return self.constant(node)
            finally:
                self.sub = keep
        if x.kind == "Un" and x.op == "-":
            c = self.constant(x.a)
            return ("n", -c[1]) if c and c[0] == "n" else None
        return None

    # ---- names and what they hold
    def key(self, n):
        """A value's identity: a local's variable, or the name of one of the enemy's own. None: neither."""
        if n.kind == "Name" and not n.var.is_global:
            return n.var
        if n.kind == "Index" and self.is_me(n.obj) and n.key.kind == "Str":
            return n.key.value
        return None

    def is_me(self, n):
        luaast.tick()
        if n.kind == "Paren":
            return self.is_me(n.a)
        if n.kind != "Name":
            return False
        if n.var in self.sub:
            node, sub = self.sub[n.var]
            keep, self.sub = self.sub, sub
            try:
                return self.is_me(node)
            finally:
                self.sub = keep
        return n.var in self.me

    def old_name(self, k):
        if k not in self.names:
            luaast.tick(50)
            if len(self.used) > MAX_NAMES:
                self.no(1, "more values than today's game can keep for an enemy")
            n = re.sub(r"\W", "_", k if isinstance(k, str) else k.name)
            taken = set(enemyai.ACTIONS) | set(enemyai.SENSORS) | set(enemyai.FUNCTIONS) | set(enemyai.EXT_VALUES) | enemyai._OWN_VALUE_WORDS | {
                "room", "placement", "state", "if", "elif", "else", "while", "goto", "wait", "every", "stop", "and", "or", "not", "true", "false",
                "player", "home", "speed", "angle", "at", "from"}
            if n.endswith("_") and n[:-1] in taken | enemylua.KEYWORDS | enemylua.TAKEN and n[:-1] not in taken and n[:-1] not in self.used:
                n = n[:-1]   # (the converter had to change it: as it was)
            # (the locals of two states may share a name: each sets its own before it reads it. The old language has 32 names)
            owner = self.owner.get(k) if isinstance(k, luaast.Var) else None
            while n in taken or (n in self.used and (owner is None or n not in self.shared or owner in self.shared[n])):
                n += "_"
            self.names[k] = n
            self.used.add(n)
            if owner is not None:
                self.shared.setdefault(n, set()).add(owner)
        return self.names[k]

    def types(self):
        """What each value holds: "b" only yes / no, "n" only numbers, "?" both."""
        sets = {}
        for name, x in self.start:
            sets.setdefault(name, []).append(x)

        def field(t):   # (any helper's parameter may be the enemy: its fields are the enemy's own)
            if t.kind == "Index" and (self.is_enemy(t.obj) or self.is_enemy(t.obj, "values") or self.is_enemy(t.obj, "states")):
                return None
            return t.key.value if t.kind == "Index" and t.key.kind == "Str" else t.var if t.kind == "Name" else None
        for n in luaast.walk(self.body):
            if n.kind == "Local":
                for v, x in zip(n.vars, n.values):
                    sets.setdefault(v, []).append(x)
            elif n.kind == "Assign":
                for t, x in zip(n.targets, n.values):
                    if field(t) is not None:
                        sets.setdefault(field(t), []).append(x)
            elif n.kind == "ForNum":
                sets.setdefault(n.var, []).append(n.values[0])
        yes = set(sets)
        self.kinds = {}

        def is_yes(x):
            return self.yes(x, yes)
        while True:
            gone = {k for k in yes if not all(is_yes(x) for x in sets[k])}
            if not gone:
                break
            yes -= gone
        for k, xs in sets.items():
            self.kinds[k] = "b" if k in yes else "?" if any(self.yes(x, yes) for x in xs) else "n"
        self.kinds_first = dict(self.kinds)

    def yes(self, x, flags=None):
        """Whether the expression is a yes / no."""
        self.step(x.line)
        k = x.kind
        if k == "Paren":
            return self.yes(x.a, flags)
        if k in ("True", "False"):
            return True
        if k == "Un":
            return x.op == "not"
        if k == "Bin":
            if x.op in ("and", "or"):
                return self.yes(x.a, flags) and self.yes(x.b, flags)
            return x.op in ("==", "~=", "<", "<=", ">", ">=")
        if k == "Method":
            return x.name in YESNO or x.name in ("chance", "every")
        if k == "Name" and x.var in self.sub:
            node, sub = self.sub[x.var]
            keep, self.sub = self.sub, sub
            try:
                return self.yes(node, flags)
            finally:
                self.sub = keep
        if k == "Name" and x.var in self.consts:
            return self.yes(self.consts[x.var], flags)
        if k == "Call" and x.fn.kind == "Name" and x.fn.var in self.funcs:
            e = self.one_value(self.funcs[x.fn.var])
            if e is None or flags is not None:
                return e is not None and self.yes(e, flags)
            with self.enter(x, x.fn.var):
                return self.yes(e)
        key = x.var if k == "Name" else x.key.value if k == "Index" and x.key.kind == "Str" else None
        return key is not None and (key in flags if flags is not None else self.kinds.get(key) == "b")

    @staticmethod
    def one_value(f):
        """What a function gives when it is only `return <value>`."""
        return f.body[0].values[0] if len(f.body) == 1 and f.body[0].kind == "Return" and len(f.body[0].values) == 1 else None

    # ---- expressions: (text, how tightly it holds together)
    def par(self, r, least):
        return r[0] if r[1] >= least else "(" + r[0] + ")"

    def inside(self, x):
        """Works on what a parameter or a constant stands for: (node, a way back)."""
        if x.kind == "Name" and x.var in self.sub:
            return self.sub[x.var]
        return None

    def short(self, x, r):
        if len(r[0]) > MAX_TEXT:
            self.no(x, "a calculation that is too long: put a part of it into a local first")
        return r

    def num(self, x):
        return self.short(x, self.num_(x))

    def cond(self, x):
        return self.short(x, self.cond_(x))

    def num_(self, x):
        self.step(x.line)
        k = x.kind
        if k == "Paren":
            return self.num(x.a)
        c = self.constant(x)
        if c:
            if c[0] == "s":
                self.no(x, "a text in a place where a number belongs")
            v = float(c[1])
            return ("-" + decimal(-v), UNARY) if v < 0 or (v == 0 and str(v)[0] == "-") else (decimal(v), ATOM)
        got = self.inside(x)
        if got:
            keep, self.sub = self.sub, got[1]
            try:
                return self.num(got[0])
            finally:
                self.sub = keep
        if self.yes(x):
            self.need(x)
            return self.cond(x)
        if k == "Un" and x.op == "-":
            return "-" + self.par(self.num(x.a), UNARY), UNARY
        if k == "Bin":
            if x.op in ("+", "-", "*", "/", "%"):
                lv = ADD if x.op in "+-" else MUL
                return "%s %s %s" % (self.par(self.num(x.a), lv), x.op, self.par(self.num(x.b), lv + 1)), lv
            if x.op == "//":
                return "floor(%s / %s)" % (self.par(self.num(x.a), MUL), self.par(self.num(x.b), UNARY)), ATOM
            if x.op == "^" and self.constant(x.b) == ("n", 2):
                if self.draws(x.a, self.sub):
                    self.no(x, "the square of something random: put it into a local first")
                a = self.par(self.num(x.a), UNARY)
                return "%s * %s" % (a, a), MUL
            if x.op == "or" and self.constant(x.b) in (("n", 0), ("b", False)) and self.key(x.a) is not None:   # (me.n or 0)
                y = x.a
                while y.kind == "Paren":
                    y = y.a
                if self.constant(y) or self.inside(y) or self.kinds.get(self.key(x.a)) == "?":   # (a constant, what a helper was given)
                    return self.num(x.a)
                return self.old_name(self.key(x.a)), ATOM
            if x.op == "or" and x.a.kind == "Bin" and x.a.op == "and" and (self.constant(x.a.b), self.constant(x.b)) == (("n", 1), ("n", 0)):
                return self.cond(x.a.a)   # (c and 1 or 0)
            self.no(x, "`%s` with numbers" % x.op if x.op != ".." else "a text put together with ..")
        if k == "Call":
            return self.call(x)
        if k == "Method":
            return self.method(x)
        key = self.key(x)
        if key is not None:
            self.need(x)
            if self.kinds.get(key) == "?":
                self.no(x, "%s holds numbers and yes / no by turns" % (key if isinstance(key, str) else key.name))
            return self.old_name(key), ATOM
        if k == "Index" and x.obj.kind == "Name" and x.obj.var.is_global and x.obj.var.name == "math" and x.key.kind == "Str" and x.key.value == "pi":
            return "3.1415927410125732", ATOM
        self.no(x, "a value of a kind the game can't take yet")

    def call(self, x):
        f = x.fn
        if f.kind == "Index" and f.obj.kind == "Name" and f.obj.var.is_global and f.obj.var.name == "math" and f.key.kind == "Str":
            n, a = f.key.value, x.args
            if n in ("abs", "floor", "sqrt") and len(a) == 1:
                return "%s(%s)" % (n, self.num(a[0])[0]), ATOM
            if n in ("min", "max") and len(a) >= 2:
                out = self.num(a[0])[0]
                for y in a[1:]:
                    out = self.short(x, ("%s(%s, %s)" % (n, out, self.num(y)[0]), ATOM))[0]
                return out, ATOM
            if n in ("sin", "cos") and len(a) == 1:
                r = a[0]
                if r.kind == "Call" and self.is_math(r.fn, "rad") and len(r.args) == 1:
                    return "%s(%s)" % (n, self.num(r.args[0])[0]), ATOM
                self.no(x, "math.%s without math.rad: write math.%s(math.rad(degrees))" % (n, n))
            if n == "deg" and len(a) == 1 and a[0].kind == "Call" and self.is_math(a[0].fn, "atan") and len(a[0].args) == 2:
                return "atan2(%s, %s)" % tuple(self.num(y)[0] for y in a[0].args), ATOM
            self.no(x, "math.%s" % n)
        if f.kind == "Name" and f.var in self.known:
            a = [self.num(y) for y in x.args if not self.is_me(y)]
            n = f.var.name
            if n in ("div", "mod"):
                return "%s %s %s" % (self.par(a[0], MUL), "/" if n == "div" else "%", self.par(a[1], UNARY)), MUL
            return "%s(%s)" % ({"angle": "atan2"}.get(n, n), ", ".join(y[0] for y in a)), ATOM
        if f.kind == "Name" and f.var in self.funcs:
            e = self.one_value(self.funcs[f.var])
            if e is None:
                self.no(x, "the function %s gives a value and does more than that" % f.var.name)
            with self.enter(x, f.var):
                r = self.cond(e) if self.yes(e) else self.num(e)
            return r
        self.no(x, "the function %s" % self.called(f))

    @staticmethod
    def is_math(f, name):
        return f.kind == "Index" and f.obj.kind == "Name" and f.obj.var.is_global and f.obj.var.name == "math" and f.key.kind == "Str" and f.key.value == name

    @staticmethod
    def called(f):
        if f.kind == "Name":
            return f.var.name
        if f.kind == "Index" and f.obj.kind == "Name" and f.key.kind == "Str":
            return "%s.%s" % (f.obj.var.name, f.key.value)
        return "called here"

    def draws(self, x, sub):
        """Whether working this out twice may give two answers (something random in it, also inside what a name stands for)."""
        for n in luaast.walk([x]):
            self.step(x.line)
            if n.kind == "Method" and n.name in ("random", "random_int", "chance", "every"):
                return True
            if n.kind == "Name" and n.var in sub and self.draws(*sub[n.var]):
                return True
            if n.kind == "Call" and n.fn.kind == "Name" and n.fn.var in self.known and n.fn.var.name == "randint":
                return True
            if n.kind == "Call" and n.fn.kind == "Name" and n.fn.var in self.funcs:
                f = n.fn.var
                if f not in self.randoms:   # (each helper is looked into once)
                    self.randoms[f] = False
                    self.randoms[f] = any(self.draws(y, {}) for y in self.funcs[f].body)
                if self.randoms[f]:
                    return True
        return False

    def enter(self, x, var, ind=None):
        """The inside of a helper. Its parameters stand for what the call gives them when that can't change (the enemy, a plain
        value); else, where a line can be written (ind), they are values of their own, worked out once at the call, as Lua does.
        Without one (ind None: a helper that is only `return <value>`) nothing happens in between."""
        me, f = self, self.funcs[var]
        self.step(x.line)
        if var in self.depth or len(self.depth) > 8:
            self.no(x, "the function %s calls itself" % var.name)
        sub = {}
        for i, p in enumerate(f.params):
            if i >= len(x.args):
                self.no(x, "%s wants one more value" % var.name)
            a = x.args[i]
            c = self.constant(a)
            if self.is_me(a) or c and (p not in self.changed or c[0] == "s"):
                sub[p] = (a, self.sub)
            elif ind is None:
                if p not in self.uses:
                    self.uses[p] = sum(n.kind == "Name" and n.var is p for n in luaast.walk(f.body))
                uses = self.uses[p]
                if uses != 1 and self.draws(a, self.sub):
                    self.no(a, "a value handed to %s that it uses more than once: put it into a local first" % var.name)
                sub[p] = (a, self.sub)
            else:
                kind, own = "b" if self.yes(a) else "n", self.kinds_first.get(p)
                text = self.num(a)[0]
                self.kinds[p] = kind if own in (None, kind) else "?"
                self.emit(ind, "%s = %s" % (self.old_name(p), text), x.line)

        class In:
            def __enter__(self):
                self.keep = me.sub
                me.sub = sub
                me.depth.append(var)

            def __exit__(self, *_):
                me.sub = self.keep
                me.depth.pop()
        return In()

    def method(self, x):
        if not self.is_me(x.obj):
            self.no(x, "a call on something that is not the enemy")
        n, a = x.name, x.args
        if n in YESNO:
            return YESNO[n], ATOM
        if n in NUMBERS:
            return NUMBERS[n], ATOM
        if n in ("vx", "vy"):
            return n + " * 60", MUL
        if n in ("distance", "dx", "dy"):
            return "%s(%s)" % (n, self.word(a, 0, x)), ATOM
        if n == "room":
            return ("room(%s)" % self.word(a, 0, x) if a else "room"), ATOM
        if n == "chance":
            return "chance(%s)" % self.num(a[0])[0], ATOM
        if n == "random":
            return "random(%s, %s)" % (self.num(a[0])[0], self.num(a[1])[0]), ATOM
        if n == "random_int":
            for y in a[:2]:
                c = self.constant(y)
                if c and c[0] == "n" and c[1] != int(c[1]):
                    self.no(y, "me:random_int wants whole numbers")
            c = self.constant(a[1])
            hi = decimal(c[1] + 1) if c and c[0] == "n" and c[1] >= -1 else "floor(%s) + 1" % self.num(a[1])[0]
            lo = self.num(a[0])[0] if self.constant(a[0]) else "-floor(-%s)" % self.par(self.num(a[0]), UNARY)   # (whole numbers between the two)
            return "randint(%s, %s)" % (lo, hi), ATOM
        if n == "setting":
            name, all_ = self.word(a, 0, x), [s for s, _ in enemylua.base_settings(self.base)]
            if name not in all_:
                self.no(x, "the setting \"%s\"" % name)
            i = all_.index(name)
            return (name if name in enemyai.OWN_VALUES.get(self.base, {}) else "placement(%d)" % (i + 1)), ATOM
        if n in ("shoot", "sound", "voice", "effect", "own_attack"):
            self.no(x, "asking whether me:%s worked" % n)
        if n == "every":
            self.no(x, "me:every here: it must be the condition of an if (with `and`, without else)")
        self.no(x, "me:%s" % n)

    def word(self, a, i, x):
        c = self.constant(a[i]) if i < len(a) else None
        if not c or c[0] != "s":
            self.no(x, "me:%s with a name that is worked out" % x.name)
        return c[1]

    def cond_(self, x):
        self.step(x.line)
        k = x.kind
        if k == "Paren":
            return self.cond(x.a)
        c = self.constant(x)
        if c:
            return ("1" if c[0] != "b" or c[1] else "0"), ATOM   # (in Lua every number is a yes, 0 too)
        got = self.inside(x)
        if got:
            keep, self.sub = self.sub, got[1]
            try:
                return self.cond(got[0])
            finally:
                self.sub = keep
        if k == "Nil":
            return "0", ATOM
        if k == "Un" and x.op == "not":
            return "not " + self.par(self.cond(x.a), ATOM), NOT
        if k == "Bin":
            if x.op in ("and", "or"):
                lv = AND if x.op == "and" else OR
                return "%s %s %s" % (self.par(self.cond(x.a), lv), x.op, self.par(self.cond(x.b), lv + 1)), lv
            if x.op in ("==", "~=", "<", "<=", ">", ">="):
                if "Nil" in (x.a.kind, x.b.kind):
                    self.no(x, "a comparison with nil: give the value a start in enemy.values")
                if x.op in ("==", "~=") and self.yes(x.a) != self.yes(x.b):
                    self.no(x, "a yes / no compared with a number: in Lua they are never the same")
                self.need(x.a)
                self.need(x.b)
                a, b = (self.cond(x.a), self.cond(x.b)) if self.yes(x.a) and self.yes(x.b) else (self.num(x.a), self.num(x.b))
                return "%s %s %s" % (self.par(a, ADD), "!=" if x.op == "~=" else x.op, self.par(b, ADD)), CMP
        if k == "Method":
            r = self.method(x)
            if not self.yes(x):
                self.no(x, "me:%s gives a number, and in Lua every number is a yes: compare it with something" % x.name)
            return r
        if k == "Call":
            if self.yes(x):
                return self.call(x)
            self.no(x, "%s as a condition" % self.called(x.fn))
        key = self.key(x)
        if key is not None:
            if self.kinds.get(key, "b") != "b":
                self.no(x, "%s holds a number, and in Lua every number is a yes (0 too): compare it with something" % (key if isinstance(key, str) else key.name))
            return self.old_name(key), ATOM
        self.no(x, "a condition of a kind the game can't take yet")

    def speed(self, x, signed=True):
        """Pixels a second -> pixels a 1/60 s."""
        c = self.constant(x)
        if c and c[0] == "n":
            want = f32(f32(c[1]) / 60) if c[1] != int(c[1]) else f32(c[1] / 60)
            for digits in range(0, 12):
                d = round(c[1] / 60, digits)
                if f32(d) == want:
                    return ("-" + decimal(-d) if d < 0 else decimal(d))
            return "%s / 60" % self.num(x)[0]
        y = x
        while y.kind == "Paren":
            y = y.a
        if y.kind == "Bin" and y.op == "*" and self.constant(y.b) == ("n", 60):   # (what the converter made of it)
            return self.num(y.a)[0]
        if y.kind == "Method" and y.name in ("vx", "vy") and self.is_me(y.obj):
            return y.name
        return "%s / 60" % self.par(self.num(y), MUL)

    # ---- lines
    def emit(self, ind, text, line):
        if len(self.out) >= MAX_LINES:
            raise NotYet([(line, "the script is too long for today's game once its helper functions stand where they are called (more than %d lines)" % MAX_LINES)])
        self.size += 4 * ind + len(text)
        if self.size > MAX_ALL:
            raise NotYet([(line, "the script is too long for today's game")])
        self.out.append(("    " * ind + text, line))

    def notes(self, ind, line):
        """The comments on lines of their own above this line."""
        while self.own_lines and self.own_lines[-1] < line:
            n = self.own_lines.pop()
            t = self.comments.pop(n)[0]
            if t and t not in OWN_LINES:
                self.emit(1 if re.match(r"(block|end) \w", t) else ind, "# " + t.replace("#", "no. "), n)

    def behind(self, line):
        c = self.comments.get(line)
        if not c or c[1]:
            return ""
        del self.comments[line]
        return "   # " + c[0] if c[0] else ""

    def code(self, ind, text, line):
        self.emit(ind, text + self.behind(line), line)

    def block(self, body, ind, tail):
        """tail: how `return` ends it: "enter" (an on_enter), "frame", "inline" (in a helper: only at its end), "inner" (in a
        helper, with more behind it: not at all)."""
        size = len(self.out)
        for i, n in enumerate(body):
            if len(self.bad) > MAX_BAD:
                raise NotYet(sorted(self.bad))
            self.step(n.line)
            try:
                self.notes(ind, n.line)
                last = i == len(body) - 1
                if n.kind == "Local" and len(n.vars) > len(n.values):
                    self.no_value(n, body[i + 1:], ind)
                self.line(n, ind, "inner" if tail == "inline" and (not last or n.kind in ("While", "Repeat", "ForNum")) else tail, last)
            except _No as e:
                self.bad.append((e.line, e.text))
            except IndexError:
                self.bad.append((n.line, "a call in it wants one more value"))
        if not any(not t.strip().startswith("#") for t, _ in self.out[size:]):
            self.emit(ind, "%s = %s" % ((self.old_name("nothing_"),) * 2), body[-1].line if body else self.out[-1][1])   # (a block needs a line)

    def gets(self, body, v, has=False):
        """Follows the lines: whether the local v surely has a value behind them; None: a line may read it without one."""
        def reads(x):
            for m in luaast.walk(x):
                self.step()
                if m.kind == "Name" and m.var is v:
                    return True
            return False
        for n in body:
            self.step(n.line)
            if has:
                return True
            k = n.kind
            if k == "Assign":
                if reads(n.values) or reads([t for t in n.targets if t.kind != "Name"]):
                    return None
                has = any(t.kind == "Name" and t.var is v for t in n.targets)
            elif k == "If":
                arms = []
                for c, a in n.arms:
                    if c is not None and reads([c]):
                        return None
                    arms.append(self.gets(a, v))
                if None in arms:
                    return None
                has = n.arms[-1][0] is None and all(arms)
            elif k == "While":
                if reads([n.cond]) or self.gets(n.body, v) is None:
                    return None
            elif k == "ForNum":
                if reads(n.values) or self.gets(n.body, v) is None:
                    return None
            elif k in ("Do", "Repeat"):
                has = self.gets(n.body, v)
                if has is None or k == "Repeat" and not has and reads([n.cond]):
                    return None
            elif reads([n]):
                return None
            elif k == "Return":
                return True   # (nothing behind it runs)
        return has

    def no_value(self, n, rest, ind):
        """`local x`: nil until a line sets it. As a yes / no that is a no; as a number it is nothing the old language has."""
        if len(n.vars) > 50:
            self.no(n, "more than 50 values in one line: write several lines")
        for v in n.vars[len(n.values):]:
            if self.gets(rest, v) is None:
                self.maybe.add(v)
                self.emit(ind, "%s = 0" % self.old_name(v), n.line)

    def unset(self, x):
        """The name of a value that may be nil here, or None."""
        self.step(x.line)
        while x.kind == "Paren":
            x = x.a
        got = self.inside(x)
        if got:
            keep, self.sub = self.sub, got[1]
            try:
                return self.unset(got[0])
            finally:
                self.sub = keep
        if x.kind == "Bin" and x.op in ("and", "or"):
            return self.unset(x.b) or (self.unset(x.a) if x.op == "and" else None)
        if x.kind == "Call" and x.fn.kind == "Name" and x.fn.var in self.funcs:
            e = self.one_value(self.funcs[x.fn.var])
            if e is None:
                return None   # (refused where it is read)
            with self.enter(x, x.fn.var):
                return self.unset(e)
        k = self.key(x)
        if k is None or isinstance(k, luaast.Var):
            return k.name if k is not None and k in self.maybe else None
        return None if k in self.set_first else "me." + k

    def need(self, x):
        u = self.unset(x)
        if u:
            self.no(x, "%s may have no value yet: %s" % (u, "give it a start in enemy.values" if u.startswith("me.") else "give it one where it says local"))

    def line(self, n, ind, tail, last):
        k = n.kind
        if k in ("Local", "Assign"):
            return self.sets(n, ind)
        if k == "CallStat":
            return self.does(n.call, ind, tail)
        if k == "If":
            return self.if_(n, ind, tail)
        if k == "While":
            self.code(ind, "while %s:" % self.cond(n.cond)[0], n.line)
            return self.block(n.body, ind + 1, tail)
        if k == "Repeat":
            self.block(n.body, ind, tail)
            self.emit(ind, "while not %s:" % self.par(self.cond(n.cond), NOT), n.line)
            return self.block(n.body, ind + 1, tail)
        if k == "ForNum":
            v = [self.constant(x) for x in n.values]
            if any(c is None or c[0] != "n" for c in v):
                self.no(n, "a for whose first or last number is worked out: use while")
            a, b, step = v[0][1], v[1][1], v[2][1] if len(v) > 2 else 1
            if step == 0 or (b - a) / step > MAX_ROUNDS:
                self.no(n, "a for with that many rounds")
            if n.var in self.changed:
                self.no(n, "a for whose %s is changed inside it: use another name for that, or while" % n.var.name)
            i = self.old_name(n.var)
            self.code(ind, "%s = %s" % (i, self.num(n.values[0])[0]), n.line)
            self.emit(ind, "while %s %s %s:" % (i, "<=" if step > 0 else ">=", self.num(n.values[1])[0]), n.line)
            self.block(n.body, ind + 1, tail)
            return self.emit(ind + 1, "%s = %s %s %s" % (i, i, "+" if step > 0 else "-", decimal(abs(step))), n.line)
        if k == "Do":
            return self.block(n.body, ind, tail)
        if k == "Return":
            if tail in ("inline", "inner"):
                if n.values or tail == "inner":
                    self.no(n, "a return in the middle of a helper function: use if ... else ... end")
                return None
            return self.goes(n.values[0] if n.values else None, ind, tail, n.line)
        self.no(n, {"ForIn": "a for over a table", "Break": "break"}.get(k, "this line"))

    def is_state(self, x):
        """Whether this is surely the name of a state (never nil)."""
        while x.kind == "Paren":
            x = x.a
        if x.kind == "Bin" and x.op == "or" and x.a.kind == "Bin" and x.a.op == "and":
            return self.is_state(x.a.b) and self.is_state(x.b)
        c = self.constant(x)
        return bool(c) and c[0] == "s"

    def goes(self, x, ind, tail, line):
        """return: the next state, or none."""
        while x is not None and x.kind == "Paren":
            x = x.a
        c = self.constant(x) if x is not None else None
        if x is None or x.kind == "Nil":
            return self.code(ind, "goto " + self.loop if tail == "enter" else "stop", line)
        if c and c[0] == "s":
            if c[1] not in self.to:
                self.no(x, "there is no state \"%s\"" % c[1])
            return self.code(ind, "goto " + self.to[c[1]], line)
        if x.kind == "Bin" and x.op == "or" and x.a.kind == "Bin" and x.a.op == "and":
            if not self.is_state(x.a.b):
                self.no(x, "`and ... or ...` whose middle may be nothing (then Lua takes the last one): use if ... else ... end")
            self.code(ind, "if %s:" % self.cond(x.a.a)[0], line)
            self.goes(x.a.b, ind + 1, tail, line)
            self.emit(ind, "else:", line)
            return self.goes(x.b, ind + 1, tail, line)
        if x.kind == "Call" and x.fn.kind == "Name" and x.fn.var in self.funcs:
            with self.enter(x, x.fn.var, ind):
                body = self.funcs[x.fn.var].body
                self.block(body, ind, tail)
                if not body or body[-1].kind != "Return":
                    self.emit(ind, "goto " + self.loop if tail == "enter" else "stop", line)
            return None
        self.no(x, "a next state that is worked out this way")

    def sets(self, n, ind):
        ts = n.vars if n.kind == "Local" else n.targets
        if max(len(ts), len(n.values)) > 50:
            self.no(n, "more than 50 values in one line: write several lines")
        keys = [t if n.kind == "Local" else self.key(t) for t in ts]
        if any(k is None for k in keys):
            self.no(n, "a value kept somewhere else than in me or a local")
        if n.kind == "Assign" and len(n.values) < len(keys):
            self.no(n, "fewer values than names: Lua sets the others to nil")
        if len(keys) > 1 and any(m.kind == "Call" and m.fn.kind == "Name" and m.fn.var in self.funcs for m in luaast.walk(n.values[1:])):
            self.no(n, "several values at once with a helper function among them: give each its own line")
        before = set()   # (the names the values in front have changed by then)
        for k, x in zip(keys, n.values):
            if before and any(m.kind in ("Name", "Index") and self.key(m) in before for m in luaast.walk([x])):
                self.no(n, "values that swap places: use a local in between")
            before.add(k)
        for i, k in enumerate(keys):
            if i >= len(n.values):
                continue   # (local x: no_value)
            x = n.values[i]
            if x.kind == "Func":
                self.no(x, "a function inside a state: put it at the top of the script")
            if x.kind == "Nil":
                self.no(x, "a value set to nil: use false or 0")
            if isinstance(k, luaast.Var) and k in self.sub:
                self.no(n, "a helper that changes what it was given")
            y = x
            while y.kind == "Paren":
                y = y.a
            if not self.yes(y) and y.kind == "Bin" and y.op == "or" and y.a.kind == "Bin" and y.a.op == "and" and not self.yes(y.a.b) and \
                    (self.constant(y.a.b), self.constant(y.b)) != (("n", 1), ("n", 0)):   # (x = c and A or B)
                self.code(ind, "if %s:" % self.cond(y.a.a)[0], n.line)
                self.emit(ind + 1, "%s = %s" % (self.old_name(k), self.num(y.a.b)[0]), n.line)
                self.emit(ind, "else:", n.line)
                self.emit(ind + 1, "%s = %s" % (self.old_name(k), self.num(y.b)[0]), n.line)
                continue
            c = self.constant(y)
            if c and c[0] == "s":
                self.no(x, "a text kept as a value")
            self.code(ind, "%s = %s" % (self.old_name(k), self.num(y)[0]), n.line)

    def if_(self, n, ind, tail):
        def every(x):
            """The conditions around a me:every: [condition or ("every", node)], None without one."""
            while x.kind == "Paren":
                x = x.a
            if x.kind == "Method" and x.name == "every" and self.is_me(x.obj):
                return [("every", x)]
            if x.kind == "Bin" and x.op == "and":
                a, b = every(x.a), every(x.b)
                return None if not a and not b else (a or [x.a]) + (b or [x.b])
            return None
        first = every(n.arms[0][0])
        if first:
            if len(n.arms) > 1:
                self.no(n, "me:every in an if with an else")
            for x in first:
                if isinstance(x, tuple):
                    if x[1].line in self.everys:   # (its clock is the line it stands on)
                        self.no(x[1], "two me:every in one line, or in lines used in more than one place: in Lua they share one clock")
                    self.everys.add(x[1].line)
            for i, x in enumerate(first):
                text = "every %s:" % self.num(x[1].args[0])[0] if isinstance(x, tuple) else "if %s:" % self.cond(x)[0]
                (self.code if i == 0 else self.emit)(ind + i, text, n.line)
            return self.block(n.arms[0][1], ind + len(first), tail)
        for i, (c, body) in enumerate(n.arms):
            at = n.line if i == 0 else c.line if c is not None else body[0].line if body else n.line
            if c is not None:
                text = self.cond(c)[0]
                (self.code if i == 0 else self.emit)(ind, "%s %s:" % ("if" if i == 0 else "elif", text) + ("" if i == 0 else self.behind(at)), at)
            else:
                if self.elses is None:
                    self.elses = [i for i, t in enumerate(self.src_lines, 1) if re.match(r"\s*else\b", t)]
                k = bisect.bisect_right(self.elses, at) - 1
                here = self.elses[k] if k >= 0 and self.elses[k] >= n.line else at
                self.emit(ind, "else:" + self.behind(here), here)
            self.block(body, ind + 1, tail)

    def anim(self, x):
        c = self.constant(x)
        if c and c[0] == "s":
            if c[1] in self.anims:
                return str(self.anims.index(c[1]))
            m = re.match(r"animation_(\d+)\Z", c[1])
            if m:
                return m.group(1)
            self.no(x, "there is no animation \"%s\"" % c[1])
        return self.num(x)[0]

    def options(self, x, names):
        """The fields of a call's {..}: {name: node}."""
        if x is None:
            return {}
        if x.kind != "Table" or any(k is None or k.kind != "Str" for k, _ in x.items):
            self.no(x, "options that don't stand in the call itself: {%s = ...}" % names[0])
        return {k.value: v for k, v in x.items if v.kind != "Nil"}

    def does(self, x, ind, tail):
        """A call that stands alone."""
        if x.kind == "Call":
            f = x.fn
            if f.kind == "Name" and f.var in self.known and f.var.name == "numbered":
                name = self.constant(x.args[1])[1]
                return self.code(ind, "%s %s" % ({"play": "anim"}.get(name, name), self.num(x.args[2])[0]), x.line)
            if f.kind == "Name" and f.var in self.funcs:
                with self.enter(x, f.var, ind):
                    self.block(self.funcs[f.var].body, ind, "inline")
                return None
            self.no(x, "the function %s" % self.called(f))
        if x.kind != "Method" or not self.is_me(x.obj):
            self.no(x, "a call on something that is not the enemy")
        n, a = x.name, x.args

        def num(i):
            return self.num(a[i])[0]
        if n in MOVES or n == "follow_path":
            for y in a:
                c = self.constant(y)
                if c and c[0] == "n" and c[1] < 0:
                    self.no(x, "me:%s with a speed below 0" % n)
        if n in MOVES:
            sp = {"walk_toward": 1, "walk_away": 1, "fly_toward": 1}.get(n, 0)
            if n == "walk_toward" and self.word(a, 0, x) == "home":
                text = "move home " + self.speed(a[1])
            elif n == "stop":
                text = "move stop"
            elif n == "hover":
                text = "move hover 0"
            else:
                text = "move %s %s" % (MOVES[n], self.speed(a[sp]))
        elif n == "follow_path":
            text = "move path" + (" " + self.speed(a[0]) if a else "")
        elif n == "velocity":
            text = "velocity %s, %s" % (self.speed(a[0]), self.speed(a[1]))
        elif n in ("leash", "jump", "opacity", "rotate", "scale", "form"):
            text = "%s %s" % (n, num(0))
        elif n in ("offset", "teleport"):
            text = "%s %s, %s" % (n, num(0), num(1))
        elif n == "teleport_home":
            text = "teleport home"
        elif n in ("turn", "show", "hide", "heal"):
            text = n
        elif n == "face":
            text = "face " + self.word(a, 0, x)
        elif n in ("gravity", "walls", "harmless"):
            c = self.constant(a[0])
            if not c or c[0] != "b":
                self.code(ind, "if %s:" % self.cond(a[0])[0], x.line)
                self.emit(ind + 1, n + " on", x.line)
                self.emit(ind, "else:", x.line)
                return self.emit(ind + 1, n + " off", x.line)
            text = "%s %s" % (n, "on" if c[1] else "off")
        elif n in ("play", "attack"):
            text = "%s %s" % ({"play": "anim"}.get(n, n), self.anim(a[0]))
        elif n == "attack_box":
            text = "hitbox " + ", ".join(num(i) for i in range(4))
        elif n == "attack_box_of_frame":
            text = "hitbox frame " + num(0)
        elif n == "own_attack":
            text = "attack own " + num(0)
        elif n == "own_state":
            text = "own state " + num(0) + (", " + num(1) if len(a) > 1 else "")
        elif n == "wait":
            text = "wait " + num(0)
        elif n == "say":
            t = self.word(a, 0, x)
            if '"' in t or "#" in t or "\n" in t:
                self.no(x, "a text with \" or # or a line break in it")
            text = 'say "%s"' % t
        elif n == "shoot":
            o = self.options(a[1] if len(a) > 1 else None, ("speed",))
            text = 'shoot "%s"' % self.word(a, 0, x)
            text += " speed " + self.speed(o["speed"]) if "speed" in o else ""
            text += " angle " + self.num(o["angle"])[0] if "angle" in o else ""
            if "x" in o or "y" in o:
                at = [self.constant(o[k]) if k in o else ("n", 0) for k in ("x", "y")]
                if any(c is None or c[0] != "n" for c in at):
                    self.no(x, "a shot whose x or y is worked out")
                text += " from %s, %s" % tuple(("-" if c[1] < 0 else "") + decimal(abs(c[1])) for c in at)
        elif n == "effect":
            o = self.options(a[1] if len(a) > 1 else None, ("x",))
            text = "effect " + num(0) + (" at %s, %s" % tuple(self.num(o[k])[0] if k in o else "0" for k in ("x", "y")) if o else "")
        elif n == "voice":
            text = 'voice "%s"' % self.word(a, 0, x)
        elif n == "sound":
            c = self.constant(a[0])
            if c and c[0] == "s":
                own = [s for s in self.sounds if s == c[1]]
                number = enemyai.sound_table_id(c[1])
                if not own and number is None:
                    self.no(x, "there is no sound \"%s\"" % c[1])
                text = 'sound "%s"' % c[1] if own else "sound %d" % number
                if not own and x.line not in self.comments:
                    text += "   # " + c[1]
            else:
                text = "sound " + num(0)
        else:
            self.no(x, "me:%s" % n)
        self.code(ind, text, x.line)

    def at_start(self):
        """The enemy's own values that the first lines of its first state set, before anything reads one or leaves."""
        got, f = set(), self.states[0][1] or self.states[0][2]
        for n in f.body if f is not None else ():
            if n.kind not in ("Assign", "Local", "CallStat") or n.kind == "CallStat" and n.call.kind != "Method":
                break
            targets = n.targets if n.kind == "Assign" else []
            inside = n.values if n.kind != "CallStat" else [n.call]
            safe = {id(m.a) for m in luaast.walk(inside) if m.kind == "Bin" and m.op == "or" and self.constant(m.b) in (("n", 0), ("b", False))}   # (me.n or 0)
            if any(m.kind == "Call" and m.fn.kind == "Name" and m.fn.var in self.funcs or
                   m.kind == "Index" and id(m) not in safe and isinstance(self.key(m), str) and self.key(m) not in got for m in luaast.walk(inside)):
                break
            got |= {self.key(t) for t in targets if isinstance(self.key(t), str)}
        return got

    # ---- the whole script
    def run(self):
        for kind, v, ln in luaast.lex(self.src):
            if kind == "kw" and v in ("break", "goto"):
                self.bad.append((ln, v))
        self.top()
        if self.bad:
            raise NotYet(sorted(self.bad))
        names = [s[0] for s in self.states]
        first = self.first or (names[0] if len(names) == 1 else None)
        if first not in names:
            raise NotYet([(1, "the first state is not set (enemy.first = \"...\")")])
        self.states.sort(key=lambda s: s[0] != first)   # (the old language starts with the first one)
        self.me = {f.params[0] for _, a, b, _ in self.states for f in (a, b) if f is not None and f.params}
        self.to, loops, taken = {}, {}, set()
        for n, a, b, ln in self.states:
            o = re.sub(r"\W", "_", n)
            if not re.match(r"[A-Za-z_]", o) or o in enemyai.ACTIONS or o in enemyai.SENSORS or o in taken:
                o = "s_" + o
            self.to[n] = o
            taken.add(o)
            luaast.tick()
        for n, a, b, ln in self.states:
            if a is not None:
                loops[n] = self.to[n] + "__loop"
                while loops[n] in taken:
                    loops[n] += "_"
        self.types()
        for _, a, b, _ in self.states:
            for f in (a, b):
                if f is not None and f not in self.funcs.values():
                    for m in luaast.walk(f.body):
                        for v in m.vars if m.kind == "Local" else [m.var] if m.kind == "ForNum" else ():
                            self.owner[v] = id(f)
        for name, _ in self.start:   # (the enemy's own values first: they keep their names)
            self.old_name(name)
        odd = [(name, x) for name, x in self.start if self.constant(x)[1] not in (0, False)]
        for name, x in self.start:
            if self.constant(x)[0] == "s":
                self.bad.append((x.line, "a text kept as a value"))
            self.old_name(name)
        self.set_first = {name for name, _ in self.start} | self.at_start()
        old = Old()
        for i, (n, a, b, ln) in enumerate(self.states):
            self.loop = loops.get(n)
            parts = [(self.to[n], a, "enter")] if a is not None else []
            parts.append((self.loop or self.to[n], b, "frame"))
            for j, (o, f, tail) in enumerate(parts):
                line = f.line if f is not None and j else ln
                self.notes(0, line)
                self.code(0, "state %s:" % o, line)
                if i == 0 and odd and j == 0:   # (values that don't start at 0: set in its first frame)
                    flag = self.old_name("started_")
                    self.emit(1, "if %s == 0:" % flag, line)
                    self.emit(2, "%s = 1" % flag, line)
                    for name, x in odd:
                        self.emit(2, "%s = %s" % (self.old_name(name), self.num(x)[0]), x.line)
                if f is None:
                    self.emit(1, "stop", line)
                else:
                    self.block(f.body, 1, tail)
                    if tail == "enter" and not (f.body and f.body[-1].kind == "Return"):
                        self.emit(1, "goto " + self.loop, line)
                old.states.append((o, n, tail == "enter"))
        self.notes(0, 1 << 30)
        if self.bad:
            raise NotYet(sorted(set(self.bad)))
        old.script = "\n".join(t for t, _ in self.out) + "\n"
        old.lines = [ln for _, ln in self.out]
        old.values = [(self.names[k], k, "yesno" if self.kinds.get(k) == "b" else "number") for k in self.names
                      if isinstance(k, str) and k not in ("nothing_", "started_")]
        return old


def to_old(lua, anims=None, sounds=None, base=None):
    try:
        with luaast.budget():
            return _Back(lua, anims, sounds, base).run()
    except (luaast.LuaError, _No) as e:
        raise NotYet([(e.line, e.text)])
    except RecursionError:
        raise NotYet([(1, "an expression that is too long")])


def prove(lua, old, id, anims=None, sounds=None, base=None, own_shots=None, seeds=3, frames=400):
    """"" when the script and what to_old made of it do the same from the enemy's start on, else what differs first."""
    from . import enemyrun
    c = enemylua.Converted()
    c.lua, c.states = lua, old.states
    used = enemyai.compile_script(old.script, base=base, sounds=sounds, own_shots=own_shots)[1]["variables"]
    c.values = [v for v in old.values if v[0] in used]
    case = enemyrun.Case("it", old.script, id, base, sounds, own_shots, anims, c)
    _, same, text = enemyrun.compare([case], seeds, frames, from_states=False)[0]
    return "" if same else text
