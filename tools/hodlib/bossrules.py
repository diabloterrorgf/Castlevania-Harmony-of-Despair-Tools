"""Boss rules: a level's Target tags at the stage start and the enemies that must all be beaten before it clears.

Research and design: docs/research/MULTI_BOSS.md. The game has one boss slot (the first boss-flagged enemy placed): it
gets the intro's one Target tag and its defeat clears the stage. The HoD proxy's engine kind boss_rules (hub feature
"boss-rules", tools/hodproxy/bossrules.h) changes that for the placements a level marks:

- "boss_tag": true on an enemy placement: the intro pans to it with a Target tag (in placement order). A tagged
  placement that is not required is a decoy.
- "boss_need": true: the stage clears only once every such placement is beaten (any order; the boss chest comes then).

Any placement can carry them: a stock boss, a copy or clone, an enemy made from scratch, a normal enemy. The placement
keeps them in the level (the editor's project, Play's editor_project.json); a chapter carries the rows as "boss_rules"
in its manifest / mod.json: [{"kind": "tag"|"need", "x", "y", "name", "layer"?}] (x, y as the stage file's enemy record
holds them; "layer" "normal" or "hard" when the row is for one difficulty only, none for both; name "*" for an enemy
made from scratch, whose record name is given at install: the row then matches by position). A level with rows needs Enhanced Level Editor Features (MOD_ID), which turns the engine kinds on; at each Start
the Mod Loader writes HOD_FEATURE_DATA\\kinds\\boss_rules.txt from the installed chapters (text()).

Enemy-switch groups (docs/research/ENEMY_GATES.md): "gates": [1, ...] (toolcaps "gate_id" the highest) on an enemy placement puts it in those groups;
an enemySwitch gimmick whose params word 1 is GATE_MAGIC | id (the editor's "Watches: group id") fires the gimmicks
linked under it once every placement of its group is beaten, instead of watching the nearest enemy. Rows
{"kind": "gate", "x", "y", "name", "gate": id, "layer"?}; a file with them starts "kinds 2" and needs a proxy with
GATES_MARK.

Stage bosses (docs/research/ANY_ENEMY_BOSS.md §5): "boss": true on an enemy placement (the editor's "Stage boss" box)
makes it the stage's boss whatever enemy it is: a Target tag, must be beaten, and, in the proxy, the boss byte before
its HP is set (boss HP and attack scaling, the boss slot) plus the boss music when a player reaches it, faded when every
stage boss is beaten. Rows {"kind": "boss", "x", "y", "name", "layer"?}; a file with them starts "kinds 3" and needs a
proxy with BOSS_MARK (text(..., boss=False) writes them as a tag row and a need row for an older proxy).

Camera intro off (MULTI_BOSS.md §5 "Camera intro off"): "boss_intro": false on a Stage boss (the editor's "Camera intro"
box, on unless it says false) takes his Target and his camera pan at the stage start away and nothing else. His row
carries "intro": False and goes out as "bossnopan" for an OpenHoD build whose stamp lists INTRO_FEATURE; any other game
gets the plain boss row, so its camera still visits him.
"""
import json
import os
import re

from . import toolcaps
from .stage import MAX_X_WORD, MAX_Y_WORD, y_px

MOD_ID = "collision-shapes"   # (Enhanced Level Editor Features: its engine kinds; the proxy row "boss-rules")
HUB_ID = "boss-rules"
FILE = "boss_rules.txt"
NAME_RE = re.compile(r"^[\x21-\x7e]{1,16}\Z")   # (an enemy record's 16-byte name, no spaces; "*" any name)
LAYERS = {"normal": ":n", "hard": ":h"}   # (a row for one difficulty: the kind file's kind suffix)
STAGE_RE = re.compile(r"^[A-Za-z0-9_]{1,31}\Z")
GATE_MAGIC = 0x45470000       # (enemySwitch params word 1: "EG" << 16 | group id; bossrules.h kGateMagic)
MAX_GATE = 0xFFFF             # (the id's 16 bits; a game may take fewer: toolcaps "gate_id", text())
GATES_MARK = b"hodgates 1"    # (a proxy that runs gate rows and switched mirror tags: bossrules.h kGatesMark)
BOSS_MARK = b"hodboss 1"      # (a proxy that runs boss rows, "kinds 3": bossrules.h kBossMark; also kinds.BOSS_MARK)
KINDS = ("tag", "need", "gate", "boss")
INTRO_FEATURE = "boss-intro-off"   # (an OpenHoD stamp's feature: "bossnopan" rows, levelrules/intropan.h)
BIG_HP = 16777216             # (the game keeps HP as a float: above this it loses whole points)


