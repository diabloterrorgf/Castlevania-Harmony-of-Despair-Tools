"""Share packs: one .hodlevel.zip holding a level project and everything only this machine has.

  manifest.json                      {"format": "hodlevel", "version": 1, "project": <name>, "uuid": <the level's>,
                                      "made_with": {"tool": "HoD Level Editor", "version": ..., "level_format": 2}}
                                     (version 2 or 3 with custom enemies: version.SHARE_PACK_VERSION's notes)
  project.json                       the editor project
  tilesets/<name>/tiles.png|.json    custom tilesets the level paints with ("custom:<name>")
  assets/<file>                      its far-background picture
  music/<CUE>.xsb|.xwb|.json|.wav    imported music it uses (projects/music)

Library stages and DLC are not included: the receiver needs the same game content. Importing never
overwrites: clashing project, tileset and picture names get a numeric suffix and the project is updated to
match; a music cue that exists with different content is left out (the level falls back to game music).
"""
import hashlib
import io
import json
import math
import os
import re
import uuid
import zipfile

from . import identity, library, music, tilesets, version, ziputil
from . import safejson  # (JSON from outside: depth-checked)

PROJECTS = os.path.join(library.ROOT, "projects")
ASSETS = os.path.join(PROJECTS, "assets")
MUSIC = os.path.join(PROJECTS, "music")
EXPORTS = os.path.join(library.ROOT, "work", "exports")
MAX_PACK = 200 << 20   # (the editor takes requests up to ~210 MB of data: a level's longest track ~190 MB)
NAME_RE = re.compile(r"^[A-Za-z0-9_\-() ]{1,64}\Z")   # (as the editor's: Windows names copies "X - Copy (2)")
ASSET_RE = re.compile(r"^(?!(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]) *(?:\.|\Z))[A-Za-z0-9_\- .]{1,64}\.(png|jpg|jpeg)\Z",
                      re.I)   # (Windows' reserved device names, any extension, refused: M4d)
CUE_RE = re.compile(r"^BGM_[A-Z0-9_]{1,27}\Z")


def _rom_tileset(z, t, meta_n, taken, writes, skipped):
    """A ROM tileset from a share pack (its recipe, no picture): drawn from this PC's own ROM, or kept see-through with
    a note when this PC has no such ROM yet (Rebuild in the editor draws it later). Returns the name it gets, or None."""
    from . import romtiles
    from PIL import Image
    try:
        m = tilesets.clean_meta(safejson.loads(z.read(meta_n)), t)
    except ValueError:
        skipped.append("tileset %s (damaged)" % t)
        return None
    if not m.get("rom"):
        skipped.append("tileset " + t)
        return None
    try:   # (the same recipe and physics here already: reuse it)
        here = tilesets.load_meta(t)
        if here.get("rom") == m["rom"] and here["collision"] == m["collision"]:
            return t
    except (OSError, ValueError):
        pass
    try:
        pic = romtiles.render(m["rom"])
        atlas, n, _ = tilesets.slice_image(Image.fromarray(pic, "RGBA"))
        if n != m["tiles"]:
            raise romtiles.RomTilesError("it cuts into %d tiles, the level's has %d" % (n, m["tiles"]))
        placeholder = False
    except romtiles.RomTilesError as e:
        atlas, placeholder = tilesets.placeholder_atlas(m["tiles"]), True
        skipped.append("tileset %s's tiles (%s; the level opens with them see-through)" % (t, e))
    buf = io.BytesIO()
    atlas.save(buf, "PNG")
    new = _free(t, lambda n: os.path.exists(tilesets.path(n, "tileset.json")) or n in taken, 48)
    taken.add(new)
    m["name"] = new
    writes += [(tilesets.path(new, "tiles.png"), buf.getvalue()), (tilesets.path(new, "tileset.json"), json.dumps(m).encode())]
    if placeholder:
        writes.append((tilesets.path(new, tilesets.ROM_PLACEHOLDER), b""))
    return new


def _new_enemy_kinds(project):
    """Whether the level has custom enemies 0.0.4-ALPHA would change on save: a clone, one from the enemy library, or
    one made from a base-game enemy (its base has no DLL_ name). As the editor's ceNewKinds (editor.js)."""
    enemies = project.get("custom_enemies") if isinstance(project, dict) else None
    return any(isinstance(c, dict) and (c.get("clone") or c.get("library") or
                                        (isinstance(c.get("base"), str) and not c["base"].startswith("DLL_")))
               for c in (enemies if isinstance(enemies, list) else []))


def _newer_enemy_kinds(project):
    """Whether the level has custom enemies 0.1.1-ALPHA's editor would strip on save (version.LEVEL_FORMAT 6): one made
    from a base-game enemy with an AI or colours of its own, one with a gravity of its own, or one made from scratch.
    As the editor's ceNewerKinds (editor.js)."""
    enemies = project.get("custom_enemies") if isinstance(project, dict) else None

    def newer(c):
        base = c.get("base")
        if base == "own" or ("gravity" in c and c["gravity"] not in (None, 1)):
            return True
        own = lambda v: isinstance(v, dict) or bool(v)   # (as JavaScript's truthiness: an empty {} counts)
        return isinstance(base, str) and not base.startswith("DLL_") and (own(c.get("ai")) or own(c.get("art")))
    return any(isinstance(c, dict) and newer(c) for c in (enemies if isinstance(enemies, list) else []))


def _own_enemies(project):
    """Whether the level has a custom enemy made from scratch (base "own"): 0.2.0-ALPHA's editor (format 6) drops it on
    load, so such a level is format 7 and its pack version 5. As the editor's ceOwnUsed (editor.js)."""
    enemies = project.get("custom_enemies") if isinstance(project, dict) else None
    return any(isinstance(c, dict) and c.get("base") == "own" for c in (enemies if isinstance(enemies, list) else []))


def _ext_collision(project):
    """Whether a saved level has half or quarter blocks (Extended collision: cell codes 0x11-0x16 in its hit layer)."""
    try:
        import numpy as np
        from . import roomids
        hit = roomids.project_hit(project, int(project["width"]) * int(project["height"]))
        return bool(np.isin(hit & 0xFF, (0x11, 0x12, 0x13, 0x14, 0x15, 0x16)).any())
    except (TypeError, ValueError, AttributeError, KeyError):
        return False


def _shape_table(project):
    """Whether a saved level carries a shape table (custom collision shapes of any game mod, codes per room: format 9;
    a level whose shapes are only Extended collision's six at their default codes keeps no table)."""
    from . import chapterpack
    return bool(chapterpack.clean_shape_table(project.get("collision_shapes") if isinstance(project, dict) else None))


