"""Enemy patrol paths: placed stock enemies walk (or fly) a level's paths until they notice a player.

Research and design: docs/research/ENEMY_PATROL_PATHS.md. The HoD proxy's engine kind enemy_paths (hub feature
"enemy-paths", tools/hodproxy/enemypaths.h) moves a recorded placement along its path while its own class is in one of
its idle states, and lets go the moment the class's own wake test fires (or it is hit): the fight is the class's own.

In a level (each layer "normal" / "hard" its own, as placements are):
- "paths": [{"id": from 1, "name"?, "points": [[x, y], ...] (2 or more, stage pixels), "mode": "loop" | "pingpong" |
  "once", "speed": px/s (1-480), "pause": seconds at each point (0-10), "resume": true (back on the path when it is
  idle again; false: once it noticed a player it stays the game's)}]
- an enemy placement's "path": id (a path of the same layer).

A chapter carries them as "enemy_paths" in its manifest / mod.json: {"paths": [{... "layer"}], "links": [{"x", "y",
"name", "path", "layer"?}]} (x, y as the stage file's enemy record holds them; "layer" "normal" / "hard" for one
difficulty, none for both; a path's "layer" is always given). A level with paths needs Enhanced Level Editor Features
(MOD_ID); at each Start the Mod Loader writes HOD_FEATURE_DATA\\kinds\\enemy_paths.txt from the installed custom
chapters (text()), never for a stage an official package has (the default chapters stay vanilla).
"""
import json
import os
import re

from . import toolcaps
from .stage import MAX_X_WORD, MAX_Y_WORD, x_px, y_px

MOD_ID = "collision-shapes"   # (Enhanced Level Editor Features: its engine kinds; the proxy row "enemy-paths")
HUB_ID = "enemy-paths"
FILE = "enemy_paths.txt"
MAX_ID = 999999999            # (a path's id in a level; _stage_lines gives the kind file's)
NAME_RE = re.compile(r"^[\x21-\x7e]{1,18}\Z")   # (a record name: 16; "<class>.*" for the longest class: 17)
COPY_SUFFIX = ".*"            # (a row for the Enemy Maker copies of a class: "<class>.*" matches "<class>.<pp><k>")
ANY_ROW = "*"                 # (a game mod's scripted enemy: any name at its spot; the proxy's record is AI-only)
STAGE_RE = re.compile(r"^[A-Za-z0-9_]{1,31}\Z")
LAYERS = {"normal": ":n", "hard": ":h"}
MODES = {"loop": 0, "pingpong": 1, "once": 2}
HARD_ID = 5000                # (a Hard path's id in the kind file: its own id + 5000, so both layers share a stage; a
#                               stage with an id from 5000 up has its paths numbered 1, 2, ... there instead)

# The classes a path may move (enemypaths.h kClasses: name -> flyer), and Enemy Maker copies of them (path_class).
# Bosses, the minibosses whose wake or entrance is scripted, enemies that never move or start hidden (the zombie
# underground) and any class whose idle states weren't read are not here (docs/research/ENEMY_PATROL_PATHS.md §7, §10).
CLASSES = {"ya_skl": False, "axe_am": False, "succ": False, "minoHD": False, "sf_bor": True, "eye": True, "harpy": True,
           "fu_he": True, "imp": True, "majo": True,
           # (bigger classes, §8: Glasya Labolas hops by its own lunge; the Succubus only when placed with "No disguise")
           "grasha": False, "sakyu": False,
           # (the base game's DLC enemies: matched by their placed name; ENEMY_PATROL_PATHS.md §7)
           "DLL_FCbat": True, "DLL_FCbigbat": True, "DLL_FCcrow": True, "DLL_PSgaibon": True,
           "DLL_FuKetsugan": True}
OLD = frozenset(CLASSES)      # (what every game with paths moves; an OpenHoD build that moves more lists its classes in
#                               its stamp, "path_classes": known())
CLASSES.update({"DLL_FCskl": False, "DLL_FCaxe": False, "DLL_FCpanther": False, "DLL_FClance": False,
                "DLL_FuFugubara": False, "DLL_FuSimon": False,
                "DLL_FCaltair": True, "DLL_FCzombi": False, "DLL_FuHiguruma": False, "DLL_PSkillerf": True,
                "DLL_PSukobach": True, "DLL_FuHannya": True, "DLL_PSanfauglir": False, "DLL_PSberrigan": False,
                "DLL_FCmummy": False, "DLL_FCfranc": False,
                "DLL_FCnomi": False, "DLL_FuHisyouka": False, "DLL_FCmedusa": True})   # (the first two hop)
