"""OpenHoD's kinds\\stage_fp.txt: a fingerprint of each installed chapter's stage files, by the chapter's UUID
(T-recomp-fork-stage-version-check, user 2026-12-21: "Yes add it").

An edited level keeps its UUID, so two players' PCs can have other files under one chapter. Online, the fork sends
each chapter's fingerprint beside its UUID in its chapter table (src/online/game/chsync.h, protocol 18) and compares
it with its own before the room state and the stage start: another fingerprint is refused like a missing chapter, with
its own notice. The fork reads this file at the start of an online session (chsync_game.cpp LoadFingerprints); with
no file, or a chapter not in it, nothing is compared.

What is hashed: every file under the chapter package's data\\ folder, which is what the game loads from the package
for that chapter (stage definition, layout, placements, collision, tilemaps), then the level's settings and script
(levelsettings, levelscript). A file's path (lower case, "/" separators, from data\\ on) and bytes both count, so a
renamed, added, removed or changed file gives another fingerprint. Not the order of the mods, nor the package's number
(B-tools-stagefp-install-names): an install writes its number, its stage's name, its chapter and this PC's own names
of custom enemies into the files, and _Canon takes them out again, as if every PC had it as package 0, chapter 0.
A game mod's item counts by its UUID, as a start gives it this start's number (itemwords). Of a custom enemy the recipe,
its record's values and a game mod's art count, not its sounds and pictures nor what an install makes again from the
player's own game; of ROM tiles romtiles.json, which names each picture's sha256.

The file (ASCII, LF):
  stagefp 1
  <chapter UUID> <16 hex digits>      one line per chapter, sorted by UUID; never 0 (0 means unknown to the fork)
"""
import hashlib
import json
import os
import re
import struct

from . import identity, pkgnum

FORK_FILE = "stage_fp.txt"
HEADER = "stagefp 1"
CHUNK = 1 << 20
_KEPT = {}   # ({package folder: (its files' sizes and times, fingerprint)}: every Play asks for all of them)


