"""Music packs (.hodmusic): DLC that only adds music tracks, made in the editor's Music tab or converted from an
older pack (an Xbox content package, a zip holding one, or an unpacked pack folder). The Mod Loader installs them.

What a music pack is in the game (the official Music Packs 1 and 2 have exactly this):
  000info/packageNN.dat            "PackageInfo\\r\\n"
  data/sound/bgmNN_def.dat         36 bytes per track: u32 text id, char[32] cue name. The text id is
                                   (package * 4) << 24 | 0x0C << 16 | index: the track's title is
                                   textresNN_<lang>.txrc, group 12, string `index` (counted from 0).
  data/sound/<cue>.xsb / .xwb      the track's sound bank and wave bank
  data/text/textresNN_<lang>.txrc  the titles (de, en, es, fr, it, ja)
  icon.png, data/text/*.png        pictures some packs carry (kept as they are)
The banks are copied byte for byte: some shared packs have sound banks whose checksum is not set, which the game
does not check (and xact.read_soundbank would refuse).

A .hodmusic is a zip:
  manifest.json   {"format": "hodmusic", "format_version": 1, "id", "uuid" (what the pack is, on every PC: the key code
                   uses; "id" stays the draft's folder name and the installed file's name), "title", "author", "summary", "created",
                   "made_with": {"tool", "version"}, "converted_from": "file name" (optional),
                   "tracks": [{"cue", "title", "titles": {lang: title}, "seconds", "rate", "channels", "codec",
                               "loop", "bytes"}]}
  package/...     the pack's files under package number 00 (installing renumbers them, as chapters are)
Installed packs live in <content>/HoDMusic_NN with a mod.json describing them (the loader's own list entry id in
"loader_id").

A soundtrack pack (format_version 2, hodlib/rommusic.py) holds only manifest.json: "recipe" (rommusic's recipe: the
game, and per track its source in that game, loop and gain), "rom" {"code", "name"} and the tracks as the author
rendered them (with each wave bank's "sha256"). It carries no audio: the Mod Loader renders it from the player's own
copy of the game (render_recipe_pack) into an ordinary .hodmusic of its own, which it installs. The Music tab makes
them from tracks picked in a game (add_rom_track; a draft's track with source "rom").

Drafts (the Music tab's packs while they are being made) live in projects/musicpacks/<id>/: pack.json, and sound/
for tracks that came with a converted pack (tracks from the music library are copied in when the pack is exported).
"""
import collections
import functools
import io
import json
import os
import re
import shutil
import struct
import tempfile
import threading
import time
import uuid
import zipfile
import zlib

from . import chapterpack, identity, library, ownfiles, pkgnum, safejson, saveio, stfs, toolcaps, txrc, version, xact, ziputil

EXT = ".hodmusic"
FORMAT = "hodmusic"
FORMAT_VERSION = 1
RECIPE_VERSION = 2   # (a soundtrack pack: recipes only, rendered from the player's own game: hodlib/rommusic.py)
PREFIX = "HoDMusic_"
TITLE_PREFIX = "HoD Music: "
LANGS = ("de", "en", "es", "fr", "it", "ja")
CUE_RE = re.compile(r"^[A-Za-z0-9_]{1,31}\Z")
ID_RE = re.compile(r"^[0-9a-f]{12}\Z")
MAX_TRACKS = 200
MAX_ENTRIES = 1024   # (files in one .hodmusic: 2 per track, its text and pictures)
MAX_SMALL_TOTAL = 64 << 20   # (all of a .hodmusic's files but its wave banks: cue banks, text, pictures)
MAX_BYTES = 1024 << 20         # a whole pack (the largest shared ones are ~60 MB)
MAX_SMALL = 8 << 20            # a pack file that is not a wave bank (def, text, sound bank, picture)
MAX_PICTURES, MAX_PICTURE_BYTES = 32, 16 << 20
MAX_FILE = 272 << 20           # one file of a pack: the largest track the Bigger sound and object memory game mod holds
#                                (music.max_track(), ~190 MB at 192 MiB), with room for larger sizes
TRACK_BUDGET = 5138432         # the largest shipped music bank (Music Pack 1): plays on any stage
DRAFTS = os.path.join(library.ROOT, "projects", "musicpacks")
EXPORTS = os.path.join(DRAFTS, "exports")
ROMS_FILE = _ROMS_FILE = os.path.join(DRAFTS, "roms.json")   # (the list before Your games, hodlib/gamelibrary.py: read in once)
SHA_RE = re.compile(r"^[0-9a-f]{64}\Z")
TEXT_GROUP = 12
# Packages above 63 name another package's text bank (chapterpack.text_bank) except on a game with "wide-text-banks",
# where titlepack.sync puts their ids right: the Mod Loader picks the number (chapterpack.top_package).
MAX_PACKAGE = chapterpack.MAX_PACKAGE


class MusicPackError(ValueError):
    pass


_DRAFT_LOCK = threading.RLock()   # (the editor's server answers requests in threads: one draft change at a time)


def _locked(fn):
    @functools.wraps(fn)
    def run(*a, **kw):
        with _DRAFT_LOCK:
            return fn(*a, **kw)
    return run


# ---------------------------------------------------------------- identity (UUID design piece B4)
def _own_uuid(v):
    """The uuid a pack is written with: the one given, or a new one (a pack made now)."""
    if v is None:
        return identity.mint()
    try:
        return identity.parse(v, "the pack's uuid")
    except identity.IdentityError as e:
        raise MusicPackError(str(e))


def _pack_uuid(v, pack_id):
    """The uuid of a pack read from a file: its own; a pack made before UUIDs gets v5(NS_HOD, "hodmusic/<id>") (legacy
    support for the next release only, identity.LEGACY_NAMES; the id is random per pack, so every PC agrees)."""
    if v is not None:
        try:
            return identity.parse(v, "its uuid")
        except identity.IdentityError as e:
            raise MusicPackError("damaged pack: %s" % e)
    try:
        return identity.migrate_hodmusic(pack_id)
    except identity.IdentityError:
        if identity.legacy_allowed():
            raise
        raise MusicPackError("this pack was made for an older version: it has no uuid. Open it in a release that "
                             "still reads those, and export it again")


def _fork_note(v):
    """A "forked_from" note ({"uuid", "name"}: shown in details, never matched), or None when damaged."""
    try:
        u, n = identity.read_ref(v, "forked_from")
    except identity.IdentityError:
        return None
    return identity.ref(u, n[:60])


# ---------------------------------------------------------------- reading packs from anywhere
def _is_stfs(b):
    return b[:4] in stfs.MAGICS


def _norm(path):
    p = path.replace("\\", "/").lstrip("/")
    while p.startswith("./"):
        p = p[2:]
    parts = p.split("/")
    if any(x in ("", ".", "..") or ":" in x or ziputil.DEVICE_RE.match(x) for x in parts):
        raise MusicPackError("unsafe file name in the pack: %r" % path)
    return p


JUNK = re.compile(r"(^|/)(__MACOSX|\.[^/]*|thumbs\.db|desktop\.ini)(/|\Z)|\.(txt|nfo|url|md|rtf|pdf|jpg|jpeg|htm|html)\Z",
                  re.I)


def _junk(path):
    """Files that come along with shared packs but are no part of them (a readme, Explorer's and macOS's leftovers)."""
    return bool(JUNK.search(path.replace("\\", "/")))


def _tree_root(names):
    """The folder (prefix) holding a pack's 000info/packageNN.dat among `names`; None when there is none."""
    roots = set()
    for k in names:
        if re.match(r"^(.*?)(?:^|/)000info/package%s\.dat\Z" % pkgnum.NUM, k, re.I):
            roots.add(k[:len(k) - len(k.split("/")[-1]) - len("000info/")])
    if len(roots) > 1:
        raise MusicPackError("this holds more than one pack (%d package folders): give one at a time" % len(roots))
    return roots.pop() if roots else None


def _collect(entries, read, limit=None):
    """{path in the pack: bytes} of the pack among `entries` ([(path, declared size)]); read(path) -> bytes. Only
    files a music pack can hold are read, each and all capped (a small hostile zip or package can't make it read
    gigabytes); other files become empty placeholders, so parse_files names them. None when there is no pack."""
    sizes = {_norm(p): s for p, s in entries if not _junk(p)}
    root = _tree_root(sizes)
    if root is None:
        return None
    limit = MAX_BYTES if limit is None else limit
    out, total = {}, 0
    for p, s in sizes.items():
        if not p.startswith(root) or len(p) == len(root):
            continue
        rel = p[len(root):]
        if not ALLOWED.match(rel):
            if rel.lower().startswith(("data/", "000info/")):
                out[rel] = b""   # (a file the game would read that no music pack has: parse_files names it)
            continue
        if s > MAX_FILE:
            raise MusicPackError("%s is too large for a music pack (%d MB)" % (rel, s >> 20))
        total += s
        if total > limit:
            raise MusicPackError("this holds too much for a music pack (more than %d MB)" % (limit >> 20))
        b = read(p)
        if len(b) != s:
            raise MusicPackError("%s is damaged (its size is not what the pack says)" % rel)
        out[rel] = b
    return out


def _from_tree(files):
    """{relative path: bytes} of a pack folder that may sit inside other folders (a zip of a folder): the part from
    the folder holding 000info/ down."""
    return _collect([(k, len(v)) for k, v in files.items()], lambda p: files[p])


def _zip_read(z, name, limit=None):
    """One zip entry's bytes, read through a bounded stream: never more than its declared size (and `limit`), however
    its data is compressed (z.read() would inflate a whole hostile stream first). Only stored and deflated entries."""
    try:
        return ziputil.bounded_read(z, name, limit)
    except ziputil.ZipLimitError as e:
        raise MusicPackError(str(e))