# (a build that moves these also lets a copy with a script beside its base's AI follow, until the script moves it)
SCRIPTS_WITH = "DLL_PSanfauglir"
# (... and one that moves this: a copy whose script says `move path`, of any DLC enemy but the bosses)
MOVE_PATH_WITH = "DLL_FCnomi"
# Why a DLC enemy doesn't follow a path (a level maker reads it)
_BOSS = "it is a boss: its fight depends on where it stands"
_FIXED = "it never leaves its place"
WHY_NOT = {"DLL_PsBeel": _BOSS, "DLL_Region": _BOSS, "DLL_Ryukotsu": _BOSS, "DLL_FcDracula": _BOSS, "DLL_FCdeath": _BOSS,
           "DLL_FuDokugan": _BOSS, "DLL_FuKyokotsu": _BOSS, "DLL_FuRyukibi": _BOSS,
           "DLL_FCbonep": _FIXED, "DLL_FCwhitedra": _FIXED, "DLL_FuHbsr": _FIXED, "DLL_PSfishh": _FIXED,
           "DLL_FCfishman": "it starts hidden under water", "DLL_FCghost": "it is invisible until a player is near",
           "DLL_FCredskl": "it starts as a heap of bones, and walks only toward a player",
           "DLL_FCmeduhead": "it always starts at the edge of its own area"}


def known(exe=None):
    """(the classes the target game, or the one at `exe`, moves along paths; whether copies of DLC enemies go by their base
    there)."""
    exe = exe or toolcaps.tool_exe()
    try:
        from . import enemyproxy, gamepaths
        got = enemyproxy.fork_path_classes(gamepaths.game_exe(exe) or exe) if exe else None
    except Exception:   # (a missing or unreadable exe)
        got = None
    return (OLD, False) if got is None else (frozenset(got) & frozenset(CLASSES), True)


def title(cls):
    """An enemy's name as the game shows it."""
    from . import gamenames
    return next((g.title for g in gamenames.names()["enemy"].values() if g.key == cls), cls)


def on_game(row, classes, copies):
    """Whether a game that knows `classes` (known()) moves a kind-file row."""
    n = str(row or "")
    cls = row_class(n)
    if cls in WHY_NOT:   # (a DLC enemy's copy whose script follows the path)
        return MOVE_PATH_WITH in classes
    if cls not in CLASSES:   # ("*", or a copy whose AI follows the path)
        return True
    return cls in classes and (copies or not (cls.startswith("DLL_") and n.endswith(COPY_SUFFIX)))


def _custom(name, custom_enemies):
    return next((c for c in custom_enemies or [] if isinstance(c, dict) and "@" + str(c.get("id")) == name), None)


