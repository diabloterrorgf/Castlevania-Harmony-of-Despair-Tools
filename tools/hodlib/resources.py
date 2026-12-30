"""A game mod's resources: files the Mod Loader takes out of the player's own dumps of other games (hodlib/dumps.py).

A .hodmod may need a few files from, say, the player's Symphony of the Night disc. The mod carries none of them: its
manifest's "resources" block says which dump it needs, which files to take, and the sha256 of each, and the Mod
Loader takes them out on the player's machine into the mod's resources folder, next to the installed mod:

  <loader data>/hodmods/<mod id>-RESOURCES-<spec hash>/
      resources.json      what was taken: per source, the variant found and each file's sha256 and size
                          (and, for a dump picked inside a .zip, the zip member's name and sha256)
      raw/...             the files as taken from the dump
      out/...             files the Mod Loader's resource recipes made from them and the game's own files (kept
                          between checks, hodlib/resrecipes.py; made again whenever an input differs)
  (<...>.partial-<source>/ only while a source is being taken out)

The spec hash is the first 12 hex digits of the sha256 of the resources block (canonical JSON): a new mod version
with the same block uses the same folder, and the files there are exactly the ones the block names (each is checked).
Nothing is taken from anywhere but the dump the player picks; nothing is ever written into a dump or the game.

The block (format 1):

  "resources": {
    "sources": [{"id": "sotn", "label": "Castlevania: Symphony of the Night disc", "kind": "ps1-disc",
                 "required": true, "hint": "...",
                 "accept": [{"id": "usa", "label": "USA (SLUS-00067)", "volume_id": "SLUS_00067",
                             "files": {"SLUS_000.67": "<sha256>"}},          (the dump is this variant when all hold)
                            {"id": "jpn", ..., "files": {"SLPM_860.23": "<sha256>"}}]}],
    "files": [{"name": "raw/sotn/DRA.BIN", "from": "sotn", "get": {"path": "DRA.BIN"},
               "sha256": "<sha256>" | {"usa": "<sha256>", "jpn": "<sha256>"}},     (per variant when they differ)
              {"name": "raw/cotm/anims.bin", "from": "cotm", "get": {"offset": "0xDEA88", "size": 4096}, "sha256": ...}],
    "make": []      (always empty: converters are recipes of the mod's overlays and feature data instead, kinds of
                     hodlib/resrecipes.py that read these files through Reader)
  }

accept: volume_id (ps1-disc) or game_code (nds-rom, gba-rom, nes-rom) must equal the dump's, then every listed file's
sha256; a ROM may give "sha256" of the whole file instead. An NES ROM (nes-rom) is checked by its sha256 alone: that
of its body (PRG and CHR, the iNES header not counted, dumps.NesRom), and its game code is the name hodlib/dumps
gives a known release by that body (NES-CV1-USA ...); its files are taken by {offset, size} in the body. A PC-98 hard-disk image (pc98-hdi) has no game code: its accept
entries are told apart by their files' sha256 alone; their game_code is the name the recipes use for the game
(romart/romsound "PC98-RUSTY"), and "folder" (optional) is where that release keeps the game on the disk: every path
of the variant, its checks' and the files' "get", is under it (Rusty's Japanese disk has RUSTY\\, the English one the
root). A DxLib game's folder (dxlib-game: the player picks its .exe) has no game code either: its accept entries are
told apart by their files' sha256 (the program, say), their game_code is the recipes' name for the game
(romart "RKS-STEAM"), and a path goes on into the game's archives ("data/graphic/player.dat/player00.bmp",
hodlib/dxlib.py). A PC game's folder whose art is plain files (png-game: Cave Story+, La-Mulana,
hodlib/cavestory_lamulana.py) is read the same way, without archives (game_code "CSPLUS-STEAM", "LAMULANA-STEAM").
A GameMaker or Unity game's folder (pc-game, hodlib/pcgames.py) is the same, its paths going on into data.win or a
Unity .assets file ("data.win/sprites/player_stop": the art as frames; ".../sounds/<name>": a sound as a WAVE, or
an Ogg file for a Vorbis one).
An Inti Creates game's folder (inti-game: the player picks its .exe) is read the same way, its paths the
names the game asks for ("PlZangetsu.osb", "Win/PlDominique.osb", "CgAssets/OBJ/Pl/Pl1_01/Pl1_01.osb",
hodlib/inti.py; game_code "COTM-STEAM", "COTM2-STEAM", "GGDP-STEAM", "GGSD-STEAM"). A file whose sha256 is a map is
only for the variants it names.
A J2ME phone game's .jar (j2me-jar: Castlevania: Order of Shadows, the player picks the .jar or a .zip holding it,
hodlib/j2me.py) has a game code as a ROM does ("OOS-J2ME"); its files are its resources by number ("35",
"metainfo.bin"), and a whole-file "sha256" is the .jar's (also when it came out of a .zip).
A Steam Castlevania collection's game.exe may be picked for a gba-rom, nes-rom or nds-rom source (dumps._Collection,
hodlib/m2collection.py): each game it holds of that kind is tried in turn, as if it were the dump, and the first one an
accept entry takes is the source's (a mod accepts a collection's GBA or NES ROM by that ROM's own sha256, an entry of
its own beside the cartridge's; a Dominus game by its files' sha256, which most share with the USA cartridge).
What a player's setup holds (an optional source present or not, which variant) is summed up by values(); those
values are not part of the set code (the user's rule: no online restriction depends on files taken from a player's
own games).
"""
import hashlib
import json
import os
import re
import shutil
import threading
import time

