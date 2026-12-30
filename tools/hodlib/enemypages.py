"""The Enemy Maker's three pages without code (Rules, State machine, Timeline) in Lua, and back (T-em-script-enemies step 5).

    to_lua(ai, id, ...)      -> the Lua of what a page holds (hodlib/enemyai.to_script, then hodlib/enemylua.py)
    read(lua, "rules" | "graph" | "timeline", ...)
                             -> {that name: the page's own data}, or {"note", "line"}: why the page can't show this script
    outline(lua)             -> [{"name", "line", "to": [names]}]: a script's states and where each goes, for a picture

A page opens a script only when writing it again gives the same script, letter for letter (spaces at line ends aside): so
nothing a person wrote is lost, a comment neither. What a page can't show stays as it is, and the note names the line."""
import re

from . import enemyai, enemyback, enemylua, enemytimeline, luaast, luaenemy

PAGES = ("rules", "graph", "timeline")
NAMES = {"rules": "Rules", "graph": "State machine", "timeline": "Timeline"}
_WHAT = {"distance(player)": "player_distance", "distance(home)": "home_distance", "dx(player)": "player_dx", "dy(player)": "player_dy",
         "hp_percent": "hp_percent", "time_in_state": "time_in_state", "on_ground": "on_ground", "wall_ahead": "wall_ahead",
         "ledge_ahead": "ledge_ahead", "anim_done": "anim_done", "facing_player": "facing_player", "players": "players"}
_MOVES = {v: k for k, v in enemyai.MOVES.items()}
_FACES = {v: k for k, v in enemyai.FACES.items()}


class _Cant(Exception):
    def __init__(self, line, why):
        super().__init__(why)
        self.line, self.why = line, why


def to_lua(ai, id="enemy", anims=None, sounds=None, base=None, own_shots=None):
    """ScriptError for an AI that can't be made into a script (as enemyai.to_script and the compiler say it)."""
    if ai.get("level") == "lua":
        return str(ai.get("lua") or "")
    return enemylua.convert(enemyai.to_script(ai), id, anims, sounds, base, own_shots, whole=ai.get("level") == "timeline").lua


# ------------------------------------------------------------------------------------------------ reading: from the old tree
def _n(e, ln):
    if e[0] == "num":
        v = e[1]
    elif e[0] == "neg" and e[1][0] == "num":
        v = -e[1][1]
    else:
        raise _Cant(ln, "a number that is worked out: these pages have boxes for plain numbers")
    return int(v) if v == int(v) else v


def _cond(e, ln):
    if e[0] == "num":
        if e[1]:
            return {"what": "always"}
        raise _Cant(ln, "a condition that is never true")
    if e[0] == "not" and e[1][0] == "sensor" and e[1][1] in _WHAT:
        return {"what": _WHAT[e[1][1]], "op": "==", "value": 0}
    if e[0] == "sensor" and e[1] in _WHAT:
        return {"what": _WHAT[e[1]], "op": ">" if e[1] == "players" else "==", "value": 0 if e[1] == "players" else 1}
    if e[0] == "bin" and e[2][0] == "sensor" and e[2][1] in _WHAT and e[1] in ("<", "<=", ">", ">=", "==", "!="):
        return {"what": _WHAT[e[2][1]], "op": e[1], "value": _n(e[3], ln)}
    raise _Cant(ln, "a condition the page has no box for")