def path_class(name, custom_enemies=None):
    """(class, row name, None) for a placement name a path can move, else (None, None, why). A stock class of CLASSES
    is its own row and the proxy moves it while its class is idle. An Enemy Maker copy "@<id>" (its custom_enemies
    entry) is the row "<base>.*", which the proxy matches against the copy's installed name "<base>.<pp><k>" at the same
    spot (of a DLC enemy: by the enemy it is made from): a copy of a class of CLASSES whose AI, if any, keeps the class's own ("original" or "extend": the proxy moves
    it until its AI first moves it, and `move path` hands it back to the path), or a copy of any base-game enemy (not
    a boss) with an AI ("replace" or "extend"), which follows the path when its AI says `move path` (path_by "ai"). A
    game mod's enemy ("mod:<mod>/<module>") is the row "*" (any name at its spot: its installed name is a per-package
    variant): its script follows the path with hod.enemy_path (path_by "script"). A copy of a DLC enemy the same
    way: with its base's AI, alone or beside a script (until that moves it), or by its script's `move path` (any but a boss). Never a base-game enemy's module clone, an enemy made from scratch or a copy made a boss. Which of
    them the player's game knows: known()."""
    name = str(name or "")
    if name in CLASSES:
        return name, name, None
    if name in WHY_NOT:
        return None, None, "a path can't move this enemy: %s" % WHY_NOT[name]
    if not name.startswith("@"):
        return None, None, ("a path can't move this enemy (only: %s; Enemy Maker copies of them; copies of base-game "
                            "enemies whose AI says `move path`; game mods' scripted enemies)" % ", ".join(sorted(CLASSES)))
    ce = _custom(name, custom_enemies)
    if ce is None:
        return None, None, "its Enemy Maker enemy isn't in this level"
    base = str(ce.get("base") or "")
    if ce.get("boss") is True or (isinstance(ce.get("clone"), dict) and ce["clone"].get("boss") is True):
        return None, None, "this Enemy Maker copy is made a boss: bosses don't follow paths"
    if base.startswith("mod:"):
        return ANY_ROW, ANY_ROW, None
    ai = ce.get("ai") if isinstance(ce.get("ai"), dict) else None
    mode = ai.get("mode", "original") if ai else "original"
    if base.startswith("DLL_") and not ce.get("own"):
        if base not in CLASSES and (WHY_NOT.get(base) == _BOSS or mode not in ("replace", "extend")):
            return None, None, "a path can't move this Enemy Maker copy: %s" % WHY_NOT.get(base, _FIXED)
        return base, base + COPY_SUFFIX, None
    if ce.get("clone") or ce.get("own"):
        return None, None, ("a path can't move this Enemy Maker enemy: enemies made from scratch run their AI in their "
                            "own module, which has no paths")
    from .customenemies import BASE_GAME, BASE_GAME_BOSSES
    if base in CLASSES and mode != "replace":
        return base, base + COPY_SUFFIX, None
    if base in BASE_GAME and base not in BASE_GAME_BOSSES and mode in ("replace", "extend"):
        return base, base + COPY_SUFFIX, None
    return None, None, ("a path can't move this Enemy Maker copy: a copy of %s follows a path by itself, a copy of "
                        "another base-game enemy only with an AI that says `move path`" % ", ".join(sorted(CLASSES)))


def path_by(name, custom_enemies=None):
    """Who moves a placement along its path: "hook" (the proxy, while its class is idle), "ai" (its Enemy Maker AI's
    `move path`), "script" (its game mod's script: hod.enemy_path), or None when no path can move it."""
    cls, _row, _why = path_class(name, custom_enemies)
    if not cls:
        return None
    if cls == ANY_ROW:
        return "script"
    ce = _custom(str(name), custom_enemies) if str(name).startswith("@") else None
    ai = ce.get("ai") if ce and isinstance(ce.get("ai"), dict) else None
    mode = ai.get("mode", "original") if ai else "original"
    return "hook" if cls in CLASSES and mode != "replace" else "ai"


def ai_says_path(ce):
    """True when an Enemy Maker enemy's AI has a `move path` line (or can't be read: no warning then)."""
    ai = ce.get("ai") if isinstance(ce, dict) else None
    if not isinstance(ai, dict):
        return False
    try:
        from . import enemyai
        script = enemyai.check(ai)[1]
    except Exception:   # (its own check says what is wrong with it)
        return True
    return bool(re.search(r"(?m)^\s*move\s+path\b", script or ""))


def row_class(row_name):
    """The class of a kind-file row name ("ya_skl", "ya_skl.*", any base-game "<class>.*", or "*"), or None."""
    n = str(row_name or "")
    if n == ANY_ROW:
        return ANY_ROW
    copy = n.endswith(COPY_SUFFIX)
    n = n[:-len(COPY_SUFFIX)] if copy else n
    if n in CLASSES:
        return n
    if copy:
        from .customenemies import BASE_GAME, BASE_GAME_BOSSES
        if n in WHY_NOT:   # (a copy of a DLC enemy whose own AI follows no path: its script does)
            return n if WHY_NOT[n] != _BOSS else None
        return n if n in BASE_GAME and n not in BASE_GAME_BOSSES else None
    return None


def _int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def clean_path(p):
    """A path cleaned ({"id", "points", "mode", "speed", "pause", "resume"}), or None when it can't be used."""
    if not isinstance(p, dict) or not _int(p.get("id")) or not 1 <= p["id"] <= MAX_ID:
        return None
    pts = []
    for q in p.get("points") if isinstance(p.get("points"), list) else []:
        if isinstance(q, (list, tuple)) and len(q) == 2 and _num(q[0]) and _num(q[1]):
            x, y = int(round(q[0])), int(round(q[1]))
            if -4096 <= x <= 65535 and -4096 <= y <= 65535:
                pts.append([x, y])
    if len(pts) < 2:   # (none for too many: text() leaves out what the game can't hold)
        return None
    speed = p.get("speed", 60)
    pause = p.get("pause", 0.5)
    speed = int(round(speed)) if _num(speed) else 60
    pause = float(pause) if _num(pause) else 0.5
    return {"id": p["id"], "points": pts, "mode": p.get("mode") if p.get("mode") in MODES else "pingpong",
            "speed": min(480, max(1, speed)), "pause": min(10.0, max(0.0, pause)), "resume": p.get("resume") is not False}


