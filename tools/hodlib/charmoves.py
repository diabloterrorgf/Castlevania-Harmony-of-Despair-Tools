"""Character moves made in the graph / timeline editor -> a move part for the move library (Lua).

docs/research/EM_TIMELINE_EDITOR_PLAN.md §12.3. The model is hodlib/bhmodel.py's: nodes (one script state each) with
tracks of spans, and edges (inputs). compile_move(name, model) -> {"lua": the body of a move part, the same shape as
tools/charhost/moves/<id>/move.lua (`return function(M) ... return {states, input, hurt} end`), "motions": {motion
name: label} the anim track names (the builder maps them to the body's animations as a library move's), "states":
the number of script states}. Every call it writes is one the behaviour API already has: hod.state's motion,
hod.play_motion, hod.strike (through the runner's M.hit), hod.set velocity.x / velocity.y (M.vx / M.vy), hod.get mp,
hod.spend_mp, hod.sound, hod.reset_attack, hod.set_state, hod.vars and the runner's input event words; invulnerable
windows answer the hurt event with {cancel = true}.

How a move runs: the runner calls its `input` hook first on every read (before the library triggers). An edge fires on
its input (button, direction + button with the runner's one-or-two-reads-early rule, or a button held N s, once per
hold) in its place: an edge from "*" from a ground or air state of the game's own (runner ground_state / air_state),
an edge from a node only while that node runs and its time is inside the edge's window (a cancel). The node's MP cost
and cooldown are checked there; the hook enters the target with hod.set_state and returns the read with the edge's
button taken out. A node's state then runs its tracks each frame by its own clock and ends after its length: in idle
(on the floor) or the fall state (in the air), or in the node its end names.
"""
import json
import re

from hodlib import bhmodel as B

LUA_BITS = {"x": 0x20, "y": 0x40, "b": 0x80, "jump": 0x10, "rb": 0x100, "backdash": 0x200,
            "up": 0x4, "down": 0x8}
EVENTS = ("sound", "voice", "reset_attack")
RESERVED = ("idle", "fall")
MAX_HIT = 400          # px: a hit box's half sizes and offsets
MAX_V = 3000           # px/s: hod.set velocity's range
MAX_KEYS = 127         # hod.strike keys 1-127 (0 is the library moves'): one per hit span, so two hits don't share a
                       # target's repeat window
CUE_RE = re.compile(r"[A-Za-z0-9_]{1,48}")   # (ASCII only: the Lua literal is written by json.dumps; no "-": hod.sound
                                              # raises on it, bh_sound.h, which turns the whole mod off)
OWN_CUE_RE = re.compile(r"own:[A-Z][A-Z0-9_]{0,15}")   # (an extra line of the character's Voice part: charhost/charvoice.py
                                                       # names its bank's cue before the build compiles the move)
MAX_REPEAT = 2.0       # s: hod.strike's repeat range is 0-2 (bh_strike.h raises past it); a longer hit can land again


class MoveError(B.ModelError):
    pass


def _f(v):
    """A Lua number (no exponent)."""
    v = float(v)
    return str(int(v)) if v == int(v) else repr(round(v, 4))


def _s(v):
    return json.dumps(v)   # (a Lua string literal: JSON's escapes are Lua's for these texts)


def _cue(v, what):
    if not isinstance(v, str) or not (CUE_RE.fullmatch(v) or OWN_CUE_RE.fullmatch(v)):
        raise MoveError("%s: a cue name (letters, digits and _, up to 48), or \"own:<NAME>\" (an extra voice line)" % what)
    return v


