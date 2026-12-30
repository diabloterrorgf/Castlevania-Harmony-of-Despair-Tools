"""Everything the tools can say about an enemy's Lua script before it runs (T-em-script-enemies step 4). One entry for all of
them: the Enemy Maker's page, exports and installs, `hodtools enemy-script`.

    check(src, kind, base=None, mode="replace", gravity=None) -> [luaenemy.Problem(line, "error" | "warning", text)]

In this order: the engine's own Lua reader (luacheck.py; without it luaast.py's), then names and states (luaenemy.py), then
what the base of a copied enemy can't do or does otherwise. Those last rules are the old language's own (hodlib/enemyai.py):
its functions take either the old text or, from calls_of() here, the neutral list of what a script calls, so both languages
share one set of rules. An "error" means the script won't run as written; the text needs no knowledge of the engine."""
import collections
import re
import sys

from . import enemyai, luaast, luacheck, luaenemy, soundnames
from .luaenemy import Problem

# One call on the enemy. args: numbers and texts as they stand there, None for what is worked out; when: "frame" it runs in
# every frame of its state, "loop" again and again in one frame, "" neither
Call = collections.namedtuple("Call", "line name args when")

MOVES = {"walk_toward": 1, "walk_away": 1, "walk_forward": 0, "go_home": 0, "patrol": 0, "fly_toward": 1}   # (its speed's place)
TARGET = ("walk_toward", "walk_away", "go_home", "fly_toward")
SHOT_LOOP = ("me:shoot in a loop without a me:wait: an enemy fires at most %d shots a frame and %d a second, the rest are left out; put a "
             "me:wait in the loop")
SHOT_FAR = "me:%s: a shot starts at most 512 pixels from its enemy (x and y), so this one is always left out"
SHOT_FRAME = "me:shoot in every frame: an enemy fires at most %d shots a second, the rest are left out; put it in an `if me:every(1) then`"
SPEED = "me:%s with %s: the game moves an enemy at most 480 pixels a second, so it goes no faster than that"
# The old rules' words -> a script's. In this order
WORDS = (
    (r"^form: ", "me:form: "), (r"^hitbox: ", "me:attack_box: "), (r"^move path: ", "me:follow_path: "), (r"^jump (\S+): ", r"me:jump(\1): "),
    (r"^own state (\d+): ", r"me:own_state(\1): "), (r"^own state: ", "me:own_state: "), (r"^attack own (\d+): ", r"me:own_attack(\1): "),
    (r"^attack own: ", "me:own_attack: "), (r"^(face|turn|anim|attack): ", lambda m: "me:%s: " % {"anim": "play"}.get(m.group(1), m.group(1))),
    (r"`?move stop`?, `?move hover`?, `?move home`? or `?move fly toward player`?", "me:stop, me:hover, me:go_home or me:fly_toward"),
    (r"face player and move toward / away / home / fly toward", "me:face(\"player\"), me:walk_toward, me:walk_away, me:go_home and me:fly_toward"),
    (r"\(if wall_ahead: turn\)", "(if me:wall_ahead() then me:turn() end)"),
    (r"`anim` / `attack N`|`anim` and `attack N`|`anim` or `attack N`", "me:play and me:attack"), (r"`anim`", "me:play"), (r"use shoot or attack N", "use me:shoot or me:attack"),
    (r"`attack N`", "me:attack"), (r"`attack own`|attack own", "me:own_attack"), (r"`jump`", "me:jump"), (r"own state (\d+)", r"me:own_state(\1)"),
    (r"`walls off`|walls off", "me:walls(false)"), (r"gravity off", "me:gravity(false)"), (r"`own state`", "me:own_state"), (r"the HoD proxy", "the game"))


def in_words(text):
    for a, b in WORDS:
        text = re.sub(a, b, text)
    return text


def _number(e):
    if e.kind == "Num":
        v = luaast.number(e.value)
        return v if abs(v) < 1e15 else None
    if e.kind == "Un" and e.op == "-":
        n = _number(e.a)
        return None if n is None else -n
    if e.kind == "Paren":
        return _number(e.a)
    if e.kind == "Bin" and e.op in ("*", "/", "+", "-"):   # (3.33 * 60)
        a, b = _number(e.a), _number(e.b)
        if a is None or b is None or (e.op == "/" and b == 0):
            return None
        return None if abs(a) > 1e9 or abs(b) > 1e9 else {"*": a * b, "/": a / b if b else 0, "+": a + b, "-": a - b}[e.op]
    return None


def _value(e):
    if e.kind == "Table":   # (a call's options: what is written in it)
        return {k.value: _value(v) for k, v in e.items if k is not None and k.kind == "Str"}
    return e.value if e.kind == "Str" else True if e.kind == "True" else False if e.kind == "False" else _number(e)


