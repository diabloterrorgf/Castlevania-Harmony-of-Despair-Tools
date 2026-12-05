"""ROM art and sound for enemies made from scratch (FROM_SCRATCH_ENEMY_DESIGN.md "ROM art and sound for enemies made
from scratch (design, 2026-12-05)").

An own section may carry a `rom` block: the player's own ROM (or a PC game's folder) through the Mod Loader's resources
machinery (hodlib/resources.py) and romart / romsound sources read from it:

  "rom": {"game": romart game code, "table": picker table id?, "enemy": table enemy id?,
          "resources": a resources block (format 1) with exactly one source, id "rom", of the game's dump kind,
          "sources": {name: romart source dict of a format the game reads}}

Its frames {"rom": {"src", "frame"} | {"src", "anim", "step"}, "palette": k} are drawn here; its library sounds
{"name", "rom": {romsound source}} are decoded here (PCM16 mono 22050 Hz, as enemysounds' WAVs).

The files are kept per PC, never in a package, share pack or .hodenemy:

  <loader data>/enemy-resources/<id>-RESOURCES-<spec hash>/     (resources.Resources' own layout and checks)

<loader data> is the Mod Loader's data folder (tools/modloader/loader_data beside the tools, as customenemies finds
hodmods.json: portable, never %LOCALAPPDATA%, never the game). <id> is the enemy's game name in lower case with "-"
for "_" (DLL_ABCDE -> dll-abcde: the folder names resources.sweep reads), or "table-<table>" for the editor's picker,
which takes a table's files once (the union of its enemies' files) and lends them to an enemy's own folder
(fill_from_table) when they are the same files.
"""
import json
import os
import re
import shutil
import time

FOLDER = "enemy-resources"
SOURCE_ID = "rom"
DATA_DIR = None          # (None: <tools root>/tools/modloader/loader_data; the tests point it elsewhere)
TABLES_DIR = None        # (None: hodlib/rom_enemies; the tests point it elsewhere)
NAME_RE = re.compile(r"[a-z0-9_]{1,16}\Z")          # (a source's name in rom.sources)
TAG_RE = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}\Z")   # (rom.table, rom.enemy, a table's id)
MAX_SOURCES = 8
MAX_BLOCK = 64 << 10     # (the rom block's JSON: it travels in every package and share)
RATE = 22050


class RomError(ValueError):
    pass


class RomNeeded(RomError):
    """This PC's store for the block is not ready (never taken, or damaged). label: the source's label."""

    def __init__(self, label, why=""):
        self.label = label
        super().__init__("pick your %s in the Enemy Maker (Art: From a ROM…)%s" % (label, (" (%s)" % why) if why else ""))


# ---------------------------------------------------------------------- where
def data_dir():
    if DATA_DIR:
        return DATA_DIR
    from .. import library
    return os.path.join(library.ROOT, "tools", "modloader", "loader_data")


def root():
    return os.path.join(data_dir(), FOLDER)


def res_id(name):
    return str(name).lower().replace("_", "-")


def tables_dir():
    return TABLES_DIR or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rom_enemies")


