"""The reference of an enemy's Lua script, from the engine's and the tools' own tables, and the guide's page.

  python tools/docs_ai_reference.py            writes
      docs/research/ENEMY_LUA_CALLS.md                    the reference: the only place that says what each call does
      docs/research/ai_reference/annex_ai_reference.html  the same, as the guide PDF's annex (tools/make_guide.py puts it in)
      docs/research/AI_SCRIPT_REFERENCE.md                the old AI language's words, each with its Lua
      tools/editor/static/enemy_guide.html                the page behind "Guide" on the AI page: docs/ENEMY_LUA_GUIDE.md
                                                          (written by hand) and the reference
  python tools/docs_ai_reference.py --check    builds in memory only and fails when a file is out of date

What a call does stands in hodlib/luaenemy.py DOCS (the "What can I write?" list shows the same words); names, limits, shots,
own attacks, modes and ready-made AIs come from the engine's table and hodlib/enemyai.py. What a copy of one of the game's
enemies does otherwise is COPIES below. A call without a text, a new mode or a new old word stops the build, so nothing can
go missing without a word.

Markup in the texts: `code`, **bold**, [text](link).
"""
import html
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from hodlib import customenemies as CE     # noqa: E402
from hodlib import enemyai as A            # noqa: E402
from hodlib import enemychecks             # noqa: E402
from hodlib import enemyclone as EC        # noqa: E402
from hodlib import enemylua                # noqa: E402
from hodlib import luaenemy as L           # noqa: E402

GUIDE = os.path.join(ROOT, "docs", "ENEMY_LUA_GUIDE.md")
OUT_CALLS = os.path.join(ROOT, "docs", "research", "ENEMY_LUA_CALLS.md")
OUT_ANNEX = os.path.join(ROOT, "docs", "research", "ai_reference", "annex_ai_reference.html")
OUT_OLD = os.path.join(ROOT, "docs", "research", "AI_SCRIPT_REFERENCE.md")
OUT_PAGE = os.path.join(ROOT, "tools", "editor", "static", "enemy_guide.html")
TITLE = "Everything an enemy's script can do"
FPS = 60


def title_of(base):
    return CE.BASE_GAME_TITLES.get(base, base)


def titles(bases):
    return ", ".join(title_of(b) for b in bases)


