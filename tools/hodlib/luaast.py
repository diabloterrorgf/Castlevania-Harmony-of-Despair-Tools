"""A Lua 5.4 parser for the checks that must know what a script means (apiboth.py): source text -> a tree in which every
name is already the variable it stands for, by Lua's own scope rules.

It reads exactly what the engine's llex.c and lparser.c read and raises LuaError for everything else, so a check built on
it never works on a guess. It doesn't look for what only the compiler refuses (a goto without its label, too many
locals, a break outside a loop): luacheck.py asks the engine's own Lua for those.

Node: kind, line, and by kind:
  expressions  Nil True False Vararg | Num(value) Str(value) | Name(var) | Index(obj, key) | Call(fn, args)
               Method(obj, name, args) | Func(params, vararg, body) | Table(items: [(key node or None, value)])
               Bin(op, a, b) | Un(op, a) | Paren(a)
  statements   Local(vars, values) Assign(targets, values) Do(body) While(cond, body) Repeat(body, cond)
               If(arms: [(cond or None, body)]) ForNum(var, values, body) ForIn(vars, values, body)
               Return(values) CallStat(call)
`function a.b:c() end` is an Assign of a Func with the parameter self; `local function f() end` a Local."""
import re
import threading
import time

KEYWORDS = frozenset("""and break do else elseif end false for function goto if in local nil not or repeat return then true until
    while""".split())
MAX_DEPTH = 190   # (nested blocks and expressions; the engine's own Lua stops at 64 C levels, luacheck says so)


class LuaError(Exception):
    def __init__(self, line, text):
        super().__init__("%d: %s" % (line, text))
        self.line, self.text = line, text


# ------------------------------------------------------------------ one time limit for everything that reads a script
# A script may come from a stranger's file: whatever a check does with it, it does in this much processor time, or the script
# counts as too large. Who starts a check says `with budget():` (one inside another belongs to it); every loop over a script
# calls tick(), which walk() and children() do by themselves.
SECONDS = 5.0
TOO_MUCH = "the script is too large to check: make it shorter, or split its helper functions"
_now = threading.local()


class TooMuch(LuaError):
    def __init__(self, line=1):
        super().__init__(line, TOO_MUCH)


class budget:
    def __init__(self, seconds=None):
        self.seconds = SECONDS if seconds is None else seconds

    def __enter__(self):
        self.outer = getattr(_now, "budget", None)
        if self.outer is None:
            self.end, self.count, self.hints = time.thread_time() + self.seconds, 0, 0
            _now.budget = self
        return self

    def __exit__(self, *_):
        if self.outer is None:
            _now.budget = None


def tick(n=1):
    b = getattr(_now, "budget", None)
    if b is not None:
        b.count += n
        if b.count >= 2000:
            b.count = 0
            if time.thread_time() > b.end:
                raise TooMuch()


def hint(most):
    """Whether one more "did you mean" is worth its time (without a budget: always)."""
    b = getattr(_now, "budget", None)
    if b is None:
        return True
    b.hints += 1
    return b.hints <= most


