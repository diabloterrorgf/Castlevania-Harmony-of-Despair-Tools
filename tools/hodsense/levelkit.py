"""hodsense levelkit: a Level Editor level (its exported JSON) -> a starting Game-sense kit file. Offline; no game.

  py -3.12 -I levelkit.py LEVEL.json [-o KIT.json] [--char N] [--difficulty normal|hard] [--copy NAME]
        [--mod FILE[:ID] ..] [--only enemies,items,chests,doors,warps] [--max N] [--no-strike]

The kit it writes (beside the level file unless -o says otherwise) holds:
  set-up   a test copy of the game, the level installed under its own id, the pad mods on, the character started;
  R0       the stage loads and the player is alive;
  then one case per placed object, in a walking order (nearest next, from the player's start): each case is a `nav
  goto` step (the route is planned over the level's collision, walls and mirrors come from the level file) plus its
  check:  enemy   goto --enemy NAME --range 40, then `strike NAME` (PASS = its HP dropped: the enemy was hit);
          item    goto the spot, then `pickup nearest` (PASS = the field item is gone, the player stood on it);
          chest   goto beside it, then `act open nearest` (PASS from the chest state and the save diff);
          door    goto its spot (PASS = arrived within 48 px; the door's own opening is not judged);
          warp    goto the mirror, then `nav warp M<n>` (PASS = the player is at the other end).
A case after a failed one starts where the failed one stopped, so read the first FAIL first.

Coordinates [data, nav kit]: gimmicks are world px as the editor shows them; enemy and player x in the file is twice the
game's x (so the generator halves it for the walking order only: `--enemy NAME` finds the live enemy); y is the feet y.
Spawners (enemies that appear when the player nears) and boss rooms are listed in the kit's "note" and not walked to.
Kits are a start: edit them, add `expect` checks for what your mod does, then `hodsense.py run --check KIT`.
"""
import argparse
import json
import math
import os
import re
import shlex
import sys

KINDS = ("enemies", "items", "chests", "doors", "warps")
DOORS = ("bossDoor", "shutterV", "shutterH")


def gimmick_name(g):
    return str(g.get("name") or "").lstrip("+")


def slug(text):
    s = re.sub(r"[^a-z0-9]+", "", str(text).lower())
    return s or "level"


def _valid_mirror(g):
    try:
        p = str(g["params"])
        [int(p[i:i + 8], 16) for i in range(0, 24, 8)]
        if len(p) >= 32:
            int(p[24:32], 16)   # (the tag word: hs_nav.warps_from_level skips a mirror whose tag does not parse)
        float(g["x"]), float(g["y"])
        return True
    except (KeyError, ValueError, TypeError):
        return False


def targets(level, diff="normal"):
    """-> (start (x, y) in game px, list of target dicts {kind, name, x, y, ...}, notes)."""
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from hodlib.stage import g_px, x_px, y_px
    d = level.get(diff) or level.get("normal") or {}
    pl = d.get("players") or [[160, 735]]
    start = (float(x_px(int(pl[0][0]))), float(y_px(int(pl[0][1]))))
    out, notes, wi = [], [], 0
    for e in d.get("enemies") or []:
        out.append(dict(kind="enemies", name=str(e.get("name") or "enemy"), x=float(x_px(int(e["x"]))), y=float(y_px(int(e["y"])))))
    for g in d.get("gimmicks") or []:
        n = gimmick_name(g)
        x, y = float(g_px(int(float(g.get("x", 0))))), float(g_px(int(float(g.get("y", 0)))))
        if n == "warpMirror":
            if diff != "normal" or not _valid_mirror(g):
                continue   # (hs_nav.warps_from_level reads the normal list and skips bad ones: keep its M<n> numbers)
            out.append(dict(kind="warps", name=n, x=x, y=y, idx=wi))
            wi += 1
        elif n == "treasureBox":
            out.append(dict(kind="chests", name=n, x=x, y=y))
        elif n == "setItem":
            out.append(dict(kind="items", name=n, x=x, y=y))
        elif n in DOORS:
            out.append(dict(kind="doors", name=n, x=x, y=y))
    sp = d.get("spawners") or []
    if sp:
        notes.append("%d spawner(s) (%s) are not walked to: they spawn enemies when the player is near"
                     % (len(sp), ", ".join(sorted({str(s.get("name")) for s in sp}))))
    if level.get("boss_room"):
        notes.append("boss_room %s: no case; add one by hand (goto the room, then strike the boss)" % level["boss_room"])
    return start, out, notes


