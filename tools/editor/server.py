"""HoD map editor: local web server.

  python tools/editor/server.py [--port 8765]   then open http://localhost:8765/

Serves the editor page, the asset library (library/, built by tools/extract_library.py) and a small API:
  GET  /api/index                 stages, enemy/gimmick/item catalogs, portraits, music cues, used numbers
  GET  /api/projects              saved project names
  GET  /api/project?name=N        load projects/N.json
  POST /api/project?name=N        save (body = project JSON)
  POST /api/export                Play's copy of the level (id "__playtest__") as chapter 32, package 31
  POST /api/install               install a level through the mod loader (it picks chapter and package)
  POST /api/play?stage=S          launch the game straight into installed stage S (tools/play_chapter.py)
  GET  /api/tilesets              custom tilesets (tilesets/<name>/)
  GET  /api/tileset?name=N        one custom tileset incl. its import cell map
  POST /api/tileset/import        {name, image: data URL, scale_to?: [w, h], physics?} -> new tileset
  GET  /api/romtiles              {games: [{game, name, short, kind, have, path}]}: ROM tiles' games and the player's
                                  ROMs (hodlib/romtiles.py)
  GET  /api/romtiles/rooms?game=G {rooms: [{sector, room, layers: [{layer, w, h, z, scroll}]}]}
  GET  /api/romtiles/picture?game=&sector=&room=&layer=&part=tiles|layer&scale=1|2[&thumb=W]   the picture, PNG
  POST /api/romtiles/pick         {} -> the player picks a ROM (the system's file dialog) -> {game, games}
  POST /api/romtiles/source       {path} -> remembers that ROM -> {game, games}
  POST /api/romtiles/recipe       {recipe} -> {recipe} with its picture's sha256 (a ROM far background)
  POST /api/tileset/import_rom    {name, recipe, physics?, kind?, overwrite?} -> a tileset made from the ROM
  POST /api/tileset/rebuild       {name} -> a ROM tileset's tiles drawn again from this PC's ROM
  POST /api/tileset/physics       {name, collision: [...]} or {library: key, fg: {tile: v}, bg: {...}}
  GET  /api/library-physics?key=K per-tile physics overrides for a library tileset
  GET  /api/tileset-layout?name=N or ?key=K&layer=fg|bg   the player's palette arrangement ("My layout"): {layout,
                                  saved}; a custom tileset without one gets its picture's own arrangement
  POST /api/tileset/layout        {name, layout} or {library: key, layer, layout}; layout {cols, slots} or null
  POST /api/asset                 {name, image: data URL} -> projects/assets/<name> (far backgrounds)
  GET  /api/room_prefabs          the base game's and installed official DLC's rooms as ready pieces: stage, bounds, thumbnail (library/room_prefabs/)
  GET  /api/tileprefabs?key=K     prefabs of a game tileset (prefabs/tilesets/K.json, hodlib/tile_prefabs.py)
  GET  /api/tileprefabs/all       {tileset key: prefabs} for every tileset that has some
  GET  /api/tileprefabs/suggest?key=K&layer=L   tile groups the stage repeats, as prefab suggestions
  POST /api/tileprefab            {key, prefab} add (no id) or change a tileset prefab -> {prefab}
  POST /api/tileprefab/remove     {key, id}
Everything stays inside the project folder.
"""
import argparse
import base64
import glob
import hashlib
import io
import http.server
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import traceback
import uuid
import zipfile
import urllib.parse

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import apprun, build_package, procs, chapterpack, customenemies, gamepaths, identity, items, library, music, musicpack, objheap, room_prefabs, roomids, sharepack, soundfonts, tile_prefabs, tilesets, version  # noqa: E402
from hodlib import levelrefs  # noqa: E402
from hodlib import modview  # noqa: E402
from hodlib import savebackups  # noqa: E402  (Play backs up the save and puts it back once the game closes)
try:   # (tools/editor/enemymaker.py: the Enemy Maker's page and API; a package module in the compiled program)
    from editor import enemymaker  # noqa: E402
except ImportError:
    import enemymaker  # noqa: E402
try:   # (tools/editor/musicmaker.py: the Music tab's page and API)
    from editor import musicmaker  # noqa: E402
except ImportError:
    import musicmaker  # noqa: E402

ROOT = library.ROOT
STATIC = os.path.join(HERE, "static")
LIB = os.path.join(ROOT, "library")
PROJECTS = os.path.join(ROOT, "projects")
PYTHON = sys.executable
EXAMPLE_LEVELS = os.path.join(ROOT, "examples", "levels")   # (shipped example levels: examples/build_*.py)
EXAMPLES_ADDED = os.path.join(PROJECTS, "examples_added.txt")


def add_example_levels():
    """Copies each example level (examples/levels/*.json) into projects/ once: never over a level of that name, and
    never again after (examples_added.txt lists them), so the player's edits survive an update unzipped over the old
    folder and a deleted example stays deleted. Returns the file names copied now."""
    if not os.path.isdir(EXAMPLE_LEVELS):
        return []
    try:
        done = set(open(EXAMPLES_ADDED, encoding="utf-8").read().split("\n"))
    except OSError:
        done = set()
    added = []
    for f in sorted(os.listdir(EXAMPLE_LEVELS)):
        if not f.endswith(".json") or f in done:
            continue
        try:
            os.makedirs(PROJECTS, exist_ok=True)
            dst = os.path.join(PROJECTS, f)
            if not os.path.exists(dst):
                shutil.copy2(os.path.join(EXAMPLE_LEVELS, f), dst)
                added.append(f)
            with open(EXAMPLES_ADDED, "a", encoding="utf-8", newline="\n") as fh:
                fh.write(f + "\n")
        except OSError as e:   # (tried again at the next start)
            print("Example level %s not added: %s" % (f, e), flush=True)
    return added


NAME_RE = re.compile(r"^[A-Za-z0-9_\-() ]{1,64}\Z")   # (parentheses: Windows names copies "X - Copy (2)")

MIME = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css",
        ".png": "image/png", ".json": "application/json", ".bin": "application/octet-stream",
        ".jpg": "image/jpeg", ".wav": "audio/wav", ".mp3": "audio/mpeg", ".mid": "audio/midi"}


MAX_UPLOAD = 40 << 20


CHAPTERS = os.path.join(ROOT, "work", "chapters")   # packs Install puts in (the mod loader's list points at them)
EXPORTS = os.path.join(ROOT, "work", "exports")     # packs made by Export chapter package (to share)
CHAPTER_EDITOR_PART = sharepack.CHAPTER_EDITOR_PART   # inside a .hodchapter: the level as the editor opens it


def export_chapter(project, folder=CHAPTERS, warnings=None, private_modules=False):
    """Build the level into a scratch folder and pack it as <folder>/<name>.hodchapter. Levels have no package
    or chapter number of their own: the pack is built as package 31 and renumbered by the mod loader on install.
    The build's notes (an AI's spawn actions left out, ...) are added to `warnings` when a list is given: the pack
    holds the changed level, so installing it says nothing more. private_modules: a pack only installed here (Install,
    Game-sense kits) keeps private enemy modules (chapterpack.export_package); a pack to share never does."""
    name = project.get("name") or ""
    if not (sharepack.NAME_RE.match(name) and os.path.exists(os.path.join(sharepack.PROJECTS, name + ".json"))):
        raise ValueError("save the level first (the chapter package carries the saved level)")
    os.makedirs(folder, exist_ok=True)
    scratch = os.path.join(ROOT, "work", "chapter_tmp", uuid.uuid4().hex[:8])
    project = dict(project, package=chapterpack.EDITOR_PACKAGE, chapter=0, stage="stage%02d_00" % chapterpack.EDITOR_PACKAGE)
    try:
        r = build_package.build(project, install=False, out_dir=scratch)
        if warnings is not None:
            warnings.extend(w for w in r.get("warnings") or [] if w not in warnings)
        name = re.sub(r"[^A-Za-z0-9_-]", "_", project.get("name") or "chapter")[:48]
        if project.get("id"):   # (names that clean up alike, "my level" / "my_level", must not share a file)
            name += "-" + re.sub(r"[^A-Za-z0-9]", "", project["id"])[:12]
        out = os.path.join(folder, name + chapterpack.EXT)
        sound = os.path.join(r["path"], "data", "sound")
        music = sorted({os.path.splitext(f)[0] for f in os.listdir(sound)}) if os.path.isdir(sound) else []
        music = [m for m in music if m.startswith("BGM_")]
        # The editor's own copy of the level (as a share pack: level, its tilesets, picture and music), so the
        # editor can open a .hodchapter again. The mod loader installs only the package/ part.
        name = project.get("name") or ""
        extra = ({CHAPTER_EDITOR_PART: sharepack.export(name, os.path.join(scratch, "level.hodlevel.zip"))}
                 if sharepack.NAME_RE.match(name) and os.path.exists(os.path.join(sharepack.PROJECTS, name + ".json")) else None)
        if not extra:
            raise ValueError("save the level first (the chapter package carries the saved level)")
        chapterpack.export_package(r["path"], os.path.join(r["path"], r["content_id"] + ".header"), out, {
            "title": project.get("title") or project.get("name"), "titles": project.get("titles") or {},
            "author": project.get("author") or "", "preferred_chapter": 0,
            "package": int(project["package"]), "stage": r["stage"], "map": r["stage"].replace("stage", "map", 1),
            "music": music, "editor_id": project.get("id") or "", "music_packs": r.get("music_packs") or [],
            **({"uuid": sharepack.level_uuid(project)} if sharepack.level_uuid(project) else {}),   # (the level's)
            "needs_hodmods": r.get("needs_hodmods") or [],
            # (the same by UUID, and the item-slot items it gives by UUID: UUID_IDENTITY_DESIGN 3, C5)
            "needs_mods": r.get("needs_mods") or [], **({"item_slots": r["item_slots"]} if r.get("item_slots") else {}),
            **({"time_limit": r["time_limit"]} if r.get("time_limit") else {}),   # (seconds: Enhanced Level Editor Features sets it)
            # (MiB of object memory: the Bigger sound and object memory game mod's Object memory, hodlib/objheap.py)
            **({"needs_object_heap_mib": r["needs_object_heap_mib"]} if r.get("needs_object_heap_mib") else {}),
            # (custom collision shapes: the stage's table [{room, code, mod, shape}], spec v0.28 C; none for a level
            # whose shapes are only the six default ones, as before)
            **({"collision_shapes": r["collision_shapes"]} if r.get("collision_shapes") else {}),
            # (places that change the music as a player walks in: Enhanced Level Editor Features, hodlib/musiczones.py)
            **({"music_zones": r["music_zones"]} if r.get("music_zones") else {}),
            # (Target tags and enemies that must be beaten, by placement: the boss_rules kind, hodlib/bossrules.py)
            **({"boss_rules": r["boss_rules"]} if r.get("boss_rules") else {}),
            # (patrol paths of placed enemies: the enemy_paths kind, hodlib/enemypaths.py)
            **({"enemy_paths": r["enemy_paths"]} if r.get("enemy_paths") else {}),
            "made_with": version.made_with(version.EDITOR, level_format=sharepack._level_format(project))}, extra_files=extra,
            private_modules=private_modules)
        return out
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def play_copy_needs(stage, mod_id):
    """Whether Play's installed copy of the level (the package of stageNN_99) says it needs this game mod."""
    m = re.match(r"stage(\d\d)_99\Z", stage or "")
    try:
        folder = library.package_drive_folders().get(int(m.group(1))) if m else None
        with open(os.path.join(folder, "editor_project.json"), encoding="utf-8") as f:
            needs = json.load(f).get("needs_hodmods")
        return isinstance(needs, list) and mod_id in needs
    except (OSError, ValueError, TypeError, AttributeError):
        return False


def play_copy_project(stage):
    """Play's installed copy of the level as it was built (editor_project.json of the package of stageNN_99), or None."""
    m = re.match(r"stage(\d\d)_99\Z", stage or "")
    try:
        folder = library.package_drive_folders().get(int(m.group(1))) if m else None
        with open(os.path.join(folder, "editor_project.json"), encoding="utf-8") as f:
            v = json.load(f)
        return v if isinstance(v, dict) else None
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def play_shape_mods(stage):
    """(ids, notes) for Play: the game mods its built copy's custom collision shapes come from (and Enhanced Level
    Editor Features for hidden mirrors or its blocks) that are off in the Mod Loader, to switch on for this run only;
    notes say so. Other mods' shapes run as engine kinds: without a HoD proxy that runs them, the Mod Loader would refuse
    a start with such a mod on, so they stay off and a note says the shapes act as other codes. Never raises."""
    copy = play_copy_project(stage)
    if not copy:
        return [], []
    notes, off = [], []
    try:
        rows = build_package.shape_table(copy)
        ml = mod_loader()
        kinds_ok = ml.HODMODS.runs_feature("kinds", {"exe": library.PATHS.get("exe")})
        want = set()
        if kinds_ok:
            known = shape_mods() if rows else {}
            want = {known[u]["id"] for u in {r["mod"] for r in rows} if (known.get(u) or {}).get("id")}
        if build_package.hidden_warps(copy) or any(h in ("collision-shapes", "hidden-warp") for h in copy.get("needs_hodmods") or []):
            want.add(build_package.COLLISION_SHAPES_MOD)
        try:   # (an installed chapter with its blocks or hidden mirrors, reachable from the game's menus: the proxy holds
            # no shapes or tags of its own, so the mod goes on for this Play too, as the level's own need would)
            if any(h in ("collision-shapes", "hidden-warp")
                   for m in chapterpack.installed_mods(library.CONTENT).values() if isinstance(m, dict)
                   for h in (m.get("needs_hodmods") if isinstance(m.get("needs_hodmods"), list) else [])):
                want.add(build_package.COLLISION_SHAPES_MOD)
        except (OSError, ValueError, TypeError, AttributeError):   # (a damaged mod folder: never a reason not to play)
            pass
        saved = ml.HODMODS.saved()
        titles = {m["id"]: m.get("title") or m["id"] for m in ml.HODMODS.list(ml.config()) if not m.get("broken")}
        off = sorted(i for i in want if i in titles and not (saved.get(i) or {}).get("enabled"))
        if off:
            notes.append("Switched on for this Play only (the level's or an installed chapter's collision shapes or "
                         "hidden mirrors need %s; the Mod Loader's list is unchanged)" % ", ".join(titles[i] for i in off))
        from hodlib import musiczones, stagetime   # (music zones, its own time limit: Enhanced Level Editor Features)
        try:
            tl = stagetime.project_seconds(copy)
        except ValueError:
            tl = 0
        for mz, what in ((musiczones.MOD_ID, "music zones" if musiczones.project_zones(copy) else ""),
                         (stagetime.MOD_ID, "own time limit" if tl else "")):
            if what and mz in titles and not (saved.get(mz) or {}).get("enabled") and mz not in off:
                off.append(mz)
                notes.append("Switched on for this Play only (the level's %s needs %s; the Mod Loader's list is "
                             "unchanged)" % (what, titles[mz]))
        custom = [r for r in rows if not (r["mod"] == build_package.ELEF_UUID and build_package.LEGACY_SHAPES.get(r["code"]) == r["shape"])]
        if custom and not kinds_ok:
            notes.append("This tools' HoD proxy can't run engine kinds yet: the level's custom collision shapes (other than "
                         "the half and quarter blocks at their usual codes) act as other codes in this Play")
    except Exception as e:  # noqa: BLE001  (never a reason not to play: the mods stay as they are)
        sys.stderr.write("play shape mods: %s\n" % e)
        return [], [n for n in notes if not n.startswith("Switched on")]
    return off, notes


