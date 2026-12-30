"""Offline suite for enemychecks.py: the rules about bases and shots say the same of an old script and of its Lua, for all 85
presets and both modes; each rule once by hand; the texts have no words of the old language left.

    py -3 tools/hodlib/test_enemychecks.py
"""
import collections
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from hodlib import aioriginals, customenemies, enemyai, enemychecks as K, enemylua, luaenemy   # noqa: E402

FAILS = []
OLD_WORDS = re.compile(r"attack own|own state [\dN]|`own state|walls off|gravity off|move (stop|hover|home|toward|fly|path)|`anim`|attack N|wall_ahead:|HoD proxy|every 0\b(?!\.)")


def check(ok, what, more=""):
    if not ok:
        FAILS.append(what)
    if not ok or not what.startswith("."):
        print(("ok   " if ok else "FAIL ") + what + ("" if ok or not more else "\n     " + str(more)[:900]))


def old_says(src, base, mode):
    """The old rules on the old text: how often each kind of text, in the new words, without what names its numbers."""
    meta = enemyai.compile_script(src, base=base)[1]
    out = enemyai.attack_own_errors(meta["attack_own"], base, mode) + enemyai.path_errors(meta["path"], base) + enemyai.form_errors(meta["form"], base)
    out += enemyai.hitbox_errors(meta["hitbox"], base) + enemyai.own_state_errors(meta["own_state"], base, mode) + enemyai.turn_warnings(src, base)
    out += enemyai.basegame_warnings(src, base, mode) if base in customenemies.BASE_GAME else []
    jumps = [w for w in enemyai.move_warnings(src, base, None, mode) if ": jump" in w]
    fast = [w for w in enemyai.move_warnings(src, base, None, mode) if ": move" in w]
    return (collections.Counter(K.in_words(re.sub(r"^line \d+: ", "", w)) for w in out + jumps), len(fast), len(enemyai.shot_warnings(src)))


def hostile():
    """{what: script}: small files a stranger may send that are a lot of work for a check that does not look at the time."""
    top, one = 'local e = hod.enemy("x")\n', "function e.states.s(me)\n%s\nend\n"
    return {
        "11,000 values set, 11,000 others read": top + one % ("me.aaa%d=1 " * 11000 % tuple(range(11000)) + "local x " + "x=me.baa%d " * 11000 % tuple(range(11000))),
        "6,000 helpers in a chain": top + "local h0 = function(a) end\n" + "".join("local function h%d(a) h%d(a) end\n" % (i, i - 1) for i in range(1, 6000)) + one % "h5999(me)",
        "22,000 names in one line, 1,000 times": top + "local function f() local a%s = function() end%s end\n" % (",a" * 22000, ",a" * 22000) + one % ("f() " * 1000),
        "150,000 empty lines before else": top + one % ("if me:hp() > 1 then me:turn()" + "\n" * 150000 + "else me:turn() end"),
        "math.min of 20,000": top + one % ("me:jump(math.min(me:hp()%s))" % (",me:hp()" * 20000)),
        "49,000 mistakes with a name of 100,000 letters": top + "e.states.%s = {%s}\n" % ("a" * 100000, "1," * 49000),
        "50,000 names without a value before 14,000 lines": top + one % ("local a%s %s" % (",a" * 40000, "do end " * 14000)),
        "a number without end": top + one % "me:jump(0x1p9999)",
        "66,000 times the enemy in one line": top + one % "me:turn()" + "e" + ",e" * 66000 + " = 1\n",
        "10,000 locals of one name": top + one % ("local a = 1 " * 10000),
        "20,000 start values": top + "e.values = {%s}\n" % ",".join("v%d=1" % i for i in range(16000)) + one % "me:turn()",
        "100,000 start values through 900 names": "local a0=1\n" + "".join("local a%d=a%d\n" % (i, i - 1) for i in range(1, 900)) + top + "e.values={%s}\n" % ("v=a899," * 100000) + one % "me:turn()",
        "8,000 states": top + "".join("function e.states.s%d() end\n" % i for i in range(6000)),
        "15,000 shots": top + one % ("me:shoot('bone') " * 11000)}