# ------------------------------------------------------------------------------------------------ copies of the game's enemies
# What a copy does otherwise than an enemy made from scratch: [(calls, text)]
COPIES = [
    ("walk_toward walk_away walk_forward go_home patrol fly_toward hover velocity stop",
     "With \"Its base's AI plus mine\" its own code moves it until your script gives its first order to move. From then on yours counts. "
     "The Creature is the only one that can be faster than 480 pixels a second."),
    ("gravity walls jump", "They do nothing on copies that have no collision of their own: %s. A copy of a flying DLC enemy gets a body for walls and jumps only "
                           "with `me:walls(true)`; say it in the open." % titles(CE.BASE_GAME_NO_COLLISION)),
    ("walls", "With \"Its base's AI plus mine\", `me:walls(false)` lets some sink into the floor or get stuck: the Axe Knight, the Minotaur, Yorick, the Mimic, the Dead "
              "Warrior, the Skeleton, Glasya Labolas, the Fleaman, the Cave Troll, Malachi and the Merman."),
    ("follow_path has_path", "Copies of the game's enemies, those of the DLCs too (OpenHoD only), but not of bosses. The path is one you draw on the Level Editor's Paths layer."),
    ("face turn", "Some never turn their picture, only the side they walk and shoot to: %s, %s." % (", ".join(EC.NO_FLIP.values()), ", ".join(A.BASEGAME_NO_TURN.values()))),
    ("play attack", "Animations have the names the page offers, or `animation_0`, `animation_1` and so on. With \"Its base's AI plus mine\" some ignore yours while their own "
                    "code waits for one of its animations. Legion shows none."),
    ("attack", "On a copy of a base-game enemy the boxes of the pictures themselves hurt, for as long as the animation runs."),
    ("attack_box attack_box_of_frame", "Copies of DLC enemies only. Copies of base-game enemies hurt with the boxes of their own pictures: use `me:attack`."),
    ("own_attack", "Copies of base-game enemies only, see \"Their own attacks\"."),
    ("own_state own_state_running form", "Only with \"Only my AI\", see \"Their own states\". `me:form` is R. The Count's alone."),
    ("setting", "The boxes and numbers the Level Editor shows for this enemy where you placed it, by the names they have there."),
    ("sound", "Bosses' copies can't have sounds of their own."),
]
# hodlib/enemyai.OWN_STATES' enemies: what each of their states is
OWN_STATE_DOC = [
    ("R. The Count", "1 he rises, 2 he teleports (choice: the column of his room, 16 pixels each), 3 he dashes back to an end of his room, 4 hellfire, 5 he turns into his true "
                     "form, 6 he hops (choice: the pattern, 0 to 4), 7 he leaps, 8 flame waves, 9 he charges, 10 his far spell. 6 to 10 need his true form, and 6, 7 and 9 the floor."),
    ("Chimyriad", "2 it rises to its height, 4 it glides (choice: the spot, 0 to 15), 5 it flips over, 6 it charges, 7 a stream of 13 shots (choice for 6 and 7: 1 the left wall "
                  "first, 0 the right). 4 to 7 only after 2."),
    ("R. Queen Medusa", "1 one round of her own attacks, 2 snakes and flight (choice: the direction in degrees, 0 right, 90 down), 4 she pauses (choice: 1 her next flight goes home)."),
    ("Ryukotsuki", "21 walk, 22 hop, 23 vanish (choice: the spot, 0 to 7), 24 fire breath, 3 the burst into his second form; in that form 61 walk, 62 high and 63 low fire breath, 7 the "
                   "burst into his third."),
]
MODES = {
    "original": ("Its base's own AI", "It acts like the enemy it is a copy of. No script runs."),
    "extend": ("Its base's AI plus mine", "Its own AI runs first in each frame, then your script. Good for one more attack now and then."),
    "replace": ("Only my AI", "Only your script runs. The enemy's own code still draws it, takes hits and lets it die."),
}