from . import dumps

FORMAT = "hodresources"
FORMAT_VERSION = 1
MAX_SOURCES, MAX_ACCEPT, MAX_FILES, MAX_CHECKS = 4, 8, 4096, 8   # (files: 256 until the fork's redirect table, 200000 rows, took more)
MAX_TOTAL = 256 << 20                      # everything one mod may take out
SID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,19}\Z")
NAME_RE = re.compile(r"^raw/[a-z0-9][a-z0-9_.-]{0,40}(/[A-Za-z0-9_.-]{1,64}){1,6}\Z")
# (names Windows keeps for devices, with any extension, are no file's name)
DEVICE_RE = re.compile(r"^(con|prn|aux|nul|com[0-9]|lpt[0-9]|conin\$|conout\$)(\..*)?\Z", re.I)
DUMP_PATH_RE = re.compile(r"^[A-Za-z0-9_.\-/]{1,160}\Z")
SHA_RE = re.compile(r"^[0-9a-f]{64}\Z")
KINDS = tuple(dumps.KINDS)
FOLDER_RE = re.compile(r"^(?P<id>[a-z0-9][a-z0-9-]{0,39})-RESOURCES-(?P<hash>[0-9a-f]{12})(?P<partial>\.partial-[a-z0-9-]+)?\Z")


class ResourceError(ValueError):
    """A resources block that is not valid, or a dump that is not one the mod accepts."""


def _num(v, what, lo, hi):
    if isinstance(v, str) and re.fullmatch(r"0x[0-9a-fA-F]{1,8}", v):
        v = int(v, 16)
    if not isinstance(v, int) or isinstance(v, bool) or not lo <= v <= hi:
        raise ResourceError("%s: a number from %d to %d" % (what, lo, hi))
    return v


def _text(v, what, most):
    if not isinstance(v, str) or len(v) > most or any(ord(c) < 32 for c in v):
        raise ResourceError("%s: text of at most %d characters" % (what, most))
    return v


def _sha(v, what):
    v = str(v).lower() if isinstance(v, str) else v
    if not isinstance(v, str) or not SHA_RE.match(v):
        raise ResourceError("%s: a sha256 (64 hex digits)" % what)
    return v


def _dump_path(v, what):
    if not isinstance(v, str) or not DUMP_PATH_RE.match(v) or any(p in ("", ".", "..") for p in v.split("/")):
        raise ResourceError("%s: a path inside the dump (letters, digits, _ . - /)" % what)
    return v


