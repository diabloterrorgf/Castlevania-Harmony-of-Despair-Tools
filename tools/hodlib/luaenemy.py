"""The script of a script enemy (OpenHoD, docs/research/SCRIPT_ENEMIES_PLAN.md section 4) checked before it runs: states
nobody can reach or that don't exist, calls and names spelt wrong, values never set. Nothing runs; the engine finds the
same mistakes later, when the enemy gets there.

    local boar = hod.enemy("snort")
    boar.states.chase = {on_enter = function(me) me:play("run") end, each_frame = function(me) ... return "bite" end}

    check(src, kind) -> [Problem(line, "error" | "warning", text)]        in the order of their lines

The calls come from enemy_calls.json, made from the engine's own table (tools/hodproxy/behaviour/bh_enemyscript.h):

    python -I tools/hodlib/luaenemy.py            writes enemy_calls.json (then: tools/docs_ai_reference.py, the reference and the guide's page)
    python -I tools/hodlib/luaenemy.py --check    exits 1 when they differ from what the engine has now
    python -I tools/hodlib/luaenemy.py FILE.lua   checks one script (its own id; animation names unknown)
"""
import collections
import difflib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(HERE))
from hodlib import luaast   # noqa: E402

HEADER = os.path.join(ROOT, "tools", "hodproxy", "behaviour", "bh_enemyscript.h")
CALLS_FILE = os.path.join(HERE, "enemy_calls.json")

Problem = collections.namedtuple("Problem", "line level text")

TARGETS = ("player", "home")
SIDES = ("player", "left", "right", "away")
WANTS = {"n": "a number", "b": "true or false", "t": '"player" or "home"', "p": '"player"', "f": '"player", "away", "left" or "right"',
         "A": "an animation's name", "H": "a shot's name", "S": "a sound's name", "V": "a voice's name", "s": "a text", "X": "a setting's name",
         "L": "a name of its lets_go", "P": "a part's name"}