def clock():
    """Each of them is answered in time by all that reads a script, and so is a script the time runs out for."""
    from hodlib import enemyai, enemypages, luaast
    most = luaast.SECONDS + 4   # (what Python does between two looks at the clock, and a busy PC)
    for what, src in hostile().items():
        took = []
        for name, f in (("check", lambda: K.check(src)), ("outline", lambda: enemypages.outline(src)), ("page", lambda: enemypages.read(src, "rules", "x", ["a"])),
                        ("build", lambda: enemyai.from_lua({"lua": src, "anims": ["a"]})), ("build again", lambda: enemyai.from_lua({"lua": src, "anims": ["a"]}))):
            t = time.perf_counter()
            try:
                f()
            except enemyai.ScriptError:
                pass
            took.append((name, round(time.perf_counter() - t, 1)))
        check(all(s < most for _, s in took) and took[-1][1] < 1, "in time: " + what, took)
    real, luaast.SECONDS = luaast.SECONDS, 0.0
    try:
        src = 'local e = hod.enemy("x")\nfunction e.states.s(me)\n' + "  me:turn()\n" * 3000 + "end\n"
        got = K.check(src)
        check([(p.line, p.level, p.text) for p in got] == [(0, "error", luaast.TOO_MUCH)], "out of time: one mistake, in plain words", got[:2])
        try:
            enemyai.from_lua({"lua": src, "anims": []})
            check(False, "out of time: not built")
        except enemyai.ScriptError as ex:
            check(luaast.TOO_MUCH in str(ex), "out of time: not built, said in the same words", ex)
    finally:
        luaast.SECONDS = real