class _Canon:
    """A chapter package's files as they are whatever number it is installed under. files: [path from the folder on, "/"].
    ok: False for a folder that isn't one stage's (its files are then hashed as they are)."""
    STAGE, MAP = "stage00_00", "map00_00"

    def __init__(self, folder, files):
        from . import chapterpack, customenemies, ownwalls
        self.folder, self.cp, self.ce, self.walls = folder, chapterpack, customenemies, ownwalls
        self.ok, self.names, self.art = False, {}, {}   # ({record name here: its place}, {a mod enemy's folder here: its place})
        found = [m for m in (re.fullmatch(r"data/stage/stage(%s)_def\.dat" % pkgnum.NUM, x) for x in files) if m]
        if len(found) != 1:
            return
        self.pkg = int(found[0].group(1))
        try:
            defs = chapterpack.StageDef.parse_all(self.read(found[0].group(0)))
            if len(defs) != 1:
                return
            self.stage, self.map = defs[0].stage, defs[0].map
        except (OSError, ValueError, struct.error, IndexError):
            return
        self.own_walls = ownwalls.in_package(files, self.pkg)
        self.recipe = customenemies.has_recipe(folder)
        self.left_out, self.authors = set(), {}   # ({a renamed clone's id: its module's name as its author wrote it})
        if self.recipe:
            for k, o in enumerate(customenemies._installed_enemies(folder)):
                if isinstance(o.get("game_name"), str):
                    self.names[o["game_name"]] = customenemies.PLACEHOLDER % k
                if o.get("mod") and isinstance(o.get("module"), str):
                    self.art.setdefault(o["module"].lower(), customenemies.PLACEHOLDER % k)
                if o.get("own_name") and not o.get("own"):
                    self.authors[o.get("id")] = o["own_name"]
            try:
                from .scratch import ownkind
                self.left_out = ownkind.unshared(folder)
            except ImportError:
                pass
        self.rom_far = False   # (the far picture is the player's ROM's)
        if os.path.exists(os.path.join(folder, "romtiles.json")):
            self.rom_far = bool(json.loads(self.read("romtiles.json").decode("utf-8")).get("far"))
        self.items = self.item_words()
        self.ok = True

    def read(self, rel):
        with open(os.path.join(self.folder, *rel.split("/")), "rb") as f:
            return f.read()

    def item_words(self):
        """{an item's number word in the files: a stand-in made from its UUID} of the level's item map (itemwords.chapter_map)."""
        from . import itemwords, levelrefs, safejson
        try:
            mod = safejson.loads(self.read("mod.json").decode("utf-8"))
        except (OSError, ValueError, RecursionError):
            return {}
        out = {}
        for u, e in itemwords.chapter_map({"kind": "mod", "mod": mod if isinstance(mod, dict) else {}}).items():
            try:
                word = levelrefs._word(e["kind"], e["index"])
            except Exception:  # noqa: BLE001  (as itemwords.moves: such an item can't be in a level)
                continue
            out[word] = 0x80000000 | int.from_bytes(hashlib.sha256(u.lower().encode()).digest()[:4], "big")
        return out

    def rename(self, rel):
        return self.cp._rename(rel, self.pkg, 0, self.stage, self.STAGE, self.map, self.MAP).replace(os.sep, "/")

    def file(self, rel):
        """(its path, what makes its bytes from its path here; None: they count as they are), or None: not counted."""
        if rel in self.left_out:
            return None
        if self.recipe:
            m = re.match(r"data/enemy/(DLL_[^/]+)/(.+)", rel, re.I)
            if m and m.group(1).lower() in self.art:
                return "data/enemy/%s/%s" % (self.art[m.group(1).lower()], m.group(2)), None
            if re.fullmatch(r"data/enemy/EnemyParam%s\.dat" % pkgnum.NUM, rel, re.I):
                return "data/enemy/EnemyParam00.dat", self.records
            if rel == self.ce.RECIPE:
                return rel, self.recipe_bytes
            if self.ce.generated(rel):
                return None
        out = self.rename(rel)
        if self.rom_far and out == "data/stage/%s_far.dds" % self.STAGE:
            return None
        if out == "data/stage/stage00_def.dat":
            return out, self.definition
        if out == "data/sound/bgm00_def.dat":
            return out, self.music
        if re.fullmatch(r"data/stage/.*_set(_hard)?\.dat", rel):
            return out, self.placements
        if rel.startswith("data/arc/") and rel.endswith(".arc"):
            return out, self.archive
        if self.recipe and re.fullmatch(r"data/text/textres00_\w+\.txrc", out):
            return out, self.texts
        return out, None

    def definition(self, rel):
        from . import titlepack
        data = titlepack.as_installed(self.folder, rel)
        defs = self.cp.StageDef.parse_all(self.read(rel) if data is None else data)
        for d in defs:
            d.stage, d.map, d.chapter = self.STAGE, self.MAP, 0
            d.stage_id &= 0x00FFFFFF   # (without the text bank of the package's number)
        return b"".join(d.serialize() for d in defs)

    def music(self, rel):
        from . import titlepack
        data = titlepack.as_installed(self.folder, rel)
        b = bytearray(self.read(rel) if data is None else data)
        for o in range(0, len(b) - 35, 36):
            b[o] = 0
        return bytes(b)

    def placements(self, rel):
        from . import itemwords
        raw = self.read(rel)
        sf = self.cp.SetFile.parse((itemwords.rewrite_set(raw, self.items) if self.items else None) or raw)
        for e in list(sf.enemies) + list(sf.spawners):
            e.name = self.names.get(e.name, e.name)
        if self.own_walls:
            self.walls.renumber_set(sf, self.own_walls, self.pkg, self.walls.OWN_PACK)
        return sf.serialize()

    def archive(self, rel):
        """Its files unpacked (the names in it carry the stage's; packing them again would take seconds)."""
        out = []
        for name, b in self.cp.read_arc(self.read(rel)):
            out += [("%s %d\n" % (os.path.basename(self.rename(name)), len(b))).encode("utf-8"), b]
        return b"".join(out)

    def records(self, rel):
        """The enemies' values, without their names and Compendium numbers."""
        from . import itemwords
        b = self.read(rel)
        b = bytearray(itemwords.rewrite_enemies(b, self.items) or b)
        for o in range(12, len(b) - self.ce.RECORD + 1, self.ce.RECORD):
            b[o + 0x4C:o + 0x60] = bytes(0x14)   # (whether it has a picture, its number, its name)
        return bytes(b)

    def texts(self, rel):
        """The package's texts without the enemies' names and descriptions (an install writes them from the recipe, or from
        the mod where the level gives none)."""
        from . import txrc
        key, files = txrc.read(self.read(rel))
        for g in (9, 10):
            if files and len(files[0]) > g:
                files[0][g] = []
        return json.dumps([str(key), files], sort_keys=True).encode("utf-8")

    def recipe_bytes(self, rel):
        """The level's own enemies as its author wrote them, without what this PC's install noted down, or the author's PC."""
        from . import safejson
        r = safejson.loads(self.read(rel).decode("utf-8"))
        r.pop("installed", None)
        for e in r.get("enemies") or []:
            if isinstance(e.get("clone"), dict) and e.get("id") in self.authors:
                e["clone"]["name"] = self.authors[e["id"]]
            for d in (e, e.get("clone"), e.get("own")):
                if isinstance(d, dict):
                    d.pop("profiles", None)
            for key in ("mod", "enemy"):
                if isinstance(e.get(key), dict) and e[key].get("uuid"):
                    e[key] = e[key]["uuid"].lower()
            if isinstance(e.get("enemy"), str):   # (its base only says the same with the names the mod had then)
                e.pop("base", None)
            for key in ("common", "rare", "soul"):
                if key in e:
                    e[key] = self.items.get(e[key], e[key])
        return json.dumps(r, sort_keys=True).encode("utf-8")


