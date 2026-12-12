"""Offline tests of the hod.* autocomplete generator (luals_gen.py): python -I tools/hodlib/test_luals_gen.py

The spec's API index parses; every call the engine has (hod_names.json) is in the generated annotations; the index and
the engine and the spec's prose agree; the committed output is what the spec makes now; a changed spec changes the
output (the generator is the only author); a malformed index line is refused with its text; the annotations are valid
enough for a Lua parser (hodluac) once the --- comments are Lua comments; and, when LuaLS is on this PC, a script with
wrong argument counts is flagged and a correct one is not (no install is done: it is looked for in PATH, the VS Code
and Cursor extension folders)."""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import luals_gen as G  # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def find_luals():
    exe = shutil.which("lua-language-server")
    if exe:
        return exe
    home = os.path.expanduser("~")
    for base in (".vscode", ".cursor", ".vscode-insiders"):
        hits = glob.glob(os.path.join(home, base, "extensions", "sumneko.lua-*", "server", "bin", "lua-language-server*"))
        hits = [h for h in hits if os.path.isfile(h) and not h.endswith((".dll", ".pdb"))]
        if hits:
            return hits[0]
    return None


def main():
    text, idx, lua, ij = G.build()
    names = G.engine_names()
    check(len(idx["fns"]) > 100 and idx["events"] and idx["classes"], "the index parses: %d calls, %d events, %d classes" %
          (len(idx["fns"]), len(idx["events"]), len(idx["classes"])))
    probs = G.problems(text, idx)
    check(not probs, "the index, the engine's names and the spec's prose agree" + ("" if not probs else ": " + "; ".join(probs[:5])))
    # every engine call and constant is in the output
    missing = []
    for k, t in names.items():
        if t == "function":
            if not re.search(r"^function hod\.%s\(" % re.escape(k), lua, re.M):
                missing.append(k)
        elif t == "number":
            if not re.search("^" + re.escape(G._lua_path("hod." + k)) + " = ", lua, re.M):
                missing.append(k)
    check(not missing, "every engine call and constant is in hod_api.lua" + ("" if not missing else ": " + ", ".join(missing[:8])))
    # every `hod.name(` the spec spells out (outside skips) is in the output
    spec_calls = set(re.findall(r"\bhod\.([a-z_]+(?:\.[a-z_]+)?)\(", text[:text.find("\n" + G.SECTION)]))
    skipped = {s["name"] for s in idx["skips"]}
    gone = [c for c in sorted(spec_calls) if "hod." + c not in skipped and
            not re.search(r"^function hod\.%s\(" % re.escape(c), lua, re.M) and
            not re.search(r"^hod\.%s = " % re.escape(c), lua, re.M) and
            not any(i["name"].startswith("hod." + c + ".") for i in idx["fns"] + idx["consts"])]
    check(not gone, "every hod.name( the spec's text spells out is in the output or skipped" + ("" if not gone else ": " + ", ".join(gone[:8])))
    # events
    for ev in ("frame", "stage_start", "hurt", "cast", "think"):
        check(any(e["name"] == ev for e in idx["events"]), "event %s is in the index" % ev)
    check(lua.count("---@overload fun(event:") >= len(idx["events"]) - 2, "hod.on has an overload per event")
    # every type name the output uses is defined (an unknown name makes LuaLS drop the whole annotation's checking)
    defined = {c["name"] for c in idx["classes"]} | {a["name"] for a in idx["aliases"]} | {"Handle", "HodEvent", "hod"}
    builtin = {"Handle", "Player", "Enemy"}
    used = set()
    for ln in lua.split("\n"):
        if ln.startswith("---@") and not ln.startswith(("---@alias", "---@class")):
            body = re.sub(r'"[^"]*"', "", ln.split(" ", 1)[1] if " " in ln else "")
            used |= set(re.findall(r"(?<![\w.])([A-Z][A-Za-z0-9_]*)\b", body.split("  ")[0]))
    # (a doc sentence after a @field's type can hold capitals: only look at the type's own words)
    undefined = sorted(u for u in used if u not in defined and u not in {"A", "I"})
    hard = [u for u in undefined if u in ("HodOnOpts",) or u.endswith(("Opts", "Def"))]
    check(not hard, "every Opts/Def type the output names is defined" + ("" if not hard else ": " + ", ".join(hard)))
    check("opts?: OnOpts" in lua and "HodOnOpts" not in lua, "hod.on overloads name the OnOpts class")
    check(not re.search(r"fn: fun\([^)]*\): [^,)]+, opts", lua), "an overload's handler with a return type is in parentheses")
    check(re.search(r"^function on_unload\(\) end", lua, re.M) and re.search(r"^function on_reload\(old_state\) end", lua, re.M),
          "the script-defined hot-reload hooks on_unload and on_reload are declared")
    # the committed files are current
    for path, want in ((G.OUT_LUA, lua), (G.OUT_INDEX, ij)):
        have = open(path, encoding="utf-8", newline="").read() if os.path.exists(path) else None
        check(have == want, "%s is what the spec makes now (run luals_gen.py if not)" % os.path.relpath(path, G.ROOT))
    check(G.build()[2] == lua, "the generator is deterministic")
    # a spec change changes the output (single source of truth), including a new call and a changed argument
    t2 = text.replace("\n```hodapi", "\n```hodapi\nfn hod.zz_new_call(a: number, b?: string) -> boolean  -- A call added to the index.", 1)
    i2 = G.parse(t2)
    l2 = G.render(i2, "v9.9")
    check("function hod.zz_new_call(a, b) end" in l2 and "---@param b? string" in l2 and "---@return boolean" in l2
          and "A call added to the index." in l2 and "function hod.zz_new_call" not in lua,
          "a call added to the spec's index appears in the output with its types and doc")
    check(any("zz_new_call" in p for p in G.problems(t2, i2)), "a call the engine lacks is reported")
    # malformed lines
    for bad in ("fn hod.x(a number)", "class", "bogus line", ".field x: number", "fn hod.x(a: number) -> "):
        t3 = text.replace("\n```hodapi", "\n```hodapi\n" + bad, 1)
        try:
            G.parse(t3)
            check(False, "malformed index line %r is refused" % bad)
        except G.IndexError_ as e:
            check(bad.split()[0] in str(e), "malformed index line %r is refused, naming it" % bad)
    try:
        G.parse(text.replace("\n```hodapi", "\n```hodapi\nfn hod.heal(a: number)\nfn hod.heal(a: number)", 1))
        check(False, "a call listed twice is refused")
    except G.IndexError_:
        check(True, "a call listed twice is refused")
    # syntax: with the --- comments they already are, the file is valid Lua
    from hodlib import luacheck
    if luacheck.available():
        check(luacheck.check([("hod_api", lua.encode("utf-8"))]) == [], "hod_api.lua is valid Lua (the engine's own parser)")
    # LuaLS, if it is already on this PC
    exe = find_luals()
    if not exe:
        print("note: LuaLS (lua-language-server) is not on this PC: the wrong-argument-count check was not run "
              "(VS Code's sumneko.lua extension carries it)")
    else:
        run_luals(exe)
    print("%d failed" % len(FAILS))
    return 1 if FAILS else 0