def _int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def clean_rows(v):
    """Rows cleaned: [{"kind", "x", "y", "name", "layer"?, "intro"?}], each once; bad rows left out, none for their
    number (the game's table: text()). "intro": False only on a boss row; of two rows for one placement the camera's
    visit stays."""
    out, seen = [], {}
    for r in v if isinstance(v, list) else []:
        if not isinstance(r, dict) or r.get("kind") not in KINDS or not NAME_RE.match(str(r.get("name") or "")):
            continue
        gate = r.get("gate") if r["kind"] == "gate" else None
        if r["kind"] == "gate" and not (_int(gate) and 1 <= gate <= MAX_GATE):
            continue
        if not (_int(r.get("x")) and _int(r.get("y")) and 0 <= r["x"] <= MAX_X_WORD and 0 <= r["y"] <= MAX_Y_WORD):
            continue
        layer = r.get("layer")
        if layer is not None and layer not in LAYERS:
            continue
        k = (r["kind"], r["x"], r["y"], r["name"], layer, gate)
        off = r["kind"] == "boss" and r.get("intro") is False
        if k in seen:
            if not off:
                seen[k].pop("intro", None)
            continue
        seen[k] = dict({"kind": r["kind"], "x": r["x"], "y": r["y"], "name": r["name"]}, **({"gate": gate} if gate else {}),
                       **({"layer": layer} if layer else {}), **({"intro": False} if off else {}))
        out.append(seen[k])
    return out


def _layer_rows(layer):
    rows = []
    for e in (layer or {}).get("enemies") or [] if isinstance(layer, dict) else []:
        if not isinstance(e, dict):
            continue
        name = e.get("name")
        if isinstance(name, str) and name.startswith("@"):   # (made from scratch: named at install, matched by position)
            name = "*"
        if e.get("boss") is True:   # (the "Stage boss" box: tag + need + music + the boss byte, one row)
            rows.append(dict({"kind": "boss", "x": e.get("x"), "y": e.get("y"), "name": name},
                             **({"intro": False} if e.get("boss_intro") is False else {})))
        else:
            for flag, kind in (("boss_tag", "tag"), ("boss_need", "need")):
                if e.get(flag) is True:
                    rows.append({"kind": kind, "x": e.get("x"), "y": e.get("y"), "name": name})
        for g in e.get("gates") if isinstance(e.get("gates"), list) else []:
            rows.append({"kind": "gate", "x": e.get("x"), "y": e.get("y"), "name": name, "gate": g})
    return clean_rows(rows)


def switch_group(g):
    """An enemySwitch gimmick's group id (its params word 1 = GATE_MAGIC | id), 0 none."""
    p = str((g or {}).get("params") or "") if isinstance(g, dict) else ""
    try:
        w1 = int(p[8:16], 16) if len(p) >= 16 else 0
    except ValueError:
        return 0
    return w1 & 0xFFFF if w1 & 0xFFFF0000 == GATE_MAGIC and 1 <= w1 & 0xFFFF <= MAX_GATE else 0


def uses_gates(project):
    """Whether the level has enemy-switch groups (a switch's group or a placement's gates): it needs MOD_ID."""
    if not isinstance(project, dict):
        return False
    for layer in ("normal", "hard"):
        lay = project.get(layer) or {}
        if not isinstance(lay, dict):
            continue
        if any(isinstance(e, dict) and isinstance(e.get("gates"), list) and e["gates"] for e in lay.get("enemies") or []):
            return True
        if any(isinstance(g, dict) and str(g.get("name") or "").lstrip("+") == "enemySwitch" and switch_group(g)
               for g in lay.get("gimmicks") or []):
            return True
    return False


def project_rows(project):
    """A level project's rows from its placements' boss_tag / boss_need. Each difficulty plays its own layer (Hard with
    no placements plays Normal's, as the build writes it): a row flagged the same in both is for both, the others
    carry their "layer" (Normal's first; tags keep that order)."""
    if not isinstance(project, dict):
        return []
    normal = _layer_rows(project.get("normal"))
    hard = _layer_rows(project.get("hard") or project.get("normal"))
    rows = [r if r in hard else dict(r, layer="normal") for r in normal]
    rows += [dict(r, layer="hard") for r in hard if r not in normal]
    return clean_rows(rows)


def gated_needs(project):
    """Errors: a "must be beaten" placement gated to one kind of session (y bit 0x4000 = co-op only, 0x8000 = solo
    only; both bits = always). It never spawns in the other kind, so its row is never recorded and the stage there never
    clears. build_package refuses such a level (the proxy can't tell solo from co-op yet)."""
    out = []
    for layer in ("normal", "hard"):
        for e in ((project.get(layer) or {}).get("enemies") or []):
            need = isinstance(e, dict) and (e.get("boss_need") or e.get("boss") is True)
            if need and _int(e.get("y")) and (e["y"] & 0xC000) in (0x4000, 0x8000):
                out.append("%s at (%s, %s) must be beaten but is placed only in %s: the stage would never clear in %s"
                           % (e.get("name"), e.get("x"), y_px(e["y"]),
                              *(("co-op", "solo") if e["y"] & 0xC000 == 0x4000 else ("solo", "co-op"))))
    return out


