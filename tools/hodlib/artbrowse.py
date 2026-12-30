"""The Mod Loader's Art & Sounds page (/artbrowser): browse the sprites, animations, icons and sounds of the player's
own games (every source the rom-sprite, rom-sound and rom-icon readers know), with previews made on the fly, and get
a ready recipe snippet (copied, or added to a mod being edited on the HoD Mods page). docs/research/ROM_ART_RECIPES.md
section 20.

Nothing from a game is kept: previews are made in memory from the player's own files and sent to the page; the list
of sources (each a kind and a path on this PC) is that of Settings > Your games (hodlib/gamelibrary.py).

Generic: the games are the readers' tables (romart.ROMS, romsound.ROMS, item_icons.ROM_ICON_ROMS), so a source another
session adds there shows here at once; the items are every source, sound and icon that a known recipe names for that
game (the tools' mods and examples, the player's added mods, the open HoD Mods drafts), plus what can be found by
listing the dump (FINDERS: sound archives, songs, picture files, ...). Each item is a reader spec the page can edit.

GET  /artbrowser, /artbrowser.js, /artbrowser.css      the page (editor/static)
GET  /api/artbrowse/kinds                              {kinds: [{kind, label, extensions, folder, collection, games}]}
GET  /api/artbrowse/sources                            {sources: [{id, kind, path, label, error}]}
POST /api/artbrowse/add      {kind, path}              -> {source}
POST /api/artbrowse/remove   {id}
GET  /api/artbrowse/games?source=                      {games: [{code, name, member, has}]}
GET  /api/artbrowse/catalog?source=&member=&code=      {sprites, sounds, icons, notes}
POST /api/artbrowse/sprite   {source, member, code, spec}            -> {key, frames, palettes, anims, spec}
GET  /api/artbrowse/frame?key=&n=&pal=                 PNG (one frame of a sprite opened by /sprite)
POST /api/artbrowse/sound    {source, member, code, spec}            -> WAV
POST /api/artbrowse/icon     {source, member, code, spec}            -> PNG (16x16)
POST /api/artbrowse/snippet  {source, member, code, what, ...}       -> {fragment, text, notes}
GET  /api/artbrowse/drafts                             {drafts: [{id, title, packages}]}
POST /api/artbrowse/to_draft {draft, fragment, package}              -> {ok, error, warnings}
"""
import array
import collections
import copy
import hashlib
import io
import json
import os
import re
import struct
import sys
import threading
import time
import zipfile

from hodlib import cotm_gfx as cg
from hodlib import dumps, item_icons, resources, resrecipes, romart, romsound, ziputil

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TOOLS)
MAX_FRAMES = 512          # (frames probed in one source)
MAX_ANIMS, MAX_STEPS = 256, 128
MAX_PALETTES = 64
MAX_FOUND = 3000          # (found items of one type in one game)
MAX_WALK = 20000          # (folder entries a finder looks at)
MAX_OPEN = 3              # (dumps kept open)
MAX_SPRITES = 8           # (opened sprites kept for /frame)
PREVIEW_SECONDS = 20.0
PREVIEW_RATE = 22050
NAME_RE = re.compile(r"[a-z][a-z0-9]{0,4}\Z")    # (a made sprite's name: p_<name>.opd, c_<name>.col fits 11)
SNIP_ID_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,19}\Z")
TEMPLATE = {"opd": "opd/skill/rbc/p_rbc08.opd", "csr": "opd/skill/rbc/f_rbc08.csr", "col": "opd/skill/rbc/c_rbc08.col"}
KIND_LABELS = {"ps1-disc": "PS1 disc", "nds-rom": "DS ROM", "gba-rom": "GBA ROM", "nes-rom": "NES ROM",
               "pc98-hdi": "PC-98 hard disk", "dxlib-game": "PC game (DxLib) folder", "png-game": "PC game folder",
               "j2me-jar": "J2ME phone game (.jar)"}

_LOCK = threading.RLock()
_CONF = {"data": None, "extra_mods": []}


class BrowseError(ValueError):
    pass


def _need(cond, what):
    if not cond:
        raise BrowseError(what)


def configure(data_dir, extra_mod_dirs=()):
    """The Mod Loader's data folder (game_library.json, dump-temp) and the folders of mods added there."""
    _CONF["data"] = data_dir
    _CONF["extra_mods"] = list(extra_mod_dirs)


# ------------------------------------------------------------------------------------------------ the tables

def games_table():
    """code -> {code, name, kind, capability, has: {sprite: formats, sound: formats, icon: True}}: the union of the
    readers' tables."""
    out = {}
    for what, table in (("sprite", romart.ROMS), ("sound", romsound.ROMS), ("icon", item_icons.ROM_ICON_ROMS)):
        for code, r in table.items():
            g = out.setdefault(code, {"code": code, "name": r["name"], "kind": r["source"],
                                      "capability": r["capability"], "has": {}})
            g["has"][what] = list(r.get("formats") or ()) if what != "icon" else True
    return out


def kinds():
    """Every dump kind a reader table names, with its games."""
    by = collections.OrderedDict()
    for g in sorted(games_table().values(), key=lambda g: g["name"]):
        by.setdefault(g["kind"], []).append(g["name"])
    out = []
    for k in dumps.KINDS:
        if k in by:
            out.append({"kind": k, "label": KIND_LABELS.get(k, k), "extensions": list(dumps.pick_extensions(k)),
                        "folder": k in dumps.FOLDER_KINDS, "collection": k in dumps.COLLECTION_KINDS,
                        "games": by[k]})
    return out


# ------------------------------------------------------------------------------------------------ the sources

def _library():
    from . import gamelibrary
    _need(_CONF["data"], "the art browser is not set up")
    return gamelibrary.of(_CONF["data"])


def _load_store(look=False):
    """The linked files (hodlib/gamelibrary.py). look: those not looked at yet are opened first; never while holding _LOCK (a look
    may need known_recipes, and another thread's look may be waited for)."""
    from . import gamelibrary
    try:
        return _library().files(look)
    except (gamelibrary.LibraryError, OSError) as e:
        raise BrowseError(str(e)) from None


def list_sources():
    return [{"id": s["id"], "kind": s["kind"], "path": s["path"], "label": s.get("label", ""), "missing": s["missing"]}
            for s in _load_store(look=True)]


def add_source(kind, path):
    """Link the player's dump (checked by opening it); the same file again is the entry it already has."""
    from . import gamelibrary
    _need(kind in dumps.KINDS, "unknown kind of source")
    _need(isinstance(path, str) and path and os.path.isfile(path), "there is no file there")
    path = os.path.abspath(path)
    with _LOCK:
        d = _open_dump(kind, path)
        try:
            label = getattr(d, "label", "") or os.path.basename(path)
            if getattr(d, "collection", False):
                label += ": " + ", ".join(d.games)
        finally:
            d.close()
        try:
            got = dict(gamelibrary.identify(path, kind, os.path.join(_CONF["data"], "dump-temp")), label=str(label)[:300])
            return _library().link(path, kind, got=got)
        except gamelibrary.LibraryError as e:
            raise BrowseError(str(e)) from None


def remove_source(sid):
    from . import gamelibrary
    with _LOCK:
        try:
            _library().unlink(sid)
        except gamelibrary.LibraryError as e:
            raise BrowseError(str(e)) from None
        for k in [k for k in _OPEN if k[0] == sid]:
            _close(k)
        for k in [k for k, v in _SPRITES.items() if v["source"] == sid]:
            _SPRITES.pop(k, None)


def _source(sid):
    s = next((s for s in _load_store() if s["id"] == sid), None)
    _need(s is not None, "that source is not in the list (add it again)")
    return s


def _open_dump(kind, path):
    temp = os.path.join(_CONF["data"], "dump-temp") if _CONF["data"] else None
    if temp:
        os.makedirs(temp, exist_ok=True)
    try:
        return dumps.open_dump(path, kind, temp)
    except dumps.DumpError as e:
        raise BrowseError(str(e)) from None