def _act(st):
    """One statement as a page's action."""
    k, ln = st[0], st[1]
    if k == "wait":
        return {"do": "wait", "value": _n(st[2], ln)}
    if k == "goto":
        return {"do": "goto", "state": st[2]}
    if k != "action":
        raise _Cant(ln, {"set": "a value of its own", "while": "a loop", "stop": "a return in the middle"}.get(k, "a line the page has no box for"))
    n, a = st[2], st[3]
    if n == "move":
        m = _MOVES[a["mode"]]
        return {"do": "move", "mode": m} if m == "stop" else {"do": "move", "mode": m, "speed": _n(a["speed"], ln)}
    if n == "ext" and a["id"] == "path_move":
        return {"do": "move", "mode": "path", "speed": _n(a["args"][0], ln)}
    if n in ("gravity", "walls"):
        return {"do": n, "on": bool(a["on"])}
    if n == "face":
        return {"do": "face", "to": _FACES[a["to"]]}
    if n == "turn":
        return {"do": "turn"}
    if n in ("leash", "jump", "anim", "attack"):
        return {"do": n, "value": _n(a["value"], ln)}
    if n == "attack_own":
        return {"do": "attack_own", "n": a["n"]}
    if n == "shoot" and a.get("from") is None:
        return {"do": "shoot", "name": a["name"], "speed": _n(a.get("speed", ("num", 0.0)), ln), "angle": _n(a.get("angle", ("num", 0.0)), ln)}
    raise _Cant(ln, "an action the page has no box for")


def _chance(body):
    """A block that is all `if chance(N):` -> (N, what is in it), else (100, the block)."""
    if len(body) == 1 and body[0][0] == "if" and len(body[0][2]) == 1 and not body[0][3]:
        c, inner = body[0][2][0]
        if c[0] == "func" and c[1] == "chance":
            return _n(c[2][0], body[0][1]), inner
    return 100, body


def _pair(states, i):
    """State i and, when it only does something and goes on to NAME__loop, that one: (name, enter, body, next i)."""
    name, body, ln = states[i]
    if i + 1 < len(states) and states[i + 1][0] == name + "__loop" and body and body[-1][0] == "goto" and body[-1][2] == name + "__loop":
        return name, [_act(s) for s in body[:-1]], states[i + 1][1], i + 2
    return name, [], body, i + 1


def _idle(body):
    return [s for s in body if s[0] != "stop"] if len(body) == 1 else body


def _rules(states):
    name, setup, body, end = _pair(states, 0)
    if end < len(states):
        raise _Cant(states[end][2], "more than one state: that is a state machine")
    out = {"setup": setup, "rules": []}

    def rule(when, every, body):
        chance, acts = _chance(body)
        out["rules"].append({"when": when, "every": every, "chance": chance, "do": [_act(s) for s in acts]})
    free = []   # (actions under no condition, together one rule)
    for st in _idle(body) + [None]:
        plain = st is not None and st[0] not in ("if", "every")
        if free and not plain:
            rule({"what": "always"}, 0, free)
            free = []
        if st is None:
            break
        if plain:
            free.append(st)
        elif st[0] == "every":
            rule({"what": "always"}, _n(st[2], st[1]), st[3])
        else:
            if len(st[2]) > 1 or st[3]:
                raise _Cant(st[1], "an if with an else")
            c, inner = st[2][0]
            if c[0] == "func" and c[1] == "chance":
                rule({"what": "always"}, 0, [st])
            elif len(inner) == 1 and inner[0][0] == "every":
                rule(_cond(c, st[1]), _n(inner[0][2], inner[0][1]), inner[0][3])
            else:
                rule(_cond(c, st[1]), 0, inner)
    return out