def parse(block):
    """The resources block checked and normalised; raises ResourceError."""
    if not isinstance(block, dict) or set(block) - {"sources", "files", "make"}:
        raise ResourceError("resources: {sources, files, make}")
    srcs = block.get("sources")
    if not isinstance(srcs, list) or not 1 <= len(srcs) <= MAX_SOURCES:
        raise ResourceError("resources.sources: a list of 1 to %d" % MAX_SOURCES)
    out = {"sources": [], "files": [], "make": []}
    ids = set()
    for s in srcs:
        if not isinstance(s, dict) or not SID_RE.match(str(s.get("id", ""))):
            raise ResourceError("resources source id: lower-case letters, digits and -")
        sid = s["id"]
        if sid in ids:
            raise ResourceError("resources source %s: named twice" % sid)
        ids.add(sid)
        kind = s.get("kind")
        if kind not in KINDS:
            raise ResourceError("resources source %s: kind is %s" % (sid, ", ".join(KINDS)))
        acc = s.get("accept")
        if not isinstance(acc, list) or not 1 <= len(acc) <= MAX_ACCEPT:
            raise ResourceError("resources source %s: accept is a list of 1 to %d" % (sid, MAX_ACCEPT))
        accepts, vids = [], set()
        for k, a in enumerate(acc):
            if not isinstance(a, dict):
                raise ResourceError("resources source %s: accept entries are objects" % sid)
            vid = str(a.get("id", "v%d" % (k + 1)))
            if not SID_RE.match(vid) or vid in vids:
                raise ResourceError("resources source %s: accept ids are distinct (letters, digits, -)" % sid)
            vids.add(vid)
            key = "volume_id" if kind == "ps1-disc" else "game_code"
            known = {"id", "label", key, "files", "sha256", "folder"}
            if kind in dumps.FOLDER_KINDS:   # (a game's folder: its paths are under the folder the player chose)
                known.discard("folder")
            if kind in ("pc98-hdi",) + dumps.FOLDER_KINDS and set(a) - known:
                raise ResourceError("resources source %s accept %s: unknown keys %s" % (
                    sid, vid, ", ".join(sorted(set(a) - known))))
            ent = {"id": vid, "label": _text(a.get("label", vid), "accept label", 80),
                   key: _text(a.get(key, ""), "accept " + key, 32), "files": {}, "sha256": None}
            # (dxlib-game, png-game: no game code either, as a PC-98 disk: game_code is the recipes' name for the
            # game, told by its files' sha256 alone)
            if kind == "pc98-hdi":   # (no game code on a PC-98 disk: game_code is the recipes' name for the game, and
                # folder the release's game folder on the disk; the variant is told by its files' sha256 alone)
                # ("*": anywhere on the disk; each path is searched for in every folder: read_in)
                f = a.get("folder", "")
                ent["folder"] = f if f in ("", "*") else _dump_path(f, "accept folder")
            fl = a.get("files", {})
            if not isinstance(fl, dict) or len(fl) > MAX_CHECKS:
                raise ResourceError("resources source %s accept %s: files is {path: sha256}, up to %d" % (sid, vid, MAX_CHECKS))
            for p, h in fl.items():
                if kind in ("gba-rom", "nes-rom"):
                    raise ResourceError("resources source %s: a GBA or NES ROM is checked by its whole sha256" % sid)
                ent["files"][_dump_path(p, "accept file")] = _sha(h, "accept file sha256")
            if a.get("sha256") is not None:
                if kind in ("ps1-disc", "pc98-hdi") + dumps.FOLDER_KINDS:
                    raise ResourceError("resources source %s: a disc or a game's folder is checked by its files (disc "
                                        "images differ)" % sid)
                ent["sha256"] = _sha(a["sha256"], "accept sha256")
            if not ent["files"] and not ent["sha256"]:
                raise ResourceError("resources source %s accept %s: name files to check (or a ROM's sha256)" % (sid, vid))
            accepts.append(ent)
        out["sources"].append({"id": sid, "kind": kind, "label": _text(s.get("label", sid), "source label", 80),
                               "hint": _text(s.get("hint", ""), "source hint", 300),
                               "required": s.get("required", True) is not False, "accept": accepts})
    fls = block.get("files")
    if not isinstance(fls, list) or not 1 <= len(fls) <= MAX_FILES:
        raise ResourceError("resources.files: a list of 1 to %d" % MAX_FILES)
    names, total = set(), 0
    for f in fls:
        if not isinstance(f, dict):
            raise ResourceError("resources.files: objects")
        name = f.get("name")
        if not isinstance(name, str) or not NAME_RE.match(name) or \
                any(p.startswith(".") or p.endswith(".") or DEVICE_RE.match(p) for p in name.split("/")):
            raise ResourceError("resources file %r: a name like raw/<source>/<path> (no part starting or ending "
                                "with a dot, no device names)" % (name,))
        key = name.lower()
        if key in names or any(n.startswith(key + "/") or key.startswith(n + "/") for n in names):
            raise ResourceError("resources file %s: named twice, or both a file and a folder" % name)
        names.add(key)
        src = next((s for s in out["sources"] if s["id"] == f.get("from")), None)
        if src is None:
            raise ResourceError("resources file %s: from is one of the sources" % name)
        get = f.get("get")
        if not isinstance(get, dict):
            raise ResourceError("resources file %s: get is {path} or {offset, size}" % name)
        if src["kind"] in ("gba-rom", "nes-rom") or "offset" in get:
            if src["kind"] in ("ps1-disc", "pc98-hdi") + dumps.FOLDER_KINDS or set(get) != {"offset", "size"}:
                raise ResourceError("resources file %s: get is {offset, size} (ROMs only)" % name)
            g = {"offset": _num(get["offset"], name + " offset", 0, 0x7FFFFFFF),
                 "size": _num(get["size"], name + " size", 1, dumps.MAX_FILE)}
        else:
            if set(get) != {"path"}:
                raise ResourceError("resources file %s: get is {path}" % name)
            g = {"path": _dump_path(get["path"], name + " path")}
        sha = f.get("sha256")
        vids = {a["id"] for a in src["accept"]}
        if isinstance(sha, dict):
            if not sha or set(sha) - vids:
                raise ResourceError("resources file %s: sha256 per variant names variants of %s" % (name, src["id"]))
            sha = {k: _sha(v, name + " sha256") for k, v in sha.items()}
        else:
            sha = _sha(sha, name + " sha256")
        size = f.get("size")
        if size is not None:
            size = _num(size, name + " size", 0, dumps.MAX_FILE)
            total += size
        out["files"].append({"name": name, "from": src["id"], "get": g, "sha256": sha, "size": size})
    if total > MAX_TOTAL:
        raise ResourceError("resources: more than %d MB in all" % (MAX_TOTAL >> 20))
    for s in out["sources"]:
        for a in s["accept"]:
            if not any(f["from"] == s["id"] and (not isinstance(f["sha256"], dict) or a["id"] in f["sha256"])
                       for f in out["files"]):
                raise ResourceError("resources source %s: no file is taken from its variant %s" % (s["id"], a["id"]))
    mk = block.get("make", [])
    if not isinstance(mk, list) or mk:
        raise ResourceError("resources.make must be empty: files are made from the resources by resource recipes (an "
                            "overlay's or a feature data file's build, or a package's make), not listed here")
    return out


