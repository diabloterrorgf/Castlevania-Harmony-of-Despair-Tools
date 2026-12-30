"""hodsense part: a check that can't fail is no check. `run --check` breaks every `expr` of a kit's expects, each by itself,
and wants to see it fail; and it names values of two games that are only compared with each other.

can_fail(src, helpers): the expr is run on made-up values. A Thing stands for each var: it takes the kind of value the expr
  uses it as (a number near the ones it is compared with, a list of 0 to 3, a text of the expr ..) and keeps it. Enough
  tries without one plain False, and with plain Trues, mean that no value makes it fail.
unfailed(kit, values): the same with the values of a real run (Runner.keep_values): each value the expr uses is changed in
  turn; an expect that no change breaks is named.
twins(kit): "a['x'] == b['x']" of two games where nothing else in the case says what x should be: both can be wrong alike
  (fork_enemy_grab_boss_online 2026-12-23: a snap back on both PCs passed).

Values files: <run>/values/<case>.txt, a Python literal {"vars": {..}, "logs": {..}} (int keys and tuples stay)."""
import ast
import copy
import math
import os
import random
import re

TRIES = 400
KEEP_MAX = 1 << 20      # (characters of one case's file; larger vars are left out, the largest first)
ORDER = (ast.Lt, ast.LtE, ast.Gt, ast.GtE)


# ------------------------------------------------------------------------------------------------ made-up values
ALIKE = []       # (every fourth try: the items of a list are one and the same, so a filter takes all of them or none)
SMALL = [0, 1]   # (every fourth try: numbers so alike that sums, gaps and counts of them meet)


class _Nones(ast.NodeTransformer):
    """`X is None` asks a Thing whether it is None (it never is the object itself)."""

    def visit_Compare(self, n):
        self.generic_visit(n)
        if len(n.ops) == 1 and isinstance(n.ops[0], (ast.Is, ast.IsNot)) and isinstance(n.comparators[0], ast.Constant):
            c = ast.Call(ast.Name("_is", ast.Load()), [n.left, n.comparators[0]], [])
            return ast.UnaryOp(ast.Not(), c) if isinstance(n.ops[0], ast.IsNot) else c
        return n


def _is(a, b):
    if not isinstance(a, Thing):
        return a is b
    if a._v is None and not (a._some and b is None) and a._r.random() < 0.5:
        a._v = (b,)
    if a._v is None and b is None:
        a._some = True      # (it is something: what, the next use says)
    return a._v is not None and a._v[0] is b


