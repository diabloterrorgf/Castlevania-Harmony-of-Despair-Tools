"""Share packs: one .hodlevel.zip holding a level project and everything only this machine has.

  manifest.json                      {"format": "hodlevel", "version": 1, "project": <name>, "uuid": <the level's>,
                                      "stages": {"stage00_00": <gamepieces.stage_sha>, ...} (the game's stages it uses,
                                      as they are on the PC that made the pack; 1.0.0 on),
                                      "made_with": {"tool": "HoD Level Editor", "version": ..., "level_format": 2}}
                                     (version 2 or 3 with custom enemies: version.SHARE_PACK_VERSION's notes)
  project.json                       the editor project
  tilesets/<name>/tiles.png|.json    custom tilesets the level paints with ("custom:<name>")
  assets/<file>                      its far-background picture
  music/<CUE>.xsb|.xwb|.json|.wav    imported music it uses (projects/music)

Library stages and DLC are not included: the receiver needs the same game content. Rooms copied from them are named in the level, not
carried (version 19, gamepieces.py), and filled in from the receiver's own game. Importing never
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

from . import identity, library, music, musiczones, saveio, tilesets, version, ziputil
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


def _addressless_enemies(project):
    """Whether the level has an enemy with a module of its own that names no guest address (made for OpenHoD): an older
    editor drops it on load, so such a level is format 16 and its pack version 14. As the editor's ceAddressless."""
    enemies = project.get("custom_enemies") if isinstance(project, dict) else None
    return any(isinstance(m, dict) and m.get("image_base") is None
               for c in (enemies if isinstance(enemies, list) else []) if isinstance(c, dict)
               for m in (c.get("clone"), c.get("own") if c.get("base") == "own" else None))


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


def _same_enemies(project):
    """Whether an enemy of the level is the same as one of another level ("same_as", identity.same_as): an older editor would
    drop that on save, and the two would count apart again."""
    enemies = project.get("custom_enemies") if isinstance(project, dict) else None
    return any(identity.same_as(c) for c in enemies) if isinstance(enemies, list) else False


def _level_format(project):
    """The format a saved level says it has (levels from before formats were written are 1), raised to 5 for a level
    with custom enemies of the newer kinds (version.LEVEL_FORMAT) saved before that number was written for them."""
    f = project.get("format") if isinstance(project, dict) else None
    f = f if isinstance(f, int) and not isinstance(f, bool) and f > 0 else 1
    if project.get("missing_pieces") if isinstance(project, dict) else None:   # (it lacks parts of the game here, noted by name: format 23)
        return max(f, 23)
    from . import ownwalls, enemypaths, levelscript, bossrooms, scriptenemies, skeletons, things
    if things.used(project):   # (players can pick up things, or it has some, OpenHoD: format 22)
        return max(f, 22)
    from . import nextchapter
    if nextchapter.of(project):   # (it leads into another chapter, OpenHoD: format 20)
        return max(f, 20)
    if skeletons.on(project):   # (the stage goes on when every player is a skeleton, OpenHoD: format 19)
        return max(f, 19)
    if _same_enemies(project):   # (an enemy that is the same as another level's: format 18)
        return max(f, 18)
    if scriptenemies.names_of(project):   # (an enemy made from scratch as data and script: format 17)
        return max(f, 17)
    if _addressless_enemies(project):   # (an enemy made for OpenHoD, without a guest address: format 16)
        return max(f, 16)
    if bossrooms.has_rooms(project):   # (boss rooms, OpenHoD: format 15)
        return max(f, 15)
    if levelscript.has_script(project):   # (a level script, OpenHoD: format 14)
        return max(f, 14)
    if _cell_shapes(project):   # (per-cell collision shapes, OpenHoD: format 13)
        return max(f, 13)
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


def _cell_shapes(project):
    """Whether the level has per-cell collision shapes (collision_shape_cells, OpenHoD: more than 16 shapes in a room)."""
    v = project.get("collision_shape_cells") if isinstance(project, dict) else None
    return isinstance(v, list) and any(isinstance(r, list) and len(r) == 3 for r in v)


