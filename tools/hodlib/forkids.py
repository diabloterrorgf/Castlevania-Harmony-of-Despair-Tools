"""OpenHoD's per-package declarations: `<package folder>\\openhod_ids.json`, the file that tells the fork's identity
registry which UUID each record (enemy), stage and character of an installed package is
(docs/research/OPENHOD_UUID_CONTENT.md §2.3, §6.1-6.3; fork src/hod/ids/registry.cpp ReadPackage / ReadList).

    {"version": 1, "written_by": "HoD Tools", "package": {"uuid": "...", "name": "..."},
     "enemies":  [{"record": "DLL_ab12c", "uuid": "...", "name": "..."}],
     "chapters": [{"stage_dir": "stage31_00", "uuid": "...", "name": "..."}],
     "characters": [...]}            (written by the Mod Loader's package assembly: hodlib/forkchars.py)

One writer for every tool. It reads what an installed package already carries (so the Level Editor's Install and Play,
the Mod Loader's start and a level pack's install all give the same answer):
  * `mod.json` (the package's uuid, title, the stage a pack installed as);
  * `editor_project.json` (a level's own uuid, title, stage, and `custom_enemies[]` with their uuids);
  * `data/enemy/custom_enemies.json` (the recipe finalize made real: `installed.enemies[]` = {id, game_name, ...},
    the record names `DLL_xxxxx` the game finds enemies by);
  * for an installed chapter pack, which has no project file: mod.json's level uuid and the recipe's enemy ids (an
    enemy's uuid is v5(level uuid, "enemy/<id>"): identity.migrate_level_enemy).
An enemy its author called the same as another level's ("same_as" in the project and the recipe: identity.same_as) has that
one's uuid in every case, so OpenHoD keeps one kill count for the two.

Rules (the fork's, so a file this module writes is one the fork accepts in full):
  * `version` is 1; an entry needs a valid, non-nil `uuid` and its key (`record`, `stage_dir`, `def`); a key or a uuid
    declared twice keeps the first; an unusable entry is never written.
  * The write is atomic (temp file + replace). A file this module did not write (no `written_by` mark: an author's own
    declaration) is never overwritten with different content: the writer says so and leaves it.
  * Never run on the HoD-proxy route: callers gate on the build's "ids" feature (forkchars.FEATURE).
"""
import json
import os
import re

from . import chapterpack, customenemies, identity, ownfiles, pkgnum, safejson

FILE = ownfiles.IDS
VERSION = 1
MARK_KEY, MARK = ownfiles.MARK_KEY, ownfiles.MARK
RECIPE = "data/enemy/custom_enemies.json"   # (customenemies.RECIPE)
PROJECT = "editor_project.json"

_LISTS = (("enemies", "record"), ("chapters", "stage_dir"), ("characters", "def"))


def _uuid(v):
    """The canonical text of a non-nil UUID, or None."""
    try:
        u = identity.parse(v)
    except (identity.IdentityError, TypeError, AttributeError):
        return None
    return None if u.replace("-", "").strip("0") == "" else u


def _entries(items, key):
    """The usable entries of one list, the fork's way (ReadList): a dict with the key as a non-empty text and a valid
    non-nil uuid; the first of a repeated key or uuid kept. -> (entries, [what was left out])."""
    out, left, keys, uuids = [], [], set(), set()
    for i, d in enumerate(items if isinstance(items, list) else []):
        u = _uuid(d.get("uuid")) if isinstance(d, dict) else None
        k = d.get(key) if isinstance(d, dict) else None
        if not isinstance(k, str) or not k or u is None:
            left.append("entry %d (no %s or uuid)" % (i + 1, key))
        elif k in keys or u in uuids:
            left.append("%s %s (declared twice)" % (key, k))
        else:
            keys.add(k)
            uuids.add(u)
            out.append(dict(d, uuid=u))
    return out, left


def clean(doc):
    """A declaration document the fork accepts whole: version 1, each list cleaned (_entries), an empty list dropped.
    -> (doc, [what was left out])."""
    out, left = {"version": VERSION, MARK_KEY: MARK}, []
    pk = doc.get("package")
    if isinstance(pk, dict) and _uuid(pk.get("uuid")):
        out["package"] = {"uuid": _uuid(pk["uuid"]), "name": str(pk.get("name") or "")}
    for name, key in _LISTS:
        items, lost = _entries(doc.get(name), key)
        left += ["%s: %s" % (name, x) for x in lost]
        if items:
            out[name] = items
    return out, left


def to_bytes(doc):
    return (json.dumps(doc, indent=1, ensure_ascii=False) + "\n").encode("utf-8")