def main():
    said = 0
    for p in aioriginals.files():
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        lua = enemylua.convert(d["script"], d["base"], base=d["base"]).lua
        calls = K.calls_of(lua)
        for mode in ("replace", "extend"):
            texts, fast, shots = old_says(d["script"], d["base"], mode)
            got = K.base_rules(calls, d["base"], mode)
            mine = collections.Counter(q.text for q in got if "me:shoot in" not in q.text and "480 pixels" not in q.text)
            said += sum(mine.values())
            check(mine == texts, ".%s, %s: the same rules speak" % (d["base"], mode), "old only %s\n     new only %s" % (texts - mine, mine - texts))
            check(fast == sum("480 pixels" in q.text for q in got), ".%s: the same speeds are too high" % d["base"])
            check(shots == sum("me:shoot in" in q.text for q in got), ".%s: the same shots are too many" % d["base"], (enemyai.shot_warnings(d["script"]), got))
            check(not any(OLD_WORDS.search(q.text) for q in got), ".%s: no words of the old language" % d["base"], [q.text for q in got if OLD_WORDS.search(q.text)])
    check(said > 60 and not FAILS, "85 presets, both modes: the same %d texts from the old script and from its Lua" % said)
    # every text of the old rules in the new words
    texts = [v for k, v in vars(enemyai).items() if isinstance(v, str) and k.isupper() and ("WARNING" in k or k.startswith(("ATTACK_OWN_", "OWN_STATE_", "FORM_", "HITBOX", "PATH_DLC", "BASEGAME_OWN")))
             and k not in ("SHOT_LOOP_WARNING", "SHOT_FRAME_WARNING", "MOVE_SPEED_WARNING")]
    left = [t for t in (K.in_words(re.sub(r"^line %d: ", "", t).replace("%d", "3")) for t in texts + list(enemyai.BASE_GAME_OWN_AIR_STUCK.values()) + list(enemyai.BASEGAME_FEET_ONLY_LOST.values())) if OLD_WORDS.search(t)]
    check(len(texts) > 15 and not left, "the old rules' texts in a script's words", left)

    head = 'local it = hod.enemy("snort")\n'
    kind = luaenemy.Kind(id="snort", anims=["stand", "run"])

    def says(body, want, base=None, mode="replace", gravity=None):
        got = [(p.line, p.level, p.text) for p in K.check(head + "it.states.s = function(me)\n" + body + "\nend", kind, base, mode, gravity)]
        ok = len(got) == len(want) and all(g[:2] == w[:2] and w[2] in g[2] for g, w in zip(got, want))
        check(ok, ".by hand: " + body.replace("\n", " / "), got)
    says("me:shoot('bone')", [(3, "warning", "me:shoot in every frame")])
    says("if me:every(1) then me:shoot('bone') end", [])
    says("if me:every(0) then me:shoot('bone') end", [(3, "warning", "me:shoot in every frame")])
    says("me:shoot_later('mud', 1)", [(3, "warning", "me:shoot in every frame")])
    says("me:shoot('bone')\nme:wait(1)", [])
    says("if me:hp() < 5 then\n  me:shoot('bone')\n  me:wait(1)\nend", [])
    says("while me:hp() < 5 do me:shoot('bone') end", [(3, "warning", "in a loop without a me:wait")])
    says("while me:hp() < 5 do me:shoot('bone') me:wait(0.1) end", [])
    says("for i = 1, 3 do me:shoot('bone', {angle = i * 10}) end\nme:wait(1)", [])
    says("me:walk_forward(600)", [(3, "warning", "me:walk_forward with 600: the game moves an enemy at most 480")])
    says("me:walk_forward(8 * 60)", [])
    says("me:jump(2000)", [(3, "warning", "me:jump(2000): the engines jump at most 1700 px high")])
    says("me:own_attack(1)", [(3, "error", "me:own_attack: only enemies made from base-game enemies")], "DLL_FCskl")
    says("me:own_attack(1e999) me:own_state(1e999)", [], "zombi")
    says("me:own_state(99)", [(3, "error", "me:own_state(99): R. The Count's own states")], "DLL_FcDracula")
    says("me:own_state(3)", [(3, "error", "me:own_state: only copies of")], "DLL_FCskl")
    from hodlib import enemypaths
    known = enemypaths.known   # (what the game moves: not this PC's own game's)
    enemypaths.known = lambda exe=None: (enemypaths.OLD, False)
    says("me:follow_path()", [(3, "error", "me:follow_path: in this game only enemies made from base-game")], "DLL_FCskl")
    enemypaths.known = lambda exe=None: (frozenset(enemypaths.CLASSES), True)
    says("me:follow_path()", [], "DLL_FCskl")
    says("me:follow_path()", [(3, "error", "me:follow_path: this enemy is made from a boss")], "DLL_PsBeel")
    enemypaths.known = known
    says("me:form(2)", [(3, "error", "me:form: only R. The Count's copies")], "DLL_FCskl")
    says("me:attack_box(1, 2, 3, 4)", [(3, "error", "me:attack_box: only enemies made from DLC")], "zombi")
    says("me:jmp(5)", [(3, "error", "there is no me:jmp; did you mean me:jump?")])
    says("me:play('rn')", [(3, "error", 'did you mean "run"?')])
    says("x = = 1", [(3, "error", "")])
    says("me:jump(0x10)", [])
    check([c.name for c in K.calls_of(enemylua.convert("state s:\n    anim dx(player)", "x").lua)] == ["play", "dx"] or
          [c.name for c in K.calls_of(enemylua.convert("state s:\n    anim dx(player)", "x").lua)] == ["dx", "play"], "the converter's helper for numbers is seen")
    check(K.check("", kind)[0].text.startswith("the script has no enemy"), "an empty script")
    check([c for c in K.calls_of(head + "local function go(e) e:walk_forward(30) end\nfunction it.states.s(me) go(me) end")] == [K.Call(2, "walk_forward", [30.0], "")],
          "what a helper does counts")
    clock()
    print("%d failed" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