# What each call does, for the reference and the editor's completion. [(group, [(call, text)])]
DOCS = [
    ("Time and states", [
        ("wait", "The state stops here and goes on that many seconds later (0: next frame). Only a state (or a function it calls) can wait. Lua only."),
        ("every", "True when it is due: at once in a new state, then again each time that many seconds have passed. Its timer is the line it stands "
                  "on: one me:every a line. WebAssembly: me_every(timer number, seconds)."),
        ("state", "The name of the state that runs. WebAssembly: me_state() and me_set_state(n), a number the author keeps."),
        ("time_in_state", "Seconds since this state began; in each_frame since on_enter was done."),
        ("frame_time", "How long this frame is, in seconds."),
    ]),
    ("Moving (kept until the next one)", [
        ("stop", "Stands still."),
        ("walk_toward", "Walks to the player, or home, and faces the way it goes. It stops when it is there."),
        ("walk_away", "Walks away from the player."),
        ("walk_forward", "Goes the way it faces."),
        ("go_home", "Goes back to where it started; a flying enemy in a straight line."),
        ("patrol", "Goes the way it faces and turns around at walls, at ledges and at the end of its me:leash."),
        ("fly_toward", "Straight at the player, up and down too when it flies."),
        ("hover", "Holds its place, in the air too."),
        ("follow_path", "Along the path the level gives it; without a speed at the path's own. Only copies of the game's enemies have a path."),
        ("velocity", "Moves with this speed sideways and down, without turning. An enemy made from scratch that stands on a floor keeps no downward speed "
                     "from an earlier frame: to press down there, say it every frame."),
        ("leash", "It never walks farther than this from its home, to the left or right: me:patrol turns around there, every other move stops. 0: no limit."),
        ("face", "Turns to that side."),
        ("turn", "Turns around, once."),
        ("jump", "Jumps that many pixels high, at most 1700. Only when it stands on the ground."),
        ("gravity", "false: it floats and can fly. true: it falls again."),
        ("walls", "false: it goes through walls and floors. true: they stop it again."),
        ("teleport", "Moves it at once, that many pixels right and down."),
        ("teleport_home", "Back to where it started, at once."),
    ]),
    ("Looks", [
        ("play", "Plays an animation from its start: once when a state begins, never each frame."),
        ("show", "Shows its picture again after me:hide."),
        ("hide", "Hides its picture. While it is hidden it can't hurt anyone or be hit."),
        ("opacity", "How solid its picture is: 100 solid, 0 invisible. An invisible enemy still hurts and can be hit; a hidden one (me:hide) neither."),
        ("rotate", "Turns its picture, counter-clockwise."),
        ("scale", "The size of its picture: 1 is normal, 16 the most. Its boxes stay as they are."),
        ("offset", "Draws its picture that far from its body, right and down. Its boxes stay where they are."),
        ("say", "Shows a bubble in the preview and writes a line into the game's log. Players never see it."),
    ]),
    ("Fighting", [
        ("attack", "Plays an animation. For 0.6 seconds its body and the attack boxes of its pictures hurt the player, also when it is harmless."),
        ("attack_box", "A box that hurts for this one frame: pixels ahead of it and below its position. Say it in every frame in which it should hurt."),
        ("attack_box_of_frame", "The same with a box of the picture shown now (0 the first)."),
        ("shoot", 'Fires a shot the way it faces: me:shoot("bone", {speed = 180, angle = 20}). A speed below 0 flies backwards; angle: degrees up; x, y: where it starts, pixels '
                  "ahead and below. False when one more was too many, or when it would start more than 512 pixels away (ahead or below)."),
        ("shoot_later", "Like me:shoot, but the shot hangs in the air that many seconds first. Only one of its own shots. One that comes after the player aims when it lets go."),
        ("let_go", "Lets go another enemy with a life of its own, by its name in the enemy's lets_go; x, y: where, pixels ahead and below. False when as many of them live as "
                   "at_once allows, or when it was let go itself. It comes a moment later. Not in chapters of the game itself."),
        ("let_go_alive", "How many of them live now, those on their way too."),
        ("sound", "Plays one of its own sounds, or a sound of the game by its name. False when one more was too many."),
        ("voice", "Says one of the game's voice lines (VX_...). False when one more was too many."),
        ("effect", "Shows one of the game's small effects, at {x = , y = } from it. False when one more was too many."),
        ("harmless", "true: touching it doesn't hurt the player. It can still be hit. false: it hurts again."),
        ("heal", "Its HP back to full."),
    ]),
    ("Its parts (its data's \"parts\": more bodies of its own, each with a place, a box and HP)", [
        ("part_move", "Puts part number (from 1) of that name so far to the right of it and below it, turned clockwise by degrees (left out: as it is). Say it in every frame in which it moves."),
        ("part_show", "true: it is there. false: it can't be seen, hurts nobody and can't be hit. At the start none is there."),
        ("part_opacity", "How solid its picture is: 100 solid, 0 invisible."),
        ("part_harmless", "true: it doesn't hurt the player. It can still be hit. false: it hurts again, if it does in its data."),
        ("part_mend", "Its HP back to full; a broken one is whole again. Say it for all that shall be whole, not only for the broken ones: online they break a moment later on other PCs."),
        ("part_play", "Plays an animation on it from its start. Not for one with \"turned\" pictures."),
        ("part_hp", "Its HP now. 0: it is broken (also when there is no part with that number)."),
        ("part_x", "How far to the right of the enemy it is."),
        ("part_y", "How far below the enemy it is."),
        ("part_turn", "How far it is turned, in degrees clockwise."),
        ("part_was_hit", "True in the first frame after it lost HP; lost while the script waits. For sounds and looks: decide by part_hp."),
        ("part_was_broken", "True in the first frame after it lost its last HP; lost while the script waits. For sounds and looks: decide by parts_left."),
        ("parts_left", "How many of that name are not broken, those not shown too."),
    ]),
    ("Copies of the game's enemies", [
        ("own_attack", "Its original's own attack of that number."),
        ("own_state", "Its original's own state of that number; the state goes on when it has ended."),
        ("own_state_running", "Whether such a state still runs."),
        ("setting", "What the level editor set for it where it was placed, by the setting's name there (a box: 1 or 0)."),
        ("form", "R. The Count's form (1 or 2)."),
    ]),
    ("Chance (the same on every PC of an online game)", [
        ("chance", "True that many times in a hundred."),
        ("random", "A number between the two."),
        ("random_int", "A whole number from the first to the second, both included."),
    ]),
    ("Senses", [
        ("distance", "Pixels to the player, or to its home. 1000000 without a player."),
        ("dx", "How far to the right it is (negative: to the left)."),
        ("dy", "How far below it is (negative: above)."),
        ("facing_player", "Whether it looks at the player."),
        ("has_player", "Whether there is a living player to go for."),
        ("players", "1 while there is a living player to go for, else 0: the game tells an enemy only of the nearest one."),
        ("sees_player", "Whether no wall stands between it and the player. It doesn't matter which way it looks or how far away the player is. The preview always says true."),
        ("on_ground", "Whether it stands on something."),
        ("wall_ahead", "Whether a wall is right in front of it."),
        ("ledge_ahead", "Whether the floor ends right in front of it, or goes down by one block or more. Half a block and slopes are no ledge."),
        ("was_hit", "True in the first frame after it lost HP. Also true when your weapon touches its own attack box while that is out, though it lost no HP. Never in the preview: nobody hits it there."),
        ("hp", "Its HP now."),
        ("hp_percent", "Its HP in percent."),
        ("animation_done", "Whether the animation has ended (a looped one never does)."),
        ("animation_frame", "The number of the picture shown now."),
        ("vx", "Its speed to the right, pixels a second."),
        ("vy", "Its speed down, pixels a second."),
        ("in_water", "Whether it is in water. Never in the preview: it has no water."),
        ("has_path", "Whether the level gives it a path (only copies of the game's enemies)."),
        ("hard_mode", "Whether the game is played on Hard."),
        ("room", "The number of its room; of the player's or its home's with a word."),
        ("room_left", "How far its room's left edge is (negative: to the left)."),
        ("room_right", "How far its room's right edge is."),
    ]),
]
LUA_ONLY = {"wait": (["seconds:n"], "none"), "every": (["seconds:n"], "yesno"), "state": ([], "text")}


