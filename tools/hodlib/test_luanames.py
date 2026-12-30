"""Offline tests of the static hod.* name check (luanames.py): python -I tools/hodlib/test_luanames.py"""
import glob
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import luanames  # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def w(src):
    return luanames.check_script("main", src)


def main():
    n = luanames.names()
    check(n.get("log") == "function" and n.get("debug") == "table" and n.get("debug.dump") == "function",
          "hod_names.json has the engine's names")
    check(w("hod.log('info', 'x')\nhod.debug.dump({})\nlocal e = hod.elements") == [], "known names: no warning")
    r = w("hod.lgo('info', 'x')")
    check(len(r) == 1 and r[0].startswith("main:1: hod.lgo is not") and "(log?)" in r[0], "a typo, with a suggestion")
    r = w("\n\nhod.debug.dupm(x)")
    check(len(r) == 1 and r[0].startswith("main:3: hod.debug.dupm") and "(dump?)" in r[0], "a typo in a sub-table")
    check(w("-- hod.nope()\n--[[ hod.nope2 ]]\n--[==[\nhod.nope3 ]==]\nlocal s = 'hod.nope4' .. \"hod.nope5\" .. [[hod.nope6]]")
          == [], "comments and strings are skipped")
    r = w("--[[ a\nb ]]\nlocal s = [==[\nx\n]==]\nhod.zzz()")
    check(r and r[0].startswith("main:6:"), "line numbers count through long comments and strings")
    check(w("x.hod.nope()\nt:hod.nope()") == [], "a field named hod of something else")
    check(w("hod.mine = function() end\nhod.mine()") == [], "a name the script assigns is its own")
    check(w("hod.on('tick', function() end)\nlocal hod = {}\nhod.anything()") == [], "a local hod: not checked after")
    check(w("local function f(a, hod) return hod.whatever end") == [], "a parameter named hod")
    check(w("hod.store:get('k')") == [] and len(w("hod.store:gte('k')")) == 1, "method-style sub-names")
    check(w("local s = 'it''s'") == [], "odd strings never raise")
    check(w("x = 1\nélan = 2\nhod.log('x')") == [], "a non-ASCII letter outside a string never raises")
    check(w("local s = \"unclosed") == [], "an unclosed string ends the tokens")
    check(w("local s = 'a\\z\n   b'\nhod.qq()")[0].startswith("main:3:"), "\\z skips new lines (counted)")
    check([x[:8] for x in w("-- a\rhod.zzz()\r\n--[[ b\r]]\n\rhod.zzy()")] == ["main:2: ", "main:5: "], "a line ends at CR, CR LF and LF CR too, as in Lua")
    r = luanames.check([("s%d" % i, b"hod.zz()") for i in range(60)])
    check(len(r) == luanames.MAX_WARNINGS + 1 and r[-1].startswith("..."), "at most 50 warnings, then ...")
    root = os.path.dirname(os.path.dirname(HERE))
    bad = []
    for f in glob.glob(os.path.join(root, "tools", "modloader", "builtin", "**", "*.lua"), recursive=True) + \
            glob.glob(os.path.join(root, "examples", "**", "*.lua"), recursive=True):
        bad += luanames.check_script(os.path.relpath(f, root), open(f, "rb").read())
    check(not bad, "the built-in mods' and examples' scripts: no warning%s" % ("" if not bad else ": " + "; ".join(bad[:3])))
    print("%d failed" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