def _room_wide(project):
    """Whether a saved level has a room number above 255 (its collision layer is "hit32", hodlib/roomids.py)."""
    return bool(isinstance(project, dict) and project.get("hit32"))


def _rom_used(project):
    """Whether a level paints with tiles from a ROM or has a ROM far background (romtiles.py)."""
    if not isinstance(project, dict):
        return False
    if project.get("far_rom"):
        return True
    for key in project.get("tilesets") or []:
        if isinstance(key, str) and key.startswith("custom:") and tilesets.NAME_RE.match(key[7:]):
            try:
                if tilesets.load_meta(key[7:]).get("rom"):
                    return True
            except (OSError, ValueError):
                pass
    return False


def _level_format(project):
    """The format a saved level says it has (levels from before formats were written are 1), raised to 5 for a level
    with custom enemies of the newer kinds (version.LEVEL_FORMAT) saved before that number was written for them."""
    f = project.get("format") if isinstance(project, dict) else None
    f = f if isinstance(f, int) and not isinstance(f, bool) and f > 0 else 1
    from . import ownwalls, enemypaths
    if _room_wide(project):   # (a room number above 255, "hit32": format 12)
        return max(f, 12)
    if _rom_used(project):   # (ROM tiles or a ROM far background: format 11)
        return max(f, 11)
    if enemypaths.project_data(project):   # (patrol paths: format 10)
        return max(f, 10)
    if _shape_table(project):   # (a shape table: format 9)
        return max(f, 9)
    if _ext_collision(project):   # (half and quarter blocks: format 8)
        return max(f, 8)
    if ownwalls.used(project) or _own_enemies(project):   # (own wall pictures or an own enemy: format 7)
        return max(f, 7)
    return max(f, 6) if _newer_enemy_kinds(project) else max(f, 5) if _new_enemy_kinds(project) else f


def pack_version_of(project):
    """The share pack version for this level (version.SHARE_PACK_VERSION's notes): 3 with custom enemies of the newer
    kinds, 2 with plain variants only, else 1; 4 with the kinds 0.1.1-ALPHA would strip; 5 with own wall pictures."""
    from . import ownwalls, enemypaths
    if _room_wide(project):   # (a room number above 255: older editors would read the cells as 16 bits)
        return 10
    if _rom_used(project):   # (ROM tiles: older editors would skip the recipe-only tilesets)
        return 9
    if enemypaths.project_data(project):   # (patrol paths: older editors would drop them)
        return 8
    if _shape_table(project):   # (a shape table: older editors would read its codes as other shapes or codes)
        return 7
    if _ext_collision(project):   # (half and quarter blocks: older editors would install them without the game mod)
        return 6
    if ownwalls.used(project) or _own_enemies(project):
        return 5
    if _newer_enemy_kinds(project):
        return 4
    if _new_enemy_kinds(project):
        return 3
    return 2 if project.get("custom_enemies") else 1


def _module_name(c):
    """The game name whose built modules a level's custom enemy brings: a clone's, or (M4 step 5) one made from
    scratch's ("" for the others)."""
    for k in ("clone", "own"):
        if isinstance(c, dict) and isinstance(c.get(k), dict) and (k == "clone" or c.get("base") == "own"):
            return str(c[k].get("name", ""))
    return ""


def _own_store_files(name, label=None, notes=None):
    """[(relative path, full path)] of an enemy made from scratch's build that a share pack carries: its store as
    ownkind.shared_files gives it (never a game-art build's sprites or drawn portrait: each player's game draws them).
    A game-art build whose rebuild record or pictures fail ownkind.check_rebuild is left out (M4e), with a note in
    `notes` (a list)."""
    from . import customenemies
    try:
        from .scratch import ownkind
    except ImportError:
        return []
    st = os.path.join(customenemies.module_store(), name, "own")
    try:
        info = ownkind.read_store(st)
    except (OSError, ValueError, TypeError, AttributeError, RecursionError, customenemies.CustomEnemyError):
        return []
    if ownkind.game_art_of(info) or ownkind.rom_of(info):   # (2026-12-05: a ROM block's rebuild record too)
        try:
            ownkind.check_rebuild(st, info, label or name)
        except customenemies.CustomEnemyError as ex:
            if notes is not None:
                notes.append("%s's build was left out of the pack (%s)" % (label or name, ex))
            return []
    return [(rel, os.path.join(st, *rel.split("/"))) for rel in ownkind.shared_files(st, info)]