def pack_version_of(project):
    """The share pack version for this level (version.SHARE_PACK_VERSION's notes): 3 with custom enemies of the newer
    kinds, 2 with plain variants only, else 1; 4 with the kinds 0.1.1-ALPHA would strip; 5 with own wall pictures."""
    from . import ownwalls, enemypaths, gamepieces, levelscript, bossrooms, scriptenemies, skeletons, things
    if things.used(project):   # (players can pick up things, or it has some: older editors would drop that)
        return 20
    if gamepieces.has_pieces(project) or ownwalls.drawn(project):   # (parts of the game's stages, or a wall painted with its tiles, by
        #                               name: older editors would show holes)
        return 19
    from . import nextchapter
    if nextchapter.of(project):   # (it leads into another chapter: older editors would drop that)
        return 18
    if skeletons.on(project):   # (the stage goes on when every player is a skeleton: older editors would drop that)
        return 17
    if _same_enemies(project):   # (an enemy that is the same as another level's: older editors would count it apart)
        return 16
    if scriptenemies.names_of(project):   # (an enemy made from scratch as data and script: older editors would drop its description)
        return 15
    if _addressless_enemies(project):   # (an enemy without a guest address: older editors would drop it)
        return 14
    if bossrooms.has_rooms(project):   # (boss rooms: older editors would drop them)
        return 13
    if levelscript.has_script(project):   # (a level script: older editors would drop it)
        return 12
    if _cell_shapes(project):   # (per-cell collision shapes: older editors would misread those cells)
        return 11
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


def level_uuid(project):
    """The level's uuid as its project holds it (canonical), or "" when it has none or a damaged one."""
    v = project.get("uuid") if isinstance(project, dict) else None
    return identity.parse(v) if identity.is_uuid(v) else ""


def level_identity(project, fallback):
    """Give a project read from a pack its identity (design UUID_IDENTITY_DESIGN 9.2): its own uuid, else `fallback`
    (the pack's: so two players who import one pack agree); forked_from kept only when it is a {"uuid", "name"}
    reference; each custom enemy's uuid as the editor writes it (identity.level_enemy_uuid)."""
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
            if "same_as" in c and not identity.same_as(c):   # (damaged: an enemy of its own)
                del c["same_as"]
            c["uuid"] = identity.level_enemy_uuid(project["uuid"], c)
    return project


def export(name, out=None, private=False, notes=None):
    """Write work/exports/<name>.hodlevel.zip (or `out`); returns its path. Its enemies made from
    scratch go in as data and script (hodlib/scriptenemies.py); a level with one that can't be is refused (levelmodules.share_refusal)
    unless `private`: a pack that stays on this PC (an Install's). No pack holds code. A level file that is damaged is a
    ValueError that says so, and an export that stops leaves no half-written pack (nor takes the last good one).
    notes: a list that gets what the maker should know."""
    if not NAME_RE.match(name):
        raise ValueError("bad project name")
    part = []
    try:
        return _export(name, out, private, part, [] if notes is None else notes)
    except (json.JSONDecodeError, UnicodeDecodeError, RecursionError, TypeError, AttributeError, KeyError, IndexError) as e:
        raise ValueError("no file was written: the level %s is damaged (%s: %s)" % (name, type(e).__name__, e)) from e
    finally:
        if part and os.path.exists(part[0]):
            os.remove(part[0])