# (key: (source id, member index or -1) -> {"dump", "files", "parent", "used"})
_OPEN = collections.OrderedDict()


def _close(key):
    e = _OPEN.pop(key, None)
    if e:
        for d in (e["dump"], e.get("parent")):
            try:
                if d is not None:
                    d.close()
            except Exception:  # noqa: BLE001
                pass


def _opened(sid, member=-1):
    """(dump, RomFiles over it) of a source; member: the game's index in a collection (-1: the dump itself)."""
    key = (sid, int(member))
    with _LOCK:
        e = _OPEN.get(key)
        if e:
            _OPEN.move_to_end(key)
            return e["dump"], e["files"]
        s = _source(sid)
        d = _open_dump(s["kind"], s["path"])
        parent = None
        if getattr(d, "collection", False):
            parent = d
            _need(member >= 0, "choose one of the collection's games")
            got = None
            for i, m in enumerate(parent.candidates()):
                if i == member:
                    got = m
                    break
                m.close()
            if got is None:
                parent.close()
                raise BrowseError("the collection has no game %d" % member)
            d = got
        _OPEN[key] = {"dump": d, "files": resrecipes.RomFiles(d), "parent": parent}
        while len(_OPEN) > MAX_OPEN:
            _close(next(iter(_OPEN)))
        return d, _OPEN[key]["files"]


def _codes_for(d, kind):
    """The table codes this opened dump is (or may be: a codeless one not told apart by any known pin)."""
    table = games_table()
    cands = [c for c, g in table.items() if g["kind"] == kind]
    ident = getattr(d, "ident", None) or {}
    if kind == "ps1-disc":
        vid = str(ident.get("volume_id", "")).replace(".", "_").upper()
        return [c for c in cands if c.upper() == vid]
    if kind in ("nds-rom", "nes-rom"):
        return [c for c in cands if c == ident.get("game_code")]
    if kind == "gba-rom":
        from hodlib import gba_art as ga
        gc = ident.get("game_code", "")
        return [c for c in cands if c == gc or gc in ga.codes(c) or c.startswith(gc + "-")]
    return pinned_codes(d, kind) or cands


def pinned_codes(d, kind):
    """The table codes of a codeless dump by the files a known recipe pins ([]: no pin matches it)."""
    cands = [c for c, g in games_table().items() if g["kind"] == kind]
    pinned = []
    for blk in known_recipes()["blocks"]:
        for s in blk["sources"]:
            if s["kind"] != kind:
                continue
            for a in s["accept"]:
                code = a.get("game_code")
                if code in cands and code not in pinned and a["files"] and _pins_match(d, a):
                    pinned.append(code)
    return pinned


def _pins_match(d, a):
    try:
        for p, sha in a["files"].items():
            data = resources.read_in(d, a, p, sha)
            if data is None or hashlib.sha256(data).hexdigest() != sha:
                return False
        return True
    except Exception:  # noqa: BLE001  (a file the dump lacks or can't read: not this release)
        return False


def games_of(sid):
    """The games a source holds: [{code, name, member, has}] (a collection: one per held game it reads)."""
    s = _source(sid)
    table = games_table()
    out = []
    with _LOCK:
        d = _open_dump(s["kind"], s["path"])
        try:
            if getattr(d, "collection", False):
                for i, m in enumerate(d.candidates()):
                    try:
                        for c in _codes_for(m, s["kind"]):
                            out.append(dict(_game_row(table[c]), member=i, label=m.label))
                    finally:
                        m.close()
            else:
                for c in _codes_for(d, s["kind"]):
                    out.append(dict(_game_row(table[c]), member=-1, label=d.label))
        finally:
            d.close()
    return out


def _game_row(g):
    return {"code": g["code"], "name": g["name"], "kind": g["kind"], "capability": g["capability"], "has": g["has"]}


# ------------------------------------------------------------------------------------------------ known recipes

_RECIPES = {"sig": None, "value": None}
_RECIPES_LOCK = threading.Lock()   # (its own: the linked games' list asks for the recipes too, gamelibrary)
RECIPE_KINDS = ("rom-sprite", "rom-sound", "rom-icon")


def _recipe_files():
    """[(path, kind: json | hodmod)] where recipes are found."""
    out = []
    for folder, pat in ((os.path.join(TOOLS, "modloader", "mods"), ".hodmod"),
                        (os.path.join(TOOLS, "modloader", "builtin"), "hodmod.json"),
                        (os.path.join(ROOT, "examples"), "hodmod.json"),
                        (os.path.join(TOOLS, "hodlib", "rom_art"), ".json")) + tuple(
                            (f, ".hodmod") for f in _CONF["extra_mods"]):
        if not os.path.isdir(folder):
            continue
        n = 0
        for r, dirs, files in os.walk(folder):
            dirs[:] = sorted(x for x in dirs if not x.startswith((".", "__")))
            for f in sorted(files):
                if f.lower().endswith(pat) if pat.startswith(".") else f.lower() == pat:
                    out.append(os.path.join(r, f))
                    n += 1
            if n > 2000:
                break
    return out


def _read_manifest(path):
    try:
        if path.lower().endswith(".hodmod"):
            with ziputil.SafeZip(path) as z:
                info = next((i for i in z.infolist() if i.filename.lower() == "hodmod.json"), None)
                if info is None or info.file_size > 8 << 20:
                    return None
                return json.loads(z.read(info).decode("utf-8"))
        if os.path.getsize(path) > 8 << 20:
            return None
        with open(path, "rb") as f:
            return json.loads(f.read().decode("utf-8"))
    except (OSError, ValueError, UnicodeDecodeError, zipfile.BadZipFile, KeyError):
        return None


def _bare_kind(p):
    """A rom_art/*.json's kind when the file is the params alone."""
    if not isinstance(p, dict) or not isinstance(p.get("rom"), str):
        return None
    if "sprites" in p and "sources" in p:
        return "rom-sprite"
    if "sounds" in p and "banks" in p:
        return "rom-sound"
    if "icons" in p and "sheet" in p:
        return "rom-icon"
    return None


def _walk_builds(v, out, depth=0):
    if depth > 12:
        return
    if isinstance(v, dict):
        if v.get("kind") in RECIPE_KINDS and isinstance(v.get("params"), dict):
            out.append((v["kind"], v["params"]))
            return
        for x in v.values():
            _walk_builds(x, out, depth + 1)
    elif isinstance(v, list):
        for x in v:
            _walk_builds(x, out, depth + 1)


def _origin_of(m, path):
    t = m.get("title") if isinstance(m, dict) else None
    return str(t)[:80] if isinstance(t, str) and t else os.path.splitext(os.path.basename(path))[0]


def _scan_manifest(m, origin, recs, blocks):
    builds = []
    bare = _bare_kind(m)
    if bare:
        builds.append((bare, m))
    elif isinstance(m, dict) and any(isinstance(m.get(k), dict) for k in RECIPE_KINDS) and "format" not in m:
        for k in RECIPE_KINDS:   # (a file of examples: {kind: {name: params}}, rom_art/gba_examples.json)
            for name, params in (m.get(k) or {}).items():
                if isinstance(params, dict) and isinstance(params.get("rom"), str):
                    recs.append({"kind": k, "params": params, "origin": "%s: %s" % (origin, name)})
    else:
        _walk_builds(m, builds)
    for kind, params in builds:
        recs.append({"kind": kind, "params": params, "origin": origin})
    if isinstance(m, dict) and isinstance(m.get("resources"), dict):
        try:
            blocks.append(resources.parse(m["resources"]))
        except resources.ResourceError:
            pass


