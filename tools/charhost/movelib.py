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
MAX_MOVES = 16
ID_RE = re.compile(r"^[a-z][a-z0-9_]{0,31}$")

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
    out, used, taken = [], 0, {}
    from charhost import nativemoves as N
    for i, m in enumerate(moves):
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


def motion_name(mid, name):
    return ("mv_%s_%s" % (mid, name))[:40]


def lua(moves):
    """The runner script with the chosen moves' bodies (bytes)."""
    with open(RUNNER, encoding="utf-8") as f:
        text = f.read()
    if text.count(MARK) != 1:
        raise MoveError("runner.lua: the %s line" % MARK)
    parts = []
    from charhost import nativemoves as N
    for m in moves:
        if "native" in m:
            mid, body = N.lib_id(m["native"]["from"], m["native"]["state"]), N.lua_part(m)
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
    cfg = {"character": character or slug, "idle": t["states"]["idle"], "fall": t["states"]["fall"], "moves": []}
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
            out["motions"][mn] = {"anim": int(a)}
            names[name] = mn
        cfg["moves"].append({"id": h["id"], "params": m["params"], "trigger": m["trigger"], "motions": names})
    if len(out["motions"]) > free:
        raise MoveError("moves: %d new motions, the %s frame has %d free motion ids" % (len(out["motions"]), frame, free))
    sid = (slug + "-moves")[:40]
    script = "files/behaviour/%s/moves.lua" % slug
    data = "files/behaviour/%s/moves.json" % slug
    out["files"][script] = lua(moves)
    out["files"][data] = json.dumps(cfg, indent=1).encode("utf-8")
    out["scripts"].append({"id": sid, "lua": script})
    out["data"]["moves"] = data
    return out


def handle_get(h, url, q):
    """/api/charbuild/moves: the catalog and the trigger names (no game files); /charbuild_moves.js: the panel."""
    if url.path not in ("/api/charbuild/moves", "/charbuild_moves.js"):
        return False
    from hodlib import charviewer
    mv = charviewer._modview()
    if url.path == "/charbuild_moves.js":
        mv._page_file(h, "charbuild_moves.js", "text/javascript; charset=utf-8")
        return True
    from charhost import nativemoves
    mv._json(h, {"moves": catalog(), "triggers": TRIGGERS, "natives": nativemoves.catalog(),
                 "slots": {k: len(_template(k)["states"]["slots"]) for k in _frames()}})
    return True


def _frames():
    from charhost import charbuild
    return list(charbuild.CHARACTERS)