class Thing:
    """A value nobody has read: what it is gets decided when the expr first uses it, and stays."""
    __slots__ = ("_r", "_pool", "_v", "_kids", "_len", "_some")

    def __init__(self, r, pool, v=None):
        self._r, self._pool, self._v, self._kids, self._len, self._some = r, pool, v, {}, None, False

    def _set(self, *picks):
        if self._v is None:
            v = self._r.choice([x for x in picks if x is not None] if self._some else picks)
            self._v = (v,)
        return self._v[0]

    def _kid(self, k):
        k = repr(k) if self._pool is not ALIKE or not isinstance(k, int) else "each"
        if k not in self._kids:
            self._kids[k] = Thing(self._r, self._pool)
        return self._kids[k]

    def _num(self, near=None):
        if near is not None and self._pool is not SMALL:
            return self._set(near, near + 1, near - 1, near + 0.5, 0, -near, near * 3 + 7)
        if self._pool is SMALL:
            return self._set(0, 0, 1)
        return self._set(*([x for x in self._pool if isinstance(x, (int, float))] + [0, 1, 2, -5, 300, 0.25]))

    def _any(self):
        return self._set(*(list(self._pool) + [None, 0, 1, 7, True, False, "other", "", 2.5]))

    def _text(self):
        v = self._set(*([x for x in self._pool if isinstance(x, str)] + ["other", ""]))
        if not isinstance(v, str):
            raise TypeError("a text wanted")
        return v

    # -- containers
    def __getitem__(self, k):
        if isinstance(k, slice):
            return list(self)[k]
        if isinstance(k, int) and self._len is not None and not -self._len <= k < self._len:
            raise IndexError(k)
        return self._kid(k if not isinstance(k, int) or k >= 0 or self._len is None else self._len + k)

    def get(self, k, default=None):
        return self._kid(k) if self._r.random() < 0.8 or repr(k) in self._kids else default

    def __len__(self):
        if self._len is None:
            ns = [x for x in self._pool if type(x) is int and 0 <= x <= 200]
            self._len = self._r.choice([0, 1, 1, 2, 3] + ns + [x + 1 for x in ns])
        return self._len

    def __iter__(self):
        return iter([self._kid(i) for i in range(len(self))])

    def keys(self):
        return [self._r.choice([x for x in self._pool if isinstance(x, str)] or ["other"]) for _ in range(len(self))]

    def values(self):
        return list(self)

    def items(self):
        return [(k, self._kid(k)) for k in self.keys()]

    def __contains__(self, x):
        return self._kid(("in", repr(x)))._set(True, False)

    # -- a truth value and comparisons
    def __bool__(self):
        if self._v is None and self._len is not None:
            return self._len > 0
        return bool(self._any())

    def _cmp(self, o, op):
        if isinstance(o, Thing):
            o = o._v[0] if o._v is not None else o._num(self._num())
        a = self._num(o) if isinstance(o, (int, float)) and not isinstance(o, bool) else self._any()
        return op(a, o)

    def __eq__(self, o):
        if isinstance(o, Thing):
            if o is self:
                return True
            o = o._v[0] if o._v is not None else o._any()
        if self._v is None and isinstance(o, (int, float)) and not isinstance(o, bool):
            return self._num(o) == o
        if self._v is None:
            other = {list: ["other"], dict: {"other": 1}, tuple: ("other",), set: {"other"}, bool: not o}.get(type(o), "other")
            return self._set(o, other) == o
        return self._v[0] == o

    def __ne__(self, o):
        return not self == o

    def __lt__(self, o):
        return self._cmp(o, lambda a, b: a < b)

    def __le__(self, o):
        return self._cmp(o, lambda a, b: a <= b)

    def __gt__(self, o):
        return self._cmp(o, lambda a, b: a > b)

    def __ge__(self, o):
        return self._cmp(o, lambda a, b: a >= b)

    def __hash__(self):
        return hash(self._any())

    # -- numbers and texts
    def __float__(self):
        return float(self._num())

    def __int__(self):
        return int(self._num())

    __index__ = __int__

    def __round__(self, n=None):
        return round(self._num(), n) if n is not None else round(self._num())

    def __abs__(self):
        return abs(self._num())

    def __neg__(self):
        return -self._num()

    def __str__(self):
        return str(self._any())

    def __repr__(self):
        return repr(self._v[0]) if self._v is not None else "?"

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return getattr(self._text(), name)


def _plain(x):
    return (x._num() if isinstance(x, Thing) else x)


def _arith(name):
    import operator
    op = getattr(operator, name)

    def there(self, o):
        if isinstance(o, str):
            return op(self._text(), o)
        if isinstance(o, (list, tuple)):
            return op(type(o)(self), o)
        return op(self._num(), _plain(o))

    def back(self, o):
        if isinstance(o, str) and name == "mod":
            return o
        if isinstance(o, (list, tuple)):
            return op(o, type(o)(self))
        return op(o, self._text() if isinstance(o, str) else self._num())
    return there, back


for _n in ("add", "sub", "mul", "truediv", "floordiv", "mod", "pow", "and_", "or_", "xor"):
    _a, _b = _arith(_n)
    setattr(Thing, "__%s__" % _n.strip("_"), _a)
    setattr(Thing, "__r%s__" % _n.strip("_"), _b)


def _constants(tree):
    out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and not isinstance(n.value, (bytes, complex, type(Ellipsis))) and n.value not in out:
            out.append(n.value)
        elif isinstance(n, (ast.List, ast.Dict, ast.Tuple)) and isinstance(getattr(n, "ctx", ast.Load()), ast.Load):
            try:
                out.append(ast.literal_eval(n))
            except ValueError:
                pass
    return out


WAITS = {"box_wav"}   # (helpers that wait for a file of the run, minutes each time: can_fail never calls them)