def known_recipes():
    """{recipes: [{kind, params, origin}], blocks: [parsed resources blocks]} of the tools' mods and examples, the
    mods added in the Mod Loader and the open drafts (cached by the files' times)."""
    files = _recipe_files()
    sig = []
    for p in files:
        try:
            st = os.stat(p)
            sig.append((p, st.st_mtime_ns, st.st_size))
        except OSError:
            pass
    sig = tuple(sig)
    with _RECIPES_LOCK:
        if _RECIPES["sig"] != sig:
            recs, blocks = [], []
            for p, _t, _s in sig:
                m = _read_manifest(p)
                if m is not None:
                    _scan_manifest(m, _origin_of(m, p), recs, blocks)
            _RECIPES.update(sig=sig, value={"recipes": recs, "blocks": blocks})
        base = _RECIPES["value"]
    recs, blocks = list(base["recipes"]), list(base["blocks"])
    for did, title, m in _draft_manifests():
        _scan_manifest(m, "draft: %s" % title, recs, blocks)
    return {"recipes": recs, "blocks": blocks}


def _draft_manifests():
    try:
        from hodlib import modedit
    except ImportError:
        return []
    out = []
    with modedit._LOCK:
        items = list(modedit._DRAFTS.items())
    for did, d in items:
        try:
            m = json.loads(d.files["hodmod.json"].decode("utf-8"))
        except (KeyError, ValueError, UnicodeDecodeError, AttributeError):
            continue
        if isinstance(m, dict):
            out.append((did, str(m.get("title") or m.get("id") or did)[:80], m))
    return out


def _canon(v):
    return json.dumps(v, sort_keys=True, separators=(",", ":"))


def _recipe_items(code):
    """Items every known recipe names for this game (and the releases that read its recipes)."""
    from hodlib import gba_art as ga
    reads = {code} | {c for c in ga.RELEASES if code in ga.codes(c)} if code in ga.RELEASES else {code}
    sprites, sounds, icons, seen = [], [], [], set()
    for r in known_recipes()["recipes"]:
        p = r["params"]
        if not isinstance(p, dict) or not isinstance(p.get("rom"), str) or p["rom"] not in reads:
            continue
        if r["kind"] == "rom-sprite":
            for name, s in (p.get("sources") if isinstance(p.get("sources"), dict) else {}).items():
                if isinstance(s, dict) and s.get("format") not in romart.CARRIED_FORMATS:
                    k = ("s", _canon(s))
                    if k not in seen:
                        seen.add(k)
                        sprites.append({"label": "%s (%s)" % (name, s.get("format")), "group": r["origin"],
                                        "spec": s, "from": "recipe"})
        elif r["kind"] == "rom-sound":
            for name, s in (p.get("sounds") if isinstance(p.get("sounds"), dict) else {}).items():
                if isinstance(s, dict):
                    k = ("a", _canon(s))
                    if k not in seen:
                        seen.add(k)
                        sounds.append({"label": name, "group": r["origin"], "spec": s, "from": "recipe"})
        else:
            for ic in (p.get("icons") if isinstance(p.get("icons"), list) else []):
                if isinstance(ic, dict):
                    spec = {k: v for k, v in ic.items() if k != "cell"}
                    k = ("i", _canon(spec))
                    if k not in seen:
                        seen.add(k)
                        icons.append({"label": "cell %s on %s" % (ic.get("cell"), p.get("sheet")),
                                      "group": r["origin"], "spec": spec, "from": "recipe"})
    return sprites, sounds, icons


# ------------------------------------------------------------------------------------------------ finders

def _walk_listing(d, start="", archives=()):
    """(path, size) of every file under start (a game's folder, a PC-98 disk), into the archives whose names end with
    one of `archives` (DxLib's .dat): at most MAX_WALK entries."""
    out, queue, n = [], [start], 0
    while queue and n < MAX_WALK:
        folder = queue.pop(0)
        try:
            entries = d.listing(folder)
        except Exception:  # noqa: BLE001
            continue
        for name, info in entries.items():
            n += 1
            p = folder + "/" + name if folder else name
            if info.get("dir"):
                queue.append(p)
            elif archives and name.lower().endswith(archives):
                queue.append(p)
            else:
                out.append((p, info.get("size", 0)))
            if n >= MAX_WALK:
                break
    return out


def _group(path):
    return path.rsplit("/", 1)[0] if "/" in path else "(top)"


SDAT_PATHS = ("data/sound_data.sdat", "sound_data.sdat")   # (where the three DS games keep theirs)


def _find_sdat(d, code, files):
    sounds = []
    notes = []
    listed = getattr(d, "files", None)
    if isinstance(listed, dict):
        paths = sorted(p for p in listed if p.lower().endswith(".sdat"))
    else:   # (a DS game in a collection has no file list: the paths recipes name, and the games' own)
        named = {sp.get("sdat") for r in known_recipes()["recipes"] if r["kind"] == "rom-sound"
                 for sp in (r["params"].get("sounds") or {}).values() if isinstance(sp, dict)}
        paths = []
        for p in sorted(x for x in named | set(SDAT_PATHS) if isinstance(x, str)):
            try:
                files.read_file(p)
                paths.append(p)
            except Exception:  # noqa: BLE001
                pass
    if not paths:
        notes.append("this copy has no DS sound archive (.sdat)")
    for path in paths:
        if not romsound.ROM_PATH_RE.match(path):   # (rom-sound can't name it: listing it would only fail)
            notes.append("%s: rom-sound does not read an .sdat at this path yet" % path)
            continue
        try:
            sd = romsound.Sdat(files.read_file(path))
        except Exception:  # noqa: BLE001
            continue
        for name in _sdat_names(sd, "strm"):
            sounds.append({"label": "stream %s" % name, "group": path, "spec": {"format": "sdat-strm", "sdat": path,
                                                                                   "strm": name}, "from": "found"})
        for name in _sdat_names(sd, "swar"):
            try:
                data = sd.file("swar", name)
                n = struct.unpack_from("<I", data, 0x38)[0] if data[:4] == b"SWAR" and len(data) >= 0x3C else 0
            except Exception:  # noqa: BLE001
                continue
            for i in range(min(n, 4096)):
                sounds.append({"label": "%s wave %d" % (name, i), "group": "%s: %s" % (path, name),
                               "spec": {"format": "sdat-wave", "sdat": path, "swar": name, "wave": i},
                               "from": "found"})
                if len(sounds) >= MAX_FOUND:
                    return {"sounds": sounds, "notes": notes + ["only the first %d sounds are listed" % MAX_FOUND]}
    return {"sounds": sounds, "notes": notes}


def _sdat_names(sd, kind):
    """The symbol names of one SDAT record type (streams or wave archives), in order."""
    out = []
    try:
        at, n = sd._record(sd.symb, romsound.SDAT_TYPES[kind])
    except Exception:  # noqa: BLE001
        return out
    for i in range(n):
        p = struct.unpack_from("<I", sd.d, at + 4 + 4 * i)[0]
        if not p:
            continue
        s = sd.symb + p
        e = sd.d.find(b"\0", s, s + 65)
        if e > s:
            name = sd.d[s:e].decode("ascii", "replace")
            if romsound.SYMBOL_RE.match(name):
                out.append(name)
    return out


def _find_ds_players(d, code, files):
    """Dawn of Sorrow, Portrait of Ruin, Order of Ecclesia: their players as ds-sprite sources (tools/ds_sprite_info's
    tables), when the release is one it has addresses for."""
    if TOOLS not in sys.path:
        sys.path.insert(0, TOOLS)
    try:
        import ds_sprite_info as dsi
    except ImportError:
        return {}
    if code not in dsi.RELEASES:
        return {}
    rom = dsi.Rom.__new__(dsi.Rom)
    rom.dump, rom.code, rom.files = d, code, files
    rom.revision = files.read_file(romart.range_key(0, 512))[0x1E]
    rom.game = dsi.game(code, rom.revision)
    if rom.game is None:
        return {}
    rom.mem = romart._DsMemory(["arm9"], files)
    for o in rom.game["overlays"]:
        try:
            one = romart._DsMemory([o], files)
        except romart.RomArtError:
            continue
        b, dd, w = one.blocks[0]
        if all(b + len(dd) <= b2 or b2 + len(d2) <= b for b2, d2, _ in rom.mem.blocks):
            rom.mem.blocks.append((b, dd, w))
    a0, a1, n = rom.game["assets"]
    rom.assets, rom.asset_list = {}, []
    for at in range(a0, a1, n):
        ent = rom.mem.read(at, n)
        ptr = struct.unpack_from("<I", ent)[0]
        path = ent[6:].split(b"\0")[0].decode("latin-1").lstrip("/")
        rom.asset_list.append(path)
        if ptr:
            rom.assets[ptr] = path
    sprites = []
    for name, entry in rom.game["players"].items():
        try:
            gfx_list, sprite, palette = rom.u32(entry), rom.u32(entry + 4), rom.u32(entry + 8)
            if sprite not in rom.assets and rom.where(sprite) is None:
                if code.startswith("ACV"):
                    continue   # (Dawn of Sorrow: a buffer filled while the game runs; ds_sprite_info explains)
                idx = struct.unpack("<H", rom.mem.read(entry + 0x12, 2))[0]
                sprite = rom.asset_list[idx]
            src = dsi.source(rom, sprite, palette, rom.pages(gfx_list))
        except (SystemExit, Exception):  # noqa: BLE001  (one player the helper can't read: the others still are)
            continue
        sprites.append({"label": name, "group": "players", "spec": src, "from": "found"})
    return {"sprites": sprites}