def _clone_holds(name, store):
    """(M4d) What holds the game name `name` as a cloned enemy here ("the cloned enemy X in your library", "a cloned
    enemy's modules for P"), or None: a clone in the enemy library with that name (any case: Windows folders ignore it),
    or host libraries in the module store under it that no from-scratch build made (no XEX record)."""
    from . import customenemies
    from .scratch import ownkind
    try:
        from . import enemylib
        for f in sorted(os.listdir(enemylib.LIB)) if os.path.isdir(enemylib.LIB) else []:
            if not f.endswith(".json") or not enemylib.ID_RE.match(f[:-5]):
                continue
            try:
                e = enemylib.load(f[:-5])
            except (enemylib.EnemyLibError, OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
                continue
            if e.get("kind") == "clone" and str((e.get("clone") or {}).get("name", "")).lower() == name.lower():
                return "the cloned enemy %s in your library" % " ".join(str(e.get("name") or name).split())[:40]
    except ImportError:
        pass
    base = os.path.join(store or customenemies.module_store(), name)
    for prof in sorted(os.listdir(base)) if os.path.isdir(base) else []:   # (any layout: an old clone's too)
        d = os.path.join(base, prof)
        if prof == "own" or not os.path.exists(os.path.join(d, "harmonyrecomp_%s.dll" % name)):
            continue
        ok, xs = ownkind._module_xex_sha(ownkind.module_json(d, name, prof))
        if xs is None:
            return "a cloned enemy's modules for %s" % prof
    return None


def _module_names(name, d):
    """The host libraries in an enemy's module folder d: its own, and (M5) its shot module's when built there."""
    out = [name]
    if name.startswith("DLL_"):
        sn = "dllshot" + name[4:]
        if os.path.exists(os.path.join(d, "harmonyrecomp_%s.dll" % sn)):
            out.append(sn)
    return out


def _import_own(z, names, c, store, writes, skipped, renamed, native, pack_clones=()):
    """A share pack's build of an enemy made from scratch (enemymods/<name>/own/ and its host libraries), checked
    (ownkind.check_pack_store) and queued in `writes`; a build already here is never replaced. pack_clones: the game
    names (lower case) of the pack's own cloned enemies (M4e: an own build under one of them is skipped)."""
    from . import customenemies
    try:
        from .scratch import ownkind
    except ImportError:
        return
    name = str(c["own"].get("name", ""))
    label = " ".join(str(c.get("name") or name).split())[:40] or name
    if not customenemies.CLONE_NAME_RE.match(name):
        return
    try:
        ib = int(str(c["own"].get("image_base", "")), 16)
    except ValueError:
        return
    pre = "enemymods/%s/own/" % name
    files = {n[len(pre):]: n for n in names if n.startswith(pre) and not n.endswith("/")}
    if not files:
        if not customenemies.module_profiles(name):
            skipped.append("%s's build (the pack brings none: its author must build it and share again)" % label)
        return
    try:
        blobs = {rel: z.read(n) for rel, n in files.items()}
        info, xex_sha = ownkind.check_pack_store(blobs, name, ib)
        for rel, b in blobs.items():
            if rel.startswith("source/") and not _image_ok(b):
                raise ValueError("a picture is not usable")
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError, zipfile.BadZipFile) as ex:
        skipped.append("%s's build (damaged or not this enemy's: %s)" % (label, ex))
        return
    if name.lower() in pack_clones:   # (M4e: a crafted pack with a clone and an own enemy under one game name)
        skipped.append("%s's build and modules (its game name %s is also a cloned enemy's in this pack: rename one of "
                       "them, then share and import again)" % (label, name))
        return
    if "portrait.dds" in blobs:   # (M4e: the bestiary picture must be one the tools make, before it is installed)
        from .scratch import records
        if not records.portrait_dds_ok(blobs["portrait.dds"]):
            del blobs["portrait.dds"]
            info.pop("portrait", None)
            info.pop("portrait_sha256", None)
            blobs["own.json"] = json.dumps(info, indent=1).encode()
            skipped.append("%s's bestiary picture (not a %dx%d picture of the kind the tools make: it has none)"
                           % ((label,) + records.PORTRAIT_SIZE))
    held = _clone_holds(name, store)   # (M4d: never an own store beside a clone's modules under the same game name)
    if held:
        skipped.append("%s's build and modules (its game name %s is %s's here: rename one of them, then share and "
                       "import again)" % (label, name, held))
        return
    st = os.path.join(store, name, "own")
    if os.path.isdir(st):
        try:
            mine = ownkind.read_store(st).get("sha256", {}).get(name + ".xex")
        except (OSError, ValueError, customenemies.CustomEnemyError):
            mine = None
        if mine != xex_sha:
            skipped.append("%s's build (another build of it is here already: kept that one)" % label)
            return
    else:
        writes.extend((os.path.join(st, *rel.split("/")), b) for rel, b in blobs.items())
        native.append("%s (made from scratch)" % name)
        renamed.append("brought the build of %s, made from scratch (its XEX: native code that runs in the game: keep "
                       "levels like this to people you trust)" % label)
        game = ownkind.game_art_of(info)
        if game:
            from .scratch.ownstart import base_title, needs_text
            renamed.append("%s uses %s's pictures from the game: installing the level draws them from your game files "
                           "(it needs %s installed)" % (label, base_title(game["base"]), needs_text(game["base"])))
        rom = ownkind.rom_of(info)
        if rom:   # (2026-12-05: drawn from the player's own ROM; never in a pack)
            renamed.append("%s uses %s from your %s: installing the level needs your copy (choose it in the Mod "
                           "Loader)" % (label, "pictures and sounds" if rom.get("art") else "sounds", rom["label"]))
    from .enemyclone import LAYOUT
    shot = ownkind.shot_of(info)   # (M5: its shot module's host libraries, from this build's shot XEX)
    mods = [(name, ib, xex_sha)] + ([(shot["name"], shot["image_base"], info["sha256"].get(shot["xex"]))] if shot else [])
    for (mname, mib, msha), prof in [(m, p) for m in mods for p in ("dojutsu", "wrexxial")]:
        dll_n, json_n = "enemymods/%s/%s/harmonyrecomp_%s.dll" % (name, prof, mname), "enemymods/%s/%s/%s.%s.json" % (name, prof, mname, prof)
        if dll_n not in names or json_n not in names:
            continue
        try:
            mi = safejson.loads(z.read(json_n))
            ok = (isinstance(mi, dict) and mi.get("name") == mname and mi.get("profile") == prof
                  and int(str(mi.get("image_base", "")), 16) == mib and mi.get("xex_sha256") == msha and mi.get("layout") == LAYOUT)
        except (ValueError, TypeError, RecursionError):
            ok = False
        if not ok:
            skipped.append("enemy module %s for %s (it does not match its build)" % (name, prof))
            continue
        pair = [(os.path.join(store, name, prof, os.path.basename(p)), z.read(p)) for p in (dll_n, json_n)]
        have = [(p, b) for p, b in pair if os.path.exists(p)]
        if any(_digest(open(p, "rb").read()) != _digest(b) for p, b in have):
            skipped.append("enemy module %s for %s (another build of it is here already)" % (name, prof))
            continue
        if len(have) == len(pair):
            continue
        writes.extend((p, b) for p, b in pair if not os.path.exists(p))
        native.append("%s for %s" % (name, prof))
        renamed.append("brought the enemy module %s for %s (native code that runs in the game: keep levels like "
                       "this to people you trust)" % (name, prof))


def _check_modules_shareable(project):
    """Refuse (ValueError) before anything is written when a cloned enemy's built module the pack would carry holds
    this machine's user folder or user name (built before the tools mapped paths away)."""
    from . import customenemies, enemymodule
    for c in project.get("custom_enemies") or []:   # (one enemy at a time: the message names it; Install says it too)
        name = _module_name(c)
        if not customenemies.clone_letters_ok(name):
            continue
        files = [os.path.join(d, f) for prof, d in customenemies.module_profiles(name, shared=True).items()
                 for n in _module_names(name, d) for f in ("harmonyrecomp_%s.dll" % n, "%s.%s.json" % (n, prof))]
        try:
            enemymodule.check_shareable(files)
        except enemymodule.PrivatePathError as e:
            raise ValueError("%s: its %s" % (" ".join(str(c.get("name") or name).split())[:40] or name, e))


