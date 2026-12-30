"""The guide for an enemy's Lua script (docs/ENEMY_LUA_GUIDE.md) says true things: every script in it is checked and run in
the preview's room by the game's own script engine, and does what the text beside it says; every mistake in it gives the
message that stands under it; the pages made from it and from the calls are up to date. The mod reference's and the
walkthrough's scripts are checked and run too.

    py -3 tools/hodlib/test_enemy_guide.py
"""
import html
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path[:0] = [TOOLS]

import docs_ai_reference as R   # noqa: E402
from hodlib import aiscenarios, enemychecks, enemylua, enemyrun, library, luaenemy, soundnames   # noqa: E402

FAILS = []
ANIMS = ["stand", "walk", "bite"]
STATE = 'local enemy = hod.enemy("my_enemy")\nenemy.states.answer = function(me)\n%send\n'


def check(ok, what, more=""):
    print(("ok   " if ok else "FAIL ") + what + ("" if ok or more == "" else "\n     " + str(more)[:1200]))
    if not ok:
        FAILS.append(what)


def read(*path):
    with open(os.path.join(ROOT, *path), encoding="utf-8") as f:
        return f.read()


def problems(src, name="my_enemy", anims=ANIMS, base=None):
    kind = luaenemy.Kind(name, anims, [], [], soundnames.known(), [])
    return enemychecks.check(src, kind, base)


class Run:
    """10 seconds of a script in the preview's flat room, 240 pixels from the player, as the page does it."""
    def __init__(self, src, name="my_enemy", anims=ANIMS, scenario="flat", distance=240, seconds=10.0, **more):
        ch = aiscenarios.character(None)
        room = aiscenarios.build(scenario, distance, None)
        n = range(len(anims))
        world = dict(room=room, x=float(room["enemy"]["x"]), player_x=float(room["player"]["x"]), box=[-8, -30, 8, 1], player_box=ch["box"], face=room["face"],
                     half_width=8, loops={i: int(anims[i] != "bite") for i in n}, anim_lengths={i: 30 for i in n}, start_anim=0, keep_loop=True, attack_keeps=True)
        world.update(more)
        self.r = enemyrun.simulate(enemyrun.Script(src, name, anims), seconds, every=1, **world)
        self.rows = self.r["rows"]
        if not self.rows:   # (turned off in its first frame: the script's own words, not an IndexError)
            raise AssertionError("the script stopped at once: %s" % "; ".join(map(str, self.r["log"])))
        self.player = float(room["player"]["x"])
        self.start = self.rows[0][1:3]
        self.states = []
        for row in self.rows:
            if self.states[-1:] != [row[3]]:
                self.states.append(row[3])
        self.events = [(row[0],) + tuple(e) for row in self.rows for e in row[4]]

    def of(self, kind):
        return [e for e in self.events if e[1] == kind]

    x = property(lambda self: [r[1] for r in self.rows])
    y = property(lambda self: [r[2] for r in self.rows])
    near = property(lambda self: min(abs(x - self.player) for x in self.x))
    rises = property(lambda self: max(self.start[1] - y for y in self.y))
    moved = property(lambda self: max(self.x) - min(self.x))


def jumps(r):   # how often it leaves the floor
    up = [y < r.start[1] - 3 for y in r.y]
    return sum(b and not a for a, b in zip(up, up[1:]))


def speed(r, a, b):   # pixels a second between two times
    at = {round(row[0], 2): row[1] for row in r.rows}
    t = sorted(at)
    p, q = (min(t, key=lambda v: abs(v - x)) for x in (a, b))
    return abs(at[q] - at[p]) / (q - p)


