"""Enemy grab switches: who may be grabbed, as an author sets it (docs/research/OPENHOD_ENEMY_GRAB.md section 3).

OpenHoD's enemy grab works on any enemy; an author changes the default in two places, the nearer one wins:
- the Enemy Maker's "Can be grabbed" (per enemy type: default / yes / no). The enemy keeps "can_grab": "yes" | "no" (absent =
  default) in the library, the level's custom enemies and the package's recipe; the install copies it into the recipe's
  installed entry, and the type row goes by the enemy's UUID (the one openhod_ids.json declares: forkids.enemy_uuids).
- the Level Editor's "Can be grabbed" (per placement: default / yes / no): an enemy placement's "grab": "yes" | "no" (absent =
  default). A chapter carries the rows as "enemy_grab" in its manifest / mod.json: [{"x", "y", "name", "grab", "layer"?}] (x, y
  as the stage file's enemy record holds them, as boss_rules rows; "layer" "normal" or "hard" when the row is for one
  difficulty only; name "*" for an enemy made from scratch).

At each Start the Mod Loader writes HOD_FEATURE_DATA\\kinds\\enemy_grab.txt from the installed packages (text()) and names the
feature "enemy-grab" in HOD_FEATURES when the file has rows. The OpenHoD side reads it once at boot. Format (line 1 "kinds 1"):
    type <uuid> yes|no
    place[:n|:h] <stage> <x> <y> <name|*> yes|no
No row is the default. The first row for a thing wins.
"""
import json
import os
import re

from .bossrules import NAME_RE, STAGE_RE, LAYERS
from .stage import MAX_X_WORD, MAX_Y_WORD

HUB_ID = "enemy-grab"
FILE = "enemy_grab.txt"
CHOICES = ("yes", "no")


def _int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def clean_choice(label, v):
    """A switch value checked -> "yes" / "no", or None for the default (absent, "" or "default")."""
    if v is None or v == "" or v == "default":
        return None
    if v in CHOICES:
        return v
    from .customenemies import CustomEnemyError
    raise CustomEnemyError("%s: Can be grabbed must be yes, no or default" % label)


def clean_rows(v):
    """Placement rows cleaned: [{"x", "y", "name", "grab", "layer"?}], each placement and difficulty once (the first counts);
    bad rows left out."""
    out, seen = [], set()
    for r in v if isinstance(v, list) else []:
        if not isinstance(r, dict) or r.get("grab") not in CHOICES or not NAME_RE.match(str(r.get("name") or "")):
            continue
        if not (_int(r.get("x")) and _int(r.get("y")) and 0 <= r["x"] <= MAX_X_WORD and 0 <= r["y"] <= MAX_Y_WORD):
            continue
        layer = r.get("layer")
        if layer is not None and layer not in LAYERS:
            continue
        k = (r["x"], r["y"], r["name"], layer)
        if k in seen:
            continue
        seen.add(k)
        out.append(dict({"x": r["x"], "y": r["y"], "name": r["name"], "grab": r["grab"]}, **({"layer": layer} if layer else {})))
    return out


def _layer_rows(layer):
    rows = []
    for e in (layer or {}).get("enemies") or [] if isinstance(layer, dict) else []:
        if not isinstance(e, dict) or e.get("grab") not in CHOICES:
            continue
        name = e.get("name")
        if isinstance(name, str) and name.startswith("@"):   # (made from scratch: named at install, matched by position)
            name = "*"
        rows.append({"x": e.get("x"), "y": e.get("y"), "name": name, "grab": e["grab"]})
    return clean_rows(rows)


def project_rows(project):
    """A level project's rows from its placements' "grab". Each difficulty plays its own layer (Hard with no placements plays
    Normal's): a row the same in both is for both, the others carry their "layer" (as bossrules.project_rows)."""
    if not isinstance(project, dict):
        return []
    normal = _layer_rows(project.get("normal"))
    hard = _layer_rows(project.get("hard") or project.get("normal"))
    rows = [r if r in hard else dict(r, layer="normal") for r in normal]
    rows += [dict(r, layer="hard") for r in hard if r not in normal]
    return clean_rows(rows)


def note_rows(path):
    """The rows of a bossrules.package_note() file; [] for none, a missing or a damaged one."""
    try:
        with open(path, encoding="utf-8") as f:
            v = json.load(f)
        return clean_rows(v.get("enemy_grab")) if os.path.basename(path) == "mod.json" else project_rows(v)
    except (OSError, ValueError, TypeError, AttributeError, RecursionError):
        return []


def type_rows(folder):
    """[(uuid, "yes" | "no")] of the custom enemies an installed package folder made, by the UUID openhod_ids.json gives each
    (forkids.enemy_uuids); an enemy with no UUID of its own is left out (the fork derives one at run time)."""
    from . import customenemies, forkids, safejson
    try:
        with open(os.path.join(folder, *customenemies.RECIPE.split("/")), encoding="utf-8") as f:
            recipe = safejson.load(f)
        inst = recipe.get("installed") if isinstance(recipe.get("installed"), dict) else {}
        made = [o for o in inst.get("enemies") or [] if isinstance(o, dict) and o.get("can_grab") in CHOICES
                and isinstance(o.get("game_name"), str)]
    except (OSError, ValueError, TypeError, AttributeError, RecursionError):
        return []
    if not made:
        return []
    uuids = forkids.enemy_uuids(folder)
    return [(uuids[o["game_name"]], o["can_grab"]) for o in made if o["game_name"] in uuids]


def text(types, stage_rows):
    """The kind file's text for types [(uuid, yes|no)] and stage_rows {stage: rows}, or "" with no row. Of two rows for one
    type the first counts."""
    lines, seen = ["kinds 1"], set()
    for u, v in types:
        if u not in seen and v in CHOICES:
            seen.add(u)
            lines.append("type %s %s" % (u, v))
    for stage in sorted(stage_rows):
        if not STAGE_RE.match(stage):
            continue
        for r in clean_rows(stage_rows[stage]):
            lines.append("place%s %s %d %d %s %s" % (LAYERS.get(r.get("layer"), ""), stage, r["x"], r["y"], r["name"], r["grab"]))
    return "\n".join(lines) + "\n" if len(lines) > 1 else ""
