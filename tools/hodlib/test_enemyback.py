"""Suite of enemyback.py, Lua -> the old AI language, in the engine OpenHoD is built from (hodlib/enemyrun.py).

    py -3 tools/hodlib/test_enemyback.py [--random N]

  * there and back: every AI in the repository and random ones, old -> Lua -> old: that old script beside the Lua, frame by frame;
  * Lua as a person writes it (constants, helpers, loops, start values): the same proof;
  * what the game can't run yet is named with its line; comments; the lines of the old script point into the Lua."""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from hodlib import enemyai, enemyback as B, enemylua as C, enemyrun as R, test_enemylua as T   # noqa: E402

FAILS = []
ANIMS = ["stand", "walk", "alert", "run", "bite"]


def check(ok, what, more=""):
    print(("ok   " if ok else "FAIL ") + what + ("" if ok or more == "" else "\n     " + str(more)[:1200]))
    if not ok:
        FAILS.append(what)


SNORT = '''-- Snort the boar
local boar = hod.enemy("snort")
local RUN_SPEED  = 96                                    -- pixels a second
local BITE_REACH, SIGHT_LOST, TERRITORY, SAME_FLOOR = 30, 260, 320, 64   -- pixels
boar.first = "pace"
boar.values = {tired = false, bites = 3}

local function player_got_away(me)
  return me:distance("player") > SIGHT_LOST or math.abs(me:dx("home")) > TERRITORY
      or math.abs(me:dy("player")) > SAME_FLOOR
end
local function look(me, pose)
  me:face("player")
  me:play(pose)
end

boar.states.pace = function(me)
  me:patrol(30)
  if me:has_player() and me:distance("player") < 160 and not me.tired then return "notice" end
  if me:every(4) and me:chance(50) then me.tired = false end
end

boar.states.notice = function(me)
  me:stop()
  look(me, "alert")
  me:say("!")
  me:wait(0.5)
  return "chase"
end

boar.states.chase = {
  on_enter = function(me) me:play("run") end,
  each_frame = function(me)
    me:walk_toward("player", RUN_SPEED)
    if me:distance("player") < BITE_REACH then return "bite" end
    if player_got_away(me) or me:wall_ahead() or me:ledge_ahead() then return "pace" end
  end,
}

boar.states.bite = function(me)
  me:stop()
  me:attack("bite")
  for i = 1, 3 do
    me:shoot("bone", {speed = 120 + 30 * i, angle = 15 * i})
  end
  me.bites = me.bites - 1
  me:wait(0.8)
  local left = me.bites
  if left <= 0 then
    me.tired, me.bites = true, 3
  end
  return left > 0 and "chase" or "pace"   -- and again
end
'''
HEAD = 'local e = hod.enemy("x")\n'


def one(body, more=""):
    return HEAD + more + "function e.states.s(me)\n" + body + "\nend\n"