def _export(name, out, private, part, notes):
    with open(os.path.join(PROJECTS, name + ".json"), encoding="utf-8") as f:
        project = json.load(f)
    if not isinstance(project, dict):
        raise TypeError("it holds no level")
    from . import gamepieces, levelmodules, levelrefs, ownwalls, scriptenemies
    project = levelrefs.complete(gamepieces.refill(gamepieces.fill(project)))
    notes.extend(n for n in scriptenemies.let_go_missing(project) if n not in notes)
    why = "" if private else levelmodules.share_refusal(project)
    if why:
        raise ValueError(why)
    wrong = tilesets.rom_troubles(project)
    if wrong:   # (never a file with other tiles than the author painted)
        raise ValueError("no file was written: " + ". ".join(wrong))
    from . import customenemies
    placed = set() if private else customenemies.placed_ids(project)
    for c in project.get("custom_enemies") or []:   # (one made from scratch can't be drawn without each of its pictures)
        for p in scriptenemies.pictures(scriptenemies.def_of(c)) if isinstance(c, dict) and c.get("id") in placed else ():
            if not os.path.isfile(os.path.join(ASSETS, os.path.basename(p))):
                raise ValueError("no file was written: %s's picture %s is missing: add it again in the Enemy Maker's Art tab" % (c.get("name"), p))
    if isinstance(project.get("format"), int) and not isinstance(project["format"], bool) and project["format"] < _level_format(project):
        project["format"] = _level_format(project)   # (saved before format 5 was written for its enemies: older editors warn)
    lacking = gamepieces.lacking(project)
    over = gamepieces.built_over(project) if lacking else []
    if set(lacking) - set(over):
        notes.append("The level lacks parts of %s here; they are only named in the file" % gamepieces.owners(k for k in lacking if k not in over))
    if over:
        notes.append("Parts of %s are not in the file: something of yours stands in their places" % gamepieces.owners(over))
    if project.get("missing_pieces") and not lacking:
        notes.append("The level lacks parts of the game here that can't be placed any more: they are not in the file")
    sent = _named(project, notes)
    sent, undrawn = ownwalls.without_drawn(sent, ASSETS)   # (a wall painted with the game's tiles: the other editor draws it)
    try:
        shas = gamepieces.stage_shas(project)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError):   # (a damaged layer goes as it is)
        shas = {}
    if gamepieces.changed(shas):
        notes.append("%s on this PC isn't the original one: in other players' editors the level's tiles from it may look wrong, and rooms copied from it stay empty" % gamepieces.owners(gamepieces.changed(shas)))
    os.makedirs(EXPORTS, exist_ok=True)
    out = out or os.path.join(EXPORTS, name + ".hodlevel.zip")
    part.append("%s.%s.part" % (out, uuid.uuid4().hex))
    with zipfile.ZipFile(part[0], "w", zipfile.ZIP_DEFLATED) as z:
        # (the level's uuid repeated: what it is on every PC; a level saved before uuids has none, and an importer
        # then derives one from its project.json, the same for everyone)
        z.writestr("manifest.json", json.dumps({"format": "hodlevel", "version": pack_version_of(sent), "project": name,
                                                **({"stages": shas} if shas else {}),
                                                **({"uuid": level_uuid(project)} if level_uuid(project) else {}),
                                                "made_with": version.made_with(version.EDITOR, level_format=_level_format(project))}))
        z.writestr("project.json", json.dumps(sent))
        for key in sent.get("tilesets", []):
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
        pics |= {os.path.basename(p) for c in project.get("custom_enemies") or [] if scriptenemies.def_of(c)   # (what one made from
                 for p in scriptenemies.pictures(scriptenemies.def_of(c))}                                       # scratch is drawn from)
        pics |= ownwalls.asset_names(project) - (undrawn - pics)   # (the level's own wall pictures)
        for pic in pics:
            if pic and pic != far and ASSET_RE.match(pic) and os.path.exists(os.path.join(ASSETS, pic)):   # (bestiary pictures, pages)
                z.write(os.path.join(ASSETS, pic), "assets/" + pic)
        from . import enemysounds   # custom enemies' own sounds (WAV files in the assets folder)
        for snd in {os.path.basename(str(s.get("file") or "")) for c in project.get("custom_enemies") or [] if isinstance(c, dict)
                    for s in (c.get("sounds") if isinstance(c.get("sounds"), list) else []) if isinstance(s, dict)}:
            if enemysounds.FILE_RE.match(snd) and os.path.exists(os.path.join(ASSETS, snd)):
                z.write(os.path.join(ASSETS, snd), "sounds/" + snd)
        # (an enemy's code is never carried, compiled for a PC or for the Xbox: hodlib/levelmodules.py)
        for cue in {project.get("bgm"), project.get("bgm_boss"), *musiczones.cues(musiczones.project_zones(project))}:
            if cue and CUE_RE.match(cue):
                for ext in (".xsb", ".xwb", ".json", ".mp3"):   # (.mp3: an XMA track's preview; a PCM track's .wav is made again on import)
                    p = os.path.join(MUSIC, cue + ext)
                    if os.path.exists(p) and os.path.getsize(p):   # (an emptied preview: none)
                        z.write(p, "music/" + cue + ext)
    from . import chapterpack
    chapterpack.retry(os.replace, part[0], out)   # (a virus scanner may hold the old one for a moment)
    return out