def order(start, items):
    """Nearest next, from the start (straight-line; the real route is the planner's job)."""
    left, cur, res = list(items), start, []
    while left:
        i = min(range(len(left)), key=lambda k: math.hypot(left[k]["x"] - cur[0], left[k]["y"] - cur[1]))
        t = left.pop(i)
        res.append(t)
        cur = (t["x"], t["y"])
    return res


def make_case(t, n, lvl, strike=True):
    lvl = shlex.quote(lvl)
    en = shlex.quote(t["name"])
    goto = "nav goto %s --warps %s --walls %s --timeout 90"
    xy = "--xy %d %d --tol %d" % (t["x"], t["y"], 12 if t["kind"] == "items" else 40)
    k = t["kind"]
    if k == "enemies":
        steps = [{"hs": "nav goto --enemy %s --range 40 --no-react --warps %s --walls %s --timeout 90"
                        % (en, lvl, lvl)}]
        if strike:
            steps.append({"hs": "strike %s --move x" % en})
        title = "walk to %s (editor x %d) and hit it" % (t["name"], t["x"] * 2)
    elif k == "items":
        steps = [{"hs": goto % (xy, lvl, lvl)}, {"hs": "pickup nearest"}]
        title = "walk to the item at x %d y %d and pick it up" % (t["x"], t["y"])
    elif k == "chests":
        steps = [{"hs": goto % (xy, lvl, lvl)}, {"hs": "act open nearest"}]
        title = "walk to the chest at x %d y %d and open it" % (t["x"], t["y"])
    elif k == "doors":
        steps = [{"hs": goto % (xy.replace("--tol 40", "--tol 48"), lvl, lvl)}]
        title = "walk to the %s at x %d y %d" % (t["name"], t["x"], t["y"])
    else:
        steps = [{"hs": goto % (xy, lvl, lvl)},
                 {"hs": "nav warp M%d --warps %s --walls %s --timeout 30" % (t["idx"], lvl, lvl)}]
        title = "walk to warp mirror %d at x %d y %d and take it" % (t["idx"], t["x"], t["y"])
    return {"id": "T%d" % n, "title": title, "steps": steps}


def build(level, level_ref, diff="normal", char=0, copy=None, mods=(), only=KINDS, limit=60, strike=True,
          step_ref=None):
    """level_ref: the level file relative to the kit (setup.level.json); step_ref: the path the `hs` steps use (they run
    from the checkout root: checkout-relative, else absolute; default = level_ref)."""
    step_ref = step_ref or level_ref
    lid = "zz" + slug(level.get("name") or level.get("title"))[:24]
    start, ts, notes = targets(level, diff)
    ts = [t for t in ts if t["kind"] in only]
    if len(ts) > limit:
        notes.append("%d targets cut to the first %d (--max)" % (len(ts), limit))
    ts = order(start, ts)[:max(limit, 0)]
    cases = [{"id": "R0", "title": "the level loads and the player is alive",
              "steps": [{"wait": "stage", "timeout": 90}, {"read": "status", "as": "st"}],
              "expect": [{"expr": "st['hp'] > 0 and not st['dead']", "what": "player alive"}]}]
    for i, t in enumerate(ts, 1):
        cases.append(make_case(t, i, step_ref, strike))
    setup = {"copy": "game_" + lid[2:], "level": {"json": level_ref, "id": lid, "name": "zz_" + lid[2:],
                                                   "title": str(level.get("title") or level.get("name") or lid)},
             "mods": [], "start": {"fast": True, "character": char}}
    if copy:
        setup["copy"] = copy
    for m in mods:
        k = 2 if re.match(r"^[A-Za-z]:[/\\]", m) else 0   # (a drive letter's colon is not the id separator)
        f, _, mid = m[k:].partition(":")
        f = m[:k] + f
        setup["mods"].append({"file": f, "id": mid or os.path.splitext(os.path.basename(f))[0]})
    kit = {"kit": lid[2:] + "_levelkit", "title": "Generated from %s: reach and check each placed object"
           % os.path.basename(level_ref), "setup": setup,
           "launches": [{"id": "L1", "title": "character %d walks the level" % char, "cases": cases}]}
    if notes:
        cases[0]["note"] = "; ".join(notes)
    return kit, notes