def can_fail(src, helpers, tries=TRIES, seed=1):
    """True (some values make it False), False (none of many did, and some made it True), None (can't tell: it needs real
    values). helpers: the names an expr may use that are no vars (Runner.env)."""
    try:
        tree = ast.parse(src, mode="eval")
        code = compile(ast.fix_missing_locations(_Nones().visit(ast.parse(src, mode="eval"))), "<expect>", "eval")
    except SyntaxError:
        return None
    own = {n.arg for n in ast.walk(tree) if isinstance(n, ast.arg)} | {
        n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load)}
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} - own
    free, pool, r, true, odd = names - set(helpers), _constants(tree), random.Random(seed), 0, 0
    ALIKE[:] = pool
    if names & WAITS & set(helpers):
        return None
    logs = names & {"n", "matches", "first"}
    for i in range(tries if free or logs else 1):
        got, vals = {}, {3: SMALL, 2: ALIKE}.get(i % 4, pool)

        def groups(name):
            if name not in got:
                got[name] = [Thing(r, vals) for _ in range(r.choice([0, 1, 2, 5] + [x for x in pool if type(x) is int and 0 <= x <= 50]))]
            return got[name]
        g = {k: helpers[k] for k in names if k in helpers}
        g.update({k: Thing(r, vals) for k in free}, _is=_is, __builtins__={})
        g.update({k: f for k, f in (("n", lambda x: len(groups(x))), ("matches", lambda x: list(groups(x))),
                                    ("first", lambda x: (groups(x) or [None])[0])) if k in logs})
        try:
            ok = bool(eval(code, g))
        except Exception:  # noqa: BLE001  (these values don't fit together: no answer)
            odd += 1
            continue
        if not ok:
            return True
        true += 1
    return False if true >= (20 if free or logs else 1) and odd * 4 < true else None   # (many misfits: too little was tried)


# ------------------------------------------------------------------------------------------------ a run's own values
def keep(folder, case, vars_, logs):
    """Writes one case's values; what is no plain value (audio bytes, NaN) or too big is left out."""
    def text(v):
        t = repr(v)
        try:
            return t if len(t) <= KEEP_MAX and ast.literal_eval(t) == v else None
        except (ValueError, SyntaxError, MemoryError, RecursionError):
            return None
    parts = {k: t for k, t in ((k, text(v)) for k, v in vars_.items() if not (isinstance(v, dict) and "pcm" in v)) if t}
    lg = {k: t for k, t in ((k, text(v)) for k, v in logs.items()) if t}
    while parts and sum(map(len, parts.values())) + sum(map(len, lg.values())) > KEEP_MAX:
        parts.pop(max(parts, key=lambda k: len(parts[k])))
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, re.sub(r"[^\w.-]", "_", str(case)) + ".txt"), "w", encoding="utf-8") as f:
        f.write("{'vars': {%s},\n 'logs': {%s}}\n" % (",\n  ".join("%r: %s" % x for x in parts.items()),
                                                    ",\n  ".join("%r: %s" % x for x in lg.items())))


def load(run_dir):
    """{case id as in the file name: {"vars", "logs"}} of a run folder."""
    out, d = {}, os.path.join(run_dir, "values")
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else ():
        if f.endswith(".txt"):
            try:
                with open(os.path.join(d, f), encoding="utf-8") as fh:
                    out[f[:-4]] = ast.literal_eval(fh.read())
            except (OSError, ValueError, SyntaxError, MemoryError, RecursionError):
                continue
    return out


def newest(runs_dir, kit_name, part="values"):
    """The newest run folder of this kit that has `part` (its kept values), or None."""
    try:
        ds = [d for d in os.listdir(runs_dir) if re.fullmatch(re.escape(kit_name) + r"_\d{8}-\d{6}", d)]
    except OSError:
        return None
    return next((os.path.join(runs_dir, d) for d in sorted(ds, reverse=True)
                 if os.path.exists(os.path.join(runs_dir, d, part))), None)


def _leaves(v, path=(), out=None, most=600):
    out = [] if out is None else out
    if len(out) >= most:
        return out
    if isinstance(v, dict) and v:
        for k, x in v.items():
            _leaves(x, path + (k,), out, most)
    elif isinstance(v, (list, tuple)) and v:
        for i, x in enumerate(v):
            _leaves(x, path + (i,), out, most)
        out.append(path)      # (the list itself too: emptied)
    else:
        out.append(path)
    return out


def _at(v, path):
    for k in path:
        v = v[k]
    return v


def _with(v, path, new):
    if not path:
        return new
    c = dict(v) if isinstance(v, dict) else list(v)
    c[path[0]] = _with(v[path[0]], path[1:], new)
    return tuple(c) if isinstance(v, tuple) else c


