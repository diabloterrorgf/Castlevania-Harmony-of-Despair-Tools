"""Suite of the converter from the old AI language to Lua (enemylua.py) and of the script runner (enemyrun.py), in the engine
OpenHoD is built from. Without the runner (no OpenHoD checkout to build it from) only the parts that need none.

    py -3 tools/hodlib/test_enemylua.py [--random N] [--files] [NAME ..]

  * every AI in the old language in the repository: the 85 presets (ai_originals/), the Enemy Maker's starting points, Snort,
    the ones in tests, docs and the work folder: converted, no word from the check, and the same calls frame by frame;
  * random scripts that use the whole language (--random N of them, 300 when not given);
  * the rules one by one, as the Lua they give; comments; mistakes; the preview."""
import json
import os
import random
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)

from hodlib import aioriginals, enemyai, enemylua as C, enemyrun as R, luacheck, luaenemy, soundnames   # noqa: E402
from hodlib.scratch import m3   # noqa: E402

FAILS = []


def check(ok, what, more=""):
    if not ok:
        FAILS.append(what)
    if not ok or not str(what).startswith("."):
        print(("ok   " if ok else "FAIL ") + str(what) + ("" if ok or not more else "\n" + str(more)[:1500]))


# ------------------------------------------------------------------------------------------------ the scripts there are
STATE = re.compile(r"^([ \t]*)state [A-Za-z_]\w*:[^\n]*\n(?:(?:\1[ \t]+[^\n]*|[ \t]*|\1#[^\n]*|\1state [A-Za-z_]\w*:[^\n]*)\n)*", re.M)


def texts_in(path):
    """The old scripts in a file's text (a string in Python, a block in a document): what reads and compiles."""
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    if path.endswith(".html"):
        import html
        text = html.unescape(re.sub(r"<[^>\n]*>", "", text))
    for m in STATE.finditer(text):
        ind = m.group(1)
        src = "\n".join(ln[len(ind):] if ln.startswith(ind) else ln.strip() for ln in m.group(0).split("\n"))
        yield text.count("\n", 0, m.start()) + 1, src


def tracked():
    r = subprocess.run(["git", "grep", "-lE", r"^ *state [A-Za-z_]+:"], cwd=ROOT, capture_output=True, text=True)
    return [p for p in r.stdout.split("\n") if p.endswith((".py", ".md", ".html", ".txt"))]


def every_script():
    """[(name, source, base, sounds, own shots)] of all the AIs in the repository, each text once."""
    out, seen = [], set()

    def add(name, src, base=None, sounds=None, own=None):
        if src not in seen:
            seen.add(src)
            out.append((name, src, base, sounds, own))
    for p in aioriginals.files():
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        add(os.path.basename(p)[:-5], d["script"], d["base"])
    for k, v in enemyai.PRESETS.items():
        add("starting point " + k, enemyai.to_script(v[1]), (v[2] if len(v) > 2 else {}).get("base"))
    add("Snort", m3.SCRIPT)
    count = [0, 0]
    for p in tracked():
        for ln, src in texts_in(os.path.join(ROOT, p)):
            for own in (None, {"mud": (11, 200), "spit": (11, 201)}):
                try:
                    enemyai.compile_script(src, sounds=["squeal", "roar"], own_shots=own)
                except enemyai.ScriptError:
                    continue
                add("%s:%d" % (p, ln), src, None, ["squeal", "roar"], own)
                count[0] += 1
                break
            else:
                count[1] += 1
    print("     %d scripts in tests, documents and tools; %d pieces of text that are none (examples with names left open, mistakes on purpose)" % tuple(count))
    return out


def kind_of(name, base, sounds, own):
    return luaenemy.Kind(id="enemy", anims=C.base_anims(base), sounds=sounds or [], shots=list(own or ()), game_sounds=soundnames.known(),
                         settings=[s for s, _ in C.base_settings(base)])


