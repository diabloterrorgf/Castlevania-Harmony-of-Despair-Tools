"""Offline suite of enemypages.py (Rules, State machine and Timeline in Lua, and back), the "lua" AI kind (enemyai.py), the
editor's words and examples (scriptwords.py) and the old way for a script changed by hand.

    py -3 tools/hodlib/test_enemypages.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from hodlib import enemyai, enemyback, enemychecks, enemylua, enemypages as P, enemytimeline, luaenemy, scriptwords, soundnames   # noqa: E402

FAILS = []


def check(ok, what, more=""):
    print(("ok   " if ok else "FAIL ") + what + ("" if ok or more == "" else "\n     " + str(more)[:1500]))
    if not ok:
        FAILS.append(what)


TL = {"phases": [
    {"name": "calm", "lanes": [
        {"name": "stalk", "blocks": [
            {"kind": "move", "mode": "toward", "speed": 1.2, "until": {"what": "player_distance", "op": "<", "value": 120}, "max": 4, "label": "come closer"},
            {"kind": "goto_if", "when": {"what": "player_distance", "op": "<", "value": 120}, "lane": "slash"}], "end": {"to": "loop"}},
        {"name": "slash", "blocks": [{"kind": "windup", "anim": 2, "seconds": 0.4, "face": True},
                                     {"kind": "attack", "anim": 3, "seconds": 1, "events": [{"at": 0.2, "do": "sound", "n": 98}, {"at": 0.5, "do": "shoot", "name": "bone", "speed": 3, "angle": -20, "from": [4, -8]}]},
                                     {"kind": "cooldown", "seconds": 0.8}, {"kind": "wait", "seconds": 0.5, "to": 1.5}, {"kind": "jump", "height": 48, "land": True, "max": 3},
                                     {"kind": "say", "text": "ha"}, {"kind": "set", "what": "walls", "on": False}, {"kind": "goto_chance", "percent": 30, "lane": "rest"},
                                     {"kind": "goto_if", "when": {"what": "on_ground", "op": "==", "value": 1}, "lane": "rest"}],
         "end": {"to": "random", "choices": [{"lane": "stalk", "weight": 70}, {"lane": "slash", "weight": 30}]}},
        {"name": "rest", "blocks": [], "end": {"to": "lane", "lane": "stalk"}}]},
    {"name": "rage", "when": {"what": "hp_percent", "op": "<", "value": 50},
     "lanes": [{"name": "fury", "blocks": [{"kind": "attack", "anim": 3, "until_done": True, "max": 2}, {"kind": "effect", "n": 2, "pos": [1, 2]}, {"kind": "turn"}, {"kind": "face", "to": "away"}], "end": {"to": "loop"}}]}]}


def main():
    # there and back: what a page writes it reads, and writes the same again
    n = {"rules": 0, "graph": 0}
    for name, v in enemyai.PRESETS.items():
        ai = v[1]
        lua = P.to_lua(ai, "x")
        got = P.read(lua, ai["level"])
        ok = ai["level"] in got and P.to_lua({"level": ai["level"], ai["level"]: got[ai["level"]]}, "x") == lua
        check(ok, "%s: %s and back" % (name, ai["level"]), "%s\n%s" % (got, lua))
        n[ai["level"]] += 1
        if ok:   # (and it is the same AI: the same old script but for what no Lua says, such as a speed to hover with)
            a, b = (enemylua.convert(enemyai.to_script({"level": ai["level"], ai["level"]: d}), "x").lua for d in (ai[ai["level"]], got[ai["level"]]))
            check(a == b, "%s: the same AI" % name)
    check(n["rules"] > 5 and n["graph"] > 5, "both kinds were there", n)
    for anims in (None, ["stand", "walk", "wind_up", "slash"]):
        lua = P.to_lua({"level": "timeline", "timeline": TL}, "x", anims)
        got = P.read(lua, "timeline", anims=anims)
        check("timeline" in got and enemytimeline.canonical(got["timeline"]) == enemytimeline.canonical(TL), "a timeline and back%s" % (", by names" if anims else ""), "%s\n%s" % (got, lua))
    check('me:play("wind_up")' in lua and "-- block move: come closer" in lua and "-- phase rage when" in lua, "it reads well", lua)
    check([s["name"] for s in P.outline(lua)] == ["stalk", "slash", "rest", "fury"], "its picture", P.outline(lua))
    full = {"rules": {"setup": [{"do": "gravity", "on": False}], "rules": [
        {"when": {"what": "always"}, "every": 0, "chance": 100, "do": [{"do": "face", "to": "player"}]},
        {"when": {"what": "always"}, "every": 2, "chance": 40, "do": [{"do": "shoot", "name": "axe", "speed": 3, "angle": 20}, {"do": "wait", "value": 0.5}]},
        {"when": {"what": "wall_ahead", "op": "==", "value": 0}, "every": 0, "chance": 25, "do": [{"do": "jump", "value": 40}]},
        {"when": {"what": "players", "op": ">=", "value": 2}, "every": 1.5, "chance": 100, "do": [{"do": "move", "mode": "path", "speed": 0}, {"do": "anim", "value": 3}]}]}}
    got = P.read(P.to_lua(dict(full, level="rules"), "x"), "rules")
    check(got.get("rules") == full["rules"], "rules with everything come back as they were", got)

    # what a page can't show: named, with its line
    lua = P.to_lua(enemyai.PRESETS["bat"][1], "x")
    for to, change, line_text, why in (
            ("graph", ("return \"swoop\"", "me.angry = true\n      return \"swoop\""), "me.angry = true", "a value of its own"),
            ("graph", ("me:hover()", "me:hover()   -- it hangs there"), "it hangs there", "no place for this comment"),
            ("graph", ("me:hover()", "me:opacity(50)"), "me:opacity(50)", "no box for"),
            ("graph", ("me:hover()", "me:say('a' .. 1)"), "'a' .. 1", "worked out"),
            ("graph", ("< 160", "< 100 + 60"), "100 + 60", "worked out"),
            ("graph", ("    me:gravity(false)", "    me:gravity( false )"), "me:gravity( false )", "differently"),
            ("rules", ("me:hover()", "me:hover()"), "enemy.states.swoop", "more than one state"),
            ("timeline", ("me:hover()", "me:hover()"), None, "not made there")):
        text = lua.replace(change[0], change[1], 1)
        got = P.read(text, to)
        check("note" in got and why in got["note"] and (line_text is None or line_text in text.split("\n")[got["line"] - 1]) and "stays as it is" in got["note"],
              "%s can't show: %s" % (to, change[1].replace("\n", " / ")), got)
    ed = P.read(lua.replace("160", "150", 1), "graph")
    check(ed.get("graph", {}).get("states", [{}])[0].get("to", [{}])[0].get("when", {}).get("value") == 150, "a number changed in the script comes into the page", ed)
    for to in P.PAGES:
        check("note" in P.read("local x = = 1", to) and "note" in P.read("", to), "%s: no script" % to)

    # the "lua" kind for saves and builds
    hand = 'local e = hod.enemy("x")\ne.states.go = function(me)\n  me:walk_forward(60)\n  me:play("run")\n  me:wait(1)\nend\n'
    ai = {"mode": "replace", "level": "lua", "lua": hand, "anims": ["stand", "run"], "converted_from": "state a:\n    turn\n", "rules": {"setup": [], "rules": []}, "junk": 1}
    clean, script, blob = enemyai.check(ai)
    check(clean == {k: v for k, v in ai.items() if k != "junk"} and "anim 1" in script and "move forward 1\n" in script and blob, "an AI in Lua is checked, kept and compiled", (clean, script))
    check(enemyai.to_script(ai) == script, "to_script takes it")
    for lua, line, text in ((hand.replace("me:wait(1)", "me:say('a' .. 1)"), 5, "the game can't run this line yet"), (hand.replace("me:wait(1)", "me:own_attack(9)"), 5, ""),
                            (hand.replace("walk", "wlak"), 3, "me:wlak_forward"), ("x = = 1", 1, "")):
        try:
            enemyai.check(dict(ai, lua=lua), "zombi")
            check(False, "refused: " + lua[-40:])
        except enemyai.ScriptError as e:
            check(text in str(e) and (e.line == line or "attack" in str(e)), "refused with its line: %s" % str(e)[:80], (e.line, str(e)))
    check(enemyai.check(dict(ai, level="rules", rules=full["rules"]))[0].get("lua") == hand, "a script that is not in use is kept")
    check(enemyai.check({"mode": "original", "level": "lua", "lua": hand})[0]["lua"] == hand, "and with its base's own AI")

    # words and examples
    w = scriptwords.enemy_words()
    check(set(w["calls"]) == set(luaenemy.data()["calls"]) and all(c["text"] and c["sig"].startswith("me:") for c in w["calls"].values()), "every call has its words")
    check(all(w["hod"][n]["text"] for n in w["hod"] if n not in ("api",)), "hod.* too", [n for n in w["hod"] if not w["hod"][n]["text"]])
    lw = scriptwords.level_words()
    check(len(lw["hod"]) > 150 and "boss_defeated" in lw["events"], "a level's words")
    for x in scriptwords.examples("enemy"):
        bad = enemychecks.check(x["lua"], luaenemy.Kind(id="enemy", game_sounds=soundnames.known()))
        ok = not bad and x["name"] and x["what"].endswith(".") and 'hod.enemy("enemy")' in x["lua"]
        try:
            enemyai.compile_script(enemyback.to_old(x["lua"]).script)
        except (enemyback.NotYet, enemyai.ScriptError) as e:
            ok, bad = False, e
        check(ok, "example: %s (no word against it, and the game can run it)" % x["name"], bad)
    for x in scriptwords.examples("level"):
        check(scriptwords.check_level(x["lua"]) == [] and x["name"] and x["what"].endswith("."), "level example: %s" % x["name"], scriptwords.check_level(x["lua"]))
    got = scriptwords.check_level("-- a\nhod.onn('x', print)\n")
    check([(p.line, p.level) for p in got] == [(2, "warning")] and "did you mean hod.on?" in got[0].text, "a level script: a name spelt wrong", got)
    check([(p.line, p.level) for p in scriptwords.check_level("-- a\nhod.on('x' print)\n")] == [(2, "error")] and scriptwords.check_level(" \n") == [], "a level script: a mistake; nothing")
    print("%d failed" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
