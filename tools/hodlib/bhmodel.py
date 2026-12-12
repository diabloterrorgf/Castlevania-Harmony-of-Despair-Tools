"""The behaviour editors' shared block model (docs/research/EM_TIMELINE_EDITOR_PLAN.md §12.2).

One model, two views (a timeline of one node's tracks, a graph of nodes and edges), two compilers: enemies keep their
sequential lanes (hodlib/enemytimeline.py -> HoD Script); playable host characters use nodes with tracks of spans
(hodlib/charmoves.py -> a move part for the move library's runner, tools/charhost/moves/runner.lua).

    {"nodes": [{"name", "length", "tracks": {"anim": [span], "hit": [span], "move": [span], "invuln": [span],
                                             "events": [{"at", "do", ...}]}, "end": {"to": "idle" | NODE}}],
     "edges": [{"from": "*" | NODE, "to": NODE, "on": INPUT, "window": [at, len]?}]}

A span is {"at", "len", ...its own fields}: inside its node (0 <= at, at + len <= length), on the 0.05 s grid, no two
spans of one track overlapping. check(model, kinds) normalises a model and raises ModelError("node X, track Y, span N:
why"). Nothing here knows a target's language: the compilers own that.
"""
import json
import re

GRID = 0.05            # seconds: every time snaps to it (the editors' snap)
MAX_LENGTH = 10.0      # seconds a node may last
MAX_NODES = 12         # nodes in one model (a character's free script slots are at most 16)
MAX_SPANS = 16         # spans per track
MAX_EVENTS = 16
MAX_EDGES = 32
MAX_JSON = 40000       # characters of the model's JSON (as the enemy AI's form)
NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,23}")   # (fullmatch)

# inputs (characters): the pad bits of the runner (runner.lua B); "forward" / "back" follow the facing
BUTTONS = ("x", "y", "b", "jump", "rb", "backdash")
DIRS = ("forward", "back", "up", "down")
WHERE = ("ground", "air", "any")


class ModelError(ValueError):
    pass


def snap(v):
    """A time on the grid (rounded to the nearest 0.05 s, three decimals)."""
    return round(round(float(v) / GRID) * GRID, 3)


def num(v, lo, hi, what, whole=False):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or not lo <= v <= hi or (whole and v != int(v)):
        raise ModelError("%s: %s%s to %s" % (what, "a whole number " if whole else "", lo, hi))
    return int(v) if whole else float(v)


def name(v, what, reserved=()):
    if not isinstance(v, str) or not NAME_RE.fullmatch(v) or v.lower() in reserved:
        raise ModelError("%s: letters, digits and _ (up to 24, not a digit first%s)" % (
            what, ", not " + "/".join(sorted(reserved)) if reserved else ""))
    return v


def check_input(on, what):
    """An input: {"button", "dir"?, "hold"?, "where"?} -> normalised (dir None, hold 0, where "ground")."""
    if not isinstance(on, dict) or set(on) - {"button", "dir", "hold", "where"}:
        raise ModelError("%s: {\"button\", \"dir\", \"hold\", \"where\"}" % what)
    b = on.get("button")
    if b not in BUTTONS:
        raise ModelError("%s.button: one of %s" % (what, ", ".join(BUTTONS)))
    d = on.get("dir")
    if d is not None and d not in DIRS:
        raise ModelError("%s.dir: one of %s, or none" % (what, ", ".join(DIRS)))
    hold = snap(num(on.get("hold", 0), 0, 3, what + ".hold"))
    if hold and d is not None:
        raise ModelError("%s: a hold takes no direction" % what)
    if hold and b == "backdash":
        raise ModelError("%s: the backdash button can't be held (the game dashes at once)" % what)
    where = on.get("where", "ground")
    if where not in WHERE:
        raise ModelError("%s.where: one of %s" % (what, ", ".join(WHERE)))
    return {"button": b, "dir": d, "hold": hold, "where": where}


def input_key(on):
    """Two inputs clash when they would fire on the same press in the same place."""
    return (on["button"], on["dir"], on["hold"])


def check_spans(spans, length, what, fields):
    """A track's spans: [{"at", "len", **fields(span, what) }] sorted by time, inside the node, no overlap."""
    if not isinstance(spans, list) or len(spans) > MAX_SPANS:
        raise ModelError("%s: a list of up to %d spans" % (what, MAX_SPANS))
    out = []
    for i, s in enumerate(spans):
        w = "%s, span %d" % (what, i + 1)
        if not isinstance(s, dict):
            raise ModelError(w + ": an object")
        at = snap(num(s.get("at", 0), 0, MAX_LENGTH, w + ".at"))
        ln = snap(num(s.get("len", GRID), GRID, MAX_LENGTH, w + ".len"))
        if at + ln > length + 1e-9:
            raise ModelError("%s: ends at %s s, after the node's end (%s s)" % (w, round(at + ln, 3), length))
        x = {"at": at, "len": ln}
        x.update(fields(s, w))
        out.append(x)
    out.sort(key=lambda x: x["at"])
    for a, b in zip(out, out[1:]):
        if b["at"] < a["at"] + a["len"] - 1e-9:
            raise ModelError("%s: two spans overlap at %s s" % (what, b["at"]))
    return out


def check(model, node_fields, edge_check=None, reserved=()):
    """The shared checks of a model. node_fields(node, normalised_node_so_far, what) -> the target's fields of a node
    (its tracks, end); edge_check(edge, names, what) -> the target's fields of an edge. Returns the normalised model."""
    if not isinstance(model, dict) or set(model) - {"nodes", "edges"}:
        raise ModelError("the model: {\"nodes\", \"edges\"}")
    if len(json.dumps(model)) > MAX_JSON:
        raise ModelError("the model is too big (over %d characters)" % MAX_JSON)
    nodes = model.get("nodes")
    if not isinstance(nodes, list) or not 1 <= len(nodes) <= MAX_NODES:
        raise ModelError("nodes: 1 to %d" % MAX_NODES)
    names = []
    for i, n in enumerate(nodes):
        if not isinstance(n, dict):
            raise ModelError("node %d: an object" % (i + 1))
        nm = name(n.get("name"), "node %d's name" % (i + 1), reserved)
        if nm in names:
            raise ModelError("node %s: the name is used twice" % nm)
        names.append(nm)
    out_nodes = []
    for n in nodes:
        what = "node %s" % n["name"]
        x = {"name": n["name"], "length": snap(num(n.get("length", 1), GRID, MAX_LENGTH, what + ".length"))}
        x.update(node_fields(n, x, what, names))
        out_nodes.append(x)
    edges = model.get("edges", [])
    if not isinstance(edges, list) or len(edges) > MAX_EDGES:
        raise ModelError("edges: a list of up to %d" % MAX_EDGES)
    out_edges = []
    for i, e in enumerate(edges):
        what = "edge %d" % (i + 1)
        if not isinstance(e, dict):
            raise ModelError(what + ": an object")
        if e.get("from") != "*" and e.get("from") not in names:
            raise ModelError("%s.from: \"*\" (from standing, walking or jumping) or one of %s" % (what, ", ".join(names)))
        if e.get("to") not in names:
            raise ModelError("%s.to: one of %s" % (what, ", ".join(names)))
        x = {"from": e["from"], "to": e["to"]}
        if edge_check:
            x.update(edge_check(e, x, what, {n["name"]: n for n in out_nodes}))
        out_edges.append(x)
    return {"nodes": out_nodes, "edges": out_edges}