def doc(calls=None):
    """The reference as blocks: ("h2" | "h3" | "p", text), ("ul", [text]), ("table", heads, rows), ("pre", text)."""
    d = L.data()
    D = []
    add = lambda *b: D.append(b)   # noqa: E731
    texts = [n for _, rows in L.DOCS for n, _ in rows]
    if sorted(texts) != sorted(d["calls"]):
        raise SystemExit("docs_ai_reference: luaenemy.DOCS and the engine's calls differ: %s" % sorted(set(texts) ^ set(d["calls"])))
    unknown = {c for names, _ in COPIES for c in names.split()} - set(d["calls"])
    if unknown or set(MODES) != set(A.MODES):
        raise SystemExit("docs_ai_reference: bring COPIES and MODES up to date: %s" % (sorted(unknown) or A.MODES))
    if {n.split(" (")[0] for n, _ in OWN_STATE_DOC} != {_own_state_title(b) for b in A.OWN_STATES}:
        raise SystemExit("docs_ai_reference: bring OWN_STATE_DOC up to date: %s" % [_own_state_title(b) for b in A.OWN_STATES])

    add("p", "Lengths are pixels, speeds are pixels a second, times are seconds. Words in brackets `[ ]` can be left out. A call that gives \"yes / no\" goes into an `if`.")
    for group, rows in L.DOCS:
        add("h3", group)
        body = []
        for name, text in rows:
            c = d["calls"][name]
            gives = {"none": "", "yesno": "yes / no", "number": "a number", "text": "a text"}[c["returns"]]
            body.append(["`%s`" % L._signature(name, c), gives, re.sub(r"\s*(?:Lua only\.|WebAssembly: .*)", "", text)])   # (as scriptwords.py)
        add("table", ["Call", "Gives", "What it does"], body)
    add("h3", "Names and limits")
    add("ul", [
        "`to` is `\"player\"` or `\"home\"`, the place where the level put it. `side` is `\"player\"`, `\"away\"`, `\"left\"` or `\"right\"`.",
        "**The player** is always the nearest living one. The game tells an enemy of no other.",
        "**Animations, shots and sounds** of your enemy have the names you gave them on their tabs. In animation names all letters are small, and other signs become `_`: "
        "\"Bite 2\" is `\"bite_2\"`.",
        "**At most:** %d shots at once and %d in a second (`me:own_attack` counts too), %d sounds and voices at once and %d in a second, the same for effects. The rest is left out, and the "
        "call gives no. 480 pixels a second is the fastest the game moves an enemy." % ((A.SHOTS_PER_FRAME, A.SHOTS_PER_SECOND) + tuple(A.EXT_RATE)),
        "**A mistake that shows only while the script runs** switches the script of an enemy made from scratch off, until the game is started again: all enemies of that kind die as if beaten, also those that come later. The game's log names the state and the line.",
        "**Online** one player's PC decides which state an enemy goes into, and the others follow. Its values (`me.angry = true`: numbers, true and false, texts) go with it at each new state. "
        "A table in `me.something` and the script's own local variables stay on each PC: decide from the enemy's values, not from those.",
        "**From `hod`** an enemy's script has only: %s. What they do stands in the script API (`BEHAVIOUR_API_SPEC.md`)." % ", ".join("`hod.%s`" % s for s in d["hod"]),
        "**Lua itself** is all there, with `math`, `string` and `table`. There are no files, no `os` and no coroutines.",
        "**`pairs` has no fixed order.** It may go through one table in another order on each PC, so never let the order decide what the enemy does. For that use a list and `ipairs`, or `for i = 1, #list do`.",
    ])
    add("h3", "The game's own shots")
    add("p", "`me:shoot` takes these names, and those on your enemy's Shots tab. Each one of the game belongs to a DLC: a player without that DLC sees no shot.")
    by = {}
    for n in d["shots"]:
        by.setdefault(A.SHOTS[n][2], []).append('`"%s"`' % n)
    add("table", ["DLC", "Shots"], [[k, ", ".join(v)] for k, v in by.items()])
    add("ul", [
        "`\"ryukotsuki fan\"` and `\"ryukotsuki fan lead\"` always fly at 150 pixels a second, and bounce off walls and floors twice (on Hard three times).",
        "`\"ryukotsuki rock\"` and `\"oxocutioner pillar\"` are blades that fall on the player: for them `x` counts from the player.",
        "`\"oxocutioner soul\"` stays where it is.",
    ])
    add("h3", "What is different on a copy")
    add("p", "A copy of a base-game or DLC enemy can have a script too. With an older OpenHoD some lines run only in the preview: the page marks them. A mistake that shows only while the script runs ends the script alone: the copy goes on as the enemy it is a copy of. What such a copy does:")
    add("table", ["Choice on the page", "What runs", "Which enemies"], [
        [MODES[m][0], MODES[m][1], "every copy, except of the bosses %s" % titles(CE.BASE_GAME_BOSSES) if m != "replace" else
         "copies of DLC enemies, and of these base-game enemies: %s" % titles(CE.BASE_GAME_REPLACE)] for m in A.MODES])
    add("p", "What is different from an enemy made from scratch:")
    add("table", ["Calls", "On a copy"], [[", ".join("`me:%s`" % c for c in names.split()), text] for names, text in COPIES])
    add("h3", "Their own attacks")
    add("p", "`me:own_attack(1)` starts the first attack of the enemy it is a copy of, with its real shot. \"Plus mine only\" means: only with \"Its base's AI plus mine\". It does nothing "
             "while the enemy dies or that attack still runs.")
    rows = []
    for b, attacks in A.ATTACK_OWN.items():
        for i, a in enumerate(attacks, 1):
            start = a.get("start")
            text = a["what"][0].upper() + a["what"][1:] + "." + (" Beside its own AI it starts %s." % start if start else "")
            text = re.sub(r"`sound (\d+)`", r"`me:sound(\1)`", enemychecks.in_words(text)).replace(" (carrying)", "")
            rows.append([title_of(b) if i == 1 else "", "`me:own_attack(%d)`" % i, "both" if tuple(a["modes"]) == A.OWN_BOTH else "plus mine only", text])
    add("table", ["Enemy", "Call", "Works with", "What it does"], rows)
    add("p", "These have none: %s. Use `me:attack` or `me:shoot`." % titles(A.OWN_TOUCH))
    add("h3", "Their own states")
    add("p", "`me:own_state(number, choice)` lets these four do one of their own moves. The script goes on when it has ended. The preview can't show it: there it is over at once.")
    add("table", ["Enemy", "Numbers"], [list(r) for r in OWN_STATE_DOC])
    add("h3", "Ready-made AIs")
    add("p", "**Start from…** beside the tabs puts one of these into your enemy, as rules or as a state machine. You can then change it, there or in Lua.")
    groups = {"basic": "Basic", "enemy": "Like the game's enemies", "boss": "Like the game's bosses"}
    add("table", ["Name", "Kind", "What it does"],
        [[info.get("name", k), groups.get(info.get("group"), ""), enemychecks.in_words(what)] for k, (what, ai, info) in A.PRESETS.items()])
    add("h3", "The pages without code")
    add("ul", [
        "**Rules**, **State machine** and **Timeline** make a script too. \"The same in Lua\" shows it, and \"Change it in Lua\" goes on with it on the Script page.",
        "A script opens on one of them when the page can show all of it. If not, the page names the line, and your script stays as it is.",
        "The Timeline writes comments such as `-- timeline 1` and `-- block move` into the script. Keep them if you want to go back to it.",
    ])
    add("h3", "For makers of mods")
    add("ul", [
        "A mod of format 2 can bring an enemy made from scratch, with a script of its own: `HODMOD_REFERENCE_FOR_AI.md`, 9.0c.",
        "WebAssembly imports the same calls as `me_<call>`. Online its memory stays on each PC.",
        "It can raise the limits above for its enemy: %s. A box is there for one frame, so `attack_boxes_a_second` is for 60 frames: at 120 FPS a second has twice as many of them, at 30 half as many." % ", ".join("`%s`" % s for s in d["limits"]),
    ])
    return D