# ---------------------------------------------------------------------- the block
def clean(r, label="it"):
    """A rom block checked: -> the block as given (a JSON copy, so its spec hash is the author's). Raises RomError."""
    from .. import resources, romart
    if not isinstance(r, dict) or set(r) - {"game", "table", "enemy", "resources", "sources"}:
        raise RomError("%s: its ROM block is {game, table?, enemy?, resources, sources}" % label)
    try:
        r = json.loads(json.dumps(r))
        size = len(json.dumps(r, separators=(",", ":")))
    except (TypeError, ValueError, RecursionError):
        raise RomError("%s: its ROM block is damaged" % label)
    if size > MAX_BLOCK:
        raise RomError("%s: its ROM block is over %d KB" % (label, MAX_BLOCK >> 10))
    game = r.get("game")
    if not isinstance(game, str) or game not in romart.ROMS:
        raise RomError("%s: its ROM is not one the tools read (%s)" % (label, str(game)[:20]))
    for k in ("table", "enemy"):
        if r.get(k) is not None and not (isinstance(r[k], str) and TAG_RE.match(r[k])):
            raise RomError("%s: its ROM block's %s is damaged" % (label, k))
    try:
        spec = resources.parse(r.get("resources"))
    except resources.ResourceError as ex:
        raise RomError("%s: its ROM block's resources: %s" % (label, ex))
    if len(spec["sources"]) != 1 or spec["sources"][0]["id"] != SOURCE_ID:
        raise RomError("%s: its ROM block's resources name exactly one source, \"%s\"" % (label, SOURCE_ID))
    if spec["sources"][0]["kind"] != romart.ROMS[game]["source"]:
        raise RomError("%s: its ROM block's source is a %s, %s is a %s" % (
            label, spec["sources"][0]["kind"], game, romart.ROMS[game]["source"]))
    srcs = r.get("sources")
    if not isinstance(srcs, dict) or not 1 <= len(srcs) <= MAX_SOURCES or \
            not all(isinstance(k, str) and NAME_RE.match(k) for k in srcs):
        raise RomError("%s: its ROM block names 1 to %d sources (a-z, 0-9, _)" % (label, MAX_SOURCES))
    parsed = {}
    for k, s in srcs.items():
        try:
            parsed[k] = romart._source(k, s, game, False)
        except romart.RomArtError as ex:
            raise RomError("%s: its ROM block's %s" % (label, ex))
    _need_inputs(spec, romart.rom_spec({"rom": game, "sources": parsed})["inputs"], label, "its frames")
    return r


def _have(spec):
    from .. import romart
    return {f["get"]["path"] if "path" in f["get"] else romart.range_key(f["get"]["offset"], f["get"]["size"])
            for f in spec["files"] if f["from"] == SOURCE_ID}


def _need_inputs(spec, inputs, label, what):
    have = _have(spec)
    miss = [k for k in inputs if k not in have]
    if miss:
        raise RomError("%s: %s read %s, which its ROM block does not take" % (label, what, ", ".join(miss[:3])))


def parsed_sources(r):
    from .. import romart
    return {k: romart._source(k, s, r["game"], False) for k, s in r["sources"].items()}


def label_of(r):
    """The ROM's label (the resources source's), for "needs your <label>"."""
    s = r["resources"]["sources"][0]
    return str(s.get("label") or s["id"])


def spec_hash(r):
    from .. import resources
    return resources.spec_hash(r["resources"])


def info_of(r, art):
    """own.json's "rom": what the Mod Loader and the chapter's manifest say a player needs."""
    return {"game": r["game"], "label": label_of(r), "spec": spec_hash(r), "art": bool(art)}


# ---------------------------------------------------------------------- sounds
def sound_params(game, specs):
    """romsound params decoding specs [romsound source dict] at enemysounds' format (one bank, never written)."""
    return {"rom": game, "rate": RATE, "channels": 1,
            "sounds": {"s%d" % i: s for i, s in enumerate(specs)},
            "banks": [{"name": "OWNROM", "to": "file:data/sound/",
                       "cues": [{"name": "C%d" % i, "sound": "s%d" % i} for i in range(len(specs))]}]}


def check_sound(r, spec, label="it", what="a sound"):
    """A library sound's "rom" source checked against the enemy's rom block (RomError)."""
    from .. import resources, romsound
    if r is None:
        raise RomError("%s: %s comes from a ROM, but it has no ROM block (Art: From a ROM…)" % (label, what))
    if r["game"] not in romsound.ROMS:
        raise RomError("%s: %s: the tools read no sounds from %s" % (label, what, r["game"]))
    try:
        p = romsound.parse(sound_params(r["game"], [spec]))
    except romsound.RomSoundError as ex:
        raise RomError("%s: %s: %s" % (label, what, ex))
    _need_inputs(resources.parse(r["resources"]), romsound.rom_spec(p)["inputs"], label, what)