def cases(rows):
    out = []
    for name, src, base, sounds, own in rows:
        try:
            anims = C.base_anims(base) or None
            c = R.Case(name, src, "enemy", base, sounds, own, anims)
        except Exception as e:   # noqa: BLE001
            check(False, "%s converts" % name, "%s: %s" % (type(e).__name__, e))
            continue
        bad = [p for p in luaenemy.check(c.new.lua, kind_of(name, base, sounds, own)) if p.level == "error" or "never set" in p.text]
        check(not bad, ".%s: the check has nothing against it" % name, "%s\n%s" % (bad, c.new.lua))
        # every word of every comment is still there
        old = " ".join(w for ln in src.split("\n") if "#" in ln for w in ln.partition("#")[2].split())
        new = " ".join(w for ln in c.new.lua.split("\n") if "--" in ln for w in ln.partition("--")[2].split())
        lost = [w for w in set(old.split()) if old.split().count(w) > new.split().count(w) and not w.startswith(("SE_", "VX_"))
                and w.strip(";:,.") and w not in ("--",)]
        lost = [] if any("left out" in t for _, t in c.new.notes) else lost
        check(not lost, ".%s: its comments are all there" % name, lost)
        out.append(c)
    if luacheck.available() and out:
        check(luacheck.check([(c.name, c.new.lua.encode()) for c in out]) == [], "the engine's Lua reader takes them")
    return out