def problems(project):
    """The level check's lines for the flags: a required placement the game places only in solo or only in co-op
    (gated_needs), required enemies with no boss chest (treasureBox style 4) to open, and a Stage boss with no boss
    music of the level's own (an empty bgm_boss, or the stage's: the proxy's switch changes nothing)."""
    out = []
    rows = project_rows(project)
    if not rows:
        return out
    out += gated_needs(project)
    if any(r["kind"] == "boss" for r in rows) and (not project.get("bgm_boss") or project.get("bgm_boss") == project.get("bgm")):
        out.append("the level has a Stage boss but no boss music of its own (bgm_boss empty or the stage's): the music "
                   "will not change when a player reaches the boss")
    if any(r["kind"] in ("need", "boss") for r in rows):
        chest = any(isinstance(g, dict) and g.get("name") == "treasureBox" and str(g.get("params") or "")[:8] == "00000004"
                    for layer in ("normal", "hard") for g in ((project.get(layer) or {}).get("gimmicks") or []))
        if not chest:
            out.append("enemies must be beaten to clear the stage, but the level has no boss chest (a treasureBox of "
                       "style 4): nothing comes when they die")
    return out


def package_note(folder):
    """The file that holds an installed package's rows: a chapter's mod.json (HoDMod_NN), the level as built of an
    editor install or Play copy (HoDEditor_NN, editor_project.json); None for any other folder."""
    d = os.path.basename(os.path.normpath(folder))
    name = "mod.json" if d.startswith("HoDMod_") else "editor_project.json" if d.startswith("HoDEditor_") else None
    return os.path.join(folder, name) if name else None


def note_rows(path):
    """The rows of a package_note() file; [] for none, a missing or a damaged one."""
    try:
        with open(path, encoding="utf-8") as f:
            v = json.load(f)
        return clean_rows(v.get("boss_rules")) if os.path.basename(path) == "mod.json" else project_rows(v)
    except (OSError, ValueError, TypeError, AttributeError, RecursionError):
        return []


def rows_from_content(content_dir):
    """{stage name: rows} for the installed packages in content_dir: chapters installed by the Mod Loader (HoDMod_NN,
    mod.json "boss_rules") and the level editor's installs and Play copies (HoDEditor_NN, editor_project.json)."""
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
        note = package_note(full)
        rows = note_rows(note) if note else []
        if rows:
            stage = _stage_of(full)
            if stage and STAGE_RE.match(stage):
                out[stage] = rows
    return out


def downgrade(rows):
    """Rows for a proxy without BOSS_MARK: each boss row as a tag row and a need row (no boss music, no boss byte)."""
    out = []
    for r in clean_rows(rows):
        out += [dict(r, kind="tag"), dict(r, kind="need")] if r["kind"] == "boss" else [r]   # (clean_rows: no "intro")
    return clean_rows(out)


def intro_off(stage_rows):
    """How many boss rows of {stage: rows} have the camera intro off."""
    return sum(r.get("intro") is False for rows in stage_rows.values() for r in clean_rows(rows))


def text(stage_rows, boss=True, dropped=None, caps=toolcaps.WREX, intro=False):
    """The kind file's text for {stage: rows}, or "" with no rows (caps: toolcaps.limits of the game: at most its
    "boss_rows" in all and no group past its "gate_id"; the rest left out and counted in dropped, a dict: {stage:
    rows}). With a
    gate row it starts "kinds 2" (a proxy without GATES_MARK refuses it), with a boss row "kinds 3" (a proxy without
    BOSS_MARK refuses it). boss=False: boss rows go out as tag + need rows (downgrade()). intro: the game's build lists
    INTRO_FEATURE, so a boss row with "intro": False goes out as "bossnopan"; else as any boss row."""
    lines, n = ["kinds 1"], 0
    for stage in sorted(stage_rows):
        for r in (clean_rows if boss else downgrade)(stage_rows[stage]):
            if toolcaps.over(n + 1, caps["boss_rows"]) or toolcaps.over(r.get("gate") or 0, caps["gate_id"]):
                if dropped is not None:
                    dropped[stage] = dropped.get(stage, 0) + 1
                continue
            kind = "bossnopan" if intro and r["kind"] == "boss" and r.get("intro") is False else r["kind"]
            lines.append("%s%s %s %d %d %s%s" % (kind, LAYERS.get(r.get("layer"), ""), stage, r["x"], r["y"], r["name"],
                                                 " %d" % r["gate"] if r["kind"] == "gate" else ""))
            n += 1
    if any(ln.startswith("boss") for ln in lines[1:]):
        lines[0] = "kinds 3"
    elif any(ln.startswith("gate") for ln in lines[1:]):
        lines[0] = "kinds 2"
    return "\n".join(lines) + "\n" if n else ""