def main():
    argv = sys.argv[1:]
    n = int(argv[argv.index("--random") + 1]) if "--random" in argv else 300
    R.exe()
    # there and back
    cases, kept, dead = [], [], []
    for name, src, base, sounds, own in T.every_script() + T.randoms(n):
        anims = C.base_anims(base) or None
        c = C.convert(src, "enemy", anims, sounds, base, own)
        try:
            o = B.to_old(c.lua, anims, sounds, base)
            used = enemyai.compile_script(o.script, base=base, sounds=sounds, own_shots=own)[1]["variables"]
        except (B.NotYet, enemyai.ScriptError) as e:
            if name.startswith("random") and "may have no value yet" in str(e):   # (lines behind a return, which never run)
                dead.append(name)
            else:
                check(False, "%s goes back" % name, "%s\n%s" % (e, c.lua))
            continue
        kinds = {lua: k for _, lua, k in c.values}
        x = C.Converted()
        x.lua, x.states, x.values = c.lua, o.states, [(a, v, kinds[v]) for a, v, _ in o.values if v in kinds and a in used]
        cases.append(R.Case(name, o.script, "enemy", base, sounds, own, anims, x))
        words = lambda t, sign: {w for ln in t.split("\n") for w in ln.partition(sign)[2].split() if sign in ln}   # noqa: E731
        lost = words(c.lua, "--") - words(o.script, "#") - set(" ".join(B.OWN_LINES).split()) - {"(by", "0:", "0)", "1,", "-1", "or", "0", "(below", "nothing)", "a", "whole",
                                                                                               "number", "from", "up", "to", "b,", "never", "b"}
        if any(w for w in lost if "--" not in w and "#" not in w):
            kept.append((name, sorted(lost)[:5]))
    bad = [(a, t) for a, ok, t in R.compare(cases, 4, 300) if not ok and not a.startswith(("tools/enemyai/vm_test.py", "tools/hodlib/scratch/aidiff.py"))]
    odd = [a for a, t in bad if a.startswith("random")]
    check(len(cases) > 400 and len(odd) <= n // 200 + 1 and len(bad) == len(odd), "old -> Lua -> old: %d scripts do the same (%d with endless numbers)" % (len(cases), len(odd)), bad[:3])
    check(len(dead) <= n // 500 + 1, "refused for a value nothing sets: %d" % len(dead), dead)
    check(not kept, "their comments come along", kept[:4])

    # as a person writes it
    o = B.to_old(SNORT, ANIMS)
    check(B.prove(SNORT, o, "snort", ANIMS) == "", "Snort by hand, in the form of the plan", o.script)
    check("state chase__loop:" in o.script and "move toward player 1.6" in o.script and "# Snort the boar" in o.script and "goto pace   # and again" not in o.script, "it reads well", o.script)
    line = next(i for i, t in enumerate(o.script.split("\n")) if "attack 4" in t)
    check(SNORT.split("\n")[o.lines[line] - 1].strip() == 'me:attack("bite")', "each line knows where it came from")
    for what, src in (
            ("a loop that counts down, a step", one("for i = 5, 1, -2 do me:jump(i) end me:wait(0.2)")),
            ("repeat", one("local n = 0 repeat n = n + 1 me:jump(n) me:wait(0) until n >= 3")),
            ("a value from a condition", one("local v = me:hp() > 100 and 3 or 5 me:jump(v) me:wait(0.1)")),
            ("a helper that picks the state", HEAD + "e.first = 'a'\nlocal function pick(me) if me:chance(30) then return 'b' end return 'a' end\n"
             "function e.states.a(me) me:turn() return pick(me) end\nfunction e.states.b(me) me:jump(5) return 'a' end")
            , ("start values that are not 0", one("me.n = me.n + 1 me:jump(me.n) if me.on then me:turn() end me.on = not me.on", "e.values = {n = 7, on = true}\n")),
            ("start values and on_enter", HEAD + "e.values = {n = 2}\ne.states.s = {on_enter = function(me) me:jump(me.n) end, each_frame = function(me) me.n = me.n + 1 me:leash(me.n) end}"),
            ("me.n or 0", one("me.n = (me.n or 0) + 1 me:jump(me.n)")),
            ("walls by a value", one("me:walls(me:hp_percent() > 50) me:gravity(not me:on_ground())")),
            ("whole division, squares, more than two", one("me:jump(me:hp() // 7) me:leash(me:dx('player') ^ 2) me:rotate(math.max(1, me:hp(), 5))")),
            ("timers with conditions", one("if me:has_player() and me:every(0.5) and me:chance(50) then me:turn() end")),
            ("a shot's options, half given", one("me:shoot('bone', {x = 5}) me:shoot('axe') me:effect(2, {y = -8}) me:wait(1)")),
            ("a do block, two values at once", one("do local a, b = 1, me:hp() me:jump(a + b) end")),
            ("a helper with a return at the end of each branch", HEAD + "local function f(me) if me:hp() > 0 then me:turn() return else me:jump(5) end end\nfunction e.states.s(me) f(me) me:wait(1) end"),
            ("a helper's value is worked out at the call", HEAD + "local function f(me, v) me.a = 0 me:jump(v) end\nfunction e.states.s(me) me.a = 5 f(me, me.a) me:wait(1) end"),
            ("a helper's random value is drawn once", HEAD + "local function f(me, v) for i = 1, 3 do me:jump(v) end end\nfunction e.states.s(me) f(me, me:random(1, 9)) me:wait(1) end"),
            ("a helper that changes what it was given", HEAD + "local function f(me, v) v = v + 1 me:jump(v) end\nfunction e.states.s(me) f(me, 2) f(me, me:hp()) me:wait(1) end"),
            ("a yes / no handed to a helper", HEAD + "local function f(me, v) if v then me:jump(1) else me:turn() end end\nfunction e.states.s(me) f(me, me:chance(50)) f(me, true) me:wait(1) end"),
            ("a local without a value is a no each time", one("local x if me:chance(50) then x = true end if x then me:jump(5) end me:wait(0.1)")),
            ("the same in a loop", one("for i = 1, 3 do local seen if i == 1 then seen = true end if seen then me:jump(1) else me:jump(9) end end me:wait(1)")),
            ("a local that each branch sets", one("local v if me:chance(50) then v = 3 else v = 4 end me:jump(v) me:wait(0.1)")),
            ("own values that the first lines set", HEAD + "e.states.s = {on_enter = function(me) me:stop() me.n = 3 end, each_frame = function(me) me.n = me.n + 1 me:jump(me.n) end}"),
            ("an own yes / no without a start is a no", one("if me.on then me:turn() end me.on = not me.on me:wait(0.1)")),
            ("n or 0 of what a helper was given", HEAD + "e.values = {p = 5}\nlocal H = 40\nlocal function f(me, n) return (n or 0) + 1 end\nlocal function hop(me, h) me:jump(h or 0) end\n"
             "function e.states.s(me) me:opacity(f(me, me.p)) me:leash(f(me, 30)) hop(me, 40) hop(me, me.p) me:rotate(H or 0) me:wait(1) end"),
            ("whole numbers between two that are none", one("me:jump(me:random_int(me:distance('player') / 90, me:distance('player') / 7)) me:wait(0.1)")),
            ("start values: the last one counts", one("me:jump(me.n) me:leash(me.m) me:wait(1)", "e.values = {n = 5, m = 2}\ne.values.n = 3\n")),
            ("a choice in a choice", HEAD + "e.first = 'a'\nfunction e.states.a(me) return me:chance(50) and (me:chance(50) and 'a' or 'b') or 'c' end\nfunction e.states.b(me) me:turn() return 'a' end\nfunction e.states.c(me) me:jump(5) return 'a' end"),
            ("states set in one table", HEAD + "e.states = {s = function(me) me:turn() me:wait(1) end}")):
        try:
            o = B.to_old(src, ANIMS)
            text = B.prove(src, o, "x", ANIMS)
        except (B.NotYet, enemyai.ScriptError) as ex:
            o, text = None, str(ex)
        check(text == "", what, "%s\n%s" % (text, o and o.script))

    # not yet
    for body, line, text in (
            ("me:say('hp ' .. me:hp())", 3, "a name that is worked out"), ("if me:hp() then me:turn() end", 3, "compare it with something"),
            ("me.n = 1\nif me.n then me:turn() end", 4, "me.n" if False else "every number is a yes"), ("local t = {1, 2}\nme:jump(t[1])", 3, "a value of a kind"),
            ("for k, v in pairs({}) do end", 3, "a for over a table"), ("while true do break end", 3, "break"), ("me:jump(math.sin(1))", 3, "math.rad"),
            ("me:jump(math.random(3))", 3, "math.random"), ("if me:shoot('bone') then me:turn() end", 3, "asking whether me:shoot worked"),
            ("if me:every(1) then me:turn() else me:jump(1) end", 3, "me:every in an if with an else"), ("me.t = 'x'", 3, "a text kept as a value"),
            ("me:play('fly')", 3, "there is no animation"), ("return me.next", 3, "a next state that is worked out"), ("me.a = nil", 3, "set to nil"),
            ("me.a = 1 me.a = true", 3, None), ("if me.n == 0 then me:jump(5) end me.n = 1", 3, "me.n may have no value yet"),
            ("local v if me:chance(50) then v = 3 end\nme:jump(v)", 4, "v may have no value yet"), ("for i = 1, 3 do i = i * 2 me:jump(i) end", 3, "changed inside it"),
            ("return me:chance(50) and nil or 's'", 3, "whose middle may be nothing"), ("me.a, me.b = 1", 3, "fewer values than names"),
            ("if (me.on and true) == false then me:turn() end me.on = true", 3, "me.on may have no value yet"),
            ("if me:every(1) and me:every(3) then me:turn() end", 3, "two me:every in one line"), ("me:walk_forward()", 3, "wants one more value"), ("me:walk_forward(-60)", 3, "speed below 0"), ("me:jump(me:random_int(1, 1.5))", 3, "whole numbers"), ("me:jump(me:random(1, 3) ^ 2)", 3, "the square of something random"), ("hod.log('info', 'x')", 3, "the function hod.log"), ("me:jump(hod.wall(1, 2))", 3, "the function hod.wall")):
        try:
            o = B.to_old(one(body), ANIMS)
            check(text is None, "not yet: " + body, o.script)
        except B.NotYet as ex:
            check(text is not None and ex.problems[0][0] == line and text in ex.problems[0][1], "not yet: " + body.replace("\n", " / "), ex.problems)
    try:
        B.to_old(one("me:say('a' .. 1)\nme:turn()\nme.t = 'x'"), ANIMS)
    except B.NotYet as ex:
        check([p[0] for p in ex.problems] == [3, 5], "every such line is named", ex.problems)
    for src, line, text in (
            (one("if angry then me:jump(5) end angry = true me:wait(1)", "local angry = false\n"), 2, "Put it into enemy.values"),
            (HEAD + "local n = 1\nlocal function up() n = n + 1 end\nfunction e.states.s(me) me:jump(n) end", 2, "all enemies of this kind"),
            (HEAD + "local function f(me) if me:hp() > 0 then return end me:jump(5) end\nfunction e.states.s(me) f(me) end", 2, "a return in the middle of a helper"),
            (HEAD + "local function f(me) for i = 1, 3 do me:jump(i) return end end\nfunction e.states.s(me) f(me) end", 2, "a return in the middle of a helper"),
            (HEAD + "local function f(me, n) if me:every(1) then me:jump(n) end end\nfunction e.states.s(me) f(me, 1) f(me, 2) end", 2, "share one clock"),
            (HEAD + "local function angry(me) return me.on end\nfunction e.states.s(me) if angry(me) == false then me:turn() end me.on = true end", 3, "me.on may have no value yet"),
            (HEAD + "e.values = {on = false}\nlocal function get(v) return v end\nfunction e.states.s(me) if get(me.on) == 0 then me:turn() end me.on = not me.on end", 4, "never the same"),
            (one("me:turn()") + "function e.states.s(me) me:jump(5) end", 5, "written twice"),
            (HEAD + "local function a(me) return me.a end\nfunction e.states.s(me) me.a = 1 me.a, me.b = 5, a(me) me:jump(me.a) end", 3, "give each its own line"),
            (HEAD + "local function two(v) return v + v end\nlocal function g(v) return two(v) end\nfunction e.states.s(me) me:jump(g(me:random(1, 9))) end", 3, "more than once")):
        try:
            o = B.to_old(src, ANIMS)
            check(False, "not yet: " + src.replace("\n", " / "), o.script)
        except B.NotYet as ex:
            check(ex.problems[0][0] == line and text in ex.problems[0][1], "not yet: " + src[len(HEAD):].replace("\n", " / "), ex.problems)
    for src in ("local x = = 1", "", "local e = hod.enemy('x')", "x = 5\n" + one("me:turn()")):
        try:
            B.to_old(src)
            check(False, "no script: %r" % src[:20])
        except B.NotYet as ex:
            check(bool(ex.problems), "no script: %r" % src[:20])
    # a stranger's file: small, and endless when its helpers are put in where they are called
    chain = "".join("local function h%d(me) %s end\n" % (i, " ".join(["h%d(me)" % (i - 1)] * 50) if i else "me:turn()") for i in range(8))
    value = "".join("local function v%d(me, x) return %s end\n" % (i, " + ".join(["v%d(me, x)" % (i - 1)] * 50) if i else "x + 1") for i in range(8))
    param = "".join("local function p%d(x) return %s end\n" % (i, ("p%d(%s)" % (i - 1, " + ".join(["x"] * 50))) if i else "x") for i in range(8))
    flags = "local function b0(me) return me:chance(5) end\n" + "".join("local function b%d(me) return b%d(me) and b%d(me) end\n" % (i, i - 1, i - 1) for i in range(1, 60))
    deep = "repeat " * 40 + "me:turn() " + "until me:on_ground() " * 40
    power = "local n = me:hp() " + "me:jump(%s)" % ("(" * 60 + "n" + " ^ 2)" * 60)
    for what, src in (("helpers that call each other 50 times", HEAD + chain + "function e.states.s(me) h7(me) end"),
                      ("values that do", HEAD + value + "function e.states.s(me) me:jump(v7(me, 1)) end"),
                      ("what they are given, 50 times", HEAD + param + "function e.states.s(me) me:jump(p7(me:hp())) end"),
                      ("yes / no that doubles", HEAD + flags + "function e.states.s(me) if b59(me) then me:turn() end end"),
                      ("repeat in repeat", one(deep)), ("squares of squares", one(power)),
                      ("mistakes in a helper, 10,000 times", HEAD + "local function m0(me)\n" + "me:x()\n" * 20000 + "end\n" + "".join("local function m%d(me) %s end\n" % (i, " ".join(["m%d(me)" % (i - 1)] * 100)) for i in (1, 2))
                       + "function e.states.s(me) m2(me) end"),
                      ("an endless name, 10,000 times", HEAD + "e.values = {%s = 1}\nlocal function g0(me) return me.%s end\n" % ("v" * 90000, "v" * 90000)
                       + "".join("local function g%d(me) return %s end\n" % (i, " + ".join(["g%d(me)" % (i - 1)] * 10)) for i in range(1, 5)) + "function e.states.s(me) me.z = g4(me) end"),
                      ("an endless text, 4,000 times", HEAD + "local function t0(me) me:say(\"%s\") end\n" % ("t" * 150000) + "local function t1(me) %s end\nfunction e.states.s(me) %s end" % ("t0(me) " * 63, "t1(me) " * 63)),
                      ("a number without end", one("me:jump(1e999)")),
                      ("20,000 locals", one("local a " * 20000 + "me:turn()")), ("20,000 comments", one("-- x\nme:turn()\n" * 20000))):
        t = time.time()
        try:
            B.to_old(src, ANIMS)
            got = "taken"
        except B.NotYet as ex:
            got = str(ex)
        dt = time.time() - t
        check(dt < 15 and got != "taken", "a small file that grows without end is refused in time: %s (%.1f s)" % (what, dt), got[:200])
    print("%d failed" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