def _node_fields(n, x, what, names):
    L = x["length"]
    if set(n) - {"name", "length", "tracks", "end", "mp", "cooldown", "air"}:
        raise MoveError("%s: {\"name\", \"length\", \"tracks\", \"end\", \"mp\", \"cooldown\", \"air\"}" % what)
    t = n.get("tracks") or {}
    if not isinstance(t, dict) or set(t) - {"anim", "hit", "move", "invuln", "events"}:
        raise MoveError("%s.tracks: anim, hit, move, invuln, events" % what)

    def anim(s, w):
        m = s.get("motion")
        return {"motion": B.name(m, w + ".motion")}

    def hit(s, w):
        return {"ahead": B.num(s.get("ahead", 24), -MAX_HIT, MAX_HIT, w + ".ahead"),
                "up": B.num(s.get("up", 0), -MAX_HIT, MAX_HIT, w + ".up"),
                "hw": B.num(s.get("hw", 16), 1, MAX_HIT, w + ".hw"),
                "hh": B.num(s.get("hh", 16), 1, MAX_HIT, w + ".hh"),
                "power": B.num(s.get("power", 1), 0.1, 10, w + ".power")}

    def move(s, w):
        if s.get("vx") is None and s.get("vy") is None:
            raise MoveError(w + ": a vx (forward, px/s) or a vy (px/s, negative is up), or both")
        o = {"once": bool(s.get("once", False))}
        if s.get("keep") and not o["once"]:
            o["keep"] = True   # (no stop at its end: the speed carries on, as the game's own physics take it)
        for k in ("vx", "vy"):
            if s.get(k) is not None:
                o[k] = B.num(s[k], -MAX_V, MAX_V, w + "." + k)
        return o

    out = {"tracks": {}}
    for k, f in (("anim", anim), ("hit", hit), ("move", move), ("invuln", lambda s, w: {})):
        out["tracks"][k] = B.check_spans(t.get(k, []), L, "%s, track %s" % (what, k), f)
    a = out["tracks"]["anim"]
    if not a or a[0]["at"] != 0:
        raise MoveError("%s, track anim: the first animation starts at 0 s (it is the state's own motion)" % what)
    ev = t.get("events", [])
    if not isinstance(ev, list) or len(ev) > B.MAX_EVENTS:
        raise MoveError("%s, track events: a list of up to %d" % (what, B.MAX_EVENTS))
    evs = []
    for i, e in enumerate(ev):
        w = "%s, track events, event %d" % (what, i + 1)
        if not isinstance(e, dict) or e.get("do") not in EVENTS:
            raise MoveError("%s: {\"at\", \"do\": %s}" % (w, " / ".join(EVENTS)))
        at = B.snap(B.num(e.get("at", 0), 0, L, w + ".at"))
        x = {"at": at, "do": e["do"]}
        if e["do"] in ("sound", "voice"):
            x["cue"] = _cue(e.get("cue"), w + ".cue")
        evs.append(x)
    out["tracks"]["events"] = sorted(evs, key=lambda e: e["at"])
    out["mp"] = B.num(n.get("mp", 0), 0, 999, what + ".mp", whole=True)
    out["cooldown"] = B.snap(B.num(n.get("cooldown", 0), 0, 60, what + ".cooldown"))
    end = n.get("end") or {"to": "idle"}
    if not isinstance(end, dict) or (end.get("to") != "idle" and end.get("to") not in names):
        raise MoveError("%s.end: {\"to\": \"idle\"} or a node (%s)" % (what, ", ".join(names)))
    out["end"] = {"to": end["to"]}
    out["air"] = bool(n.get("air", False))   # (an air move: the game keeps its gravity and doesn't land it into idle)
    return out


def _edge_fields(e, x, what, nodes):
    if set(e) - {"from", "to", "on", "window"}:
        raise MoveError("%s: {\"from\", \"to\", \"on\", \"window\"}" % what)
    o = {"on": B.check_input(e.get("on"), what + ".on")}
    if e["from"] == "*":
        if e.get("window") is not None:
            raise MoveError("%s: an edge from \"*\" has no window (it fires from the game's own states)" % what)
    else:
        w = e.get("window")
        L = nodes[e["from"]]["length"]
        if not isinstance(w, list) or len(w) != 2:
            raise MoveError("%s.window: [at, len] inside %s (the cancel window)" % (what, e["from"]))
        at, ln = B.snap(B.num(w[0], 0, L, what + ".window at")), B.snap(B.num(w[1], B.GRID, L, what + ".window len"))
        if at + ln > L + 1e-9:
            raise MoveError("%s.window: ends after %s's end (%s s)" % (what, e["from"], L))
        o["window"] = [at, ln]
    return o


def places_overlap(a, b):
    """Two "where"s that can both hold at once (ground / air / any)."""
    return a == b or "any" in (a, b)