def from_engine(text=None):
    """The engine's tables as enemy_calls.json keeps them."""
    if text is None:
        with open(HEADER, encoding="utf-8") as f:
            text = f.read()
    table = text[text.index("static const MeCall kMeCalls[] = {"):text.index("static const int kNumMeCalls")]
    calls = {}
    for name, args, ret in re.findall(r'^    \{"(\w+)", "([^"]*)", ME_(\w+),', table, re.M):
        params, opts, into = [], [], None
        for a in filter(None, args.split(",")):
            if a.startswith("{"):
                a, into = a[1:], opts
            (params if into is None else into).append(a)
        calls[name] = {"args": params, "returns": {"NONE": "none", "YESNO": "yesno", "NUM": "number"}[ret]}
        if opts:
            calls[name]["options"] = opts
    for name in re.findall(r'"(\w+)"', re.search(r"kMeLuaOnly\[\] = \{([^}]*)\}", text).group(1)):
        args, ret = LUA_ONLY[name]
        calls[name] = {"args": args, "returns": ret, "lua_only": True}
    shots = re.search(r"kNamedShots\[\] = \{(.*?)\};", text, re.S).group(1)
    keep = re.search(r"kKeep\[\] = \{([^}]*)\}", text).group(1)
    guards = re.search(r"kEnemyGuardKeys\[\] = \{(.*?)\};", text, re.S).group(1)
    return {"calls": calls, "shots": re.findall(r'\{"([^"]+)"', shots), "hod": ["enemy"] + re.findall(r'"(\w+)"', keep),
            "limits": re.findall(r'\{"(\w+)"', guards)}


_data = None


def data():
    global _data
    if _data is None:
        with open(CALLS_FILE, encoding="utf-8") as f:
            _data = json.load(f)
    return _data


def near(bad, known):
    if len(bad) > 40 or len(known) > 3000 or not luaast.hint(50):   # (a guess is not worth more than that)
        return None
    luaast.tick(20 * len(known))
    for k in sorted(known):   # (the same letters in another order: hael, heal)
        if len(k) == len(bad) and sorted(k) == sorted(bad):
            return k
    m = difflib.get_close_matches(bad, sorted(known), n=1, cutoff=0.6)
    return m[0] if m else None


def plain(text):
    """What Lua's reader says of a mistake, in words for someone who doesn't know Lua. Both readers: ours and the real one."""
    m = re.match(r"(.*?) near (.*)\Z", text, re.S)
    if not m:
        return {"unfinished string": 'a text without its closing "'}.get(text, text)
    what, at = m.group(1), m.group(2).strip("'")
    end = at in ("<eof>", "the end of the script")
    at = "the script ends" if end else 'there is "%s"' % at
    c = re.match(r"'?(\S+?)'? expected \(to close (?:'(\S+)'|the one) at line (\d+)\)\Z", what)
    if c:
        opened = "`%s`" % c.group(2) if c.group(2) else "what begins"
        return "%s in line %s has no `%s`: %s before it" % (opened, c.group(3), c.group(1), at)
    if what in ("the end of the script expected", "'<eof>' expected", "<eof> expected"):
        return "%s, but nothing is open that it could close: one too many" % at
    c = re.match(r"'?(\S+?)'? expected\Z", what)
    if c and c.group(1) == "(" or what == "function arguments expected":
        return "a call needs its brackets, like me:turn(): %s instead" % at
    if c:
        return "`%s` is missing here: %s instead" % (c.group(1), at)
    if what in ("a name expected", "<name> expected"):
        return "a name belongs here: %s instead" % at
    if what in ("syntax error", "unexpected symbol"):
        return "this line makes no sense to Lua: %s" % at
    if what == "unfinished string":
        return 'a text without its closing "'
    return "%s: %s" % (what, at)


def _meant(bad, known, shape='"%s"'):
    m = near(bad, known)
    return "; did you mean %s?" % (shape % m) if m else ""


class Kind:
    """What is known of the enemy: None where it isn't (nothing is then said about such names)."""
    def __init__(self, id=None, anims=None, sounds=None, shots=None, game_sounds=None, settings=None, lets_go=None, parts=None):
        self.id, self.anims, self.sounds, self.shots, self.game_sounds = id, anims, sounds, shots, game_sounds
        self.lets_go = lets_go     # (the names of the enemies it may let go)
        self.parts = parts         # (the names of its parts)
        self.settings = settings   # (a copy of one of the game's enemies: the names me:setting takes)


def _param(a):
    name, t = a.split(":")
    return name, t[0], t.endswith("?")


def _is_name(node, var):
    return node.kind == "Name" and node.var is var