def collision_build_problem(exe):
    """Why the HoD proxy can't run Extended collision in this game ('' when it can): the built-in game mod's own check
    (the builds it lists, which are the ones the proxy's collision code matches)."""
    from hodlib import hodmod
    try:
        res = hodmod.check(hodmod.Patch(os.path.join(TOOLS, "modloader", "mods", "collision-shapes.hodmod")), exe or "",
                           library.PATHS.get("game_data"), None, set(hodmod.CAPABILITIES))   # (resource overlays need it)
    except Exception as e:  # noqa: BLE001  (a missing or damaged built-in mod: it can't run)
        return "the Enhanced Level Editor Features game mod can't be read (%s)" % e
    return "" if res["status"] == "compatible" else res.get("reason") or "this game build"


def game_mod_need_problem(project, needs=None):
    """Why Play can't start this level for the built-in game mods it needs (needs: their ids; by default
    build_package.needed_game_mods: a game mod's enemies or items), '' when each is on in Game mods and fits this game.
    The Mod Loader's own rule (modloader.chapter_needs), as its start refuses an installed chapter, in the editor's
    words: turn the mod on in the Mod Loader, or take that mod's enemies and items out of the level. Extended collision
    is a feature the proxy runs for Play (collision_build_problem), not checked here."""
    from hodlib import hodmod
    if needs is None:   # (as the build will have it: mod enemies and item numbers by UUID, levelrefs)
        project, _ = levelrefs.prepare(project, strict=False)
    obj = objheap.need_of(project.get("object_memory_mib"))   # (a busy level: object memory, at least that size)
    needs = [h for h in (build_package.needed_game_mods(project) if needs is None else needs)
             if isinstance(h, str) and h not in hodmod.FEATURES]
    if obj and objheap.MOD_ID not in needs:
        needs.append(objheap.MOD_ID)
    added = [dict(r, added=True, whole=True) for r in customenemies.added_mod_refs(
        [c for c in project.get("custom_enemies") or [] if isinstance(c, dict) and
         c.get("id") in customenemies.placed_ids(project)])]   # (enemies of mods players added: needs by UUID)
    if not needs and not added:
        return ""
    ml = mod_loader()
    mods = ml.HODMODS.list(ml.config())
    builtin = {m["id"]: m["title"] for m in mods if m.get("builtin") and not m.get("broken")}
    active = ml.HODMODS.active(mods)
    need, _ = ml.chapter_needs([{"kind": "chapter", "mod": {"needs_hodmods": needs, "needs_mods": added},
                                 "title": "this level", "name": "this level"}], {}, {m["id"] for m in active}, builtin,
                                (), {getattr(m.get("patch"), "uuid", None) or m.get("uuid") for m in active})
    if not need and obj:   # (on: at a size that holds the level's objects)
        return objheap.shortfall([("this level", obj)], active)
    return "; ".join(
        ("this level needs the game mod %s (one players add): add its .hodmod in the Mod Loader's Game mods and turn it "
         "on, or take that mod's enemies out of the level" % (h.split("|", 1)[1] or "it"))
        if h.startswith("added:") else
        ("this level needs the game mod %s: turn it on in the Mod Loader's Game mods (it must also work with this game), "
         "or take that mod's enemies and items out of the level" % chapterpack.needable(h, builtin))
        if chapterpack.needable(h, builtin) else
        ("this level needs a game mod this Mod Loader does not have (%s): update the tools" % h)
        for h in need)


def mod_enemy_bases():
    """Enemies the tools' own game mods bring (CATACOMBS_PORT.md L2; customenemies.mod_enemies: those whose enemy kit the
    mod's build made on this PC), as entries of the editor's custom enemy bases: {"name": "mod:<mod>/<module>", "mod",
    "title", "dlc" ("Game mod: <title>"), "boss", "installed" (its kit is here), "ready" (it can be installed), "why",
    "values", "picture" (bool: /api/mod_enemy/picture has one), "template"}. [] while none is made, or before
    hodlib/customenemies knows mod enemies."""
    lister = getattr(customenemies, "mod_enemies", None)
    if lister is None:
        return []
    try:
        found = lister(library.CONTENT)
    except Exception as e:  # noqa: BLE001  (a damaged kit must not stop the editor from opening)
        sys.stderr.write("mod enemies: %s\n" % e)
        return []
    mods = game_mods(added=True)
    titles = {k: v["title"] for k, v in mods.items()}
    out = []
    for e in found:
        if not isinstance(e, dict) or not isinstance(e.get("base"), str):
            continue
        listed = "title" in e and "values" in e   # (a kit that can't be read comes back without them)
        # (what a level writes for it, UUID_IDENTITY_DESIGN 3: {"mod": {uuid, name}, "enemy": {uuid, name}}; the
        # enemy's uuid is its migration one under the mod's, as the built-ins' are written)
        mu = (mods.get(e.get("mod")) or {}).get("uuid") or ""
        try:
            eu = levelrefs.enemy_uuid(mu, e["base"].split("/", 1)[1]) if mu and "/" in e["base"] else ""
        except identity.IdentityError:
            eu = ""
        out.append({"name": e["base"], "mod": e.get("mod"), "title": str(e.get("title") or e["base"]),
                    "mod_uuid": mu, "enemy_uuid": eu, "mod_title": titles.get(e.get("mod"), e.get("mod")) or "",
                    "dlc": "Game mod: %s" % titles.get(e.get("mod"), e.get("mod")), "package": 0, "art": e["base"],
                    "boss": bool(e.get("boss")), "installed": listed, "ready": bool(e.get("ready")),
                    "why": e.get("why"), "values": e.get("values") or {}, "picture": bool(e.get("picture")),
                    "template": e.get("template"), "desc": e.get("desc") or "", "modenemy": True,
                    "added": bool(e.get("added"))})
    return out


def mod_enemy_picture(base):
    """The path of a game mod enemy's Compendium picture (a PNG in its kit), or None."""
    lister = getattr(customenemies, "mod_enemies", None)
    if lister is None or not isinstance(base, str) or not base.startswith("mod:"):
        return None
    try:
        for e in lister(library.CONTENT):
            if e.get("base") == base and e.get("picture") and str(e["picture"]).lower().endswith(".png"):
                return e["picture"] if os.path.isfile(e["picture"]) else None
    except Exception:  # noqa: BLE001
        return None
    return None


_MOD_THUMBS = {}   # (path, mtime) -> PNG bytes of the picture cropped to its art


def mod_enemy_thumb(path):
    """A game mod enemy's Compendium picture (384x272, the art in the middle of an empty canvas) cropped to its art (the
    non-transparent pixels) with a small margin, as PNG bytes, for the editor's icons; None when it can't be read."""
    from PIL import Image
    try:
        key = (path, os.path.getmtime(path))
        if key in _MOD_THUMBS:
            return _MOD_THUMBS[key]
        im = Image.open(path).convert("RGBA")
        box = im.getchannel("A").getbbox()
        if box:
            m = 2
            im = im.crop((max(0, box[0] - m), max(0, box[1] - m), min(im.width, box[2] + m), min(im.height, box[3] + m)))
        buf = io.BytesIO()
        im.save(buf, "PNG")
    except Exception:  # noqa: BLE001  (a damaged picture: the full one is still served)
        return None
    if len(_MOD_THUMBS) > 32:
        _MOD_THUMBS.pop(next(iter(_MOD_THUMBS)))
    _MOD_THUMBS[key] = buf.getvalue()
    return _MOD_THUMBS[key]


_MOD_SPRITES = {}   # (base, opd path, mtime) -> rendered sprite


def mod_enemy_sprite(base):
    """A game mod enemy's map sprite, drawn from its kit's sprite files (customenemies.mod_enemies "sprites") as the
    editor's sprite library has the game's own ({frames, w, h, origin, durations, faces, ground, image_data}), with the
    ground setting of its template's library sprite. None when its kit has no sprite to draw."""
    import extract_sprites   # (tools/: renders the library's enemy sprites)
    from PIL import Image
    lister = getattr(customenemies, "mod_enemies", None)
    if lister is None or not isinstance(base, str) or not base.startswith("mod:"):
        return None
    e = next((x for x in lister(library.CONTENT) if x.get("base") == base), None)
    module = base.rsplit("/", 1)[-1]
    sprites = (e or {}).get("sprites") or {}
    folder = sprites.get(module) or next(iter(sprites.values()), None)   # (its own folder first: a kit can bring more)
    opds = sorted(glob.glob(os.path.join(glob.escape(folder), "*.opd"))) if folder and os.path.isdir(folder) else []
    if not opds:
        return None
    key = (base, opds[0], os.path.getmtime(opds[0]))
    if key in _MOD_SPRITES:
        return _MOD_SPRITES[key]
    opts = {}
    tm = os.path.join(LIB, "sprites", "%s.json" % e.get("template")) if e.get("template") else ""
    if tm and os.path.isfile(tm):
        try:
            opts["ground"] = bool(json.load(open(tm)).get("ground"))
        except (OSError, ValueError):
            pass
    r = extract_sprites.build(base, opds[0], opts, {})
    buf = io.BytesIO()
    Image.fromarray(r.pop("img")).save(buf, "PNG")
    r["image_data"] = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    r.pop("source", None)
    if len(_MOD_SPRITES) > 16:
        _MOD_SPRITES.pop(next(iter(_MOD_SPRITES)))
    _MOD_SPRITES[key] = r
    return r


def _mod_uuid(m, mod_id):
    """A game mod's uuid: its manifest's, else its migration uuid (UUID_IDENTITY_DESIGN 9.1; built-ins get theirs
    written in), else "" (a damaged one, or name ids no longer read: identity.LEGACY_NAMES)."""
    try:
        if m.get("uuid") is not None:
            return identity.parse(m["uuid"])
        return identity.migrate_hodmod(mod_id, m.get("author"))
    except identity.IdentityError:
        return ""


def game_mods(added=False):
    """{id: {"title", "on"}} of the game mods that come with the tools (tools/modloader/mods), "on" as the Mod Loader's
    Game mods has them switched; {} when the Mod Loader's list can't be read. added: the mods players added too (their
    entries carry "builtin": False)."""
    try:
        ml = mod_loader()
        saved = ml.HODMODS.saved()
        out = {}
        for path, builtin in ml.HODMODS.paths():
            if not builtin and not added:
                continue
            try:
                p = ml.HODMODS._patch(path)
            except Exception:  # noqa: BLE001  (a damaged mod file: left out)
                continue
            if p.id in out:   # (a mod of the tools wins over an added one of the same id)
                continue
            out[p.id] = {"title": p.m.get("title") or p.id, "on": bool((saved.get(p.id) or {}).get("enabled")),
                         "path": path, "uuid": _mod_uuid(p.m, p.id), "builtin": bool(builtin)}
        return out
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("game mods: %s\n" % e)
        return {}


def collision_shape_catalogue():
    """The custom collision shapes the editor's Collision list offers (spec v0.28 C): [{"uuid", "id", "title", "on",
    "builtin", "shapes": [{"id", "name", "kind", "water", "mask": 16 strings (or "pure": its cell_height function's
    id), "default_code"}]}] over the tools' own and the player's game mods, checked by hodlib.kinds (a mod whose shapes fail its checks is left out: the Mod Loader
    says why). Enhanced Level Editor Features' six are its shapes while its file doesn't list them yet."""
    from hodlib import kinds
    mods, info = [], {}
    try:
        import zipfile
        ml = mod_loader()
        saved = ml.HODMODS.saved()
        for path, builtin in ml.HODMODS.paths():
            try:
                with zipfile.ZipFile(path) as z, z.open("hodmod.json") as f:
                    m = json.loads(f.read(1 << 20).decode("utf-8"))
                mod_id = m.get("id") if isinstance(m.get("id"), str) else ""
                b = m.get("behaviour") if isinstance(m.get("behaviour"), dict) else {}
                if builtin and mod_id == build_package.COLLISION_SHAPES_MOD and not b.get("collision_shapes"):
                    b = dict(b, collision_shapes=kinds.ELEF_SHAPES)
                if not b.get("collision_shapes"):
                    continue
                u = _mod_uuid(m, mod_id)
                if not u or u in info:
                    continue
                info[u] = {"builtin": builtin, "on": bool((saved.get(mod_id) or {}).get("enabled"))}
                mods.append((mod_id, u, str(m.get("title") or mod_id)[:80], b))
            except Exception:  # noqa: BLE001  (a damaged mod file: left out)
                continue
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("collision shapes: %s\n" % e)
    out = []
    for c in kinds.catalogue(mods):
        i = info.get(c["mod_uuid"]) or {}
        out.append({"uuid": c["mod_uuid"], "id": c["mod_id"], "title": c["title"], "builtin": bool(i.get("builtin")),
                    "on": bool(i.get("on")),
                    "shapes": [{"id": s["id"], "name": s["name"], "kind": s["kind"], "water": s["water"],
                                "default_code": s["default_code"],
                                **({"alias": s["alias"]} if s.get("alias") is not None else
                                   {"pure": s["pure"]} if s["mask"] is None else {"mask": kinds.mask_picture(s["mask"])})}
                               for s in c["shapes"]]})   # (pure: made by that cell_height function at the start, §17)
    return out


def shape_mods():
    """{mod uuid: {"id", "title", "builtin", "shapes": {shape id}}} of collision_shape_catalogue(), with Enhanced Level
    Editor Features' six while its file doesn't list them (what build_package checks a level's shapes against)."""
    out = {}
    for m in collision_shape_catalogue():
        ids = {s.get("id") for s in m.get("shapes") or [] if isinstance(s, dict) and isinstance(s.get("id"), str)}
        if m.get("uuid") == build_package.ELEF_UUID and not ids:
            ids = set(build_package.LEGACY_SHAPES.values())
        out[m["uuid"]] = {"id": m.get("id") or "", "title": m.get("title") or "", "builtin": bool(m.get("builtin")), "shapes": ids}
    return out


build_package.SHAPE_MODS = shape_mods   # (Install, Play and Export check a level's shapes against this PC's mods)


def slot_numbers():
    """This PC's item-slot numbers as the Mod Loader's registry holds them (levelrefs.slot_numbers: read only, never a
    guess at a new item's number): what levels' item words are rewritten to (UUID_IDENTITY_DESIGN C5, ITEM_SLOTS_SPEC 10b)."""
    ml = mod_loader()
    h = ml.HODMODS
    patches = h.patches()
    cat = h.catalog()
    return levelrefs.slot_numbers(patches, h.saved(), h.slots_path, cat, h.v1_item_uuid(patches, cat))


levelrefs.NUMBERS = slot_numbers   # (open, save, Play, Install and Export: build_package.build asks levelrefs)


_CE_SPRITES = {}   # (base, art) -> rendered sprite, a few kept