def read_source(data, name="", info=None):
    """The pack's files ({path: bytes}) from an Xbox content package's bytes, a zip (holding one, or a pack folder)
    or a folder path. Raises MusicPackError with what was found instead."""
    if isinstance(data, str) and os.path.isdir(data):
        entries = []
        for dp, _, fs in os.walk(data):
            for f in fs:
                full = os.path.join(dp, f)
                entries.append((os.path.relpath(full, data).replace("\\", "/"), os.path.getsize(full)))
                if len(entries) > 10000:
                    raise MusicPackError("that folder holds too many files to be a music pack")
        tree = _collect(entries, lambda p: open(os.path.join(data, *p.split("/")), "rb").read())
        if tree is None:
            raise MusicPackError("that folder is not an unpacked pack (no 000info/packageNN.dat in it)")
        return tree
    if isinstance(data, str):
        if os.path.getsize(data) > MAX_BYTES:
            raise MusicPackError("that file is too large for a music pack")
        data = open(data, "rb").read()
    if len(data) > MAX_BYTES:
        raise MusicPackError("that file is too large for a music pack")
    if _is_stfs(data):
        try:
            pkg = stfs.Stfs(data)
            if info is not None:
                info["display_name"] = pkg.display_name
            # (files may share blocks: all together can't hold more than the package itself)
            tree = _collect([(e["path"], e["size"]) for e in pkg.files if not e["dir"]], pkg.read, min(MAX_BYTES, len(data)))
        except stfs.StfsError as e:
            raise MusicPackError("the Xbox content package can't be read: %s" % e)
        if tree is None:
            raise MusicPackError("this Xbox content package is not a music pack (no 000info/packageNN.dat)")
        return tree
    if data[:2] == b"PK":
        try:
            ziputil.check_directory(data, 10000)
            z = ziputil.SafeZip(io.BytesIO(data), max_entries=10000)
        except ziputil.ZipLimitError as e:
            raise MusicPackError("that zip can't be a music pack: %s" % e)
        except (zipfile.BadZipFile, OSError, NotImplementedError, ValueError, EOFError, zlib.error) as e:
            raise MusicPackError("the zip can't be read: %s" % e)
        infos = [i for i in z.infolist() if not i.is_dir()]
        if len(infos) > 10000:
            raise MusicPackError("that zip holds too many files to be a music pack")
        if "manifest.json" in z.namelist():
            try:
                fmt = safejson.loads(_zip_read(z, "manifest.json", 1 << 20).decode("utf-8")).get("format")
            except (ValueError, UnicodeDecodeError, AttributeError, MusicPackError):
                fmt = None
            if fmt == FORMAT:
                raise MusicPackError("this is already a .hodmusic pack: add it in the Mod Loader")
            raise MusicPackError("this is a chapter or game mod, not a music pack: add it in the Mod Loader's Mods list")
        # A content package inside (the usual way packs are shared, with a readme next to it)?
        inner = []
        for i in infos:
            if 0xA000 <= i.file_size <= MAX_BYTES and i.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                try:
                    with z.open(i) as f:
                        if _is_stfs(f.read(4)):
                            inner.append(i)
                except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError, EOFError, zlib.error, ValueError):
                    continue   # (an unreadable readme or picture beside the package: not the pack)
        if len(inner) > 1:
            raise MusicPackError("this zip holds %d Xbox content packages: give one at a time" % len(inner))
        if inner:
            return read_source(_zip_read(z, inner[0], MAX_BYTES), inner[0].filename, info)
        by_norm = {}
        for i in infos:
            try:
                by_norm[_norm(i.filename)] = i
            except MusicPackError:
                continue
        tree = _collect([(i.filename, i.file_size) for i in infos], lambda p: _zip_read(z, by_norm[p], MAX_FILE))
        if tree is None:
            raise MusicPackError("no music pack in this zip (no Xbox content package and no 000info/packageNN.dat)")
        return tree
    raise MusicPackError("%s is not a music pack: give the pack's Xbox content file (as shared, no extension), a zip "
                         "holding it, or an unpacked pack folder" % (name or "this file"))


def _track_info(xwb):
    """Format, length and loop of a track's wave bank (what the Music tab shows)."""
    try:
        wb = xact.read_wavebank(xwb)
        e = wb.entries[0]
        codec = xact.TAG_NAMES.get(e.fmt.tag, "?") if isinstance(xact.TAG_NAMES, dict) else xact.TAG_NAMES[e.fmt.tag]
        rate = e.fmt.rate or 1
        return {"codec": str(codec), "rate": int(e.fmt.rate), "channels": int(e.fmt.channels),
                "seconds": round(e.duration / rate, 2), "loop": bool(e.loop_length),
                "loop_start_s": round(e.loop_start / rate, 2), "bytes": len(xwb)}
    except (ValueError, IndexError, struct.error, KeyError):
        return {"codec": "?", "rate": 0, "channels": 0, "seconds": 0, "loop": False, "loop_start_s": 0, "bytes": len(xwb)}


ALLOWED = re.compile(r"^(000info/package" + pkgnum.NUM + r"\.dat|data/sound/[A-Za-z0-9_]{1,31}\.(xsb|xwb)|data/sound/bgm" +
                     pkgnum.NUM + r"_def\.dat|data/text/textres" + pkgnum.NUM + r"_[a-z]{2}\.txrc|icon\.png|data/text/(?!(con|prn|aux|nul|com\d|lpt\d)\.)"
                     r"[A-Za-z0-9_ -]{1,40}\.png)\Z", re.I)