def _find_nes(d, code, files):
    if TOOLS not in sys.path:
        sys.path.insert(0, TOOLS)
    try:
        import nes_sprite_info as nsi
    except ImportError:
        return {}
    sprites = []
    for name, (src, frames, text) in (nsi.PRESETS.get(code) or {}).items():
        sprites.append({"label": name, "group": "presets", "spec": dict(src, format="nes-sprite"), "from": "found",
                        "hint": text, "frames": list(frames)})
    return {"sprites": sprites}


def _find_m4a(d, code, files):
    if "sound" not in games_table()[code]["has"]:
        return {}
    from hodlib import gba_m4a
    try:
        rom = files.read_file(romart.range_key(0, min(d.size, romsound.COTM_SIZE)))
        songs = gba_m4a.list_songs(rom)
    except Exception as e:  # noqa: BLE001
        return {"notes": ["the songs could not be listed (%s)" % e]}
    return {"sounds": [{"label": "song %d (%d tracks)" % (s["id"], s["tracks"]), "group": "songs",
                        "spec": {"format": "m4a-song", "song": s["id"]}, "from": "found"}
                       for s in songs[:MAX_FOUND]]}


def _find_dxlib(d, code, files):
    sprites, sounds = [], []
    for path, _size in _walk_listing(d, "data", (".dat",)):
        low = path.lower()
        if low.endswith(".bmp") and len(sprites) < MAX_FOUND:
            sprites.append({"label": path.rsplit("/", 1)[-1], "group": _group(path), "from": "found",
                            "spec": {"format": "dxlib-cells", "file": path, "cell": None}})
        elif low.endswith(".wav") and len(sounds) < MAX_FOUND:
            sounds.append({"label": path.rsplit("/", 1)[-1], "group": _group(path), "from": "found",
                           "spec": {"format": "dxlib-wav", "file": path}})
    return {"sprites": sprites, "sounds": sounds}


def _find_png(d, code, files):
    sprites = []
    for path, _size in _walk_listing(d, "data"):
        if path.lower().endswith(".png") and len(sprites) < MAX_FOUND:
            sprites.append({"label": path.rsplit("/", 1)[-1], "group": _group(path), "from": "found",
                            "spec": {"format": "png-sheet", "file": path, "cell": None}})
    return {"sprites": sprites}


def _find_pc98(d, code, files):
    from hodlib import pc98
    listed = _walk_listing(d)
    names = {p.upper(): p for p, _s in listed}
    sprites, sounds = [], []
    rgbs = [p for p in names.values() if p.upper().endswith(".RGB")]
    for p in sorted(names.values()):
        up = p.upper()
        if up.endswith(".TBL") and up[:-4] + ".DAT" in names and rgbs:
            folder = _group(p)
            rgb = next((r for r in rgbs if _group(r) == folder), rgbs[0])
            sprites.append({"label": p.rsplit("/", 1)[-1], "group": folder, "from": "found",
                            "spec": {"format": "pc98-tbl", "tbl": p, "rgb": rgb}})
        elif up.endswith(".PPS"):
            try:
                _data, table = pc98.pps_table(files.read_file(p), p)
            except Exception:  # noqa: BLE001
                continue
            for i, row in enumerate(table):
                if row[1] > 0:
                    sounds.append({"label": "%s %d" % (p.rsplit("/", 1)[-1], i), "group": p, "from": "found",
                                   "spec": {"format": "pc98-pps", "pps": p, "index": i}})
        elif up.endswith(".PPT") and up[:-4] + ".PPL" in names:
            ppl = names[up[:-4] + ".PPL"]
            try:
                n = len(pc98.voice_table(files.read_file(p), len(pc98.unpack(files.read_file(ppl), ppl)), p))
            except Exception:  # noqa: BLE001
                continue
            for i in range(min(n, MAX_FOUND)):
                sounds.append({"label": "%s %d" % (p.rsplit("/", 1)[-1], i), "group": p, "from": "found",
                               "spec": {"format": "pc98-voice", "ppl": ppl, "ppt": p, "index": i}})
    return {"sprites": sprites, "sounds": sounds}