def selftest():
    """Offline: two real levels -> kits that hs_run.validate accepts, with the expected cases."""
    here = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, here)
    import hs_run
    repo = os.path.abspath(os.path.join(here, "..", ".."))
    n = 0
    for rel, kinds in (("examples/Example Castle.json", {"enemies", "chests", "warps", "items", "doors"}),
                       ("examples/levels/Group Switch Example.json", None)):
        p = os.path.join(repo, *rel.split("/"))
        if not os.path.exists(p):
            continue
        lv = json.load(open(p, encoding="utf-8"))
        kit, _ = build(lv, os.path.basename(p))
        errs = hs_run.validate(kit)
        assert not errs, (rel, errs)
        cs = kit["launches"][0]["cases"]
        assert cs[0]["id"] == "R0" and len({c["id"] for c in cs}) == len(cs), rel
        if kinds:
            got = {t["kind"] for t in targets(lv)[1]}
            assert got == kinds, (rel, got)
        n += 1
    lv = {"name": "T", "normal": {"players": [[200, 735]], "enemies": [{"x": 2000, "y": 735, "name": "zombi"},
          {"x": 400, "y": 735, "name": "bat"}], "gimmicks": [{"x": 100, "y": 735, "name": "setItem"}]}}
    kit, _ = build(lv, "t.json")
    assert [c["id"] for c in kit["launches"][0]["cases"]] == ["R0", "T1", "T2", "T3"]
    assert not hs_run.validate(kit)
    print("levelkit selftest ok (%d level files + synthetic)" % n)
    return 0


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    if argv == ["--selftest"]:
        return selftest()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("level")
    ap.add_argument("-o", "--out")
    ap.add_argument("--char", type=int, default=0, help="play_chapter character index (Soma 0, Alucard 1, ...)")
    ap.add_argument("--difficulty", choices=("normal", "hard"), default="normal")
    ap.add_argument("--copy")
    ap.add_argument("--mod", action="append", default=[], help="FILE[:ID] (.hodmod or folder, relative to the kit)")
    ap.add_argument("--only", default=",".join(KINDS))
    ap.add_argument("--max", type=int, default=60)
    ap.add_argument("--no-strike", action="store_true", help="enemy cases only walk up, no hit")
    a = ap.parse_args(argv)
    only = [k.strip() for k in a.only.split(",") if k.strip()]
    bad = [k for k in only if k not in KINDS]
    if bad:
        raise SystemExit("--only: %s (one of %s)" % (bad, ", ".join(KINDS)))
    try:
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        from hodlib import gamepieces
        level = gamepieces.read(a.level)   # (whole, with the parts of the game that its file only names)
    except (OSError, ValueError) as e:
        raise SystemExit("cannot read %s: %s" % (a.level, e))
    out = a.out or os.path.splitext(a.level)[0] + ".kit.json"
    ref = os.path.relpath(os.path.abspath(a.level), os.path.dirname(os.path.abspath(out))).replace("\\", "/")
    lv_abs = os.path.abspath(a.level)
    repo = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
    try:
        inside = os.path.commonpath([repo, lv_abs]) == repo
    except ValueError:
        inside = False
    step_ref = os.path.relpath(lv_abs, repo).replace("\\", "/") if inside else lv_abs.replace("\\", "/")
    kit, notes = build(level, ref, a.difficulty, a.char, a.copy, a.mod, only, a.max, not a.no_strike, step_ref)
    if not inside:
        print("note: the level is outside the checkout, so the kit's nav steps hold its absolute path "
              "(edit them before sharing the kit)")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(kit, f, indent=1)
        f.write("\n")
    print("%s: %d cases (%s)" % (out, len(kit["launches"][0]["cases"]), "; ".join(notes) or "no notes"))
    print("next: py -3.12 -I hodsense.py run --check %s   then run --plan, then run ... --lock-ok" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