def parse_files(files, source=""):
    """Check that `files` ({path: bytes}) are a music pack and read its tracks.
    Returns {"package", "tracks": [{cue, titles, ...}], "pictures": {path: bytes}, "banks": {cue: (xsb, xwb)}}."""
    low = {k.lower(): k for k in files}
    if len(low) != len(files):   # (Windows folders: two names of one file, and which one wins is chance)
        n = collections.Counter(k.lower() for k in files)
        twice = sorted(k for k in files if n[k.lower()] > 1)
        raise MusicPackError("this pack has the same file twice in different case (%s)" % ", ".join(twice[:2]))
    # (a .hodmusic file's package has the number 0: package_files)
    pk = [m for m in (re.fullmatch(r"000info/package(%s)\.dat" % pkgnum.NUM, k) for k in low) if m]
    if len(pk) != 1:
        raise MusicPackError("not a pack: it needs exactly one 000info/packageNN.dat (found %d)" % len(pk))
    pkg = int(pk[0][1])
    other = sorted(k for k in files if not ALLOWED.match(k))
    if other:
        kinds = "stages" if any("/stage/" in o.lower() or "/arc/" in o.lower() for o in other) else \
            "characters" if any(o.lower().endswith(".dll") or "/chr" in o.lower() for o in other) else "other files"
        raise MusicPackError("this pack has %s, not only music (%s%s): only music packs can be converted"
                             % (kinds, ", ".join(other[:3]), " …" if len(other) > 3 else ""))
    defn = low.get("data/sound/bgm%02d_def.dat" % pkg)
    if not defn:
        raise MusicPackError("no data/sound/bgm%02d_def.dat: this pack lists no music" % pkg)
    d = files[defn]
    if not d or len(d) % 36:
        raise MusicPackError("bgm%02d_def.dat is damaged (%d bytes, not a whole number of 36-byte tracks)" % (pkg, len(d)))
    if len(d) // 36 > MAX_TRACKS:   # (before any wave bank is read)
        raise MusicPackError("this pack has %d tracks; at most %d" % (len(d) // 36, MAX_TRACKS))
    titles = {}
    for lang in LANGS:
        k = low.get("data/text/textres%02d_%s.txrc" % (pkg, lang))
        if k:
            try:
                titles[lang] = txrc.read_group(files[k], 0, TEXT_GROUP, MAX_TRACKS + 1)
            except (ValueError, IndexError, struct.error):
                titles[lang] = []
    tracks, banks, seen = [], {}, set()
    for o in range(0, len(d), 36):
        tid, raw = struct.unpack_from(">I32s", d, o)
        cue = raw.split(b"\0")[0].decode("latin-1")
        if not CUE_RE.match(cue):
            raise MusicPackError("track %d has a bad music name %r" % (o // 36 + 1, cue))
        if cue.lower() in seen:
            raise MusicPackError("the music name %s is listed twice" % cue)
        seen.add(cue.lower())
        xsb, xwb = low.get("data/sound/%s.xsb" % cue.lower()), low.get("data/sound/%s.xwb" % cue.lower())
        if not (xsb and xwb):
            raise MusicPackError("track %s has no %s.xsb / .xwb in the pack" % (cue, cue))
        idx = tid & 0xFFFF
        t = {lang: (titles[lang][idx] if idx < len(titles[lang]) else "") for lang in titles}
        main = (t.get("en") or next((v for v in t.values() if v), "") or cue).replace("\n", " ").strip()
        tracks.append(dict(_track_info(files[xwb]), cue=cue, title=main[:80],
                           titles={k: v.replace("\n", " ")[:80] for k, v in t.items() if v}))
        banks[cue] = (files[xsb], files[xwb])
    if not tracks:
        raise MusicPackError("this pack lists no tracks")
    if len(tracks) > MAX_TRACKS:
        raise MusicPackError("this pack has %d tracks; at most %d" % (len(tracks), MAX_TRACKS))
    pictures = {k: v for k, v in files.items() if k.lower().endswith(".png")}
    if len(pictures) > MAX_PICTURES or sum(len(v) for v in pictures.values()) > MAX_PICTURE_BYTES:
        raise MusicPackError("this pack has too many or too large pictures (at most %d, %d MB in all)"
                             % (MAX_PICTURES, MAX_PICTURE_BYTES >> 20))
    big = [k for k, v in files.items() if not k.lower().endswith(".xwb") and len(v) > MAX_SMALL]
    if big:
        raise MusicPackError("%s is too large for a music pack file (at most %d MB)" % (big[0], MAX_SMALL >> 20))
    return {"package": pkg, "tracks": tracks, "banks": banks, "pictures": pictures}


# ---------------------------------------------------------------- the package files for a number
def package_files(tracks, banks, pictures, pkg):
    """The pack's files for package number `pkg`: {path: bytes}. tracks: [{cue, title, titles}] in order."""
    out = {"000info/package%02d.dat" % pkg: b"PackageInfo\r\n"}
    defs = b""
    for i, t in enumerate(tracks):
        defs += struct.pack(">I32s", chapterpack.text_bank(pkg) | TEXT_GROUP << 16 | i, t["cue"].encode("ascii"))
        xsb, xwb = banks[t["cue"]]
        out["data/sound/%s.xsb" % t["cue"]] = xsb
        out["data/sound/%s.xwb" % t["cue"]] = xwb
    out["data/sound/bgm%02d_def.dat" % pkg] = defs
    for lang in LANGS:
        group = [((t.get("titles") or {}).get(lang) or t["title"]).strip() or t["cue"] for t in tracks]
        cats = [[] for _ in range(17)]
        cats[TEXT_GROUP] = group
        out["data/text/textres%02d_%s.txrc" % (pkg, lang)] = txrc.write([cats])
    for k, v in pictures.items():
        out[k] = v
    return out


def _text(v):
    """str(v) that can be written as UTF-8 (a lone surrogate from JSON becomes "?")."""
    return str(v).encode("utf-8", "replace").decode("utf-8")


def _clean_track(t):
    if not isinstance(t, dict) or not CUE_RE.match(str(t.get("cue", ""))):
        raise MusicPackError("a track has a bad music name")
    titles = t.get("titles") if isinstance(t.get("titles"), dict) else {}
    num = lambda k, d=0: (float(t.get(k)) if isinstance(t.get(k), (int, float)) and t.get(k) == t.get(k)  # noqa: E731
                          and abs(t.get(k)) < 1e9 else d)
    cue = str(t["cue"])   # (a number or true in a manifest is no music name: kept as the text that was checked)
    return {"cue": cue, "title": _text(t.get("title") or cue).replace("\n", " ")[:80],
            "titles": {k: _text(v).replace("\n", " ")[:80] for k, v in titles.items() if k in LANGS and v},
            "seconds": num("seconds"), "rate": int(num("rate")), "channels": int(num("channels")),
            "codec": str(t.get("codec") or "?")[:12], "loop": bool(t.get("loop")), "bytes": int(num("bytes"))}


# ---------------------------------------------------------------- .hodmusic files
def write_hodmusic(out_path, meta, tracks, banks, pictures):
    """Write a .hodmusic. meta: {id, title, author, summary, converted_from?}."""
    if not tracks:
        raise MusicPackError("a music pack needs at least one track")
    if len(tracks) > MAX_TRACKS:
        raise MusicPackError("at most %d tracks in one pack" % MAX_TRACKS)
    cues = [t["cue"].lower() for t in tracks]
    if len(set(cues)) != len(cues):
        raise MusicPackError("a music name is in the pack twice")
    from . import music
    for t in tracks:   # (the real banks, not the draft's word: a library track may have been imported again)
        n = len(banks[t["cue"]][1])
        if n > min(MAX_FILE, music.max_track()):
            raise MusicPackError(music.heap_note(n, '"%s"' % t.get("title", t["cue"])))
    tracks = [dict(t, bytes=len(banks[t["cue"]][1])) for t in tracks]
    if sum(len(x) + len(y) for x, y in (banks[t["cue"]] for t in tracks)) > MAX_BYTES:
        raise MusicPackError("this pack is too large (more than %d MB in all): make two packs" % (MAX_BYTES >> 20))
    man = {"format": FORMAT, "format_version": FORMAT_VERSION, "id": meta.get("id") or uuid.uuid4().hex[:12],
           "uuid": _own_uuid(meta.get("uuid")),
           "title": _text(meta.get("title") or "Music pack").replace("\n", " ").strip()[:60],
           "author": _text(meta.get("author") or "")[:60], "summary": _text(meta.get("summary") or "")[:400],
           "created": time.strftime("%Y-%m-%d %H:%M:%S"),
           "made_with": {"tool": "HoD Editor Music tab", "version": version.VERSION},
           "tracks": [_clean_track(t) for t in tracks]}
    need = _need_or_refuse(man["tracks"])
    man["needs_sound_heap_mib"] = need   # (16: the stock game; more: the Bigger sound and object memory game mod)
    if meta.get("converted_from"):
        man["converted_from"] = _text(meta["converted_from"])[:120]
    if isinstance(meta.get("forked_from"), dict):
        man["forked_from"] = _fork_note(meta["forked_from"])
    files = package_files(man["tracks"], banks, pictures, 0)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    tmp = "%s.%s.tmp" % (out_path, uuid.uuid4().hex[:6])
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("manifest.json", json.dumps(man, indent=1, ensure_ascii=False))
            for k, v in files.items():
                # (banks hardly shrink: stored, so a pack opens fast)
                z.writestr(zipfile.ZipInfo("package/" + k, (2026, 1, 1, 0, 0, 0)), v,
                           zipfile.ZIP_STORED if k.endswith(".xwb") else zipfile.ZIP_DEFLATED)
        chapterpack.retry(os.replace, tmp, out_path)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    return man


def read_hodmusic(path_or_bytes):
    """(manifest, {path under package/: bytes}) of a .hodmusic, checked: what the pack's files say must be what its
    manifest says (the loader shows the manifest; the game reads the files)."""
    try:
        src = io.BytesIO(path_or_bytes) if isinstance(path_or_bytes, (bytes, bytearray)) else path_or_bytes
        ziputil.check_directory(src, MAX_ENTRIES)
        z = ziputil.SafeZip(src, max_entries=MAX_ENTRIES)
    except ziputil.ZipLimitError as e:
        raise MusicPackError("damaged pack (%s)" % e)
    except (zipfile.BadZipFile, OSError, NotImplementedError, ValueError, EOFError, zlib.error) as e:   # (whatever zipfile raises on a damaged file list)
        raise MusicPackError("not a .hodmusic file (%s)" % e)
    with z:
        infos = [i for i in z.infolist() if not i.is_dir()]
        if "manifest.json" not in z.namelist():
            raise MusicPackError("not a .hodmusic file (no manifest.json)")
        if sum(i.file_size for i in infos) > MAX_BYTES:
            raise MusicPackError("this pack is too large")
        try:
            man = safejson.loads(_zip_read(z, "manifest.json", 1 << 20).decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as e:
            raise MusicPackError("its manifest.json is damaged (%s)" % e)
        if not isinstance(man, dict) or man.get("format") != FORMAT:
            raise MusicPackError("not a .hodmusic file")
        if not isinstance(man.get("format_version"), int) or man["format_version"] > RECIPE_VERSION:
            raise MusicPackError("this pack was made by newer tools (format %s): update the HoD Editor tools"
                                 % man.get("format_version"))
        if sum(i.file_size for i in infos if not i.filename.lower().endswith(".xwb")) > MAX_SMALL_TOTAL:
            raise MusicPackError("damaged pack: its small files are too large in all")
        if man["format_version"] == RECIPE_VERSION:
            if any(i.filename != "manifest.json" for i in infos):
                raise MusicPackError("damaged soundtrack pack: it holds files (a soundtrack pack is its manifest only)")
            return _read_recipe(man), {}, None
        used = {str(t.get("cue", "")).lower() for t in (man.get("tracks") if isinstance(man.get("tracks"), list) else [])
                if isinstance(t, dict)}
        files, seen, n_pics, pic_bytes = {}, set(), 0, 0
        for i in infos:
            if i.filename == "manifest.json" or not i.filename.startswith("package/"):
                continue
            rel = _norm(i.filename[len("package/"):])
            low = rel.lower()
            if low.startswith("data/sound/") and low.endswith((".xsb", ".xwb")) \
                    and low[len("data/sound/"):-4] not in used:   # (write_hodmusic writes no others)
                raise MusicPackError("damaged pack: %s belongs to no track" % rel)
            if low in seen:
                raise MusicPackError("damaged pack: %s is in it twice" % rel)
            seen.add(low)
            if low.endswith(".png"):
                n_pics, pic_bytes = n_pics + 1, pic_bytes + i.file_size
                if n_pics > MAX_PICTURES or pic_bytes > MAX_PICTURE_BYTES:
                    raise MusicPackError("damaged pack: too many or too large pictures")
            if not ALLOWED.match(rel):
                raise MusicPackError("damaged pack: %s is no part of a music pack" % rel)
            if rel.lower().endswith(".xwb"):
                if i.compress_type != zipfile.ZIP_STORED:   # (as write_hodmusic stores them: nothing to inflate)
                    raise MusicPackError("damaged pack: %s is compressed" % rel)
                if i.file_size > MAX_FILE:
                    raise MusicPackError("%s is too large" % rel)
            elif i.file_size > MAX_SMALL:
                raise MusicPackError("damaged pack: %s is too large" % rel)
            files[rel] = _zip_read(z, i)
        pics = [k for k in files if k.lower().endswith(".png")]
        if len(pics) > MAX_PICTURES or sum(len(files[k]) for k in pics) > MAX_PICTURE_BYTES:
            raise MusicPackError("damaged pack: too many or too large pictures")
    parsed = parse_files(files)
    if parsed["package"] != 0:
        raise MusicPackError("damaged pack (stored under package %d)" % parsed["package"])
    tracks = man.get("tracks")
    if not isinstance(tracks, list) or not all(isinstance(t, dict) for t in tracks) or \
            [str(t.get("cue", "")) for t in tracks] != [t["cue"] for t in parsed["tracks"]]:
        raise MusicPackError("damaged pack: its manifest and its music list differ")
    pid = str(man.get("id") or "") if ID_RE.match(str(man.get("id") or "")) else uuid.uuid4().hex[:12]
    man = dict(man, id=pid, uuid=_pack_uuid(man.get("uuid"), pid), no_uuid=man.get("uuid") is None,
               title=_text(man.get("title") or "Music pack").replace("\n", " ")[:60],
               author=_text(man.get("author") or "")[:60], summary=_text(man.get("summary") or "")[:400],
               tracks=[dict(_clean_track(m), **{k: p[k] for k in ("codec", "rate", "channels", "seconds", "loop", "bytes")})
                       for m, p in zip(tracks, parsed["tracks"])])
    if "forked_from" in man:
        man["forked_from"] = _fork_note(man["forked_from"])
        if man["forked_from"] is None:
            del man["forked_from"]
    man["cues"] = [t["cue"] for t in man["tracks"]]
    man["banks"] = man["cues"]
    need = _need_or_refuse(man["tracks"])   # (from the files, not the manifest's word)
    man["needs_sound_heap_mib"] = need
    return man, files, parsed


def read_manifest(path_or_bytes):
    return read_hodmusic(path_or_bytes)[0]


def lacks_uuid(path):
    """A .hodmusic whose manifest has no "uuid" (made before UUIDs: still read, legacy): its manifest only, not its
    banks (the Music tab's exports list asks for each file). False for a file that can't be read."""
    try:
        with ziputil.SafeZip(path) as z:
            man = safejson.loads(_zip_read(z, "manifest.json", 1 << 20).decode("utf-8"))
        return isinstance(man, dict) and man.get("uuid") is None
    except Exception:  # noqa: BLE001  (a damaged pack: the Mod Loader says why)
        return False


def _read_recipe(man):
    """A soundtrack pack's manifest, checked: its recipe (rommusic.parse) and the tracks the author rendered."""
    from . import music, rommusic, romsound
    try:
        recipe = rommusic.parse(man.get("recipe"))
    except rommusic.RomMusicError as e:
        raise MusicPackError("damaged soundtrack pack (%s)" % e)
    tracks = man.get("tracks")
    if not isinstance(tracks, list) or [str(t.get("cue", "")) if isinstance(t, dict) else None for t in tracks] != \
            [t["cue"] for t in recipe["tracks"]]:
        raise MusicPackError("damaged soundtrack pack: its manifest and its recipe differ")
    out = []
    for t, r in zip(tracks, recipe["tracks"]):
        c = _clean_track(dict(t, title=r["title"], titles=r["titles"]))
        if not 0 <= c["bytes"] <= MAX_FILE:
            raise MusicPackError("damaged soundtrack pack: a track's size")
        c.update(codec="PCM", rate=r["rate"], channels=r["channels"],
                 sha256=str(t.get("sha256") or "") if SHA_RE.match(str(t.get("sha256") or "")) else "")
        out.append(c)
    pid = str(man.get("id") or "") if ID_RE.match(str(man.get("id") or "")) else uuid.uuid4().hex[:12]
    code = recipe["rom"]
    m = {"format": FORMAT, "format_version": RECIPE_VERSION, "id": pid, "uuid": _pack_uuid(man.get("uuid"), pid),
         "title": _text(man.get("title") or "Music pack").replace("\n", " ")[:60],
         "author": _text(man.get("author") or "")[:60], "summary": _text(man.get("summary") or "")[:400],
         "created": _text(man.get("created") or "")[:20], "made_with": man.get("made_with"),
         "tracks": out, "recipe": recipe, "rom": {"code": code, "name": romsound.ROMS[code]["name"]},
         "soundtrack": True, "no_uuid": man.get("uuid") is None}
    if "forked_from" in man and _fork_note(man["forked_from"]):
        m["forked_from"] = _fork_note(man["forked_from"])
    m["cues"] = [t["cue"] for t in out]
    m["banks"] = m["cues"]
    need = _need_or_refuse(out)
    m["needs_sound_heap_mib"] = need
    return m


def write_recipe_pack(out_path, meta, recipe, infos):
    """Write a soundtrack pack (manifest only): meta {id, uuid, title, author, summary, forked_from?}, recipe (parsed),
    infos {cue: {seconds, rate, channels, loop, bytes, sha256}} as rendered here."""
    from . import music, rommusic, romsound
    man = {"format": FORMAT, "format_version": RECIPE_VERSION, "id": meta.get("id") or uuid.uuid4().hex[:12],
           "uuid": _own_uuid(meta.get("uuid")),
           "title": _text(meta.get("title") or "Music pack").replace("\n", " ").strip()[:60],
           "author": _text(meta.get("author") or "")[:60], "summary": _text(meta.get("summary") or "")[:400],
           "created": time.strftime("%Y-%m-%d %H:%M:%S"),
           "made_with": {"tool": "HoD Editor Music tab", "version": version.VERSION},
           "rom": {"code": recipe["rom"], "name": romsound.ROMS[recipe["rom"]]["name"]},
           "recipe": rommusic.plain(recipe),
           "tracks": [dict(_clean_track(dict(infos[t["cue"]], cue=t["cue"], title=t["title"], titles=t["titles"],
                                             codec="PCM")), sha256=infos[t["cue"]]["sha256"])
                      for t in recipe["tracks"]]}
    for t in man["tracks"]:
        if t["bytes"] > min(MAX_FILE, music.max_track()):
            raise MusicPackError(music.heap_note(t["bytes"], '"%s"' % t["title"]))
    need = _need_or_refuse(man["tracks"])
    man["needs_sound_heap_mib"] = need
    if isinstance(meta.get("forked_from"), dict):
        man["forked_from"] = _fork_note(meta["forked_from"])
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    tmp = "%s.%s.tmp" % (out_path, uuid.uuid4().hex[:6])
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("manifest.json", json.dumps(man, indent=1, ensure_ascii=False))
        chapterpack.retry(os.replace, tmp, out_path)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    return man


def render_recipe(recipe, rom, progress=None):
    """(banks {cue: (xsb, xwb)}, infos {cue: {seconds, rate, channels, codec, loop, bytes, sha256}}) of a parsed
    recipe rendered from `rom` (rommusic.open_rom); a track's volume_db goes into its cue's volume (apply_edit)."""
    from . import rommusic
    try:
        got = rommusic.render(recipe, rom, progress)
    except rommusic.RomMusicError as e:
        raise MusicPackError(str(e))
    banks, infos = {}, {}
    for t in recipe["tracks"]:
        g = got[t["cue"]]
        xsb, xwb, info = g["xsb"], g["xwb"], dict(g["info"])
        if t["volume_db"]:
            r = info["rate"]
            xsb, xwb, _notes = apply_edit(xsb, xwb, {"loop": info["loop"], "loop_start_s": info["loop_start"] / r,
                                                     "loop_end_s": (info["loop_start"] + info["loop_length"]) / r,
                                                     "gain_db": t["volume_db"]})
        info.update(bytes=len(xwb), sha256=__import__("hashlib").sha256(xwb).hexdigest())
        banks[t["cue"]], infos[t["cue"]] = (xsb, xwb), info
    return banks, infos


def render_recipe_pack(src, rom_path, out_path, progress=None):
    """Make an ordinary .hodmusic at out_path from a soundtrack pack and the player's own copy of its game. Returns
    (its manifest, notes): a note for each track that came out other than the author's (another release of the game)."""
    from . import rommusic
    man = read_manifest(src)
    if not man.get("soundtrack"):
        raise MusicPackError("that is no soundtrack pack: it needs no game of yours")
    try:
        rom = rommusic.open_rom(rom_path, man["recipe"]["rom"])
    except rommusic.RomMusicError as e:
        raise MusicPackError(str(e))
    with rom:
        banks, infos = render_recipe(man["recipe"], rom, progress)
    notes = [t["title"] for t in man["tracks"] if t.get("sha256") and t["sha256"] != infos[t["cue"]]["sha256"]]
    if notes:
        notes = ["%s came out different from the pack author's (your %s may be another release or revision): %s"
                 % ("A track" if len(notes) == 1 else "%d tracks" % len(notes), man["rom"]["name"],
                    ", ".join(notes[:5]) + (" and more" if len(notes) > 5 else ""))]
    tracks = [dict(t, **{k: infos[t["cue"]][k] for k in ("seconds", "rate", "channels", "codec", "loop", "bytes")})
              for t in man["tracks"]]
    out = write_hodmusic(out_path, {"id": man["id"], "uuid": man["uuid"], "title": man["title"],
                                    "author": man["author"], "summary": man["summary"],
                                    "forked_from": man.get("forked_from")},
                         tracks, banks, {})
    return out, notes


def _games_list():
    from . import gamelibrary
    return gamelibrary.of(None if ROMS_FILE == _ROMS_FILE else os.path.dirname(ROMS_FILE))


def rom_paths(single=False):
    """{game code: path} of the linked games music can be taken from (Settings > Your games). single: only files that hold
    one game, for a place that opens a file without saying which game."""
    from . import gamelibrary, romsound
    try:
        lib = _games_list()
        out = lib.paths_for({c: g["source"] for c, g in romsound.ROMS.items() if "Music" in gamelibrary.uses_of(c)})
        if single:
            many = {e["path"] for e in lib.files() if len(e["games"] or []) > 1}
            out = {c: p for c, p in out.items() if p not in many and list(out.values()).count(p) == 1}   # (a Double Pack: two)
        return out
    except (gamelibrary.LibraryError, OSError):
        return {}


def remember_rom(code, path):
    """The player's copy of the game `code` linked."""
    from . import romsound
    if rom_paths().get(code) != path:
        _games_list().link_quietly(path, romsound.ROMS[code]["source"], code)


# ---------------------------------------------------------------- install / uninstall (the Mod Loader)
def installed(content_dir):
    """{package number: mod.json + folder} for every HoDMusic_NN folder."""
    out = {}
    for d in sorted(os.listdir(content_dir)) if os.path.isdir(content_dir) else []:
        full = os.path.join(content_dir, d)
        if pkgnum.after(PREFIX, d) is not None and os.path.isdir(full):
            try:
                with open(os.path.join(full, "mod.json"), encoding="utf-8") as f:
                    info = safejson.load(f)
            except (OSError, ValueError):
                info = {}
            info = info if isinstance(info, dict) else {}
            info["folder"] = full
            out[int(d[len(PREFIX):])] = info
    return out


def installed_tracks(content_dir):
    """The tracks of the installed music packs: [{cue, title, pack_id, pack_title, package}] (what levels can use)."""
    out = []
    for pkg, info in sorted(installed(content_dir).items()):
        for t in info.get("tracks") if isinstance(info.get("tracks"), list) else []:
            if isinstance(t, dict) and CUE_RE.match(str(t.get("cue", ""))):
                out.append({"cue": str(t["cue"]), "title": _text(t.get("title") or t["cue"])[:80],
                            "pack_id": str(info.get("id") or ""), "pack_uuid": str(info.get("uuid") or ""), "pack_title": str(info.get("title") or "")[:60],
                            "package": pkg})
    return out


def _sweep(content_dir):
    for d in os.listdir(content_dir) if os.path.isdir(content_dir) else []:
        if d.startswith(PREFIX) and d.endswith(".old"):
            shutil.rmtree(os.path.join(content_dir, d), ignore_errors=True)


def install(pack_path, content_dir, headers_dir, pkg, header_template, extra=None):
    """Install a .hodmusic as <content_dir>/HoDMusic_<pkg>. Returns its mod.json (with "folder")."""
    man, files, parsed = read_hodmusic(pack_path)
    if parsed is None:
        raise MusicPackError("this soundtrack pack is made from your own %s: the Mod Loader makes its music from your "
                             "copy first" % man["rom"]["name"])
    top = toolcaps.top_number()
    if not 1 <= pkg <= top:
        raise MusicPackError("music packs need a package number 1-%d" % top)
    content_id = "%s%02d" % (PREFIX, pkg)
    final = os.path.join(content_dir, content_id)
    os.makedirs(content_dir, exist_ok=True)
    _sweep(content_dir)
    work = tempfile.mkdtemp(prefix="hodmod_", dir=content_dir)   # (the loader's sweep knows hodmod_ folders)
    try:
        dst = os.path.join(work, content_id)
        out = package_files(man["tracks"], parsed["banks"], parsed["pictures"], pkg)
        for rel, data in out.items():
            p = os.path.join(dst, *rel.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(data)
        info = {k: man[k] for k in ("id", "uuid", "title", "author", "summary", "tracks") if k in man}
        info.update(created=_text(man.get("created") or "")[:20], made_with=version.read_made_with(json.loads(_text(json.dumps(man.get("made_with"), ensure_ascii=False)))))
        info.update(kind="music", installed_package=pkg, installed=time.strftime("%Y-%m-%d %H:%M:%S"),
                    source=os.path.abspath(pack_path) if isinstance(pack_path, str) else "", **(extra or {}))
        with open(os.path.join(dst, "mod.json"), "w", encoding="utf-8") as f:
            json.dump(info, f, indent=1, ensure_ascii=False)
        hdr = bytearray(open(header_template, "rb").read())
        if len(hdr) != chapterpack.HEADER_SIZE:
            raise MusicPackError("the DLC header used as a base is not a content header")
        name16 = (TITLE_PREFIX + man["title"]).encode("utf-16-be")[:254]
        if len(name16) >= 2 and 0xD8 <= name16[-2] <= 0xDB:
            name16 = name16[:-2]
        hdr[8:8 + 256] = name16.ljust(256, b"\0")
        hdr[0x108:0x108 + 42] = content_id.encode().ljust(42, b"\0")
        os.makedirs(headers_dir, exist_ok=True)
        header = os.path.join(headers_dir, content_id + ".header")
        old_header = open(header, "rb").read() if os.path.exists(header) else None
        saveio.write_whole(header, hdr)
        backup = None
        if os.path.exists(final):
            backup = "%s.%s.old" % (final, uuid.uuid4().hex[:6])
            try:
                chapterpack.retry(os.rename, final, backup)
            except PermissionError:
                chapterpack._put_back(header, old_header)
                raise MusicPackError("the game is using %s: close the game first" % content_id)
            except OSError as e:
                chapterpack._put_back(header, old_header)
                raise MusicPackError("%s can't be replaced (%s)" % (content_id, e))
        try:
            chapterpack.retry(os.rename, dst, final)
        except Exception:
            if backup and os.path.exists(backup) and not os.path.exists(final):
                chapterpack.retry(os.rename, backup, final)
            chapterpack._put_back(header, old_header)
            raise
        if backup:
            shutil.rmtree(backup, ignore_errors=True)
        info["folder"] = final
        return info
    finally:
        shutil.rmtree(work, ignore_errors=True)


def uninstall(content_dir, headers_dir, pkg):
    content_id = "%s%02d" % (PREFIX, pkg)
    final = os.path.join(content_dir, content_id)
    if not os.path.isdir(final):
        return False
    gone = "%s.%s.old" % (final, uuid.uuid4().hex[:6])
    try:
        chapterpack.retry(os.rename, final, gone)
    except PermissionError:
        raise MusicPackError("the game is using %s: close the game first" % content_id)
    except OSError as e:
        raise MusicPackError("%s can't be taken out (%s)" % (content_id, e))
    shutil.rmtree(gone, ignore_errors=True)
    header = os.path.join(headers_dir, content_id + ".header")
    try:
        if os.path.exists(header):
            os.remove(header)
    except OSError as e:
        raise MusicPackError("%s is out, but its header can't be deleted (%s): delete %s" % (content_id, e, header))
    return True


# ---------------------------------------------------------------- drafts (the Music tab)
def _draft_dir(pid):
    if not ID_RE.match(str(pid)):
        raise MusicPackError("bad pack id")
    return os.path.join(DRAFTS, pid)


def _write_json(path, obj):
    tmp = "%s.%s.tmp" % (path, uuid.uuid4().hex[:6])
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=1, ensure_ascii=False)
        chapterpack.retry(os.replace, tmp, path)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def _clean_draft(d, pid):
    if not isinstance(d, dict):
        raise MusicPackError("damaged pack draft")
    from . import music
    tracks = []
    for t in (d.get("tracks") if isinstance(d.get("tracks"), list) else [])[:MAX_TRACKS]:
        if not isinstance(t, dict):
            continue
        try:
            c = _clean_track(t)
        except MusicPackError:   # (a hand-damaged track: the rest of the pack stays)
            continue
        c["source"] = t.get("source") if t.get("source") in ("carried", "rom") else "library"
        c["preview"] = bool(t.get("preview")) if c["source"] != "library" else _library_preview(c["cue"])
        if c["source"] == "rom":   # (what the track is in its game: checked by rommusic.parse at export)
            if not isinstance(t.get("rom"), dict):
                continue
            c["rom"] = t["rom"]
        e = _clean_edit(t.get("edit"))
        if c["source"] == "library":   # (the track as the library has it now: it may have been imported again)
            lib, was = _library_track(c["cue"]), str(t.get("audio") or "")[:16]
            if lib:
                c.update({k: lib[k] for k in ("seconds", "rate", "channels", "codec", "loop", "bytes", "audio")})
                if e and was != lib["audio"]:   # (an edit made for another sound)
                    e, c["edit_dropped"] = None, True
            else:
                c.update(audio=was, missing=True)
            if not e and t.get("edit_dropped"):   # (said until its Edit is saved again)
                c["edit_dropped"] = True
        # (0: too large even with the sound-heap mod; 16 on a game whose sound memory grows: it needs no mod)
        c["needs_heap"] = 16 if c["bytes"] <= music.grow_room() else music.heap_needed(c["bytes"]) or 0
        if e:
            c["edit"] = e
        tracks.append(c)
    ident = {}
    if d.get("uuid") is not None and identity.is_uuid(d["uuid"]):
        ident["uuid"] = identity.parse(d["uuid"])
    ff = _fork_note(d.get("forked_from"))
    if ff:
        ident["forked_from"] = ff
    from . import romsound
    rom = d.get("rom")
    if isinstance(rom, dict) and rom.get("code") in romsound.ROMS and any(t["source"] == "rom" for t in tracks):
        ident["rom"] = {"code": rom["code"], "name": romsound.ROMS[rom["code"]]["name"]}
    return {"id": pid, **ident, "title": _text(d.get("title") or "My music pack").replace("\n", " ")[:60],
            "author": _text(d.get("author") or "")[:60], "summary": _text(d.get("summary") or "")[:400],
            "converted_from": _text(d.get("converted_from") or "")[:120], "tracks": tracks,
            "created": _text(d.get("created") or "")[:20], "modified": _text(d.get("modified") or "")[:20]}


def list_drafts():
    out = []
    for d in sorted(os.listdir(DRAFTS)) if os.path.isdir(DRAFTS) else []:
        if ID_RE.match(d):
            try:
                out.append(load_draft(d))
            except (OSError, ValueError):
                continue
    return sorted(out, key=lambda x: x.get("modified") or "", reverse=True)


def load_draft(pid):
    raw = os.path.join(_draft_dir(pid), "pack.json")
    with open(raw, encoding="utf-8") as f:
        d = _clean_draft(safejson.load(f), pid)
    if "uuid" not in d:   # (a draft made before UUIDs: its identity is written into pack.json at first sight, 9.3)
        try:
            d["uuid"] = _pack_uuid(None, pid)
        except MusicPackError:   # (legacy names are off: a random one)
            d["uuid"] = identity.mint()
        with _DRAFT_LOCK:
            try:
                with open(raw, encoding="utf-8") as f:
                    meta = safejson.load(f)
                if isinstance(meta, dict) and not identity.is_uuid(meta.get("uuid")):
                    meta["uuid"] = d["uuid"]
                    _write_json(raw, meta)
                elif isinstance(meta, dict):
                    d["uuid"] = identity.parse(meta["uuid"])
            except (OSError, ValueError):
                pass
    d["warnings"] = draft_warnings(d)
    return d


@_locked
def new_draft(title="My music pack"):
    pid = uuid.uuid4().hex[:12]
    os.makedirs(_draft_dir(pid), exist_ok=True)
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    d = {"id": pid, "uuid": identity.mint(), "title": _text(title).replace("\n", " ")[:60], "tracks": [], "created": now,
         "modified": now}
    _write_json(os.path.join(_draft_dir(pid), "pack.json"), d)
    return load_draft(pid)


@_locked
def save_draft(pid, d):
    """Save the page's draft: title, author, summary and the track list (order, titles). Carried tracks keep their
    banks; library tracks come from the music library, and one removed from it since stays as it was (missing: only
    the export needs it)."""
    old = load_draft(pid)
    if isinstance(d, dict) and isinstance(d.get("tracks"), list):   # (no "audio" with a track: its edit is for the track as it is now)
        d = dict(d, tracks=[dict(t, audio=(_library_track(str(t.get("cue"))) or {}).get("audio"))
                            if isinstance(t, dict) and "audio" not in t else t for t in d["tracks"]])
        # (an edit dropped here that the page has not heard of yet: still said)
        dropped = {t["cue"].lower() for t in old["tracks"] if t.get("edit_dropped")}
        d["tracks"] = [dict(t, edit_dropped=str(t.get("cue")).lower() in dropped)
                       if isinstance(t, dict) and "edit_dropped" not in t else t for t in d["tracks"]]
    new = _clean_draft(dict(d, created=old["created"], converted_from=old["converted_from"], uuid=old["uuid"],
                            forked_from=old.get("forked_from"), rom=old.get("rom")), pid)
    # (only the order and the titles come from the page: what a track is comes from its banks or the library)
    carried = {t["cue"].lower(): t for t in old["tracks"] if t["source"] in ("carried", "rom")}
    missing = {t["cue"].lower(): t for t in old["tracks"] if t.get("missing")}
    tracks = []
    for t in new["tracks"]:
        if t["source"] in ("carried", "rom"):
            o = carried.get(t["cue"].lower())
            if not o:
                raise MusicPackError("track %s did not come with this pack" % t["cue"])
            tracks.append(dict({k: v for k, v in o.items() if k != "edit"}, title=t["title"], titles=t["titles"],
                               **({"edit": t["edit"]} if t.get("edit") else {})))
        else:
            lib = _library_track(t["cue"]) or missing.get(t["cue"].lower())
            if not lib:
                raise MusicPackError("%s is not in your music library" % t["cue"])
            tracks.append({"cue": lib["cue"], "title": t["title"], "titles": t["titles"], "seconds": lib["seconds"],
                           "rate": lib["rate"], "channels": lib["channels"], "codec": lib.get("codec") or "PCM",
                           "loop": lib["loop"], "bytes": lib["bytes"], "source": "library", "audio": lib["audio"],
                           "preview": _library_preview(lib["cue"]), **({"edit": t["edit"]} if t.get("edit") else {}),
                           **({"edit_dropped": True} if t.get("edit_dropped") else {})})
    new["tracks"] = tracks
    cues = [t["cue"].lower() for t in new["tracks"]]
    if len(set(cues)) != len(cues):
        raise MusicPackError("a track is in the pack twice")
    new["modified"] = time.strftime("%Y-%m-%d %H:%M:%S")
    _write_json(os.path.join(_draft_dir(pid), "pack.json"), {k: v for k, v in new.items() if k != "warnings"})
    # (carried tracks taken out of the pack: their banks go too)
    keep = {t["cue"].lower() for t in new["tracks"] if t["source"] in ("carried", "rom")}
    if not any(t["source"] == "rom" for t in new["tracks"]) and "rom" in new:
        del new["rom"]
        _write_json(os.path.join(_draft_dir(pid), "pack.json"), {k: v for k, v in new.items() if k != "warnings"})
    gone = set(carried) - keep
    sd = os.path.join(_draft_dir(pid), "sound")
    for f in os.listdir(sd) if os.path.isdir(sd) else []:
        if os.path.splitext(f)[0].lower() in gone:
            os.remove(os.path.join(sd, f))
    return load_draft(pid)


@_locked
def delete_draft(pid):
    d = _draft_dir(pid)
    if os.path.isdir(d):
        try:
            shutil.rmtree(d)
        except OSError as e:
            raise MusicPackError("the pack could not be deleted (%s): close what uses its files and try again" % e)


def _library_preview(cue):
    from . import music
    return any(os.path.isfile(p) and os.path.getsize(p) for p in (os.path.join(music.ROOT, cue + x) for x in (".wav", ".mp3")))


def _library_track(cue):
    from . import music
    try:
        return music.track(cue) if music.CUE_RE.match(cue) else None
    except (OSError, ValueError, TypeError, KeyError, OverflowError, AttributeError):   # (a damaged track file)
        return None


@_locked
def add_library_track(pid, cue):
    d = load_draft(pid)
    t = _library_track(cue)
    if not t:
        raise MusicPackError("%s is not in your music library" % cue)
    if any(x["cue"].lower() == cue.lower() for x in d["tracks"]):
        raise MusicPackError("%s is already in this pack" % cue)
    if any(x["source"] == "rom" for x in d["tracks"]):
        raise MusicPackError(SOUNDTRACK_ONLY)
    if len(d["tracks"]) >= MAX_TRACKS:
        raise MusicPackError("at most %d tracks in one pack" % MAX_TRACKS)
    d["tracks"].append({"cue": cue, "title": t["title"], "seconds": t["seconds"], "rate": t["rate"],
                        "channels": t["channels"], "codec": t.get("codec") or "PCM", "loop": t["loop"],
                        "bytes": t["bytes"], "source": "library"})
    return save_draft(pid, d)


def _preview(pid, cue, xwb):
    """A browser-playable preview of a carried track: WAV for PCM, MP3 decoded by ffmpeg for XMA."""
    try:
        wb = xact.read_wavebank(xwb)
        e = wb.entries[0]
    except (ValueError, IndexError, struct.error):
        return False
    if e.fmt.tag == xact.TAG_XMA:
        from . import xmatracks
        try:
            return bool(xmatracks.preview(cue, xwb, os.path.join(_draft_dir(pid), "preview")))
        except Exception:  # noqa: BLE001  (no preview: the track itself is fine; ffmpeg may time out or refuse it)
            return False
    try:
        pcm = e.pcm_samples()
    except Exception:  # noqa: BLE001  (no preview: a damaged format, numpy missing, ...)
        return False
    import wave
    p = os.path.join(_draft_dir(pid), "preview")
    os.makedirs(p, exist_ok=True)
    try:
        with wave.open(os.path.join(p, cue + ".wav"), "wb") as w:
            w.setnchannels(e.fmt.channels)
            w.setsampwidth(2 if e.fmt.bits16 else 1)
            w.setframerate(e.fmt.rate)
            w.writeframes(pcm.astype("<i2" if e.fmt.bits16 else "u1").tobytes())
    except Exception:  # noqa: BLE001  (a damaged format: no preview)
        return False
    return True


def build_missing_previews():
    """Make the previews that are missing now that ffmpeg exists: XMA library tracks with no .mp3 and carried XMA
    tracks of drafts with none. Returns how many were built (0 without ffmpeg). Called when ffmpeg arrives (Get
    ffmpeg) and when the Music tab finds it already there."""
    from . import music, xmatracks
    if not xmatracks.ffmpeg_path():
        return 0
    built = 0
    for t in music.list_tracks():
        cue = t["cue"]
        if t.get("codec") != "XMA" or _library_preview(cue):
            continue
        if not music.make_preview(cue):
            continue
        built += 1
        jp = os.path.join(music.ROOT, cue + ".json")
        try:
            with open(jp, encoding="utf-8") as f:
                info = json.load(f)
            info["preview"] = "mp3"
            if str(info.get("warning", "")).startswith("no preview"):
                info["warning"] = ""
            _write_json(jp, info)
        except (OSError, ValueError):
            pass
    for d in list_drafts():
        todo = [t["cue"] for t in d["tracks"] if t["source"] == "carried" and not t.get("preview")]
        done = []
        for cue in todo:
            try:
                xwb = open(os.path.join(_draft_dir(d["id"]), "sound", cue + ".xwb"), "rb").read()
            except OSError:
                continue
            if _preview(d["id"], cue, xwb):
                done.append(cue)
        if not done:
            continue
        built += len(done)
        with _DRAFT_LOCK:
            raw = os.path.join(_draft_dir(d["id"]), "pack.json")
            try:
                with open(raw, encoding="utf-8") as f:
                    meta = safejson.load(f)
                for t in meta.get("tracks", []):
                    if isinstance(t, dict) and t.get("cue") in done:
                        t["preview"] = True
                _write_json(raw, meta)
            except (OSError, ValueError, AttributeError):
                pass
    return built


def convert(data, name="", into=None, progress=None):
    """Make a draft from an older pack (bytes or a folder path). Returns the draft. `into`: an existing draft id to
    add the pack's tracks to. `progress(text, done, total)`: told each step (the Music tab's progress bar)."""
    info = {}
    if progress:
        progress("Reading the pack", 0, 0)
    files = read_source(data, name, info)
    return convert_files(files, name, into, info.get("display_name"), progress)


def convert_files(files, name="", into=None, display_name=None, progress=None):
    """convert() for a pack's files already read ({path: bytes}, as read_source gives them). Adding `into` an existing
    draft holds the draft lock throughout; a new pack's draft is this call's own, so other packs' saves don't wait for
    the conversion (the previews can take minutes)."""
    if into:
        with _DRAFT_LOCK:
            return _convert_files(files, name, into, display_name, progress)
    return _convert_files(files, name, into, display_name, progress)


def _convert_files(files, name, into, display_name, progress):
    if progress:
        progress("Checking its tracks", 0, 0)
    parsed = parse_files(files, name)
    if into:
        d = load_draft(into)
    else:
        title = display_name or (os.path.splitext(os.path.basename(name.rstrip("/\\")))[0] if name
                                 else "Converted pack")
        d = new_draft(title[:60])
        d["converted_from"] = _text(os.path.basename(name.rstrip("/\\")))[:120]
    written = []
    try:
        return _convert_into(d, parsed, written, progress)
    except BaseException:
        if into:
            for p in written:
                try:
                    os.remove(p)
                except OSError:
                    pass
        else:
            try:
                delete_draft(d["id"])
            except MusicPackError:
                pass
        raise


def _convert_into(d, parsed, written, progress=None):
    if any(t["source"] == "rom" for t in d["tracks"]):
        raise MusicPackError(SOUNDTRACK_ONLY)
    have = {t["cue"].lower() for t in d["tracks"]}
    if len(d["tracks"]) + len(parsed["tracks"]) > MAX_TRACKS:
        raise MusicPackError("together that is %d tracks; a pack holds at most %d"
                             % (len(d["tracks"]) + len(parsed["tracks"]), MAX_TRACKS))
    clash = [t["cue"] for t in parsed["tracks"] if t["cue"].lower() in have]
    if clash:
        raise MusicPackError("this pack has music already in the draft (%s)" % ", ".join(clash[:3]))
    sd = os.path.join(_draft_dir(d["id"]), "sound")
    os.makedirs(sd, exist_ok=True)
    n = len(parsed["tracks"])
    for i, t in enumerate(parsed["tracks"]):
        if progress:
            progress("Track %d of %d: %s (copying it and making a preview to listen to)" % (i + 1, n, t["title"]), i, n)
        xsb, xwb = parsed["banks"][t["cue"]]
        for ext, data in ((".xsb", xsb), (".xwb", xwb)):
            written.append(os.path.join(sd, t["cue"] + ext))
            saveio.write_whole(written[-1], data)
        written += [os.path.join(_draft_dir(d["id"]), "preview", t["cue"] + ext) for ext in (".wav", ".mp3")]
        t["preview"] = _preview(d["id"], t["cue"], xwb)
        d["tracks"].append(dict(t, source="carried"))
    pics = os.path.join(_draft_dir(d["id"]), "pictures")
    have_pics = [os.path.join(dp, f) for dp, _, fs in os.walk(pics) for f in fs] if os.path.isdir(pics) else []
    n_pics, pic_bytes = len(have_pics), sum(os.path.getsize(x) for x in have_pics)
    for k, v in parsed["pictures"].items():
        p = os.path.join(pics, *k.split("/"))
        if os.path.exists(p):   # (the pack's own picture of that name stays)
            continue
        if n_pics + 1 > MAX_PICTURES or pic_bytes + len(v) > MAX_PICTURE_BYTES:   # (more would make it unexportable)
            continue
        n_pics, pic_bytes = n_pics + 1, pic_bytes + len(v)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        written.append(p)
        saveio.write_whole(p, v)
    raw = os.path.join(_draft_dir(d["id"]), "pack.json")
    with _DRAFT_LOCK:   # (a new pack is listed while it is converted: what was saved to it meanwhile stays)
        with open(raw, encoding="utf-8") as f:
            meta = safejson.load(f)
        new = [{k: v for k, v in t.items() if k != "banks"} for t in d["tracks"][-n:]] if n else []
        cues = {t["cue"].lower() for t in new}
        meta.update(tracks=[t for t in meta.get("tracks", []) if str(t.get("cue", "")).lower() not in cues] + new,
                    converted_from=d.get("converted_from") or meta.get("converted_from", ""),
                    modified=time.strftime("%Y-%m-%d %H:%M:%S"))
        _write_json(raw, meta)
        return load_draft(d["id"])


def draft_banks(d):
    """{cue: (xsb bytes, xwb bytes)} for every track of a draft."""
    from . import music
    out = {}
    for t in d["tracks"]:
        if t["source"] in ("carried", "rom"):
            base = os.path.join(_draft_dir(d["id"]), "sound", t["cue"])
        else:
            if not _library_track(t["cue"]):
                raise MusicPackError("%s is no longer in your music library: import it again or take it out of the pack"
                                     % t["cue"])
            base = os.path.join(music.ROOT, t["cue"])
        try:
            out[t["cue"]] = (open(base + ".xsb", "rb").read(), open(base + ".xwb", "rb").read())
        except OSError:
            raise MusicPackError("the banks of %s are missing: import it again or take it out of the pack" % t["cue"])
        if t["source"] == "library" and not music.banks_ok(*out[t["cue"]]):   # (never a cut-off bank in a pack)
            raise MusicPackError("%s is damaged in your music library: import it again or take it out of the pack" % t["cue"])
        if t.get("edit"):
            try:
                xsb, xwb, _notes = apply_edit(*out[t["cue"]], t["edit"])
            except MusicPackError as e:
                raise MusicPackError("%s: %s (open its Loop & volume and set it again)" % (t["title"], e))
            out[t["cue"]] = (xsb, xwb)
    return out


def track_banks(d, cue):
    """(xsb, xwb) of one track of a draft as stored (no edit applied)."""
    from . import music
    t = next((x for x in d["tracks"] if x["cue"].lower() == str(cue).lower()), None)
    if not t:
        raise MusicPackError("%s is not in this pack" % cue)
    mine = t["source"] in ("carried", "rom")
    base = os.path.join(_draft_dir(d["id"]) if mine else music.ROOT, "sound" if mine else "", t["cue"])
    try:
        return open(base + ".xsb", "rb").read(), open(base + ".xwb", "rb").read()
    except OSError:
        raise MusicPackError("the banks of %s are missing" % t["cue"])


# ---------------------------------------------------------------- a track's loop and volume, edited after import
XMA_GRID = 128   # (XMA loop points: the shipped game's own loops all sit on 128-sample steps)
MAX_GAIN_DB, MIN_GAIN_DB = 24.0, -40.0


def cue_db(vol_byte):
    """An XACT sound bank volume byte in dB (the conversion FAudio and Mednafen use): 180 is 0 dB, 255 is +6 dB."""
    import math
    return (3969.0 * math.log10(max(1, int(vol_byte)) / 28240.0) + 8715.0) / 100.0


def _db_byte(db):
    """The volume byte closest to `db` (1..255)."""
    import math
    b = 28240.0 * 10 ** ((db * 100.0 - 8715.0) / 3969.0)
    cands = [max(1, min(255, int(math.floor(b)))), max(1, min(255, int(math.ceil(b))))]
    return min(cands, key=lambda x: abs(cue_db(x) - db))


def _clean_edit(e):
    """{loop, loop_start_s, loop_end_s, gain_db} as kept with a draft's track (None: not edited)."""
    if not isinstance(e, dict):
        return None
    num = lambda v: float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) < 1e7 and v == v else None  # noqa: E731
    out = {"loop": bool(e.get("loop", True))}
    for k in ("loop_start_s", "loop_end_s"):
        v = num(e.get(k))
        out[k] = round(v, 6) if v is not None and v >= 0 else None
    g = num(e.get("gain_db")) or 0.0
    out["gain_db"] = round(max(MIN_GAIN_DB, min(MAX_GAIN_DB, g)), 2)
    return out


def bank_info(xsb, xwb):
    """What the track editor shows of a track's banks: rate, length, codec, its loop and its in-game volume."""
    wb = xact.read_wavebank(xwb)
    e = wb.entries[0]
    sb = xact.read_soundbank(xsb, check_crc=False)
    snd = sb.sounds[0]
    pw = snd.clips[0].events[0].play_wave() if snd.clips and snd.clips[0].events else {"loop_count": 0}
    rate = e.fmt.rate or 48000
    looping = pw.get("loop_count", 0) != 0
    end = (e.loop_start + e.loop_length) if e.loop_length else e.duration
    return {"rate": rate, "frames": e.duration, "seconds": round(e.duration / rate, 4),
            "codec": xact.TAG_NAMES.get(e.fmt.tag, "?"), "loop": looping,
            "loop_start_s": round(e.loop_start / rate, 6) if looping else 0.0,
            "loop_end_s": round(end / rate, 6) if looping else round(e.duration / rate, 6),
            "cue_db": round(cue_db(snd.volume) + (cue_db(snd.clips[0].volume) if snd.clips else 0), 2),
            "max_gain_db": round(min(MAX_GAIN_DB, 12.0 - (cue_db(snd.volume) + (cue_db(snd.clips[0].volume) if snd.clips else 0))), 2),
            "grid": XMA_GRID if e.fmt.tag == xact.TAG_XMA else 1}


def apply_edit(xsb, xwb, edit):
    """A track's banks with its edit applied: the loop region (in the wave bank, on the 128-sample grid for XMA) and
    whether it loops (the sound's PlayWave loop count), and the gain (the sound's and clip's volume bytes: the game
    plays it louder or quieter, the audio itself is not touched). Returns (xsb, xwb, notes)."""
    edit = _clean_edit(edit) or {}
    notes = []
    wb = xact.read_wavebank(xwb)
    e = wb.entries[0]
    sb = xact.read_soundbank(xsb, check_crc=False)
    snd = sb.sounds[0]
    if not snd.clips or not snd.clips[0].events or snd.clips[0].events[0].type != xact.Event.PLAY_WAVE:
        raise MusicPackError("this track's sound bank is not shaped like game music: it can't be edited")
    ev = snd.clips[0].events[0]
    rate, frames = e.fmt.rate or 48000, e.duration
    if edit.get("loop", True):
        ls = 0 if edit.get("loop_start_s") is None else int(round(edit["loop_start_s"] * rate))
        le = frames if edit.get("loop_end_s") is None else int(round(edit["loop_end_s"] * rate))
        if frames < le <= frames + rate // 10:   # (set on a preview decoded elsewhere: up to 0.1 s past the end is the end)
            le = frames
        if not 0 <= ls < le <= frames:
            raise MusicPackError("the loop %.2f-%.2f s is outside the %.2f s track" % (ls / rate, le / rate, frames / rate))
        if e.fmt.tag == xact.TAG_XMA:
            ls = ls // XMA_GRID * XMA_GRID
            n = (le - ls) // XMA_GRID * XMA_GRID
            if n <= 0:
                raise MusicPackError("the loop is too short")
            le = ls + n
        e.loop_start, e.loop_length = ls, le - ls
        count = 255
    else:
        e.loop_start = e.loop_length = 0
        count = 0
    p = bytearray(ev.payload)
    p[5] = count   # (PlayWave: u8 ?, u8 flags, u16 track, u8 wave bank, u8 loop count)
    ev.payload = bytes(p)
    gain = edit.get("gain_db") or 0.0
    if gain:
        clip = snd.clips[0]
        now = cue_db(snd.volume) + cue_db(clip.volume)
        want = now + gain
        sv = _db_byte(min(want - cue_db(clip.volume), cue_db(255)))
        cv = clip.volume
        rest = want - cue_db(sv) - cue_db(cv)
        if rest > 0.25 and cv < 255:   # (louder than the sound's volume goes: the clip's volume takes the rest)
            cv = _db_byte(min(cue_db(cv) + rest, cue_db(255)))
        got = cue_db(sv) + cue_db(cv) - now
        if abs(got - gain) > 0.5:
            notes.append("the game can play it at most %+.1f dB from here (asked %+.1f dB)" % (got, gain))
        snd.volume, clip.volume = sv, cv
    return xact.write_soundbank(sb), xact.write_wavebank(wb), notes


def draft_pictures(d):
    pics, out = os.path.join(_draft_dir(d["id"]), "pictures"), {}
    for dp, _, fs in os.walk(pics):
        for f in fs:
            full = os.path.join(dp, f)
            if not ownfiles.LEFTOVER.search(f):   # (of a write that was cut off)
                out[os.path.relpath(full, pics).replace("\\", "/")] = open(full, "rb").read()
    return out


def draft_warnings(d):
    w = []
    from . import music
    gone = [t["title"] for t in d["tracks"] if t.get("missing")]
    if gone:
        w.append("%s: no longer in your music library. Import %s again or take %s out of the pack; it can't be exported "
                 "before that" % (", ".join('"%s"' % x for x in gone[:3]) + (" and %d more" % (len(gone) - 3) if len(gone) > 3
                                                                             else ""), *(("it", "it") if len(gone) == 1 else ("them", "them"))))
    for t in [t for t in d["tracks"] if t.get("edit_dropped")][:5]:
        w.append('"%s" was imported again with other audio: the loop and volume set in this pack were for the old one and '
                 "are gone (open its Edit and Save to set them again, or to leave it as imported)" % t["title"])
    for t in sorted((t for t in d["tracks"] if t.get("bytes", 0) > TRACK_BUDGET), key=lambda t: -t["bytes"])[:5]:
        note = music.heap_note(t["bytes"], '"%s"' % t["title"])
        if note:   # (none on a game that holds it as it is)
            w.append(note)
    need = needs_heap(d["tracks"])
    if need and need > 16 and not music.grow_room():
        w.append("This pack needs the %s game mod (in the Mod Loader) set to %d MiB or more: without it, its "
                 "largest tracks do not play. The Mod Loader shows this next to the pack."
                 % (music.HEAP_MOD_TITLE, need))
    nop = [t["cue"] for t in d["tracks"] if t.get("source") in ("carried", "rom") and not t.get("preview")]
    if nop:
        w.append("%s %s no preview here (ffmpeg is missing or could not decode %s; Get ffmpeg in the Music tab builds "
                 "it): %s still play%s in the game" % (
                     ", ".join(nop[:3]) + (" and %d more" % (len(nop) - 3) if len(nop) > 3 else ""),
                     "has" if len(nop) == 1 else "have", "it" if len(nop) == 1 else "them",
                     "it" if len(nop) == 1 else "they", "s" if len(nop) == 1 else ""))
    big_xma = [t["title"] for t in d["tracks"] if str(t.get("codec", "")).upper().startswith("XMA")
               and t.get("bytes", 0) > (8 << 20) + 0x1000]
    if big_xma:
        w.append("%s: XMA music plays from memory only up to 8 MB (XACT's own limit), so %s may not play"
                 % (", ".join('"%s"' % x for x in big_xma[:3]), "it" if len(big_xma) == 1 else "they"))
    pcm = [t["cue"] for t in d["tracks"] if str(t.get("codec", "")).upper() == "PCM"]
    if pcm:
        w.append("%d track%s uncompressed (PCM): down-sampled to fit the game's sound memory, so %s may sound "
                 "muffled next to the game's own XMA music" % (len(pcm), " is" if len(pcm) == 1 else "s are",
                                                               "it" if len(pcm) == 1 else "they"))
    return w


def _need_or_refuse(tracks):
    """needs_heap, or -1 for a track past every size of the sound-heap game mod that the target game (an OpenHoD build with
    sound memory that grows) holds all the same; MusicPackError when it holds it neither way."""
    from . import music
    need = needs_heap(tracks)
    if need is None:
        big = max(tracks, key=lambda t: t["bytes"])
        if big["bytes"] > music.max_track():
            raise MusicPackError(music.heap_note(big["bytes"], '"%s"' % big["title"]))
        return -1
    return need


def needs_heap(tracks):
    """The sound memory (MiB) a pack's largest track needs (16: the stock game; None: too large for any)."""
    from . import music
    big = max([int(t.get("bytes") or 0) for t in tracks] or [0])
    return music.heap_needed(big)


RESERVED = re.compile(r"^(con|prn|aux|nul|com\d|lpt\d)\s*(\.|\Z)", re.I)


def _safe_file_name(title):
    s = re.sub(r"[^A-Za-z0-9 _.-]+", "", title).strip(" .")[:60].strip(" .") or "music pack"
    return "_" + s if RESERVED.match(s) else s


@_locked
def export(pid, out_path=None):
    """Write a draft as a .hodmusic (projects/musicpacks/exports/<title>.hodmusic by default). Returns (path, manifest)."""
    d = load_draft(pid)
    if any(t["source"] == "rom" for t in d["tracks"]):
        return _export_soundtrack(d, out_path)
    banks = draft_banks(d)
    for t in d["tracks"]:   # (an edited track: whether it loops is what its edited banks say)
        if t.get("edit"):
            t["loop"] = bool(t["edit"].get("loop", True))
    if not out_path:   # (<title>.hodmusic; another pack's file of that name stays: <title>_2, ...)
        stem, n = _safe_file_name(d["title"]), 1
        while True:
            out_path = os.path.join(EXPORTS, stem + ("_%d" % n if n > 1 else "") + EXT)
            try:
                if not os.path.exists(out_path) or read_manifest(out_path).get("uuid") == d["uuid"]:
                    break
            except (MusicPackError, OSError):
                pass
            n += 1
            if n > 999:
                raise MusicPackError("too many exported packs named %s" % stem)
    check = "%s.%s.check.tmp" % (out_path, uuid.uuid4().hex[:6])
    try:
        man = write_hodmusic(check, {"id": pid, "uuid": d["uuid"], "forked_from": d.get("forked_from"), "title": d["title"], "author": d["author"], "summary": d["summary"],
                                     "converted_from": _text(d["converted_from"])}, d["tracks"], banks, draft_pictures(d))
        read_hodmusic(check)   # (the file as the loader will read it: only then does it replace an older export)
        chapterpack.retry(os.replace, check, out_path)
    finally:
        try:
            os.remove(check)   # (never left in the exports as a download the loader would refuse)
        except OSError:
            pass
    return out_path, man


def _export_path(d, out_path):
    if out_path:
        return out_path
    stem, n = _safe_file_name(d["title"]), 1
    while True:
        out_path = os.path.join(EXPORTS, stem + ("_%d" % n if n > 1 else "") + EXT)
        try:
            if not os.path.exists(out_path) or read_manifest(out_path).get("uuid") == d["uuid"]:
                return out_path
        except (MusicPackError, OSError):
            pass
        n += 1
        if n > 999:
            raise MusicPackError("too many exported packs named %s" % stem)


SOUNDTRACK_ONLY = ("this pack holds music from a game, which each player's tools make from their own copy: a "
                   "soundtrack pack holds only that game's tracks. Put your own tracks in another pack")


def soundtrack_recipe(d):
    """The rommusic recipe of a draft made of a game's tracks (its tracks' Loop & volume edits as loops and volumes)."""
    from . import rommusic
    if not d.get("rom") or any(t["source"] != "rom" for t in d["tracks"]):
        raise MusicPackError(SOUNDTRACK_ONLY)
    rows = []
    for t in d["tracks"]:
        r = dict(t["rom"], cue=t["cue"], title=t["title"], titles=t["titles"])
        e = t.get("edit")
        if e:
            if not e.get("loop", True):
                r["loop"], r["seconds"] = "none", max(1.0, min(rommusic.MAX_SECONDS, float(t["seconds"])))
            else:
                info = bank_info(*track_banks(d, t["cue"]))
                ls = e.get("loop_start_s") or 0.0   # (none: the track's start, as the page and apply_edit mean it)
                le = e["loop_end_s"] if e.get("loop_end_s") is not None else info["loop_end_s"]
                if not info["loop"] or abs(ls - info["loop_start_s"]) * info["rate"] >= 1 or \
                        abs(le - info["loop_end_s"]) * info["rate"] >= 1:
                    r["loop"] = {"start": round(ls, 6), "end": round(le, 6)}
                    r.pop("seconds", None)
            if e.get("gain_db"):
                r["volume_db"] = e["gain_db"]
        rows.append(r)
    p = d["rom"]
    try:
        return rommusic.parse({"rom": p["code"], "rate": p.get("rate", 22050), "channels": p.get("channels", 2),
                               "tracks": rows})
    except rommusic.RomMusicError as e:
        raise MusicPackError(str(e))


def _export_soundtrack(d, out_path):
    """Export a draft made of a game's tracks as a soundtrack pack: every track rendered again from this PC's copy of
    the game (as players' tools will), so the pack lists what they should get."""
    from . import rommusic
    recipe = soundtrack_recipe(d)
    path = rom_paths().get(recipe["rom"])
    if not path or not os.path.isfile(path):
        raise MusicPackError("choose your copy of %s again (From a game): the tools render the tracks from it to check "
                             "the pack" % d["rom"]["name"])
    try:
        rom = rommusic.open_rom(path, recipe["rom"])
    except rommusic.RomMusicError as e:
        raise MusicPackError(str(e))
    with rom:
        _banks, infos = render_recipe(recipe, rom)
    out_path = _export_path(d, out_path)
    check = "%s.%s.check.tmp" % (out_path, uuid.uuid4().hex[:6])
    try:
        man = write_recipe_pack(check, {"id": d["id"], "uuid": d["uuid"], "forked_from": d.get("forked_from"),
                                        "title": d["title"], "author": d["author"], "summary": d["summary"]},
                                recipe, infos)
        read_hodmusic(check)
        chapterpack.retry(os.replace, check, out_path)
    finally:
        try:
            os.remove(check)
        except OSError:
            pass
    return out_path, man


@_locked
def add_rom_track(pid, rom_path, source, title="", loop="auto", rate=None, channels=None, seconds=None):
    """Render a track of the player's game (rommusic) into a draft: its banks and preview in the draft, the track
    with source "rom" and its recipe row. Returns the draft."""
    from . import music, rommusic
    d = load_draft(pid)
    if any(t["source"] != "rom" for t in d["tracks"]):
        raise MusicPackError(SOUNDTRACK_ONLY)
    if len(d["tracks"]) >= MAX_TRACKS or len(d["tracks"]) >= rommusic.MAX_TRACKS:
        raise MusicPackError("at most %d tracks in one soundtrack pack" % min(MAX_TRACKS, rommusic.MAX_TRACKS))
    try:
        rom = rommusic.open_rom(rom_path, (d.get("rom") or {}).get("code"))
    except rommusic.RomMusicError as e:
        raise MusicPackError(str(e))
    with rom:
        remember_rom(rom.code, os.path.abspath(rom_path))
        title = _text(title or "").replace("\n", " ").strip()[:80] or "Track %d" % (len(d["tracks"]) + 1)
        have = {t["cue"].lower() for t in d["tracks"]}
        cue, n = music.cue_for(title), 2
        while cue.lower() in have:
            cue = music.cue_for("%s %d" % (title[:16], n))
            n += 1
        row = {"cue": cue, "title": title, "source": source, "loop": loop}
        if seconds is not None:
            row["seconds"] = seconds
        rec = {"rom": rom.code, "tracks": [row]}
        if rate is not None:
            rec["rate"] = rate
        if channels is not None:
            rec["channels"] = channels
        try:
            p = rommusic.parse(rec)
            r = rommusic.render_track(rom, p["tracks"][0], p)
        except rommusic.RomMusicError as e:
            raise MusicPackError(str(e))
        xsb, xwb = rommusic.track_bank(cue, r)
    sd = os.path.join(_draft_dir(pid), "sound")
    os.makedirs(sd, exist_ok=True)
    for ext, data in ((".xsb", xsb), (".xwb", xwb)):
        saveio.write_whole(os.path.join(sd, cue + ext), data)
    t = p["tracks"][0]
    keep = {k: v for k, v in rommusic.plain(p)["tracks"][0].items() if k not in ("cue", "title", "titles")}
    keep.update(rate=t["rate"], channels=t["channels"])
    raw = os.path.join(_draft_dir(pid), "pack.json")
    meta = safejson.load(open(raw, encoding="utf-8"))
    meta.setdefault("tracks", []).append({
        "cue": cue, "title": title, "seconds": r["seconds"], "rate": r["rate"], "channels": r["channels"],
        "codec": "PCM", "loop": bool(r["loop_length"]), "bytes": len(xwb), "source": "rom", "rom": keep,
        "preview": _preview(pid, cue, xwb)})
    meta["rom"] = {"code": rom.code}
    meta["modified"] = time.strftime("%Y-%m-%d %H:%M:%S")
    _write_json(raw, meta)
    return load_draft(pid)


def convert_file(src, out_path, title=None):
    """Command-line conversion: an old pack straight to a .hodmusic (no draft)."""
    data = src if os.path.isdir(src) else open(src, "rb").read()
    info = {}
    parsed = parse_files(read_source(data, src, info), src)
    name = title or info.get("display_name") or os.path.splitext(os.path.basename(src.rstrip("/\\")))[0]
    return write_hodmusic(out_path, {"title": name, "converted_from": os.path.basename(src.rstrip("/\\"))},
                          parsed["tracks"], parsed["banks"], parsed["pictures"])