def fork_reads(data):
    """What the fork's registry would take from the bytes of a file (its ReadPackage/ReadList rules): {"package": uuid |
    None, "enemies": [...], "chapters": [...], "characters": [...]} or None when the whole file is refused (not JSON,
    not an object, not version 1). Test vectors for the writer."""
    try:
        v = json.loads(data)
    except (ValueError, TypeError):
        return None
    if not isinstance(v, dict) or isinstance(v.get("version"), bool) or v.get("version") != 1:
        return None
    pk = v.get("package")
    out = {"package": _uuid(pk.get("uuid")) if isinstance(pk, dict) else None}
    for name, key in _LISTS:
        out[name] = _entries(v.get(name), key)[0] if isinstance(v.get(name), list) else []
    return out


# ------------------------------------------------------------------------------------------ what a folder says
def _json(path):
    try:
        with open(path, encoding="utf-8") as f:
            v = safejson.load(f)
        return v if isinstance(v, dict) else {}
    except (OSError, ValueError):
        return {}


def _name(*vals):
    for v in vals:
        if isinstance(v, str) and v.strip():
            return v.replace("\n", " ").strip()[:80]
    return ""


def _default_stage(folder):
    """The stage a level built with no stage name of its own has (build_package: "stage%02d_00" % package), found from the
    one data/stage/stageNN_def.dat the package holds; None when there is not exactly one."""
    try:
        found = [m.group(1) for m in (re.fullmatch(r"stage(%s)_def\.dat" % pkgnum.NUM, n)
                                      for n in os.listdir(os.path.join(folder, "data", "stage"))) if m]
    except OSError:
        return None
    return "stage%s_00" % found[0] if len(found) == 1 else None


def _same(*entries):
    """The uuid the first of these entries (an installed one, a project's) shares with another level's enemy, or None."""
    return next((u for u in (_uuid(identity.same_as(e)) for e in entries) if u), None)


def derive(folder):
    """The declarations of an installed package folder from its own files, or None when it has nothing to declare
    (no level uuid, no enemy with a uuid). Never raises on a damaged file."""
    mod = _json(os.path.join(folder, "mod.json"))
    proj = _json(os.path.join(folder, PROJECT))
    recipe = _json(os.path.join(folder, *RECIPE.split("/")))
    if proj.get("id") == chapterpack.EDITOR_TEST_ID:   # (Play's copy carries the real level's uuids: it declares none, or the
        return None   # fork would see every one twice; modloader's installed_numbers skips it the same way)
    level = _uuid(proj.get("uuid")) or (_uuid(mod.get("uuid")) if mod.get("installed_stage") else None)
    title = _name(mod.get("title"), proj.get("title"), proj.get("name"))
    doc = {"version": VERSION}
    own = _uuid(mod.get("uuid")) or level
    if own:
        doc["package"] = {"uuid": own, "name": title}
    stage = mod.get("installed_stage") or proj.get("stage") or _default_stage(folder)
    if level and isinstance(stage, str) and stage:
        doc["chapters"] = [{"stage_dir": stage, "uuid": level, "name": title}]
    made = {}
    inst = recipe.get("installed") if isinstance(recipe.get("installed"), dict) else {}
    for o in inst.get("enemies") or []:
        if isinstance(o, dict) and isinstance(o.get("id"), str) and isinstance(o.get("game_name"), str):
            made[o["id"]] = o
    enemies = []
    for e in proj.get("custom_enemies") or []:
        o = made.get(e.get("id")) if isinstance(e, dict) else None
        if o and _same(o, e):
            e = dict(e, uuid=_same(o, e))
        if o and own and not _uuid(e.get("uuid")) and (o.get("enemy") or o.get("own_name") or o.get("runs") or o.get("script")):   # (a project that says none:
            # the fork makes one from the record's name, v5(package uuid, "enemy/<record>"), and this one's is this PC's
            # own: customenemies.shared_files. A renamed clone keeps the one it has under its author's name, a game mod's
            # enemy gets the one the editor gives a level's enemy; every other enemy is left to the fork, as ever)
            # (runs: the record's name is the game's own choice, so the case flip it would have had stands in for it;
            # one that has none was never in a save before and gets the editor's)
            try:
                flip = None
                if not o.get("enemy"):
                    try:
                        flip = customenemies.clone_game_name(o["own_name"], inst["package"]) if o.get("own_name") else o.get("flip")
                    except customenemies.CustomEnemyError:
                        if not (o.get("runs") or o.get("script")):
                            raise
                e = dict(e, uuid=identity.migrate_child(own, "enemy", flip) if flip else
                         identity.migrate_level_enemy(level or own, o["id"]))
            except (identity.IdentityError, customenemies.CustomEnemyError, KeyError):
                continue
        if o and _uuid(e.get("uuid")):
            enemies.append({"record": o["game_name"], "uuid": e["uuid"], "name": _name(o.get("name"), e.get("name"))})
    if level and not proj:   # (a chapter pack's install has no project file: the editor makes each enemy's uuid from the
        for k, o in made.items():   # level's and its local id, so they are the same ones here, on every PC)
            try:
                enemies.append({"record": o["game_name"], "uuid": _same(o) or identity.migrate_level_enemy(level, k), "name": _name(o.get("name"))})
            except identity.IdentityError:   # (a damaged id: left to the fork's derived one)
                continue
    said = {e["record"] for e in enemies}
    for k, o in made.items():   # (the rest is the fork's to derive from the record's name; for one with a name of the
        if own and (o.get("runs") or o.get("script") or _same(o)) and o["game_name"] not in said:   # game's choice, from the case flip it had before)
            try:
                enemies.append({"record": o["game_name"], "name": _name(o.get("name")), "uuid": _same(o) or (identity.migrate_child(
                    own, "enemy", o["flip"]) if o.get("flip") else identity.migrate_level_enemy(own, k))})
            except identity.IdentityError:
                continue
    if enemies:
        doc["enemies"] = sorted(enemies, key=lambda x: x["record"])
    return doc if len(doc) > 1 else None