def _find_j2me(d, code, files):
    """Order of Shadows's .jar: every numbered picture (cut as the game cuts it, by metainfo.bin's frame width; an
    enemy's sheet named from the rooms), its MIDI music and effects, and the item icons (resource 40's 8x8 frames)."""
    from hodlib import j2me
    props = j2me.metainfo(files.read_file(j2me.META))
    try:
        named = {rid: name for rid, (_k, name) in j2me.enemy_sheets(d).items()}
    except Exception:  # noqa: BLE001  (the names only label the sheets)
        named = {}
    sprites, sounds, icons = [], [], []
    numbered = sorted(int(n) for n in d.listing() if n.isdigit())
    for rid in numbered:
        if len(sprites) + len(sounds) >= MAX_FOUND:
            break
        key = str(rid)
        try:
            data = files.read_file(key)
        except Exception:  # noqa: BLE001
            continue
        if j2me.is_midi(data):
            sounds.append({"label": "MIDI %d" % rid, "group": "music and effects", "from": "found",
                           "spec": {"format": "j2me-midi", "file": key}})
        elif data[:8] == b"\x89PNG\r\n\x1a\n":
            w, h = j2me.png_size(data, "resource %d" % rid)
            n = len(j2me.frame_rects(data, props, rid))
            label = "%s (resource %d)" % (named[rid].title(), rid) if rid in named else "resource %d" % rid
            sprites.append({"label": "%s, %d frame%s of %dx%d" % (label, n, "" if n == 1 else "s", w // n, h),
                            "group": "enemies" if rid in named else "pictures", "from": "found",
                            "spec": {"format": "j2me-frames", "file": key}})
            if rid == ITEM_ICONS_J2ME:
                for i in range(min(n, MAX_FOUND)):
                    icons.append({"label": "item icon %d" % i, "group": "resource %d" % rid, "from": "found",
                                  "spec": {"file": key, "frame": i}})
    return {"sprites": sprites, "sounds": sounds, "icons": icons}


def _find_ds_icons(d, code, files):
    """Dawn of Sorrow, Portrait of Ruin, Order of Ecclesia: every icon that draws something on the release's item
    pages, in palette 0 of its item palette list (item_icons.DS_ITEM_ICONS; an item's own palette is in its icon
    word), when the release is one it has addresses for."""
    rev = files.read_file(romart.range_key(0, 512))[0x1E]
    at = item_icons.ds_item_icons(code, rev)
    if at is None:
        return {}
    icons = []
    for n, path in enumerate(at["pages"]):
        tex = files.read_file(path)
        for k in range(item_icons.DS_ICONS_A_PAGE):
            row, col = k // 8 * 2, k % 8 * 2   # (the icon's four 8x8 tiles, 32 bytes each, 16 tiles a row)
            if len(tex) != item_icons.DS_PAGE_BYTES or not any(
                    any(tex[(t * 16 + c) * 32:(t * 16 + c + 1) * 32]) for t in (row, row + 1) for c in (col, col + 1)):
                continue
            i = n * item_icons.DS_ICONS_A_PAGE + k
            icons.append({"label": "item icon %d" % i, "group": path, "from": "found",
                          "spec": dict(at, icon=i, palette=0)})
    return {"icons": icons[:MAX_FOUND]}


ITEM_ICONS_J2ME = 40     # (Order of Shadows's item icons: 8x8 frames; ROM_ART_RECIPES.md section 22)
FINDER_LABELS = {"_find_ds_players": "the players", "_find_ds_icons": "the item icons",
                 "_find_sdat": "the sound archive", "_find_m4a": "the songs", "_find_nes": "the presets", "_find_dxlib": "the game's files", "_find_png": "the game's files",
                 "_find_pc98": "the disk's files", "_find_j2me": "the .jar's resources"}
# kind -> finders run over a dump of that kind (each fails alone: its note says why)
FINDERS = {"nds-rom": (_find_ds_players, _find_sdat, _find_ds_icons), "gba-rom": (_find_m4a,), "nes-rom": (_find_nes,),
           "dxlib-game": (_find_dxlib,), "png-game": (_find_png,), "pc98-hdi": (_find_pc98,),
           "j2me-jar": (_find_j2me,)}


def catalog(sid, member, code):
    """{sprites, sounds, icons, notes, game}: what this game offers to browse (recipes' items first, then found)."""
    table = games_table()
    _need(code in table, "unknown game")
    g = table[code]
    s = _source(sid)
    _need(g["kind"] == s["kind"], "that game is not on this source")
    sprites, sounds, icons = _recipe_items(code)
    notes = []
    with _LOCK:
        d, files = _opened(sid, member)
        for f in FINDERS.get(s["kind"], ()):
            try:
                got = f(d, code, files) or {}
            except Exception as e:  # noqa: BLE001
                notes.append("%s: %s" % (FINDER_LABELS.get(f.__name__, f.__name__), e))
                continue
            sprites += got.get("sprites", [])
            sounds += got.get("sounds", [])
            icons += got.get("icons", [])
            notes += got.get("notes", [])
    if "sprite" not in g["has"]:
        sprites = []
    if "sound" not in g["has"]:
        sounds = []
    if "icon" not in g["has"]:
        icons = []
    for lst in (sprites, sounds, icons):
        for i, it in enumerate(lst):
            it["id"] = i
    return {"game": _game_row(g), "sprites": sprites, "sounds": sounds, "icons": icons, "notes": notes,
            "icon_from_frames": g["kind"] in ("dxlib-game", "png-game") and "icon" in g["has"]}


# ------------------------------------------------------------------------------------------------ previews

def _image_size(data):
    """(w, h) of a BMP or PNG's header."""
    if data[:2] == b"BM" and len(data) >= 26:
        w, h = struct.unpack_from("<ii", data, 18)
        return abs(w), abs(h)
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        return struct.unpack_from(">II", data, 16)
    raise BrowseError("not a BMP or PNG picture")


def _fit(side, most):
    """The largest cell side at most `most` that cuts `side` into whole cells."""
    if side <= most:
        return max(1, side)
    return next(k for k in range(most, 0, -1) if side % k == 0)


def resolve(spec, files):
    """The spec with a found item's open values filled (cell null: the picture's size, at most a cell's)."""
    spec = copy.deepcopy(spec)
    _need(isinstance(spec, dict) and isinstance(spec.get("format"), str), "a source spec is an object with a format")
    if spec.get("format") in ("dxlib-cells", "png-sheet") and spec.get("cell", 0) is None:
        from hodlib import cavestory_lamulana as cslm
        from hodlib import dxlib
        most = dxlib.MAX_CELL if spec["format"] == "dxlib-cells" else cslm.MAX_CELL
        w, h = _image_size(files.read_file(spec["file"]))
        spec["cell"] = [_fit(w, most), _fit(h, most)]
    return spec


def _parse_source(spec, code):
    try:
        return romart._source("s", spec, code, False)
    except romart.RomArtError as e:
        raise BrowseError(str(e)) from None


# key -> {"source", "member", "code", "src" (the reader), "spec", "frames", "used"}
_SPRITES = collections.OrderedDict()


def _rgb_palette(pal):
    return [cg.rgb8(c) for c in pal]


def _probe_frames(src):
    n = getattr(src, "nframes", None)
    out = []
    limit = min(n, MAX_FRAMES) if isinstance(n, int) else MAX_FRAMES
    t0 = time.time()
    for i in range(limit):
        try:
            x, y, w, h, _px = src.image(i)
        except Exception:  # noqa: BLE001
            if n is None:
                break
            out.append({"n": i, "x": 0, "y": 0, "w": 0, "h": 0, "error": True})
            continue
        out.append({"n": i, "x": x, "y": y, "w": w, "h": h})
        if time.time() - t0 > 20:
            break
    while out and out[-1]["w"] == 0 and n is None:   # (a reader that answers empty past its end)
        out.pop()
    return out


def _probe_anims(src):
    if not hasattr(src, "anim_frame"):
        return []
    n = getattr(src, "nanims", None)
    anims = []
    for a in range(min(n, MAX_ANIMS) if isinstance(n, int) else MAX_ANIMS):
        steps = []
        for k in range(MAX_STEPS):
            try:
                steps.append(int(src.anim_frame(a, k)))
            except Exception:  # noqa: BLE001
                break
        if not steps and n is None:
            break
        anims.append(steps)
    return anims


def _probe_palettes(src):
    n = 0
    for i in range(MAX_PALETTES):
        try:
            src.palette(i)
        except Exception:  # noqa: BLE001
            break
        n += 1
    return n


def open_sprite(sid, member, code, spec):
    """Open a source spec on the game: {key, frames, palettes, anims, spec (resolved), per_frame_palette}."""
    g = games_table().get(code)
    _need(g and "sprite" in g["has"], "this game has no sprite reader")
    with _LOCK:
        d, files = _opened(sid, member)
        rs = resolve(spec, files)
        parsed = _parse_source(rs, code)
        try:
            src = romart._open_sources({"s": parsed}, files, {}, code)["s"]
        except (romart.RomArtError, cg.CotmGfxError, ValueError, KeyError, IndexError, struct.error) as e:
            raise BrowseError("the source can't be read: %s" % e) from None
        frames = _probe_frames(src)
        key = hashlib.sha1(("%s|%s|%s|%s" % (sid, member, code, _canon(rs))).encode()).hexdigest()[:16]
        _SPRITES[key] = {"source": sid, "member": member, "code": code, "src": src, "spec": rs}
        _SPRITES.move_to_end(key)
        while len(_SPRITES) > MAX_SPRITES:
            _SPRITES.popitem(last=False)
        return {"key": key, "frames": frames, "palettes": _probe_palettes(src), "anims": _probe_anims(src),
                "spec": rs, "per_frame_palette": rs.get("palette") == "cell"}


def _png(w, h, rgba):
    from PIL import Image
    buf = io.BytesIO()
    Image.frombytes("RGBA", (w, h), bytes(rgba)).save(buf, "PNG")
    return buf.getvalue()


def frame_png(key, n, pal=None):
    with _LOCK:
        e = _SPRITES.get(key)
        _need(e is not None, "that sprite is no longer open: pick it again")
        src = e["src"]
        n = int(n)
        _need(0 <= n < MAX_FRAMES, "no such frame")
        try:
            x, y, w, h, px = src.image(n)
            if pal is None or pal == "":
                pal = n if e["spec"].get("palette") == "cell" else 0
            rgb = _rgb_palette(src.palette(int(pal)))
        except BrowseError:
            raise
        except Exception as ex:  # noqa: BLE001
            raise BrowseError("frame %d: %s" % (n, ex)) from None
    if not w or not h:
        return _png(1, 1, bytes(4))
    out = bytearray(w * h * 4)
    for i, c in enumerate(px):
        if c:
            r, g, b = rgb[c] if c < len(rgb) else (255, 0, 255)
            out[4 * i:4 * i + 4] = bytes((r, g, b, 255))
    return _png(w, h, out)


def _wav(samples, rate, channels):
    body = samples.tobytes() if sys.byteorder == "little" else _swapped(samples)
    head = struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", 36 + len(body), b"WAVE", b"fmt ", 16, 1, channels, rate,
                       rate * channels * 2, channels * 2, 16, b"data", len(body))
    return head + body