def _named(project, notes):
    """The level with its copies of the game's own stages named instead (gamepieces.strip); a level that this can't read goes as it is."""
    from . import gamepieces
    try:
        return gamepieces.strip(project, notes=notes)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, MemoryError) as e:
        print("the copied rooms of the level %s could not be named: %s" % (project.get("name"), e), flush=True)
        notes.append("Rooms copied from the game could not be named: the file carries their tiles")
        return gamepieces.with_missing(project, project, notes)


def _with_pieces(project, skipped, notes, stages=None):
    """A pack's level with the parts of the game it names, from this PC's game. What this PC hasn't got stays empty, is said, and is
    noted in the level (gamepieces.refill). stages: the manifest's "stages", what the maker's stages are
    (gamepieces.stage_sha); one that is another here isn't taken for a part."""
    from . import gamelinks, gamepieces
    missing, stages = [], gamepieces.clean_shas(stages)
    if gamepieces.has_pieces(project):
        project = gamepieces.fill(project, missing=missing, shas=stages)
    elif project.get("missing_pieces") is not None:   # (a note that an older editor passed on)
        project = gamepieces.refill(project)
        missing = gamepieces.lacking(project)
    if missing:
        other = [k for k in missing if gamepieces.stage_sha(k)]      # (it is here, but another copy than the one the parts are from)
        gone = [k for k in missing if k not in other]
        if gone:
            skipped.append("the parts of %s, which this PC doesn't have: their places are empty, and are filled in when the level is opened once it's there" % gamepieces.owners(gone))
        if other:
            skipped.append("the parts of %s: this PC's copy isn't the one they are from, so their places are empty" % gamepieces.owners(other))
    try:
        used = set(gamelinks.stages_of(project)) if stages else set()
    except (ValueError, TypeError, KeyError, IndexError, AttributeError):   # (a damaged level: the editor says it)
        used = set()
    here = {k: gamepieces.stage_sha(k) for k in stages if k in used or k in missing}
    try:
        tiles, far = gamepieces.absent_tiles(project), gamepieces.absent_far(project)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError):
        tiles, far = {}, ""
    if tiles:
        skipped.append("%d single tile%s of %s, which this PC doesn't have: they stay in the level, but nothing is seen there until it's here" % (
            sum(tiles.values()), "" if sum(tiles.values()) == 1 else "s", gamepieces.owners(tiles)))
    if far:
        skipped.append("the far background from %s, which this PC doesn't have: pick another one in the level's settings to play or install the level" % gamepieces.stage_owner(far))
    gone = [k for k, v in here.items() if not v and k not in missing and k not in tiles and k != far]
    if gone:
        skipped.append("the tiles or background of %s, which this PC doesn't have" % gamepieces.owners(gone))
    for k in [k for k, v in here.items() if v and v != stages[k]][:5]:
        notes.append("%s here is not the one this level was made with: its tiles may look wrong" % gamepieces.stage_owner(k))
    return project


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
            "audio": str(t.get("audio") or "")[:16], "warning": str(t.get("warning", ""))[:400]}


# (where packs of tools before 2026-12-22 kept enemy DLLs, and the builds of enemies made from scratch: nothing there is read)
OLD_MODULE_RE = re.compile(r"enemymods/[^/]+/(?!own/)[^/]+/[^/]+\Z")
OLD_CODE_RE = re.compile(r"enemymods/[^/]+/own/[^/]+\.xex\Z", re.I)
OLD_CODE_LEFT_OUT = "%s: the enemy's code in the file was left out, it can't be used from a shared file"


def _old_code(n):
    return bool(OLD_MODULE_RE.match(n) or OLD_CODE_RE.match(n))


CHAPTER_EDITOR_PART = "editor/level.hodlevel.zip"   # inside a .hodchapter: the level as the editor opens it
CHAPTER_NOTE = ("from a .hodchapter: only the editor's copy of the level inside it was used; the built game files in "
                "its package/ folder were not (Install and Play build them again from the level)")