PACK_IDS = "ids.json"   # (a .hodenemy pack's own copy of the pair, below)


def pack_pair(e):
    """The text of a .hodenemy pack's `ids.json`: what the installer copies into a level's openhod_ids.json once it
    names the enemy's record: {"version": 1, "enemy": {"uuid", "name", "module"}} (module: the name of the module of a
    clone or an enemy made from scratch, DLL_xxxxx, which the level's install turns into a record name by its package's
    case flip; null for the others). The record name itself is the level's (finalize), so a pack can't carry it. Bytes,
    or None when the enemy has no uuid."""
    u = _uuid(e.get("uuid"))
    if not u:
        return None
    own = e.get("own") if e.get("kind") == "own" else (e.get("clone") if e.get("kind") == "clone" else None)
    mod = own.get("name") if isinstance(own, dict) and isinstance(own.get("name"), str) else None
    return to_bytes({"version": VERSION, "enemy": {"uuid": u, "name": _name(e.get("name")), "module": mod}})


def enemy_uuids(folder):
    """{record name: uuid} of the custom enemies an installed level package made real (the `enemies` of derive), for the
    clone lines of hodmods\\baseclones.txt. {} when none has a uuid."""
    d = derive(folder) or {}
    return {e["record"]: e["uuid"] for e in d.get("enemies") or []}


def write_folder(folder, doc=None):
    """Writes `<folder>\\openhod_ids.json` from `doc` (default: derive(folder)). -> (what, note): what is "written",
    "same" (already that), "removed" (nothing to declare any more), "kept" (a file this tool did not write, different: left as it is, note says so) or "none"
    (nothing to declare: a file this tool wrote earlier is removed; an author's stays). Raises OSError."""
    doc = derive(folder) if doc is None else doc
    path = os.path.join(folder, FILE)
    try:
        with open(path, "rb") as f:
            have = f.read()
    except OSError:
        have = None
    ours = ownfiles.marked(folder)
    if doc is None:
        if have is not None and ours:
            os.remove(path)
            return "removed", None
        return "none", None
    doc, left = clean(doc)
    if len(doc) <= 2 and "package" not in doc:
        return "none", None
    data = to_bytes(doc)
    note = ("%s: left out of its %s (the fork would refuse it)" % ("; ".join(left), FILE)) if left else None
    if have == data:
        return "same", note
    if have is not None and not ours:
        return "kept", "%s has its own %s (not written by HoD Tools): its uuids may differ from the ones the editor " \
               "gave, so it was left as it is" % (os.path.basename(folder), FILE)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)
    return "written", note


def sync_folders(folders):
    """The start-up pass: gives each installed level/chapter package folder (one with an editor_project.json or a chapter
    mod.json; a game mod's own package is assembled with its file, forkchars.add_ids) its missing or stale
    openhod_ids.json. -> notes [text]. A folder that can't be written is a note, never an error."""
    notes = []
    for folder in folders:
        d = os.path.basename(folder)
        if not ownfiles.synced(folder):
            continue
        try:
            _, note = write_folder(folder)
        except OSError as e:
            note = "%s: %s could not be written (%s)" % (d, FILE, e)
        if note:
            notes.append(note)
    return notes