def same(cs, what, seeds, frames):
    if not cs:
        return
    res = R.compare(cs, seeds, frames)
    # (tests of the old engine's cut after 2,000 steps: a loop without a wait, which the converter names)
    cut = {n for n, _, _ in res if n.startswith(("tools/enemyai/vm_test.py", "tools/hodlib/scratch/aidiff.py"))}
    cut = {c.name for c in cs if c.name in cut and c.name in {n for n, ok, _ in res if not ok} and any(t == C.LOOP_NOTE for _, t in c.new.notes)}
    # (random scripts only: numbers that grow without an end, and an angle of 180 that is -180: the sign of a 0)
    luas = {c.name: c.new.lua for c in cs}

    def only_known(n, t):   # (a -180 only where the script works out an angle)
        big = re.search(r"value \w+: (\S+), new (\S+)", t)
        calls = re.search(r"\n  old(.*)\n  new(.*)", t)
        turned = calls and calls.group(1) != calls.group(2) and re.sub(r" -180\b(?![.\d])", " 180", calls.group(1)) == re.sub(r" -180\b(?![.\d])", " 180", calls.group(2))
        turned = turned and "-180" in calls.group(1) + calls.group(2) and "atan" in luas.get(n, "") or turned and "angle(" in luas.get(n, "")
        return (big and abs(float(big.group(1))) > 1 << 53 and abs(float(big.group(2))) > 1 << 50) or turned
    odd = {n for n, ok, t in res if not ok and n.startswith("random ") and only_known(n, t)}
    odd |= {n for n, ok, t in res if not ok and n.startswith("random ") and re.search(r"must be a number, not -?(inf|nan)|: -?180, new -?180 |value \w+: -?(inf|nan)", t)}
    check(len(odd) <= len(res) // 200 + 1, ".few scripts are left out", odd)
    cut |= odd
    bad = [(n, t) for n, ok, t in res if not ok and n not in cut]
    reached = [t for _, _, t in res if not re.match(r"(\d+) of \1 states", t)]
    check(not bad, "%s: %d scripts, the same calls in every frame" % (what, len(res)), "\n".join("%s: %s" % b for b in bad[:6]))
    for n, _ in bad[:3]:
        c = next(c for c in cs if c.name == n)
        print(c.new.lua[:3000])
    if cut:
        print("     not counted (loops only the old step limit ended, endless numbers): %s" % ", ".join(sorted(cut)))
    print("     %d of them with a state the made-up world never reached" % len(reached))


# ------------------------------------------------------------------------------------------------ random scripts
class Random:
    """A script that uses the whole language, from a number."""
    SENSORS = ["distance(player)", "distance(home)", "dx(player)", "dx(home)", "dy(player)", "dy(home)", "facing_player", "on_ground", "wall_ahead",
               "ledge_ahead", "hp", "hp_percent", "time_in_state", "anim_done", "players", "vx", "vy", "frame_time", "hard_mode", "hit", "in_water",
               "room", "room(player)", "room(home)", "sees_player", "has_path", "anim_frame", "room_left", "room_right"]
    NAMES = ["n", "k", "speed_now", "end", "me", "side", "armed", "local", "x", "play", "div", "hover", "t", "w"]

    def __init__(self, seed):
        self.r = random.Random(seed)
        self.vars = self.r.sample(self.NAMES, self.r.randint(2, 7))
        self.flags = self.r.sample(self.vars, self.r.randint(0, len(self.vars) // 2))
        self.states = self.r.sample(["start", "walk", "then", "rest", "a", "b", "c", "repeat", "walk__loop"], self.r.randint(1, 6))
        self.loops = 0

    def num(self):
        r = self.r
        return r.choice(["0", "1", "2", "60", "0.1", "0.3", "1.2", "0.05", "100", "3.33", str(r.randint(0, 300)), "%.3f" % (r.random() * 4), "%.1f" % (r.random() * 90)])

    def expr(self, d=0):
        r, k = self.r, self.r.random()
        if d > 3 or k < 0.25:
            return self.num()
        if k < 0.45:
            return r.choice(self.vars)
        if k < 0.6:
            return r.choice(self.SENSORS)
        if k < 0.82:
            op = r.choice("+-*/%" if r.random() < 0.9 else ["<", "==", "and", "or"])
            return "(%s %s %s)" % (self.expr(d + 1), op, self.expr(d + 1)) if r.random() < 0.7 else "%s %s %s" % (self.num(), r.choice("+-*/"), self.expr(d + 1))
        if k < 0.87:
            return "-" + r.choice([self.num(), r.choice(self.vars), "(%s)" % self.expr(d + 1)])
        f = r.choice(list(enemyai.FUNCTIONS))
        return "%s(%s)" % (f, ", ".join(self.expr(d + 1) for _ in range(enemyai.FUNCTIONS[f])))

    def yes(self, d=0):
        r, k = self.r, self.r.random()
        if d > 3 or k < 0.35:
            return "%s %s %s" % (self.expr(2), r.choice(["<", "<=", ">", ">=", "==", "!="]), self.expr(2))
        if k < 0.6:
            s = r.choice([x for x in self.SENSORS if x in C.YESNO or x in C.YESNO_EXT or x == "players"] + self.flags * 3)
            return s + r.choice(["", "", " == 0", " == 1", " != 0", " > 0"])
        if k < 0.8:
            return "(%s %s %s)" % (self.yes(d + 1), r.choice(["and", "or"]), self.yes(d + 1))
        if k < 0.88:
            return "not (%s)" % self.yes(d + 1)
        return r.choice(["chance(%s)" % self.num(), self.expr(2), "1", "0"])

    def action(self):
        r, e, v = self.r, self.expr, self.expr
        return r.choice([
            lambda: "move " + r.choice(["stop", "toward player " + v(), "away player " + v(), "forward " + v(), "home " + v(), "patrol " + v(),
                                        "fly toward player " + v(), "hover " + self.num(), "path", "path " + v()]),
            lambda: "gravity " + r.choice(["on", "off"]), lambda: "walls " + r.choice(["on", "off"]), lambda: "leash " + e(),
            lambda: "face " + r.choice(["player", "left", "right", "away"]), lambda: "turn", lambda: "jump " + e(),
            lambda: "anim %d" % r.randint(0, 12), lambda: "anim abs(%s)" % r.choice(self.vars), lambda: "attack %d" % r.randint(0, 9), lambda: "attack own 2",
            lambda: 'shoot "bone" speed %s angle %s' % (v(), e()), lambda: 'shoot "axe" speed %s from 6, -24.5' % self.num(), lambda: 'shoot "sickle"',
            lambda: 'say "it\'s %s \\ here"' % r.choice("abc"), lambda: "velocity %s, %s" % (v(), v()), lambda: "velocity vx, vy", lambda: "offset %s, %s" % (e(), e()),
            lambda: "opacity " + e(), lambda: "rotate " + e(), lambda: "scale " + e(), lambda: r.choice(["show", "hide", "heal"]),
            lambda: "sound %d" % r.randint(0, 900), lambda: "sound 100 + randint(0, 3)", lambda: "sound 99999", lambda: "sound -1", lambda: "sound dx(player)", lambda: "anim " + r.choice(self.vars), lambda: "anim -1", lambda: "velocity -(-vy), -(-2)",
            lambda: 'shoot "bone" speed %s' % r.choice(["-3", "dx(player) / 100", "-(vx)"]), lambda: 'sound "squeal"', lambda: "effect %s" % e(), lambda: "effect 2 at %s, %s" % (e(), e()),
            lambda: "teleport %s, %s" % (e(), e()), lambda: "teleport home", lambda: "harmless " + r.choice(["on", "off"]), lambda: "form 2",
            lambda: "hitbox %s, %s, %s, %s" % (e(), e(), e(), e()), lambda: "hitbox frame 1", lambda: "own state 3", lambda: "own state 3, " + e(),
            lambda: "velocity %s / 60, (%s + 2) * vx" % (r.choice(self.vars), self.num())])()

    def block(self, ind, d):
        r, out, pad = self.r, [], "    " * ind
        for _ in range(r.randint(1, 4 if d else 6)):
            k = r.random()
            if k < 0.35:
                out.append(pad + self.action())
            elif k < 0.6:
                v = r.choice(self.vars)
                out.append(pad + "%s = %s" % (v, r.choice([self.yes(2), "0", "1", "1 - " + v]) if v in self.flags else self.expr()))
            elif k < 0.66:
                out.append(pad + "wait " + r.choice([self.num(), "0.1", "0", self.expr(2)]))
            elif k < 0.7:
                out.append(pad + r.choice(["stop"] + ["goto " + r.choice(self.states)] * 4))
            elif k < 0.76 and d < 3:
                out += [pad + "every %s:" % r.choice([self.num(), "0.1", self.expr(2)])] + self.block(ind + 1, d + 1)
            elif k < 0.8 and d < 2:   # (a loop that ends: the old engine cut one that doesn't at 2,000 steps)
                self.loops += 1
                n = "loop%d" % self.loops
                body = self.block(ind + 1, 3)
                out += [pad + n + " = 0", pad + "while %s < %d:" % (n, r.randint(1, 4)), pad + "    %s = %s + 1" % (n, n)] + body
            elif d < 3:
                out += [pad + "if %s:" % self.yes()] + self.block(ind + 1, d + 1)
                while r.random() < 0.25:
                    out += [pad + "elif %s:   # else if" % self.yes()] + self.block(ind + 1, d + 1)
                if r.random() < 0.4:
                    out += [pad + "else:"] + self.block(ind + 1, d + 1)
        return out or [pad + "turn"]

    def text(self):
        out = []
        for s in self.states:
            out += ["state %s:   # %s" % (s, s.upper())] + self.block(1, 0)
            if self.r.random() < 0.5:
                out.append("    goto " + self.r.choice(self.states))
        return "\n".join(out) + "\n"


def randoms(n):
    rows, k = [], 0
    while len(rows) < n:
        k += 1
        src = Random(k).text()
        try:
            enemyai.compile_script(src, sounds=["squeal"])
        except enemyai.ScriptError:
            continue
        rows.append(("random %d" % k, src, None, ["squeal"], None))
    return rows


# ------------------------------------------------------------------------------------------------ the rules, one by one
def body(src, **k):
    """The Lua of one state's body."""
    lua = C.convert("state s:\n" + "\n".join("    " + ln for ln in src.split("\n")), "e", **k).lua
    return "\n".join(ln[2:] for ln in lua[lua.index("function(me)") + 13:].rsplit("end\n", 1)[0].rstrip("\n").split("\n"))


def rules():
    for old, new in (
            ("move toward player 1.6", 'me:walk_toward("player", 96)'), ("move forward -1.5", "me:walk_forward(90)"), ("move forward 3.33", "me:walk_forward(3.33 * 60)"),
            ("move path", "me:follow_path()"), ("velocity vx * 60 / 60, -100 / 60", "me:velocity(me:vx(), -100)"), ("velocity vx, 0", "me:velocity(me:vx(), 0)"),
            ("wait 0.5", "me:wait(0.5)"), ('shoot "bone" speed -3', 'me:shoot("bone", {speed = -180})'), ("velocity -(-vy), 0", "me:velocity(-(-me:vy()), 0)"),
            ("sound 100 + randint(0, 3)", "me:sound(100 + me:random_int(0, 2))"), ("anim -1", "-- anim -1"), ("sound -1", "-- sound -1"),
            ("sound dx(player)", 'numbered(me, "sound", me:dx("player"))'), ("anim dx(player)", 'numbered(me, "play", me:dx("player"))'), ("wait dx(player)", 'me:wait(math.max(me:dx("player"), 0))'), ("anim 3", 'me:play("animation_3")'),
            ("sound 74", 'me:sound("%s")' % C.game_sounds()[74]), ('say "a\\b"', 'me:say("a\\\\b")'), ("shoot \"bone\" speed 2 angle 20 from 6, -24",
             'me:shoot("bone", {speed = 120, angle = 20, x = 6, y = -24})'), ("teleport home", "me:teleport_home()"), ("face away", 'me:face("away")'),
            ("if players > 0 and facing_player == 0:\n    turn", "if me:has_player() and not me:facing_player() then\n  me:turn()\nend"),
            ("if not (hp > 5 or hit):\n    turn", "if not (me:hp() > 5 or me:was_hit()) then\n  me:turn()\nend"),
            ("x = dx(player)\njump x", 'local x = me:dx("player")\nme:jump(x)'), ("if hit:\n    x = 1\nelse:\n    x = 5\njump x",
             "local x\nif me:was_hit() then\n  x = 1\nelse\n  x = 5\nend\nme:jump(x)"),
            ("jump hp / hp_percent", "me:jump(div(me:hp(), me:hp_percent()))"), ("jump randint(0, 5)", "me:jump(me:random_int(0, 4))"),
            ("jump facing_player * 5", "me:jump((me:facing_player() and 1 or 0) * 5)"), ("jump 5 - (3 - hp)", "me:jump(5 - (3 - me:hp()))"),
            ("jump -(-hp)", "me:jump(-(-me:hp()))"), ("every 3:\n    turn", "if me:every(3) then\n  me:turn()\nend"),
            ("turn    # around\n# and then\njump 5", "me:turn()                             -- around\n-- and then\nme:jump(5)")):
        got = body(old)
        check(got == new, ".rule: " + old.replace("\n", " / "), got)
    check(body("anim 1", anims=["stand", "run"]) == 'me:play("run")', "an animation by the author's name")
    check(body('sound "ROAR"', sounds=["squeal", "roar"]) == 'me:sound("roar")', "its own sound by its name")
    c = C.convert("# head\n\n# of a\nstate a:\n    n = 0\n    goto a_on\n\nstate a_on:   # goes on\n    n = n + 1\n    if n > 5:\n        goto a\n", "e")
    check(c.lua == """-- head
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("e")
enemy.first = "a"
-- its own values (me.<name>) and what they start as
enemy.values = {n = 0}

-- of a
enemy.states.a = {
  on_enter = function(me)
    me.n = 0
  end,
  each_frame = function(me)             -- goes on
    me.n = me.n + 1
    if me.n > 5 then
      return "a"
    end
  end,
}
""" and c.states == [("a", "a", True), ("a_on", "a", False)] and c.values == [("n", "n", "whole+")], "a pair of states becomes one", c.lua)
    c = C.convert("state s:\n    move forward -2\n    goto s\n    turn\n", "e")
    check([n for n, _ in c.notes] == [2, 4], "notes: a speed below 0, lines that never ran", c.notes)
    for bad, line in (("state s:\n    jmp 5\n", 2), ('state s:\n    spawn "bat"\n', 2), ("state s:\n    goto t\n", 2)):
        try:
            C.convert(bad, "e")
            check(False, "refused: " + bad)
        except enemyai.ScriptError as e:
            check(e.line == line, ".refused with its line: " + bad.split("\n")[1], e)
    check([n for n, _ in C.base_settings("DLL_FCskl")] == ["Ledges"] and C.base_settings("..\\x") == [] and C.base_settings(None) == [], "a base's settings")
    for f in sorted(os.listdir(enemyai.PLACEMENT_DIR)):
        names = [n for n, _ in C.base_settings(f[:-5])]
        check(names and len(set(names)) == len(names), ".%s: its settings have names of their own" % f)


# ------------------------------------------------------------------------------------------------ the preview
def preview():
    src = m3.SCRIPT
    old = enemyai.simulate(enemyai.compile_script(src)[0], 20, 6, True)
    names = enemyai.compile_script(src)[1]["states"]
    c = C.convert(src, "snort")
    new = R.simulate(R.Script(c.lua, "snort"), 20, 6, True)
    to = {o: n for o, n, _ in c.states}
    a = [(t, x, y, to[names[s]], [e for e in ev], {k: v for k, v in d.items() if k != "pc"}) for t, x, y, s, ev, d in old]
    check(a == new["rows"] and new["stopped"] is None and 0 < new["steps"] < 2000, "the preview: Snort in the room as before, 20 seconds",
          next(((p, q) for p, q in zip(a, new["rows"]) if p != q), (len(a), len(new["rows"]))))
    r = R.simulate(R.Script('local e = hod.enemy("x")\nfunction e.states.s(me) me:turn() me:wait(1) me:jmp(3) end', "x"), 5)
    check(r["stopped"] == 1.0 and any("x:2" in ln and "did you mean me:jump?" in ln for ln in r["log"]), "a mistake stops it, with its line", r)
    r = R.simulate(R.Script('local e = hod.enemy("x")\nfunction e.states.s(me) me:say("h\u00e4 !") while true do end end', "x"), 5)
    check(r["stopped"] is not None and any("instruction budget" in ln for ln in r["log"]) and ("say", "h\u00e4 !") in r["rows"][0][4], "a loop without an end", r)
    for code, text in (("local e = = 1", "x:1: unexpected symbol"), ('local e = hod.enemy("y")', 'belongs to the enemy "x"')):
        try:
            R.simulate(R.Script(code, "x"), 1)
            check(False, "it does not load: " + code)
        except R.ScriptProblem as e:
            check(text in str(e), "it does not load: " + text, e)


def main(argv):
    n = int(argv[argv.index("--random") + 1]) if "--random" in argv else 300
    names = [a for i, a in enumerate(argv) if not a.startswith("--") and (i == 0 or argv[i - 1] != "--random")]
    rules()
    rows = [r for r in every_script() if not names or any(x in r[0] for x in names)]
    cs = cases(rows)
    try:
        R.exe()
    except R.RunError as e:
        print("skip the comparison and the preview: %s" % e)
    else:
        same(cs, "every AI in the repository", 6, 400)
        # (the comparison itself can fail: one number changed in one script)
        c = R.Case("changed", m3.SCRIPT)
        c.new.lua = c.new.lua.replace("me:wait(0.5)", "me:wait(0.52)", 1)
        check([ok for _, ok, _ in R.compare([c], 4, 300)] == [False], "a changed script is found")
        if not names or "random" in names:
            same(cases(randoms(n)), "random scripts", 3, 120)
        preview()
    print("%d failed" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