def run_luals(exe):
    tmp = tempfile.mkdtemp(prefix="luals_")
    try:
        os.makedirs(os.path.join(tmp, "luals"))
        shutil.copy2(G.OUT_LUA, os.path.join(tmp, "luals", "hod_api.lua"))
        shutil.copy2(os.path.join(os.path.dirname(G.OUT_LUA), "..", "templates", "_common", "luarc.json"),
                     os.path.join(tmp, ".luarc.json"))
        open(os.path.join(tmp, "good.lua"), "w").write("hod.heal(hod.players()[1], 5)\nhod.on('stage_start', function() end)\n")
        open(os.path.join(tmp, "bad.lua"), "w").write("hod.heal(1)\nhod.heal(1, 2, 3)\nhod.nope()\n")
        out = os.path.join(tmp, "out.json")
        subprocess.run([exe, "--check", tmp, "--checklevel=Information", "--logpath", os.path.join(tmp, "log"),
                        "--metapath", os.path.join(tmp, "meta"), "--check_out_path", out], capture_output=True, timeout=180)
        res = json.load(open(out, encoding="utf-8")) if os.path.exists(out) else {}
        by = {os.path.basename(re.sub(r"^file:///", "", k)): v for k, v in res.items()}
        bad = by.get("bad.lua", [])
        codes = {d.get("code") for d in bad}
        check("missing-parameter" in codes and "redundant-parameter" in codes and "undefined-field" in codes,
              "LuaLS flags wrong argument counts and an unknown call (%s)" % sorted(codes))
        check(not by.get("good.lua"), "LuaLS leaves a correct script alone")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