def custom_sprite(base, art):
    """A custom enemy's sprite as the editor's sprite library has it ({frames, w, h, origin, ...}), drawn with the
    level's colours for its base; the strip comes as a PNG data URL ("image_data")."""
    import extract_sprites   # (tools/: renders the library's enemy sprites)
    from PIL import Image
    from hodlib import sprites as sprites_mod
    if base in customenemies.BASE_GAME_SPRITES and base in extract_sprites.SPEC:   # (a base-game copy: its own colours)
        art = customenemies.clean_art(base, art) if isinstance(art, dict) and art else {}
    else:
        if base not in customenemies.BASES or base not in extract_sprites.SPEC:
            raise ValueError("%s has no sprite to draw" % base)
        folder = customenemies.BASES[base][1][0]
        _, clean = customenemies.check_project({"enemy_art": {folder: art or {}}})
        art = clean.get(folder) or {}
    key = (base, json.dumps(art, sort_keys=True))
    if key in _CE_SPRITES:
        return _CE_SPRITES[key]
    rel, opts = extract_sprites.SPEC[base]
    lib = os.path.join(LIB, "sprites", base + ".json")
    meta = json.load(open(lib)) if os.path.exists(lib) else {}
    opts = dict(opts, ground=meta.get("ground", opts.get("ground", False)))

    def recolor(sp):
        if art and sp.col_path:   # (single colours belong to the folder's main palette file, as on install)
            main = os.path.basename(sp.col_path) == customenemies.main_col(os.path.dirname(sp.col_path))
            data = open(sp.col_path, "rb").read()   # (the recoloured bank is read in the original's steps: 5 or 6 bits)
            sp.col = sprites_mod.parse_col(customenemies.recolor_col(data, art, overrides=main), top=customenemies.bank_top(data))
        if art.get("pages") and sp.col_path:   # (repainted pages, from the Enemy Maker)
            enemymaker.swap_pages(sp, os.path.dirname(sp.col_path), art["pages"])
    r = extract_sprites.build(base, rel, opts, {}, recolor=recolor)
    buf = io.BytesIO()
    Image.fromarray(r.pop("img")).save(buf, "PNG")
    r["image_data"] = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    r.pop("source", None)
    if len(_CE_SPRITES) > 48:
        _CE_SPRITES.pop(next(iter(_CE_SPRITES)))
    _CE_SPRITES[key] = r
    return r


def play_package(project):
    """Play's package: 31, unless the level places custom enemies, which only some package numbers can hold: then
    the first of those that is free (or holds Play's copy already)."""
    if not customenemies.placed_ids(project):
        return chapterpack.EDITOR_PACKAGE
    used = library.package_drive_folders()
    placed = customenemies.placed_ids(project)   # (the build makes only these: their names, short ones fit fewer)
    fit = set(customenemies.packages_for([e for e in project.get("custom_enemies") or []
                                          if isinstance(e, dict) and e.get("id") in placed]))
    for n in sorted(fit):   # (from 9 up: the mod loader gives levels 20 first)
        folder = used.get(n)
        if not folder or build_package._installed_project(folder).get("id") == chapterpack.EDITOR_TEST_ID:
            return n
    if not fit:
        raise ValueError("this level's custom enemies cannot all get a game name (too many copies of one enemy)")
    raise ValueError("custom enemies need one of the packages %s free for Play, and all are in use: take a level "
                     "out in the mod loader" % (customenemies.packages_text() if len(fit) == len(customenemies.SAFE_PACKAGES)
                                                else ", ".join(map(str, sorted(fit)))))


def _same_level(a, a_name, b, b_name):
    """Two level files with one uuid that the player said are the same level ("It's the same one", D3): either lists
    that uuid in its same_level_as (keyed by uuid, so renaming a file keeps the answer; an older entry holding the
    other file's name still counts)."""
    if not (identity.is_uuid(a.get("uuid")) and identity.is_uuid(b.get("uuid"))
            and identity.parse(a["uuid"]) == identity.parse(b["uuid"])):
        return False
    def has(p, other_name):
        v = p.get("same_level_as")
        if not isinstance(v, list):
            return False
        v = {str(n).lower() for n in v}
        return str(identity.parse(p["uuid"])).lower() in v or other_name.lower() in v
    return has(a, b_name) or has(b, a_name)


def _uuid_shared(data, name):
    """The other level files with this level's uuid that the player has not called the same level yet (sorted, at
    most 8): the editor asks whether this one is a copy (UUID_IDENTITY_DESIGN 12 D3). [] without a uuid."""
    if not identity.is_uuid(data.get("uuid")):
        return []
    me = identity.parse(data["uuid"])
    out = []
    for f in sorted(os.listdir(PROJECTS)):
        if not f.endswith(".json") or f[:-5].lower() == name.lower():
            continue
        other = _project_head(os.path.join(PROJECTS, f))
        # (a copy made in Explorer and never opened keeps the original's inner name: that one is the copy, asked when
        # it is opened, so the original is not asked about it)
        if other and identity.is_uuid(other.get("uuid")) and identity.parse(other["uuid"]) == me \
                and other.get("name") == f[:-5] and not _same_level(data, name, other, f[:-5]):
            out.append(f[:-5])
    return out[:8]


_HEADS = {}   # path -> ((mtime, size), {"uuid", "name", "same_level_as"}): level files are read once per change


def _project_head(path):
    """A level file's identity keys ({} for one that can't be read), cached by modification time and size."""
    try:
        st = os.stat(path)
        key = (st.st_mtime_ns, st.st_size)
        hit = _HEADS.get(path)
        if hit and hit[0] == key:
            return hit[1]
        with open(path, encoding="utf-8") as fh:
            p = json.load(fh)
    except (OSError, ValueError):
        return {}
    head = {k: p.get(k) for k in ("uuid", "name", "same_level_as")} if isinstance(p, dict) else {}
    if len(_HEADS) > 2000:
        _HEADS.clear()
    _HEADS[path] = (key, head)
    return head


def mod_loader():
    """The mod loader's own code (tools/modloader/modloader.py): Install uses it, so numbers are picked one way."""
    from modloader import modloader as ml   # (tools/modloader is a package; also in the compiled program)
    return ml


ASIDE = "_editor_aside"   # next to the DLC folder: copies set aside while Install puts a level in (not seen by the game)


COMMITTED = "committed.json"   # in ASIDE: the copies of an Install that went in (deleted, never put back)


def _level_id(folder):
    """The level a package folder holds (loader installs and the editor's own), or ''."""
    for f, key in (("mod.json", "editor_id"), ("editor_project.json", "id")):
        try:
            with open(os.path.join(folder, f), encoding="utf-8") as fh:
                v = json.load(fh).get(key)
            if v:
                return str(v)
        except (OSError, ValueError, AttributeError):
            pass
    return ""


