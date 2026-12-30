"""Offline suite for luaenemy.py, the check of an enemy's Lua script: each mistake with its line and text, good scripts
without a word, and that its list of calls is the engine's own (bh_enemyscript.h).

    py -3 tools/hodlib/test_luaenemy.py
"""
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)

from hodlib import enemyai, luacheck, luaenemy as E   # noqa: E402
from hodlib.scratch import m3   # noqa: E402

FAILS = []
ENEMY = os.path.join(TOOLS, "hodproxy", "tests", "harness", "enemy")
KIND = E.Kind(id="snort", anims=["stand", "walk", "alert", "run", "bite"], sounds=["squeal"], shots=["mud"],
              game_sounds={"SE_EN_ZOMBI_COME", "VX_PROS_ATK"})
HEAD = 'local it = hod.enemy("snort")\n'


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + str(what))
    if not ok:
        FAILS.append(what)


def read(name, mode="r"):
    with open(os.path.join(ENEMY, name), mode, **({} if "b" in mode else {"encoding": "utf-8"})) as f:
        return f.read()


def says(src, line, level, text, kind=KIND):
    """The script has exactly this one problem."""
    got = E.check(src, kind)
    ok = len(got) == 1 and got[0].line == line and got[0].level == level and text in got[0].text
    check(ok, "%s: %s" % (level, text))
    if not ok:
        print("     got", got)


def state(body, more=""):
    return HEAD + "function it.states.s(me)\n" + body + "\nend\n" + more