def _own_state_title(base):
    return {"DLL_FcDracula": "R. The Count", "DLL_FuRyukibi": "Chimyriad", "DLL_FCmedusa": "R. Queen Medusa", "DLL_Ryukotsu": "Ryukotsuki"}.get(base, base)


# ------------------------------------------------------------------------------------------------ the old language
OLD_LINES = [   # one of each: the converter writes the other side
    "move stop", "move toward player 1.5", "move away player 1", "move forward 1", "move home 1", "move patrol 1", "move fly toward player 1", "move hover 1", "move path 1",
    "gravity off", "walls off", "leash 200", "face player", "turn", "jump 48", "anim 1", "attack 2", "attack own 1", "own state 1", "form 2", "shoot \"axe\" speed 3 angle 20",
    "velocity 1, 0", "offset 0, 4", "opacity 50", "rotate 45", "scale 2", "show", "hide", "sound 98", "voice \"VX_PROS_ATK\"", "effect 2", "teleport 32, 0", "teleport home",
    "harmless on", "heal", "hitbox 8, -22, 48, -16", "hitbox frame 0", "say \"!\"", "wait 0.5"]
OLD_VALUES = ["distance(player)", "distance(home)", "dx(player)", "dy(player)", "dx(home)", "dy(home)", "facing_player", "on_ground", "wall_ahead", "ledge_ahead", "hp", "hp_percent", "time_in_state", "anim_done",
              "players", "vx", "vy", "frame_time", "hard_mode", "hit", "in_water", "sees_player", "has_path", "anim_frame", "room_left", "room_right", "own_running", "room", "room(player)",
              "chance(25)", "random(1, 3)", "randint(0, 3)"]