# What each script has to do, by its heading (its place in the guide)
WANT = {
    "Step 1: an enemy that stands there": lambda r: r.moved < 1 and r.states == ["stand"],
    "Step 2: it walks up and down": lambda r: 35 < speed(r, 0.5, 1.5) < 45,
    "Step 3: it notices the player": lambda r: r.states == ["walk", "notice"] and r.of("say") and 150 < r.near < 170,
    "Step 4: it runs after the player": lambda r: r.states[:3] == ["walk", "notice", "chase"] and r.near < 10,
    "Step 5: it attacks": lambda r: r.states[:4] == ["walk", "chase", "attack", "chase"] and 15 < r.rises < 25 and r.near < 25,
    "Step 6: it shoots": lambda r: r.states[:3] == ["walk", "chase", "attack"] and r.of("shoot") and r.of("shoot")[0][2].endswith(":bone") and r.of("shoot")[0][3:5] == (3.0, 30.0),
    "Step 7: it shows its animations": lambda r: "attack" in r.states and [e for e in r.of("anim") if e[2] == 1] and [e for e in r.of("attack") if e[2] == 2] and len(r.of("anim")) < 40,
    "… make it jump now and then?": lambda r: 1 <= jumps(r) <= 9 and 43 < r.rises < 53,
    "… make it jump over walls?": lambda r: r.near < 10,
    "… do something every few seconds?": lambda r: r.moved < 1,
    "… wait a different time each time?": lambda r: jumps(r) >= 3 and r.rises > 25,
    "… shoot three shots at once?": lambda r: len(r.of("shoot")) == 15 and {e[4] for e in r.of("shoot")} == {25.0, 0.0, -25.0},
    "… shoot right at the player?": lambda r: len(r.of("shoot")) == 5 and all(-10 < e[4] < 10 for e in r.of("shoot")),
    "… make it fly?": lambda r: r.near < 10 and r.rises > 1,
    "… keep it near its place?": lambda r: 90 < max(abs(x - r.start[0]) for x in r.x) <= 121,
    "… make it walk to one end and stay there?": lambda r: 113 < abs(r.x[-1] - r.start[0]) <= 121 and r.x[-1] == r.x[-60],
    "… make it run away when I come close?": lambda r: abs(r.x[-1] - r.player) > 115,
    "… let it attack only when it can see me?": lambda r: len(r.of("shoot")) == 5,
    "… make it react when I hit it?": lambda r: r.moved > 100 and jumps(r) == 0,
    "… make it angry when it has little HP?": lambda r: r.states == ["calm"] and r.near < 10,
    "… let it count or remember something?": lambda r: r.states[:3] == ["hop", "rest", "hop"] and jumps(r) >= 5,
    "… do something only once?": lambda r: len(r.of("say")) == 1,
    "… make it vanish and come back behind me?": lambda r: any(abs(abs(x - r.player) - 60) < 3 for x in r.x),
    "… make a ghost?": lambda r: r.near < 10,
    "… play a sound?": lambda r: len([e for e in r.events if "sound" in str(e[1])]) == 3,
    "… make it harder on Hard?": lambda r: 55 < speed(r, 0.5, 1.5) < 65,
    "… make it bigger or smaller?": lambda r: r.moved > 100,
}
# more runs of some: (heading, what, how, what then holds)
MORE = [
    ("Step 2: it walks up and down", "turns where the floor ends", dict(scenario="pit", seconds=20.0), lambda r: max(r.y) - min(r.y) < 4 and len({a < b for a, b in zip(r.x, r.x[1:]) if a != b}) == 2),
    ("… make it jump over walls?", "a wall between them", dict(scenario="wall"), lambda r: jumps(r) >= 1),
    ("… let it attack only when it can see me?", "the preview sees through walls, as the guide says", dict(scenario="wall"), lambda r: len(r.of("shoot")) == 5),
    ("… make it run away when I come close?", "from close by", dict(distance=60), lambda r: r.near < 70 and abs(r.x[-1] - r.player) > 115),
    ("… make it vanish and come back behind me?", "to the other side", {}, lambda r: min(r.x) < r.player < max(r.x)),
    ("… make it harder on Hard?", "faster on Hard", dict(hard_mode=True), lambda r: 95 < speed(r, 0.5, 1.5) < 105),
]


