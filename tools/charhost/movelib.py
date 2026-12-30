"""The character builder's move library (CHARACTER_PARTS_LATER_STEPS.md §3, step L3).

Moves are Lua parts in tools/charhost/moves/<id>/ (move.lua + move.json); runner.lua holds the shared input
dispatcher and helpers. A parts file's "moves" list picks them:

    "moves": [{"id": "slide", "params": {"speed": 3.5}, "trigger": "down-jump", "anims": {"slide": 34}}]

Only "id" is required. "anims" gives the body animation for each motion the move plays (its move.json "motions");
a motion left out takes the body's animation of the move's first fallback native motion id the body has.
Native moves from another character (spec v0.31 "borrow", nativemoves.py) share the list:
{"native": {"from": "simon", "state": 23}, "trigger": "up-x", "anims": {"187": 12}}.

check(moves, frame) -> the list normalised (raises MoveError); make(slug, moves, frame, body_motions) -> the pieces the
builder merges into its mod: {"files", "scripts", "data", "motions", "notes"}; catalog() for the page and
handle_get for /api/charbuild/moves. Nothing here reads the game's files.
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
MOVES_DIR = os.path.join(HERE, "moves")
RUNNER = os.path.join(MOVES_DIR, "runner.lua")
MARK = "--@@MOVES@@"
CHARACTER = "@@CHARACTER@@"   # (runner.lua: whose moves they are)
MAX_MOVES = 16
ID_RE = re.compile(r"[a-z][a-z0-9_]{0,31}")   # (fullmatch)

# The runner's triggers (runner.lua TRIGGERS): name -> label for the page
TRIGGERS = {
    "tap2-forward": "Double-tap forward (ground)",
    "down-jump": "Down + Jump (ground)",
    "up-x": "Up + X (ground)",
    "down-x-air": "Down + X (air)",
    "rb": "RB (ground)",
    "x-after-hurt": "X soon after a hit",
    "backdash": "The backdash button (the game's own backdash)",
}


ART_RE = re.compile(r"^art:[A-Za-z0-9_]{1,15}\Z")   # (a custom move's own animation: hodlib/moveart.py)

class MoveError(Exception):
    pass


def _load(mid):
    d = os.path.join(MOVES_DIR, mid)
    with open(os.path.join(d, "move.json"), encoding="utf-8") as f:
        h = json.load(f)
    if h.get("id") != mid:
        raise MoveError("moves/%s/move.json: id %r" % (mid, h.get("id")))
    return h


def catalog():
    """Every move's header (move.json), sorted by id."""
    out = []
    for mid in sorted(os.listdir(MOVES_DIR)):
        if os.path.isfile(os.path.join(MOVES_DIR, mid, "move.json")):
            out.append(_load(mid))
    return out


def _template(frame):
    from charhost import template as T
    return T.load(frame)


def _param(h, name, v):
    d = h["params"][name]
    if d.get("kind") == "bool":
        if not isinstance(v, bool):
            raise MoveError("%s.params.%s: true or false" % (h["id"], name))
        return v
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not d["min"] <= v <= d["max"] or \
            (d.get("whole") and v != int(v)):
        raise MoveError("%s.params.%s: %s%s to %s" % (h["id"], name, "a whole number " if d.get("whole") else "",
                                                      d["min"], d["max"]))
    return int(v) if d.get("whole") else float(v)