def calls_of(src):
    """[Call] of what the states of a script (and the helpers they hand the enemy to) do, in the order of the lines.
    LuaError: Lua can't read it."""
    c = luaenemy._Check(src, luaenemy.Kind())
    c.run()
    me = c.find_me() if c.enemy is not None else set()
    repeats = {id(f) for _, fns in c.states.values() for f in fns}
    once = set()   # (on_enter: it runs one time)
    for n in c.nodes:
        if n.kind == "Table":
            for key, f in n.items:
                if key is not None and key.kind == "Str" and key.value == "on_enter":
                    f = c.funcs.get(f.var) if f.kind == "Name" else f
                    once.add(id(f))
    out = []

    def waits(body):
        """A me:wait of this block's own, or a way out of the state in it: what stands in it does not run each frame."""
        for n in body:
            m = n.call if n.kind == "CallStat" else None
            if m is not None and m.kind == "Method" and m.name in ("wait", "own_state") and m.obj.kind == "Name" and m.obj.var in me:
                return True
        return False

    def look(n, when, loop):
        if n.kind == "Method" and n.obj.kind == "Name" and n.obj.var in me:
            out.append(Call(n.line, n.name, [_value(a) for a in n.args], "loop" if loop else when))
        if n.kind == "Call" and n.fn.kind == "Name" and n.fn.var.name == "numbered" and len(n.args) == 3 and n.args[1].kind == "Str":
            out.append(Call(n.line, n.args[1].value, [None], "loop" if loop else when))   # (enemylua.py's helper)
        if n.kind == "Func":
            inside = "frame" if id(n) in repeats and id(n) not in once else ""
            if inside and (waits(n.body) or any(x.kind == "Return" and x.values for x in n.body)):
                inside = ""
            return block(n.body, inside, False)
        if n.kind in ("While", "Repeat"):
            look(n.cond, when, loop)
            return block(n.body, "", not any(m.kind == "Method" and m.name in ("wait", "own_state") for m in walk_all(n.body)))
        if n.kind == "If":
            for cond, body in n.arms:
                w = when
                if cond is not None:
                    look(cond, when, loop)
                    if any(m.kind == "Method" and m.name == "every" and m.args and _number(m.args[0]) != 0 for m in luaast.walk([cond])):
                        w = ""
                block(body, w, loop)
            return None
        for x in luaast.children(n):
            look(x, when, loop)

    def block(body, when, loop):
        if when and waits(body):
            when = ""
        for n in body:
            look(n, when, loop)

    def walk_all(body):
        return luaast.walk(body)
    block(c.body, "", False)
    return sorted(out, key=lambda x: x.line)


def _text(v):
    return "%g" % v


def base_rules(calls, base=None, mode="replace", gravity=None, limits=None):
    """[Problem] of the rules about the base of a copy (None: an enemy made from scratch), from the neutral list."""
    out = []

    def add(level, texts):
        for t in texts:
            m = re.match(r"line (\d+): (.*)", t, re.S)
            out.append(Problem(int(m.group(1)) if m else 0, level, in_words(m.group(2) if m else t)))
    said = set()
    for c in calls:
        if c.name in ("shoot", "shoot_later"):
            where = c.args[-1] if c.args and isinstance(c.args[-1], dict) else {}
            if any(isinstance(where.get(k), float) and abs(where[k]) > 512 for k in ("x", "y")):
                out.append(Problem(c.line, "warning", SHOT_FAR % c.name))
        if c.name in ("shoot", "shoot_later") and c.when and c.line not in said:
            said.add(c.line)
            second = (limits or {}).get("shots_a_second", enemyai.SHOTS_PER_SECOND)
            if c.when == "loop":
                out.append(Problem(c.line, "warning", SHOT_LOOP % ((limits or {}).get("shots_a_frame", enemyai.SHOTS_PER_FRAME), second)))
            elif second < 60:   # (more: a shot in every frame is what it asked for)
                out.append(Problem(c.line, "warning", SHOT_FRAME % second))
    uses = []
    from .customenemies import BASE_GAME, BASE_GAME_NO_STEP_CAP
    for c in calls:
        v = c.args[MOVES[c.name]] if c.name in MOVES and len(c.args) > MOVES[c.name] else None
        if isinstance(v, float) and abs(v) > 480 and base not in BASE_GAME_NO_STEP_CAP:
            out.append(Problem(c.line, "warning", SPEED % (c.name, _text(v))))
        if c.name == "jump" and c.args and isinstance(c.args[0], float):
            uses.append((c.line, "jump", _text(c.args[0])))
    add("warning", enemyai.move_warnings("", base, gravity, mode, uses))
    if not base:
        return sorted(out, key=lambda p: p.line)
    own = [(int(c.args[0]), c.line) for c in calls if c.name == "own_attack" and c.args and isinstance(c.args[0], float)]
    lines = {n: [c.line for c in calls if c.name in names] for n, names in
             (("path", ("follow_path",)), ("form", ("form",)), ("box", ("attack_box", "attack_box_of_frame")))}
    add("error", enemyai.attack_own_errors(own, base, mode))
    add("error", enemyai.path_errors(lines["path"], base) + enemyai.form_errors(lines["form"], base) + enemyai.hitbox_errors(lines["box"], base))
    add("error", enemyai.own_state_errors([(int(c.args[0]), c.line) for c in calls if c.name == "own_state" and c.args and isinstance(c.args[0], float)], base, mode))
    words = {"face": "face", "turn": "turn", "play": "anim", "attack": "attack"}
    add("warning", enemyai.turn_warnings("", base, [(c.line, words[c.name]) for c in calls if c.name in words]))
    if base in BASE_GAME:
        names = {c.name for c in calls}
        facts = {"collision": names & {"walls", "gravity", "jump"}, "move": names & (set(MOVES) | {"jump", "follow_path"}), "anim": names & {"play", "attack"},
                 "target": names & set(TARGET) or any(c.name == "face" and c.args[:1] in (["player"], ["away"]) for c in calls),
                 "walls_off": any(c.name == "walls" and c.args[:1] == [False] for c in calls)}
        add("warning", enemyai.basegame_warnings("", base, mode, {k for k, v in facts.items() if v}, own))
    return sorted(out, key=lambda p: p.line)