def _swapped(samples):
    a = array.array("h", samples)
    a.byteswap()
    return a.tobytes()


def sound_wav(sid, member, code, spec):
    """A sound spec played as the recipe reads it (no trim or fade), at most PREVIEW_SECONDS, as a WAV."""
    g = games_table().get(code)
    _need(g and "sound" in g["has"], "this game has no sound reader")
    _need(isinstance(spec, dict), "a sound spec is an object")
    spec = dict(spec, seconds=min(float(spec.get("seconds", PREVIEW_SECONDS)), PREVIEW_SECONDS))
    try:
        s = romsound._sound("preview", spec, code)
    except romsound.RomSoundError as e:
        raise BrowseError(str(e)) from None
    p = {"rate": PREVIEW_RATE, "channels": 1, "trim": False, "fade": False}
    with _LOCK:
        d, files = _opened(sid, member)
        try:
            if s["format"] == "sotn-sound":
                from hodlib import sotn_audio as sa
                src = sa.SotnSource(files)
                try:
                    smp = romsound._sotn_clip(src, s, p)
                finally:
                    src.close()
            elif s["format"] == "m4a-song":
                from hodlib import gba_m4a
                rom = files.read_file(romart.range_key(0, min(d.size, romsound.COTM_SIZE)))
                smp = romsound._m4a_clip(rom, s, p, gba_m4a.find_engine(rom))
            elif s["format"] in ("pc98-voice", "pc98-pps"):
                smp = romsound._pc98_clip(files, s, p, {})
            elif s["format"] == "dxlib-wav":
                smp = romsound._dxlib_clip(files, s, p)
            elif s["format"] == "j2me-midi":
                smp = romsound._j2me_clip(files, s, p)
            else:
                smp = romsound._louder(romsound._sdat_clip(files, s, p, {}), s)
        except BrowseError:
            raise
        except Exception as e:  # noqa: BLE001
            raise BrowseError("the sound can't be read: %s" % e) from None
    _need(len(smp), "the sound is empty")
    return _wav(smp, PREVIEW_RATE, 1)


def _icon_rows(files, code, ic, d):
    """16 rows of 16 (r, g, b, a) of one parsed icon (item_icons.run's per-source drawing)."""
    r = item_icons.ROM_ICON_ROMS[code]
    src = r["source"]
    if src == "ps1-disc":
        dra = files.read_file("DRA.BIN")
        args = item_icons.sotn_relic_icon(dra, ic["relic"]) if "relic" in ic else (ic["icon"], ic["palette"])
        return item_icons.sotn_icon(dra, *args)
    if src == "gba-rom":
        from hodlib import gba_art as ga
        rom, have = ga.release(files.read_file(romart.range_key(0, ga.size(code))), code)
        return (item_icons.cotm_icon if code == "AAME" else item_icons.gba_icon)(rom, ic, have)
    if src == "nes-rom":
        return item_icons.nes_icon(files.read_file(romart.range_key(0, r["size"])), ic)
    if src == "dxlib-game":
        return item_icons.dxlib_icon(files.read_file, ic)
    if src == "png-game":
        return item_icons.png_game_icon(files.read_file, ic)
    if src == "j2me-jar":
        return item_icons.j2me_icon(files.read_file, ic)
    if src == "nds-rom":
        return item_icons.nds_icon(files.read_file, ic)
    return item_icons.pc98_icon(files.read_file, ic)


def _parse_icon(code, spec, sheet="sub", cell=0):
    _need(isinstance(spec, dict), "an icon spec is an object")
    try:
        return item_icons.parse({"rom": code, "sheet": sheet, "icons": [dict(spec, cell=cell)]})
    except item_icons.IconError as e:
        raise BrowseError(str(e)) from None


def icon_png(sid, member, code, spec):
    g = games_table().get(code)
    _need(g and "icon" in g["has"], "this game has no icon reader")
    p = _parse_icon(code, spec)
    with _LOCK:
        d, files = _opened(sid, member)
        try:
            rows = _icon_rows(files, code, p["icons"][0], d)
        except Exception as e:  # noqa: BLE001
            raise BrowseError("the icon can't be drawn: %s" % e) from None
    out = bytearray()
    for row in rows:
        for r, gg, b, a in row:
            out += bytes((r, gg, b, a))
    return _png(len(rows[0]), len(rows), out)