OLD_ONLY = {"spawn", "carrying", "placement"}   # (never worked; the Harpy's; named by its setting: said in the text)


def _lua_of(src):
    lua = enemylua.convert(src, "enemy", base="DLL_FcDracula" if re.search(r"own state|form ", src) else None).lua
    body = lua[lua.index("function(me)") + len("function(me)"):] if "function(me)" in lua else lua
    return [ln.strip() for ln in re.sub(r"(?m)^\s*--.*$", "", body).split("\n") if ln.strip() and ln.strip() not in ("end", "end,", "}")]


def old_words():
    said = set()
    for s in OLD_LINES:
        said.add(re.sub(r"^own state.*", "own", s).split()[0])
    bare = lambda names: {re.sub(r"\(.*", "", v) for v in names}   # noqa: E731
    missing = (set(A.ACTIONS) - said - OLD_ONLY) | (bare(list(A.SENSOR_IDS) + list(A.EXT_VALUES) + list(A._OWN_VALUE_WORDS)) - bare(OLD_VALUES) - OLD_ONLY)
    if missing:
        raise SystemExit("docs_ai_reference: the old words %s are in no list here" % sorted(missing))
    rows = [["`%s`" % s, "`%s`" % " ".join(_lua_of("state a:\n    %s\n" % s))] for s in OLD_LINES]
    vals = []
    for v in OLD_VALUES:
        line = next(ln for ln in _lua_of("state a:\n    if %s > 0.5:\n        turn\n" % v) if ln.startswith("if "))
        vals.append(["`%s`" % v, "`%s`" % re.sub(r"^\((.*) and 1 or 0\)$", r"\1", re.sub(r"\s*> 0\.5$", "", line[3:].rsplit(" then", 1)[0]))])
    D = [("p", "Before 2026-12-23 an enemy's AI was written in a language of the tools' own. It is gone from the pages: such an AI opens as Lua, and stays as it was until you change its text. "
               "This list is for reading old files. **What each call does stands in one place only: [ENEMY_LUA_CALLS.md](ENEMY_LUA_CALLS.md).** To learn it: [the guide](../ENEMY_LUA_GUIDE.md)."),
         ("ul", ["`hodtools enemy-script convert FILE.txt` turns a whole old script into Lua.",
                 "`state NAME:` is `enemy.states.NAME = function(me)`, `goto NAME` is `return \"NAME\"`, `every 2:` is `if me:every(2) then`, `#` is `--`.",
                 "Old speeds are pixels a frame, Lua's are pixels a second: times 60.",
                 "In the old language 0 counted as no, a value never set was 0, and dividing by 0 gave 0. The converter writes that out where it matters.",
                 "`placement(N)` is `me:setting(\"its name in the Level Editor\")`. `carrying` was the Harpy's only. `spawn` never worked."]),
         ("table", ["Old line", "In Lua"], rows), ("table", ["Old value", "In Lua"], vals)]
    return D


# ------------------------------------------------------------------------------------------------ Markdown and HTML
def md_cell(t):
    return str(t).replace("|", "\\|")


def to_md(D, title, note):
    out = ["<!-- %s -->" % note, "", "# " + title, ""]
    for b in D:
        if b[0] in ("h2", "h3"):
            out += ["#" * int(b[0][1]) + " " + b[1], ""]
        elif b[0] == "p":
            out += [b[1], ""]
        elif b[0] == "ul":
            out += ["- " + x for x in b[1]] + [""]
        elif b[0] == "table":
            out += ["| " + " | ".join(b[1]) + " |", "|" + "---|" * len(b[1])]
            out += ["| " + " | ".join(md_cell(c) for c in r) + " |" for r in b[2]] + [""]
    return "\n".join(out).replace("\n## ", "\n## ").rstrip("\n") + "\n"