def main():
    if not any(soundnames.names()):   # (paths.json in a fresh worktree, say: scripts with a sound can't run, the reference can't list them)
        print("FAIL the game's sound names can't be read: no game files at %s (HOD_PATHS_JSON or paths.json)" % library.GAME_DATA)
        return 1
    check(R.main(["--check"]) == 0, "the reference, the guide's page, the annex and the old words' list are up to date")
    blocks = R.guide_blocks(read("docs", "ENEMY_LUA_GUIDE.md"))
    scripts, wrong, head = {}, 0, ""
    for i, b in enumerate(blocks):
        if b[0] in ("h2", "h3"):
            head = b[1]
        elif b[0] == "img":
            path = os.path.normpath(os.path.join(ROOT, "docs", b[2]))
            check(os.path.isfile(path), "the picture is there: " + os.path.basename(path))
        elif b[0] == "lua" and b[1] == "wrong":
            wrong += 1
            said = blocks[i + 1][1] if blocks[i + 1][0] == "quote" else "(nothing under it)"
            got = ["%s, line %d: %s" % ({"error": "Mistake", "warning": "Look at this"}[p.level], p.line, p.text) for p in problems(b[2].rstrip("\n"))]   # (as it is copied from the page)
            check(said in got, "the page says: " + said, got)
        elif b[0] == "lua":
            check(head not in scripts, "one script under " + head)
            scripts[head] = b[2] if b[1] != "state" else STATE % "".join("  %s\n" % ln if ln else "\n" for ln in b[2].rstrip("\n").split("\n"))
    check(wrong >= 8 and set(scripts) == set(WANT), "each script has its test here", set(scripts) ^ set(WANT))
    for head, src in scripts.items():
        got = problems(src)
        check(not got, "nothing wrong with: " + head, got)
        r = Run(src)
        if r.r["stopped"] is not None:
            check(False, "it runs: " + head, r.r["log"])
        elif head in WANT:
            check(WANT[head](r), "it does what it says: " + head, (r.states[:8], "near %.0f, up %.0f, moved %.0f, jumps %d" % (r.near, r.rises, r.moved, jumps(r)), r.events[:12]))
    for head, what, how, want in MORE:
        r = Run(scripts[head], **how)
        check(r.r["stopped"] is None and want(r), "%s (%s)" % (head, what), (r.states[:8], "near %.0f, up %.0f, moved %.0f, jumps %d" % (r.near, r.rises, r.moved, jumps(r)), r.events[:8]))
    hurt = scripts["… make it angry when it has little HP?"].replace("me:hp_percent()", "(100 - me:time_in_state() * 20)")
    check(Run(hurt).states == ["calm", "angry"], "angry: once its HP is low")

    # the names the guide uses for the page's buttons and tabs
    page = read("tools", "editor", "static", "enemies.html") + read("tools", "editor", "static", "enemies_script.js")
    for word in ("Start from an example…", "What can I write?", "Sounds…", "Show its states", "Run again", "Preview in game", "My AI", "from box 0", "New enemy", "From scratch", "Preview only"):
        check(word in page and word in read("docs", "ENEMY_LUA_GUIDE.md"), "on the page and in the guide: " + word)
    check('href="/static/enemy_guide.html"' in page, "the AI page leads to the guide")

    # the other places with a script
    ref = read("docs", "HODMOD_REFERENCE_FOR_AI.md").replace("\r\n", "\n")
    src = re.search(r"### 9\.0c.*?```lua\n(.*?)```", ref, re.S).group(1)
    check(not problems(src, "snort"), "the mod reference's script", problems(src, "snort"))
    r = Run(src, "snort", distance=100)
    check(r.r["stopped"] is None and "bite" in r.states and r.of("attack"), "it runs and bites", (r.states[:5], r.r["log"]))
    chapter = html.unescape(re.search(r"<pre[^>]*>(-- Speeds.*?)</pre>", read("docs", "research", "new_enemy_walkthrough", "guide_chapter.html"), re.S).group(1))
    walk = re.search(r"```lua\n(.*?)```", read("docs", "research", "NEW_ENEMY_WALKTHROUGH.md"), re.S).group(1)
    check(chapter.strip() in walk, "the walkthrough has the same script in both places")
    anims = enemylua.base_anims("DLL_FCfishman")
    check(not problems(walk, "wickwalker", anims, "DLL_FCfishman"), "the walkthrough's script", problems(walk, "wickwalker", anims, "DLL_FCfishman"))
    r = Run(walk, "wickwalker", anims or ["animation_0", "animation_1", "animation_2"])
    check(r.r["stopped"] is None and "spit" in r.states and r.of("shoot"), "it runs and spits", (r.states[:6], r.r["log"]))
    print("%d failed" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