def in_folder(accept, path):
    """A file's path on the dump: under the variant's game folder (a pc98-hdi accept's "folder"), else as given."""
    folder = accept.get("folder") or ""
    return folder + "/" + path if folder else path


def _variant(src, d, dump_path, cancel=None):
    """The id of the first accept entry of the source that the opened dump d is, or None (resources.identify)."""
    key = "volume_id" if src["kind"] == "ps1-disc" else "game_code"
    have = d.ident.get(key, "")
    codeless = getattr(d, "codeless", False)   # (a PC-98 disk: the variant is told by its files alone)
    whole, read = None, 0
    for a in src["accept"]:
        if cancel and cancel():
            raise ResourceError("stopped")
        if a[key] and a[key] != have and not codeless:
            continue
        ok = True
        if a["sha256"]:
            whole = whole or dumps.dump_sha256(d, dump_path)
            ok = whole == a["sha256"]
        for p, sha in a["files"].items():
            if not ok or (cancel and cancel()):
                break
            try:
                data = read_in(d, a, p, sha)
            except dumps.DumpError:
                ok = False
                continue
            read += len(data)
            if read > MAX_TOTAL:
                raise ResourceError("this mod checks more than %d MB of the dump: refused" % (MAX_TOTAL >> 20))
            ok = _sha_bytes(data) == sha
        if cancel and cancel():
            raise ResourceError("stopped")
        if ok:
            return a["id"]
    return None


def read_in(d, accept, path, sha=None):
    """A file of the dump for this variant: under its game folder (in_folder), or, when the folder is "*", the first
    file anywhere on the disk whose path ends with `path` and, when `sha` is given, whose sha256 is that one."""
    if accept.get("folder") != "*":
        return d.read_file(in_folder(accept, path))
    found = d.search(path)
    if not found:
        raise dumps.DumpError("%s is not on the disk" % path)
    data = None
    for p in found:
        data = d.read_file(p)
        if sha is None or _sha_bytes(data) == sha:
            return data
    return data   # (no copy with that sha256: the caller's check says so)


def spec_hash(block):
    """The resources block's hash (the folder's name ends with it)."""
    canon = json.dumps(block, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canon.encode()).hexdigest()[:12]


def folder_name(mod_id, block):
    return "%s-RESOURCES-%s" % (mod_id, spec_hash(block))


def _sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def _read_json(path):
    try:
        with open(path, "rb") as f:
            v = json.loads(f.read(1 << 20).decode("utf-8"))
        return v if isinstance(v, dict) else None
    except (OSError, ValueError, UnicodeDecodeError):
        return None


def _write_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, indent=1)
    for i in range(20):   # (Windows: a reader may hold the file open for a moment)
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if i == 19:
                raise
            time.sleep(0.05)