def level_uuid(project):
    """The level's uuid as its project holds it (canonical), or "" when it has none or a damaged one."""
    v = project.get("uuid") if isinstance(project, dict) else None
    return identity.parse(v) if identity.is_uuid(v) else ""


def level_identity(project, fallback):
    """Give a project read from a pack its identity (design UUID_IDENTITY_DESIGN 9.2): its own uuid, else `fallback`
    (the pack's: so two players who import one pack agree); forked_from kept only when it is a {"uuid", "name"}
    reference; each custom enemy's uuid v5(level uuid, "enemy/<local id>"), as the editor writes it."""
    project["uuid"] = level_uuid(project) or identity.parse(fallback)
    project.pop("same_level_as", None)   # (the sender's file names: the D3 answers are this PC's own)
    try:
        u, n = identity.read_ref(project.get("forked_from"))
        project["forked_from"] = {"uuid": u, "name": n[:80]}
    except identity.IdentityError:
        project.pop("forked_from", None)
    ces = project.get("custom_enemies")
    for c in ces if isinstance(ces, list) else []:
        if isinstance(c, dict) and isinstance(c.get("id"), str) and re.match(r"^[A-Za-z0-9]{1,12}\Z", c["id"]):
            # (identity.migrate_level_enemy's value, worked out without its legacy switch: a level enemy's uuid always
            # comes from its level's, it is no name id, so it stays after identity.LEGACY_NAMES goes off)
            c["uuid"] = identity._v5(project["uuid"], ["enemy", c["id"]], "custom enemy")
    return project


def export(name, out=None, notes=None):
    """Write work/exports/<name>.hodlevel.zip (or `out`); returns its path. notes (a list): gets what was left out."""
    if not NAME_RE.match(name):
        raise ValueError("bad project name")
    project = json.load(open(os.path.join(PROJECTS, name + ".json")))
    _check_modules_shareable(project)
    if isinstance(project.get("format"), int) and not isinstance(project["format"], bool) and project["format"] < _level_format(project):
        project["format"] = _level_format(project)   # (saved before format 5 was written for its enemies: older editors warn)
    os.makedirs(EXPORTS, exist_ok=True)
    out = out or os.path.join(EXPORTS, name + ".hodlevel.zip")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        # (the level's uuid repeated: what it is on every PC; a level saved before uuids has none, and an importer
        # then derives one from its project.json, the same for everyone)
        z.writestr("manifest.json", json.dumps({"format": "hodlevel", "version": pack_version_of(project), "project": name,
                                                **({"uuid": level_uuid(project)} if level_uuid(project) else {}),
                                                "made_with": version.made_with(version.EDITOR, level_format=_level_format(project))}))
        z.writestr("project.json", json.dumps(project))
        for key in project.get("tilesets", []):
            if key.startswith("custom:"):
                t = key[7:]
                try:   # (made from a ROM: only its recipe goes; the receiver's own ROM draws the tiles, romtiles.py)
                    rom = tilesets.load_meta(t).get("rom")
                except (OSError, ValueError):
                    rom = None
                for f in ("tileset.json",) if rom else ("tiles.png", "tileset.json"):
                    p = tilesets.path(t, f)
                    if os.path.exists(p):
                        z.write(p, "tilesets/%s/%s" % (t, f))
        far = os.path.basename(project.get("far_image") or "")
        if far and os.path.exists(os.path.join(ASSETS, far)):
            z.write(os.path.join(ASSETS, far), "assets/" + far)
        pics = {os.path.basename(str(c.get("portrait") or "")) for c in project.get("custom_enemies") or [] if isinstance(c, dict)}
        for a in [c.get("art") for c in project.get("custom_enemies") or [] if isinstance(c, dict)] + list((project.get("enemy_art") or {}).values()):
            if isinstance(a, dict) and isinstance(a.get("pages"), dict):   # (repainted sprite pages, from the Enemy Maker)
                pics |= {os.path.basename(str(p)) for p in a["pages"].values()}
        from . import ownwalls
        pics |= ownwalls.asset_names(project)   # (the level's own wall pictures)
        for pic in pics:
            if pic and pic != far and ASSET_RE.match(pic) and os.path.exists(os.path.join(ASSETS, pic)):   # (bestiary pictures, pages)
                z.write(os.path.join(ASSETS, pic), "assets/" + pic)
        from . import enemysounds   # custom enemies' own sounds (WAV files in the assets folder)
        for snd in {os.path.basename(str(s.get("file") or "")) for c in project.get("custom_enemies") or [] if isinstance(c, dict)
                    for s in (c.get("sounds") if isinstance(c.get("sounds"), list) else []) if isinstance(s, dict)}:
            if enemysounds.FILE_RE.match(snd) and os.path.exists(os.path.join(ASSETS, snd)):
                z.write(os.path.join(ASSETS, snd), "sounds/" + snd)
        from . import customenemies   # cloned enemies' built modules (native code: the importer is told)
        for c in project.get("custom_enemies") or []:
            name = _module_name(c)
            if not customenemies.clone_letters_ok(name):
                continue
            if c.get("base") == "own":   # (made from scratch: its build, never its game pictures: _own_store_files)
                for rel, full in _own_store_files(name, " ".join(str(c.get("name") or name).split())[:40], notes):
                    z.write(full, "enemymods/%s/own/%s" % (name, rel))
            for prof, d in customenemies.module_profiles(name, shared=True).items():
                for n in _module_names(name, d):   # (M5: an own enemy's shot module beside its own)
                    for f in ("harmonyrecomp_%s.dll" % n, "%s.%s.json" % (n, prof)):
                        z.write(os.path.join(d, f), "enemymods/%s/%s/%s" % (name, prof, f))
        for cue in {project.get("bgm"), project.get("bgm_boss")}:
            if cue and CUE_RE.match(cue):
                for ext in (".xsb", ".xwb", ".json", ".mp3"):   # (.mp3: an XMA track's preview; a PCM track's .wav is made again on import)
                    p = os.path.join(MUSIC, cue + ext)
                    if os.path.exists(p):
                        z.write(p, "music/" + cue + ext)
    return out


def _free(name, exists, limit=64):
    if not exists(name):
        return name
    for n in range(2, 1000):
        cand = "%s_%d" % (name[:limit - 4], n)
        if not exists(cand):
            return cand
    raise ValueError("no free name for %s" % name)


OBJ_NAME_RE = re.compile(r"^(\+{0,8}[A-Za-z0-9_.\-]{1,40}|@[A-Za-z0-9]{1,12})\Z")   # (@id: a custom enemy)
HEX_RE = re.compile(r"^[0-9a-fA-F]*\Z")