def main():
    # the lists are the engine's
    d = E.from_engine()
    check(E.main(["--check"]) == 0, "enemy_calls.json is what the engine has")
    check(len(d["calls"]) > 60 and {"wait", "every", "walk_toward", "shoot"} <= set(d["calls"]), "the calls are read from the engine")
    with open(E.HEADER, encoding="utf-8") as f:
        table = f.read()
    rows = re.findall(r'\{"([^"]+)", (\d+), (\d+)\}', table[table.index("kNamedShots[] = {"):table.index("kNumNamedShots")])
    check({n: (int(t), int(i)) for n, t, i in rows} == {n: v[:2] for n, v in enemyai.SHOTS.items()}, "the game's shots are the old language's")
    documented = [n for _, group in E.DOCS for n, _ in group]
    check(sorted(documented) == sorted(d["calls"]), "every call has its text, once")
    ids = {n: enemyai.EXT[n][0] for n in ("follow_path",) if n in enemyai.EXT}
    ids.update({"velocity": 32, "offset": 33, "opacity": 34, "rotate": 35, "scale": 36, "teleport": 40, "harmless": 41, "heal": 42, "form": 45,
                "in_water": 5, "has_path": 9, "room_left": 11, "room_right": 12, "hard_mode": 3, "sees_player": 8, "vx": 0, "vy": 1, "frame_time": 2,
                "voice": 49, "effect": 39, "room": 6})
    check(all(enemyai.EXT[n][0] == i for n, i in ids.items()), "the old language's numbers, as this test knows them")
    for n, i in ids.items():
        row = re.search(r'^    \{"%s", .*?(?=^    \{"|^\};)' % n, table, re.M | re.S).group(0)
        check("me_ext(c, %d" % i in row, "me:%s asks the Host for %d" % (n, i))

    # the test's fixtures: compiled from the old scripts they stand for
    check(read("snort.hai", "rb") == enemyai.compile_script(m3.SCRIPT)[0], "snort.hai is Snort's old script")
    check(read("words.hai", "rb") == enemyai.compile_script(read("words.txt"))[0], "words.hai is words.txt")

    # good scripts
    check(E.check(read("snort.lua"), KIND) == [], "Snort: nothing to say")
    check(E.check(read("words.lua"), E.Kind(id="snort")) == [], "words.lua: nothing to say")
    if luacheck.available():
        check(luacheck.check([("snort", read("snort.lua").encode()), ("words", read("words.lua").encode())]) == [], "the engine's Lua reads them")
    check(E.check(HEAD + "it.states = {a = function(me) return pick(me) end, b = function(me) return 'a' end}\nit.first = 'a'") == [],
          "a next state nobody can foresee: no word about states nothing leads to")
    check(E.check(HEAD + "local function far(e) return e:distance('home') > 5 end\nlocal function pick(e) return far(e) and 'b' or 'a' end\n"
                  "it.first = 'a'\nfunction it.states.a(me) return pick(me) end\nfunction it.states.b(me) me:wait(1) return 'a' end") == [],
          "a helper picks the next state")
    for what, src in (
            ("the states' table under another name", HEAD + "local states = it.states\nfunction states.idle(me) me:stop() end"),
            ("one state set directly, one through another name", HEAD + "local st = it.states\nit.first = 'a'\nfunction it.states.a(me) return 'b' end\nfunction st.b(me) end"),
            ("the enemy handed to a helper", HEAD + "local function set(e) e.first = 'a' end\nset(it)\nfunction it.states.a(me) return 'b' end\nfunction it.states.b(me) return 'a' end"),
            ("no name for the enemy", 'hod.enemy("snort").states.idle = function(me) me:stop() end'),
            ("an option that is nil", state("me:shoot('bone', {speed = nil})")),
            ("a helper that also gets a text", HEAD + "local function f(x) return x:upper() end\nfunction it.states.s(me)\n  f('a')\n  if me.never then f(me) end\n  me.never = false\nend"),
            ("values made in a helper that is also kept in a table", HEAD + "local function init(e) e.f = function() end end\nlocal T = {init}\n"
             "function it.states.s(me) init(me) me.f() end"),
            ("a helper in a table", HEAD + "local Act = {}\nfunction Act.setup(e) e.attack_fn = function() end end\n"
             "function it.states.s(me) Act.setup(me) me.attack_fn() end"),
            ("a helper written in a table", HEAD + "local set = {init = function(e) e.cb = function() end end}\nfunction it.states.s(me) set.init(me) me.cb() end"),
            ("a helper out of a list", HEAD + "local function arm(e) e.cb = function() end end\nlocal T = {arm}\nfunction it.states.s(me) T[1](me) me.cb() end"),
            ("rawset", state("rawset(me, 'cb', print) me.cb()")),
            ("a name that is set again", state("local t = me\nt = 'x'\nt = t:upper()"))):
        got = E.check(src, KIND)
        check(got == [], "good: " + what)
        if got:
            print("     got", got)
    says(state("return " + " or ".join(['"s"'] * 5000)), 1, "warning", "too long to check")

    # mistakes, one each
    check([p.line for p in E.check("local a = 1\nlocal x = = 1")] == [2], "what Lua can't read: its line")
    says("local a = 1", 1, "error", 'the script has no enemy: local it = hod.enemy("snort")')
    says('local it = hod.enemy("boar")\nfunction it.states.s(me) end', 1, "error", 'hod.enemy("boar"): this enemy is "snort"')
    says(HEAD, 1, "error", "the enemy has no states")
    many = "".join("local function f%d(me)\n%s  return \"s\"\nend\n" % (i, "".join("  if me:chance(%d) then return f%d(me) end\n" % (j + 1, j) for j in range(i))) for i in range(40))
    t = time.time()
    E.check(HEAD + many + "function it.states.s(me) return f39(me) end")
    check(time.time() - t < 10, "40 helpers that each lead to all before them: checked in %.1f s" % (time.time() - t))
    for text, want in (("( expected near end", "a call needs its brackets"), ("function arguments expected near 'end'", "a call needs its brackets"),
                       ("'end' expected (to close 'function' at line 1) near <eof>", "`function` in line 1 has no `end`: the script ends before it"),
                       ("'<eof>' expected near 'end'", "one too many"), ("'then' expected near 'y'", '`then` is missing here: there is "y" instead'), ("odd", "odd")):
        check(want in E.plain(text), "in plain words: %s -> %s" % (text, E.plain(text)))
    says(state("me:jmp(5)"), 3, "error", "there is no me:jmp; did you mean me:jump?")
    says(state("aim(me)", "").replace("function it", "local function aim(e)\n  e:trun()\nend\nfunction it", 1), 3, "error", "there is no me:trun; did you mean me:turn?")
    says(state("me.stop()"), 3, "error", "write me:stop(...), with a colon")
    check(E.check(state("local say = me.say say(me, 'y') pcall(me.say, me, 'x')"), KIND) == [], "a call handed on as a value")
    for code in ("me:velocity(me.vx, 0)", "local hp = me.hp if hp < 5 then me:turn() end", "me:velocity(math.abs(me.vy), 0)", "me:wait(me.hp)",
                 "local g = me.on_ground if g then me:turn() end", "local t = {me.hp} me:jump(t[1])"):
        says(state(code), 3, "error", ", with a colon")
    says(HEAD + "local last\nfunction it.states.s(me)\n  last = me\nend", 4, "warning", "last keeps this enemy outside its states")
    says(state("me.wlak()"), 3, "error", "there is no me:wlak")
    says(state("if me.hp < 5 then me:turn() end"), 3, "error", "write me:hp(...), with a colon")
    says(state("me.jump = 5"), 3, "error", "me.jump is one of the enemy's calls")
    says(state("me.angry = 1\nif me.agnry then me:turn() end"), 4, "warning", "me.agnry is never set; did you mean me.angry?")
    says(state("me:walk_toward('palyer', 5)"), 3, "error", 'me:walk_toward: to must be "player" or "home", not "palyer"; did you mean "player"?')
    says(state("me:walk_toward('player')"), 3, "error", "me:walk_toward: speed is missing: a number")
    says(state("me:patrol('fast')"), 3, "error", "me:patrol: speed must be a number")
    says(state("me:gravity(0)"), 3, "error", "me:gravity: on must be true or false")
    says(state("me:stop(1)"), 3, "error", "me:stop takes 0 values, not 1")
    says(state("me:play('alrt')"), 3, "error", 'me:play: this enemy has no animation "alrt"; did you mean "alert"?')
    says(state("me:play(true)"), 3, "error", "me:play: animation must be an animation's name")
    says(HEAD + "it.values = {jump = 1}\nfunction it.states.s(me) end", 2, "error", ".values: jump is one of the enemy's calls")
    says(HEAD + "it.values.t = {}\nfunction it.states.s(me) end", 2, "error", ".values: t must be a number, true, false or a text")
    says(HEAD + "it.values = 3\nfunction it.states.s(me) end", 2, "error", ".values is a table")
    says(HEAD + "it.values = {angry = false}\nfunction it.states.s(me) if me.agnry then me:turn() end end", 3, "warning", "did you mean me.angry?")
    check(E.check(HEAD + "it.values = {angry = false}\nit.values.n = 3\nfunction it.states.s(me) if me.angry and me.n > 1 then me:play(me.n) end end", KIND) == [],
          "start values are set")
    says(state("me:setting('Ledgs')"), 3, "error", 'me:setting: this enemy has no setting "Ledgs"; did you mean "Ledges"?', E.Kind(settings=["Ledges"]))
    check(E.check(state("me:play('animation_3')"), E.Kind(anims=[])) == [], "animations without names: by number")
    check(E.check(state("me:play('anything') me:sound('x') me:shoot('y')")) == [], "names nobody knows here: no word")
    says(state("me:shoot('bnoe')"), 3, "error", 'me:shoot: there is no shot "bnoe"; did you mean "bone"?')
    check(E.check(state("me:shoot_later('mud', 1.5, {speed = -60, angle = 20}) me:shoot_later('mud', 0) me:shoot_later('mud', 60) me:shoot_later('mud', me:random(0, 2))"), KIND) == [],
          "one of its own shots may wait 0 to 60 seconds")
    says(state("me:shoot_later('bone', 1)"), 3, "error", 'me:shoot_later: only one of its own shots can wait, "bone" is a shot of the game')
    says(state("me:shoot_later('mudd', 1)"), 3, "error", 'me:shoot_later: there is no shot "mudd"; did you mean "mud"?')
    says(state("me:shoot_later('mud', -1)"), 3, "error", "me:shoot_later: it waits 0 to 60 seconds")
    says(state("me:shoot_later('mud', 61)"), 3, "error", "me:shoot_later: it waits 0 to 60 seconds")
    says(state("me:shoot_later('mud')"), 3, "error", "me:shoot_later: seconds is missing: a number")
    says(state("me:shoot_later('mud', 'x')"), 3, "error", "me:shoot_later: seconds must be a number")
    says(state("me:shoot('bone', {sped = 5})"), 3, "error", 'me:shoot has no option "sped"; did you mean "speed"?')
    says(state("me:shoot('bone', 5)"), 3, "error", "me:shoot: its options are a table: {speed = ...}")
    says(state("me:shoot('bone', {speed = 'x'})"), 3, "error", "me:shoot: speed must be a number")
    says(state("me:sound('squeel')"), 3, "error", 'me:sound: there is no sound "squeel"; did you mean "squeal"?')
    says(state("me:voice('SE_EN_ZOMBI_COME')"), 3, "error", "a voice's name begins with VX_")
    says(state("local a, b = me:every(1), me:every(2)"), 3, "error", "two me:every on one line would share one timer")
    says(state("hod.rand()"), 3, "error", "an enemy's script has no hod.rand")
    says(HEAD + "it.frist = 's'\nfunction it.states.s(me) end", 2, "error", "an enemy has .states, .first and .values, no .frist; did you mean .first?")
    says(HEAD + "it.first = 'stnad'\nfunction it.states.stand(me) end", 2, "error", '.first: there is no state "stnad"; did you mean "stand"?')
    says(HEAD + "function it.states.a(me) return 'b' end\nfunction it.states.b(me) end", 1, "error", 'the first state is not set (.first = "a")')
    says(HEAD + "it.states.a = {each_fram = function(me) end}", 2, "error", 'state "a": a state has on_enter and each_frame, no each_fram; did you mean "each_frame"?')
    says(HEAD + "it.states.a = {}", 2, "error", 'state "a" is empty')
    says(HEAD + "it.states.a = 5", 2, "error", 'state "a" must be a function')
    says(state("if me:hp() < 5 then\n  return 'S'\nend"), 4, "error", 'there is no state "S"')
    says(state("return 5"), 3, "error", 'state "s" returns a number')
    says(HEAD + "it.first = 'a'\nfunction it.states.a(me) end\nfunction it.states.b(me) return 'a' end", 4, "warning", 'nothing leads to state "b"')
    # which one hangs in the air at its start (hangs): only what its first frame says for certain
    H = "local e = hod.enemy('x')\n"
    for want, src in (
            (True, H + "function e.states.a(me) me:gravity(false) me:wait(1) end"), (True, H + "e.states={a={each_frame=function(m) m:stop() m:gravity(false) end}}"),
            (True, H + "e.first='b'\nfunction e.states.a(me) end\ne.states.b={on_enter=function(me) me:play('fly') me:gravity(false) end, each_frame=function(me) me:gravity(true) end}"),
            (True, H + "local function go(me) me:gravity(false) end\ne.states.a=go"), (True, "local FLIES = true\n" + H), (False, "local FLIES = false\n" + H),
            (False, H + "function e.states.a(me) me:wait(1) me:gravity(false) end"), (False, H + "function e.states.a(me) if me:hard() then me:gravity(false) end end"),
            (False, H + "function e.states.a(me) me:gravity(false) me:gravity(true) end"), (False, H + "function e.states.a(me) if me:chance(5) then return 'b' end me:gravity(false) end"),
            (False, H + "e.first='b'\nfunction e.states.a(me) me:gravity(false) end\nfunction e.states.b(me) me:patrol(40) end"),
            (False, H + "function e.states.a(me) local o = me o:gravity(false) end"), (False, "x ="), (False, ""), (False, None)):
        if E.hangs(src) != want:
            FAILS.append(src)
            print("FAIL hangs: %r" % src)
    print("%d failed" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