def sound_clips(r, specs, rom):
    """[(little-endian PCM16 mono 22050 Hz bytes, frames)] of romsound sources, as enemysounds.read_wav gives a WAV's
    (at most enemysounds.MAX_SECONDS each). rom: reader() over this PC's store. Raises RomError."""
    import sys
    from .. import enemysounds, romsound
    if not specs:
        return []
    try:
        p = romsound.parse(sound_params(r["game"], specs))
        got = romsound.sounds(p, rom)
    except romsound.RomSoundError as ex:
        raise RomError("its ROM sounds could not be decoded (%s)" % ex)
    out = []
    for i in range(len(specs)):
        a = got["s%d" % i][:int(enemysounds.MAX_SECONDS * RATE)]
        if not len(a):
            raise RomError("its ROM sound %d is empty" % i)
        if sys.byteorder != "little":
            a.byteswap()
        out.append((a.tobytes(), len(a)))
    return out


# ---------------------------------------------------------------------- the store
def resources_for(r, rid):
    from .. import resources
    return resources.Resources(root(), rid, r["resources"])


def resources_of(own):
    return resources_for(own["rom"], res_id(own["name"]))


def status(own, deep=False):
    """resources.Resources.status of the enemy's folder (filled from the picker's table first when it can be)."""
    fill_from_table(own)
    return resources_of(own).status(deep)


def take(own, dump_path, progress=None, cancel=None):
    """Take the ROM's files the block names from the player's dump into this PC's store (Resources.extract). Raises
    RomError naming what the dump is."""
    from .. import resources
    try:
        return resources_of(own).extract(SOURCE_ID, dump_path, progress, cancel)
    except resources.ResourceError as ex:
        raise RomError(str(ex))


def reader(own):
    """A `rom` romart / romsound sources accept (read_file over the taken files and ranges), from this PC's store.
    Raises RomNeeded when it is not ready."""
    from .. import resrecipes
    r = own["rom"]
    st = status(own)
    if not st["ready"]:
        raise RomNeeded(label_of(r), "not taken on this PC" if st["sources"][0]["state"] == "missing" else "damaged")
    return resrecipes.ResourceFiles(resources_of(own).reader(), SOURCE_ID)


def ready(own):
    try:
        return status(own)["ready"]
    except (OSError, ValueError):
        return False