def _write_committed(aside_dir, names):
    try:   # (leftovers of an earlier Install that could not be deleted yet stay in the record)
        with open(os.path.join(aside_dir, COMMITTED), encoding="utf-8") as f:
            names = set(names) | {n for n in json.load(f) if os.path.exists(os.path.join(aside_dir, n))}
    except (OSError, ValueError, TypeError):
        pass
    tmp = os.path.join(aside_dir, COMMITTED + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(sorted(names), f)
    os.replace(tmp, os.path.join(aside_dir, COMMITTED))


def dlc_header_ok():
    """Play, Test here, Install and chapter packages copy the package header of an official DLC: is one installed?"""
    try:
        build_package.header_template(os.path.join(os.path.dirname(library.CONTENT), "Headers", "00000002"))
        return True
    except (ValueError, OSError):
        return False


def _aside_info(folder):
    """(package number, chapters) of a package folder set aside."""
    m = re.search(r"_(\d+)$", os.path.basename(folder).rsplit(".", 1)[0])
    n = int(m.group(1)) if m else 0
    chapters = set()
    try:
        from hodlib.stage import StageDef
        with open(os.path.join(folder, "data", "stage", "stage%02d_def.dat" % n), "rb") as f:
            chapters = {s.chapter for s in StageDef.parse_all(f.read())}
    except Exception:  # noqa: BLE001  (unreadable: only its number is checked)
        pass
    return n, chapters


def restore_aside(market, pk=None, kept=None):
    """Folders an interrupted Install left set aside: those of an Install that went in (listed as committed, or
    whose level is installed again) are deleted; the others go back into the DLC folder when their place, package
    number and chapter are free (`pk`: the installed packages, as the mod loader lists them). One whose place, package
    number or chapter went to something else meanwhile stays set aside (its level is still in the editor's projects)
    and is added to `kept`: it never blocks an Install. Returns the ones that could not go back although their place
    is free (named in the next error)."""
    aside_dir = os.path.join(os.path.dirname(market), ASIDE)
    if not os.path.isdir(aside_dir):
        return []
    try:
        with open(os.path.join(aside_dir, COMMITTED), encoding="utf-8") as f:
            committed = set(json.load(f))
    except (OSError, ValueError, TypeError):
        committed = set()
    stuck = []
    for d in sorted(os.listdir(aside_dir)):
        full = os.path.join(aside_dir, d)
        if not os.path.isdir(full):
            continue
        orig = os.path.join(market, d.rsplit(".", 1)[0])
        whole = glob.glob(os.path.join(glob.escape(full), "000info", "package*.dat"))
        level = _level_id(full)
        again = level and any(_level_id(p["folder"]) == level for p in pk or [])
        if d.endswith(".delete") or d in committed or not whole or again or \
                (os.path.exists(orig) and level and level == _level_id(orig)):
            shutil.rmtree(full, ignore_errors=True)   # (left over from an Install that went in)
            continue
        n, chapters = _aside_info(full)
        if pk is None or os.path.exists(orig) or any(p["package"] == n or chapters & {s["chapter"] for s in p["stages"]} for p in pk):
            # (without the installed packages nothing can be checked, so nothing goes back)
            if kept is not None:
                kept.append(full)
            continue
        try:
            chapterpack.retry(os.rename, full, orig)
        except OSError:
            stuck.append(full)
    left = {d for d in committed if os.path.exists(os.path.join(aside_dir, d))}
    if left != committed:
        if left:
            _write_committed(aside_dir, left)
        else:
            try:
                os.remove(os.path.join(aside_dir, COMMITTED))
            except OSError:
                pass
    return stuck


def install_level(project):
    """Install the level through the mod loader (its own code, so numbers are picked one way). The pack is built
    first (no lock held); then this level's earlier copies (installed by the loader, or by the editor before the
    loader did installs, and Play's copy, which holds the same music) are moved aside, out of the game's DLC folder,
    and the pack goes into the chapter this level had, or the first free one, in a free package. Afterwards the copies
    set aside are deleted; if the install fails, they are put back and nothing changed."""
    scratch = os.path.join(ROOT, "work", "chapter_tmp", "pack_" + uuid.uuid4().hex[:8])
    notes = []
    try:
        pack = export_chapter(project, scratch, notes, private_modules=True)   # (installed here: private modules stay in)
        needs = chapterpack.read_manifest(pack).get("needs_hodmods") or []   # (the game mods it needs: said after Install)
        r = _install_level(project, pack)
        r["warnings"] = notes + [w for w in r.get("warnings") or [] if w not in notes]
        r["needs_hodmods"] = needs
        return r
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def _install_level(project, built):
    ml = mod_loader()
    with ml.LOCK, build_package._INSTALL_LOCK:   # (one order everywhere: the loader's lock, then the build's)
        # The new pack takes the tracked one's place only now (the loader may be reading or installing it), and the
        # one it replaces comes back if Install fails (the list entry of what is installed must name what is installed).
        os.makedirs(CHAPTERS, exist_ok=True)
        path = os.path.join(CHAPTERS, os.path.basename(built))
        prev = path + ".prev"
        if os.path.exists(path):
            chapterpack.retry(os.replace, path, prev)
        chapterpack.retry(os.replace, built, path)
        try:
            r = _install_in(ml, project, path)
        except BaseException:
            if os.path.exists(prev):
                try:
                    chapterpack.retry(os.replace, prev, path)
                except OSError:
                    pass
            raise
        if os.path.exists(prev):
            try:
                os.remove(prev)
            except OSError:
                pass
        return r


def _install_in(ml, project, path):
    ml._need_game_closed()
    cfg = ml.config()
    if not cfg.get("content_root"):
        raise ValueError("the game's folders were not found (see the mod loader's Settings)")
    market = ml.marketplace(cfg)
    try:
        same = os.path.samefile(market, library.CONTENT)
    except OSError:
        same = os.path.normcase(os.path.realpath(market)) == os.path.normcase(os.path.realpath(library.CONTENT))
    if not same:
        raise ValueError("the mod loader is set to another game folder than the editor: check the mod loader's Settings")
    pid = project.get("id") or ""
    if not pid:
        raise ValueError("save the level first")
    gamepaths.check_listable(cfg.get("exe"))   # (a build that deletes unlisted packages needs its list)
    kept = []
    stuck = restore_aside(market, ml.packages(cfg), kept)   # (an Install that was cut off: its copies go back first, then count below)
    if stuck:
        raise ValueError("earlier copies of levels could not be put back from %s (close the game, then Install again; "
                         "if this stays, move them back into the DLC folder or delete them): %s"
                         % (os.path.dirname(stuck[0]), ", ".join(os.path.basename(s) for s in stuck)))
    pk = ml.packages(cfg)
    # Earlier copies: installs of this level the editor made itself (packs from its export folder), not a
    # .hodchapter added from elsewhere (another player's level can share an id, e.g. made from the same example).
    entries = {x["id"]: x for x in ml._load("mods.json", [])}
    ours = lambda m: (os.path.normcase(os.path.dirname(os.path.abspath(entries.get((m or {}).get("loader_id"), {}).get("path", ""))))  # noqa: E731
                      == os.path.normcase(os.path.abspath(CHAPTERS)))
    olds = [p for p in pk if p["kind"] == "mod" and (p["mod"] or {}).get("editor_id") == pid and ours(p["mod"])]
    legacy = build_package.editor_installs_of(project)
    tests = [p for p in pk if p["kind"] == "editor" and
             (ml._load_abs(os.path.join(p["folder"], "editor_project.json")) or {}).get("id") == chapterpack.EDITOR_TEST_ID]
    chapters = [s["chapter"] for p in olds for s in p["stages"]] + [c for _, _, c in legacy]
    folders = [p["folder"] for p in olds + tests] + [f for f, _, _ in legacy]
    aside_dir = os.path.join(os.path.dirname(market), ASIDE)
    os.makedirs(aside_dir, exist_ok=True)
    moved = []   # (folder, where it went)
    entry = None
    try:
        for f in folders:   # a locked copy fails here, before anything was installed
            dst = os.path.join(aside_dir, "%s.%s" % (os.path.basename(f), uuid.uuid4().hex[:6]))
            try:
                os.rename(f, dst)
            except OSError as e:
                raise ValueError("%s is in use (close the game, then try again): %s" % (os.path.basename(f), e.strerror or e))
            moved.append((f, dst))
        known = {x["id"] for x in ml._load("mods.json", [])}
        entry = ml.track(path, False)
        st = ml.state()
        free = [s["chapter"] for s in st["slots"]
                if st["reserved"] < s["chapter"] < chapterpack.EDITOR_CHAPTER and not s["entries"]]
        chapter = next((c for c in chapters if c in free), None) or (free[0] if free else None)
        if not chapter:
            raise ValueError("every chapter slot is taken: remove one in the mod loader first")
        numbers = [p["package"] for p in olds] + [n for _, n, _ in legacy]
        r = ml.install(entry["id"], chapter, package=numbers[0] if numbers else None)
    except BaseException as e:
        stuck = []
        for f, dst in reversed(moved):   # put back as it was
            try:
                chapterpack.retry(os.rename, dst, f)
            except OSError:
                stuck.append(dst)
        if entry and entry["id"] not in known:   # (the new list entry goes too)
            ml.drop_entries([entry["id"]])
        try:
            gamepaths.keep_listed(cfg.get("exe"), market)   # (copies put back are listed again)
        except OSError:
            pass
        if stuck and isinstance(e, Exception):
            raise ValueError("%s; these earlier copies could not be put back (close the game; the next Install puts "
                             "them back): %s" % (e, ", ".join(stuck))) from e
        raise
    # In. The copies set aside go, with their headers and list entries. (First noted as committed: when this is
    # cut off, the next Install deletes them instead of putting them back.)
    warnings = r.setdefault("warnings", [])
    if kept:
        warnings.append("older copies of levels stay set aside in %s: their package number or chapter is used by another mod "
                        "now (delete them if you don't need them): %s"
                        % (os.path.dirname(kept[0]), ", ".join(os.path.basename(k) for k in kept)))
    try:
        _write_committed(aside_dir, [os.path.basename(dst) for _, dst in moved])
    except OSError:
        pass   # (restore_aside still knows them: their places hold this level now)
    hdr = ml.headers_dir(cfg)
    for f, dst in moved:
        shutil.rmtree(dst, ignore_errors=True)
        if not os.path.exists(f):   # (a reinstall into the same package number has a new header by that name)
            try:
                os.remove(os.path.join(hdr, os.path.basename(f) + ".header"))
            except OSError:
                pass
    restore_aside(market, ml.packages(cfg))   # (tidies the record; copies whose place is taken stay aside)
    try:   # (a build that deletes unlisted packages keeps it; the enemy modules' problems are told too)
        gamepaths.keep_listed(cfg.get("exe"), market, warnings)
    except OSError as e:
        from hodlib import enemyproxy   # (a module sync error says what it is: the list was written before it)
        warnings.append(str(e) if isinstance(e, enemyproxy.SyncError) else
                        "installed, but this HarmonyRecomp build will delete it when the game starts: %s could not be "
                        "updated (%s)" % (gamepaths.dlc_list_path(cfg.get("exe")), e))
    try:
        ml.drop_entries([(p["mod"] or {}).get("loader_id") for p in olds if (p["mod"] or {}).get("loader_id")], keep=entry["id"])
    except (OSError, ValueError) as e:
        warnings.append("the mod loader's list could not be tidied (%s): earlier entries of this level may show there" % e)
    r.update(removed=[os.path.basename(f) for f, _, _ in legacy])
    return r


def library_tile_count(key, layer):
    """How many tiles a library tileset's fg or bg atlas has (its stage.json's per-tile collision list)."""
    if not re.match(r"^stage\w{1,16}\Z", key) or layer not in ("fg", "bg"):
        raise ValueError("bad library tileset key")
    with open(os.path.join(LIB, key, "stage.json"), encoding="utf-8") as f:
        return len(json.load(f)["tile_collision_" + layer])


def decode_data_url(url):
    """'data:image/png;base64,....' -> bytes (pictures only, size-limited)."""
    head, _, b64 = url.partition(",")
    if not head.startswith("data:image/") or ";base64" not in head:
        raise ValueError("expected a base64 image data URL")
    data = base64.b64decode(b64)
    if len(data) > MAX_UPLOAD:
        raise ValueError("picture too large (40 MB max)")
    return data


def decode_any_url(url, limit=MAX_UPLOAD):
    """Any base64 data URL -> bytes (uploaded audio)."""
    head, _, b64 = url.partition(",")
    if not head.startswith("data:") or ";base64" not in head:
        raise ValueError("expected a base64 data URL")
    data = base64.b64decode(b64)
    if len(data) > limit:
        raise ValueError("file too large (%d MB max)" % (limit >> 20))
    return data


def decode_midi_url(url):
    """'data:audio/midi;base64,...' (or any data URL holding a Standard MIDI File) -> bytes, max 2 MB."""
    head, _, b64 = url.partition(",")
    if not head.startswith("data:") or ";base64" not in head:
        raise ValueError("expected a base64 data URL")
    data = base64.b64decode(b64)
    if len(data) > (2 << 20) or data[:4] != b"MThd":
        raise ValueError("not a MIDI file (or larger than 2 MB)")
    return data


PREVIEWS = os.path.join(ROOT, "work", "sf_render")
PLAY_LOG = os.path.join(ROOT, "work", "play_chapter.log")
PLAY_RUN = {}   # the running play_chapter.py (Play / Test here), one at a time
PLAY_LOCK = threading.RLock()


PLAY_STOP = os.path.join(ROOT, "work", "play_chapter.stop")   # (play_chapter.py stops by itself when this appears)


PLAY_START_ENV = os.path.join(ROOT, "work", "play_start_env.json")   # (the game mods' start variables for play_chapter)


def play_mod_start(also_on=()):
    """The Mod Loader's start setup for Play (modloader.start_setup: the game mods' files, the HoD proxy's redirect
    table and feature settings), so a level with a game mod's enemies, items or player character plays as from the
    Mod Loader's Start. The running game is closed first (Play would close it anyway; the mods' files must be put in
    with it closed, and the loader then follows the new game, not the old one). -> (cfg, setup) or None when the Mod
    Loader is not set up for the game Play starts (Play then starts it without game mods, as before). Raises
    ValueError when a game mod that is on can't go in (Play would start a level without what it needs).
    also_on: ids of game mods to switch on for this run only (the level's collision-shape mods: play_shape_mods); the
    Mod Loader's own list keeps them as they are."""
    ml = mod_loader()
    cfg = ml.config()
    gx = gamepaths.game_exe(library.PATHS.get("exe"))
    if not (cfg.get("exe") and cfg.get("content_root") and gx and gamepaths.same_file(gamepaths.game_exe(cfg["exe"]), gx)):
        return None
    deadline = time.time() + PLAY_BUILD_WAIT
    while True:
        try:
            return _play_mod_start_locked(ml, cfg, also_on)
        except _PlayWaits as w:   # (a host library is being built, as in the Mod Loader's Start: Play waits, not refuses)
            if time.time() >= deadline:
                raise ValueError("%s (Play waited %d minutes for it: press Play again when it is done)"
                                 % (w, PLAY_BUILD_WAIT // 60)) from None
            time.sleep(PLAY_BUILD_POLL)   # (the lock is let go between looks: the builds' own threads need it)


PLAY_BUILD_WAIT = 600   # seconds Play waits for the game mods' builds
PLAY_BUILD_POLL = 4


PLAY_SYNCED = [None]   # (what the last good package sync of a Play saw: the next Play with the same skips it)


def _play_sync_sig(cfg, mods):
    """The game build and each game mod's id, switch and version: a package is made again when any of them changes."""
    try:
        st = os.stat(gamepaths.game_exe(cfg["exe"]))
        gx = (st.st_mtime_ns, st.st_size)
    except (OSError, TypeError, KeyError):
        gx = None
    return (cfg.get("exe"), gx, tuple((m.get("id"), bool(m.get("enabled")), str(m.get("version"))) for m in mods))


class _PlayWaits(ValueError):
    """What Play waits for: builds of the game mods' files or host libraries that are running."""


def _play_mod_start_locked(ml, cfg, also_on=()):
    with ml.LOCK:
        if ml.game_running():
            for x in gamepaths.play_exes(library.PATHS):   # (by full path: another install's game stays open)
                procs.kill_exe(x, wait=5.0)
            if ml.game_running():
                raise ValueError("the running game did not close: close it, then press Play again")
        mods = ml.HODMODS.list(cfg)
        busy = [m["title"] for m in mods if m["enabled"] and (ml.HODMODS.jobs.view(m["id"]) or {}).get("state") == "running"]
        if busy:
            raise _PlayWaits("the Mod Loader is still taking files out for, or making the files of, %s" % ", ".join(busy))
        # (the game mods' own packages, as the loader's Start puts them in: only when something changed or the last
        # try failed; the sync is a scan of every mod's packages, so a Play with nothing new skips it)
        sig = _play_sync_sig(cfg, mods)
        if ml._PKG_DIRTY[0] or ml._PKG_FAILED[0] is not None or sig != PLAY_SYNCED[0] or ml.hodmod_packages_differ(cfg, mods):
            PLAY_SYNCED[0] = None
            bad = []
            ml.hodmod_packages_sync(cfg, bad)
            if not bad:
                PLAY_SYNCED[0] = sig
            if bad and all(b in ml._PKG_BUILDING for b in bad):
                raise _PlayWaits("; ".join(bad))
            if bad:
                raise ValueError("the game mods' packages are not ready (%s): open the Mod Loader and press Start once, "
                                 "or wait for its build" % "; ".join(bad))
        try:
            if also_on:   # (switched on for this run only: a planned state, the stored one is not changed)
                saved = {k: dict(v) for k, v in ml.HODMODS.saved().items()}
                for mid in also_on:
                    saved.setdefault(mid, {})["enabled"] = True
                try:
                    return cfg, ml.start_setup(cfg, check_needs=False, saved=saved)
                except Exception as e:  # noqa: BLE001  (best effort: Play starts as before without them, and says why)
                    if type(e).__name__ not in ("PackError", "PatchError"):
                        raise
                    setup = ml.start_setup(cfg, check_needs=False)
                    setup["also_failed"] = str(e).replace("the game was not started: ", "")
                    return cfg, setup
            return cfg, ml.start_setup(cfg, check_needs=False)   # (Play checks its own level's needs: game_mod_need_problem)
        except Exception as e:  # noqa: BLE001  (the loader's PackError and the game mods' PatchError: said)
            if type(e).__name__ not in ("PackError", "PatchError"):
                raise
            raise ValueError(str(e).replace("the game was not started: ", "")) from None


PLAY_SAVE_POLL = 2.0   # seconds between looks for the game's end (Play's put-back of the save)
PLAY_SAVE_NOTES = []   # (put-backs of an earlier Play's save the player has not been told about yet)


def _play_saves_now(root):
    """[(save name, folder)] of the game's saves under this content root, as the Mod Loader lists them."""
    return mod_loader().save_folders({"content_root": root})


def _play_game_up():
    return any(procs.exe_running(x) for x in gamepaths.play_exes(library.PATHS))


def play_save_begin():
    """Before Play starts the game (under PLAY_LOCK): the running game closed, an earlier Play's save that was never put
    back put back first, then every profile's saves backed up (hodlib/savebackups.py; the Mod Loader's folder and its
    setting for how many are kept). -> (the pending record, [notes]). Raises ValueError (the game did not close) or
    OSError (no backup: Play does not start without one)."""
    ml = mod_loader()
    for x in gamepaths.play_exes(library.PATHS):   # (by full path: another install's game stays open)
        if procs.exe_running(x):
            procs.kill_exe(x, wait=5.0)
    if _play_game_up():
        raise ValueError("the running game did not close: close it, then press Play again")
    notes, PLAY_SAVE_NOTES[:] = list(PLAY_SAVE_NOTES), []   # (said with this Play, if the page has not said them)
    res = savebackups.play_restore(ml.DATA, _play_saves_now, game_running=_play_game_up)
    if res:
        notes.append(savebackups.note(res, recovered=True))
    cfg = {"content_root": library.CONTENT_ROOT}
    return savebackups.play_begin(ml.HODMODS, cfg, ml.DATA, ml.save_folders(cfg)), notes


def play_save_end(rec_id, poll=None):
    """Put the save back once this Play's game has closed (and its play_chapter.py has ended): two looks in a row
    with neither running. Started under PLAY_LOCK: the play_chapter.py run is read once the Play's request lets go of
    it. A Play that was replaced, or whose save someone else put back, does nothing."""
    poll = PLAY_SAVE_POLL if poll is None else poll
    with PLAY_LOCK:
        proc = PLAY_RUN.get("proc")
    quiet = 0
    while True:
        if (proc is not None and proc.poll() is None) or _play_game_up():
            quiet = 0
        else:
            quiet += 1
            if quiet >= 2:
                try:
                    res = savebackups.play_restore(mod_loader().DATA, _play_saves_now, only_id=rec_id,
                                                   game_running=_play_game_up)
                except savebackups.Busy:
                    quiet = 0
                    continue
                except OSError as e:
                    PLAY_SAVE_NOTES.append("Play could not put the save back as it was before it (%s): the editor tries "
                                           "again at its next Play or start" % e)
                    print(PLAY_SAVE_NOTES[-1], flush=True)
                    return None
                if res:
                    print(savebackups.note(res), flush=True)
                return res
        time.sleep(poll)


def play_save_recover_at_start():
    """At the editor's start: a Play's save that was never put back (the editor or its server closed while the game
    ran) is put back, once the game has closed; the player is told (PLAY_SAVE_NOTES, the page asks at its start)."""
    ml = mod_loader()
    rec = savebackups.play_pending(ml.DATA)
    if not rec:
        return None
    while True:
        try:
            res = savebackups.play_restore(ml.DATA, _play_saves_now, only_id=rec["id"], game_running=_play_game_up)
            break
        except savebackups.Busy:
            time.sleep(PLAY_SAVE_POLL)
        except OSError as e:
            res = None
            PLAY_SAVE_NOTES.append("The level editor's last Play ended without putting the save back, and it could not "
                                   "be put back now (%s; its backup: %s)" % (e, rec["backup"]))
            break
    if res:
        PLAY_SAVE_NOTES.append(savebackups.note(res, recovered=True))
    if PLAY_SAVE_NOTES:
        print(PLAY_SAVE_NOTES[-1], flush=True)
    return res


def stop_play_run():
    """Stop a running Play: asked first (so it puts back what it changed), killed if it does not stop."""
    with PLAY_LOCK:
        proc = PLAY_RUN.get("proc")
        if proc and proc.poll() is None:
            try:
                open(PLAY_STOP, "w").close()
                proc.wait(12)   # (a memory scan in progress finishes first)
            except (OSError, subprocess.TimeoutExpired):
                proc.kill()
                try:
                    proc.wait(5)
                except subprocess.TimeoutExpired:
                    pass
            PLAY_RUN["stopped"] = True
        try:
            os.remove(PLAY_STOP)
        except OSError:
            pass
SAVE_LOCK = threading.Lock()
IMPORT_LOCK = threading.Lock()
RENDER_SLOTS = threading.BoundedSemaphore(2)   # at most two VLC renders at a time
PREFABS = os.path.join(ROOT, "prefabs")
PREFAB_RE = re.compile(r"^[A-Za-z0-9_\- ]{1,48}\Z")


def list_prefabs():
    os.makedirs(PREFABS, exist_ok=True)
    out = []
    for f in sorted(os.listdir(PREFABS)):
        if f.endswith(".json"):
            try:
                d = json.load(open(os.path.join(PREFABS, f)))
                out.append({"name": d["name"], "w": d["brush"]["w"], "h": d["brush"]["h"],
                            "objects": d.get("objects", 0), "level": d.get("level", ""),
                            "thumb": "/prefabs/" + urllib.parse.quote(d["name"]) + ".png"})
            except (OSError, ValueError, KeyError, TypeError, AttributeError):   # (a damaged file is left out of the list)
                continue
    return out


def render_preview(req):
    """Render the demo tune (or an uploaded MIDI) with one SoundFont; cached by content."""
    midi = decode_midi_url(req["midi"]) if req.get("midi") else open(os.path.join(soundfonts.ROOT, "demo_castle.mid"), "rb").read()
    sf = req["soundfont"]
    key = hashlib.sha256(midi + sf.encode()).hexdigest()[:16]
    os.makedirs(PREVIEWS, exist_ok=True)
    wav = os.path.join(PREVIEWS, key + ".wav")
    if not os.path.exists(wav):
        tag = uuid.uuid4().hex[:8]
        mid, tmp = os.path.join(PREVIEWS, "%s.%s.mid" % (key, tag)), os.path.join(PREVIEWS, "%s.%s.tmp.wav" % (key, tag))
        try:
            open(mid, "wb").write(midi)
            if not RENDER_SLOTS.acquire(timeout=120):
                raise ValueError("busy rendering other previews; try again in a moment")
            try:
                soundfonts.render(mid, sf, tmp)      # raises when VLC produced no audio
            finally:
                RENDER_SLOTS.release()
            os.replace(tmp, wav)                     # only a finished render is ever served
        finally:
            for f in (mid, tmp):
                if os.path.exists(f):
                    os.remove(f)
        _trim_previews()
    return "/preview/" + key + ".wav"


def _trim_previews(keep=40):
    """The preview cache keeps the newest renders only."""
    wavs = sorted((os.path.join(PREVIEWS, f) for f in os.listdir(PREVIEWS) if f.endswith(".wav") and ".tmp." not in f),
                  key=os.path.getmtime, reverse=True)
    for f in wavs[keep:]:
        try:
            os.remove(f)
        except OSError:
            pass


def music_cues():
    return music.game_cues(library.GAME_DATA, library.official_folders())


def build_index():
    index = json.load(open(os.path.join(LIB, "index.json")))
    pkg_of = {s["key"]: s["package"] for s in index["stages"]}
    for e in index["enemies"] + index["spawners"]:
        e["packages"] = sorted({pkg_of[k] for k in e["stages"]})
    for g in index["gimmicks"]:
        g["packages"] = sorted({pkg_of[k] for k in g["stages"]})
        t = next(iter(g.get("templates", {}).values()), None)
        if t and len(t["name"]) >= 16:   # the class name continues in the 10 "mid" bytes
            tail = bytes.fromhex(t.get("mid", "")).split(b"\0")[0].decode("ascii", "replace")
            g["name"] = (t["name"] + tail).lstrip("+")
    # survivalItem (a Survival layer's pickup) is only in the game's Survival set files, which the library leaves out:
    # its template from those, so the palette has it and the level check knows it
    if not any(g["name"] == "survivalItem" for g in index["gimmicks"]):
        from hodlib import survivalarena
        base = [s for s in library.stages() if s.key == survivalarena.OFFICIAL_STAGE]
        try:
            lay = survivalarena.official_layer(base[0].path("stage")) if base else {}
        except Exception:  # noqa: BLE001  (a damaged game file: no survivalItem in the list, the rest still loads)
            lay = {}
        t = next((g for g in (lay.get("survival") or {}).get("gimmicks", []) if g["name"] == "survivalItem"), None)
        if t:
            index["gimmicks"].append({"name": "survivalItem", "parents": [], "stages": [survivalarena.OFFICIAL_STAGE],
                                      "templates": {str(len(t["params"]) // 2): dict(t, stage=survivalarena.OFFICIAL_STAGE)},
                                      "packages": [0]})
    for s in index["stages"]:      # a few stages ship no parallax background
        s["has_far"] = os.path.exists(os.path.join(LIB, s["key"], "far.png"))
    # Per-placement enemy flags used by the shipped stages: the only per-level setting an enemy reads
    # (behavior itself is the enemy type's code). Shown as known-good variants in the Object panel.
    variants = {}
    for s in index["stages"]:
        meta = json.load(open(os.path.join(LIB, s["key"], "stage.json")))
        for mode in ("normal", "hard"):
            for e in (meta.get(mode) or {}).get("enemies", []):
                v = variants.setdefault(e["name"], {}).setdefault(str(e.get("flags", 0)), {"count": 0, "stages": []})
                v["count"] += 1
                if s["key"] not in v["stages"]:
                    v["stages"].append(s["key"])
    for e in index["enemies"]:
        e["flag_variants"] = variants.get(e["name"], {})
    index["music"] = music_cues()
    # (the game's own tracks larger than the stock game's music room, e.g. BGM_007: a level using one needs the Bigger
    # sound memory game mod too, hodlib/music.py heap_needed)
    index["music_big"] = {}
    for f in glob.glob(os.path.join(glob.escape(library.GAME_DATA), "data", "sound", "BGM_*.xwb")):
        n = os.path.getsize(f)
        if n > music.STOCK_MUSIC:
            index["music_big"][os.path.splitext(os.path.basename(f))[0]] = {"bytes": n, "needs": music.heap_needed(n) or 0,
                                                                             "note": music.heap_note(n, "this game track")}
    index["custom_music"] = music.list_tracks()
    index["music_packs"] = musicpack.installed_tracks(library.CONTENT)
    index["music_presets"] = music.preset_seconds()
    folders = library.package_drive_folders()
    index["packages_used"] = {str(n): os.path.basename(f) for n, f in folders.items()}
    index["official_packages"] = sorted(gamepaths.OFFICIAL_NAMES)   # kept for the official DLC, owned or not
    index["package_names"] = {str(n): gamepaths.package_name(os.path.basename(f), n) for n, f in folders.items()}
    chapters = {s["def"]["chapter"] for s in index["stages"]}
    editor = {}
    for folder in build_package._editor_folders():
        f = os.path.join(folder, "editor_project.json")
        try:
            proj = json.load(open(f))
            chapters.add(int(proj["chapter"]))
            editor[str(int(proj["package"]))] = {"name": proj.get("name"), "id": proj.get("id"),
                                                 "chapter": int(proj["chapter"])}
        except (OSError, ValueError, KeyError):
            continue
    index["loader_chapters"] = library.loader_chapters()   # (they take chapter slots too)
    index["dlc_header"] = dlc_header_ok()   # (Play, Install and chapter packages copy an official DLC's header)
    index["version"] = version.VERSION
    index["level_format"] = version.LEVEL_FORMAT   # (a saved level's "format"; levels without one are format 1)
    index["prunes_dlc"] = gamepaths.prunes_unlisted_dlc(library.PATHS.get("exe"))   # (its dlc_packages.txt must list ours)
    index["prune_note"] = gamepaths.PRUNE_NOTE
    from hodlib import toolcaps   # (the editor's caps: Wrex / proxy numbers)
    index["caps"] = toolcaps.limits()
    try:
        gamepaths.keep_listed(library.PATHS.get("exe"), library.CONTENT)   # (put right after an update of that game)
    except OSError as e:
        from hodlib import enemyproxy
        index["prune_note"] = (gamepaths.PRUNE_NOTE + " (the list can't be written now: %s)" % e) if not \
            isinstance(e, enemyproxy.SyncError) else gamepaths.PRUNE_NOTE + ". Enemy modules: %s" % e
    chapters.update(c["chapter"] for c in index["loader_chapters"])
    index["chapters_used"] = sorted(chapters)
    index["editor_packages"] = editor
    index["items"] = items.catalog()
    index["item_pools"] = {str(k): v for k, v in items.pools().items()}   # (the chests' game pools, read only)
    index["drops"] = items.enemy_drops()
    # (the DLC enemies a custom enemy can borrow, and the base-game ones, which need the HoD proxy)
    index["custom_enemy_bases"] = customenemies.bases(library.CONTENT, basegame=True) + mod_enemy_bases()
    from hodlib import bossbyte   # (the classes a Stage boss placement gives the boss byte: tools/hodproxy/bossbyte.h)
    index["boss_byte_classes"] = list(bossbyte.NAMES)
    gm = game_mods()   # (the tools' own game mods: which are on; chests name the items of those on, L5)
    index["game_mods"] = {k: {"title": v["title"], "on": v["on"]} for k, v in gm.items()}
    index["collision_shapes"] = collision_shape_catalogue()   # (the Collision list's Shapes: shapes.js)
    index["items"] = index["items"] + items.mod_items(gm, have=index["items"])
    # (the item-slot items of the mods that are on, at the numbers the Mod Loader gives them now: ITEM_SLOTS_SPEC 10b)
    index["items"] = index["items"] + levelrefs.picker_items(levelrefs.numbers_now(), have=index["items"])
    from hodlib import enemyproxy   # (can the HoD proxy go next to the game: base-game ones appear only with it)
    index["hod_proxy"] = {"built": os.path.exists(enemyproxy.PROXY),
                          "game": bool(enemyproxy.runtime_of(library.PATHS.get("exe"))[1])}
    index["custom_enemy_limits"] = {"per_level": customenemies.MAX_ENEMIES, "per_base": customenemies.MAX_PER_BASE,
                                    "packages": sorted(customenemies.SAFE_PACKAGES), "elements": customenemies.ELEMENTS,
                                    "packages_text": customenemies.packages_text(),
                                    "kill_count_packages": customenemies.KILL_COUNT_PACKAGES}
    portraits = os.path.join(LIB, "portraits", "index.json")
    index["portraits"] = json.load(open(portraits)) if os.path.exists(portraits) else {}
    # (the object memory sizes of the Bigger sound and object memory game mod: the level check names the size a busy
    # level needs, and the level saves it: hodlib/objheap.py)
    index["object_memory"] = {"stock": objheap.STOCK_MIB, "sizes": list(objheap.sizes()), "title": objheap.title()}
    return index


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        if "/api/" in self.path:
            sys.stderr.write("%s\n" % (fmt % args))

    def send_json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, path, cache=True):
        if not os.path.isfile(path):
            self.send_error(404)
            return
        ext = os.path.splitext(path)[1].lower()
        self.send_response(200)
        self.send_header("Content-Type", MIME.get(ext, "application/octet-stream"))
        self.send_header("Content-Length", str(os.path.getsize(path)))
        # Projects, tilesets and uploaded pictures change in place: never let the browser reuse an old copy.
        if not cache:
            self.send_header("Cache-Control", "no-store")
        else:
            self.send_header("Cache-Control", "no-cache" if ext in (".html", ".js", ".css", ".json") else "max-age=3600")
        self.end_headers()
        with open(path, "rb") as f:
            while chunk := f.read(1 << 20):
                self.wfile.write(chunk)

    def safe_join(self, base, rel):
        p = os.path.normpath(os.path.join(base, rel))
        return p if p.startswith(os.path.normpath(base) + os.sep) else None

    def body(self):
        n = int(self.headers.get("Content-Length", 0))
        if n < 0 or n > MAX_UPLOAD * 7:      # share packs (200 MB) arrive base64-encoded
            raise ValueError("request too large")
        return self.rfile.read(n)

    def same_origin(self):
        """POSTs must come from the editor page itself (blocks other web pages driving the API)."""
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        if origin is not None and urllib.parse.urlparse(origin).netloc != host:
            return False
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            return False
        return host.split(":")[0] in ("localhost", "127.0.0.1")

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(url.query)
        if self.headers.get("Host", "").split(":")[0] not in ("localhost", "127.0.0.1"):
            return self.send_error(403)   # a page on another site that re-pointed its name at this machine
        try:
            if url.path in ("/", "/index.html"):
                return self.send_file(os.path.join(STATIC, "index.html"))
            if enemymaker.handle_get(self, url, q):   # the Enemy Maker (enemymaker.py)
                return
            if musicmaker.handle_get(self, url, q):   # the Music tab (musicmaker.py)
                return
            if modview.handle_get(self, url, q):   # the HoD Mods tab: a read-only look inside a .hodmod (hodlib/modview.py)
                return
            if url.path == "/api/mod_enemy/picture":   # a game mod enemy's Compendium picture (its kit on this PC)
                path = mod_enemy_picture((q.get("base") or [""])[0])
                if not path:
                    return self.send_error(404)
                data = mod_enemy_thumb(path) if (q.get("thumb") or [""])[0] == "1" else None   # (?thumb=1: cropped to its art)
                if data is None:
                    return self.send_file(path, cache=False)
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(data)
                return
            if url.path == "/api/mod_enemy/sprite":   # a game mod enemy's map sprite, from its kit's sprite files
                try:
                    spr = mod_enemy_sprite((q.get("base") or [""])[0])
                except Exception as e:  # noqa: BLE001  (a kit that can't be drawn: the editor uses its picture)
                    sys.stderr.write("mod enemy sprite: %s\n" % e)
                    spr = None
                return self.send_json(spr) if spr else self.send_json({"error": "no sprite"}, 404)
            if url.path.startswith("/static/"):
                p = self.safe_join(STATIC, url.path[len("/static/"):])
                return self.send_file(p) if p else self.send_error(404)
            if url.path.startswith("/library/"):
                p = self.safe_join(LIB, urllib.parse.unquote(url.path[len("/library/"):]))
                return self.send_file(p) if p else self.send_error(404)
            if url.path.startswith("/tilesets/"):
                p = self.safe_join(tilesets.ROOT, urllib.parse.unquote(url.path[len("/tilesets/"):]))
                return self.send_file(p, cache=False) if p else self.send_error(404)
            if url.path == "/api/tilesets":
                return self.send_json({"tilesets": tilesets.list_all(), "physics": tilesets.PHYSICS})
            if url.path.startswith("/api/romtiles"):   # (tiles and backgrounds from the player's own ROMs)
                try:
                    return self.romtiles_get(url, q)
                except ValueError as e:   # (romtiles.RomTilesError: no ROM, a room it can't read)
                    return self.send_json({"error": str(e)}, 400)
            if url.path == "/api/tileset":   # (checked fields only: a shared level's tileset is someone else's file)
                name = q.get("name", [""])[0]
                if not tilesets.NAME_RE.match(name):
                    return self.send_error(404)
                try:
                    return self.send_json(tilesets.load_meta(name))
                except FileNotFoundError:
                    return self.send_error(404)
                except ValueError as e:
                    return self.send_json({"error": "this tileset is damaged (%s)" % e}, 400)
            if url.path == "/api/tileset-layout":
                name, key, layer = q.get("name", [""])[0], q.get("key", [""])[0], q.get("layer", [""])[0]
                try:
                    if name:
                        if not tilesets.NAME_RE.match(name):
                            return self.send_error(404)
                        meta = tilesets.load_meta(name)
                        if meta.get("layout"):
                            return self.send_json({"layout": meta["layout"], "saved": True})
                        return self.send_json({"layout": tilesets.default_layout(name), "saved": False})
                    tiles = library_tile_count(key, layer)
                    return self.send_json({"layout": tilesets.library_layout(key, layer, tiles), "saved": True})
                except FileNotFoundError:
                    return self.send_error(404)
                except ValueError as e:
                    return self.send_json({"error": str(e)}, 400)
            if url.path == "/api/library-physics":
                key = q.get("key", [""])[0]
                if not re.match(r"^stage\w{1,16}\Z", key):
                    return self.send_json({"error": "bad tileset key"}, 400)
                return self.send_json(tilesets.library_physics(key))
            if url.path.startswith("/preview/"):
                p = self.safe_join(PREVIEWS, urllib.parse.unquote(url.path[len("/preview/"):]))
                return self.send_file(p, cache=False) if p else self.send_error(404)
            if url.path.startswith("/music/"):
                p = self.safe_join(music.ROOT, urllib.parse.unquote(url.path[len("/music/"):]))
                if p and p.endswith(".wav") and not os.path.isfile(p) and os.path.isfile(p[:-4] + ".mp3"):
                    p = p[:-4] + ".mp3"   # (an XMA track's preview, decoded to MP3: hodlib/xmatracks.py)
                return self.send_file(p, cache=False) if p and p.endswith((".wav", ".mp3")) else self.send_error(404)
            if url.path == "/api/music":
                from hodlib import ffmpegtools, xmatracks
                return self.send_json({"tracks": music.list_tracks(), "presets": music.preset_seconds(),
                                       "packs": musicpack.installed_tracks(library.CONTENT),
                                       # (XMA imports, as the Music tab makes them: its XACT or xma2encode, ffmpeg)
                                       "encoder": xmatracks.any_encoder(), "ffmpeg": ffmpegtools.find()["found"]})
            if url.path.startswith("/prefabs/"):
                p = self.safe_join(PREFABS, urllib.parse.unquote(url.path[len("/prefabs/"):]))
                return self.send_file(p, cache=False) if p else self.send_error(404)
            if url.path == "/api/prefabs":
                return self.send_json({"prefabs": list_prefabs()})
            if url.path == "/api/tileprefabs":   # (strict: an unreadable file must not look like "no prefabs")
                try:
                    return self.send_json({"prefabs": tile_prefabs.load(ROOT, q.get("key", [""])[0], strict=True)})
                except ValueError as e:
                    return self.send_json({"error": str(e)}, 500)
            if url.path == "/api/tileprefabs/all":
                return self.send_json({"tilesets": tile_prefabs.load_all(ROOT)})
            if url.path == "/api/tileprefabs/suggest":
                return self.send_json({"suggestions": tile_prefabs.suggest(ROOT, LIB, q.get("key", [""])[0], q.get("layer", [""])[0])})
            if url.path == "/api/room_prefabs":   # the base game's and official DLC's rooms as ready pieces (built from the library once)
                return self.send_json({"rooms": room_prefabs.rooms(LIB), "stamp": int(room_prefabs.library_stamp(LIB) or 0)})
            if url.path.startswith("/exports/"):
                p = self.safe_join(sharepack.EXPORTS, urllib.parse.unquote(url.path[len("/exports/"):]))
                if not p or not os.path.isfile(p):
                    return self.send_error(404)
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Disposition", 'attachment; filename="%s"' % os.path.basename(p))
                self.send_header("Content-Length", str(os.path.getsize(p)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                with open(p, "rb") as f:
                    while chunk := f.read(1 << 20):
                        self.wfile.write(chunk)
                return
            if url.path == "/api/soundfonts":
                return self.send_json({"soundfonts": soundfonts.list_all()})
            if url.path.startswith("/chapters/"):   # exported chapter packages, as downloads
                p = self.safe_join(EXPORTS, urllib.parse.unquote(url.path[len("/chapters/"):]))
                if not p or not os.path.isfile(p):
                    return self.send_error(404)
                data = open(p, "rb").read()
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Disposition", 'attachment; filename="%s"' % os.path.basename(p))
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(data)
                return
            if url.path.startswith("/assets/"):
                p = self.safe_join(os.path.join(PROJECTS, "assets"), urllib.parse.unquote(url.path[len("/assets/"):]))
                return self.send_file(p, cache=False) if p else self.send_error(404)
            if url.path == "/api/index":
                return self.send_json(build_index())
            if url.path == "/api/survival/official":   # the game's own Survival set files (on Chapter 1's map)
                import struct
                from hodlib import survivalarena
                base = [s for s in library.stages() if s.key == survivalarena.OFFICIAL_STAGE]
                try:
                    if not base:
                        raise OSError("the base game's Chapter 1 is not in the game files")
                    return self.send_json(survivalarena.official_layer(base[0].path("stage")))
                except (OSError, ValueError, IndexError, struct.error) as e:
                    return self.send_json({"error": "the game's Survival set files can't be read (%s)" % e}, 400)
            if url.path == "/api/projects":
                os.makedirs(PROJECTS, exist_ok=True)
                names = sorted(os.path.splitext(os.path.basename(p))[0] for p in glob.glob(os.path.join(glob.escape(PROJECTS), "*.json")))
                unusable = [n for n in names if not NAME_RE.match(n)]   # (e.g. "Castle.v2": they would not open)
                names = [n for n in names if NAME_RE.match(n)]
                assets = sorted(os.path.basename(p) for p in glob.glob(os.path.join(glob.escape(PROJECTS), "assets", "*"))
                                if p.lower().endswith((".png", ".jpg", ".jpeg")))
                saved = {}   # (when each was last saved: the editor tells a kept draft older than its level apart)
                for n in names:
                    try:
                        saved[n] = int(os.path.getmtime(os.path.join(PROJECTS, n + ".json")) * 1000)
                    except OSError:
                        pass
                return self.send_json({"projects": names, "unusable": unusable, "assets": assets, "saved": saved})
            if url.path == "/api/uuid_shared":   # (D3 for a restored draft: other saved files with its uuid)
                name = q.get("name", [""])[0]
                try:
                    same = json.loads(q.get("same", ["[]"])[0])
                    data = {"uuid": q.get("uuid", [""])[0], "same_level_as": same if isinstance(same, list) else []}
                except ValueError:
                    return self.send_json({"error": "bad request"}, 400)
                if not NAME_RE.match(name):
                    return self.send_json({"shared": []})
                return self.send_json({"shared": _uuid_shared(data, name)})
            if url.path == "/api/project":
                name = q.get("name", [""])[0]
                if not NAME_RE.match(name):
                    return self.send_json({"error": "bad project name"}, 400)
                path = os.path.join(PROJECTS, name + ".json")
                if not os.path.isfile(path):
                    return self.send_error(404)
                data = json.load(open(path))
                # (what still loads without a uuid, legacy: the page warns, and a save writes the UUIDs; user
                # 2026-12-06 "Warn for now")
                try:
                    no_uuid = levelrefs.no_uuid_notes(data)
                except Exception:  # noqa: BLE001  (a damaged part: the level check says it)
                    no_uuid = []
                # (references by UUID, C5: mod enemies' bases and item-slot items' words as this PC numbers them;
                # legacy needs_hodmods ids -> needs_mods, D5. A reference that can't be resolved is kept: Play says it)
                try:
                    data, _ = levelrefs.prepare(data, strict=False)
                    levelrefs.upgrade_needs(data)
                except Exception:  # noqa: BLE001  (a damaged part opens as it is; the level check says the rest)
                    traceback.print_exc()
                if no_uuid and isinstance(data, dict):
                    data["_no_uuid"] = no_uuid
                shared = _uuid_shared(data, name)
                if shared:   # (another level file has this uuid: the editor asks once whether this is a copy, D3)
                    data["_uuid_shared"] = shared
                elif data.get("id") and not identity.is_uuid(data.get("uuid")) and data.get("name") != name:   # the editor keeps name == file name: this is a copy
                    for f in os.listdir(PROJECTS):
                        if f.endswith(".json") and f[:-5].lower() != name.lower():
                            try:
                                if json.load(open(os.path.join(PROJECTS, f))).get("id") == data["id"]:
                                    data["_id_shared"] = True   # a copy: the editor gives this one a new id
                                    break
                            except (OSError, ValueError):
                                continue
                return self.send_json(data)
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            return self.send_json({"error": str(e)}, 500)
        self.send_error(404)

    def romtiles_get(self, url, q):
        from hodlib import romtiles
        arg = lambda k, d="": (q.get(k) or [d])[0]  # noqa: E731
        if url.path == "/api/romtiles":
            return self.send_json({"games": romtiles.status()})
        if url.path == "/api/romtiles/rooms":
            return self.send_json({"rooms": romtiles.rooms(arg("game"))})
        if url.path == "/api/romtiles/picture":
            try:
                r = {"game": arg("game"), "sector": int(arg("sector", "0")), "room": int(arg("room", "0")),
                     "layer": int(arg("layer", "0")), "part": arg("part", "layer"), "scale": int(arg("scale", "1"))}
            except ValueError:
                return self.send_json({"error": "bad numbers"}, 400)
            pic = romtiles.render(r, check=False)
            from PIL import Image
            im = Image.fromarray(pic, "RGBA")
            thumb = arg("thumb")
            if thumb.isdigit() and 16 <= int(thumb) < im.width:
                im = im.resize((int(thumb), max(1, round(im.height * int(thumb) / im.width))), Image.NEAREST)
            buf = io.BytesIO()
            im.save(buf, "PNG")
            data = buf.getvalue()
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Picture-Size", "%dx%d" % (pic.shape[1], pic.shape[0]))
            self.end_headers()
            self.wfile.write(data)
            return
        return self.send_error(404)

    def romtiles_post(self, url, req):
        from hodlib import romtiles
        if url.path == "/api/romtiles/pick":
            from hodlib import dialogs
            p = dialogs.open_file("Choose your own copy of the game (ROM tiles)",
                                  [("GBA and NDS ROMs, J2ME .jar (or a .zip of one)", "*.gba;*.nds;*.jar;*.zip")])
            if not p:
                return self.send_json({"cancelled": True, "games": romtiles.status()})
            return self.send_json({"game": romtiles.add_source(p), "games": romtiles.status()})
        if url.path == "/api/romtiles/recipe":   # (the recipe with its picture's sha256: a ROM far background)
            r = romtiles.check_recipe(req.get("recipe"), need_sha=False)
            r["sha256"] = romtiles.picture_sha(romtiles.render(r, check=False))
            return self.send_json({"recipe": r})
        if url.path == "/api/romtiles/source":
            p = str(req.get("path", ""))
            if not os.path.isfile(p):
                return self.send_json({"error": "no such file"}, 400)
            return self.send_json({"game": romtiles.add_source(p), "games": romtiles.status()})
        return self.send_error(404)

    def do_POST(self):
        url = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(url.query)
        if not self.same_origin():
            return self.send_json({"error": "requests must come from the editor page"}, 403)
        try:
            if enemymaker.handle_post(self, url, q):   # the Enemy Maker (enemymaker.py)
                return
            if musicmaker.handle_post(self, url, q):   # the Music tab (musicmaker.py)
                return
            if url.path.startswith("/api/modview/") and modview.handle_post(self, url, self.body()):   # (the HoD Mods tab: upload to look into, edit drafts, Save as)
                return
            if url.path == "/api/project":
                name = q.get("name", [""])[0]
                if not NAME_RE.match(name):
                    return self.send_json({"error": "bad project name"}, 400)
                data = json.loads(self.body())
                # (the item map of the item-slot items the level gives, by UUID, as numbered now; legacy needs ids ->
                # UUIDs, D5: written back as UUIDs at this save)
                nums = levelrefs.numbers_now()
                if nums is not None and isinstance(data, dict):
                    m = levelrefs.item_map(data, nums)
                    if m:
                        data["item_slots"] = m
                    else:
                        data.pop("item_slots", None)
                if isinstance(data, dict):
                    levelrefs.upgrade_needs(data)
                os.makedirs(PROJECTS, exist_ok=True)
                with SAVE_LOCK:
                    # Windows file names ignore case: "Castle" would replace "castle.json". Ask first.
                    clash = [f[:-5] for f in os.listdir(PROJECTS) if f.endswith(".json") and f[:-5].lower() == name.lower()]
                    # Replacing another level's file needs overwrite=1; the level's own file (from=) does not.
                    own = q.get("from", [""])[0].lower() == name.lower()
                    if clash and not own and q.get("overwrite", [""])[0] != "1":
                        return self.send_json({"error": "case-clash" if clash[0] != name else "exists",
                                               "message": "a level named %s already exists" % clash[0]}, 409)
                    # This file name now holds another level (e.g. another tab renamed this one away and saved a new
                    # level under the name): ask before replacing it.
                    target = os.path.join(PROJECTS, (clash[0] if clash else name) + ".json")
                    if clash and q.get("overwrite", [""])[0] != "1":
                        try:
                            tid = json.load(open(target)).get("id")
                        except (OSError, ValueError):
                            tid = None
                        if tid and tid not in (data.get("id"), q.get("from_id", [""])[0]):
                            return self.send_json({"error": "exists", "message": "a level named %s already exists" % clash[0]}, 409)
                    # One id per file: another level file (not this one, not the file it is renamed from) with the
                    # same id means a copy or a second tab: the editor gives this level a new id and saves again.
                    if data.get("id"):
                        keep = {name.lower(), q.get("from", [""])[0].lower()}
                        for f in os.listdir(PROJECTS):
                            if f.endswith(".json") and f[:-5].lower() not in keep:
                                try:
                                    other = json.load(open(os.path.join(PROJECTS, f)))
                                except (OSError, ValueError):
                                    continue
                                # (a copy made in Explorer keeps the original's inner name: it gets its own id when it
                                # is opened, so it never takes the id away from the level it copies)
                                # (two files the player called one level, D3, may share the id too)
                                if other.get("id") == data["id"] and other.get("name") == f[:-5] and \
                                        not _same_level(data, name, other, f[:-5]):
                                    return self.send_json({"error": "id_taken", "message": "id used by " + f[:-5]}, 409)
                    tmp = os.path.join(PROJECTS, "%s.%s.json.tmp" % (name, uuid.uuid4().hex[:8]))
                    with open(tmp, "w") as f:
                        json.dump(data, f)
                    # (retried: on Windows a file another request or a virus scanner is reading can't be replaced
                    # for a moment: "Access is denied")
                    if clash and clash[0] != name:   # replace the old file, then give it the new spelling
                        chapterpack.retry(os.replace, tmp, os.path.join(PROJECTS, clash[0] + ".json"))
                        chapterpack.retry(os.rename, os.path.join(PROJECTS, clash[0] + ".json"), os.path.join(PROJECTS, name + ".json"))
                    else:
                        chapterpack.retry(os.replace, tmp, os.path.join(PROJECTS, name + ".json"))
                    # A rename: the level now lives under its new name (same id), so its old file goes.
                    old = q.get("from", [""])[0]
                    if old and old.lower() != name.lower() and NAME_RE.match(old):
                        old_path = os.path.join(PROJECTS, old + ".json")
                        try:
                            old_id = json.load(open(old_path)).get("id")
                            # this level's own old file: its id is the one the level was opened with (a copy got a
                            # new id since), or the level's id, or none (saved before ids)
                            same = bool(data.get("id")) and (old_id in (data.get("id"), q.get("from_id", [""])[0]) if old_id else True)
                        except (OSError, ValueError):
                            same = False
                        if same:   # another level saved under the old name meanwhile stays
                            os.remove(old_path)
                return self.send_json({"ok": True, "item_slots": data.get("item_slots") or {}})
            if url.path == "/api/tileset/import":
                req = json.loads(self.body())
                st = req.get("scale_to")
                if st is not None and not (len(st) == 2 and all(1 <= int(v) <= 8192 for v in st)):
                    return self.send_json({"error": "scale_to must be two sizes of 1..8192 pixels"}, 400)
                with IMPORT_LOCK:   # the exists check and the import are one step
                    if not req.get("overwrite") and os.path.exists(tilesets.path(req["name"], "tileset.json")):
                        return self.send_json({"error": "exists", "message": "a tileset named %s already exists" % req["name"]}, 409)
                    meta = tilesets.import_image(req["name"], decode_data_url(req["image"]), st,
                                                 req.get("physics", "empty"), req.get("kind", "both"))
                return self.send_json({"ok": True, "tileset": meta})
            if url.path.startswith("/api/romtiles/"):
                try:
                    return self.romtiles_post(url, json.loads(self.body() or b"{}"))
                except ValueError as e:
                    return self.send_json({"error": str(e)}, 400)
            if url.path == "/api/tileset/import_rom":
                req = json.loads(self.body())
                name = str(req.get("name", ""))
                if not tilesets.NAME_RE.match(name):
                    return self.send_json({"error": "tileset names use letters, digits, - and _"}, 400)
                with IMPORT_LOCK:
                    if not req.get("overwrite") and os.path.exists(tilesets.path(name, "tileset.json")):
                        return self.send_json({"error": "exists", "message": "a tileset named %s already exists" % name}, 409)
                    try:
                        meta = tilesets.import_rom(name, req.get("recipe"), req.get("physics", "empty"), req.get("kind", "both"))
                    except ValueError as e:
                        return self.send_json({"error": str(e)}, 400)
                return self.send_json({"ok": True, "tileset": meta})
            if url.path == "/api/tileset/rebuild":
                req = json.loads(self.body())
                name = str(req.get("name", ""))
                if not tilesets.NAME_RE.match(name):
                    return self.send_json({"error": "bad tileset name"}, 400)
                with IMPORT_LOCK:
                    try:
                        meta = tilesets.rebuild_rom(name)
                    except (ValueError, OSError) as e:
                        return self.send_json({"error": str(e)}, 400)
                return self.send_json({"ok": True, "tileset": meta})
            if url.path == "/api/tileset/layout":
                req = json.loads(self.body())
                lay = req.get("layout")
                if lay is not None and not isinstance(lay, dict):
                    return self.send_json({"error": "layout must be {cols, slots} or null"}, 400)
                if req.get("library"):
                    key, layer = str(req["library"]), str(req.get("layer", ""))
                    out = tilesets.save_library_layout(key, layer, lay, library_tile_count(key, layer))
                else:
                    out = tilesets.save_layout(str(req.get("name", "")), lay)
                return self.send_json({"ok": True, "layout": out})
            if url.path == "/api/tileset/physics":
                req = json.loads(self.body())
                if req.get("library"):
                    return self.send_json({"ok": True, "physics": tilesets.save_library_physics(req["library"], req)})
                return self.send_json({"ok": True, "tileset": tilesets.save_physics(req["name"], req["collision"])})
            if url.path == "/api/asset":
                req = json.loads(self.body())
                name = os.path.basename(req["name"])
                if not re.match(r"^[A-Za-z0-9_\- .]{1,64}\.(png|jpg|jpeg)\Z", name, re.I):
                    return self.send_json({"error": "asset names: letters, digits, - _ . and a .png/.jpg extension"}, 400)
                os.makedirs(os.path.join(PROJECTS, "assets"), exist_ok=True)
                data = decode_data_url(req["image"])
                stem, ext = os.path.splitext(name)
                n = 1
                # Never replace a different picture of the same name: other levels may use it.
                while os.path.exists(os.path.join(PROJECTS, "assets", name)) and                         open(os.path.join(PROJECTS, "assets", name), "rb").read() != data:
                    n += 1
                    name = "%s_%d%s" % (stem[:60], n, ext)
                open(os.path.join(PROJECTS, "assets", name), "wb").write(data)
                return self.send_json({"ok": True, "name": name})
            if url.path == "/api/music/import":
                req = json.loads(self.body())
                try:
                    if req.get("preset") == "xma":   # (the game's own format, as the Music tab makes it: XACT or
                        # xma2encode; much smaller than PCM, so long tracks fit the game's sound memory)
                        from hodlib import xmatracks
                        num = lambda k: None if req.get(k) in (None, "") else float(req[k])  # noqa: E731
                        try:
                            info = xmatracks.encode(decode_any_url(req["data"]), str(req["filename"]),
                                                    str(req.get("title") or ""), req.get("cue") or None,
                                                    loop=bool(req.get("loop", True)), loop_start=num("loop_start"),
                                                    loop_end=num("loop_end"), overwrite=bool(req.get("overwrite")),
                                                    soundfont=str(req.get("soundfont") or "") or None,
                                                    volume_db=num("volume_db") or 0)
                        except xmatracks.XmaError as e:
                            return self.send_json({"error": str(e)}, 400)
                    else:
                        info = music.import_upload(decode_any_url(req["data"]), req["filename"], req.get("title", ""),
                                                   req.get("cue") or None, req.get("preset", "standard"),
                                                   bool(req.get("loop", True)), req.get("loop_start"), req.get("loop_end"),
                                                   float(req.get("volume_db") or 0), req.get("soundfont") or None,
                                                   bool(req.get("overwrite")))
                except FileExistsError as e:
                    return self.send_json({"error": "exists", "message": "a track named %s already exists" % e}, 409)
                return self.send_json({"ok": True, "track": info})
            if url.path == "/api/music/remove":
                music.remove(json.loads(self.body())["cue"])
                return self.send_json({"ok": True})
            if url.path == "/api/prefab":
                req = json.loads(self.body())
                name = req["name"].strip()
                if not PREFAB_RE.match(name):
                    return self.send_json({"error": "prefab names: letters, digits, space, - and _"}, 400)
                b = req["brush"]
                if not (1 <= int(b["w"]) <= 512 and 1 <= int(b["h"]) <= 512):
                    return self.send_json({"error": "bad prefab size"}, 400)
                os.makedirs(PREFABS, exist_ok=True)
                if not req.get("overwrite") and os.path.exists(os.path.join(PREFABS, name + ".json")):
                    return self.send_json({"error": "exists"}, 409)
                thumb = decode_data_url(req["thumb"]) if req.get("thumb") else None   # decode before writing anything
                if thumb:
                    open(os.path.join(PREFABS, name + ".png"), "wb").write(thumb)
                json.dump({"name": name, "brush": b, "objects": int(req.get("objects", 0)), "level": str(req.get("level") or "")[:80]},
                          open(os.path.join(PREFABS, name + ".json"), "w"))
                return self.send_json({"ok": True})
            if url.path == "/api/tileprefab":
                req = json.loads(self.body())
                return self.send_json({"ok": True, "prefab": tile_prefabs.save(ROOT, LIB, req["key"], req["prefab"])})
            if url.path == "/api/tileprefab/remove":
                req = json.loads(self.body())
                tile_prefabs.remove(ROOT, req["key"], req["id"])
                return self.send_json({"ok": True})
            if url.path == "/api/prefab/remove":
                name = json.loads(self.body())["name"]
                if not PREFAB_RE.match(name):
                    return self.send_json({"error": "bad prefab name"}, 400)
                for ext in (".json", ".png"):
                    p = os.path.join(PREFABS, name + ext)
                    if os.path.exists(p):
                        os.remove(p)
                return self.send_json({"ok": True})
            if url.path == "/api/share/export":
                name = json.loads(self.body())["name"]
                left_out = []   # (M4e: game-art builds whose rebuild record fails its check)
                path = sharepack.export(name, notes=left_out)
                try:   # (cloned enemies whose modules were built with older AI rules: said, never refused)
                    from hodlib import enemylib
                    with open(os.path.join(sharepack.PROJECTS, name + ".json"), encoding="utf-8") as f:
                        notes = enemylib.old_engine_notes(json.load(f))
                except (OSError, ValueError):
                    notes = []
                notes = left_out + notes
                return self.send_json({"ok": True, "url": "/exports/" + urllib.parse.quote(os.path.basename(path)),
                                       "bytes": os.path.getsize(path), "warnings": notes})
            if url.path == "/api/share/import":
                req = json.loads(self.body())
                head, _, b64 = req["data"].partition(",")
                if not head.startswith("data:") or ";base64" not in head:
                    return self.send_json({"error": "expected a base64 data URL"}, 400)
                data = base64.b64decode(b64)
                try:   # (a .hodchapter: the editor's copy of the level it carries; its package/ files are not used)
                    res = sharepack.import_any(data, allow_native=bool(req.get("allow_native")))
                except sharepack.NativeCodeQuestion as q:   # (the page asks, then sends the pack again)
                    return self.send_json({"ok": True, "needs_native": q.modules})
                return self.send_json({"ok": True, "result": res})
            if url.path == "/api/minimap":
                req = json.loads(self.body())
                w, h = int(req["width"]), int(req["height"])
                if not (1 <= w <= 512 and 1 <= h <= 512):
                    return self.send_json({"error": "bad size"}, 400)
                hit = roomids.project_hit(req, w * h) if (req.get("hit32") or req.get("hit")) else None
                if hit is None or hit.size != w * h:
                    return self.send_json({"error": "collision layer size mismatch"}, 400)
                img, marker, boxes, grid = build_package.minimap_image(hit, w, h, int(req.get("boss_room") or 0),
                                                                           build_package.more_boss_rooms(req.get("boss_rooms_more")))
                buf = io.BytesIO()
                img.save(buf, "PNG")
                return self.send_json({"png": "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode(),
                                       "marker": marker, "rooms": {str(k): v for k, v in boxes.items()}, "grid": grid})
            if url.path == "/api/soundfont/download":
                soundfonts.start_download(json.loads(self.body())["id"])
                return self.send_json({"ok": True})
            if url.path == "/api/soundfont/remove":
                soundfonts.remove(json.loads(self.body())["file"])
                return self.send_json({"ok": True})
            if url.path == "/api/soundfont/preview":
                return self.send_json({"ok": True, "url": render_preview(json.loads(self.body()))})
            if url.path in ("/api/export", "/api/play"):   # (a build that deletes unlisted packages must list Play's copy)
                try:
                    gamepaths.check_listable(library.PATHS.get("exe"))
                except ValueError as e:
                    self.body()   # (the level is read first: answering before it is can reach the page as a reset connection)
                    return self.send_json({"error": str(e)}, 400)
            if url.path == "/api/export":   # Play / Test here: the copy in the editor's own chapter and package
                project = json.loads(self.body())
                if project.get("id") != chapterpack.EDITOR_TEST_ID:
                    return self.send_json({"error": "levels are installed through the mod loader (Install)"}, 400)
                test_folder = "HoDEditor_%02d" % chapterpack.EDITOR_PACKAGE
                with mod_loader().LOCK:   # (the loader may be taking packages out meanwhile)
                    for n, folder in library.package_drive_folders().items():   # (installed before 31 and 32 were kept)
                        if n == chapterpack.EDITOR_PACKAGE and os.path.basename(folder) != test_folder:
                            raise ValueError("package %d is kept for Play, but %s uses it: take it out in the mod loader"
                                             % (n, os.path.basename(folder)))
                    for c in library.loader_chapters():
                        if c["chapter"] == chapterpack.EDITOR_CHAPTER:
                            raise ValueError("chapter %d is kept for Play, but %s is installed there: move it in the mod loader"
                                             % (c["chapter"], c["title"]))
                    for folder in build_package._editor_folders():   # (a level the editor installed there long ago)
                        other = build_package._installed_project(folder)
                        if other.get("id") != chapterpack.EDITOR_TEST_ID and int(other.get("chapter") or 0) == chapterpack.EDITOR_CHAPTER:
                            raise ValueError("chapter %d is kept for Play, but %s is installed there: take it out in the mod loader"
                                             % (chapterpack.EDITOR_CHAPTER, os.path.basename(folder)))
                    why = game_mod_need_problem(project)   # (a game mod's enemies or items: that mod on, first)
                    if why:
                        return self.send_json({"error": "Play can't start this level: " + why}, 400)
                    # The level's imported tracks another package already has stay out of the copy (a bank name can
                    # be in the game once): only when that is the same import, else Play would play the old one.
                    have, elsewhere = build_package.installed_cues(skip_folder=test_folder), []
                    in_packs = {t["cue"].lower() for t in musicpack.installed_tracks(library.CONTENT)}   # (stay in their pack)
                    for cue, _, xsb, xwb in music.package_tracks([c for c in (project.get("bgm"), project.get("bgm_boss"))
                                                                  if c and c.lower() not in in_packs]):
                        where = have.get(cue.lower())
                        if where and not build_package.same_banks(where, cue, xsb, xwb):
                            raise ValueError("the music %s is also installed in %s, as another version than the one in your "
                                             "music library (a bank name can be in the game once): Install that level again, "
                                             "or take it out in the mod loader, then Play"
                                             % (cue, os.path.basename(os.path.dirname(os.path.dirname(where)))))
                        if where:
                            elsewhere.append(cue)
                    n = play_package(project)
                    mod_loader().note_editor_change("Play put a level in the game")   # (a waiting Start drops)
                    project.update(package=n, chapter=chapterpack.EDITOR_CHAPTER, stage="stage%02d_99" % n,
                                   music_elsewhere=elsewhere)
                    # (still under the lock: the loader must not take out the music's package or the copy meanwhile)
                    res = build_package.build(project)
                    if "collision-shapes" in (res.get("needs_hodmods") or []):   # (half and quarter blocks: the HoD
                        # proxy runs them on the game builds it knows only)
                        why = collision_build_problem(gamepaths.game_exe(library.PATHS.get("exe")))
                        if why:
                            res["blocking"] = list(res.get("blocking") or []) + [
                                "its half and quarter blocks (Extended collision) can't run in this game (%s)" % why]
                    if res.get("blocking"):   # (its cloned enemies can't run here: the stage would stop the game)
                        left = ""
                        try:   # (and that copy goes: picked from the game's own menu it would stop the game)
                            build_package.remove_editor_folder(res["path"])
                            try:   # (its modules leave the game folder too; a chapter's they stood in for is back)
                                from hodlib import enemyproxy
                                enemyproxy.sync(library.PATHS.get("exe"), library.CONTENT)
                            except OSError:
                                pass
                        except (OSError, ValueError):
                            left = (" (the copy could not be taken out: close the game, then remove %s or press Play "
                                    "again)" % os.path.basename(res["path"]))
                        return self.send_json({"error": "Play can't start this level: " + "; ".join(res["blocking"]) + left}, 400)
                    return self.send_json({"ok": True, "result": res})
            if url.path == "/api/custom_enemy/art":   # the colours a base's sprite uses (for the colour editor)
                base = json.loads(self.body()).get("base", "")
                return self.send_json(customenemies.art_info(base, customenemies.package_folders(library.CONTENT)))
            if url.path == "/api/custom_enemy/sprite":   # a base's sprite drawn with the level's colours for it
                q2 = json.loads(self.body())
                return self.send_json(custom_sprite(q2.get("base", ""), q2.get("art") or {}))
            if url.path == "/api/install":   # Install: through the mod loader, which picks chapter and package
                res = install_level(json.loads(self.body()))
                mod_loader().note_editor_change("a level was installed")   # (a Start waiting in the Mod Loader drops)
                return self.send_json({"ok": True, "result": res})
            if url.path == "/api/chapter/export":   # a .hodchapter for the mod loader (nothing is installed)
                project = json.loads(self.body())
                notes = []
                path = export_chapter(project, EXPORTS, notes)
                # (cloned enemies whose modules were built with older AI rules: said, never refused; Install says it
                # through the enemy modules' problems instead)
                from hodlib import enemylib
                notes.extend(n for n in enemylib.old_engine_notes(project) if n not in notes)
                return self.send_json({"ok": True, "url": "/chapters/" + urllib.parse.quote(os.path.basename(path)),
                                       "bytes": os.path.getsize(path), "warnings": notes,
                                       "needs_hodmods": chapterpack.read_manifest(path).get("needs_hodmods") or []})
            if url.path == "/api/game/stop":
                stop_play_run()
                for gx in gamepaths.play_exes(library.PATHS):   # (by full path: another install's game stays open)
                    procs.kill_exe(gx, wait=5.0)   # (until its files are let go: Play renames its package next)
                return self.send_json({"ok": True})
            if url.path == "/api/play":
                stage = q.get("stage", [""])[0]
                if not build_package.STAGE_RE.match(stage):
                    return self.send_json({"error": "bad stage"}, 400)
                character = q.get("character", [""])[0]
                difficulty = q.get("difficulty", ["normal"])[0]
                if (character and not (character.isdigit() and int(character) < 11)) or difficulty not in ("normal", "hard"):
                    return self.send_json({"error": "bad character or difficulty"}, 400)
                # play_chapter starts the game, follows its menus and writes stage, difficulty and character into
                # the lobby, so the stage starts by itself. Keys go to the game window (not --pad, whose scripted
                # controller would replace the player's controller and keyboard for the whole session).
                args = apprun.command("play", "--stage", stage, "--difficulty", difficulty,
                                      "--exe", gamepaths.game_exe(library.PATHS.get("exe")) or "")
                if character:
                    args += ["--character", character]
                coll_own = q.get("collision", [""])[0] == "1" or play_copy_needs(stage, "collision-shapes")   # (the level has half or quarter blocks)
                try:
                    coll_installed = any("collision-shapes" in (m.get("needs_hodmods") if isinstance(m.get("needs_hodmods"), list) else [])
                                         for m in chapterpack.installed_mods(library.CONTENT).values() if isinstance(m, dict))
                except (OSError, ValueError, TypeError, AttributeError):   # (a damaged mod folder: never a reason not to play)
                    coll_installed = False
                if coll_own or coll_installed:
                    args += ["--collision-shapes"]
                if library.PATHS["layout"] != "dev":   # (the checkout runs its own run-game.ps1)
                    cmd = gamepaths.launch_command(library.PATHS, keys=True)   # (Play presses menu keys)
                    if not cmd:
                        return self.send_json({"error": "the game's harmonyrecomp.exe was not found: put the editor next to it"}, 400)
                    args += ["--launch", json.dumps(cmd)]
                warnings, sync_err = [], ""
                try:
                    gamepaths.keep_listed(library.PATHS.get("exe"), library.CONTENT)   # (Play's copy survives the start)
                except OSError as e:
                    from hodlib import enemyproxy
                    if isinstance(e, enemyproxy.SyncError):   # (the list is written; the enemy modules are not)
                        sync_err = str(e).split("; enemies made from base-game enemies")[0]   # (its note: said below)
                        m = re.match(r"stage(\d\d)_99\Z", stage)
                        folder = library.package_drive_folders().get(int(m.group(1))) if m else None
                        if not m or (folder and build_package.recipe_enemies_cloned(folder)):
                            return self.send_json({"error": str(e)}, 400)   # (its own cloned enemies need them)
                        warnings.append("Enemy modules: %s (this level starts anyway, but other levels' cloned "
                                        "enemies may not run)" % e)
                    else:
                        return self.send_json({"error": "%s could not be updated (%s): this HarmonyRecomp build would "
                                                        "delete Play's copy as the game starts"
                                                        % (gamepaths.dlc_list_path(library.PATHS.get("exe")), e)}, 400)
                # Custom enemies made from base-game enemies exist only through the HoD proxy (its stage hook adds their
                # names): without it their stage would run without them, untested; so Play refuses (the user's choice)
                from hodlib import enemyproxy
                m = re.match(r"stage(\d\d)_99\Z", stage)
                folder = library.package_drive_folders().get(int(m.group(1))) if m else None
                own = os.path.basename(folder) if folder else None
                if own and any(d == own for d, _, _ in enemyproxy.base_clones(library.CONTENT)) \
                        and not enemyproxy.base_clones_ready(gamepaths.game_exe(library.PATHS.get("exe"))):
                    gx = gamepaths.game_exe(library.PATHS.get("exe"))
                    why = sync_err or ("this game is not a HarmonyRecomp build the proxy works with"
                                       if not enemyproxy.runtime_of(gx or "")[1]
                                       else "it could not be put there" if not enemyproxy.proxy_current(gx)
                                       else "its list does not name this game version yet: open the Mod Loader once")
                    return self.send_json({"error": "Play can't start this level: its custom enemies made from base-game "
                                                    "enemies need the HoD proxy (dxgi.dll) next to the game, set up for "
                                                    "this game version, and it is not (%s)" % why}, 400)
                # Plain copies of official DLC enemies share the official module: the HoD proxy (dlc-module-reuse) keeps
                # a stock one beside the copy from crashing the game (B-em-dlc-stock-beside-variant); without this tools'
                # proxy next to a HarmonyRecomp game, Play refuses as above
                gx = gamepaths.game_exe(library.PATHS.get("exe"))
                if own and enemyproxy.runtime_of(gx or "")[1] and not enemyproxy.proxy_current(gx) \
                        and any(d == own for d, _, _ in enemyproxy.dlc_plain_copies(library.CONTENT)):
                    return self.send_json({"error": "Play can't start this level: its plain copies of official DLC enemies "
                                                    "need the HoD proxy (dxgi.dll) next to the game, and it is not (%s)"
                                                    % (sync_err or "it could not be put there")}, 400)
                # Extended collision runs in the HoD proxy: without this tools' proxy next to the game, a level with
                # half or quarter blocks is not started (as above), and installed chapters with them are named
                if "--collision-shapes" in args:
                    gx = gamepaths.game_exe(library.PATHS.get("exe"))
                    keep, made, why = None, False, ""
                    build_why = collision_build_problem(gx)   # (a game build the proxy does not run it on)
                    try:
                        if build_why:   # (nothing is written or placed for a build that can't run it)
                            raise OSError(build_why)
                        hm = os.path.join(os.path.dirname(gx), enemyproxy.FOLDER)
                        os.makedirs(hm, exist_ok=True)
                        keep = os.path.join(hm, "collision-shapes.keep")
                        if not os.path.exists(keep):
                            with open(keep, "w") as f:
                                f.write("A level with half or quarter blocks was played: the HoD proxy stays next to the game.\n")
                            made = True
                        enemyproxy.sync(gx, library.CONTENT)
                    except (OSError, TypeError) as e:
                        why = str(e)
                    if build_why or not (gx and enemyproxy.proxy_current(gx)):
                        try:
                            if made and keep and os.path.exists(keep):
                                os.remove(keep)
                        except OSError:
                            pass
                        why = build_why or why or ("this game is not a HarmonyRecomp build the proxy works with"
                                                   if not enemyproxy.runtime_of(gx or "")[1]
                                                   else "it could not be put there: if the game is running, close it and press Play again")
                        if coll_own:
                            try:   # (Play's copy goes too, as when its build can't run the blocks: picked from the
                                # game's own menu, its blocks would act as other codes)
                                if folder:
                                    build_package.remove_editor_folder(folder)
                                    enemyproxy.sync(library.PATHS.get("exe"), library.CONTENT)
                            except (OSError, ValueError):
                                pass
                            return self.send_json({"error": "Play can't start this level: its half and quarter blocks "
                                                            "(Extended collision) need the HoD proxy (dxgi.dll) next to the "
                                                            "game, on a game build it runs them on (%s)" % why}, 400)
                        args.remove("--collision-shapes")
                        warnings.append("Installed chapters with half or quarter blocks: the HoD proxy can't run them in "
                                        "this game (%s), so their blocks act as other codes" % why)
                # (the game mods the level's custom collision shapes and hidden mirrors come from: on for this run)
                also_on, shape_notes = play_shape_mods(stage)
                warnings.extend(shape_notes)
                os.makedirs(os.path.join(ROOT, "work"), exist_ok=True)
                with PLAY_LOCK:   # (one run: a second Play stops the first, two scripts would press keys into one game)
                    stop_play_run()
                    try:   # (the save as it is now: put back once the game closes, so Play never changes it for good)
                        save_rec, save_notes = play_save_begin()
                    except (ValueError, OSError) as e:
                        return self.send_json({"error": "Play can't back up the save before it starts the game: %s" % e}, 400)
                    warnings.extend(save_notes)
                    # (put back once this Play's game has closed; the watcher first waits for PLAY_LOCK, so it sees the
                    # play_chapter.py this Play starts, or none when Play stops before: then the save is put back at once)
                    threading.Thread(target=play_save_end, args=(save_rec["id"],), daemon=True).start()
                    try:   # (the game mods that are on, as the Mod Loader's Start puts them in)
                        mod_start = play_mod_start(also_on)
                    except ValueError as e:
                        return self.send_json({"error": "Play can't start the game with the game mods that are on: %s" % e}, 400)
                    if mod_start and mod_start[1].get("also_failed"):   # (the level's mods could not go in: started without)
                        warnings[:] = [w for w in warnings if not w.startswith("Switched on for this Play only")]
                        warnings.append("The game mods this level's collision shapes or hidden mirrors need could not be "
                                        "switched on for this Play (%s): it starts without them" % mod_start[1]["also_failed"])
                    if mod_start:
                        with open(PLAY_START_ENV, "w", encoding="utf-8") as f:
                            json.dump(mod_start[1]["env"], f)
                        args += ["--start-env", PLAY_START_ENV]
                        warnings.extend("%s is off for this start (this tools' HoD proxy can't run it here)"
                                        % chapterpack.NEEDABLE_HODMODS.get(f, f) for f in mod_start[1]["off"])
                    from hodlib import stagetime
                    try:
                        tl = stagetime.project_seconds(play_copy_project(stage))
                    except ValueError:
                        tl = 0
                    if tl and not (mod_start and any(
                            m["id"] == stagetime.MOD_ID for m in mod_start[1]["act"])):   # (Play starts anyway: 30:00)
                        warnings.append("This level's custom time limit needs the game mod Enhanced Level Editor "
                                        "Features on in the Mod Loader: this Play runs with the game's own 30:00")
                    copy = play_copy_project(stage)   # (Play's built copy: its needs and shape table)
                    act = {m["id"] for m in mod_start[1]["act"]} if mod_start else set()
                    elef = build_package.COLLISION_SHAPES_MOD
                    if copy and build_package.hidden_warps(copy) and elef not in act and not (
                            mod_start and build_package.HIDDEN_WARP_FEATURE in mod_start[1]["off"]):   # (Play starts anyway; off: said above)
                        warnings.append("This level's hidden warp mirrors need the game mod %s on in the Mod Loader "
                                        "(and this tools' HoD proxy): this Play draws them" % chapterpack.NEEDABLE_HODMODS.get(elef, elef))
                    # (custom collision shapes of other game mods: their kinds go in only with the mod in; one that
                    # could not be switched on for this run, e.g. it doesn't fit this game, is said)
                    known = shape_mods() if copy and copy.get("collision_shapes") else {}
                    for u in sorted({r["mod"] for r in build_package.shape_table(copy or {})} - {build_package.ELEF_UUID}):
                        m = known.get(u) or {}
                        if m.get("id") not in act:
                            warnings.append("This level's custom collision shapes from the game mod %s could not go in "
                                            "for this Play (see the Mod Loader for why): they act as other codes" % (m.get("title") or u))
                    with open(PLAY_LOG, "w") as log:   # the child keeps its own handle
                        PLAY_RUN.update(proc=subprocess.Popen(args, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT), stopped=False)
                    if mod_start:   # (the loader follows the game: what its mods put in while it runs)
                        mod_loader().HODMODS.after_start(mod_start[0], mod_start[1]["act"], procs.find_pid)
                return self.send_json({"ok": True, "warnings": warnings})
            if url.path == "/api/play/status":   # how the last Play run went (the editor asks until it ends)
                proc = PLAY_RUN.get("proc")
                try:
                    lines = [l for l in open(PLAY_LOG, errors="replace").read().splitlines() if l.strip()]
                except OSError:
                    lines = []
                notes = []
                if q.get("notes", [""])[0] == "1":   # (the page's start: an earlier Play's save put back, said once)
                    notes, PLAY_SAVE_NOTES[:] = list(PLAY_SAVE_NOTES), []
                return self.send_json({"running": bool(proc and proc.poll() is None), "stopped": PLAY_RUN.get("stopped", False),
                                       "code": proc.poll() if proc else None, "last": lines[-1] if lines else "",
                                       "save_notes": notes})
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            return self.send_json({"error": "%s: %s" % (type(e).__name__, e)}, 500)
        self.send_error(404)


class Server(http.server.ThreadingHTTPServer):
    allow_reuse_address = False   # (on Windows that would let a second editor share the port)
    request_queue_size = 64       # (socketserver's 5 is small for a page that starts many requests at once)

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()
    if not os.path.exists(os.path.join(LIB, "index.json")):
        raise SystemExit("library missing: start the editor with its launcher (it builds the library), or run tools/extract_library.py")
    try:
        srv = Server(("127.0.0.1", a.port), Handler)
    except OSError:
        raise SystemExit("The editor is already running (or port %d is taken): open http://localhost:%d/" % (a.port, a.port))
    for name in add_example_levels():
        print("Example level added to your levels:", name[:-5], flush=True)
    if os.path.isdir(PROJECTS):   # (this editor is the only one running now: the port is its own)
        for old, new in music.personalize_examples(PROJECTS).items():
            print("Example music %s is now %s, a name of this installation's own" % (old, new), flush=True)
    print("HoD map editor on http://localhost:%d/" % a.port, flush=True)
    # (a Play's save left unrestored by an editor that closed mid-Play: put back once the game is closed)
    threading.Thread(target=play_save_recover_at_start, daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:   # (Ctrl+C: stop quietly)
        print("Editor stopped.")
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
