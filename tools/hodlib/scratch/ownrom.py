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

A game linked in Settings > Your games (hodlib/gamelibrary.py) is never asked for: whatever needs an enemy's files takes them
from the linked copy by itself (take_linked: a chapter's Install, a build, a picture in the editor). KEPT goes before it.
"""
import errno
import hashlib
import json
import os
import re
import shutil
import threading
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
KEPT = None              # (None: each enemy's files are taken into a folder of its own. The phone's app: the folder with the player's
#                          own ROMs, whole, one for each game and read where it lies: a "kept ROM" below)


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


# ---------------------------------------------------------------------- a kept ROM (KEPT)
GAME_RE = re.compile(r"[A-Z0-9_]{1,12}(?:-[A-Z0-9]{1,8}){0,2}\Z")
KEPT_KINDS = ("gba-rom", "nds-rom", "nes-rom", "ps1-disc", "pc98-hdi", "j2me-jar")     # (what is one file; the others are a PC game's whole folder)
KEPT_CACHE = 24 << 20    # (what stays in memory of the files read out of one: a GBA ROM is one file, asked for again and again)
_KEPT = {}               # {path: _Kept}


class _Kept:
    """One kept ROM, open. read(get, sha): the bytes one of a block's files names, checked against its sha256."""

    def __init__(self, path, kind):
        from .. import dumps
        self.dump, self.stamp = dumps.open_dump(path, kind), _stamp(path)
        self.files, self.size, self.fits, whole = {}, 0, {}, []
        if not hasattr(self.dump, "content_sha256"):      # (an NES ROM has its own: its body's)
            self.dump.content_sha256 = lambda: whole[0] if whole else (whole.append(dumps.file_sha256(path)), whole[0])[1]      # (dumps.dump_sha256 asks for it: once, not for every enemy)

    def read(self, get, sha):
        import hashlib
        from .. import dumps
        if sha in self.files:
            return self.files[sha]
        try:
            data = self.dump.read_file(get["path"]) if "path" in get else self.dump.read_range(get["offset"], get["size"])
        except (dumps.DumpError, OSError, OverflowError) as ex:
            raise RomError(str(ex))
        if hashlib.sha256(data).hexdigest() != sha:
            raise RomError("%s is another one in this copy" % (get.get("path") or "a part of the ROM"))
        if self.size + len(data) > KEPT_CACHE:
            self.files, self.size = {}, 0
        if len(data) <= KEPT_CACHE:
            self.files[sha], self.size = data, self.size + len(data)
        return data


class _KeptFiles:
    """reader() over a kept ROM: what one enemy's block names, by the converters' keys (resrecipes.ResourceFiles)."""

    def __init__(self, kept, files):
        self.kept, self.names = kept, files

    def _one(self, key):
        if key not in self.names:
            raise RomError("this enemy takes no %s from that ROM" % key)
        return self.names[key]

    def read_file(self, key):
        return self.kept.read(*self._one(key))

    def sha256(self, key):
        return self._one(key)[1]

    def program_shas(self):
        return []


def _stamp(path):
    st = os.stat(path)
    return st.st_size, st.st_mtime_ns


def kept_path(game):
    if not GAME_RE.match(str(game)):
        raise RomError("no game has the code %s" % str(game)[:20])
    return os.path.join(KEPT, game + ".rom")


def _close_kept(path):
    old = _KEPT.pop(path, None)
    if old:
        old.dump.close()
    import sys
    tiles = sys.modules.get(__package__.rpartition(".")[0] + ".romtiles")      # (it keeps the one it draws from open)
    if tiles:
        tiles.close(path)


def _opened(path, kind):
    if path not in _KEPT or _KEPT[path].stamp != _stamp(path):
        _close_kept(path)
        _KEPT[path] = _Kept(path, kind)
    return _KEPT[path]


def _open_kept(own):
    """-> _Kept of the enemy's game. Raises RomNeeded."""
    r = own["rom"]
    try:
        return _opened(kept_path(r["game"]), r["resources"]["sources"][0].get("kind"))
    except FileNotFoundError:
        raise RomNeeded(label_of(r), "not taken on this device") from None
    except (OSError, ValueError) as ex:
        raise RomNeeded(label_of(r), "damaged: %s" % ex) from None


def _fits(kept, own, path):
    """What the enemy's block names, found in the open ROM: {key: (get, sha256)}. Raises RomError for another game's ROM or a changed one."""
    from .. import resources, romart
    h = spec_hash(own["rom"])
    if h not in kept.fits:
        spec = resources.parse(own["rom"]["resources"])
        try:
            variant = resources._variant(spec["sources"][0], kept.dump, path)
        except resources.ResourceError as ex:
            raise RomError(str(ex))
        if not variant:
            raise RomError("another ROM")
        names = {}
        for f in spec["files"]:
            sha = f["sha256"].get(variant) if isinstance(f["sha256"], dict) else f["sha256"]
            if f["from"] == SOURCE_ID and sha:
                g = f["get"]
                kept.read(g, sha)
                names[g["path"] if "path" in g else romart.range_key(g["offset"], g["size"])] = (g, sha)
        kept.fits[h] = names
    return kept.fits[h]


def kept_reader(own):
    kept = _open_kept(own)
    try:
        return _KeptFiles(kept, _fits(kept, own, kept_path(own["rom"]["game"])))
    except RomError as ex:
        raise RomNeeded(label_of(own["rom"]), str(ex)) from None


def game_name(label):
    """A source's label as the name of the game: "your own copy of ..."."""
    return re.sub(r" (ROM|disc|(PC-98 )?hard-disk image|\.jar)\Z", "", str(label))


class Need:
    """What a mod, a level or an enemy asks of one kept copy. codes: the games that do (another release is another code); check(kept, path):
    whether everything it takes is in that open copy -> the code it is kept under. Raises RomError. key: tells it from other needs (kept_for asks once)."""

    def __init__(self, label, kind, codes, check, key):
        self.key = key
        self.label, self.kind, self.codes, self.check = game_name(label), kind, set(codes), check


def need_of(own):
    """An enemy's."""
    r = own["rom"]

    def check(kept, path):
        _fits(kept, own, path)
        return r["game"]
    accept = r["resources"]["sources"][0].get("accept") or ()
    return Need(label_of(r), r["resources"]["sources"][0].get("kind"), {r["game"]} | {a.get("game_code") or a.get("volume_id") for a in accept} - {None}, check, ("enemy", spec_hash(r)))


def tiles_need(code, recipes):
    """A level's tiles and far background from one game (hodlib/romtiles.py)."""
    from .. import romtiles

    def check(kept, path):
        try:
            romtiles.fits(code, kept.dump, recipes)
        except romtiles.RomTilesError as ex:
            raise RomError(str(ex)) from None
        return code
    return Need(romtiles.GAMES[code]["name"], romtiles.GAMES[code]["kind"], {code}, check, ("tiles", json.dumps([code, recipes], sort_keys=True)))


def music_need(code, name):
    """A soundtrack's (hodlib/musicpack.py). Its tracks say for themselves when a release makes them sound different."""
    from .. import rommusic

    def check(_kept, path):
        try:
            with rommusic.open_rom(path, code):
                return code
        except rommusic.RomMusicError as ex:
            raise RomError(str(ex)) from None
    return Need(name, rommusic.rom_kind(code), {code}, check, ("music", code))


def _source_key(source):
    return "volume_id" if source["kind"] == "ps1-disc" else "game_code"


def source_need(spec, source):
    """A mod's: one source of its parsed resources block, with every file it takes from it."""
    from .. import dumps, resources
    key = _source_key(source)

    def check(kept, path):
        try:
            variant = resources._variant(source, kept.dump, path)
            if not variant:
                raise RomError("another ROM")
            accept = next(a for a in source["accept"] if a["id"] == variant)
            for f in spec["files"]:
                sha = f["sha256"].get(variant) if isinstance(f["sha256"], dict) else f["sha256"]
                if f["from"] == source["id"] and sha:
                    g = f["get"]
                    data = resources.read_in(kept.dump, accept, g["path"], sha) if "path" in g else kept.dump.read_range(g["offset"], g["size"])
                    if hashlib.sha256(data).hexdigest() != sha:
                        raise RomError("%s is another one in this copy" % (g.get("path") or "a part of it"))
        except (dumps.DumpError, resources.ResourceError, OverflowError) as ex:
            raise RomError(str(ex)) from None
        code = accept[key] or kept.dump.ident.get(key) or ""
        if GAME_RE.match(code):
            return code
        return "GAME-" + hashlib.sha256(json.dumps([accept["sha256"], accept["files"]], sort_keys=True).encode()).hexdigest()[:8].upper()
    return Need(source["label"], source["kind"], {a[key] for a in source["accept"]} if all(a[key] for a in source["accept"]) else (), check,
                ("mod", json.dumps([source, spec["files"]], sort_keys=True)))


def kept_for(need):
    """The path of the kept copy that does for this need, or None. Looked through once for each copy and need."""
    # (no codes: a mod that names its game by the file's sha256 alone. Every copy here is looked at)
    for code in sorted(c for c in need.codes or kept_roms() if GAME_RE.match(c)) if KEPT and need.kind in KEPT_KINDS else []:
        path = kept_path(code)
        try:
            kept = _opened(path, need.kind)
            if need.key not in kept.fits:
                try:
                    need.check(kept, path)
                    kept.fits[need.key] = True
                except RomError:
                    kept.fits[need.key] = False
            if kept.fits[need.key]:
                return path
        except (OSError, ValueError):      # (not here, or damaged: it asks for the file)
            continue
    return None


def keep(needs, path, progress=None, cancel=None):
    """The player's copy for these needs (Need, or enemies' own sections), all of one game, becomes the kept one: moved here (out of a zip: copied)
    once everything they take was found in it. The one that was there stays when this one doesn't do. -> the code it is kept under.
    Raises RomError in words that name the copy they need."""
    from .. import dumps
    needs = [n if isinstance(n, Need) else need_of(n) for n in needs]
    label, kind = needs[0].label, needs[0].kind
    if kind not in KEPT_KINDS:
        raise RomError("%s can't be used on this device" % label)
    os.makedirs(KEPT, exist_ok=True)
    new = tmp = None
    if path.lower().endswith(".cue"):
        raise RomError("this .cue file only lists the disc's tracks. For %s choose the .bin file beside it (the first one, if there are several)" % label)
    try:
        try:
            tmp = dumps.unpacked_rom(path, kind, KEPT, progress, cancel)
            new = _Kept(tmp or path, kind)
        except (OSError, ValueError) as ex:
            if cancel and cancel():
                raise RomError("stopped") from None
            if isinstance(ex, dumps.DumpError) and "could not be written in" in str(ex):      # (dumps._temp_error, unpacking a zip)
                raise OSError(errno.ENOSPC, "No space left on device") from None
            if isinstance(ex, OSError) and not isinstance(ex, ValueError):
                raise
            raise RomError("this file is not your copy of %s: %s" % (label, str(ex).replace("the Mod Loader", "this app"))) from None
        try:
            to = kept_path([n.check(new, tmp or path) for n in needs][0])
        except RomError:
            code = {c for n in needs for c in n.codes}
            raise RomError("this file is %s, %s. It needs %s" % (new.dump.label, "but not as the game was sold: it was changed, translated or damaged"
                                                                 if {new.dump.ident.get("game_code"), new.dump.ident.get("volume_id")} & code else "another game or edition", label)) from None
        new.dump.close()
        _close_kept(to)
        shutil.move(tmp or path, to + ".new")      # (the app's copy may lie on another disk part)
        os.replace(to + ".new", to)
        tmp = None
        return os.path.basename(to)[:-4]
    finally:
        if new:
            new.dump.close()
        if tmp and os.path.exists(tmp):
            os.remove(tmp)


def kept_roms():
    """{game code: bytes} of the kept ROMs."""
    out = {}
    for f in sorted(os.listdir(KEPT)) if os.path.isdir(KEPT) else []:
        if f.endswith(".rom") and GAME_RE.match(f[:-4]):
            out[f[:-4]] = os.path.getsize(os.path.join(KEPT, f))
    return out


def drop_kept(game):
    """The kept ROM goes. -> whether there was one."""
    path = kept_path(game)
    _close_kept(path)
    try:
        os.remove(path)
        return True
    except FileNotFoundError:
        return False


def sweep_kept():
    """What a keep() that was cut off left."""
    for f in os.listdir(KEPT) if os.path.isdir(KEPT) else []:
        if not (f.endswith(".rom") and GAME_RE.match(f[:-4])):
            os.remove(os.path.join(KEPT, f))


# ---------------------------------------------------------------------- each enemy's own folder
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
    if KEPT:
        return kept_reader(own)
    r = own["rom"]
    st = status(own)
    if not st["ready"] and own.get("name"):
        take_linked([own])
        st = status(own)
    if not st["ready"]:
        raise RomNeeded(label_of(r), "not taken on this PC" if st["sources"][0]["state"] == "missing" else "damaged")
    return resrecipes.ResourceFiles(resources_of(own).reader(), SOURCE_ID)


def ready(own):
    if KEPT:
        try:
            return bool(kept_reader(own))
        except RomError:
            return False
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


# ---------------------------------------------------------------------- the linked copies (Settings > Your games)
_TAKING = threading.RLock()
_REFUSED = {}            # {(the block's spec hash, a linked file, its size and time): "changed" | "unread"}
NOW = {}                 # (what take_linked is doing, for a page that waits: {"text", "done", "total"}, or empty)


def _library():
    from .. import gamelibrary
    return gamelibrary.of(DATA_DIR)


def _codes(own):
    from .. import gamelibrary, resources
    src = resources.parse(own["rom"]["resources"])["sources"][0]
    return gamelibrary.Library.accept_codes(src), src["kind"], all(a["sha256"] for a in src["accept"])


def _refused_key(own, path):
    try:
        return spec_hash(own["rom"]), os.path.normcase(path), _stamp(path)
    except OSError:
        return None


def _readable(path):
    try:
        with open(path, "rb") as f:
            return bool(f.read(1))
    except OSError:
        return False


def _linked(own, lib, files):
    """(the linked file its Install will take from or "", in plain words why the linked ones don't do or "")."""
    codes, kind, whole = _codes(own)
    fit, rest = lib.rom_files(codes, kind, files)
    bad = []
    for e in fit:
        changed = whole and any(g["code"] in codes and g["exact"] is False for g in e["games"] or [])
        got = "changed" if changed else _REFUSED.get(_refused_key(own, e["path"]))
        if not got:
            return e["path"], ""
        bad.append((got, e))
    why = {w: e for w, e in reversed(rest + bad)}      # (the first one of each kind)
    from .. import gamelibrary
    for w, text in (("changed", "your linked file %s isn't the game as it was sold: it was changed, translated or damaged"),
                    ("unread", "the files from your linked file %s couldn't be read or stored"), ("release", "your linked file %s is another edition"), ("collection", "your linked Steam collection doesn't do for enemies: they need the ROM file"),
                    ("gone", "your linked file %s isn't where it was")):
        if w in why:
            e = why[w]
            rel = ", ".join(dict.fromkeys(filter(None, (gamelibrary.release_of(g["code"]) for g in e["games"] or [])))) if w == "release" else ""
            return "", (text % os.path.basename(e["path"]) if "%s" in text else text) + (" (%s)" % rel if rel else "")
    return "", ""


def linked_state(owns, look=False):
    """[(linked file or "", why not or "")] for each of these enemies. look False (a page's state): no file is opened."""
    from .. import gamelibrary
    if KEPT or not owns:
        return [("", "")] * len(owns)
    try:
        lib = _library()
        files = lib.files(look)
        return [_linked(o, lib, files) for o in owns]
    except (gamelibrary.LibraryError, OSError, ValueError):
        return [("", "")] * len(owns)


def take_linked(owns, again=False):
    """The files of those of these enemies that aren't ready, taken from the player's linked copies. Never asks and never raises: ready() and
    linked_state() tell how it went. again: files that didn't do before are tried once more (the player pressed Install)."""
    from .. import gamelibrary
    if KEPT:
        return
    with _TAKING:
        try:
            todo = [o for o in owns if not ready(o)]
            if not todo:
                return
            lib = _library()
            files = lib.files()
            for i, own in enumerate(todo):
                label = label_of(own["rom"])

                def say(done, total, what, i=i, label=label):
                    NOW.update(text="Taking the enemies from your linked %s: %d of %d" % (label, i + 1, len(todo)), done=i, total=len(todo))
                say(0, 1, "")
                codes, kind, _whole = _codes(own)
                for e in lib.rom_files(codes, kind, files)[0]:
                    key = _refused_key(own, e["path"])
                    if ready(own) or key is None or (_REFUSED.get(key) == "changed" and not again):
                        continue
                    try:
                        take(own, e["path"], say)
                        _REFUSED.pop(key, None)
                    except Exception as ex:  # noqa: BLE001  (an odd file: this enemy only, and its card says so)
                        print("your games: %s was not taken from %s (%s)" % (own.get("name"), e["path"], ex))
                        if len(_REFUSED) > 4096:
                            _REFUSED.clear()
                        _REFUSED[key] = "changed" if isinstance(ex, RomError) and _readable(e["path"]) else "unread"
        except (gamelibrary.LibraryError, OSError, ValueError) as ex:
            print("your games: the linked copies could not be used (%s)" % ex)
        finally:
            NOW.clear()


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


def turned_box(x, y, w, h, flip, turn):
    """Where a picture of w x h at x, y from its origin lies when it is flipped, then turned around the origin: [l, t, r, b]."""
    import math
    if flip[0]:
        x = -(x + w)
    if flip[1]:
        y = -(y + h)
    if not turn:
        return [x, y, x + w, y + h]
    a = turn / 65536 * 2 * math.pi
    c, s = (round(v, 9) for v in (math.cos(a), math.sin(a)))
    at = [(px * c - py * s, px * s + py * c) for px in (x, x + w) for py in (y, y + h)]
    return [f(p[k] for p in at) for f, k in ((lambda v: math.floor(min(v)), 0), (lambda v: math.floor(min(v)), 1),
                                             (lambda v: math.ceil(max(v)), 0), (lambda v: math.ceil(max(v)), 1))]


def _turned(img, x, y, flip, turn):
    """A picture whose top left corner is at x, y from its origin, flipped, then turned around the origin: -> (img, x, y)."""
    import math
    import numpy as np
    h, w = img.shape[:2]
    x0, y0, x1, y1 = turned_box(x, y, w, h, flip, turn)
    if flip[0]:
        img, x = img[:, ::-1], -(x + w)
    if flip[1]:
        img, y = img[::-1], -(y + h)
    if not turn:
        return np.ascontiguousarray(img), x, y
    a = turn / 65536 * 2 * math.pi
    c, s = (round(v, 9) for v in (math.cos(a), math.sin(a)))
    yy, xx = np.mgrid[y0:y1, x0:x1] + 0.5
    sx, sy = np.floor(xx * c + yy * s - x).astype(int), np.floor(yy * c - xx * s - y).astype(int)
    ok = (sx >= 0) & (sx < w) & (sy >= 0) & (sy < h)
    out = np.zeros((y1 - y0, x1 - x0, 4), np.uint8)
    out[ok] = img[sy[ok], sx[ok]]
    return out, x0, y0


def _shaped(img, x, y, m):
    """A picture whose top left corner is at x, y from its origin, each point of it moved to (a x + b y, c x + d y), m = a, b, c, d: -> (img, x, y).
    One that is seen from its edge has no pixel left: one empty one."""
    import math
    import numpy as np
    h, w = img.shape[:2]
    a, b, c, d = m
    det = a * d - b * c
    at = [(a * px + b * py, c * px + d * py) for px in (x, x + w) for py in (y, y + h)]
    x0, y0, x1, y1 = [f(round(v[k], 6) for v in at) for f, k in ((lambda v: math.floor(min(v)), 0), (lambda v: math.floor(min(v)), 1),
                                                                   (lambda v: math.ceil(max(v)), 0), (lambda v: math.ceil(max(v)), 1))]
    if abs(det) < 1e-3 or x1 <= x0 or y1 <= y0:
        return np.zeros((1, 1, 4), np.uint8), x0, y0
    if x1 - x0 > 1024 or y1 - y0 > 1024:
        raise RomError("a part of it is %d x %d pixels" % (x1 - x0, y1 - y0))
    yy, xx = np.mgrid[y0:y1, x0:x1] + 0.5
    sx, sy = np.floor((d * xx - b * yy) / det - x).astype(int), np.floor((a * yy - c * xx) / det - y).astype(int)
    ok = (sx >= 0) & (sx < w) & (sy >= 0) & (sy < h)
    out = np.zeros((y1 - y0, x1 - x0, 4), np.uint8)
    out[ok] = img[sy[ok], sx[ok]]
    return out, x0, y0


def _plain(of):
    """A flat piece of one colour, which the original draws without any picture: {"colour": [r, g, b], "corners": [[x, y], ...] from its point}, as draw gives a frame.
    Pieces that share an edge share no pixel, so see-through ones show no seam."""
    import math
    import numpy as np
    at = of["corners"]
    x0, y0 = (min(p[k] for p in at) for k in (0, 1))
    w, h = (max(1, math.ceil(max(p[k] for p in at)) - o) for k, o in ((0, x0), (1, y0)))
    yy, xx = np.mgrid[y0:y0 + h, x0:x0 + w] + 0.5
    inside = np.zeros((h, w), bool)
    for (ax, ay), (bx, by) in zip(at, at[1:] + at[:1]):              # (how often a line to the right crosses its outline)
        if ay != by:
            inside ^= ((ay > yy) != (by > yy)) & (xx < ax + (yy - ay) * (bx - ax) / (by - ay))
    if not inside.any():                             # (so thin that it meets no dot: one dot)
        inside[h // 2, w // 2] = True
    out = np.zeros((h, w, 4), np.uint8)
    out[inside] = list(of["colour"]) + [255]
    return out, (-x0, -y0)


def _piece(srcs, p):
    """One part of a frame of a DS game's sprite, as draw gives a frame."""
    from .. import romart
    src = srcs.get(p["src"])
    if not isinstance(src, romart._DsSprite):
        raise RomError("ROM frame %s: only a DS sprite's frame has single parts" % _ref_text(p))
    try:
        parts, k = src.parts(p["frame"]), p["piece"]
        x, y, w, h, px = src.image(p["frame"], True, [parts[k]])
        pal = src.palette(p["palette"] + (src.part_palettes(p["frame"])[k] if getattr(src, "by_part", False) else 0))
    except (romart.RomArtError, ValueError, IndexError, AttributeError, KeyError) as ex:
        raise RomError("part %s of ROM frame %s: %s" % (p.get("piece"), _ref_text(p), ex))
    return _coloured(px, w, h, pal), (-x, -y)


def draw_parts(srcs, ref, kept=None):
    """The parts of a ROM frame made of parts: [(RGBA array, x, y of its top left corner from the enemy's point)], the front one first.
    kept: a dict shared by an enemy's frames: a picture turned the same way is made once, and is the same object each time.
    kept["left out"]: the pixels that were drawn for it and are in no picture, as a "cut" or "rows" took them away or an "m" made the picture smaller."""
    import numpy as np
    kept = {} if kept is None else kept
    out = []
    for p in ref["parts"]:
        k = (p["src"], p["frame"], p["palette"], tuple(p["flip"]), p["turn"], p.get("piece"), tuple(p.get("m") or ()), p.get("alpha"), p.get("light"), tuple(p.get("cut") or ()), repr(p.get("plain")), tuple(p.get("rows") or ()))
        if k not in kept:
            img, pivot = _plain(p["plain"]) if p.get("plain") else draw(srcs, p, p["palette"]) if p.get("piece") is None else _piece(srcs, p)
            if p.get("rows") is not None:                   # (only these rows of it, before it is turned and sized)
                a, b = (min(v, img.shape[0]) for v in p["rows"])
                if a >= b:
                    raise RomError("ROM frame %s: nothing is left between rows %d and %d" % (_ref_text(p), *p["rows"]))
                kept["left out"] = kept.get("left out", 0) + (img.shape[0] - (b - a)) * img.shape[1]
                img, pivot = np.ascontiguousarray(img[a:b]), (pivot[0], pivot[1] - a)
            if p.get("m"):
                kept[k] = _shaped(img, -pivot[0], -pivot[1], [v / 4096 for v in p["m"]])
                kept["left out"] = kept.get("left out", 0) + max(0, img.shape[0] * img.shape[1] - kept[k][0].shape[0] * kept[k][0].shape[1])
            else:
                kept[k] = _turned(img, -pivot[0], -pivot[1], p["flip"], p["turn"])
            if p.get("m") and not (kept[k][0][..., 3] >= 128).any() and (img[..., 3] >= 128).any():       # (drawn so small that nothing is left: one dot)
                dot = kept[k][0].copy()
                dot[dot.shape[0] // 2, dot.shape[1] // 2] = np.append(np.median(img[img[..., 3] >= 128][:, :3], axis=0).astype(np.uint8), 255)
                kept[k] = (dot,) + kept[k][1:]
            if p.get("alpha") is not None:                  # (see-through: of 31)
                kept[k] = (_faint(kept[k][0], p["alpha"]),) + kept[k][1:]
            if p.get("light") is not None:                  # (darker: of 31)
                dark = kept[k][0].copy()
                dark[..., :3] = dark[..., :3].astype(np.uint16) * p["light"] // 31
                kept[k] = (dark,) + kept[k][1:]
            if p.get("cut") is not None:                    # (only these columns, counted from its point)
                whole, x, y = kept[k]
                a, b = (min(max(v - x, 0), whole.shape[1]) for v in p["cut"])
                if a >= b:
                    raise RomError("ROM frame %s: nothing is left between columns %d and %d" % (_ref_text(p), *p["cut"]))
                kept[k] = (np.ascontiguousarray(whole[:, a:b]), x + a, y)
                kept["left out"] = kept.get("left out", 0) + whole.shape[0] * (whole.shape[1] - (b - a))
        img, x, y = kept[k]
        out.append((img, x + p["at"][0], y + p["at"][1]))
    return out


def _faint(img, alpha):
    """A picture that is see-through (alpha of 31): all its pixels alike, which artpack.pack keeps as see-through colours of the palette."""
    out = img.copy()
    out[..., 3] = (img[..., 3] >= 128) * max(1, round(alpha * 255 / 31))
    return out


def join(parts):
    """draw_parts' pictures as one: (RGBA array, pivot)."""
    import numpy as np
    from . import artpack
    from ..romart import MAX_SIDE
    x0, y0 = min(p[1] for p in parts), min(p[2] for p in parts)
    w, h = max(p[1] + p[0].shape[1] for p in parts) - x0, max(p[2] + p[0].shape[0] for p in parts) - y0
    if w > MAX_SIDE or h > MAX_SIDE:
        raise RomError("its parts reach over %d x %d pixels, more than %d a side" % (w, h, MAX_SIDE))
    out = np.zeros((h, w, 4), np.uint8)
    for img, x, y in reversed(parts):
        part = out[y - y0:y - y0 + img.shape[0], x - x0:x - x0 + img.shape[1]]
        seen = img[..., 3] > 0
        solid = img[..., 3] == 255
        part[solid] = img[solid]
        thin = seen & ~solid
        if thin.any():                                       # (over what is behind it)
            part[thin] = artpack.over(img[thin], part[thin])
    return out, (-x0, -y0)


def runs(srcs, ref, palette):
    """draw_parts' list for a frame of a source whose parts have palettes of their own (part_palettes; palette: added to each), the front
    one first; None when it is drawn in one palette."""
    from .. import romart
    src = srcs.get(ref.get("src"))
    if src is None or not getattr(src, "by_part", False) or ref.get("with"):
        return None
    try:
        n = src.anim_frame(ref["anim"], ref["step"]) if "anim" in ref else ref["frame"]
        src.parts(n)                                 # (is there such a frame, and is it whole?)
        used = {str(k): palette + k for k in set(src.part_palettes(n))}
        layers = src.layers(n, True, used, palette)
        out = [(_coloured(px, w, h, src.palette(pal)), x, y) for (x, y, w, h, px), pal in reversed(layers) if w and h]
    except (romart.RomArtError, ValueError, IndexError, KeyError) as ex:
        raise RomError("ROM frame %s: %s" % (_ref_text(ref), ex))
    if not out:
        raise RomError("ROM frame %s draws nothing" % _ref_text(ref))
    return out


def _coloured(px, w, h, pal):
    import numpy as np
    lut = np.zeros((256, 4), np.uint8)
    for i, c in enumerate(list(pal)[:16]):
        if i:
            lut[i] = [v * 255 // 31 for v in tuple(c)[:3]] + [255]
    return np.ascontiguousarray(lut[np.asarray(px, np.uint8).reshape(h, w)])


def draw(srcs, ref, palette):
    """(RGBA uint8 array h x w x 4, pivot (x, y)) of a source frame composed into one picture (flips applied) in
    palette `palette`: index 0 transparent, 5-bit colours expanded as the .col writer's pictures are (v * 255 // 31).
    The pivot is the source frame's origin in the picture. ref["with"]: other frames drawn into it, in the same palette.
    Raises RomError."""
    from .. import romart
    if "parts" in ref:
        return join(draw_parts(srcs, ref))
    many = runs(srcs, ref, palette)
    if many:
        return join(many)
    src = srcs.get(ref["src"])
    if src is None:
        raise RomError("no ROM source %s" % ref["src"])
    try:
        n = src.anim_frame(ref["anim"], ref["step"]) if "anim" in ref else ref["frame"]
        x, y, w, h, px = src.image(n, True)
        if ref.get("with"):              # (compose: the first piece is on top)
            pieces = {True: [], False: []}
            for p in ref["with"]:
                a, b, c, d, q = srcs[p["src"]].image(p["frame"], True)
                pieces[p["over"]].append((a + p["at"][0], b + p["at"][1], c, d, q))
            x, y, w, h, px = romart.compose([p for p in pieces[True] + [(x, y, w, h, px)] + pieces[False] if p[2] and p[3]])
        pal = src.palette(palette)
    except (romart.RomArtError, ValueError, IndexError, AttributeError, KeyError) as ex:
        raise RomError("ROM frame %s: %s" % (_ref_text(ref), ex))
    if not w or not h:
        raise RomError("ROM frame %s draws nothing" % _ref_text(ref))
    return _coloured(px, w, h, pal), (-x, -y)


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
    """The rom block of a whole table (every enemy's files, those they share, the code Enemy Import runs ("code") and the sounds' files,
    once): what the picker takes."""
    files, seen = [], set()
    for e in t["enemies"] + [t.get("shared") or {}, t.get("code") or {}, {"files": table_sounds(t)["files"]}]:
        for f in _files_of(e.get("files")):
            if f.get("name") not in seen:
                seen.add(f.get("name"))
                files.append(f)
    return {"game": t["game"], "table": t["id"], "resources": _source_block(t, files), "sources": {}}


def enemy_rom(t, e, shared=()):
    """The rom block an enemy of a table gives an own section (only its files and sources). shared: names of the sources all enemies of the
    table share (its "shared": a sheet of flames and dust) that this one uses too, as its death does."""
    files, sources, common = list(e.get("files") or ()), dict(e.get("sources") or {}), t.get("shared") or {}
    for name in shared:
        if name not in (common.get("sources") or {}):
            raise RomError("the ROM table %s shares no source %s" % (t["id"], name))
        sources[name] = common["sources"][name]
    if shared:
        have = {f.get("name") for f in files}
        files += [f for f in common["files"] if f.get("name") not in have]
    return {"game": t["game"], "table": t["id"], "enemy": e["id"], "resources": _source_block(t, _files_of(files)), "sources": sources}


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
    elif s["format"] == "sdat-strm" and isinstance(pick, int) and not isinstance(pick, bool) and s.get("ssar"):
        # (the game's own number of a sound effect: which sequence of its archive; ooe_enemies' reading gives it)
        if pick & 0x70000000 != 0x10000000 or not pick & 0xFFF < s["ssar"]["count"]:
            raise RomError("%s has no sound effect 0x%X" % (t.get("label") or t["game"], pick))
        out = {"format": "sdat-seq", "sdat": s["sdat"], "ssar": s["ssar"]["name"], "index": pick & 0xFFF}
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
    # (as loud as HoD's own of its kind: loudness.py; an author may change the number in the enemy's sound)
    g = s.get("gain_db") or {}
    name = str(out.get("index", pick))
    db = g.get("voice" if out["format"] == "sdat-strm" else "effect", 0) + g.get("more", {}).get(name, 0)
    if db:
        out["gain_db"] = round(db, 1)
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
    from .. import customenemies, safejson, ziputil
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
        with ziputil.SafeZip(path, max_read=32 << 20) as z:   # (somebody else's file; both are small JSON)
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
            if isinstance(o.get("def"), dict):   # (as data and script: its section is in the recipe)
                o = o["def"].get("own")
                if not isinstance(o, dict) or not isinstance(o.get("rom"), dict):
                    continue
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


def pack_status(path, look=False):
    """pack_needs with this PC's state: [{"enemy", "title", "label", "kind", "ready", "linked": the name of the linked file Install takes it from
    or "", "why": why a linked one doesn't do or ""}] (the last two only while it isn't ready)."""
    needs = pack_needs(path)
    out = [{k: v for k, v in n.items() if k != "own"} | {"ready": ready(n["own"])} for n in needs]
    miss = [i for i, n in enumerate(out) if not n["ready"]]
    for i, (file, why) in zip(miss, linked_state([needs[i]["own"] for i in miss], look)):
        out[i].update(linked=os.path.basename(file), why=why)
    return out


def pack_take_linked(path):
    """A chapter's enemies taken from the linked copies, as its Install does before it looks what is missing."""
    take_linked([n["own"] for n in pack_needs(path)], again=True)


def pack_refusal(path, title):
    """Why a chapter can't be installed yet (an enemy's ROM is not on this PC), or None."""
    miss = [n for n in pack_status(path) if not n["ready"]]
    if not miss:
        return None
    labels = sorted({n["label"] for n in miss})
    why = "; ".join(sorted({n["why"] for n in miss if n.get("why")}))
    return "%s needs your %s for %s: choose %s with \"Choose your copy…\" on its card first%s" % (
        title, " and ".join(labels), ", ".join(sorted({n["title"] for n in miss})), "them" if len(labels) > 1 else "it", " (%s)" % why if why else "")