def _layer(project, name):
    lay = project.get(name) if isinstance(project, dict) else None
    if name == "hard" and not (isinstance(lay, dict) and lay.get("enemies")):   # (Hard with no placements plays Normal's)
        lay = project.get("normal")
    return lay if isinstance(lay, dict) else {}


def _layer_data(lay, ces=None):
    paths = {}
    for p in lay.get("paths") if isinstance(lay.get("paths"), list) else []:
        c = clean_path(p)
        if c and c["id"] not in paths:
            paths[c["id"]] = c
    links = []
    for e in lay.get("enemies") or []:
        if not isinstance(e, dict) or not _int(e.get("path")) or e["path"] not in paths:
            continue
        row = path_class(e.get("name"), ces)[1]
        if not row or not (_int(e.get("x")) and _int(e.get("y"))):
            continue
        if 0 <= e["x"] <= MAX_X_WORD and 0 <= e["y"] <= MAX_Y_WORD:
            links.append({"x": e["x"], "y": e["y"], "name": row, "path": e["path"]})
    used = {k["path"] for k in links}
    return [paths[i] for i in sorted(paths) if i in used], links


def project_data(project):
    """A level's manifest data {"paths", "links"} (both layers, as clean_data gives), or None with no linked paths."""
    if not isinstance(project, dict):
        return None
    out = {"paths": [], "links": []}
    same = _layer(project, "hard") is _layer(project, "normal")   # (Hard plays Normal's: its links once, for both)
    for name in ("normal", "hard"):
        paths, links = _layer_data(_layer(project, name), project.get("custom_enemies"))
        out["paths"] += [dict(p, layer=name) for p in paths]
        if not (same and name == "hard"):
            out["links"] += [dict(k, **({} if same else {"layer": name})) for k in links]
    return clean_data(out)


def clean_data(v):
    """Manifest data cleaned: {"paths": [...], "links": [...]} with only usable entries, or None when nothing is left
    (none is left out for its number: text() leaves a stage the game's tables can't hold out whole, and names it).
    A link with no "layer" is for both difficulties (its path id must then be in both layers)."""
    if not isinstance(v, dict):
        return None
    paths, seen = [], set()
    for p in v.get("paths") if isinstance(v.get("paths"), list) else []:
        c = clean_path(p)
        lay = p.get("layer") if isinstance(p, dict) else None
        if c and lay in LAYERS and (lay, c["id"]) not in seen:
            seen.add((lay, c["id"]))
            paths.append(dict(c, layer=lay))
    links, lseen = [], set()
    for k in v.get("links") if isinstance(v.get("links"), list) else []:
        if not isinstance(k, dict) or not NAME_RE.match(str(k.get("name") or "")) or not row_class(k.get("name")):
            continue
        if not (_int(k.get("x")) and _int(k.get("y")) and 0 <= k["x"] <= MAX_X_WORD and 0 <= k["y"] <= MAX_Y_WORD):
            continue
        lay = k.get("layer")
        if lay is not None and lay not in LAYERS:
            continue
        need = [lay] if lay else list(LAYERS)
        if not _int(k.get("path")) or any((n, k["path"]) not in seen for n in need):
            continue
        key = (k["x"], k["y"], k["name"], lay)
        if key in lseen:
            continue
        lseen.add(key)
        links.append(dict({"x": k["x"], "y": k["y"], "name": k["name"], "path": k["path"]}, **({"layer": lay} if lay else {})))
    used = {(n, k["path"]) for k in links for n in ([k["layer"]] if k.get("layer") else list(LAYERS))}
    paths = [p for p in paths if (p["layer"], p["id"]) in used]
    return {"paths": paths, "links": links} if links else None