def _check_level(project):
    """A pack is someone else's file: its level must have the shapes the editor writes (numbers where numbers go, hex
    parameters, plain object names), or nothing is imported."""
    def num(v):
        return isinstance(v, int) and not isinstance(v, bool)

    def bad(what):
        raise ValueError("the pack's level is damaged (%s)" % what)

    for k in ("width", "height"):
        if not num(project.get(k)) or not 1 <= project[k] <= 4096:
            bad(k)
    for k in ("name", "title", "bgm", "bgm_boss", "far", "far_image"):
        if project.get(k) is not None and not isinstance(project[k], str):
            bad(k)
    for mode in ("normal", "hard", "survival", "survival_hard"):   # (survivalarena.PLACEMENT_MODES)
        m = project.get(mode)
        if m is None:
            continue
        if not isinstance(m, dict):
            bad(mode)
        for kind, fields in (("enemies", ("x", "y", "flags")), ("spawners", ("x1", "y1", "x2", "y2")),
                             ("gimmicks", ("x", "y", "flags"))):
            for o in m.get(kind) or []:
                if not isinstance(o, dict) or not isinstance(o.get("name"), str) or not OBJ_NAME_RE.match(o["name"]) \
                        or any(f in o and not num(o[f]) for f in fields) \
                        or any(f in o and not (isinstance(o[f], str) and HEX_RE.match(o[f])) for f in ("params", "mid", "tail")):
                    bad(kind)
        for pp in m.get("players") or []:
            if not (isinstance(pp, list) and len(pp) >= 2 and num(pp[0]) and num(pp[1])):
                bad("players")


def _collision(name):
    try:
        with open(tilesets.path(name, "tileset.json"), encoding="utf-8") as f:
            return json.load(f).get("collision")
    except (OSError, ValueError, AttributeError):
        return None


def _digest(b):
    return hashlib.sha256(b).hexdigest()


MAX_IMAGE_PIXELS = 8192 * 8192


def _indexed_png(blob):
    """A repainted page picture: an indexed (or grey) PNG, as hodlib/spritepages reads them."""
    try:
        from PIL import Image
        with Image.open(io.BytesIO(blob)) as im:
            return im.format == "PNG" and im.mode in ("P", "L")
    except Exception:  # noqa: BLE001
        return False


def _image_ok(blob):
    """A real PNG/JPEG of sane size (pictures in packs are opened before anything is written)."""
    try:
        from PIL import Image
        with Image.open(io.BytesIO(blob)) as im:
            if im.width * im.height > MAX_IMAGE_PIXELS:
                return False
            im.verify()
        return True
    except Exception:  # noqa: BLE001 - any decoding problem means "not a usable picture"
        return False


def _fin(v):
    """A finite float (JSON allows Infinity and NaN, which the editor's page can't read back)."""
    x = float(v)
    if not math.isfinite(x):
        raise ValueError("not a finite number")
    return x


def _track_meta(raw, cue):
    """Rebuild a music track's JSON from validated fields only."""
    t = safejson.loads(raw)
    if not isinstance(t, dict):
        raise ValueError("not a track file")
    presets = ("max", "hq", "standard", "long", "xlong", "xma")
    return {"cue": cue, "title": str(t.get("title", cue))[:60], "file": str(t.get("file", ""))[:80],
            "preset": t.get("preset") if t.get("preset") in presets else "standard",
            "rate": int(_fin(t.get("rate", 0))), "channels": int(_fin(t.get("channels", 0))), "seconds": _fin(t.get("seconds", 0)),
            "loop": bool(t.get("loop")), "loop_start_s": _fin(t.get("loop_start_s") or 0),
            "loop_end_s": _fin(t.get("loop_end_s") or 0), "bytes": int(_fin(t.get("bytes", 0))), "fits": bool(t.get("fits")),
            "source": str(t.get("source", ""))[:20], "soundfont": str(t.get("soundfont") or "")[:64],
            "codec": "XMA" if t.get("codec") == "XMA" else "PCM", "preview": "mp3" if t.get("preview") == "mp3" else "wav",
            "warning": str(t.get("warning", ""))[:400]}


class NativeCodeQuestion(ValueError):
    """The pack brings enemy modules (native code): the person importing must agree first (import_pack again with
    allow_native=True). .modules: ["name for profile"]."""

    def __init__(self, modules):
        super().__init__("this level brings enemy modules (native code): confirm the import")
        self.modules = modules


CHAPTER_EDITOR_PART = "editor/level.hodlevel.zip"   # inside a .hodchapter: the level as the editor opens it
CHAPTER_NOTE = ("from a .hodchapter: only the editor's copy of the level inside it was used; the built game files in "
                "its package/ folder were not (Install and Play build them again from the level)")


def chapter_level(data):
    """The share pack inside a .hodchapter (its CHAPTER_EDITOR_PART), or None when `data` is not a .hodchapter (a
    share pack, or not a zip: import_pack says what is wrong). Only that part is read: the chapter's package/ files
    (the built game files) and its manifest are never used for the import. Raises ValueError for a chapter without
    an editor copy, or one too large or damaged."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if not any(n.startswith("package/") for n in z.namelist()):   # (share packs have no package/)
                return None
            if CHAPTER_EDITOR_PART not in z.namelist():
                raise ValueError("this .hodchapter has no editor copy of the level (it was exported before chapter "
                                 "packages carried one): ask for a new export")
            if z.getinfo(CHAPTER_EDITOR_PART).file_size > MAX_PACK:
                raise ValueError("the level inside this .hodchapter is too large")
            try:
                return z.read(CHAPTER_EDITOR_PART)
            except Exception:  # noqa: BLE001  (CRC, zlib, unsupported compression)
                raise ValueError("this .hodchapter is damaged")
    except zipfile.BadZipFile:
        return None


def import_any(data, allow_native=False):
    """Share import of a share pack or of a .hodchapter's level (chapter_level). As import_pack; the result's
    "notes" list says when the level came from a .hodchapter (its game files are not used)."""
    inner = chapter_level(data)
    fallback, legacy = None, False
    if inner is not None:   # (a .hodchapter: its manifest's uuid is the level's; one without: from its pack hash)
        fallback, legacy = _chapter_uuid(data)
    res = import_pack(data if inner is None else inner, allow_native=allow_native, fallback_uuid=fallback,
                      fallback_legacy=legacy)
    res["notes"] = [] if inner is None else [CHAPTER_NOTE]
    return res


def _chapter_uuid(data):
    """(the level uuid a .hodchapter (bytes) names in its manifest, False), else (v5(NS_HOD,
    "hodchapter/<pack_sha256>"), True: a pack made before uuids, legacy)."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            m = safejson.loads(z.read("manifest.json"))
        if isinstance(m, dict) and identity.is_uuid(m.get("uuid")):
            return identity.parse(m["uuid"]), False
    except Exception:  # noqa: BLE001  (a damaged manifest: the pack hash still names it)
        pass
    from modloader import modlist   # (the pack hash every PC computes alike)
    return identity.migrate_hodchapter(modlist.pack_hash(data)), True