def check(moves, frame):
    """The parts file's "moves" for this frame, normalised: [{"id", "params" (every param, defaults filled), "trigger",
    "anims"}]. Refused: an unknown move or one twice, a param out of its range, a trigger the move doesn't take or two
    moves on one trigger, more script states than the frame's free slots, an animation outside 0-254."""
    if moves is None:
        return []
    if not isinstance(moves, list) or len(moves) > MAX_MOVES:
        raise MoveError("moves: a list of up to %d moves" % MAX_MOVES)
    known = {h["id"]: h for h in catalog()}
    t = _template(frame)
    slots = len(t["states"]["slots"])
    out, used, taken, claims, sids = [], 0, {}, [], {}   # claims: [((button, dir, hold), where, who)] the presses taken
    from charhost import nativemoves as N
    from hodlib import charmoves as CM

    def claim(key, who, custom=False):   # (a custom move's hook runs before every trigger, so either order clashes;
        for k, w, c in claims:            # library triggers among themselves keep the trigger-name rule)
            if (c or custom) and c is not custom and CM.inputs_clash(k, key):   # (a move's own edges: its check)
                raise MoveError("%s and %s both start on the same input: pick another for one of them" % (w, who))
        claims.append((key, who, custom))
    for i, m in enumerate(moves):
        if isinstance(m, dict) and "custom" in m:   # (made in the move editor: hodlib/charmoves.py, one slot per node)
            c = _check_custom(m, i, out)
            for key in set(c["inputs"]):
                claim(key, c["custom"]["name"], c["custom"])
            for sid in CM.state_ids(c["custom"]["id"], c["custom"]["model"]):
                if sid in sids:
                    raise MoveError("%s: the script state %s is %s's too: rename a node or the move" % (
                        c["custom"]["name"], sid, sids[sid]))
                sids[sid] = c["custom"]["name"]
            used += c.pop("states")
            del c["inputs"]
            out.append(c)
            continue
        if isinstance(m, dict) and "native" in m:   # (another character's own state: one slot from the top down)
            try:
                n = N.check_one(m, i, frame)
            except N.NativeError as e:
                raise MoveError(str(e)) from None
            what = N.TABLE[(n["native"]["from"], n["native"]["state"])]["label"]
            if any(o.get("native") == n["native"] for o in out):
                raise MoveError("moves: %s is picked twice" % what)
            if n["trigger"] in taken:
                raise MoveError("%s and %s both use the trigger %s: pick another for one of them" % (
                    taken[n["trigger"]], what, TRIGGERS[n["trigger"]]))
            taken[n["trigger"]] = what
            if n["trigger"] in TRIGGER_INPUTS:
                claim(TRIGGER_INPUTS[n["trigger"]], what)
            used += 1
            out.append(n)
            continue
        if not isinstance(m, dict) or set(m) - {"id", "params", "trigger", "anims"}:
            raise MoveError("moves[%d]: {\"id\", \"params\", \"trigger\", \"anims\"}" % i)
        h = known.get(m["id"]) if isinstance(m.get("id"), str) else None
        if h is None:
            raise MoveError("moves[%d].id: one of %s" % (i, ", ".join(sorted(known))))
        if any(o.get("id") == h["id"] for o in out):
            raise MoveError("moves: %s is picked twice" % h["id"])
        params = m.get("params") or {}
        if not isinstance(params, dict) or set(params) - set(h["params"]):
            raise MoveError("%s.params: %s" % (h["id"], ", ".join(h["params"]) or "none"))
        full = {k: _param(h, k, params.get(k, d["default"])) for k, d in h["params"].items()}
        trig = m.get("trigger", h["trigger"])
        if trig not in h["triggers"]:
            raise MoveError("%s.trigger: one of %s" % (h["id"], ", ".join(h["triggers"])))
        if trig in taken:
            raise MoveError("%s and %s both use the trigger %s: pick another for one of them" % (
                taken[trig], h["id"], TRIGGERS[trig]))
        taken[trig] = h["id"]
        if trig in TRIGGER_INPUTS:   # (a custom move on the same press would take it first)
            claim(TRIGGER_INPUTS[trig], h["id"])
        anims = m.get("anims") or {}
        if not isinstance(anims, dict) or set(anims) - set(h["motions"]) or any(
                isinstance(a, bool) or not isinstance(a, int) or not 0 <= a <= 254 for a in anims.values()):
            raise MoveError("%s.anims: {%s: an animation 0-254}" % (h["id"], ", ".join(h["motions"]) or "none"))
        used += h["states"]
        out.append({"id": h["id"], "params": full, "trigger": trig, "anims": dict(anims)})
    if used > slots:
        raise MoveError("moves: %d script states, the %s frame has %d free slots" % (used, frame, slots))
    nat = sum(1 for o in out if "native" in o)
    if nat > min(N.MAX_BORROWS, slots):
        raise MoveError("moves: %d native moves, at most %d" % (nat, min(N.MAX_BORROWS, slots)))
    return out


# The library triggers as the move editor's inputs ((button, dir, hold), where): a custom move may not start on one a
# library move in the same list uses (custom moves' input hooks run first, so the library move would never fire)
TRIGGER_INPUTS = {"down-jump": (("jump", "down", 0.0), "ground"), "up-x": (("x", "up", 0.0), "ground"),
                  "down-x-air": (("x", "down", 0.0), "air"), "rb": (("rb", None, 0.0), "ground"),
                  "x-after-hurt": (("x", None, 0.0), "any"), "backdash": (("backdash", None, 0.0), "ground")}


def custom_id(slug):
    return "cm_" + slug