def short(text, most=600):
    """A message as long as a person reads it (a name in it may have 100,000 letters)."""
    return text if len(text) <= most else text[:most // 2] + " ... " + text[-most // 3:]


def number(text):
    """What a number in a script is worth (1e999, 0x1p9999: endless)."""
    try:
        return float.fromhex(text) if text[:2] in ("0x", "0X") else float(text)
    except OverflowError:
        return float("inf")


class Ticking:
    """A list of nodes that is read again and again: each round counts."""
    def __init__(self, nodes):
        self.nodes = nodes

    def __iter__(self):
        for n in self.nodes:
            tick()
            yield n


class Var:
    """A variable: one local (or parameter, or loop variable) of one scope, or a global (name, by the caller's table)."""
    __slots__ = ("name", "is_global")

    def __init__(self, name, is_global=False):
        self.name, self.is_global = name, is_global


class Node:
    def __init__(self, kind, line, **kw):
        self.kind, self.line = kind, line
        self.__dict__.update(kw)


# ------------------------------------------------------------------ the lexer (llex.c)
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_LONG = re.compile(r"\[(=*)\[")
_HEX = re.compile(r"0[xX](?:[0-9a-fA-F]+(?:\.[0-9a-fA-F]*)?|\.[0-9a-fA-F]+)(?:[pP][+-]?[0-9]+)?")
_DEC = re.compile(r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_OPS = ("...", "..", "==", "~=", "<=", ">=", "::", "//", "<<", ">>")
_ONE = frozenset("+-*/%^#&~|<>=(){}[];:,.")
_ESC = {"a": "\a", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t", "v": "\v", "\\": "\\", '"': '"', "'": "'", "\n": "\n"}
_SPACE = " \t\n\f\v"


def lex(src):
    """[(kind, value, line)]: kind "name", "kw", "op", "str" (the text it stands for), "num", and "end" last."""
    src = re.sub("\r\n|\n\r|\r", "\n", src)   # (inclinenumber: each of them is one line end, in comments and strings too)
    out, i, n, line = [], 0, len(src), 1

    def long(m, what):
        end = src.find("]" + m.group(1) + "]", m.end())
        if end < 0:
            raise LuaError(line, "unfinished %s" % what)
        return src[m.end():end], end + len(m.group(1)) + 2

    while i < n:
        c = src[i]
        if c in _SPACE:
            line += c == "\n"
            i += 1
        elif src.startswith("--", i):
            m = _LONG.match(src, i + 2)
            if m:
                text, i = long(m, "long comment")
                line += text.count("\n")
            else:
                end = src.find("\n", i)
                i = n if end < 0 else end
        elif c == "[" and _LONG.match(src, i):
            text, i = long(_LONG.match(src, i), "long string")
            out.append(("str", text[1:] if text.startswith("\n") else text, line))
            line += text.count("\n")
        elif c in "\"'":
            text, i, more = _short(src, i, line)
            out.append(("str", text, line))
            line += more
        elif _NAME.match(src, i):
            w = _NAME.match(src, i).group(0)
            out.append(("kw" if w in KEYWORDS else "name", w, line))
            i += len(w)
        elif c in "0123456789" or c == "." and src[i + 1:i + 2] in tuple("0123456789"):
            m = _HEX.match(src, i) or _DEC.match(src, i)
            if src[m.end():m.end() + 1] and (src[m.end()] in "._" or src[m.end()].isascii() and src[m.end()].isalnum()):
                raise LuaError(line, "malformed number")
            out.append(("num", m.group(0), line))
            i = m.end()
        else:
            op = next((x for x in _OPS if src.startswith(x, i)), c if c in _ONE else None)
            if op is None:
                raise LuaError(line, "a character Lua doesn't know (%r)" % c)
            out.append(("op", op, line))
            i += len(op)
    out.append(("end", "the end of the script", line))
    return out


def _short(src, i, line):
    """(text, the index after it, line ends in it) of the string in quotes at i. A byte above 127 from \\x or \\ddd becomes the
    character of that number: not the UTF-8 the engine would see, but never an ASCII name either."""
    q, j, out, more, n = src[i], i + 1, [], 0, len(src)
    while True:
        c = src[j] if j < n else "\n"
        if c == "\n":
            raise LuaError(line, "unfinished string")
        if c == q:
            return "".join(out), j + 1, more
        if c != "\\":
            out.append(c)
            j += 1
            continue
        e = src[j + 1:j + 2]
        if e and e in _ESC:
            out.append(_ESC[e])
            more += e == "\n"
            j += 2
            continue
        m = (re.compile(r"x([0-9a-fA-F]{2})").match(src, j + 1) or re.compile(r"u\{([0-9a-fA-F]{1,8})\}").match(src, j + 1))
        d = re.compile(r"[0-9]{1,3}").match(src, j + 1)
        if e == "z":
            j += 2
            while j < n and src[j] in _SPACE:
                more += src[j] == "\n"
                j += 1
        elif m:
            v = int(m.group(1), 16)
            out.append(chr(v) if v < 0x110000 else "�")
            j = m.end()
        elif d and int(d.group(0)) < 256:
            out.append(chr(int(d.group(0))))
            j = d.end()
        else:
            raise LuaError(line, "invalid escape sequence")


# ------------------------------------------------------------------ the parser (lparser.c)
_LEFT = {"or": 1, "and": 2, "<": 3, ">": 3, "<=": 3, ">=": 3, "~=": 3, "==": 3, "|": 4, "~": 5, "&": 6, "<<": 7, ">>": 7,
         "..": 9, "+": 10, "-": 10, "*": 11, "/": 11, "//": 11, "%": 11, "^": 14}
_RIGHT = dict(_LEFT, **{"..": 8, "^": 13})
_UNARY = 12


class _Parser:
    def __init__(self, src, globals_):
        self.t, self.i = lex(src), 0
        self.globals, self.scopes, self.depth = globals_, [], 0

    # -- tokens
    @property
    def line(self):
        return self.t[self.i][2]

    def at(self, *texts):
        k, v, _l = self.t[self.i]
        return k in ("op", "kw") and v in texts

    def take(self, *texts):
        if self.at(*texts):
            self.i += 1
            return self.t[self.i - 1][1]
        return None

    def need(self, text, opened=None, what=None):   # (opened: the line of what it closes)
        if not self.take(text):
            self.fail("%s expected%s" % (text, " (to close %s at line %d)" % ("'%s'" % what if what else "the one", opened) if opened else ""))

    def fail(self, text):
        raise LuaError(self.line, "%s near %s" % (text, str(self.t[self.i][1])[:40]))

    def name(self):
        k, v, _l = self.t[self.i]
        if k != "name":
            self.fail("a name expected")
        self.i += 1
        return v

    # -- scopes
    def declare(self, name):
        v = Var(name)
        self.scopes[-1][name] = v
        return v

    def var(self, name):
        for s in reversed(self.scopes):
            if name in s:
                return s[name]
        return self.globals.setdefault(name, Var(name, True))

    def deeper(self):
        self.depth += 1
        if self.depth > MAX_DEPTH:
            self.fail("too deeply nested")

    # -- statements
    def chunk(self):
        self.scopes.append({})
        body = self.statements()
        if self.t[self.i][0] != "end":
            self.fail("the end of the script expected")
        return body

    def block(self, names=()):
        """(body, the variables made for names)."""
        self.deeper()
        self.scopes.append({})
        made = [self.declare(n) for n in names]
        body = self.statements()
        self.scopes.pop()
        self.depth -= 1
        return body, made

    def statements(self):
        out = []
        while not (self.t[self.i][0] == "end" or self.at("end", "else", "elseif", "until")):
            line = self.line
            if self.take("return"):
                values = [] if self.t[self.i][0] == "end" or self.at("end", "else", "elseif", "until", ";") else self.exprs()
                self.take(";")
                out.append(Node("Return", line, values=values))
                break
            s = self.statement(line)
            if s is not None:
                out.append(s)
        return out

    def statement(self, line):
        if self.take(";") or self.take("break"):
            return None
        if self.take("goto"):
            self.name()
            return None
        if self.take("::"):
            self.name()
            self.need("::")
            return None
        if self.take("if"):
            arms = []
            while True:
                cond = self.expr()
                self.need("then")
                arms.append((cond, self.block()[0]))
                if not self.take("elseif"):
                    break
            if self.take("else"):
                arms.append((None, self.block()[0]))
            self.need("end", line, "if")
            return Node("If", line, arms=arms)
        if self.take("while"):
            cond = self.expr()
            self.need("do")
            body = self.block()[0]
            self.need("end", line, "while")
            return Node("While", line, cond=cond, body=body)
        if self.take("do"):
            body = self.block()[0]
            self.need("end", line, "do")
            return Node("Do", line, body=body)
        if self.take("repeat"):
            self.deeper()
            self.scopes.append({})
            body = self.statements()
            self.need("until", line, "repeat")
            cond = self.expr()   # (it sees the block's locals)
            self.scopes.pop()
            self.depth -= 1
            return Node("Repeat", line, body=body, cond=cond)
        if self.take("for"):
            return self.loop(line)
        if self.take("function"):
            target = Node("Name", line, var=self.var(self.name()))
            method = False
            while self.at(".", ":"):
                method = self.take(".", ":") == ":"
                target = Node("Index", line, obj=target, key=Node("Str", line, value=self.name()))
                if method:
                    break
            return Node("Assign", line, targets=[target], values=[self.function(line, method)])
        if self.take("local"):
            if self.take("function"):
                v = self.declare(self.name())   # (its body sees it)
                return Node("Local", line, vars=[v], values=[self.function(line)])
            names = []
            while True:
                names.append(self.name())
                if self.take("<"):
                    if self.name() not in ("const", "close"):
                        self.fail("an attribute Lua doesn't know")
                    self.need(">")
                if not self.take(","):
                    break
            values = self.exprs() if self.take("=") else []   # (they don't see the new names)
            return Node("Local", line, vars=[self.declare(n) for n in names], values=values)
        e = self.suffixed()
        if self.at("=", ","):
            targets = [e]
            while self.take(","):
                targets.append(self.suffixed())
            self.need("=")
            if any(x.kind not in ("Name", "Index") for x in targets):
                self.fail("syntax error")
            return Node("Assign", line, targets=targets, values=self.exprs())
        if e.kind not in ("Call", "Method"):
            self.fail("syntax error")
        return Node("CallStat", line, call=e)

    def loop(self, line):
        names = [self.name()]
        count = self.take("=")
        if not count:
            while self.take(","):
                names.append(self.name())
            self.need("in")
        values = self.exprs()
        if count and len(values) not in (2, 3):
            self.fail("a for needs two or three numbers")
        self.need("do")
        body, made = self.block(names)
        self.need("end", line, "for")
        if count:
            return Node("ForNum", line, var=made[0], values=values, body=body)
        return Node("ForIn", line, vars=made, values=values, body=body)

    # -- expressions
    def exprs(self):
        out = [self.expr()]
        while self.take(","):
            out.append(self.expr())
        return out

    def function(self, line, method=False):
        names, vararg = ["self"] if method else [], False
        self.need("(")
        while not self.at(")"):
            if self.take("..."):
                vararg = True
                break
            names.append(self.name())
            if not self.take(","):
                break
            if self.at(")"):
                self.fail("a name expected")
        self.need(")")
        body, made = self.block(names)
        self.need("end", line, "function")
        return Node("Func", line, params=made, vararg=vararg, body=body)

    def table(self):
        line, items = self.line, []
        self.need("{")
        while not self.at("}"):
            at = self.line
            if self.take("["):
                key = self.expr()
                self.need("]")
                self.need("=")
                items.append((key, self.expr()))
            elif self.t[self.i][0] == "name" and self.t[self.i + 1][:2] == ("op", "="):
                key = Node("Str", at, value=self.name())
                self.need("=")
                items.append((key, self.expr()))
            else:
                items.append((None, self.expr()))
            if not self.take(",", ";"):
                break
        self.need("}", line, "{")
        return Node("Table", line, items=items)

    def suffixed(self):
        line = self.line
        if self.take("("):
            e = Node("Paren", line, a=self.expr())
            self.need(")", line, "(")
        else:
            e = Node("Name", line, var=self.var(self.name()))
        while True:
            line = self.line
            if self.take("."):
                e = Node("Index", line, obj=e, key=Node("Str", line, value=self.name()))
            elif self.take("["):
                e = Node("Index", line, obj=e, key=self.expr())
                self.need("]")
            elif self.take(":"):
                name = self.name()
                e = Node("Method", line, obj=e, name=name, args=self.args())
            elif self.at("(", "{") or self.t[self.i][0] == "str":
                e = Node("Call", line, fn=e, args=self.args())
            else:
                return e

    def args(self):
        k, v, line = self.t[self.i]
        if k == "str":
            self.i += 1
            return [Node("Str", line, value=v)]
        if self.at("{"):
            return [self.table()]
        self.need("(")
        out = [] if self.at(")") else self.exprs()
        self.need(")", line, "(")
        return out

    def simple(self):
        k, v, line = self.t[self.i]
        if k in ("num", "str"):
            self.i += 1
            return Node("Num" if k == "num" else "Str", line, value=v)
        for text, kind in (("nil", "Nil"), ("true", "True"), ("false", "False"), ("...", "Vararg")):
            if self.take(text):
                return Node(kind, line)
        if self.at("{"):
            return self.table()
        if self.take("function"):
            return self.function(line)
        return self.suffixed()

    def expr(self, limit=0):
        self.deeper()
        line = self.line
        op = self.take("not", "-", "~", "#")
        e = Node("Un", line, op=op, a=self.expr(_UNARY)) if op else self.simple()
        while self.t[self.i][0] in ("op", "kw") and _LEFT.get(self.t[self.i][1], 0) > limit:
            line, op = self.line, self.t[self.i][1]
            self.i += 1
            e = Node("Bin", line, op=op, a=e, b=self.expr(_RIGHT[op]))
        self.depth -= 1
        return e


def parse(src, globals_=None):
    """The script's statements. globals_: {name: Var}, filled with every global it names (one table for several scripts makes
    their globals the same variables). Raises LuaError."""
    return _Parser(src, {} if globals_ is None else globals_).chunk()


def children(node):
    """The nodes directly in a node, in source order."""
    tick()
    k = node.kind
    if k == "Index":
        return [node.obj, node.key]
    if k == "Call":
        return [node.fn] + node.args
    if k == "Method":
        return [node.obj] + node.args
    if k == "Table":
        return [x for item in node.items for x in item if x is not None]
    if k == "Bin":
        return [node.a, node.b]
    if k in ("Un", "Paren"):
        return [node.a]
    if k in ("Func", "Do"):
        return node.body
    if k == "Local":
        return node.values
    if k == "Assign":
        return node.targets + node.values
    if k == "While":
        return [node.cond] + node.body
    if k == "Repeat":
        return node.body + [node.cond]
    if k == "If":
        return [x for cond, body in node.arms for x in ([cond] if cond is not None else []) + body]
    if k in ("ForNum", "ForIn"):
        return node.values + node.body
    if k == "Return":
        return node.values
    if k == "CallStat":
        return [node.call]
    return []


def walk(nodes):
    """Every node of the statements, each before what is in it (no recursion: a long chain is no problem)."""
    stack = list(reversed(nodes))
    while stack:
        n = stack.pop()
        yield n
        stack += reversed(children(n))