def import_pack(data, allow_native=False, fallback_uuid=None, fallback_legacy=False):
    """Unpack a share pack; returns {"project": new name, "renamed": [...], "skipped": [...]}. Raises
    NativeCodeQuestion before writing anything when it would bring enemy modules and allow_native is false.

    Everything is read and checked first; files are written only once the whole pack is known to be good.
    """
    if len(data) > MAX_PACK:
        raise ValueError("pack too large (200 MB max)")
    try:   # (z.read() never inflates past an entry's declared size: ziputil)
        z = ziputil.BoundedZip(io.BytesIO(data), budget=4 * MAX_PACK)
    except zipfile.BadZipFile:
        raise ValueError("not a zip file")
    names = set(z.namelist())
    if "manifest.json" not in names or "project.json" not in names:
        raise ValueError("not a level share pack")
    if sum(i.file_size for i in z.infolist()) > 4 * MAX_PACK:
        raise ValueError("pack expands too large")
    man = safejson.loads(z.read("manifest.json"))
    if not isinstance(man, dict) or man.get("format") != "hodlevel":
        raise ValueError("not a level share pack")
    try:
        pack_version = int(man.get("version") or 0)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("damaged level share pack (version)")
    if pack_version > version.SHARE_PACK_VERSION:   # (2: custom enemies, 3: clones and the like; older editors refuse it)
        made = version.describe(version.read_made_with(man.get("made_with")))
        raise ValueError("made with a newer version of the tools%s: update them to open it" % (" (%s)" % made if made else ""))
    project = safejson.loads(z.read("project.json"))
    if not isinstance(project, dict) or not isinstance(project.get("tilesets", []), list):
        raise ValueError("the pack's level is damaged")
    _check_level(project)
    renamed, skipped, writes = [], [], []          # writes: (path, bytes) done at the end
    previews = []   # (music tracks whose preview is made here once their banks are written)
    # custom tilesets: same name + same content -> reuse; else a free name
    key_map, taken = {}, set()
    for key in dict.fromkeys(k for k in project.get("tilesets", []) if isinstance(k, str)):   # (each named once)
        if not key.startswith("custom:"):
            continue
        t = key[7:]
        png_n, meta_n = "tilesets/%s/tiles.png" % t, "tilesets/%s/tileset.json" % t
        if tilesets.NAME_RE.match(t) and meta_n in names and png_n not in names:   # (a ROM tileset: its recipe only)
            got = _rom_tileset(z, t, meta_n, taken, writes, skipped)
            if got and got != t:
                key_map[key] = "custom:" + got
                renamed.append("tileset %s → %s" % (t, got))
            continue
        if not tilesets.NAME_RE.match(t) or png_n not in names or meta_n not in names:
            skipped.append("tileset " + t)
            continue
        png = z.read(png_n)
        if not _image_ok(png):
            skipped.append("tileset %s (not a usable picture)" % t)
            continue
        try:   # (rebuilt from checked fields only, like the music's: nothing else of someone's file is kept)
            m = tilesets.clean_meta(safejson.loads(z.read(meta_n)), t)
        except ValueError:
            skipped.append("tileset %s (damaged)" % t)
            continue
        here = tilesets.path(t, "tiles.png")
        if os.path.exists(here) and _digest(open(here, "rb").read()) == _digest(png) and _collision(t) == m["collision"]:
            continue   # (the same picture with other tile physics comes in under a new name)
        new = _free(t, lambda n: os.path.exists(tilesets.path(n, "tiles.png")) or n in taken, 48)
        taken.add(new)
        m["name"] = new
        writes += [(tilesets.path(new, "tiles.png"), png), (tilesets.path(new, "tileset.json"), json.dumps(m).encode())]
        if new != t:
            key_map[key] = "custom:" + new
            renamed.append("tileset %s → %s" % (t, new))
    project["tilesets"] = [key_map.get(k, k) for k in project.get("tilesets", [])]
    # far picture
    far = os.path.basename(str(project.get("far_image") or ""))
    if far:
        blob = z.read("assets/" + far) if ASSET_RE.match(far) and "assets/" + far in names else None
        if blob is None or not _image_ok(blob):
            project["far_image"] = ""
            skipped.append("picture " + far)
        else:
            here = os.path.join(ASSETS, far)
            if not (os.path.exists(here) and _digest(open(here, "rb").read()) == _digest(blob)):
                stem, ext = os.path.splitext(far)
                new = _free(stem, lambda n: os.path.exists(os.path.join(ASSETS, n + ext)), 58) + ext
                writes.append((os.path.join(ASSETS, new), blob))
                if new != far:
                    renamed.append("picture %s → %s" % (far, new))
                far = new
            project["far_image"] = "projects/assets/" + far
    # custom enemies' bestiary pictures (like the far picture)
    pics = {}
    for c in project.get("custom_enemies") or []:
        if not isinstance(c, dict) or not c.get("portrait"):
            continue
        pic = os.path.basename(str(c["portrait"]))
        if pic not in pics:
            blob = z.read("assets/" + pic) if ASSET_RE.match(pic) and "assets/" + pic in names else None
            if blob is None or not _image_ok(blob):
                pics[pic] = None
                skipped.append("picture " + pic)
            else:
                here = os.path.join(ASSETS, pic)
                new = pic
                if not (os.path.exists(here) and _digest(open(here, "rb").read()) == _digest(blob)):
                    stem, ext = os.path.splitext(pic)
                    new = _free(stem, lambda n: os.path.exists(os.path.join(ASSETS, n + ext)) or any(w[0] == os.path.join(ASSETS, n + ext) for w in writes), 58) + ext
                    writes.append((os.path.join(ASSETS, new), blob))
                    if new != pic:
                        renamed.append("picture %s → %s" % (pic, new))
                pics[pic] = new
        if pics[pic]:
            c["portrait"] = pics[pic]
        else:
            c.pop("portrait", None)
    # custom enemies' own sounds (WAV files, sounds/ in the pack): like the pictures; one that is missing or not a usable
    # WAV is left out (a script naming it is refused when the level is built)
    from . import enemysounds
    from .enemylib import _sound_problem
    snds = {}
    for c in project.get("custom_enemies") or []:
        if not isinstance(c, dict) or not isinstance(c.get("sounds"), list):
            continue
        kept = []
        for s in c["sounds"]:
            if isinstance(s, dict) and s.get("rom") is not None:   # (from the player's ROM: no file, decoded on install)
                kept.append({"name": s.get("name"), "rom": s["rom"]})
                continue
            f = os.path.basename(str(s.get("file") or "")) if isinstance(s, dict) else ""
            if f not in snds:
                blob = z.read("sounds/" + f) if enemysounds.FILE_RE.match(f) and "sounds/" + f in names else None
                if blob is None or _sound_problem(blob):
                    snds[f] = None
                    skipped.append("sound " + f)
                else:
                    here, new = os.path.join(ASSETS, f), f
                    if not (os.path.exists(here) and _digest(open(here, "rb").read()) == _digest(blob)):
                        stem = f[:-4]
                        new = _free(stem, lambda n: os.path.exists(os.path.join(ASSETS, n + ".wav")) or any(w[0] == os.path.join(ASSETS, n + ".wav") for w in writes), 56) + ".wav"
                        writes.append((os.path.join(ASSETS, new), blob))
                        if new != f:
                            renamed.append("sound %s → %s" % (f, new))
                    snds[f] = new
            if snds[f]:
                kept.append({"name": s["name"], "file": snds[f]})
        if kept:
            c["sounds"] = kept
        else:
            c.pop("sounds", None)
    # repainted sprite pages (Enemy Maker), on clones and on the level's sprite folders: like the pictures above
    page_ok = {}

    def page_pic(pic):
        pic = os.path.basename(str(pic))
        if pic in page_ok:
            return pics.get(pic) if page_ok[pic] else None
        if pic in pics:   # (taken already as a portrait: as a page it must be an indexed PNG too)
            blob = z.read("assets/" + pic) if "assets/" + pic in names else None
            page_ok[pic] = bool(pics[pic]) and blob is not None and _indexed_png(blob)
            if not page_ok[pic]:
                skipped.append("page " + pic)
            return pics[pic] if page_ok[pic] else None
        blob = z.read("assets/" + pic) if ASSET_RE.match(pic) and "assets/" + pic in names else None
        if blob is None or not _image_ok(blob) or not _indexed_png(blob):   # (a page is an indexed PNG)
            skipped.append("page " + pic)
            pics[pic] = None
            page_ok[pic] = False
            return None
        page_ok[pic] = True
        here, new = os.path.join(ASSETS, pic), pic
        if not (os.path.exists(here) and _digest(open(here, "rb").read()) == _digest(blob)):
            stem, ext = os.path.splitext(pic)
            new = _free(stem, lambda n: os.path.exists(os.path.join(ASSETS, n + ext)) or any(w[0] == os.path.join(ASSETS, n + ext) for w in writes), 58) + ext
            writes.append((os.path.join(ASSETS, new), blob))
            if new != pic:
                renamed.append("page %s → %s" % (pic, new))
        pics[pic] = new
        return new
    for a in [c.get("art") for c in project.get("custom_enemies") or [] if isinstance(c, dict)] + \
            list((project.get("enemy_art") or {}).values() if isinstance(project.get("enemy_art"), dict) else []):
        if isinstance(a, dict) and isinstance(a.get("pages"), dict):
            a["pages"] = {k: v for k, v in ((k, page_pic(v)) for k, v in a["pages"].items()) if v}
    # the level's own wall pictures (like the pictures above; a missing one leaves its entry empty, so the numbers of
    # the others stay: a wall using it is refused when the level is built)
    own = project.get("own_walls")
    wall_seen = {}   # (its own names: a page that failed under the same name must not empty a good wall picture)
    if isinstance(own, dict):
        clean = {}
        for kind in ("ewall", "bwall"):
            lst = own.get(kind) if isinstance(own.get(kind), list) else []
            out = []
            for e in lst[:32]:
                pic = os.path.basename(str(e.get("image") or "")) if isinstance(e, dict) else ""
                new = None
                if pic and pics.get(pic):   # (already taken as a portrait or page under this name)
                    new = pics[pic]
                elif pic and pic in wall_seen:
                    new = wall_seen[pic]
                elif pic:
                    blob = z.read("assets/" + pic) if ASSET_RE.match(pic) and "assets/" + pic in names else None
                    if blob is None or not _image_ok(blob):
                        skipped.append("wall picture " + pic)
                        wall_seen[pic] = None
                    else:
                        here, new = os.path.join(ASSETS, pic), pic
                        if not (os.path.exists(here) and _digest(open(here, "rb").read()) == _digest(blob)):
                            stem, ext = os.path.splitext(pic)
                            new = _free(stem, lambda n: os.path.exists(os.path.join(ASSETS, n + ext)) or any(w[0] == os.path.join(ASSETS, n + ext) for w in writes), 58) + ext
                            writes.append((os.path.join(ASSETS, new), blob))
                            if new != pic:
                                renamed.append("wall picture %s → %s" % (pic, new))
                        wall_seen[pic] = new
                entry = {"image": new} if new else {}
                if new and isinstance(e.get("cells"), dict):
                    entry["cells"] = e["cells"]   # (the editor's painting; the editor checks it when it opens the level)
                out.append(entry)
            clean[kind] = out
        project["own_walls"] = clean
    elif "own_walls" in project:
        project.pop("own_walls")
    # cloned enemies' modules: kept in projects/enemymods/<name>/<profile> (an identical copy may be there already;
    # a different build under the same name is not replaced)
    from . import customenemies
    store = customenemies.module_store()
    native = []
    seen_clones = set()
    for c in project.get("custom_enemies") or []:   # (each recomp's pair as one; checked against the level's clone)
        cl = c.get("clone") if isinstance(c, dict) else None
        if not isinstance(cl, dict) or not customenemies.CLONE_NAME_RE.match(str(cl.get("name", ""))):
            continue
        name = cl["name"]
        if name.lower() in seen_clones:   # (one clone used by several enemies: its module goes in once)
            continue
        seen_clones.add(name.lower())
        try:
            ib = int(str(cl.get("image_base", "")), 16)
        except ValueError:
            continue
        for prof in ("dojutsu", "wrexxial"):
            dll_n, json_n = "enemymods/%s/%s/harmonyrecomp_%s.dll" % (name, prof, name), "enemymods/%s/%s/%s.%s.json" % (name, prof, name, prof)
            if dll_n not in names or json_n not in names:
                continue
            try:
                info = safejson.loads(z.read(json_n))
                from .enemyclone import LAYOUT
                ok = isinstance(info, dict) and info.get("name") == name and info.get("profile") == prof and int(str(info.get("image_base", "")), 16) == ib                     and info.get("layout") == LAYOUT
            except (ValueError, TypeError, RecursionError):
                ok = False
            if not ok:
                skipped.append("enemy module %s for %s (it does not match the level's enemy, or is from an older version)" % (name, prof))
                continue
            pair = [(os.path.join(store, name, prof, os.path.basename(p)), z.read(p)) for p in (dll_n, json_n)]
            have = [(p, b) for p, b in pair if os.path.exists(p)]   # (never replace any part of a build that is here)
            if any(_digest(open(p, "rb").read()) != _digest(b) for p, b in have):
                skipped.append("enemy module %s for %s (another build of it is here already)" % (name, prof))
                continue
            if len(have) == len(pair):
                continue
            writes.extend((p, b) for p, b in pair if not os.path.exists(p))
            native.append("%s for %s" % (name, prof))
            renamed.append("brought the enemy module %s for %s (native code that runs in the game: keep levels like "
                           "this to people you trust)" % (name, prof))
    # enemies made from scratch (M4 step 5): their build (store) and host libraries, like clones' modules
    pack_clones = {str(c["clone"].get("name", "")).lower() for c in project.get("custom_enemies") or []
                   if isinstance(c, dict) and isinstance(c.get("clone"), dict)}   # (as the loop above takes them)
    seen_own = set()
    for c in project.get("custom_enemies") or []:
        if isinstance(c, dict) and c.get("base") == "own" and isinstance(c.get("own"), dict):
            key = str(c["own"].get("name") or "").lower()
            if key in seen_own:   # (one build used by several enemies: it goes in once)
                continue
            seen_own.add(key)
            _import_own(z, names, c, store, writes, skipped, renamed, native, pack_clones)
    # music: only the editor's own imported tracks (BGM_U_*), complete, never a game cue name
    for field in ("bgm", "bgm_boss"):
        cue = project.get(field)
        if not isinstance(cue, str) or not cue.startswith("BGM_U_") or not CUE_RE.match(cue):
            continue
        parts = {ext: "music/%s%s" % (cue, ext) for ext in (".xsb", ".xwb", ".json")}
        if not all(n in names for n in parts.values()):
            skipped.append("music %s (incomplete)" % cue)
            project[field] = "BGM_1_1" if field == "bgm" else ""
            continue
        xwb = z.read(parts[".xwb"])
        here = os.path.join(MUSIC, cue + ".xwb")
        if os.path.exists(here):
            if _digest(open(here, "rb").read()) != _digest(xwb):
                skipped.append("music %s (a different track with that name exists)" % cue)
                project[field] = "BGM_1_1" if field == "bgm" else ""
            continue
        try:
            meta = _track_meta(z.read(parts[".json"]), cue)
        except (ValueError, TypeError, OverflowError, AttributeError):
            skipped.append("music %s (damaged)" % cue)
            project[field] = "BGM_1_1" if field == "bgm" else ""
            continue
        writes += [(os.path.join(MUSIC, cue + ".xsb"), z.read(parts[".xsb"])), (here, xwb),
                   (os.path.join(MUSIC, cue + ".json"), json.dumps(meta, indent=1).encode())]
        if "music/%s.wav" % cue in names:   # (packs from before previews were made on import)
            writes.append((os.path.join(MUSIC, cue + ".wav"), z.read("music/%s.wav" % cue)))
        elif "music/%s.mp3" % cue in names:
            writes.append((os.path.join(MUSIC, cue + ".mp3"), z.read("music/%s.mp3" % cue)))
        else:
            previews.append((cue, xwb))
    for field in ("bgm", "bgm_boss"):   # (a level made before the example theme got this installation's name)
        if isinstance(project.get(field), str):
            project[field] = music.current_cue(project[field])
    # project name, and a fresh id: an imported level is a new level here
    name = str(project.get("name") or man.get("project") or "imported")
    name = re.sub(r"[^A-Za-z0-9_\- ]", "_", name)[:64] or "imported"
    new = _free(name, lambda n: os.path.exists(os.path.join(PROJECTS, n + ".json")))
    if new != name:
        renamed.append("level %s → %s" % (name, new))
    project["name"] = new
    project["id"] = uuid.uuid4().hex   # (its installs here: the level keeps its uuid, which says what it is)
    # (its uuid: its own, else the pack's, else one from the project file's hash: every importer of this pack agrees;
    # the editor asks "is this a copy?" when this PC has a level with that uuid already)
    # (a pack made before uuids, its level without one too: still imported, legacy, given its migration uuid; the
    # editor warns, user 2026-12-06 "Warn for now". fallback_legacy: a .hodchapter's, import_any)
    no_uuid = []
    if not level_uuid(project) and (fallback_legacy if fallback_uuid else not identity.is_uuid(man.get("uuid"))):
        no_uuid.append(identity.no_uuid_note('The %s of the level "%s"' % (
            ".hodchapter" if fallback_uuid else "share pack", name)))
    if not fallback_uuid:
        fallback_uuid = (identity.parse(man["uuid"]) if identity.is_uuid(man.get("uuid")) else
                         identity.migrate_hodlevel(hashlib.sha256(z.read("project.json")).hexdigest()))
    level_identity(project, fallback_uuid)
    try:   # (a number JSON allows but the editor's page can't read, Infinity or NaN, anywhere in the level)
        blob = json.dumps(project, allow_nan=False).encode()
    except ValueError:
        raise ValueError("the pack's level is damaged (a number that is not finite)")
    writes.append((os.path.join(PROJECTS, new + ".json"), blob))
    if native and not allow_native:
        raise NativeCodeQuestion(native)
    for path, blob in writes:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(blob)
    for cue, _ in previews:
        if not music.make_preview(cue):
            skipped.append("a preview of music %s (it plays in the game; it can't be listened to in the editor)" % cue)
    return {"project": new, "renamed": renamed, "skipped": skipped, "no_uuid": no_uuid}