class _Check:
    def __init__(self, src, kind):
        self.kind, self.out, self.d, self.said = kind, [], data(), {}
        self.body = luaast.parse(src)
        self.nodes = luaast.Ticking(list(luaast.walk(self.body)))
        self.parent = {id(c): n for n in self.nodes for c in luaast.children(n)}
        self.targets = {id(t) for n in self.nodes if n.kind == "Assign" for t in n.targets}
        self.enemy = None         # the variable hod.enemy(...) went into
        self.states = {}          # name -> (line, [Func])
        self.first = None         # (line, name)
        self.open_ended = False   # the script makes states or picks the next one in a way this check can't follow
        self.start = {}           # the start values: name -> line
        self.funcs = {}           # variable -> Func (helpers)

    def say(self, line, level, text):
        luaast.tick(1 + len(text) // 50)
        self.said[level] = self.said.get(level, 0) + 1
        if self.said[level] <= 1000:   # (nobody reads more)
            self.out.append(Problem(line, level, luaast.short(text)))

    def run(self):
        self.find_enemy()
        for n in self.nodes:
            if n.kind in ("Local", "Assign"):
                for t, v in zip(n.vars if n.kind == "Local" else n.targets, n.values):
                    var = t if n.kind == "Local" else t.var if t.kind == "Name" else None
                    if var is not None and v.kind == "Func":
                        self.funcs[var] = v
        self.hod_names()
        if self.enemy is not None:
            self.find_states()
            me = self.find_me()
            self.calls(me)
            self.values(me)
            self.kept_outside(me)
            self.ways()
        self.out.sort(key=lambda p: p.line)
        return self.out

    @staticmethod
    def is_enemy_call(v):
        return v.kind == "Call" and v.fn.kind == "Index" and v.fn.obj.kind == "Name" and v.fn.obj.var.is_global \
            and v.fn.obj.var.name == "hod" and v.fn.key.kind == "Str" and v.fn.key.value == "enemy"

    def find_enemy(self):
        calls = [n for n in self.nodes if self.is_enemy_call(n)]
        for v in calls:
            if v.args and v.args[0].kind == "Str" and self.kind.id and v.args[0].value != self.kind.id:
                self.say(v.line, "error", 'hod.enemy("%s"): this enemy is "%s"' % (v.args[0].value, self.kind.id))
        for n in self.nodes:
            if n.kind not in ("Local", "Assign"):
                continue
            for t, v in zip(n.vars if n.kind == "Local" else n.targets, n.values):
                if self.is_enemy_call(v):
                    if n.kind == "Local":
                        self.enemy = t
                    elif t.kind == "Name":
                        self.enemy = t.var
        if len(calls) > 1:   # (asked for again: its states may be set through that one, too)
            self.open_ended = True
        if not calls:
            self.say(1, "error", 'the script has no enemy: local it = hod.enemy("%s")' % (self.kind.id or "..."))

    def hod_names(self):
        for n in self.nodes:
            if n.kind == "Index" and n.obj.kind == "Name" and n.obj.var.is_global and n.obj.var.name == "hod" and n.key.kind == "Str" \
                    and n.key.value not in self.d["hod"]:
                self.say(n.line, "error", "an enemy's script has no hod.%s%s" % (n.key.value, _meant(n.key.value, self.d["hod"], "hod.%s")))

    def state(self, name, line, v):
        if name in self.states:
            self.say(line, "warning", 'state "%s" is there twice: the later one counts' % name)
        fns = []
        if v.kind == "Func":
            fns = [v]
        elif v.kind == "Table":
            for key, f in v.items:
                luaast.tick()
                k = key.value if key is not None and key.kind == "Str" else None
                if k not in ("on_enter", "each_frame"):
                    self.say(f.line, "error", 'state "%s": a state has on_enter and each_frame, no %s%s' % (
                        name, k or "other entries", _meant(k or "", ("on_enter", "each_frame"))))
                f = self.funcs.get(f.var) if f.kind == "Name" else f
                if f is not None and f.kind == "Func":
                    fns.append(f)
                elif f is None:
                    self.open_ended = True
            if not v.items:
                self.say(line, "error", 'state "%s" is empty: it needs on_enter or each_frame' % name)
        elif v.kind == "Name" and v.var in self.funcs:
            fns = [self.funcs[v.var]]
        elif v.kind in ("Num", "Str", "True", "False", "Nil"):
            self.say(line, "error", 'state "%s" must be a function, or a table with on_enter and each_frame' % name)
        else:
            self.open_ended = True
        self.states[name] = (line, list({id(f): f for f in fns}.values()))

    def start_value(self, name, line, v):
        self.start[name] = line
        if name in self.d["calls"]:
            self.say(line, "error", ".values: %s is one of the enemy's calls: give your value another name" % name)
        elif v.kind in ("Table", "Func", "Nil"):
            self.say(line, "error", ".values: %s must be a number, true, false or a text" % name)

    def find_states(self):
        def states_of(t, what="states"):   # (`it.states`)
            return t.kind == "Index" and _is_name(t.obj, self.enemy) and t.key.kind == "Str" and t.key.value == what

        def values_of(t):
            return states_of(t, "values")
        for n in self.nodes:   # the enemy or its table of states under another name, or handed on: states may be set there
            if _is_name(n, self.enemy) or states_of(n):
                up = self.parent.get(id(n))
                if up is None or not (up.kind == "Index" and up.obj is n or up.kind == "Assign" and id(n) in self.targets):
                    self.open_ended = True
        for n in self.nodes:
            if n.kind == "Index" and _is_name(n.obj, self.enemy) and n.key.kind == "Str" and n.key.value not in ("states", "first", "values"):
                self.say(n.line, "error", "an enemy has .states, .first and .values, no .%s%s" % (
                    n.key.value, _meant(n.key.value, ("states", "first", "values"), ".%s")))
            if n.kind != "Assign":
                continue
            for t, v in zip(n.targets, n.values):
                if t.kind == "Index" and states_of(t.obj):
                    if t.key.kind == "Str":
                        self.state(t.key.value, n.line, v)
                    else:
                        self.open_ended = True
                elif states_of(t):
                    if v.kind != "Table":
                        self.open_ended = True
                        continue
                    for key, f in v.items:
                        if key is not None and key.kind == "Str":
                            self.state(key.value, f.line, f)
                        else:
                            self.open_ended = True
                elif t.kind == "Index" and values_of(t.obj) and t.key.kind == "Str":
                    self.start_value(t.key.value, n.line, v)
                elif values_of(t):
                    if v.kind != "Table":
                        if v.kind in ("Num", "Str", "True", "False", "Nil", "Func"):
                            self.say(v.line, "error", ".values is a table: {angry = false, shots_left = 3}")
                        self.any_value = True
                        continue
                    for key, f in v.items:
                        if key is not None and key.kind == "Str":
                            self.start_value(key.value, f.line, f)
                        elif key is None:
                            self.say(f.line, "error", ".values: each value has a name ({angry = false})")
                elif t.kind == "Index" and _is_name(t.obj, self.enemy) and t.key.kind == "Str" and t.key.value == "first":
                    self.first = (n.line, v.value) if v.kind == "Str" else (n.line, None)
        if not self.states and not self.open_ended:
            self.say(1, "error", "the enemy has no states")
        elif self.first is None and len(self.states) > 1 and not self.open_ended:
            self.say(1, "error", "the first state is not set (.first = \"%s\")" % next(iter(self.states)))
        elif self.first and self.first[1] is not None and self.first[1] not in self.states and not self.open_ended:
            self.say(self.first[0], "error", '.first: there is no state "%s"%s' % (self.first[1], _meant(self.first[1], self.states)))

    def find_me(self):
        """Every variable that holds the enemy a state got: the states' own parameter, and what they hand on to helpers."""
        me = {f.params[0] for _, fns in self.states.values() for f in fns if f.params}
        gives = {}   # (variable -> those that get what it holds)
        for n in self.nodes:
            pairs = zip(self.funcs[n.fn.var].params, n.args) if n.kind == "Call" and n.fn.kind == "Name" and n.fn.var in self.funcs else \
                zip(n.vars, n.values) if n.kind == "Local" else ()
            for v, a in pairs:
                luaast.tick()
                if a.kind == "Name":
                    gives.setdefault(a.var, []).append(v)

        def follow(todo, done):   # (each variable once)
            while todo:
                for v in gives.get(todo.pop(), ()):
                    luaast.tick()
                    if done(v):
                        todo.append(v)

        def add(v):
            new = v not in me
            me.add(v)
            return new
        follow(list(me), add)
        self.maybe_me = set(me)   # (values() takes every value set through one of these as made)
        # not those that can hold something else as well: set again, or a helper's that is also called without the enemy
        own = {f.params[0] for _, fns in self.states.values() for f in fns if f.params}
        me -= {t.var for n in self.nodes if n.kind == "Assign" for t in n.targets if t.kind == "Name"}
        handed = {n.var for n in self.nodes if n.kind == "Name" and n.var in self.funcs
                  and not ((up := self.parent.get(id(n))) is not None and (up.kind == "Call" and up.fn is n or up.kind == "Assign" and id(n) in self.targets))}
        for var in handed:
            me -= set(self.funcs[var].params) - own

        def drop(v):
            if v not in me or v in own:
                return False
            me.discard(v)
            return True
        lost = []
        for n in self.nodes:
            if n.kind == "Call" and n.fn.kind == "Name" and n.fn.var in self.funcs:
                pairs = ((p, n.args[i] if i < len(n.args) else None) for i, p in enumerate(self.funcs[n.fn.var].params))
            else:
                pairs = zip(n.vars, n.values) if n.kind == "Local" else ()
            for v, a in pairs:
                luaast.tick()
                if not (a is not None and a.kind == "Name" and a.var in me) and drop(v):
                    lost.append(v)
        follow(lost, drop)
        return me

    def value(self, call, name, t, node):
        """A literal argument against what the call takes."""
        k = node.kind
        if call == "shoot_later" and name == "seconds":   # (the game's own rule, me_whole in bh_enemyscript.h: a wrong value stops the script)
            minus = k == "Un" and node.op == "-" and node.a.kind == "Num" and luaast.number(node.a.value) > 0
            if minus or k == "Num" and luaast.number(node.value) > 60:
                return self.say(node.line, "error", "me:shoot_later: it waits 0 to 60 seconds")
        lit = {"Num": "n", "Str": "s", "True": "b", "False": "b", "Nil": "nil", "Table": "table", "Func": "function"}.get(k)
        if lit is None or (t in "AS" and lit == "n"):   # (an animation's or a sound's number, too)
            return
        if (t == "n") != (lit == "n") or (t == "b") != (lit == "b") or lit in ("nil", "table", "function"):
            return self.say(node.line, "error", "me:%s: %s must be %s" % (call, name, WANTS[t]))
        if lit != "s":
            return
        v = node.value
        words = {"t": TARGETS, "p": TARGETS[:1], "f": SIDES}.get(t)
        if words and v not in words:
            self.say(node.line, "error", 'me:%s: %s must be %s, not "%s"%s' % (call, name, WANTS[t], v, _meant(v, words)))
        elif t == "A" and self.kind.anims is not None and v not in self.kind.anims and (self.kind.anims or not re.match(r"animation_\d+\Z", v)):
            self.say(node.line, "error", 'me:%s: this enemy has no animation "%s"%s' % (call, v, _meant(v, self.kind.anims)))
        elif t == "X" and self.kind.settings is not None and v not in self.kind.settings:
            self.say(node.line, "error", 'me:%s: this enemy has no setting "%s"%s' % (call, v, _meant(v, self.kind.settings)))
        elif t == "L" and self.kind.lets_go is not None and v not in self.kind.lets_go:
            self.say(node.line, "error", 'me:%s: this enemy lets no "%s" go%s' % (call, v, _meant(v, self.kind.lets_go)))
        elif t == "P" and self.kind.parts is not None and v not in self.kind.parts:
            self.say(node.line, "error", 'me:%s: this enemy has no part "%s"%s' % (call, v, _meant(v, self.kind.parts)))
        elif t == "H" and self.kind.shots is not None and v not in self.kind.shots and v not in self.d["shots"]:
            self.say(node.line, "error", 'me:%s: there is no shot "%s"%s' % (call, v, _meant(v, set(self.kind.shots) | set(self.d["shots"]))))
        elif t == "H" and call == "shoot_later" and self.kind.shots is not None and v not in self.kind.shots:
            self.say(node.line, "error", 'me:shoot_later: only one of its own shots can wait, "%s" is a shot of the game' % v)
        elif t == "V" and not v.startswith("VX_"):
            self.say(node.line, "error", 'me:voice: a voice\'s name begins with VX_, not "%s" (for other sounds: me:sound)' % v)
        elif t in "SV" and self.kind.game_sounds is not None and (t == "V" or self.kind.sounds is not None):
            own = self.kind.sounds if t == "S" else ()
            if v not in own and v not in self.kind.game_sounds:
                self.say(node.line, "error", 'me:%s: there is no %s "%s"%s' % (
                    call, "voice" if t == "V" else "sound", v, _meant(v, set(own) | set(self.kind.game_sounds))))

    def calls(self, me):
        every = {}
        for n in self.nodes:
            if n.kind != "Method" or n.obj.kind != "Name" or n.obj.var not in me:
                continue
            c = self.d["calls"].get(n.name)
            if c is None:
                self.say(n.line, "error", "there is no me:%s%s" % (n.name, _meant(n.name, self.d["calls"], "me:%s")))
                continue
            if n.name == "every":
                if every.setdefault(n.line, n) is not n:
                    self.say(n.line, "error", "two me:every on one line would share one timer: put them on two lines")
            args, opts = c["args"], c.get("options", [])
            if any(a.kind in ("Call", "Method", "Vararg") for a in n.args[-1:]):   # (it may bring more than one value)
                known = n.args[:-1]
            else:
                known = n.args
                need = sum(1 for a in args if not a.endswith("?"))
                if len(n.args) < need:
                    p = _param(args[len(n.args)])
                    self.say(n.line, "error", "me:%s: %s is missing: %s" % (n.name, p[0], WANTS[p[1]]))
            most = len(args) + bool(opts)
            if len(known) > most:
                self.say(n.line, "error", "me:%s takes %d value%s, not %d" % (n.name, most, "" if most == 1 else "s", len(n.args)))
            for a, v in zip(args, known):
                name, t, optional = _param(a)
                if not (optional and v.kind == "Nil"):
                    self.value(n.name, name, t, v)
            if opts and len(known) > len(args):
                o = known[len(args)]
                fields = {_param(a)[0]: _param(a)[1] for a in opts}
                if o.kind in ("Num", "Str", "True", "False"):
                    self.say(o.line, "error", "me:%s: its options are a table: {%s = ...}" % (n.name, next(iter(fields))))
                for key, v in o.items if o.kind == "Table" else ():
                    if key is not None and key.kind != "Str":
                        continue
                    if key is None or key.value not in fields:
                        self.say(v.line, "error", "me:%s has no option \"%s\"%s" % (
                            n.name, key.value if key is not None else "?", _meant(key.value if key is not None else "", fields)))
                    elif v.kind != "Nil":   # (Lua leaves such an entry out of the table)
                        self.value(n.name, key.value, fields[key.value], v)

    def values(self, me):
        """me.name: a value read but never set, and a call written like a value."""
        targets = self.targets
        fn = {id(n.fn) for n in self.nodes if n.kind == "Call"}
        mine = [n for n in self.nodes if n.kind == "Index" and n.obj.kind == "Name" and n.obj.var in me]
        # (set on any table counts: helpers can get the enemy in ways this check doesn't follow)
        made = {t.key.value for n in self.nodes if n.kind == "Assign" for t in n.targets if t.kind == "Index" and t.key.kind == "Str"}
        made |= set(self.start)
        made |= {n.args[1].value for n in self.nodes if n.kind == "Call" and n.fn.kind == "Name" and n.fn.var.name == "rawset"
                 and len(n.args) > 1 and n.args[1].kind == "Str"}
        wide = [n for n in self.nodes if n.kind == "Index" and n.obj.kind == "Name" and n.obj.var in self.maybe_me and id(n) in targets]
        computed = getattr(self, "any_value", False) or any(n.key.kind != "Str" for n in wide)
        said = set()
        for n in mine:
            if n.key.kind != "Str":
                continue
            k = n.key.value
            if k in self.d["calls"]:
                if id(n) in targets:
                    self.say(n.line, "error", "me.%s is one of the enemy's calls: give your value another name" % k)
                elif id(n) in fn or not self.handed_on(n):
                    self.say(n.line, "error", "write me:%s(...), with a colon" % k)
            elif id(n) in fn and k not in made:
                self.say(n.line, "error", "there is no me:%s%s" % (k, _meant(k, self.d["calls"], "me:%s")))
            elif k not in made and not computed and k not in said:
                said.add(k)
                self.say(n.line, "warning", "me.%s is never set%s" % (k, _meant(k, made, "me.%s")))

    def kept_outside(self, me):
        """`last = me` in a value of the whole script: every enemy of the kind shares it, and it outlives this one."""
        top = {v for n in self.body if n.kind == "Local" for v in n.vars}
        for n in self.nodes:
            if n.kind == "Assign":
                for t, v in zip(n.targets, n.values):
                    if t.kind == "Name" and (t.var in top or t.var.is_global) and v.kind == "Name" and v.var in me:
                        self.say(n.line, "warning", "%s keeps this enemy outside its states: all enemies of this kind share %s, and a call on another one stops the script. "
                                                    "What an enemy has to remember belongs into me.<name>" % (t.var.name, t.var.name))

    def handed_on(self, n):
        """`me.say` as a function: pcall(me.say, me, "x"), or local say = me.say that is called later. Anything else
        (me:wait(me.hp), local hp = me.hp) forgot its brackets."""
        up = self.parent.get(id(n))
        if up is None:
            return False
        if up.kind == "Call":
            return up.fn.kind == "Name" and up.fn.var.name in ("pcall", "xpcall") and bool(up.args) and up.args[0] is n
        if up.kind not in ("Local", "Assign"):
            return False
        for t, v in zip(up.vars if up.kind == "Local" else up.targets, up.values):
            luaast.tick()
            if v is n:
                var = t if up.kind == "Local" else t.var if t.kind == "Name" else None
                return var is not None and any(c.kind == "Call" and c.fn.kind == "Name" and c.fn.var is var for c in self.nodes)
        return False

    def leads(self, e, seen=None):
        """The state names an expression can be; None where that can't be told. nil: none. seen: the helpers looked into so far
        (each once: what one adds is in the answer already)."""
        seen = set() if seen is None else seen
        if e.kind == "Str":
            return {(e.value, e.line)}
        if e.kind in ("Nil", "False"):   # (`x and "a"` can be false: the engine refuses it, but only when it happens)
            return set()
        if e.kind == "Paren":
            return self.leads(e.a, seen)
        if e.kind == "Bin" and e.op in ("and", "or"):
            b = self.leads(e.b, seen)
            a = self.leads(e.a, seen) if e.op == "or" or e.a.kind == "Str" else set()
            return None if a is None or b is None else a | b
        if e.kind == "Call" and e.fn.kind == "Name" and e.fn.var in self.funcs:
            out = set()
            if e.fn.var in seen:
                return out
            seen.add(e.fn.var)
            for r in self.returns(self.funcs[e.fn.var]):
                got = self.leads(r.values[0], seen) if r.values else set()
                if got is None:
                    return None
                out |= got
            return out
        return None

    @staticmethod
    def returns(f):
        """The function's own return statements (not those of functions inside it)."""
        todo, out = list(f.body), []
        while todo:
            n = todo.pop()
            if n.kind == "Return":
                out.append(n)
            if n.kind != "Func":
                todo += luaast.children(n)
        return out

    def ways(self):
        to = {}
        for name, (_, fns) in self.states.items():
            to[name] = set()
            for f in fns:
                for r in self.returns(f):
                    if not r.values:
                        continue
                    if r.values[0].kind in ("Num", "True", "Table", "Func"):
                        self.say(r.line, "error", 'state "%s" returns %s: a state returns the next state\'s name, or nothing' % (
                            name, {"Num": "a number", "True": "true", "Table": "a table", "Func": "a function"}[r.values[0].kind]))
                        continue
                    got = self.leads(r.values[0])
                    if got is None:
                        self.open_ended = True
                        continue
                    for s, line in got:
                        to[name].add(s)
                        if s not in self.states and not self.open_ended:
                            self.say(line, "error", 'there is no state "%s"%s' % (s, _meant(s, self.states)))
        first = self.first[1] if self.first else next(iter(self.states), None) if len(self.states) == 1 else None
        if self.open_ended or first not in self.states:
            return
        seen, todo = {first}, [first]
        while todo:
            for s in to.get(todo.pop(), ()):
                if s in self.states and s not in seen:
                    seen.add(s)
                    todo.append(s)
        for s, (line, _) in self.states.items():
            if s not in seen:
                self.say(line, "warning", 'nothing leads to state "%s"' % s)


def check(src, kind=None):
    """[Problem] of an enemy's Lua script. A script Lua can't read gives that one error."""
    try:
        with luaast.budget():
            return _Check(src, kind or Kind()).run()
    except luaast.LuaError as e:
        return [Problem(e.line, "error", plain(e.text))]
    except RecursionError:
        return [Problem(1, "warning", "an expression in it is too long to check")]


_STOPS = ("Return", "While", "Repeat", "ForNum", "ForIn", "Goto", "Break")   # (what comes after one of these need not run in the same frame, or at all)


def _floats(fn):
    """What a state's function says of gravity in its first frame for certain: True: it floats, False: it falls, None: nothing."""
    me, last = fn.params[0] if fn.params else None, None
    for s in fn.body:
        if s.kind in _STOPS:
            break
        if s.kind in ("If", "Do"):   # (under a condition: not for certain; and it may leave the state)
            if any(n.kind in _STOPS or n.kind == "Method" and n.name in ("gravity", "wait", "wait_animation") for n in luaast.walk([s])):
                break
        c = s.call if s.kind == "CallStat" else None
        if c is None or c.kind != "Method" or not _is_name(c.obj, me):
            continue
        if c.name.startswith("wait"):
            break
        if c.name == "gravity" and c.args and c.args[0].kind in ("True", "False"):
            last = c.args[0].kind == "False"
    return last


def hangs(src):
    """Whether this enemy's Lua says in its very first frame that it floats (me:gravity(false)): it is meant to start in the air where a
    level puts it, and the game is told so (openhod_enemies.json "hangs"; before its first frame no script can say anything). Imported
    enemies say it by `local FLIES = true` (enemyimport.py). False when that isn't certain: it starts as ever, on the floor under it."""
    try:
        with luaast.budget():
            body = luaast.parse(src or "")
            enemy, first, states, funcs = None, None, {}, {}
            for n in body:   # (what stands at the top of the file; the last word counts)
                for t, v in zip(n.vars if n.kind == "Local" else n.targets if n.kind == "Assign" else (), n.values if n.kind in ("Local", "Assign") else ()):
                    if n.kind == "Local":
                        if t.name == "FLIES" and v.kind == "True":
                            return True
                        if _Check.is_enemy_call(v):
                            enemy = t
                        elif v.kind == "Func":
                            funcs[t] = v
                    elif t.kind == "Index" and t.key.kind == "Str" and enemy is not None:
                        if _is_name(t.obj, enemy) and t.key.value == "first":
                            first = v.value if v.kind == "Str" else None
                        elif _is_name(t.obj, enemy) and t.key.value == "states":
                            states = {k.value: f for k, f in v.items if k is not None and k.kind == "Str"} if v.kind == "Table" else {}
                        elif t.obj.kind == "Index" and _is_name(t.obj.obj, enemy) and t.obj.key.kind == "Str" and t.obj.key.value == "states":
                            states[t.key.value] = v
            s = states.get(first) if first is not None else next(iter(states.values())) if len(states) == 1 else None
            if s is None:
                return False
            parts = {k.value: f for k, f in s.items if k is not None and k.kind == "Str"} if s.kind == "Table" else {"each_frame": s}
            for k in ("on_enter", "each_frame"):   # (both run in its first frame, in this order)
                f = parts.get(k)
                f = funcs.get(f.var) if f is not None and f.kind == "Name" else f
                if f is None or f.kind != "Func":
                    continue
                got = _floats(f)
                if got is not None or any(n.kind == "Return" for n in f.body):
                    return got is True
            return False
    except (luaast.LuaError, RecursionError):
        return False


def _signature(name, c):
    args = [_param(a) for a in c["args"]]
    parts = [("[%s]" if o else "%s") % n for n, _, o in args]
    if c.get("options"):
        parts.append("[{%s}]" % ", ".join("%s = " % _param(a)[0] for a in c["options"]))
    return "me:%s(%s)" % (name, ", ".join(parts))


def main(argv):
    if argv and not argv[0].startswith("--"):
        with open(argv[0], encoding="utf-8", errors="replace") as f:   # (the engine takes any bytes in a comment or text)
            bad = check(f.read())
        for p in bad:
            print("%s:%d: %s: %s" % (argv[0], p.line, p.level, p.text))
        return 1 if any(p.level == "error" for p in bad) else 0
    d = from_engine()
    want = [(CALLS_FILE, json.dumps(d, indent=1, ensure_ascii=False) + "\n")]
    bad = 0
    for path, text in want:
        old = None
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                old = f.read()
        if old == text:
            continue
        if "--check" in argv:
            print("%s is not what the engine has now: run tools/hodlib/luaenemy.py" % os.path.relpath(path, ROOT))
            bad = 1
        else:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            print("wrote", os.path.relpath(path, ROOT))
    return bad


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