def _graph(states):
    out, i = [], 0
    while i < len(states):
        name, enter, body, i = _pair(states, i)
        s = {"name": name}
        if enter:
            s["enter"] = enter
        step = 0
        for st in _idle(body):
            arrow = st[0] == "if" and len(st[2]) == 1 and not st[3] and len(st[2][0][1]) == 1 and st[2][0][1][0][0] == "goto" \
                and not (st[2][0][0][0] == "func" and st[2][0][0][1] == "chance")
            kind = 2 if arrow or (st[0] == "goto" and st is body[-1]) else 1 if st[0] == "every" else 0
            if kind < step:
                raise _Cant(st[1], "a line in another order than the page has: first what it does each frame, then what it does on a timer, then where it goes")
            step = kind
            if arrow:
                s.setdefault("to", []).append({"when": _cond(st[2][0][0], st[1]), "state": st[2][0][1][0][2]})
            elif kind == 2:
                s.setdefault("to", []).append({"when": {"what": "always"}, "state": st[2]})
            elif kind == 1:
                chance, acts = _chance(st[3])
                s.setdefault("every", []).append({"seconds": _n(st[2], st[1]), "chance": chance, "do": [_act(x) for x in acts]})
            elif st[0] == "if":
                for _, b in st[2]:
                    for x in b:
                        if x[0] != "goto":
                            _act(x)   # (a line in it that has no box anywhere: that one is named)
                raise _Cant(st[1], "an if around actions")
            else:
                s.setdefault("do", []).append(_act(st))
        out.append(s)
    return {"states": out}


def _lines(t):
    return [ln.rstrip() for ln in t.rstrip("\n").split("\n")]


def read(lua, to, id=None, anims=None, sounds=None, base=None, own_shots=None):
    if to not in PAGES:
        raise ValueError("no such page: %r" % (to,))
    text = _lines(lua)

    def cant(line, why):
        line = min(max(int(line or 1), 1), max(len(text), 1))
        shown = text[line - 1].strip() if text else ""
        return {"line": line, "note": "The %s page can't show line %d (%s): %s. Your script stays as it is." % (
            NAMES[to], line, "`%s`" % (shown if len(shown) < 61 else shown[:57] + "...") if shown else "an empty line", why)}
    m = re.search(r'hod\.enemy\(?\s*["\']([^"\']+)["\']', lua)
    id = id or (m.group(1) if m else "enemy")
    try:
        old = enemyback.to_old(lua, anims, sounds, base)
    except enemyback.NotYet as e:
        return cant(*e.problems[0])

    def lua_line(n):
        return old.lines[min(max(n, 1), len(old.lines)) - 1]
    try:
        if to == "timeline":
            try:
                data = enemytimeline.script_to_timeline(old.script)
            except enemytimeline._Unreadable as e:
                return cant(lua_line(e.line), "it was not made there" if e.line <= 1 else e.why)
        else:
            data = {"rules": _rules, "graph": _graph}[to](enemyai.parse(old.script))
    except _Cant as e:
        return cant(lua_line(e.line), e.why)
    except enemyai.ScriptError as e:
        return cant(lua_line(e.line), str(e))
    try:
        again = _lines(to_lua({"level": to, to: data}, id, anims, sounds, base, own_shots))
    except enemyai.ScriptError as e:
        return cant(1, "the page would not take it (%s)" % e)
    for i, (a, b) in enumerate(zip(text, again)):
        if a != b:
            words = a.strip().startswith("--") or "--" in a and a.split("--")[0].rstrip() == b.split("--")[0].rstrip()
            return cant(i + 1, "the page has no place for this comment" if words else "the page would write it differently")
    if len(text) != len(again):
        return cant(min(len(text), len(again)) + 1, "a line more or less than the page writes")
    return {to: data}


def outline(lua):
    """[] for a text Lua can't read."""
    try:
        with luaast.budget():
            return _outline(lua)
    except (luaast.LuaError, RecursionError):
        return []


def _outline(lua):
    c = luaenemy._Check(lua, luaenemy.Kind())
    c.run()
    out = []
    for name, (line, fns) in c.states.items():
        to = []
        for f in fns:
            for r in c.returns(f):
                got = c.leads(r.values[0]) if r.values else set()
                for s, _ in sorted(got or (), key=lambda x: x[1]):
                    luaast.tick(1 + len(to) // 10)
                    if s not in to and s in c.states:
                        to.append(s)
        out.append({"name": name, "line": line, "to": to})
    first = c.first[1] if c.first else None
    out.sort(key=lambda s: (s["name"] != first, s["line"]))
    return out