def inputs_clash(a, b):
    """Two inputs ((button, dir, hold), where) that one press could fire both of: the same button in overlapping
    places, and the same direction or one of them with none (a plain X also fires on Up + X; a hold keeps every press
    of its button)."""
    (ba, da, _ha), wa = a
    (bb, db, _hb), wb = b
    return ba == bb and places_overlap(wa, wb) and (da == db or da is None or db is None)


def _walk(starts, nexts):
    seen, todo = set(), list(starts)
    while todo:
        x = todo.pop()
        if x not in seen:
            seen.add(x)
            todo += nexts(x)
    return seen


def check(model):
    """The model normalised for a character, or MoveError. Also refused: a node nothing leads to from "*" (it could
    never run), an end that never gets back to idle (an end to itself or a ring of ends), a node that can run in the
    air (an air or "any" start, or a cancel / end from an air node) without "air" (the game would end it at once), and
    two edges from one place that one press could fire both of (only the first would)."""
    m = B.check(model, _node_fields, _edge_fields, RESERVED)
    nodes = {n["name"]: n for n in m["nodes"]}
    if sum(len(n["tracks"]["hit"]) for n in m["nodes"]) > MAX_KEYS:
        raise MoveError("at most %d hit boxes in one move (each has its own strike key)" % MAX_KEYS)
    if not any(e["from"] == "*" for e in m["edges"]):
        raise MoveError("the move needs an input arrow from \"*\" (standing, walking or jumping) to start it")
    for n in m["nodes"]:   # every end gets back to idle
        path, at = [n["name"]], n["end"]["to"]
        while at != "idle":
            if at in path:
                raise MoveError("node %s: its end never gets back to idle (%s)" % (
                    n["name"], " -> ".join(path[path.index(at):] + [at])))
            path.append(at)
            at = nodes[at]["end"]["to"]

    def nexts(x):
        out = [e["to"] for e in m["edges"] if e["from"] == x]
        if nodes[x]["end"]["to"] != "idle":
            out.append(nodes[x]["end"]["to"])
        return out
    reach = _walk([e["to"] for e in m["edges"] if e["from"] == "*"], nexts)
    for n in m["nodes"]:
        if n["name"] not in reach:
            raise MoveError("node %s: nothing leads to it from \"*\" (add an input arrow to it)" % n["name"])
    air = _walk([e["to"] for e in m["edges"] if e["from"] == "*" and e["on"]["where"] != "ground"],
                lambda x: nexts(x) if nodes[x]["air"] else [])
    for n in m["nodes"]:
        if n["name"] in air and not n["air"]:
            raise MoveError("node %s: it can start in the air (an air or \"any\" input, or after an air node): make it"
                            " an air node" % n["name"])
    E = m["edges"]
    for j, b in enumerate(E):
        for i in range(j):
            a = E[i]
            if a["from"] != b["from"] or a["on"]["button"] != b["on"]["button"]:
                continue
            if a["from"] == "*":
                if not places_overlap(a["on"]["where"], b["on"]["where"]):
                    continue
            elif not (a["window"][0] < b["window"][0] + b["window"][1] - 1e-9 and
                      b["window"][0] < a["window"][0] + a["window"][1] - 1e-9):
                continue
            if B.input_key(a["on"]) == B.input_key(b["on"]):
                raise MoveError("edge %d: edge %d already fires on this input from there" % (j + 1, i + 1))
            if a["on"]["hold"] or b["on"]["hold"]:
                raise MoveError("edge %d: edge %d holds or presses the same button from there: only one could fire"
                                " (use another button)" % (j + 1, i + 1))
    return m


def motions(model):
    """The anim track's motion names, in first use order: {name: name} (the builder's "anims" keys)."""
    out = {}
    for n in model["nodes"]:
        for s in n["tracks"]["anim"]:
            out.setdefault(s["motion"], s["motion"])
    return out


def entry_inputs(model):
    """The inputs that start the move from the game's own states: [(input_key, where)] (the builder checks them against
    the library moves' triggers)."""
    return [(B.input_key(e["on"]), e["on"]["where"]) for e in model["edges"] if e["from"] == "*"]


def _sid(slug, i, node):
    # (the proxy's script-state ids: a-z, 0-9 and -, up to 40; the index keeps two long names apart)
    return ("cm-%s-%d-%s" % (slug, i + 1, node)).lower().replace("_", "-")[:40]