def chapter_level(data):
    """The share pack inside a .hodchapter (its CHAPTER_EDITOR_PART), or None when `data` is not a .hodchapter (a
    share pack, or not a zip: import_pack says what is wrong). Only that part is read: the chapter's package/ files
    (the built game files) and its manifest are never used for the import. Raises ValueError for a chapter without
    an editor copy, or one too large or damaged."""
    try:
        with ziputil.SafeZip(io.BytesIO(data)) as z:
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


def import_any(data):
    """Share import of a share pack or of a .hodchapter's level (chapter_level). As import_pack; the result's
    "notes" list says when the level came from a .hodchapter (its game files are not used)."""
    inner = chapter_level(data)
    fallback, legacy = None, False
    if inner is not None:   # (a .hodchapter: its manifest's uuid is the level's; one without: from its pack hash)
        fallback, legacy = _chapter_uuid(data)
    res = import_pack(data if inner is None else inner, fallback_uuid=fallback, fallback_legacy=legacy)
    res["notes"] = ([] if inner is None else [CHAPTER_NOTE]) + res["notes"]
    return res


def _chapter_uuid(data):
    """(the level uuid a .hodchapter (bytes) names in its manifest, False), else (v5(NS_HOD,
    "hodchapter/<pack_sha256>"), True: a pack made before uuids, legacy)."""
    try:
        with ziputil.SafeZip(io.BytesIO(data)) as z:
            m = safejson.loads(z.read("manifest.json"))
        if isinstance(m, dict) and identity.is_uuid(m.get("uuid")):
            return identity.parse(m["uuid"]), False
    except Exception:  # noqa: BLE001  (a damaged manifest: the pack hash still names it)
        pass
    from modloader import modlist   # (the pack hash every PC computes alike)
    return identity.migrate_hodchapter(modlist.pack_hash(data, settings=False)), True