def fill_from_table(own):
    """When the enemy's folder is not ready and the picker's table folder (rom.table) is, with the same files (name,
    where they come from, sha256) and the variant one of the block's: copy them in and record them as Resources.extract
    does. Never raises; -> whether it filled."""
    r = own.get("rom")
    if not r or not r.get("table") or not TAG_RE.match(str(r.get("table"))):
        return False
    try:
        mine = resources_of(own)
        if mine.status()["ready"]:
            return False
        path = os.path.join(tables_dir(), r["table"] + ".json")
        table = load_table(path)
        theirs = resources_for(table_rom(table), "table-" + table["id"])
        st = theirs.status()
        if not st["ready"]:
            return False
        variant = st["sources"][0]["variant"]
        if variant not in {a["id"] for a in mine.spec["sources"][0]["accept"]}:
            return False
        have = {(json.dumps(f["get"], sort_keys=True), sha): f["name"] for f, sha in theirs.files_for(SOURCE_ID, variant)}
        rd = theirs.reader()
        made = {}
        stage = mine.folder + ".partial-" + SOURCE_ID
        shutil.rmtree(stage, ignore_errors=True)
        for f, sha in mine.files_for(SOURCE_ID, variant):
            n = have.get((json.dumps(f["get"], sort_keys=True), sha))
            if n is None:
                shutil.rmtree(stage, ignore_errors=True)
                return False
            b = rd.read(n)   # (sha256-checked)
            p = os.path.join(stage, *f["name"].split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as fh:
                fh.write(b)
            made[f["name"]] = {"sha256": sha, "size": len(b)}
        os.makedirs(mine.folder, exist_ok=True)
        for name in made:
            dst = os.path.join(mine.folder, *name.split("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            os.replace(os.path.join(stage, *name.split("/")), dst)
        shutil.rmtree(stage, ignore_errors=True)
        from .. import resources
        rec = {"format": resources.FORMAT, "version": resources.FORMAT_VERSION, "mod": mine.mod_id, "spec": mine.hash,
               "sources": {SOURCE_ID: {"variant": variant, "found": st["sources"][0].get("found"), "files": made,
                                       "when": time.strftime("%Y-%m-%d %H:%M:%S")}}}
        resources._write_json(os.path.join(mine.folder, "resources.json"), rec)
        return mine.status()["ready"]
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        return False


# ---------------------------------------------------------------------- drawing
def open_sources(own, rom=None):
    """romart's opened sources of the block: {name: source with image(n, flips) and palette(i)}. Raises RomNeeded /
    RomError."""
    from .. import romart
    r = own["rom"]
    rom = rom or reader(own)
    try:
        return romart._open_sources(parsed_sources(r), rom, {}, r["game"])
    except (romart.RomArtError, ValueError) as ex:
        if isinstance(ex, RomError):
            raise
        raise RomError("its ROM frames can't be read (%s)" % ex)


def draw(srcs, ref, palette):
    """(RGBA uint8 array h x w x 4, pivot (x, y)) of a source frame composed into one picture (flips applied) in
    palette `palette`: index 0 transparent, 5-bit colours expanded as the .col writer's pictures are (v * 255 // 31).
    The pivot is the source frame's origin in the picture. Raises RomError."""
    import numpy as np
    from .. import romart
    src = srcs.get(ref["src"])
    if src is None:
        raise RomError("no ROM source %s" % ref["src"])
    try:
        n = src.anim_frame(ref["anim"], ref["step"]) if "anim" in ref else ref["frame"]
        x, y, w, h, px = src.image(n, True)
        pal = src.palette(palette)
    except (romart.RomArtError, ValueError, IndexError, AttributeError) as ex:
        raise RomError("ROM frame %s: %s" % (_ref_text(ref), ex))
    if not w or not h:
        raise RomError("ROM frame %s draws nothing" % _ref_text(ref))
    lut = np.zeros((256, 4), np.uint8)
    for i, c in enumerate(list(pal)[:16]):
        if i:
            lut[i] = [v * 255 // 31 for v in tuple(c)[:3]] + [255]
    idx = np.asarray(px, np.uint8).reshape(h, w)
    return np.ascontiguousarray(lut[idx]), (-x, -y)


def _ref_text(ref):
    return "%s %s" % (ref["src"], ("anim %d step %d" % (ref["anim"], ref["step"])) if "anim" in ref else ref["frame"])


# ---------------------------------------------------------------------- picker tables (hodlib/rom_enemies/*.json)
def load_table(path):
    """A picker table: {"id" (its file name), "game", "label", "kind", "accept", "enemies": [...]}. Raises RomError."""
    from .. import safejson
    try:
        with open(path, encoding="utf-8") as f:
            t = safejson.load(f)
    except (OSError, ValueError) as ex:
        raise RomError("the ROM table %s can't be read (%s)" % (os.path.basename(path), ex))
    if not isinstance(t, dict) or not isinstance(t.get("enemies"), list) or not isinstance(t.get("accept"), list):
        raise RomError("the ROM table %s is damaged" % os.path.basename(path))
    t = dict(t, id=os.path.splitext(os.path.basename(path))[0])
    if not TAG_RE.match(t["id"]):
        raise RomError("the ROM table %s has a bad name" % os.path.basename(path))
    return t


def tables():
    """[(table id, path)] of the shipped tables."""
    d = tables_dir()
    out = []
    for fn in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if fn.lower().endswith(".json") and TAG_RE.match(fn[:-5]):
            out.append((fn[:-5], os.path.join(d, fn)))
    return out


def table(tid):
    if not isinstance(tid, str) or not TAG_RE.match(tid):
        raise RomError("no such ROM table")
    p = os.path.join(tables_dir(), tid + ".json")
    if not os.path.isfile(p):
        raise RomError("no ROM table %s" % tid)
    return load_table(p)


def _files_of(entries):
    return [dict({k: v for k, v in f.items() if k != "from"}, **{"from": SOURCE_ID}) for f in entries or ()]


def _source_block(t, files):
    return {"sources": [{"id": SOURCE_ID, "label": t.get("label") or t["game"], "kind": t.get("kind"), "required": True,
                         "accept": t["accept"]}], "files": files, "make": []}


def table_rom(t):
    """The rom block of a whole table (every enemy's files and the sounds' files, once): what the picker takes."""
    files, seen = [], set()
    for e in t["enemies"] + [{"files": table_sounds(t)["files"]}]:
        for f in _files_of(e.get("files")):
            if f.get("name") not in seen:
                seen.add(f.get("name"))
                files.append(f)
    return {"game": t["game"], "table": t["id"], "resources": _source_block(t, files), "sources": {}}


def enemy_rom(t, e):
    """The rom block an enemy of a table gives an own section (only its files and sources)."""
    return {"game": t["game"], "table": t["id"], "enemy": e["id"],
            "resources": _source_block(t, _files_of(e.get("files"))), "sources": dict(e.get("sources") or {})}


def table_enemy(t, eid):
    e = next((x for x in t["enemies"] if isinstance(x, dict) and x.get("id") == eid), None)
    if e is None:
        raise RomError("the ROM table %s has no enemy %s" % (t["id"], eid))
    return e


def table_status(t, deep=False):
    return resources_for(table_rom(t), "table-" + t["id"]).status(deep)


def take_table(t, dump_path, progress=None, cancel=None):
    from .. import resources
    try:
        return resources_for(table_rom(t), "table-" + t["id"]).extract(SOURCE_ID, dump_path, progress, cancel)
    except resources.ResourceError as ex:
        raise RomError(str(ex))


def table_reader(t):
    from .. import resrecipes
    res = resources_for(table_rom(t), "table-" + t["id"])
    if not res.status()["ready"]:
        raise RomNeeded(t.get("label") or t["game"], "not taken on this PC")
    return resrecipes.ResourceFiles(res.reader(), SOURCE_ID)


# ---------------------------------------------------------------------- picker sounds (a table's "sounds")
def table_sounds(t):
    """A table's sounds an author may add: {"format": "m4a-song", "songs": n, "files"} (any song number below n),
    {"format": "sdat-strm", "sdat", "strm": [names], "files"} or {"format": "j2me-midi", "midi": [resource numbers],
    "files"} ({} files when the table lists none)."""
    s = t.get("sounds")
    if not isinstance(s, dict) or s.get("format") not in ("m4a-song", "sdat-strm", "j2me-midi") or \
            not isinstance(s.get("files"), list):
        return {"format": None, "files": []}
    return s


def sound_spec(t, pick, seconds=None):
    """The romsound source of a table sound: pick is a song number (m4a-song), a stream name (sdat-strm) or a MIDI
    file's resource number (j2me-midi, as a string). Raises
    RomError when the table has no such sound."""
    s = table_sounds(t)
    out = {"format": s["format"]}
    if s["format"] == "m4a-song":
        if isinstance(pick, bool) or not isinstance(pick, int) or not 0 <= pick < int(s.get("songs") or 0):
            raise RomError("%s has songs 0 to %d" % (t.get("label") or t["game"], int(s.get("songs") or 0) - 1))
        out["song"] = pick
    elif s["format"] == "sdat-strm":
        if not isinstance(pick, str) or pick not in (s.get("strm") or ()):
            raise RomError("%s has no sound %s" % (t.get("label") or t["game"], str(pick)[:40]))
        out.update(sdat=s["sdat"], strm=pick)
    elif s["format"] == "j2me-midi":
        if not isinstance(pick, str) or pick not in (s.get("midi") or ()):
            raise RomError("%s has no MIDI %s" % (t.get("label") or t["game"], str(pick)[:40]))
        out["file"] = pick
    else:
        raise RomError("the tools list no sounds of %s" % (t.get("label") or t["game"]))
    if seconds is not None:
        out["seconds"] = seconds
    return out


def with_sound_files(r, t, spec):
    """The enemy's rom block (from table t) with the files a table sound reads added (its spec hash changes)."""
    from .. import romsound
    if r.get("table") != t["id"]:
        raise RomError("its ROM block is from another ROM (%s): use a sound of that one" % label_of(r))
    have = _have(r["resources"])
    try:
        need = romsound.rom_spec(romsound.parse(sound_params(r["game"], [spec])))["inputs"]
    except romsound.RomSoundError as ex:
        raise RomError(str(ex))
    add = [f for f in _files_of(table_sounds(t)["files"])
           if (f["get"].get("path") or "") in need and f["get"].get("path") not in have]
    if not add:
        return r
    res = dict(r["resources"], files=list(r["resources"]["files"]) + add)
    return dict(r, resources=res)


def sound_wav(t, spec):
    """A table sound decoded from this PC's table store as WAV bytes (PCM16 mono 22050 Hz), for listening in the
    editor. Raises RomNeeded / RomError."""
    import struct
    pcm, n = sound_clips(table_rom(t), [spec], table_reader(t))[0]
    return b"RIFF" + struct.pack("<I4s4sIHHIIHH4sI", 36 + len(pcm), b"WAVE", b"fmt ", 16, 1, 1, RATE, RATE * 2, 2, 16,
                                 b"data", len(pcm)) + pcm


# ---------------------------------------------------------------------- a chapter's needs (the Mod Loader)
_PACK_CACHE = {}


def pack_needs(path):
    """The enemies of a .hodchapter (its custom enemy recipe) whose art or sounds come from the player's ROM: [{"enemy":
    its game name, "title", "label": the ROM's label, "kind": its dump kind, "own": its own section}] (cached by the
    file's size and time). A damaged own section is left out (installing it says why)."""
    import zipfile
    from .. import customenemies, safejson
    from . import ownedit, ownkind
    try:
        st = os.stat(path)
        key = (os.path.abspath(path), st.st_size, st.st_mtime_ns)
    except OSError:
        return []
    if key in _PACK_CACHE:
        return _PACK_CACHE[key]
    out = []
    try:
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            rec = "package/" + customenemies.RECIPE
            r = safejson.loads(z.read(rec).decode("utf-8")) if rec in names else {}
            builds = {}   # (a built chapter's recipe holds only the summary {game, label, spec, art}: the ROM block
            # itself is its build's own.json "rebuild" record, package/data/enemy/own/<name lower-case>/own.json)
            for e in (r.get("enemies") or []) if isinstance(r, dict) else []:
                if isinstance(e, dict) and isinstance(e.get("own"), dict) and isinstance(e["own"].get("rom"), dict):
                    j = "package/%s/%s/own.json" % (ownkind.STAGE_DIR, str(e["own"].get("name", "")).lower())
                    if j in names:
                        builds[j] = safejson.loads(z.read(j).decode("utf-8"))
        for e in (r.get("enemies") or []) if isinstance(r, dict) else []:
            if not (isinstance(e, dict) and isinstance(e.get("own"), dict) and isinstance(e["own"].get("rom"), dict)):
                continue
            o = e["own"]
            if "resources" not in o["rom"]:   # (the summary: the build's rebuild record)
                b = builds.get("package/%s/%s/own.json" % (ownkind.STAGE_DIR, str(o.get("name", "")).lower()))
                rb = b.get("rebuild") if isinstance(b, dict) else None
                o = rb.get("own") if isinstance(rb, dict) else None
                if not (isinstance(o, dict) and isinstance(o.get("rom"), dict)):
                    continue
            try:
                own = ownedit.validate(o, str(e.get("name") or "it")[:40])
            except (ownedit.OwnEditError, ValueError, TypeError):
                continue
            src = own["rom"]["resources"]["sources"][0]
            out.append({"enemy": own["name"], "title": str(e.get("name") or own["name"])[:80], "label": label_of(own["rom"]),
                        "kind": src.get("kind"), "own": own})
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile, RecursionError):
        out = []
    if len(_PACK_CACHE) > 64:
        _PACK_CACHE.clear()
    _PACK_CACHE[key] = out
    return out


def pack_status(path):
    """pack_needs with this PC's state: [{"enemy", "title", "label", "kind", "ready"}]."""
    return [{k: v for k, v in n.items() if k != "own"} | {"ready": ready(n["own"])} for n in pack_needs(path)]


def pack_refusal(path, title):
    """Why a chapter can't be installed yet (an enemy's ROM is not on this PC), or None."""
    miss = [n for n in pack_status(path) if not n["ready"]]
    if not miss:
        return None
    labels = sorted({n["label"] for n in miss})
    return "%s needs your %s for %s: choose %s with \"Choose your copy…\" on its card first" % (
        title, " and ".join(labels), ", ".join(sorted({n["title"] for n in miss})), "them" if len(labels) > 1 else "it")