def _check_custom(m, i, out):
    """A {"custom": {"id", "name"?, "model"}, "anims"?} entry -> {"custom": {"id", "name", "model" (checked)}, "anims",
    "states", "inputs"}."""
    from hodlib import charmoves as CM
    if set(m) - {"custom", "anims"}:
        raise MoveError("moves[%d]: {\"custom\", \"anims\"}" % i)
    c = m["custom"]
    if not isinstance(c, dict) or set(c) - {"id", "name", "model", "layout"}:
        raise MoveError("moves[%d].custom: {\"id\", \"name\", \"model\", \"layout\"}" % i)
    cid = c.get("id")
    if not isinstance(cid, str) or not ID_RE.fullmatch(cid) or len(cid) > 20:
        raise MoveError("moves[%d].custom.id: a-z, 0-9 and _ (up to 20, a letter first)" % i)
    if any(o.get("custom", {}).get("id") == cid for o in out):
        raise MoveError("moves: the move %s is there twice" % cid)
    name = c.get("name", cid)
    if not isinstance(name, str) or not 1 <= len(name) <= 40:
        raise MoveError("%s.name: 1 to 40 characters" % cid)
    try:
        model = CM.check(c.get("model"))
    except CM.B.ModelError as e:
        raise MoveError("%s: %s" % (name, e)) from None
    anims = m.get("anims") or {}
    names = CM.motions(model)
    if not isinstance(anims, dict) or set(anims) - set(names) or any(
            not (isinstance(a, str) and ART_RE.match(a)) and (
                isinstance(a, bool) or not isinstance(a, int) or not 0 <= a <= 254) for a in anims.values()):
        raise MoveError("%s.anims: {%s: an animation 0-254, or \"art:<name>\" (an own animation)}" % (
            cid, ", ".join(names) or "none"))
    lay = c.get("layout") or {}   # (the editor's node places: {"*" or node: [x, y]}; kept, not used by the build)
    keys = {"*"} | {n["name"] for n in model["nodes"]}
    if not isinstance(lay, dict) or set(lay) - keys or any(
            not isinstance(v, list) or len(v) != 2 or any(isinstance(x, bool) or not isinstance(x, (int, float)) or
                                                          not 0 <= x <= 5000 for x in v) for v in lay.values()):
        raise MoveError("%s.layout: {node: [x, y] (0-5000)}" % cid)
    out = {"id": cid, "name": name, "model": model}
    if lay:
        out["layout"] = {k: [round(float(v[0]), 1), round(float(v[1]), 1)] for k, v in lay.items()}
    return {"custom": out, "anims": dict(anims), "states": len(model["nodes"]), "inputs": CM.entry_inputs(model)}


def custom_check(req):
    """POST /api/charbuild/custom_check {"custom": {...}, "anims"?}: one custom move checked and compiled for the move
    editor -> {"states", "motions", "lua", "model"}, or {"error": "node X, track Y, span N: why"}."""
    from hodlib import charmoves as CM
    try:
        if not isinstance(req, dict):
            raise MoveError("not a move: {\"custom\", \"anims\"}")
        c = _check_custom(req, 0, [])
        r = CM.compile_move(c["custom"]["id"], c["custom"]["model"])
    except (MoveError, CM.B.ModelError) as e:
        return {"error": str(e)}
    return {"states": r["states"], "motions": r["motions"], "lua": r["lua"], "model": c["custom"]["model"]}


def motion_name(mid, name, i=None):
    """A motion's name in the motions data file. i: a custom move's anim index (it keeps two long names apart)."""
    return ("mv_%s_%s" % (mid, name if i is None else "%d_%s" % (i + 1, name))).lower()[:40]   # (the motions file: a-z)


def lua(moves, character):
    """The runner script with the chosen moves' bodies (bytes), for the mod's character of that local name."""
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", character):
        raise MoveError("%r is no character's local name" % character)
    with open(RUNNER, encoding="utf-8") as f:
        text = f.read()
    for mark in (MARK, CHARACTER):
        if text.count(mark) != 1:
            raise MoveError("runner.lua: the %s line" % mark)
    text = text.replace(CHARACTER, character)
    parts = []
    from charhost import nativemoves as N
    for m in moves:
        if "native" in m:
            mid, body = N.lib_id(m["native"]["from"], m["native"]["state"]), N.lua_part(m)
        elif "custom" in m:
            from hodlib import charmoves as CM
            mid = custom_id(m["custom"]["id"])
            body = CM.compile_move(m["custom"]["id"], m["custom"]["model"])["lua"]
        else:
            mid = m["id"]
            with open(os.path.join(MOVES_DIR, m["id"], "move.lua"), encoding="utf-8") as f:
                body = f.read()
        parts.append("LIB[%s] = (function()\n%s\nend)()\n" % (json.dumps(mid), body.rstrip("\n")))
    return text.replace(MARK, "".join(parts).rstrip("\n")).encode("utf-8")