def inline(t, link=lambda u: u):
    parts = re.split(r"(`[^`]+`)", t)
    for i, s in enumerate(parts):
        if i % 2:
            parts[i] = "<code>%s</code>" % html.escape(s[1:-1], quote=False)
            continue
        s = html.escape(s, quote=False)
        s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", lambda m: '<a href="%s">%s</a>' % (link(m.group(2)), m.group(1)), s)
        parts[i] = re.sub(r"\*([^*]+)\*", r"<i>\1</i>", s) if "**" not in s else s
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", "".join(parts))


def anchor(t):
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-") or "x"


def to_html(D, link=lambda u: u, cls=""):
    out = []
    for b in D:
        if b[0] in ("h2", "h3"):
            out.append('<%s id="%s">%s</%s>' % (b[0], anchor(b[1]), inline(b[1]), b[0]))
        elif b[0] == "p":
            out.append("<p>%s</p>" % inline(b[1], link))
        elif b[0] == "ul":
            out.append("<ul>\n%s\n</ul>" % "\n".join("<li>%s</li>" % inline(x, link) for x in b[1]))
        elif b[0] == "table":
            out.append("<table%s>\n<tr>%s</tr>\n%s\n</table>" % (cls, "".join("<th>%s</th>" % inline(h) for h in b[1]),
                                                                 "\n".join("<tr>%s</tr>" % "".join("<td>%s</td>" % inline(str(c), link) for c in r) for r in b[2])))
    return "\n".join(out)


def annex(D):
    flat = lambda u: "#"   # noqa: E731  (no links in the PDF)
    body = re.sub(r'<a href="#">([^<]*)</a>', r"\1", to_html(D, flat, ' class="tight"'))
    body = re.sub(r' id="[^"]*"', "", body)
    return ("<!-- Annex: %s: made by tools/docs_ai_reference.py; edit that script or hodlib/luaenemy.py, not this file -->\n<section>\n"
            '<h2 style="break-before: page">Annex: %s</h2>\n%s\n</section>\n' % (TITLE, TITLE, body))


# ------------------------------------------------------------------------------------------------ the guide's page
_WORDS = re.compile(r"(--[^\n]*)|(\"[^\"\n]*\")|\b(and|do|else|elseif|end|false|for|function|if|in|local|nil|not|or|repeat|return|then|true|until|while)\b|\b(\d+(?:\.\d+)?)\b|((?<=:)\w+(?=\())")


def colours(src):
    out, at = [], 0
    for m in _WORDS.finditer(src):
        k = next(i for i in range(1, 6) if m.group(i) is not None)
        out += [html.escape(src[at:m.start()], quote=False), '<i class="%s">%s</i>' % ("cskNf"[k - 1].lower(), html.escape(m.group(0), quote=False))]
        at = m.end()
    return "".join(out) + html.escape(src[at:], quote=False)