def problems(project):
    """The level check's lines: a path on an enemy a path can't move, a link to a path that isn't there, a path too
    short, and a walker's path whose points lie far above or below it (walkers follow a path's x only)."""
    out, caps = [], toolcaps.limits()
    if not isinstance(project, dict):
        return out
    here = known()
    for name in ("normal", "hard"):
        lay = project.get(name)
        if not isinstance(lay, dict):
            continue
        raw = {p.get("id"): p for p in lay.get("paths") or [] if isinstance(p, dict)}
        for e in lay.get("enemies") or []:
            if not isinstance(e, dict) or e.get("path") in (None, 0):
                continue
            where = "%s at (%s, %s) (%s)" % (e.get("name"), x_px(e.get("x") or 0), y_px(e.get("y") or 0), name)
            cls, _row, why = path_class(e.get("name"), project.get("custom_enemies"))
            if not cls:
                out.append("%s has a patrol path, but %s: it stands as the game places it" % (where, why))
                continue
            ce = _custom(str(e.get("name")), project.get("custom_enemies")) or {}
            script = ce["ai"].get("mode") if _row.startswith("DLL_") and isinstance(ce.get("ai"), dict) else None
            if not on_game(_row, *here) or (script == "extend" and SCRIPTS_WITH not in here[0]) or \
                    (script == "replace" and MOVE_PATH_WITH not in here[0]):
                out.append("%s has a patrol path, but %s can't move this enemy along one (a newer OpenHoD can): it stands as "
                           "the game places it" % (where, toolcaps.game_name()))
            p = raw.get(e.get("path"))
            c = clean_path(p) if p else None
            if not c or toolcaps.over(len(c["points"]), caps["path_points"]):
                out.append("%s: its patrol path %s %s" % (where, e.get("path"), (
                    "has %d points: at most %d on %s, so the enemy stands still" % (
                        len(c["points"]), caps["path_points"], toolcaps.game_name())
                    if c else "is missing or has fewer than 2 points")))
                continue
            if path_by(e.get("name"), project.get("custom_enemies")) == "ai" and \
                    not ai_says_path(_custom(str(e.get("name")), project.get("custom_enemies"))):
                out.append("%s has a patrol path, but its AI never says `move path`: it won't follow it" % where)
            if cls in CLASSES and not CLASSES[cls]:
                ey = y_px(e.get("y") or 0)
                if any(abs(q[1] - ey) > 64 for q in c["points"]):
                    out.append("%s walks: it follows its path's x only, on the floor it stands on; points far above or "
                               "below it are not reached" % where)
    d = project_data(project)
    rows = len(_stage_lines("s", d)[1]) if d else 0
    cap = caps["patrol_links"]
    if toolcaps.over(rows, cap):
        out.append("%d enemies are on patrol paths (Hard's count apart when it has its own): at most %d per level on %s, so that "
                   "several chapters fit in the game's %d together; past that the Mod Loader may leave this level's paths "
                   "out" % (rows, cap, toolcaps.game_name(), caps["all_path_links"]))
    return out


def rows_from_content(content_dir, skip_stages=()):
    """{stage name: manifest data} for the installed custom packages in content_dir (HoDMod_NN mod.json "enemy_paths",
    HoDEditor_NN editor_project.json), leaving out the stages in skip_stages (the official packages' stages)."""
    from .stagetime import _stage_of
    out = {}
    try:
        names = sorted(os.listdir(content_dir)) if content_dir and os.path.isdir(content_dir) else []
    except OSError:
        names = []
    for d in names:
        full = os.path.join(content_dir, d)
        if d.endswith(".old") or not os.path.isdir(full):
            continue
        data = None
        try:
            if d.startswith("HoDMod_"):
                with open(os.path.join(full, "mod.json"), encoding="utf-8") as f:
                    data = clean_data(json.load(f).get("enemy_paths"))
            elif d.startswith("HoDEditor_"):
                with open(os.path.join(full, "editor_project.json"), encoding="utf-8") as f:
                    data = project_data(json.load(f))
        except (OSError, ValueError, TypeError, AttributeError, RecursionError):
            data = None
        if data:
            stage = _stage_of(full)
            if stage and STAGE_RE.match(stage) and stage not in skip_stages:
                out[stage] = data
    return out