def import_pack(data, fallback_uuid=None, fallback_legacy=False):
    """Unpack a share pack; returns {"project": new name, "renamed": [...], "skipped": [...],
    "code_left_out": the names of its enemies made from scratch, whose code is never taken}. Enemy DLLs and Xbox code in it (older
    tools' exports) are ignored; a program anywhere else is refused.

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
    from . import levelmodules
    bad = levelmodules.hidden_programs(z, _old_code)
    if bad:
        raise ValueError("the pack holds a program where none belongs (%s): not imported" % bad[0])
    dlls = sum(1 for n in names if OLD_MODULE_RE.match(n) and n.lower().endswith((".dll", ".so")))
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
    if not isinstance(project, dict) or not isinstance(project.get("tilesets", []), list) or not all(isinstance(k, str) for k in project.get("tilesets", [])):
        raise ValueError("the pack's level is damaged")
    _check_level(project)
    renamed, skipped, writes = [], [], []          # writes: (path, bytes) done at the end
    notes = []
    project = _with_pieces(project, skipped, notes, man.get("stages"))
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
    roms = {"custom:" + json.loads(b)["name"]: json.loads(b).get("rom") for p, b in writes if os.path.basename(p) == "tileset.json"}
    project["rom_tilesets"] = {k: r for k, r in roms.items() if r}   # (which pictures the level was painted with, under the names here)
    project["rom_tilesets"] = tilesets.rom_record(project)
    if not project["rom_tilesets"]:
        del project["rom_tilesets"]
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
    # the pictures of enemies made from scratch (hodlib/scriptenemies.py): without one the enemy can't be drawn, so its description
    # is left out whole and the enemy is as one of an old file
    from . import scriptenemies
    for c in project.get("custom_enemies") or [] if isinstance(project.get("custom_enemies"), list) else []:
        d = scriptenemies.def_of(c)
        if not d:
            continue
        if not isinstance(d.get("own"), dict):   # (damaged: as one of an old file)
            c["own"] = {k: v for k, v in c["own"].items() if k != "def"}
            skipped.append("the enemy %s (its description is damaged)" % (c.get("name"),))
            continue
        where = {}
        for name in scriptenemies.pictures(d):
            pic = os.path.basename(name)
            if pic not in pics:
                blob = z.read("assets/" + pic) if ASSET_RE.match(pic) and "assets/" + pic in names else None
                new = None
                if blob is not None and _image_ok(blob):
                    here, new = os.path.join(ASSETS, pic), pic
                    if not (os.path.exists(here) and _digest(open(here, "rb").read()) == _digest(blob)):
                        stem, ext = os.path.splitext(pic)
                        new = _free(stem, lambda n: os.path.exists(os.path.join(ASSETS, n + ext)) or any(w[0] == os.path.join(ASSETS, n + ext) for w in writes), 58) + ext
                        writes.append((os.path.join(ASSETS, new), blob))
                        if new != pic:
                            renamed.append("picture %s → %s" % (pic, new))
                pics[pic] = new
            where[name] = pics[pic]
        if all(where.values()):
            c["own"] = dict(c["own"], **{"def": scriptenemies.with_pictures(d, where)})
        else:
            c["own"] = {k: v for k, v in c["own"].items() if k != "def"}
            skipped.append("the enemy %s (the file lacks its picture %s)" % (c.get("name"), next(k for k, v in where.items() if not v)))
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
                kept.append(dict({"name": s.get("name"), "rom": s["rom"]}, **{k: s[k] for k in ("heard",) if k in s}))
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
                kept.append(dict({"name": s["name"], "file": snds[f]}, **{k: s[k] for k in ("heard",) if k in s}))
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
    from . import gamepieces, ownwalls
    own = project.get("own_walls")
    wall_seen = {}   # (its own names: a page that failed under the same name must not empty a good wall picture)
    if isinstance(own, dict):
        clean = {}
        for kind in ("ewall", "bwall"):
            lst = own.get(kind) if isinstance(own.get(kind), list) else []
            out = []
            for e in lst:   # (all of them: what the game takes is checked when the level is built)
                pic = os.path.basename(str(e.get("image") or "")) if isinstance(e, dict) else ""
                new = None
                if pic and isinstance(e, dict) and e.get("drawn") is True and isinstance(e.get("cells"), dict) and ASSET_RE.match(pic):
                    # (painted with the game's tiles: drawn here from its painting, once its tilesets are written)
                    e = dict(e, cells=dict(e["cells"], ts=[key_map.get(k, k) if isinstance(k, str) else k for k in e["cells"]["ts"]] if isinstance(e["cells"].get("ts"), list) else None))
                    new = ownwalls.drawn_name(pic, e["cells"])
                elif pic and pics.get(pic):   # (already taken as a portrait or page under this name)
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
                    if e.get("drawn") is True:
                        shas = {**gamepieces.clean_shas(man.get("stages")), **gamepieces.clean_shas(e.get("stages"))}   # (its own maker's first)
                        entry["stages"] = {k: shas[k] for k in sorted(ownwalls.stages_in(e["cells"], project.get("tilesets"))) if k in shas}
                    elif isinstance(e["cells"].get("ts"), list):   # (its tilesets as they are called here)
                        entry["cells"] = dict(e["cells"], ts=[key_map.get(k, k) if isinstance(k, str) else k for k in e["cells"]["ts"]])
                out.append(entry)
            clean[kind] = out
        project["own_walls"] = clean
    elif "own_walls" in project:
        project.pop("own_walls")
    # (enemies' libraries are built on this PC, and the code of one made from scratch only comes from this PC's own Enemy
    # Maker: none is taken from a pack, hodlib/levelmodules.py)
    if dlls:
        renamed.append(levelmodules.ignored_note(dlls))
    own = [i for i in levelmodules.items(project.get("custom_enemies")) if i["kind"] == "own"]
    left_out = [i["label"] for i in own if levelmodules.own_code(i)]
    if left_out:
        renamed.append(OLD_CODE_LEFT_OUT % ", ".join(left_out))
    mine = [i["label"] for i in own if i["label"] not in left_out]
    if mine and any(OLD_CODE_RE.match(n) for n in names):
        renamed.append("%s: the enemy's code in the file was left out, the build of it on this PC is used" % ", ".join(mine))
    # music: only the editor's own imported tracks (BGM_U_*), complete, never a game cue name
    zones = [q for q in project.get("music_zones") or [] if isinstance(q, dict)] \
        if isinstance(project.get("music_zones"), list) else []
    dropped = set()   # (tracks that don't come in: a music zone that plays one is taken out below)
    seen_cues, kept = set(), set()   # (kept: a zone's track that is here already)
    from . import musicpack
    for cue in [project.get("bgm"), project.get("bgm_boss")] + [q.get("cue") for q in zones]:
        if not isinstance(cue, str) or not cue.startswith("BGM_U_") or not CUE_RE.match(cue) or cue in seen_cues:
            continue
        seen_cues.add(cue)
        parts = {ext: "music/%s%s" % (cue, ext) for ext in (".xsb", ".xwb", ".json")}
        if not all(n in names for n in parts.values()):
            # (packs from before the zones' tracks were in them: a zone keeps a track that is here already)
            here = os.path.exists(os.path.join(MUSIC, cue + ".xwb")) or cue.lower() in {
                t["cue"].lower() for t in musicpack.installed_tracks(library.CONTENT)}
            main = cue in (project.get("bgm"), project.get("bgm_boss"))
            if main or not here:
                skipped.append("music %s (incomplete)" % cue)
                dropped.add(cue)
            if here:
                kept.add(cue)
            continue
        xwb = z.read(parts[".xwb"])
        here = os.path.join(MUSIC, cue + ".xwb")
        if os.path.exists(here):
            if _digest(open(here, "rb").read()) != _digest(xwb):
                skipped.append("music %s (a different track with that name exists)" % cue)
                dropped.add(cue)
            continue
        try:
            meta = _track_meta(z.read(parts[".json"]), cue)
        except (ValueError, TypeError, OverflowError, AttributeError):
            skipped.append("music %s (damaged)" % cue)
            dropped.add(cue)
            continue
        writes += [(os.path.join(MUSIC, cue + ".xsb"), z.read(parts[".xsb"])), (here, xwb),
                   (os.path.join(MUSIC, cue + ".json"), json.dumps(meta, indent=1).encode())]
        if "music/%s.wav" % cue in names:   # (packs from before previews were made on import)
            writes.append((os.path.join(MUSIC, cue + ".wav"), z.read("music/%s.wav" % cue)))
        elif "music/%s.mp3" % cue in names:
            writes.append((os.path.join(MUSIC, cue + ".mp3"), z.read("music/%s.mp3" % cue)))
        else:
            previews.append((cue, xwb))
    if dropped:
        for field, instead in (("bgm", "BGM_1_1"), ("bgm_boss", "")):
            if project.get(field) in dropped:
                project[field] = instead
        lost = [q for q in zones if q.get("cue") in dropped - kept]
        if lost:
            project["music_zones"] = [q for q in project["music_zones"] if not any(q is x for x in lost)]
            skipped.append("%d music zone%s that played %s" % (len(lost), "" if len(lost) == 1 else "s",
                                                               ", ".join(sorted({q["cue"] for q in lost}))))
    for q, k in [(project, "bgm"), (project, "bgm_boss")] + [(q, "cue") for q in zones]:
        if isinstance(q.get(k), str):   # (a level made before the example theme got this installation's name)
            q[k] = music.current_cue(q[k])
    # project name, and a fresh id: an imported level is a new level here
    name = str(project.get("name") or man.get("project") or "imported")
    name = re.sub(r"[^A-Za-z0-9_\- ()]", "_", name)[:64] or "imported"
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
    for path, blob in writes:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        saveio.write_whole(path, blob)
    late = ownwalls.draw_missing(project, ASSETS)
    if late:
        skipped.append("%d wall picture%s not drawn yet (the tiles aren't here, or there were too many at once): it is tried again whenever the level is opened" % (len(late), "s" if len(late) > 1 else ""))
    saveio.write_whole(os.path.join(PROJECTS, new + ".json"), json.dumps(project, allow_nan=False).encode())
    for cue, _ in previews:
        if not music.make_preview(cue):
            skipped.append("a preview of music %s (it plays in the game; it can't be listened to in the editor)" % cue)
    return {"project": new, "renamed": renamed, "skipped": skipped, "notes": notes, "no_uuid": no_uuid, "code_left_out": left_out}