def guide_blocks(text):
    """The guide's Markdown as blocks: those of doc(), and ("lua", kind, source), ("quote", text), ("img", alt, path), ("ol", [text]).
    Anything else in it stops the build."""
    out, lines, i = [], text.split("\n"), 0
    while i < len(lines):
        ln = lines[i]
        if not ln.strip():
            i += 1
            continue
        m = re.match(r"(#{1,3}) (.*)", ln)
        if m:
            out.append(("h%d" % len(m.group(1)), m.group(2)))
            i += 1
        elif ln.startswith("```"):
            k = lines.index("```", i + 1)
            w = ln[3:].split()
            if w[:1] != ["lua"] or w[1:] not in ([], ["state"], ["wrong"]):
                raise SystemExit("the guide: %r is no kind of script" % ln)
            out.append(("lua", (w + [""])[1], "\n".join(lines[i + 1:k]) + "\n"))
            i = k + 1
        elif ln.startswith("!["):
            m = re.fullmatch(r"!\[([^\]]*)\]\(([^)]+)\)", ln)
            out.append(("img", m.group(1), m.group(2)))
            i += 1
        elif re.match(r"(- |\d+\. |> )", ln):
            kind, pat = ("ul", r"- ") if ln[0] == "-" else ("quote", r"> ") if ln[0] == ">" else ("ol", r"\d+\. ")
            items = []
            while i < len(lines) and re.match(pat, lines[i]):
                items.append(re.sub("^" + pat, "", lines[i]))
                i += 1
            out.append((kind, items if kind != "quote" else " ".join(items)))
        elif ln[0] in "|<":
            raise SystemExit("the guide: line %d is something this script doesn't know" % (i + 1))
        else:
            k = i
            while i < len(lines) and lines[i].strip() and not re.match(r"(#|```|!\[|- |\d+\. |> )", lines[i]):
                i += 1
            out.append(("p", " ".join(lines[k:i])))
    return out


STYLE = """:root { color-scheme: dark; } * { box-sizing: border-box; }
body { margin: 0; background: #14161c; color: #dfe3ea; font: 16px/1.6 "Segoe UI", system-ui, sans-serif; }
.wrap { display: grid; grid-template-columns: 250px minmax(0, 1fr); max-width: 1320px; margin: 0 auto; }
nav { position: sticky; top: 0; align-self: start; max-height: 100vh; overflow: auto; padding: 22px 14px; font-size: 13.5px; line-height: 1.4; }
nav a { display: block; color: #aeb7c6; text-decoration: none; padding: 3px 6px; border-radius: 4px; } nav a.sub { padding-left: 18px; font-size: 12.5px; } nav a:hover { background: #232733; color: #fff; }
main { padding: 12px 28px 80px; min-width: 0; } main > p, main > ul, main > ol { max-width: 780px; }
h1 { font-size: 30px; line-height: 1.25; } h2 { font-size: 23px; margin: 46px 0 10px; padding-top: 12px; border-top: 1px solid #2c3140; } h3 { font-size: 17.5px; margin: 30px 0 8px; }
a { color: #58c9b0; } code { font: 14px Consolas, "Cascadia Mono", monospace; background: #222633; padding: 1px 5px; border-radius: 4px; }
.lua { position: relative; max-width: 780px; margin: 12px 0; } .lua pre { margin: 0; padding: 12px 16px; background: #1b1e27; border: 1px solid #2c3140; border-radius: 6px; overflow: auto; font: 14px/1.5 Consolas, "Cascadia Mono", monospace; tab-size: 2; }
.lua button { position: absolute; top: 8px; right: 8px; font: 12px "Segoe UI", sans-serif; background: #2a3040; color: #dfe3ea; border: 1px solid #3a4256; border-radius: 4px; padding: 3px 10px; cursor: pointer; } .lua button:hover { background: #38405a; }
.lua.wrong pre { border-left: 4px solid #b3364a; } .lua i { font-style: normal; } .lua .c { color: #8a96a8; font-style: italic; } .lua .s { color: #9ccf8f; } .lua .k { color: #c792ea; } .lua .n { color: #e3b169; } .lua .f { color: #7fb8ff; }
blockquote { max-width: 780px; margin: 8px 0 22px; padding: 6px 12px; border-left: 4px solid #e05068; background: #1d2029; font-size: 14.5px; }
img { max-width: 100%; border: 1px solid #2c3140; border-radius: 6px; margin: 10px 0; }
table { border-collapse: collapse; font-size: 14px; margin: 8px 0 18px; } th, td { text-align: left; vertical-align: top; padding: 5px 10px; border: 1px solid #2c3140; } th { background: #1d2029; }
@media (max-width: 900px) { .wrap { display: block; } nav { position: static; max-height: none; } }
"""
SCRIPT = """document.addEventListener('click', async (ev) => {
  const b = ev.target.closest('.lua button'); if (!b) return;
  const t = b.parentNode.querySelector('pre').textContent;
  try { await navigator.clipboard.writeText(t); } catch (e) {
    const a = document.createElement('textarea'); a.value = t; document.body.appendChild(a); a.select(); document.execCommand('copy'); a.remove();
  }
  b.textContent = 'Copied'; setTimeout(() => { b.textContent = 'Copy'; }, 1500);
});"""