def _stage_lines(stage, d):
    """One stage's (pts lines, path lines). A placement linked in both layers to the same path (a Hard layer with no
    enemies plays Normal's, so its paths are Normal's again) is one row for both difficulties on Normal's path: the
    Hard copy takes no room in the proxy's tables."""
    def same(lay_a, lay_b, pid):
        a, b = by.get((lay_a, pid)), by.get((lay_b, pid))
        return a is not None and b is not None and dict(a, layer=0) == dict(b, layer=0)

    by = {(p["layer"], p["id"]): p for p in d["paths"]}
    rows, seen = [], set()   # ((x, y, name, path id), layers it is for)
    for k in d["links"]:
        key = (k["x"], k["y"], k["name"], k["path"])
        for lay in [k["layer"]] if k.get("layer") else list(LAYERS):
            if (key, lay) not in seen:
                seen.add((key, lay))
                rows.append((key, lay))
    plain = all(p["id"] < HARD_ID for p in d["paths"])
    numbers = {(p["layer"], p["id"]): p["id"] + (HARD_ID if p["layer"] == "hard" else 0) if plain else i + 1
               for i, p in enumerate(d["paths"])}   # (a path's id in the kind file)
    out, used = [], set()
    for key, lay in rows:
        both = (key, "normal") in seen and (key, "hard") in seen and same("normal", "hard", key[3])
        if both and lay == "hard":
            continue   # (written once, with Normal's)
        lay_of_path = "normal" if both else lay
        pid = numbers[lay_of_path, key[3]]
        out.append("path%s %s %d %d %s %d" % ("" if both else LAYERS[lay], stage, key[0], key[1], key[2], pid))
        used.add((lay_of_path, key[3]))
    pts = []
    for p in d["paths"]:
        if (p["layer"], p["id"]) in used:
            pts.append("pts %s %d %d %d %d %d %s" % (
                stage, numbers[p["layer"], p["id"]], MODES[p["mode"]], p["speed"],
                int(round(p["pause"] * 60)), 1 if p["resume"] else 0, " ".join("%d %d" % (q[0], q[1]) for q in p["points"])))
    return pts, out


def _short_paths(d, most):
    """(d without the paths of more than `most` points and the links to them, or None with nothing left; whether any
    went)"""
    long = {(p["layer"], p["id"]) for p in d["paths"] if toolcaps.over(len(p["points"]), most)}
    if not long:
        return d, False
    return clean_data({"paths": [p for p in d["paths"] if (p["layer"], p["id"]) not in long], "links": d["links"]}), True


def _on_game(d, classes, copies):
    """(d without the links of enemies the game doesn't move, or None with nothing left; the class names that went)"""
    bad = {k["name"] for k in d["links"] if not on_game(k["name"], classes, copies)}
    if not bad:
        return d, []
    return (clean_data({"paths": d["paths"], "links": [k for k in d["links"] if k["name"] not in bad]}),
            sorted({row_class(n) for n in bad}))


def text(stage_data, skip_stages=(), first=(), dropped=None, caps=toolcaps.WREX, moves=None, unmoved=None):
    """The kind file's text for {stage: manifest data}, or "" with nothing to write (gate 2: no stage of skip_stages,
    which are the official packages' stages). What is over the game's limits (caps: toolcaps.limits of the game) is left
    out: a path with more than "path_points" points alone (its stage goes into dropped), and of "all_paths" paths and
    "all_path_links" placements in all, whole stages: the stages of
    first (the editor's Play copy) go in first, then the others by name, and a stage that doesn't fit whole is left out
    whole (its enemies stand as the game places them): its name goes into dropped (a list) and a "drop <stage> <paths>
    <placements>" line into the file, which the proxy writes to hodproxy.log. moves: known() of the
    game (None: not asked): the links of enemies it does not move are left out, and unmoved (a dict) gets {stage: their classes}."""
    pts_lines, path_lines, drop_lines = [], [], []
    order = list(dict.fromkeys(s for s in first if s in stage_data)) + sorted(s for s in stage_data if s not in first)
    for stage in order:
        if not STAGE_RE.match(str(stage)) or stage in skip_stages:
            continue
        d = clean_data(stage_data[stage])
        if not d:
            continue
        if moves is not None:
            d, gone = _on_game(d, *moves)
            if gone and unmoved is not None:
                unmoved[stage] = gone
            if not d:
                continue
        d, some = _short_paths(d, caps["path_points"])
        pts, rows = _stage_lines(stage, d) if d else ([], [])
        full = toolcaps.over(len(pts_lines) + len(pts), caps["all_paths"]) or \
            toolcaps.over(len(path_lines) + len(rows), caps["all_path_links"])
        if (some or full) and dropped is not None:
            dropped.append(stage)
        if full:
            drop_lines.append("drop %s %d %d" % (stage, len(pts), len(rows)))
            continue
        pts_lines += pts
        path_lines += rows
    if not path_lines:
        return ""
    return "\n".join(["kinds 1"] + drop_lines + pts_lines + path_lines) + "\n"