def _settings(folder):
    """[(name, bytes)] of what else changes how the chapter plays: its settings, its script and its ROM tiles."""
    from . import bossrules, levelscript, levelsettings
    note, out = bossrules.package_note(folder), []
    if note and os.path.isfile(note):
        d = levelsettings.digest(levelsettings.note_settings(note))
        if d:
            out.append(("/settings", d.encode("ascii")))
    for name in (levelscript.FILE, "romtiles.json"):
        if os.path.isfile(os.path.join(folder, name)):
            with open(os.path.join(folder, name), "rb") as f:
                out.append(("/" + name, f.read()))
    return out


def canonical_files(folder):
    """(path from data\\ on, its bytes or None, the file) of each file of a chapter package as every PC has it, in order
    (one at a time: a large level's layers are hundreds of MB unpacked). OSError for a file that can't be read."""
    from . import ownfiles
    files, out = [], []
    for root, _dirs, names in os.walk(os.path.join(folder, "data")):
        for n in names:
            rel = os.path.relpath(os.path.join(root, n), folder).replace(os.sep, "/")
            if not ownfiles.LEFTOVER.search(rel):
                files.append(rel)
    canon = _Canon(folder, files)
    for rel in files:
        got = canon.file(rel) if canon.ok else (rel, None)
        if got:
            out.append((got[0][len("data/"):].lower(), rel, got[1]))
    for name, rel, make in sorted(out, key=lambda x: x[:2]):
        blob = None
        if make:
            try:
                blob = make(rel)
            except OSError:
                raise
            except Exception:  # noqa: BLE001  (a file that isn't what its name says: counted as it is)
                blob = None
        yield name, blob, os.path.join(folder, *rel.split("/"))
    for name, blob in _settings(folder):
        yield name, blob, ""


def _stamp(folder):
    """[(file, size, time)] of a package folder."""
    out = []
    for root, _dirs, names in os.walk(folder):
        for n in names:
            st = os.stat(os.path.join(root, n))
            out.append((os.path.join(root, n), st.st_size, st.st_mtime_ns))
    return sorted(out)


def folder_fingerprint(folder):
    """fingerprint(), made again only when a file of the folder changed."""
    try:
        stamp = _stamp(folder)
    except OSError:
        return fingerprint(folder)
    had = _KEPT.get(folder)
    if had and had[0] == stamp:
        return had[1]
    fp = fingerprint(folder)
    if fp is not None:
        _KEPT[folder] = (stamp, fp)
    return fp


def fingerprint(folder):
    """The u64 fingerprint of a package folder's stage, or None when it has no data\\ folder, or a file can't be read or is
    damaged (no fingerprint: nothing is compared; a start never stops for it)."""
    if not os.path.isdir(os.path.join(folder, "data")):
        return None
    h = hashlib.sha256()
    try:
        for rel, blob, full in canonical_files(folder):
            raw = rel.encode("utf-8")
            h.update(len(raw).to_bytes(4, "big") + raw + (os.path.getsize(full) if blob is None else len(blob)).to_bytes(8, "big"))
            if blob is not None:
                h.update(blob)
                continue
            with open(full, "rb") as f:
                while True:
                    b = f.read(CHUNK)
                    if not b:
                        break
                    h.update(b)
    except Exception:  # noqa: BLE001
        return None
    v = int.from_bytes(h.digest()[:8], "big")
    return v or 1   # (0 means unknown to the fork)


def from_packages(pk):
    """{chapter uuid: fingerprint} of the installed chapters in pk (the Mod Loader's packages(cfg)): each chapter
    package ("mod") with a level UUID. The level editor's Play copies are left out (they carry the real level's UUID;
    the installed chapter is what another player has). A UUID two packages give is left out (no fingerprint)."""
    out, twice = {}, set()
    for p in pk:
        if p.get("kind") != "mod":
            continue
        mod = p.get("mod") or {}
        if not identity.is_uuid(mod.get("uuid")):
            continue
        u = str(identity.parse(mod["uuid"]))
        if u in out or u in twice:
            out.pop(u, None)
            twice.add(u)
            continue
        fp = folder_fingerprint(p["folder"])
        if fp is not None:
            out[u] = fp
    return out


def fork_text(fps):
    """kinds\\stage_fp.txt's text for {uuid: fingerprint}; "" when there is none (no file)."""
    if not fps:
        return ""
    lines = [HEADER] + ["%s %016x" % (u.lower(), fp) for u, fp in sorted(fps.items()) if fp]
    return "\n".join(lines) + "\n"