def icon_spec_of_frame(spec, n, w_h):
    """A dxlib/png frame as an icon spec: its cell's rect on the sheet, shrunk to fit 16x16."""
    _need(spec.get("format") in ("dxlib-cells", "png-sheet") and "cell" in spec and spec["cell"],
          "an icon is cut from a sheet cut into cells")
    sw, _sh = w_h
    cw, ch = spec["cell"]
    per_row = max(1, sw // cw)
    x, y = (n % per_row) * cw, (n // per_row) * ch
    out = {"file": spec["file"], "rect": [x, y, cw, ch]}
    if cw > item_icons.CELL or ch > item_icons.CELL:
        k = max(cw, ch)
        out["size"] = [max(1, cw * item_icons.CELL // k), max(1, ch * item_icons.CELL // k)]
    return out


# ------------------------------------------------------------------------------------------------ snippets

def _slug(code):
    s = re.sub(r"[^a-z0-9-]+", "-", code.lower()).strip("-")[:20] or "rom"
    return s if SNIP_ID_RE.match(s) else "rom"


def _file_name(sid, key, taken):
    if key.startswith("@"):
        off, size = romart._range_of(key)
        base = "rom_%x_%d.bin" % (off, size)
    else:
        base = re.sub(r"[^A-Za-z0-9_.-]+", "_", key.rsplit("/", 1)[-1])[:60].strip(".") or "file"
    name, k = "raw/%s/%s" % (sid, base), 1
    while name.lower() in taken:
        k += 1
        name = "raw/%s/%d_%s" % (sid, k, base)
    taken.add(name.lower())
    return name


def resources_block(d, files, kind, code, inputs, path):
    """A resources block taking the inputs (file paths or range keys) from this dump, pinned by their sha256, with an
    accept entry that tells this release."""
    table = games_table()
    sid = _slug(code)
    taken, fl, pins = set(), [], {}
    for key in inputs:
        data = files.read_file(key)
        sha = hashlib.sha256(data).hexdigest()
        if key.startswith("@"):
            off, size = romart._range_of(key)
            get = {"offset": off, "size": size}
        else:
            get = {"path": key}
            pins[key] = sha
        fl.append({"name": _file_name(sid, key, taken), "from": sid, "get": get, "sha256": sha})
    ident = getattr(d, "ident", None) or {}
    acc = {"id": "v1", "label": table[code]["name"][:80]}
    if kind == "ps1-disc":
        acc["volume_id"] = ident.get("volume_id", code)
        acc["files"] = pins
    elif kind in ("gba-rom", "nes-rom"):
        acc["game_code"] = ident.get("game_code", code)
        acc["sha256"] = dumps.dump_sha256(d, path)
    elif kind == "nds-rom":
        acc["game_code"] = ident.get("game_code", code)
        plain = {k: v for k, v in pins.items() if not k.startswith("ftc/")}
        if plain:
            acc["files"] = plain
        else:
            acc["sha256"] = dumps.dump_sha256(d, path)
    else:   # (codeless: the recipes' name for the game, the release told by its files' sha256)
        acc["game_code"] = code
        exe = getattr(d, "exe", None)
        if isinstance(exe, str) and kind in dumps.FOLDER_KINDS:
            try:   # (the program first: it tells the release)
                pins = dict({exe: hashlib.sha256(files.read_file(exe)).hexdigest()}, **pins)
            except Exception:  # noqa: BLE001
                pass
        acc["files"] = pins
    if isinstance(acc.get("files"), dict):   # (a release check: a few files are enough, resources.MAX_CHECKS at most)
        acc["files"] = dict(list(acc["files"].items())[:resources.MAX_CHECKS])
    block = {"sources": [{"id": sid, "kind": kind, "label": (table[code]["name"] + " (your own copy)")[:80],
                          "accept": [acc]}], "files": fl, "make": []}
    try:
        resources.parse(block)
    except resources.ResourceError as e:
        raise BrowseError("the resources block for this source: %s" % e) from None
    return block


def _sprite_params(code, spec, frames, palette, name, per_frame):
    frames = [int(n) for n in frames]
    _need(1 <= len(frames) <= 256, "pick 1 to 256 frames")
    pals, out_frames = [], []
    for n in frames:
        p = n if per_frame else palette
        if p not in pals:
            pals.append(p)
        out_frames.append({"src": "s", "frame": n, "palette": pals.index(p)})
    _need(len(pals) <= 256, "at most 256 palettes")
    return {"rom": code, "sources": {"s": spec}, "template": dict(TEMPLATE),
            "sprites": [{"opd": "p_%s.opd" % name, "pages": "f_%s" % name, "col": "c_%s.col" % name,
                         "to": "package:data/%s/" % name, "pack": "rows",
                         "palettes": [{"src": "s", "index": p} for p in pals], "frames": out_frames}]}


def snippet(req):
    """A ready mod fragment for the picked item: {fragment: {needs, resources, make | overlay}, text, notes}."""
    sid, member, code = req.get("source"), int(req.get("member", -1)), req.get("code")
    what = req.get("what")
    g = games_table().get(code)
    _need(g is not None, "unknown game")
    s = _source(sid)
    notes = []
    with _LOCK:
        d, files = _opened(sid, member)
        if what == "sprite":
            _need("sprite" in g["has"], "this game has no sprite reader")
            name = str(req.get("name") or "art").lower()
            _need(NAME_RE.match(name), "the name: a letter, then up to 4 letters or digits (p_<name>.opd)")
            spec = resolve(req.get("spec"), files)
            params = _sprite_params(code, spec, req.get("frames") or [], int(req.get("palette") or 0), name,
                                    spec.get("palette") == "cell")
            try:
                parsed = romart.parse(params)
                rs = romart.rom_spec(parsed)
            except romart.RomArtError as e:
                raise BrowseError(str(e)) from None
            block = resources_block(d, files, s["kind"], code, rs["inputs"], s["path"])
            key = "data/%s/" % name   # (its folder: every file the recipe makes, the pages and the palette too)
            frag = {"needs": ["resources", "packages", rs["capability"]], "resources": block,
                    "make": {key: {"kind": "rom-sprite", "params": params}}}
            notes.append("A package's make entry: the sprite is made in the mod's package (data/%s/). The template is "
                         "a HoD sprite whose headers the new one keeps (ROM_ART_RECIPES.md 2.3)." % name)
        elif what == "sound":
            _need("sound" in g["has"], "this game has no sound reader")
            items = req.get("sounds") or ([req["spec"]] if req.get("spec") else [])
            _need(1 <= len(items) <= romsound.MAX_SOUNDS, "pick 1 to %d sounds" % romsound.MAX_SOUNDS)
            bank = str(req.get("name") or "VX_MYSOUNDS")
            _need(romsound.NAME_RE.match(bank), "the bank's name: letters, digits or _ (VX_...)")
            sounds, cues = {}, []
            for i, sp in enumerate(items):
                n = "s%d" % (i + 1)
                sounds[n] = sp
                cues.append({"name": "%s_%d" % (bank, i + 1) if not bank.startswith("VX_") else
                             "%s_%02d" % (bank, i + 1), "sound": n})
            params = {"rom": code, "sounds": sounds, "banks": [{"name": bank, "to": "package:data/sound/",
                                                                 "cues": cues}]}
            if any(sp.get("format") == "m4a-song" for sp in items if isinstance(sp, dict)):
                params["rate"] = 22050
            try:
                parsed = romsound.parse(params)
                rs = romsound.rom_spec(parsed)
            except romsound.RomSoundError as e:
                raise BrowseError(str(e)) from None
            block = resources_block(d, files, s["kind"], code, rs["inputs"], s["path"])
            frag = {"needs": ["resources", "packages", rs["capability"]], "resources": block,
                    "make": {"data/sound/%s%s" % (bank, ext): {"kind": "rom-sound", "params": params}
                             for ext in (".xsb", ".xwb")}}   # (one run makes both; two banks may share the folder)
            notes.append("A package's make entry: the bank %s (.xsb, .xwb) is made in the mod's package's "
                         "data/sound/; a mod's code plays its cues by name." % bank)
        elif what == "icon":
            _need("icon" in g["has"], "this game has no icon reader")
            sheet = req.get("sheet") or "sub"
            cell = int(req.get("cell", 0))
            p = _parse_icon(code, req.get("spec"), sheet, cell)
            params = {"rom": code, "sheet": sheet, "icons": [dict(req.get("spec"), cell=cell)]}
            try:
                rs = item_icons.rom_spec(p)
            except item_icons.IconError as e:
                raise BrowseError(str(e)) from None
            block = resources_block(d, files, s["kind"], code, rs["inputs"], s["path"])
            target = item_icons.sheet_path(sheet)
            ov = {"id": "icon-%s-%d" % (sheet, cell), "target": target,
                  "build": {"kind": "rom-icon", "output": target.rsplit("/", 1)[-1], "params": params}}
            shas = _icon_shas(p, files, notes)
            if shas:
                ov["expect_sha256"], ov["sha256"] = shas
            frag = {"needs": ["resources", "file-overlay", rs["capability"]], "resources": block, "overlay": ov}
            notes.append("An overlay: the game's %s with the icon in cell %d (pick a free cell; an item shows it "
                         "once a mod points its icon number there)." % (target, cell))
        else:
            raise BrowseError("what is sprite, sound or icon")
    return {"fragment": frag, "text": json.dumps(frag, indent=1), "notes": notes}


def _game_read():
    from hodlib import library
    base = getattr(library, "GAME_DATA", None)

    def read(rel):
        if not base:
            return None
        p = os.path.join(base, "data", *rel.split("/"))
        try:
            with open(p, "rb") as f:
                return f.read()
        except OSError:
            return None
    return read


def _icon_shas(p, files, notes):
    """(expect_sha256, sha256) of the icon overlay: the game's sheet and the sheet with the icon (the game's files
    read, nothing written)."""
    read = _game_read()
    try:
        before = read(item_icons.sheet_path(p["sheet"])[5:])
        if before is None:
            notes.append("The game's files were not found (Settings): fill expect_sha256 and sha256 in yourself.")
            return None
        out = item_icons.run(p, files, read)
    except Exception as e:  # noqa: BLE001
        notes.append("The sheet could not be made here (%s): fill expect_sha256 and sha256 in yourself." % e)
        return None
    after = next(iter(out.values()))
    return hashlib.sha256(before).hexdigest(), hashlib.sha256(after).hexdigest()


# ------------------------------------------------------------------------------------------------ drafts

def drafts():
    out = []
    for did, title, m in _draft_manifests():
        pk = [{"id": p.get("id"), "title": p.get("title", p.get("id"))} for p in m.get("packages") or []
              if isinstance(p, dict)]
        out.append({"id": did, "title": title, "packages": pk})
    return out


def merge_fragment(m, frag, package=None):
    """The mod's manifest with the fragment merged in (a copy): needs, the resources block (a source the mod has for
    the same game is reused), then the make entry in a package or the overlay."""
    m = copy.deepcopy(m)
    _need(isinstance(frag, dict) and isinstance(frag.get("resources"), dict), "not a fragment from this page")
    two = m.get("format_version") == 2   # (format 2 has no "needs" and no packages: a recipe is an "art" entry)
    needs = [] if two else m.setdefault("needs", [])
    for n in frag.get("needs", []):
        if n not in needs:
            needs.append(n)
    res = m.get("resources")
    new = copy.deepcopy(frag["resources"])
    if not isinstance(res, dict):
        m["resources"] = new
        rename = {}
    else:
        res.setdefault("sources", [])
        res.setdefault("files", [])
        res.setdefault("make", [])
        rename = {}
        for s in new["sources"]:
            key = s["accept"][0].get("game_code") or s["accept"][0].get("volume_id")
            same = next((o for o in res["sources"] if o.get("kind") == s["kind"] and any(
                (a.get("game_code") or a.get("volume_id")) == key for a in o.get("accept") or [])), None)
            if same:
                rename[s["id"]] = same["id"]
                acc = next(a for a in same["accept"] if (a.get("game_code") or a.get("volume_id")) == key)
                if isinstance(acc.get("files"), dict) and s["accept"][0].get("files"):
                    for p, sha in s["accept"][0]["files"].items():
                        acc["files"].setdefault(p, sha)
            else:
                ids = {o.get("id") for o in res["sources"]}
                nid, k = s["id"], 1
                while nid in ids:
                    k += 1
                    nid = "%s-%d" % (s["id"][:17], k)
                rename[s["id"]] = nid
                s["id"] = nid
                res["sources"].append(s)
        names = {f.get("name", "").lower() for f in res["files"]}
        for f in new["files"]:
            old_from = f["from"]
            f["from"] = rename.get(old_from, old_from)
            f["name"] = "raw/%s/%s" % (f["from"], f["name"].split("/", 2)[2])
            dup = next((o for o in res["files"] if o.get("from") == f["from"] and o.get("get") == f["get"]), None)
            if dup:
                continue
            k = 1
            base = f["name"]
            while f["name"].lower() in names:
                k += 1
                head, tail = base.rsplit("/", 1)
                f["name"] = "%s/%d_%s" % (head, k, tail)
            names.add(f["name"].lower())
            res["files"].append(f)
    if two:
        arts = m.setdefault("art", [])
        if "make" in frag:
            key, r = next(iter(frag["make"].items()))   # (every entry is of the same run)
            base = re.sub(r"[^a-z0-9]+", "-", os.path.splitext(key.rstrip("/").rpartition("/")[2])[0].lower()).strip("-")
        else:   # (an icon: a 16x16 .png that an item's "icon" names; no sheet and no cell)
            r, base = copy.deepcopy(frag["overlay"]["build"]), "icon"
            r["params"].pop("sheet", None)
            for ic in r["params"]["icons"]:
                ic.pop("cell", None)
        ids = {a.get("id") for a in arts if isinstance(a, dict)}
        aid, k = base, 1
        while aid in ids:
            k += 1
            aid = "%s-%d" % (base, k)
        arts.append({"id": aid, "kind": r["kind"], "params": copy.deepcopy(r["params"])})
        if r["kind"] == "rom-sound":
            m.setdefault("sounds", []).append({"id": aid, "art": aid})
    elif "make" in frag:
        pkgs = [p for p in m.get("packages") or [] if isinstance(p, dict)]
        _need(pkgs, "the mod has no package: add one on the HoD Mods page first (or copy the snippet)")
        pkg = next((p for p in pkgs if p.get("id") == package), pkgs[0]) if package else pkgs[0]
        mk = pkg.setdefault("make", {})
        for k, v in frag["make"].items():
            _need(k not in mk, "the package already makes %s: give the art another name" % k)
            mk[k] = v
    elif "overlay" in frag:
        ovs = m.setdefault("overlays", [])
        ov = copy.deepcopy(frag["overlay"])
        ids = {o.get("id") for o in ovs if isinstance(o, dict)}
        base, k = ov["id"], 1
        while ov["id"] in ids:
            k += 1
            ov["id"] = "%s-%d" % (base, k)
        ovs.append(ov)
    return m


def to_draft(did, frag, package=None):
    from hodlib import modedit
    try:
        d = modedit._draft(did)
    except Exception as e:  # noqa: BLE001  (modedit.EditError: the draft is gone)
        raise BrowseError(str(e)) from None
    with modedit._LOCK:
        try:
            m = json.loads(d.files["hodmod.json"].decode("utf-8"))
        except (KeyError, ValueError, UnicodeDecodeError):
            raise BrowseError("the draft's hodmod.json can't be read") from None
        m2 = merge_fragment(m, frag, package)
        d.files["hodmod.json"] = (json.dumps(m2, indent=1, ensure_ascii=False) + "\n").encode("utf-8")
        d.touch()
    return modedit.check(did)


# ------------------------------------------------------------------------------------------------ routes

def _mv():
    from hodlib import modview
    return modview


def handle_get(h, url, q):
    mv = _mv()
    p = url.path
    g = lambda k: (q.get(k) or [""])[0]   # noqa: E731
    pages = {"/artbrowser": ("artbrowser.html", "text/html; charset=utf-8"),
             "/artbrowser.js": ("artbrowser.js", "text/javascript; charset=utf-8"),
             "/artbrowser.css": ("artbrowser.css", "text/css")}
    if p in pages:
        mv._page_file(h, *pages[p])
        return True
    if not p.startswith("/api/artbrowse/"):
        return False
    try:
        if p == "/api/artbrowse/kinds":
            mv._json(h, {"kinds": kinds()})
        elif p == "/api/artbrowse/sources":
            mv._json(h, {"sources": list_sources()})
        elif p == "/api/artbrowse/games":
            mv._json(h, {"games": games_of(g("source"))})
        elif p == "/api/artbrowse/catalog":
            mv._json(h, catalog(g("source"), int(g("member") or -1), g("code")))
        elif p == "/api/artbrowse/frame":
            mv._send(h, 200, "image/png", frame_png(g("key"), int(g("n") or 0), g("pal")), "no-cache")
        elif p == "/api/artbrowse/drafts":
            mv._json(h, {"drafts": drafts()})
        else:
            h.send_error(404)
    except BrowseError as e:
        mv._json(h, {"error": str(e)}, 400)
    except (OSError, ValueError, KeyError, IndexError, OverflowError, MemoryError, struct.error) as e:
        mv._json(h, {"error": "can't read that: %s" % e}, 400)
    return True


def handle_post(h, url, body):
    mv = _mv()
    p = url.path
    if not p.startswith("/api/artbrowse/"):
        return False
    try:
        req = json.loads(body or b"{}")
        _need(isinstance(req, dict), "a request is an object")
        src = lambda: (req.get("source"), int(req.get("member", -1)), req.get("code"))   # noqa: E731
        if p == "/api/artbrowse/add":
            mv._json(h, {"source": add_source(req.get("kind"), req.get("path"))})
        elif p == "/api/artbrowse/remove":
            remove_source(req.get("id"))
            mv._json(h, {"ok": True})
        elif p == "/api/artbrowse/sprite":
            mv._json(h, open_sprite(*src(), req.get("spec")))
        elif p == "/api/artbrowse/sound":
            mv._send(h, 200, "audio/wav", sound_wav(*src(), req.get("spec")))
        elif p == "/api/artbrowse/icon":
            mv._send(h, 200, "image/png", icon_png(*src(), req.get("spec")))
        elif p == "/api/artbrowse/icon_of_frame":
            with _LOCK:
                _d, files = _opened(req.get("source"), int(req.get("member", -1)))
                spec = resolve(req.get("spec"), files)
                wh = _image_size(files.read_file(spec["file"]))
            mv._json(h, {"spec": icon_spec_of_frame(spec, int(req.get("n", 0)), wh)})
        elif p == "/api/artbrowse/snippet":
            mv._json(h, snippet(req))
        elif p == "/api/artbrowse/to_draft":
            mv._json(h, to_draft(req.get("draft"), req.get("fragment"), req.get("package")))
        else:
            h.send_error(404)
    except BrowseError as e:
        mv._json(h, {"error": str(e)}, 400)
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, OverflowError, MemoryError, struct.error) as e:
        mv._json(h, {"error": "can't read that: %s" % e}, 400)
    return True