def state_ids(slug, model):
    """The script-state ids of a checked model's nodes, in order (movelib refuses two equal ones across moves)."""
    return [_sid(slug, i, n["name"]) for i, n in enumerate(model["nodes"])]


def compile_move(slug, model):
    """A checked-or-raw model -> {"lua", "motions", "states"}. slug: the move's id in the moves list (a-z0-9_)."""
    m = check(model)
    sids = {n["name"]: _sid(slug, i, n["name"]) for i, n in enumerate(m["nodes"])}
    w = []
    a = w.append
    a("-- %s: made in the Character Builder's move editor (hodlib/charmoves.py); edit it there, not here" % slug)
    a("return function(M)")
    a("  local B = M.B")
    a("  local RA, RP = rawget(hod, 'reset_attack'), rawget(hod, 'is_replay')   -- (newer proxies only)")
    a("  local K, KH, KB = %s, %s, %s   -- (this move's own player vars: two custom moves never share them)" % (
        _s("cm:" + slug), _s("cm:" + slug + ":hold"), _s("cm:" + slug + ":back")))
    a("  local function C(p) local v = hod.vars(p) v[K] = v[K] or {} return v[K] end")
    a("  local function cross(t0, t, at) return at > t0 and at <= t end")
    a("  local function inside(t, at, len) return t > at and t <= at + len + 1e-6 end")
    a("  local function fwd(p) return p.facing == -1 and B.left or B.right end")
    a("  local function bck(p) return p.facing == -1 and B.right or B.left end")
    a("  local function dirbit(p, d) if d == 'forward' then return fwd(p) elseif d == 'back' then return bck(p)"
      " elseif d == 'up' then return B.up elseif d == 'down' then return B.down end return 0 end")
    a("  local function done(p, to)")
    a("    if to then hod.set_state(p, to) elseif M.landed(p, M.get_vy(p)) then hod.set_state(p, M.IDLE)"
      " else hod.set_state(p, M.FALL) end")
    a("  end")
    # nodes
    a("  local NODE = {}")
    for n in m["nodes"]:
        a("  NODE[%s] = {sid = %s, mp = %d, cooldown = %s, len = %s}" % (
            _s(n["name"]), _s(sids[n["name"]]), n["mp"], _f(n["cooldown"]), _f(n["length"])))
    a("  local states = {}")
    key = [0]
    for n in m["nodes"]:
        nm, tr = n["name"], n["tracks"]
        first = tr["anim"][0]["motion"]
        a("  states[#states + 1] = {id = %s, motion = M.motion(%s), mirror = true%s," % (
            _s(sids[nm]), _s(first), ", air = true" if n["air"] else ""))
        a("    enter = function(p)")
        a("      local c = C(p)")
        a("      c.node, c.t, c.dir = %s, 0, M.facing(p)" % _s(nm))
        if n["mp"]:
            a("      hod.spend_mp(p, %d)" % n["mp"])
        if n["cooldown"]:
            a("      c.ready = c.ready or {}")
            a("      c.ready[%s] = (hod.vars(p).t or 0) + %s" % (_s(nm), _f(n["cooldown"])))
        for e in tr["events"]:
            if e["at"] == 0:
                a("      " + _event(e))
        a("    end,")
        a("    update = function(p, dt)")
        a("      local c = C(p)")
        a("      if c.node ~= %s then" % _s(nm))
        zero = " ".join(_event(e) for e in tr["events"] if e["at"] == 0 and e["do"] != "reset_attack")
        a("        if RP and RP() then c.node, c.t, c.dir = %s, 0, M.facing(p)%s else done(p) return end"
          "   -- (another machine's copy: enter ran only on the owner's)" % (_s(nm), " " + zero if zero else ""))
        a("      end")
        a("      local t0 = c.t")
        a("      local t = t0 + M.dt(dt)")
        a("      c.t = t")
        for s in tr["anim"][1:]:
            a("      if cross(t0, t, %s) then hod.play_motion(p, M.motion(%s)) end" % (_f(s["at"]), _s(s["motion"])))
        for e in tr["events"]:
            if e["at"] > 0:
                a("      if cross(t0, t, %s) then %s end" % (_f(e["at"]), _event(e)))
        # A held span's speed stops at its end (the library moves zero it themselves; the game would keep it): the
        # component it set goes back to 0 on the first frame after the span (inside() is false there), or on the
        # node's last frame when the span runs to the node's end, unless the span keeps it ("keep") or a span (held or
        # once) setting that component starts right at its end. A cancel out of the node mid-span stops it too
        # (STOP below); a hurt does not (the game's knockback must stay).
        last = []
        for s in tr["move"]:
            if s["once"] or s.get("keep"):
                continue
            end = s["at"] + s["len"]
            stops = [k for k in ("vx", "vy") if k in s and not any(
                k in o and o is not s and abs(o["at"] - end) < 1e-9 for o in tr["move"])]
            z = " ".join("M.vx(p, 0)" if k == "vx" else "M.vy(p, 0)" for k in stops)
            if not stops:
                continue
            if end >= n["length"] - 1e-9:
                last.append(z)
            else:
                a("      if t0 <= %s + 1e-6 and t > %s + 1e-6 then %s end   -- (the span's end: its speed stops)" % (
                    _f(end), _f(end), z))
        for s in tr["move"]:
            test = "cross(t0, t, %s) or (t0 == 0 and %s == 0)" % (_f(s["at"]), _f(s["at"])) if s["once"] else \
                "inside(t, %s, %s)" % (_f(s["at"]), _f(s["len"]))
            if s["once"] and s["at"] == 0:
                test = "t0 == 0"
            parts = []
            if "vx" in s:
                parts.append("M.vx(p, c.dir * %s)" % _f(s["vx"]))
            if "vy" in s:
                parts.append("M.vy(p, %s)" % _f(s["vy"]))
            a("      if %s then %s end" % (test, " ".join(parts)))
        for s in tr["hit"]:
            key[0] += 1
            a("      if inside(t, %s, %s) then M.hit(p, c.dir, {ahead = %s, up = %s, hw = %s, hh = %s, "
              "power = M.power(p, %s), [\"repeat\"] = %s, key = %d}) end" % (
                  _f(s["at"]), _f(s["len"]), _f(s["ahead"]), _f(s["up"]), _f(s["hw"]), _f(s["hh"]), _f(s["power"]),
                  _f(min(max(s["len"], 2 / 60), MAX_REPEAT)), key[0]))
        to = n["end"]["to"]
        a("      if t >= %s - 1e-6 then %sdone(p, %s) end" % (_f(n["length"]), "".join(z + " " for z in last),
                                                          "nil" if to == "idle" else _s(sids[to])))
        a("    end,")
        a("    exit = function(p) local c = C(p) if c.node == %s then c.node = nil end end," % _s(nm))
        a("  }")
    # edges
    a("  local EDGES = {   -- (a direction + button before a plain one: both fire on X, the first wins)")
    for e in sorted(m["edges"], key=lambda e: e["on"]["dir"] is None):
        on = e["on"]
        a("    {from = %s, to = %s, button = %d, dir = %s, hold = %s, where = %s%s}," % (
            _s(e["from"]), _s(e["to"]), LUA_BITS[on["button"]], _s(on["dir"]) if on["dir"] else "nil",
            _f(on["hold"]), _s(on["where"]),
            ", at = %s, len = %s" % (_f(e["window"][0]), _f(e["window"][1])) if "window" in e else ""))
    a("  }")
    # a cancel leaving a node inside a held span: the speeds it set stop (the next node's spans set their own)
    a("  local STOP = {}")
    for n in m["nodes"]:
        held = [s for s in n["tracks"]["move"] if not s["once"] and not s.get("keep")]
        if not held:
            continue
        parts = []
        for s in held:
            z = " ".join(("M.vx(p, 0)" if k == "vx" else "M.vy(p, 0)") for k in ("vx", "vy") if k in s)
            parts.append("if inside(t, %s, %s) then %s end" % (_f(s["at"]), _f(s["len"]), z))
        a("  STOP[%s] = function(p, t) %s end" % (_s(n["name"]), " ".join(parts)))
    a("  local function place_ok(p, s, c, e)")
    a("    if e.from == '*' then")
    a("      if c.node then return false end")
    a("      if e.where == 'ground' then return M.ground_state(s) end")
    a("      if e.where == 'air' then return M.air_state(s) end")
    a("      return M.ground_state(s) or M.air_state(s)")
    a("    end")
    a("    return c.node == e.from and inside(c.t or 0, e.at, e.len)")
    a("  end")
    a("  local function can_enter(p, c, e, now)")
    a("    local n = NODE[e.to]")
    a("    if n.mp > 0 then local mp = p.mp if type(mp) ~= 'number' or mp < n.mp then return false end end")
    a("    if c.ready and c.ready[e.to] and now < c.ready[e.to] then return false end")
    a("    return true")
    a("  end")
    a("  local function pressed_ok(p, e, held, pressed, v, now)")
    a("    local d = e.dir and dirbit(p, e.dir) or 0")
    a("    if e.hold > 0 then")
    a("      local h = v.hold and v.hold[e.button]")
    a("      return held & e.button ~= 0 and h ~= nil and not h.fired and now - h.t >= e.hold - 1e-6, h")
    a("    end")
    a("    if pressed & e.button ~= 0 and held & d == d then return true end")
    a("    if d ~= 0 and pressed & d ~= 0 and held & e.button ~= 0 and v.back then   -- (the button a read or two"
      " before the direction)")
    a("      for i = 2, 3 do local r = v.back[i] if r and now - r.t <= 0.051 and r.pressed & e.button ~= 0 then"
      " return true end end")
    a("    end")
    a("    return false")
    a("  end")
    a("  local function input(p, s, held, pressed, v)")
    a("    local c, now = C(p), v.t or 0")
    a("    v[KH] = v[KH] or {}")
    a("    local hold = v[KH]")
    a("    for _, bit in ipairs({%s}) do" % ", ".join(str(LUA_BITS[b]) for b in B.BUTTONS))
    a("      if pressed & bit ~= 0 then hold[bit] = {t = now} elseif held & bit == 0 then hold[bit] = nil end")
    a("    end")
    a("    local bk = v[KB]")
    a("    v[KB] = {{pressed = pressed, t = now}, bk and bk[1] or nil, bk and bk[2] or nil}")
    a("    local bv = {t = now, back = v[KB], hold = hold}")
    a("    local strip = 0   -- (a hold edge's button, while it charges: the game's own move never sees it)")
    a("    for _, e in ipairs(EDGES) do")
    a("      if place_ok(p, s, c, e) then")
    a("        local ok, h = pressed_ok(p, e, held, pressed, bv, now)")
    a("        local t_from = c.t or 0")
    a("        if ok and can_enter(p, c, e, now) and hod.set_state(p, NODE[e.to].sid) then")
    a("          if e.from ~= '*' and STOP[e.from] then STOP[e.from](p, t_from) end")
    a("          if h then h.fired = true end")
    a("          v[KB] = nil")
    a("          return {buttons = held & ~(e.button | strip), pressed = pressed & ~(e.button | strip)}")
    a("        end")
    a("        if e.hold > 0 and held & e.button ~= 0 and not (h and h.fired) and can_enter(p, c, e, now) then"
      " strip = strip | e.button end")
    a("      end")
    a("    end")
    a("    if strip ~= 0 then return {buttons = held & ~strip, pressed = pressed & ~strip, go_on = true} end")
    a("  end")
    inv = [(n["name"], s) for n in m["nodes"] for s in n["tracks"]["invuln"]]
    a("  local function hurt(target, v)")
    if inv:
        a("    local c = v[K]")
        a("    if not c or not c.node then return nil end")
        for nm, s in inv:
            a("    if c.node == %s and inside(c.t or 0, %s, %s) then return {cancel = true} end" % (
                _s(nm), _f(s["at"]), _f(s["len"])))
    a("    return nil")
    a("  end")
    a("  local function spawn(p, v) v[K], v[KH], v[KB] = nil, nil, nil end   -- (no old clocks after a respawn)")
    a("  return {states = states, input = input, hurt = hurt, spawn = spawn}")
    a("end")
    return {"lua": "\n".join(w) + "\n", "motions": motions(m), "states": len(m["nodes"]), "model": m}


def _event(e):
    if e["do"] in ("sound", "voice"):
        # (an extra line compiled outside a build, in the move editor: a name no bank has, as ":" would raise)
        return "hod.sound(%s, p.x, p.y)" % _s(e["cue"].replace("own:", "VX_OWN_"))
    return "if RA then RA(p) end"