def make(slug, moves, frame, body_motions, character=None):
    """The pieces for the mod of a checked "moves" list (check's output): files {zip name: bytes}, scripts [{"id",
    "lua"}] (after the builder's own entry script), data {name: zip name}, motions {name: {"anim"}} (new named motions
    for the motions data file; each takes one of the frame's free motion ids), notes [text]. body_motions: {native
    motion id: animation index} of the chosen body (the fallbacks look there). Empty pieces for no moves. Native moves
    add borrow (the host entry's "borrow" list) and native_motions ({motion id: [animation, how]}: the frame's motion
    ids their donor code plays, which the builder remaps in the motions file)."""
    out = {"files": {}, "scripts": [], "data": {}, "motions": {}, "notes": []}
    if not moves:
        return out
    out.update(borrow=[], native_motions={})
    t = _template(frame)
    known = {h["id"]: h for h in catalog()}
    from hodlib import behaviourmod
    free, _count = behaviourmod.host_motions(frame)
    cfg = {"idle": t["states"]["idle"], "fall": t["states"]["fall"], "moves": []}
    bm = {int(k): v for k, v in (body_motions or {}).items()}
    from charhost import nativemoves as N
    natives = [m for m in moves if "native" in m]
    if natives:
        try:
            out["native_motions"], nn = N.motions(natives, body_motions)
        except N.NativeError as e:
            raise MoveError(str(e)) from None
        out["notes"] += nn
        out["borrow"] = N.host_borrow(natives)
    for m in moves:
        if "native" in m:   # (the runner's trigger enters the borrowed state by its name)
            d, s = m["native"]["from"], m["native"]["state"]
            cfg["moves"].append({"id": N.lib_id(d, s), "params": {"state": N.borrow_name(d, s)},
                                 "trigger": m["trigger"], "motions": {}})
            continue
        if "custom" in m:   # (its inputs are its own: no runner trigger; its motions by the anim track's names)
            from hodlib import charmoves as CM
            cid, names = custom_id(m["custom"]["id"]), {}
            for i, name in enumerate(CM.motions(m["custom"]["model"])):
                a = m["anims"].get(name)
                if a is None:
                    a = 0
                    out["notes"].append("%s: no animation picked for %s: it shows animation 0 (pick one)" % (
                        m["custom"]["name"], name))
                mn = motion_name(cid, name, i)
                if mn in out["motions"]:
                    raise MoveError("moves: two motions named %s: rename one" % mn)
                if isinstance(a, str):   # ("art:<name>": charbuild resolves own animations before make)
                    raise MoveError("%s: own animation %s: not resolved to an index" % (m["custom"]["name"], a[4:]))
                out["motions"][mn] = {"anim": int(a)}
                names[name] = mn
            cfg["moves"].append({"id": cid, "params": {}, "motions": names})
            continue
        h = known[m["id"]]
        names = {}
        for name, d in h["motions"].items():
            a = m["anims"].get(name)
            if a is None:
                a = next((bm[f] for f in d.get("fallback", []) if bm.get(f) is not None), None)
            if a is None:
                a = 0
                out["notes"].append("%s: the body has none of motions %s for %s: it shows animation 0 (pick one)" % (
                    h["name"], ", ".join(map(str, d.get("fallback", []))), d.get("label", name)))
            mn = motion_name(h["id"], name)
            if mn in out["motions"]:
                raise MoveError("moves: two motions named %s: rename one" % mn)
            out["motions"][mn] = {"anim": int(a)}
            names[name] = mn
        cfg["moves"].append({"id": h["id"], "params": m["params"], "trigger": m["trigger"], "motions": names})
    if len(out["motions"]) > free:
        raise MoveError("moves: %d new motions, the %s frame has %d free motion ids" % (len(out["motions"]), frame, free))
    sid = (slug + "-moves")[:40]
    script = "files/behaviour/%s/moves.lua" % slug
    data = "files/behaviour/%s/moves.json" % slug
    out["files"][script] = lua(moves, character or slug)
    out["files"][data] = json.dumps(cfg, indent=1).encode("utf-8")
    out["scripts"].append({"id": sid, "lua": script})
    out["data"]["moves"] = data
    return out


def handle_get(h, url, q):
    """/api/charbuild/moves: the catalog and the trigger names (no game files); the panels' scripts: /charbuild_moves.js
    (the library), /charbuild_custom.js with /bh_graph.js and /bh_tracks.js (the move editor)."""
    js = ("/charbuild_moves.js", "/charbuild_custom.js", "/bh_graph.js", "/bh_tracks.js")
    if url.path != "/api/charbuild/moves" and url.path not in js:
        return False
    from hodlib import charviewer
    mv = charviewer._modview()
    if url.path in js:
        mv._page_file(h, url.path[1:], "text/javascript; charset=utf-8")
        return True
    from charhost import nativemoves
    mv._json(h, {"moves": catalog(), "triggers": TRIGGERS, "natives": nativemoves.catalog(),
                 "slots": {k: len(_template(k)["states"]["slots"]) for k in _frames()}})
    return True


def _frames():
    from charhost import charbuild
    return list(charbuild.CHARACTERS)