def _wrong(v):
    if isinstance(v, bool):
        return [not v]
    if isinstance(v, (int, float)):
        return [v + 1000, 0 if v else 1, -v - 1] if not isinstance(v, float) or math.isfinite(v) else [0]
    if isinstance(v, str):
        return ["other", ""]
    if isinstance(v, (list, tuple, dict)):
        return [type(v)()] if v else ([{"other": 1}] if isinstance(v, dict) else [type(v)(["other"])])
    return [0, 1, "other"]


def unfailed(expects, values, env):
    """[expr] of a case that held with these values and that no single changed value breaks. env(vars, logs) -> the names."""
    vars_, logs, out = values.get("vars") or {}, values.get("logs") or {}, []

    def holds(src, v, lg):
        try:
            return bool(eval(src, dict(env(v, lg), __builtins__={})))
        except Exception:  # noqa: BLE001
            return False
    for e in expects:
        src = e.get("expr")
        if not isinstance(src, str) or not holds(src, copy.deepcopy(vars_), logs):
            continue
        used = {n.id for n in ast.walk(ast.parse(src, mode="eval")) if isinstance(n, ast.Name)}
        asked = {n.value for n in ast.walk(ast.parse(src, mode="eval")) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
        broke = False
        for k in sorted(used & set(vars_)):
            for path in _leaves(vars_[k]):
                if any(not holds(src, dict(vars_, **{k: _with(vars_[k], path, w)}), logs) for w in _wrong(_at(vars_[k], path))):
                    broke = True
                    break
            if broke:
                break
        for k in () if broke else sorted(asked & set(logs)):
            if not holds(src, vars_, dict(logs, **{k: []})) or any(
                    not holds(src, vars_, dict(logs, **{k: _with(logs[k], p, w)})) for p in _leaves(logs[k]) for w in _wrong(_at(logs[k], p))):
                broke = True
                break
        if not broke:
            out.append(src)
    return out


# ------------------------------------------------------------------------------------------------ both sides alike
def sources(case):
    """{var: the instance it was read from} of a case's steps (a with_as var: "each", one per key)."""
    out = {}
    for st in case.get("steps") or []:
        if st.get("as") and any(k in st for k in ("read", "watch", "api", "hs", "inst_hs")):
            out[st["as"]] = st.get("inst", 1)
        if st.get("with_as"):
            out[st["with_as"]] = "each"
    return out


def _side(node, src):
    """(instance, the expression with its var left out, its last key) when a node reads one var of one game."""
    names = [n for n in ast.walk(node) if isinstance(n, ast.Name) and n.id in src]
    if len({n.id for n in names}) != 1:
        return None
    who, text = src[names[0].id], ast.unparse(node)
    if who == "each":   # (r["2"]: the key names the game)
        m = re.search(r"\b%s\[(['\"]?)(\d)\1\]" % re.escape(names[0].id), text)
        if not m:
            return None
        who, text = int(m.group(2)), text.replace(m.group(0), "VAR")
    keys = [n.slice.value for n in ast.walk(node) if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Constant)
            and isinstance(n.slice.value, str) and not n.slice.value.isdigit()]
    return who, re.sub(r"\b%s\b" % re.escape(names[0].id), "VAR", text), keys


def twins(case):
    """["a['x'] == b['x']"]: values of two games compared with each other, while no expect of the case compares either with
    anything else (a number, a text, an earlier value of the same game, a limit)."""
    src, pairs, others = sources(case), [], []
    for e in case.get("expect") or []:
        if not isinstance(e.get("expr"), str):
            continue
        try:
            tree = ast.parse(e["expr"], mode="eval")
        except SyntaxError:
            continue
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "approx" and len(n.args) >= 2:
                sides, eq = n.args[:2], True
            elif isinstance(n, ast.Compare):
                sides, eq = [n.left] + n.comparators, len(n.ops) == 1 and isinstance(n.ops[0], ast.Eq)
            else:
                continue
            got = [_side(x, src) for x in sides]
            if eq and all(got) and got[0][0] != got[1][0] and got[0][1] == got[1][1]:
                pairs.append((ast.unparse(n), {m.id for x in sides for m in ast.walk(x) if isinstance(m, ast.Name) and m.id in src}, got[0][2]))
            else:
                others += [ast.unparse(x) for x in sides] + [k for x in got if x for k in x[2]]
    seen = " ".join(others)
    return [t for t, who, keys in pairs if not (keys[-1] in others or repr(keys[-1]) in seen if keys else
                                                any(re.search(r"\b%s\b" % re.escape(w), seen) for w in who))]
