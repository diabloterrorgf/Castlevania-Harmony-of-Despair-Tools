"""Offline suite for luaast.py, the Lua parser of the checks: names and scopes, what each text means, and that it reads a script
exactly when the engine's own Lua does (hodluac.exe, luacheck.py), over the repository's scripts and many broken copies.

    py -3 tools/hodlib/test_luaast.py [seed]
"""
import glob
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)

from hodlib import luaast as A, luacheck   # noqa: E402

FAILS = []
# What only the compiler refuses: luaast doesn't look for it
COMPILER = ("goto", "label", "outside a loop", "outside a vararg function", "attempt to assign to const", "too many", "multiple to-be-closed",
            "C levels", "overflow", "limit", "<close>", "jumps into", "UTF-8 value too large", "string literal", "too long")


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + str(what))
    if not ok:
        FAILS.append(what)


def names(src):
    """Each name of the script in order, as "x#n": the n-th variable of that name, "x" for a global."""
    seen, out = {}, []
    for n in A.walk(A.parse(src)):
        if n.kind == "Name":
            v = n.var
            if not v.is_global:
                seen.setdefault(v.name, {}).setdefault(v, len(seen.get(v.name, {})) + 1)
            out.append(v.name if v.is_global else "%s#%d" % (v.name, seen[v.name][v]))
    return out


def test_scopes():
    print("-- scopes")
    for what, src, want in (
            ("a local is seen after its line", "local x = x; f(x)", ["x", "f", "x#1"]),
            ("a local function sees itself", "local function f() f() end", ["f#1"]),
            ("a local with a function value doesn't", "local f = function() f() end", ["f"]),
            ("a block ends", "do local x = 1; f(x) end f(x)", ["f", "x#1", "f", "x"]),
            ("until sees the block", "repeat local x = 1 until x; f(x)", ["x#1", "f", "x"]),
            ("a loop's names", "for i = i, 2 do f(i) end for i, v in i do f(v) end", ["i", "f", "i#1", "i", "f", "v#1"]),
            ("parameters and self", "function a:b(x) f(self, x) end f(self)", ["a", "f", "self#1", "x#1", "f", "self"]),
            ("two in one scope", "local x = 1; f(x); local x = 2; f(x)", ["f", "x#1", "f", "x#2"])):
        got = names(src)
        check(got == want, "%s: %s" % (what, got))


def test_values():
    print("-- what a text is")
    for src, want in ((r'"a\65\x42\u{43}\z   ' + '\n\t' + r'd\n"', "aABCd\n"), ("[[\nx\r\ny]]", "x\ny"), ("[==[]]]==]", "]]"),
                      ("'\\\r\nx'", "\nx"), (r"'\'\"\\'", "'\"\\")):
        got = A.parse("return " + src)[0].values[0].value
        check(got == want, "%r is %r" % (src, got))
    t = A.parse("return a or b and c == d .. e .. f + g * -h ^ i ^ j")[0].values[0]

    def show(n):
        if n.kind == "Bin":
            return "(%s%s%s)" % (show(n.a), n.op, show(n.b))
        return "%s%s" % (n.op, show(n.a)) if n.kind == "Un" else n.var.name

    check(show(t) == "(aor(band(c==(d..(e..(f+(g*-(h^(i^j)))))))))", "which sign binds first: %s" % show(t))


def reads(src):
    try:
        A.parse(src)
        return None
    except A.LuaError as e:
        return str(e)


def test_engine(seed):
    print("-- against the engine's own Lua")
    rng, base = random.Random(seed), []
    for pat in ("charhost/moves/**/*.lua", "hodlib/templates/**/*.lua", "modloader/builtin/**/*.lua", "hodproxy/behaviour/proof/**/*.lua"):
        for f in sorted(glob.glob(os.path.join(TOOLS, *pat.split("/")), recursive=True)):
            with open(f, encoding="utf-8", newline="") as fh:
                base.append((os.path.relpath(f, TOOLS), fh.read()))
    bad = [(f, reads(s)) for f, s in base if reads(s)]
    check(len(base) > 20 and not bad, "all %d scripts of the tools are read (%s)" % (len(base), bad[:3]))
    if not luacheck.available():
        print("-- no hodluac.exe here: not compared")
        return
    bits = list("()[]{}=.,;:<>~+-*/%^#&|\"'\\\n\r 0x") + ["--", "--[[", "]]", "[=[", "end", " then ", " do ", "..", "0x1p", "1e", "\\z", "\\x4", "::a::",
                                                        "function", " local ", "return", " not ", "nil", "<const>", "\u00e9", "\0", "3..2"]
    cases = []
    for _ in range(1200):
        _f, s = rng.choice(base)
        a = rng.randrange(len(s))
        s = s[:a + 1500] if rng.random() < 0.5 else s[a:a + 600]
        for _n in range(rng.randint(0, 2)):
            i = rng.randrange(len(s) + 1)
            s = s[:i] + rng.choice(bits) + s[i + rng.randint(0, 3):]
        cases.append(s)
    cases += [x.format(b) for b in bits for x in ("local a = {} 1", "f({})", "x = 'a{}b'", "a{}b = 1", "x = 5{}", "{}")]
    says = {}
    for at in range(0, len(cases), 200):
        for m in luacheck.check([("c%d" % i, cases[i].encode()) for i in range(at, min(at + 200, len(cases)))]):
            says.setdefault(m.split(":")[0], m)
    wrong, good = [], 0
    for i, s in enumerate(cases):
        theirs, ours = says.get("c%d" % i), reads(s)
        good += theirs is None
        if bool(theirs) != bool(ours) and not (theirs and any(x in theirs for x in COMPILER)):
            wrong.append((theirs, ours, s[-80:]))
    check(not wrong and good > 100, "%d broken scripts, %d of them still Lua: the same answer (%d differ: %s)" % (len(cases), good, len(wrong), wrong[:4]))


def main():
    test_scopes()
    test_values()
    test_engine(int(sys.argv[1]) if len(sys.argv) > 1 else 1)
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
