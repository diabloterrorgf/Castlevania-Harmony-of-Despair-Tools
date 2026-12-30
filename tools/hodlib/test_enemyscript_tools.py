"""Offline suite of a script enemy's tools as the pages and the command line use them: enemymaker.py's ops ai_script (check and
preview) and ai_convert, `hodtools enemy-script`, the 85 presets kept in Lua, animation names.

    py -3 tools/hodlib/test_enemyscript_tools.py
"""
import contextlib
import io
import json
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)

from editor import enemymaker as M   # noqa: E402
from hodlib import aioriginals, enemyai, enemychecks, enemylua as C, enemyrun as R, luaenemy, soundnames   # noqa: E402
from hodlib.scratch import m3   # noqa: E402

FAILS = []


def check(ok, what, more=""):
    print(("ok   " if ok else "FAIL ") + what + ("" if ok or more == "" else "\n     " + str(more)[:900]))
    if not ok:
        FAILS.append(what)


def tool(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = enemychecks.main(list(args))
    return code, out.getvalue(), err.getvalue()


def main():
    # names
    check(C.anim_names(["Stand", "", "stand", "2 Hop!", None, "a b"]) == ["stand", "animation_1", "stand_2", "a_2_hop", "animation_4", "a_b"], "animation names")
    with open(C.ANIMS_FILE, encoding="utf-8") as f:
        names = json.load(f)
    bases = {json.load(open(p, encoding="utf-8"))["base"] for p in aioriginals.files()}
    bad = [b for b, a in names.items() if b not in bases or len(set(a.values())) != len(a) or not all(re.match(r"[a-z][a-z0-9_]*\Z", v) and k.isdigit() for k, v in a.items())
           or any(re.match(r"animation_\d+\Z", v) for v in a.values())]
    check(len(names) >= 60 and not bad, "ai_animations.json: known enemies, good names, each once (%d enemies, %d names)" % (len(names), sum(map(len, names.values()))), bad)

    # the presets in Lua
    check(C.write_originals(only_check=True) == [], "ai_originals/lua is up to date (python -m hodlib.enemylua --originals)", C.write_originals(True)[:5])
    d = aioriginals.for_base("DLL_FCskl")
    check(d["found"] and d["lua"].count("enemy.states.") >= 5 and d["script"].startswith("#"), "a preset has both texts")
    for p in aioriginals.files():
        with open(p, encoding="utf-8") as f:
            b = json.load(f)["base"]
        kind = luaenemy.Kind(b, C.base_anims(b), [], [], soundnames.known(), [n for n, _ in C.base_settings(b)])
        # (without the base's own rules: some of these AIs show what only runs beside the enemy's own; test_enemychecks.py)
        bad = [q for q in enemychecks.check(aioriginals.for_base(b)["lua"], kind) if q.level == "error" or "never set" in q.text]
        if bad:
            check(False, "%s: no error in its Lua" % b, bad)

    # the pages' two ops
    c = M.ai_convert({"id": "snort", "ai": {"mode": "replace", "level": "script", "script": m3.SCRIPT}})
    check("hod.enemy(\"snort\")" in c.get("lua", "") and c["notes"] == [], "ai_convert: a script", c)
    k, v = next((k, v) for k, v in enemyai.PRESETS.items() if v[1]["level"] == "rules")
    check("enemy.states." in M.ai_convert({"ai": v[1]}).get("lua", ""), "ai_convert: a rule list (%s)" % k)
    r = M.ai_convert({"ai": {"level": "script", "script": "state a:\n    jmp 5"}})
    check(r["line"] == 2 and "jmp" in r["error_text"] and r["script"], "ai_convert: a draft keeps its text, with the line", r)
    check("damaged" in M.ai_convert({"ai": {"level": "rules", "rules": {"rules": 5}}}).get("error_text", ""), "ai_convert: a damaged one")
    for req in ({"lua": 5, "limits": 3}, {"lua": "", "own": {"own": {"anims": [5, None], "shots": 3}}, "base": "own"}, {"lua": "x", "anims": [{}]}):
        check(M.ai_script(dict(req, scenario="flat"))["problems"] and "error_text" in M.ai_convert(dict(req, ai={"level": "script", "script": 7})),
              "a damaged request: %s" % req)
    own = {"own": {"anims": [{"name": "Stand"}, {"name": "Run fast"}], "shots": [{"name": "mud"}]}}
    lua = 'local e = hod.enemy("x")\nfunction e.states.s(me)\n  me:play("run_fast")\n  me:shoot("mud")\n  me:wait(1)\nend'
    r = M.ai_script({"id": "x", "lua": lua, "base": "own", "own": own})
    check(r["problems"] == [] and r["trace"] == [], "ai_script: an enemy's own animations and shots by their names", r)
    r = M.ai_script({"id": "x", "lua": lua.replace("run_fast", "run").replace("me:wait", "me:wiat"), "base": "own", "own": own, "scenario": "flat"})
    check([(p["line"], p["level"]) for p in r["problems"]] == [(3, "error"), (4, "warning"), (5, "error")] and "me:wait" in r["problems"][2]["text"] and not r["trace"],
          "ai_script: mistakes with their lines, no preview", r["problems"])
    check(M.ai_script({"lua": "x" * (M.MAX_LUA + 1)})["problems"][0]["level"] == "error", "ai_script: too long")
    try:
        R.exe()
    except R.RunError as e:
        print("skip the preview: %s" % e)
    else:
        r = M.ai_script({"id": "x", "lua": 'local e = hod.enemy("x")\nfunction e.states.go(me)\n  me:walk_toward("player", 60)\n  if me:every(1) then me:shoot("bone") end\nend',
                         "base": "DLL_FCskl", "scenario": "flat", "seconds": 3})
        xs = [t[1] for t in r["trace"]]
        check(r["problems"] == [] and r["stopped"] is None and r["room"] and abs(xs[-1] - xs[0]) > 50 and r["trace"][0][3] == "go" and
              sum(e[0] == "shoot" for t in r["trace"] for e in t[4]) == 3 and 0 < r["steps"] < 500, "ai_script: the preview in a room", {k: v for k, v in r.items() if k != "trace"})
        r = M.ai_script({"id": "x", "lua": 'local e = hod.enemy("x")\nfunction e.states.go(me) local t = nil me:wait(0.5) t.x = 1 end', "base": "DLL_FCskl", "scenario": "flat"})
        check(0.45 < r["stopped"] < 0.55 and any("x:2: attempt to index a nil value" in ln for ln in r["log"]), "ai_script: a mistake only the run finds, with its line", r.get("log"))

    # without the runner: what the game runs of it today
    keep, R.exe = R.exe, lambda *a, **k: (_ for _ in ()).throw(R.RunError("none here"))
    try:
        req = {"lua": 'local e = hod.enemy("x")\nfunction e.states.go(me)\n  me:walk_toward("player", 60)\nend', "base": "DLL_FCskl", "scenario": "flat", "seconds": 2}
        r = M.ai_script(req)
        check(r["game"] == {"ok": True} and r["trace"] and r["trace"][0][3] == "go" and "no_preview" not in r, "no runner: the preview of the old way", r.get("no_preview"))
        r = M.ai_script(dict(req, lua=req["lua"].replace("60)", '60) me:say("a" .. 1)')))
        check(not r["trace"] and r["no_preview"] == "none here" and r["game"]["line"] == 3, "no runner, and the game can't run it: said", r["game"])
    finally:
        R.exe = keep
    r = M.ai_read({"lua": M.ai_convert({"ai": v[1]})["lua"], "to": "rules"})
    check("rules" in r and "note" in M.ai_read({"lua": "x", "to": "graph"}), "ai_read: a page's own script comes back, another is named", r)

    # the command line
    with tempfile.TemporaryDirectory() as tmp:
        def put(name, text):
            p = os.path.join(tmp, name)
            with open(p, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            return p
        old = put("old.txt", m3.SCRIPT)
        code, out, _ = tool("convert", old, "--id", "snort")
        check(code == 0 and out == C.convert(m3.SCRIPT, "snort").lua, "hodtools enemy-script convert")
        new = put("new.lua", out)
        code, out, _ = tool("check", new)
        check(code == 0 and "nothing wrong" in out, "hodtools enemy-script check", out)
        code, out, _ = tool("check", put("bad.lua", 'local e = hod.enemy("a")\nfunction e.states.s(me) me:trun() end'))
        check(code == 1 and "bad.lua:2: error: there is no me:trun; did you mean me:turn?" in out, "hodtools enemy-script check: a mistake", out)
        check(tool("convert", put("draft.txt", "state a:\n    jmp"))[0] == 1 and tool()[0] == 2 and tool("check", os.path.join(tmp, "none"))[0] == 2, "hodtools enemy-script: a draft, no file, no words")
        if R.available():
            code, out, _ = tool("run", new, "--seconds", "2")
            check(code == 0 and "the most work in one frame" in out, "hodtools enemy-script run", out[-300:])
    print("%d failed" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