class Resources:
    """One mod's resources: its parsed block and its folder under `root` (the Mod Loader's hodmods folder)."""

    def __init__(self, root, mod_id, block):
        self.root, self.mod_id = root, mod_id
        self.spec = parse(block)
        self.hash = spec_hash(block)
        self.folder = os.path.join(root, "%s-RESOURCES-%s" % (mod_id, self.hash))
        # (a disc image picked inside a zip is copied here while it is read: the loader's data folder, next to root)
        self.temp_dir = os.path.join(os.path.dirname(os.path.abspath(root)), "dump-temp")

    # ------------------------------------------------------------ state
    def record(self):
        r = _read_json(os.path.join(self.folder, "resources.json"))
        if not r or r.get("format") != FORMAT or r.get("spec") != self.hash or r.get("mod") != self.mod_id:
            return {"sources": {}}
        if not isinstance(r.get("sources"), dict):
            r["sources"] = {}
        return r

    def files_for(self, sid, variant):
        """The files a source gives for a variant: [(file, expected sha256)]."""
        out = []
        for f in self.spec["files"]:
            if f["from"] != sid:
                continue
            sha = f["sha256"]
            if isinstance(sha, dict):
                if variant not in sha:
                    continue
                sha = sha[variant]
            out.append((f, sha))
        return out

    def status(self, deep=False):
        """{ready, sources: [{id, label, kind, required, hint, state: ready|missing|damaged, variant, found,
        accepts: [labels]}], folder, size}. Quick: the record and each file's size; deep: every sha256 again."""
        rec = self.record()
        out, ready, size = [], True, 0
        for s in self.spec["sources"]:
            r = rec["sources"].get(s["id"]) if isinstance(rec["sources"].get(s["id"]), dict) else None
            st = {"id": s["id"], "label": s["label"], "kind": s["kind"], "required": s["required"], "hint": s["hint"],
                  "accepts": [a["label"] for a in s["accept"]], "extensions": list(dumps.pick_extensions(s["kind"])),
                  "state": "missing", "variant": None, "found": None}
            if r and isinstance(r.get("variant"), str) and r["variant"] in {a["id"] for a in s["accept"]}:
                st["variant"], st["found"] = r["variant"], r.get("found")
                st["state"] = "ready"
                files = r.get("files") if isinstance(r.get("files"), dict) else {}
                for f, sha in self.files_for(s["id"], r["variant"]):
                    p = os.path.join(self.folder, *f["name"].split("/"))
                    info = files.get(f["name"])
                    try:
                        n = os.path.getsize(p)
                    except OSError:
                        st["state"] = "damaged"
                        break
                    size += n
                    if not isinstance(info, dict) or info.get("sha256") != sha or info.get("size") != n:
                        st["state"] = "damaged"
                        break
                    if deep:
                        with open(p, "rb") as fh:
                            if _sha_bytes(fh.read()) != sha:
                                st["state"] = "damaged"
                                break
            if s["required"] and st["state"] != "ready":
                ready = False
            out.append(st)
        return {"ready": ready, "sources": out, "folder": self.folder, "hash": self.hash,
                "size": size + _tree_size(os.path.join(self.folder, "out"))}   # (with the files made from them)

    def values(self, status=None):
        """What this player's resources hold, per source: {"res.<source>": hash of the files taken | "absent"} (not
        part of the online set code)."""
        st = status or self.status()
        out = {}
        for s in st["sources"]:
            if s["state"] != "ready":
                out["res." + s["id"]] = "absent"
                continue
            h = hashlib.sha256()
            for f, sha in self.files_for(s["id"], s["variant"]):
                h.update(f["name"].encode() + b"=" + sha.encode() + b";")
            out["res." + s["id"]] = h.hexdigest()[:12]
        return out

    def reader(self):
        """Read access to the files taken (Reader), for the Mod Loader's resource recipes; only for a ready mod."""
        return Reader(self)

    def path(self, name):
        """The file a "res:<name>" reference means: one of the block's files, taken from the variant recorded."""
        f = next((f for f in self.spec["files"] if f["name"] == name), None)
        if f is None:
            raise ResourceError("res:%s is not one of the mod's resources" % name)
        r = self.record()["sources"].get(f["from"])
        if not isinstance(r, dict) or name not in (r.get("files") or {}):
            raise ResourceError("res:%s has not been taken from your copy of the game" % name)
        return os.path.join(self.folder, *name.split("/"))

    # ------------------------------------------------------------ taking files out of a dump
    def identify(self, sid, dump_path, cancel=None, copying=None):
        """Open the dump as the source's kind and find which accepted variant it is -> (dump, variant) (the caller
        closes the dump). Raises ResourceError naming what the dump is. copying(done, total, member): told as a dump
        picked inside a zip is read out of it (cancel is checked between its chunks too)."""
        src = next((s for s in self.spec["sources"] if s["id"] == sid), None)
        if src is None:
            raise ResourceError("this mod has no source %s" % sid)
        try:
            d = dumps.open_dump(dump_path, src["kind"], temp_dir=self.temp_dir, progress=copying, cancel=cancel)
        except dumps.DumpError as e:
            if cancel and cancel():
                raise ResourceError("stopped") from None
            raise ResourceError("%s: %s" % (os.path.basename(dump_path), e)) from None
        try:
            key = "volume_id" if src["kind"] == "ps1-disc" else "game_code"
            if getattr(d, "collection", False):   # (a Steam collection: the first game it holds that is accepted)
                codes = None if any(not a[key] for a in src["accept"]) else {a[key] for a in src["accept"]}
                for g in d.candidates(codes):
                    try:
                        v = _variant(src, g, dump_path, cancel)
                    except BaseException:
                        g.close()
                        raise
                    if v:
                        d.close()
                        return g, v
                    g.close()
                raise ResourceError("%s is %s, which holds %s; none of them is one this mod accepts: it needs %s%s" % (
                    os.path.basename(dump_path), d.label, ", ".join(d.games),
                    " or ".join(a["label"] for a in src["accept"]),
                    "".join("; unreadable: " + s for s in d.skipped)))
            have = d.ident.get(key, "")
            codeless = getattr(d, "codeless", False)   # (a PC-98 disk: the variant is told by its files alone)
            v = _variant(src, d, dump_path, cancel)
            if v:
                return d, v
            if codeless:
                raise ResourceError("%s is %s, but its files are not those of %s (another game, or a modified or "
                                    "damaged copy?)" % (os.path.basename(dump_path), d.label,
                                                        " or ".join(a["label"] for a in src["accept"])))
            if any(a[key] and a[key] == have for a in src["accept"]):
                raise ResourceError("%s is %s, but one of its files is not the one this mod was made with (a modified, "
                                    "translated or damaged copy?): it needs %s" % (
                                        os.path.basename(dump_path), d.label, " or ".join(a["label"] for a in src["accept"])))
            raise ResourceError("%s is %s, which this mod does not accept: it needs %s" % (
                os.path.basename(dump_path), d.label, " or ".join(a["label"] for a in src["accept"])))
        except BaseException:
            d.close()
            raise

    def extract(self, sid, dump_path, progress=None, cancel=None):
        """Take the source's files out of the dump into the folder, checking each; then record them. progress(done,
        total, what) is called as it goes; cancel() returning True stops it (nothing is kept). -> status()."""
        progress = progress or (lambda *a: None)
        progress(0, 1, "Reading %s" % os.path.basename(dump_path))
        rec = self.record()
        others = 0
        for s, r in rec["sources"].items():   # (what the other sources hold: the cap counts it)
            for i in ((r.get("files") or {}).values() if s != sid and isinstance(r, dict) else ()):
                n = i.get("size") if isinstance(i, dict) else None
                others += n if isinstance(n, int) and not isinstance(n, bool) and n >= 0 else 0
        try:
            d, variant = self.identify(sid, dump_path, cancel, lambda n, t, m: progress(
                n, t, "Copying %s from the zip: %d MB of %d" % (m.replace("\\", "/").rsplit("/", 1)[-1], n >> 20,
                                                                (t + (1 << 20) - 1) >> 20)))
        except (dumps.DumpError, OSError, OverflowError, MemoryError) as e:
            raise ResourceError("%s: damaged or unreadable (%s)" % (os.path.basename(dump_path), e)) from None
        stage = self.folder + ".partial-" + sid
        ok = False
        try:
            files = self.files_for(sid, variant)
            if not files:
                raise ResourceError("this mod takes no files from %s" % d.label)
            acc = next(a for s in self.spec["sources"] if s["id"] == sid for a in s["accept"] if a["id"] == variant)
            shutil.rmtree(stage, ignore_errors=True)
            os.makedirs(stage)
            done, made, total = 0, {}, others
            for f, sha in files:
                if cancel and cancel():
                    raise ResourceError("stopped")
                what = f["get"].get("path") or "bytes %#x" % f["get"]["offset"]
                progress(done, len(files), "Taking %s (%d of %d)" % (what, done + 1, len(files)))
                try:
                    data = read_in(d, acc, f["get"]["path"], sha) if "path" in f["get"] else \
                        d.read_range(f["get"]["offset"], f["get"]["size"], sha) if getattr(
                            d, "ranges_by_content", False) else d.read_range(f["get"]["offset"], f["get"]["size"])
                except (dumps.DumpError, OSError, OverflowError, MemoryError) as e:
                    raise ResourceError("%s: %s" % (what, e)) from None
                total += len(data)
                if total > MAX_TOTAL:
                    raise ResourceError("this mod takes more than %d MB of files: refused" % (MAX_TOTAL >> 20))
                got = _sha_bytes(data)
                if got != sha:
                    raise ResourceError("%s from %s is not the file this mod was made with (its sha256 is %s..., "
                                        "expected %s...): a damaged or modified dump?" % (what, d.label, got[:12], sha[:12]))
                p = os.path.join(stage, *f["name"].split("/"))
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "wb") as fh:
                    fh.write(data)
                made[f["name"]] = {"sha256": sha, "size": len(data)}
                done += 1
            found = d.label
            arch = getattr(d, "archive", None)   # (picked inside a zip: which member, and its sha256)
            if cancel and cancel():   # (a stop that came during the last file: nothing is kept)
                raise ResourceError("stopped")
            ok = True
        finally:
            d.close()
            if not ok:   # (stopped or refused: nothing of it is kept)
                shutil.rmtree(stage, ignore_errors=True)
        # commit: move each file into the folder, then the record (until the record names them, they don't count);
        # files of this source's earlier variant that this one has not go
        rec = self.record()
        old = rec["sources"].get(sid) if isinstance(rec["sources"].get(sid), dict) else {}
        for name in (old.get("files") or {}):
            if self._ours(name) and name not in made:
                try:
                    os.remove(os.path.join(self.folder, *name.split("/")))
                except OSError:
                    pass
        rec["sources"].pop(sid, None)   # (the record without it first: a failed move never reads as ready)
        if old:
            _write_json(os.path.join(self.folder, "resources.json"), rec)
        os.makedirs(self.folder, exist_ok=True)
        for name in made:
            dst = os.path.join(self.folder, *name.split("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            os.replace(os.path.join(stage, *name.split("/")), dst)
        shutil.rmtree(stage, ignore_errors=True)
        rec.update(format=FORMAT, version=FORMAT_VERSION, mod=self.mod_id, spec=self.hash)
        rec.setdefault("sources", {})[sid] = {"variant": variant, "found": found, "files": made,
                                              "when": time.strftime("%Y-%m-%d %H:%M:%S")}
        if arch:
            rec["sources"][sid]["archive"] = {"zip": arch["zip"], "member": arch["member"], "sha256": arch["sha256"],
                                              **({"cue": arch["cue"]} if arch.get("cue") else {})}
        _write_json(os.path.join(self.folder, "resources.json"), rec)
        progress(len(made), len(made), "Done")
        return self.status()

    def _ours(self, name):
        """A name the record holds is one of the spec's (the record is a file on disk: never trusted for deletes)."""
        return isinstance(name, str) and any(f["name"] == name for f in self.spec["files"])

    def forget_source(self, sid):
        """Drop one source's files (the player chose another dump, or removed an optional one), and the files the
        resource recipes made from them (out/)."""
        from . import resrecipes
        resrecipes.forget(os.path.join(self.folder, "out"), sid)
        rec = self.record()
        r = rec["sources"].pop(sid, None)
        if isinstance(r, dict):
            for name in (r.get("files") or {}):
                if self._ours(name):
                    try:
                        os.remove(os.path.join(self.folder, *name.split("/")))
                    except OSError:
                        pass
            _write_json(os.path.join(self.folder, "resources.json"), rec)


def _tree_size(folder):
    """Bytes in the files under folder (0 when it is not there)."""
    n = 0
    for root, _dirs, files in os.walk(folder):
        for f in files:
            try:
                n += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return n


class Reader:
    """A ready mod's files, for the resource recipes (hodlib/resrecipes.py): read(name) gives a raw/ file, checked
    against the sha256 the block names (once per file version); dump(source) gives the files taken from one dump by
    their path in it; out_dir is where converted files are kept between checks (<folder>/out, local only)."""

    def __init__(self, res):
        self.res = res
        self.out_dir = os.path.join(res.folder, "out")
        self._ok = {}   # name -> (size, mtime_ns) of the version checked

    def sha256(self, name):
        """The sha256 the file must have (the variant recorded)."""
        f = next((f for f in self.res.spec["files"] if f["name"] == name), None)
        if f is None:
            raise ResourceError("res:%s is not one of the mod's resources" % name)
        r = self.res.record()["sources"].get(f["from"])
        sha = f["sha256"]
        if isinstance(sha, dict):
            sha = sha.get(r.get("variant")) if isinstance(r, dict) else None
        if not sha:
            raise ResourceError("res:%s has not been taken from your copy of the game" % name)
        return sha

    def read(self, name):
        p = self.res.path(name)
        try:
            st = os.stat(p)
            with open(p, "rb") as f:
                b = f.read()
        except OSError as e:
            raise ResourceError("res:%s can't be read (%s): choose your file again in the mod's settings" % (name, e)) from None
        if self._ok.get(name) != (st.st_size, st.st_mtime_ns):
            if _sha_bytes(b) != self.sha256(name):
                raise ResourceError("res:%s is damaged: choose your file again in the mod's settings" % name)
            self._ok[name] = (st.st_size, st.st_mtime_ns)
        return b

    def dump(self, sid):
        """The files taken from source sid, by their path in the dump: read_file(path), sha256(path)."""
        names = {f["get"]["path"]: f["name"] for f in self.res.spec["files"] if f["from"] == sid and "path" in f["get"]}
        rd = self

        class Dump:
            source = sid   # (recorded with the runs made from it: forget_source drops them)

            def read_file(self, path):
                if path not in names:
                    raise ResourceError("this mod takes no %s from that dump" % path)
                return rd.read(names[path])

            def sha256(self, path):
                if path not in names:
                    raise ResourceError("this mod takes no %s from that dump" % path)
                return rd.sha256(names[path])
        return Dump()


def delete_all(root, mod_id):
    """Delete every resources folder of a mod (when the mod itself is deleted). -> number removed."""
    n = 0
    for name in os.listdir(root) if os.path.isdir(root) else []:
        m = FOLDER_RE.match(name)
        if m and m.group("id") == mod_id and os.path.isdir(os.path.join(root, name)):
            shutil.rmtree(os.path.join(root, name), ignore_errors=True)
            n += 1
    return n


def sweep(root, keep, busy=()):
    """Remove leftover .partial folders, and resources folders whose mod is gone (keep: {mod id}: a folder of a mod
    still installed stays, even for an older version, until the mod is deleted). busy: ids of mods another process is
    taking files out for right now (Jobs.live): their folders, a .partial one too, are left alone. -> names removed."""
    gone = []
    for name in os.listdir(root) if os.path.isdir(root) else []:
        m = FOLDER_RE.match(name)
        full = os.path.join(root, name)
        if not m or not os.path.isdir(full) or m.group("id") in busy:
            continue
        if m.group("partial") or m.group("id") not in keep:
            shutil.rmtree(full, ignore_errors=True)
            gone.append(name)
    return gone


class Jobs:
    """Background extractions, one per mod: the page starts one and polls its progress."""

    BEAT = 5.0      # seconds between a running job's heartbeats in the registry
    STALE = 45.0    # a registry entry whose heartbeat is older than this is a stopped process's

    def __init__(self, registry=None):
        """registry: a folder (loader_data/work/jobs) where each running job leaves <mod id>.json with its process id
        and a heartbeat, so the Mod Loader's server and the editor's server (two processes, one Jobs each) see each
        other's jobs: view() answers for a job the other process runs, live() lists them."""
        self.lock = threading.Lock()
        self.jobs = {}
        self.registry = registry

    def _entry_path(self, mod_id):
        return os.path.join(self.registry, mod_id + ".json")

    def _write_entry(self, mod_id, j):
        if not self.registry:
            return
        try:
            os.makedirs(self.registry, exist_ok=True)
            path = self._entry_path(mod_id)
            with open(path + ".%d.tmp" % os.getpid(), "w", encoding="utf-8") as f:
                json.dump({"pid": os.getpid(), "source": j["source"], "done": j["done"], "total": j["total"],
                           "what": j["what"], "started": j["started"], "beat": time.time()}, f)
            os.replace(path + ".%d.tmp" % os.getpid(), path)
        except OSError:
            pass

    def _drop_entry(self, mod_id):
        if self.registry:
            try:
                path = self._entry_path(mod_id)
                with open(path, encoding="utf-8") as f:
                    if json.load(f).get("pid") != os.getpid():
                        return   # (another process's job now)
                os.remove(path)
            except (OSError, ValueError):
                pass

    def _foreign(self, mod_id):
        """The entry of a job another process is running (fresh heartbeat), or None."""
        if not self.registry:
            return None
        try:
            with open(self._entry_path(mod_id), encoding="utf-8") as f:
                e = json.load(f)
        except (OSError, ValueError):
            return None
        if not isinstance(e, dict) or e.get("pid") == os.getpid() or not isinstance(e.get("beat"), (int, float)):
            return None
        return e if time.time() - e["beat"] < self.STALE else None

    def live(self):
        """Ids of the mods another process is taking files out for right now."""
        out = set()
        try:
            names = os.listdir(self.registry) if self.registry else []
        except OSError:
            names = []
        for n in names:
            if n.endswith(".json") and self._foreign(n[:-5]):
                out.add(n[:-5])
        return out

    def start(self, res, sid, dump_path, on_done=None, then=None, then_what="Making the mod's files"):
        """Take source sid's files out of the dump in the background. then: called in the same job once they are
        taken (the job still running, its step then_what), such as the Mod Loader making the mod's files from them
        so that the next check finds them made; an error there leaves the extraction done (the check says it), and
        is kept in the job's "note"."""
        if sid not in {s["id"] for s in res.spec["sources"]}:
            raise ResourceError("this mod has no source %s" % sid)
        with self.lock:
            j = self.jobs.get(res.mod_id)
            if (j and j["state"] == "running") or self._foreign(res.mod_id):
                raise ResourceError("already taking files out for this mod")
            j = {"state": "running", "source": sid, "done": 0, "total": 1, "what": "Starting", "error": None,
                 "note": None, "cancel": False, "started": time.time()}
            self.jobs[res.mod_id] = j
        self._write_entry(res.mod_id, j)
        stop = threading.Event()

        def beat():
            while not stop.wait(self.BEAT):
                with self.lock:   # (not after the job ended: its entry was dropped under this lock)
                    if not stop.is_set():
                        self._write_entry(res.mod_id, j)

        if self.registry:
            threading.Thread(target=beat, daemon=True, name="resources-beat-" + res.mod_id).start()

        def run():
            try:
                res.extract(sid, dump_path, progress=lambda d, t, w: j.update(done=d, total=t, what=w),
                            cancel=lambda: j["cancel"])
                if then:
                    j.update(what=then_what)
                    try:
                        then()
                    except Exception as e:  # noqa: BLE001  (the files are taken: the next check makes them again
                        # and says what is wrong; kept here so the page and a log can tell it too)
                        j["note"] = "%s failed: %s" % (then_what, e if isinstance(e, (ValueError, OSError)) else
                                                       "%s: %s" % (type(e).__name__, e))
                j["state"] = "done"
            except (ResourceError, dumps.DumpError, OSError) as e:
                j.update(state="failed", error=str(e))
                shutil.rmtree(res.folder + ".partial-" + sid, ignore_errors=True)
            except Exception as e:  # noqa: BLE001
                j.update(state="failed", error="%s: %s" % (type(e).__name__, e))
                shutil.rmtree(res.folder + ".partial-" + sid, ignore_errors=True)
            with self.lock:
                stop.set()
                self._drop_entry(res.mod_id)
            if on_done:
                try:
                    on_done()
                except Exception:  # noqa: BLE001
                    pass
        threading.Thread(target=run, daemon=True, name="resources-" + res.mod_id).start()
        return self.view(res.mod_id)

    def clear(self, mod_id):
        """Forget a finished job's result (its files were removed since)."""
        with self.lock:
            j = self.jobs.get(mod_id)
            if j and j["state"] != "running":
                del self.jobs[mod_id]

    def view(self, mod_id):
        with self.lock:
            j = self.jobs.get(mod_id)
            if j is not None:
                return {k: v for k, v in j.items() if k != "cancel"}
        e = self._foreign(mod_id)   # (the other process's job: shown as running here too)
        if e:
            return {"state": "running", "source": e.get("source"), "done": e.get("done", 0), "total": e.get("total", 1),
                    "what": e.get("what", "Working"), "error": None, "note": None, "started": e.get("started"),
                    "other_process": True}
        return None

    def cancel(self, mod_id):
        with self.lock:
            j = self.jobs.get(mod_id)
            if j and j["state"] == "running":
                j["cancel"] = True