USAGE = """hodtools enemy-script check FILE.lua [--base NAME]     what is wrong with an enemy's script, a line each
hodtools enemy-script convert FILE.txt [--id ID] [--base NAME]   an AI in the old language as Lua (on the output)
hodtools enemy-script run FILE.lua [--seconds N]         the script in the preview's room: where it is, what it does

ID is the name in hod.enemy("ID"). NAME: the enemy it is a copy of (DLL_FCskl, zombi, ...)"""


def main(argv):
    from . import enemylua, enemyrun
    args, opts, i = [], {}, 0
    while i < len(argv):
        if argv[i] in ("--base", "--id", "--seconds") and i + 1 < len(argv):
            opts[argv[i][2:]] = argv[i + 1]
            i += 1
        else:
            args.append(argv[i])
        i += 1
    if len(args) != 2 or args[0] not in ("check", "convert", "run"):
        print(USAGE)
        return 2
    try:
        with open(args[1], encoding="utf-8") as f:
            text = f.read()
    except (OSError, UnicodeDecodeError) as e:
        print("%s can't be read: %s" % (args[1], e))
        return 2
    base = opts.get("base")
    anims, settings = enemylua.base_anims(base), enemylua.base_settings(base)
    if args[0] == "convert":
        try:
            c = enemylua.convert(text, opts.get("id", "enemy"), anims, base=base)
        except enemyai.ScriptError as e:
            print("%s: %s" % (args[1], e))
            return 1
        sys.stdout.write(c.lua)
        for ln, t in c.notes:
            sys.stderr.write("%s:%d: %s\n" % (args[1], ln, t))
        return 0
    m = re.search(r'hod\.enemy\(?\s*["\']([^"\']+)["\']', text)
    eid = opts.get("id") or (m.group(1) if m else "enemy")
    kind = luaenemy.Kind(eid, anims or None, None, None, soundnames.known(), [n for n, _ in settings] if base else None)
    bad = check(text, kind, base)
    for p in bad:
        print("%s:%d: %s: %s" % (args[1], p.line, p.level, p.text))
    if any(p.level == "error" for p in bad) or args[0] == "check":
        if not bad:
            print("%s: nothing wrong" % args[1])
        return 1 if any(p.level == "error" for p in bad) else 0
    try:
        r = enemyrun.simulate(enemyrun.Script(text, eid, anims, settings=settings), float(opts.get("seconds", 10)))
    except (enemyrun.RunError, enemyrun.ScriptProblem, ValueError) as e:
        print(e)
        return 1
    for t, x, y, state, did in r["rows"]:
        print("%6.2f s  x %7.1f  y %7.1f  %-20s %s" % (t, x, y, state, "; ".join(" ".join(str(v) for v in e) for e in did)))
    print("\n".join(r["log"]))
    print("the most work in one frame: %d instructions of 200000%s" % (r["steps"], "" if r["stopped"] is None else "; the script was turned off after %s s" % r["stopped"]))
    return 0 if r["stopped"] is None else 1


def check(src, kind=None, base=None, mode="replace", gravity=None, limits=None):
    """All of it, in the order of the lines (0: about the whole script). limits: what the enemy says it may make ("limits")."""
    kind = kind or luaenemy.Kind()
    name = kind.id or "script"
    try:
        bad = luacheck.check([(name, src.encode("utf-8"))])
    except OSError:
        bad = None   # (the reader itself could not run: luaast reads it)
    if bad:
        m = re.match(re.escape(name) + r":(\d+): (.*)", bad[0], re.S)
        return [Problem(int(m.group(1)), "error", luaenemy.plain(m.group(2))) if m else Problem(1, "error", bad[0])]
    out = []
    try:
        with luaast.budget():   # (one for both parts)
            out = luaenemy.check(src, kind)
            out = out + base_rules(calls_of(src), base, mode, gravity, limits)
    except luaast.TooMuch as e:
        return [Problem(0, "error", e.text)]
    except (luaast.LuaError, RecursionError):
        pass   # (said by the first part)
    return sorted(out, key=lambda p: p.line)