def page(guide, D):
    def link(u):
        return "#" + anchor(TITLE) if u.endswith("ENEMY_LUA_CALLS.md") else u
    nav, out = [], []
    for b in guide_blocks(guide) + [("h2", TITLE)] + D:
        if b[0] in ("h2", "h3"):
            nav.append('<a%s href="#%s">%s</a>' % (' class="sub"' if b[0] == "h3" else "", anchor(b[1]), re.sub(r"<[^>]+>", "", inline(b[1]))))
        if b[0] == "h1":
            title = b[1]
            out.append("<h1>%s</h1>" % inline(b[1]))
        elif b[0] == "lua":
            out.append('<div class="lua%s"><pre>%s</pre>%s</div>' % (" " + b[1] if b[1] else "", colours(b[2]), "" if b[1] == "wrong" else '<button type="button">Copy</button>'))
        elif b[0] == "img":
            name = b[2].split("/static/", 1)[1]
            out.append('<a href="%s"><img src="%s" alt="%s" loading="lazy"></a>' % (name, name, html.escape(b[1])))
        elif b[0] == "quote":
            out.append("<blockquote>%s</blockquote>" % inline(b[1], link))
        elif b[0] == "ol":
            out.append("<ol>\n%s\n</ol>" % "\n".join("<li>%s</li>" % inline(x, link) for x in b[1]))
        else:
            out.append(to_html([b], link))
    return ('<!doctype html>\n<!-- Made by tools/docs_ai_reference.py from docs/ENEMY_LUA_GUIDE.md and hodlib/luaenemy.py; edit those, not this file -->\n<html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n<title>%s</title>\n<style>\n%s</style></head>\n<body><div class="wrap">\n<nav>\n%s\n</nav>\n<main>\n%s\n</main></div>\n'
            "<script>\n%s\n</script></body></html>\n" % (html.escape(title), STYLE, "\n".join(nav), "\n".join(out), SCRIPT))


def files():
    with open(GUIDE, encoding="utf-8") as f:
        guide = f.read()
    D = doc()
    ids = [anchor(b[1]) for b in guide_blocks(guide) + [("h2", TITLE)] + D if b[0] in ("h2", "h3")]
    twice = {i for i in ids if ids.count(i) > 1}
    if twice:
        raise SystemExit("docs_ai_reference: two headings of one name: %s" % sorted(twice))
    made = "Made by tools/docs_ai_reference.py; edit that script or tools/hodlib/luaenemy.py, not this file"
    intro = [("p", "For looking things up. To learn it step by step: [Make your own enemy with Lua](../ENEMY_LUA_GUIDE.md).")]
    return [(OUT_CALLS, to_md(intro + D, TITLE, made)), (OUT_ANNEX, annex(D)), (OUT_OLD, to_md(old_words(), "The old AI language and its Lua", made)), (OUT_PAGE, page(guide, D))]


def main(argv):
    stale = []
    for path, text in files():
        try:
            with open(path, encoding="utf-8", newline="") as f:
                same = f.read().replace("\r\n", "\n") == text
        except OSError:
            same = False
        if same:
            continue
        stale.append(os.path.relpath(path, ROOT))
        if "--check" not in argv:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            print("wrote", stale[-1])
    if "--check" in argv and stale:
        print("docs_ai_reference: out of date: %s (run python tools/docs_ai_reference.py)" % ", ".join(stale))
        return 1
    print("docs_ai_reference: up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
