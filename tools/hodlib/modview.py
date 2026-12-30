"""The HoD Mods tab (/hodmods): a read-only look inside any .hodmod (a zip: hodmod.json and the files it carries).

Nothing here writes to a mod or to the game. A mod is opened from the tools' own list (modloader/mods), the ones added
in the Mod Loader (modloader/loader_data/hodmods), a file on this PC, or bytes the page sends (kept in memory only).
Both the level editor's server and the Mod Loader's serve it (handle_get / handle_post), so the Mod Loader's view
button opens it on its own port.

GET  /hodmods                       the page (editor/static/hodmods.html)
GET  /api/modview/list              {mods: [{src, name, where, bytes, title, id, version}]}
GET  /api/modview/external?mod=    {groups: [{key, label, files}]}: the mod's built files outside it (src "x:<mod>" opens them)
GET  /api/modview/mod?src=          {meta, files: [{name, size, packed}], tree summary}
GET  /api/modview/file?src=&name=&offset=   how to show one file: text | image | audio | hex | info (capped)
GET  /api/modview/raw?src=&name=    the file's bytes (images and sounds the browser plays itself)
GET  /api/modview/image?src=&name=  a picture the browser can't show (DDS) as PNG
GET  /api/modview/audio?src=&name=  a sound the browser can't play (XMA, WMA, ...) as WAV, made with ffmpeg
POST /api/modview/upload            {name, data: base64}  -> {src}: a .hodmod from anywhere, held in memory
"""
import base64
import hashlib
import io
import collections
import json
import os
import posixpath
import re
import struct
import subprocess
import tempfile
import threading
import urllib.parse
import wave
import zipfile
import zlib

from . import ziputil  # (zips from other people: bounded reads)

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
STATIC = os.path.join(TOOLS, "editor", "static")
MODS_DIR = os.path.join(TOOLS, "modloader", "mods")
USER_DIR = os.path.join(TOOLS, "modloader", "loader_data", "hodmods")
EXT = ".hodmod"

MAX_TEXT = 1 << 20          # a text file is shown up to this many bytes
MAX_RAW = 64 << 20          # a picture or sound sent whole
MAX_UPLOAD = 128 << 20
MAX_UPLOADS = 3             # uploaded mods kept in memory
HEX_PAGE = 4096
MAX_ENTRIES = 20000

TEXT_LANG = {".lua": "lua", ".json": "json", ".txt": "markup", ".hodmark": "markup", ".md": "markup", ".c": "c",
             ".h": "c", ".cpp": "c", ".hpp": "c", ".cc": "c", ".wat": "wat", ".wast": "wat", ".py": "python",
             ".xml": "xml", ".html": "xml", ".htm": "xml", ".svg": "xml", ".js": "js", ".css": "plain",
             ".cfg": "markup", ".ini": "markup", ".csv": "plain", ".log": "plain", ".def": "markup", ".toml": "markup"}
IMAGE_RAW = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
             ".bmp": "image/bmp", ".webp": "image/webp"}
AUDIO_RAW = {".wav": "audio/wav", ".ogg": "audio/ogg", ".mp3": "audio/mpeg", ".oga": "audio/ogg"}
AUDIO_FFMPEG = {".xma", ".wma", ".flac", ".m4a", ".aac", ".mid", ".midi", ".at3", ".adx", ".ac3"}   # (.xwb: a bank of many, wavebank_tracks)

_UPLOADS = {}               # id -> (name, bytes), oldest first
_LOCK = threading.Lock()


class ViewError(Exception):
    pass


# ------------------------------------------------------------------ sources

def _listing():
    out = []
    for folder, where in ((MODS_DIR, "built in"), (USER_DIR, "added in the Mod Loader")):
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            continue
        for f in names:
            if f.lower().endswith(EXT) and os.path.isfile(os.path.join(folder, f)):
                out.append(("b:" if where == "built in" else "u:") + f)
    return out


def _path_of(src):
    kind, _, rest = src.partition(":")
    if kind in ("b", "u"):
        if not rest or rest != os.path.basename(rest) or not rest.lower().endswith(EXT):
            raise ViewError("bad mod name")
        p = os.path.join(MODS_DIR if kind == "b" else USER_DIR, rest)
        if not os.path.isfile(p):
            raise ViewError("that mod is not there any more")
        return p
    if kind == "p":
        if not rest.lower().endswith((EXT, ".zip")) or not os.path.isfile(rest):
            raise ViewError("that is not a .hodmod file")
        return rest
    raise ViewError("unknown mod source")


def _open(src):
    """A read-only ZipFile of the source."""
    kind, _, rest = src.partition(":")
    if kind == "d":   # a draft being edited (hodlib/modedit.py)
        from hodlib import modedit
        return zipfile.ZipFile(io.BytesIO(modedit.draft_zip_bytes(rest)))
    if kind == "x":   # a mod's files outside the .hodmod (read-only, built by the Mod Loader)
        return ExtZip(rest)
    if kind == "t":
        with _LOCK:
            got = _UPLOADS.get(rest)
        if not got:
            raise ViewError("that upload is gone: open the file again")
        data = got[1]
    else:
        p = _path_of(src)
        if os.path.getsize(p) > MAX_UPLOAD:
            raise ViewError("that file is too large to look into")
        with open(p, "rb") as f:
            data = f.read()
    try:
        z = ziputil.SafeZip(io.BytesIO(data), max_entries=MAX_ENTRIES)
    except zipfile.BadZipFile:
        raise ViewError("that is not a .hodmod (not a zip file)")
    if len(z.infolist()) > MAX_ENTRIES:
        raise ViewError("too many files inside")
    return z


def _manifest(z):
    try:
        info = z.getinfo("hodmod.json")
    except KeyError:
        return None
    if info.file_size > 64 << 20:
        return None
    try:
        m = json.loads(z.read(info).decode("utf-8-sig"))
    except (ValueError, UnicodeDecodeError, zlib.error, zipfile.BadZipFile):
        return None
    return m if isinstance(m, dict) else None


def _name_of(v):
    if isinstance(v, dict):
        return str(v.get("en") or next(iter(v.values()), ""))
    return str(v or "")


def meta_of(m):
    """What the header shows: name, id, version, author, what kind of mod, what it changes."""
    if not m:
        return {"valid": False}
    str_ = lambda k: str(m.get(k) or "")   # noqa: E731
    kinds = [str(x) for x in (m.get("needs") or []) if isinstance(x, str)]
    changes = []
    for o in m.get("overlays") or []:
        if isinstance(o, dict):
            changes.append("file " + str(o.get("target") or o.get("id") or "?"))
    for f in m.get("features") or []:
        if isinstance(f, dict):
            changes.append("feature " + str(f.get("id") or "?"))
    for p in m.get("packages") or []:
        if isinstance(p, dict):
            changes.append("package " + str(p.get("id") or p.get("title") or "?"))
    for s in m.get("item_slots") or []:
        if isinstance(s, dict):
            changes.append("item " + str(s.get("id") or "?"))
    for k in ("behaviour", "kinds", "patches", "tables", "characters", "shots", "assets"):
        v = m.get(k)
        if v:
            changes.append("%s (%d)" % (k, len(v)) if isinstance(v, (list, dict)) else k)
    return {"valid": True, "title": str_("title"), "id": str_("id"), "version": m.get("version", ""),
            "author": str_("author"), "summary": str_("summary"), "online": str_("online"),
            "warning": str_("warning"), "uuid": str_("uuid"), "kinds": kinds,
            "format": "%s %s" % (str_("format"), m.get("format_version", "")), "changes": changes[:200],
            "made_with": m.get("made_with") if isinstance(m.get("made_with"), dict) else None}


def listing():
    out = []
    for src in _listing():
        p = _path_of(src)
        row = {"src": src, "name": src[2:], "where": "built in" if src[0] == "b" else "added", "bytes": os.path.getsize(p),
               "title": "", "id": "", "version": "", "uuid": ""}
        try:
            with ziputil.SafeZip(p) as z:
                mm = meta_of(_manifest(z))
            row.update(title=mm.get("title", ""), id=mm.get("id", ""), version=mm.get("version", ""),
                       uuid=mm.get("uuid", ""))   # (the mod's identity: links name it by this, ?mod=<uuid>)
        except (OSError, zipfile.BadZipFile, ViewError):
            row["broken"] = True
        out.append(row)
    return out


def mod_info(src):
    z = _open(src)
    files = [{"name": i.filename, "size": i.file_size, "packed": i.compress_size}
             for i in z.infolist() if not i.filename.endswith("/")]
    return {"src": src, "meta": meta_of(_manifest(z)), "files": files, "bytes": sum(f["size"] for f in files)}


# ------------------------------------------------------------------ outside the mod (its built and installed files)
# Read-only. A mod's files outside its .hodmod are made by the Mod Loader at Start (or when the resources are taken out):
#   Built resources   <loader data>/hodmods/<id>-RESOURCES-<hash>/ (hodlib/resources.py)
#   Feature data      <loader data>/features/<feature id>/ and features/behaviour/<id>/ (modloader/hodmods.py)
#   Package           <game content folder>/HoDGameMod_NN, the mod's own (hodlib/modpackage.py installed())
# A source "x:<uuid or id>" opens these like a zip: names are "<group>/<folder>/<path>", checked against the roots.

MODKEY_RE = re.compile(r"^[A-Za-z0-9{}-]{1,64}\Z")
MOD_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}\Z")
EXT_TTL = 3.0
_EXT_CACHE = {}              # modkey -> (time, groups)


def _mod_identity(modkey):
    """(mod id, [feature ids]) of the mod a uuid or id names: from the tools' mods and the added ones."""
    if not MODKEY_RE.match(modkey or ""):
        raise ViewError("bad mod name")
    key = modkey.strip("{}").lower()
    for src in _listing():
        try:
            with ziputil.SafeZip(_path_of(src)) as z:
                m = _manifest(z)
        except (OSError, zipfile.BadZipFile, ViewError):
            continue
        if m and (str(m.get("uuid") or "").strip("{}").lower() == key or m.get("id") == modkey):
            feats = [str(f.get("id")) for f in m.get("features") or [] if isinstance(f, dict) and f.get("id")]
            return str(m.get("id") or ""), feats
    if MOD_ID_RE.match(modkey):
        return modkey, []
    raise ViewError("no such mod")


def _content_dir():
    """(the game's content folder holding HoDGameMod_NN, the game copy's name) or ("", "")."""
    loader = os.path.dirname(USER_DIR)
    root = ""
    try:
        with open(os.path.join(loader, "config.json"), encoding="utf-8") as f:
            cfg = json.load(f)
        if isinstance(cfg, dict) and cfg.get("exe") and cfg.get("content_root"):
            root, exe = str(cfg["content_root"]), str(cfg["exe"])
    except (OSError, ValueError):
        pass
    if not root:
        try:
            from hodlib import gamepaths
            found = gamepaths.detect()
            root, exe = found.get("content_root") or "", found.get("exe") or ""
        except Exception:  # noqa: BLE001 (nothing found: the group just says so)
            return "", ""
    if not root:
        return "", ""
    name = os.path.basename(os.path.dirname(os.path.abspath(exe))) if exe else os.path.basename(root)
    return os.path.join(root, "0000000000000000", "58410A7A", "00000002"), name


def _ext_groups(modkey):
    """The groups (_ext_groups_now), kept for a few seconds: a sprite asks for many frames at once."""
    import time
    got = _EXT_CACHE.get(("defs", modkey))
    if got and time.monotonic() - got[0] < EXT_TTL:
        return got[1]
    groups = _ext_groups_now(modkey)
    _EXT_CACHE[("defs", modkey)] = (time.monotonic(), groups)
    return groups


def _ext_groups_now(modkey):
    """[{key, label, base, subs: [folder names under base]}] for the mod; a group lists only folders that exist."""
    mid, feats = _mod_identity(modkey)
    loader = os.path.dirname(USER_DIR)
    out = []
    subs = []
    try:
        from hodlib import resources
        for n in sorted(os.listdir(USER_DIR)):
            m = resources.FOLDER_RE.match(n)
            if m and m.group("id") == mid and not m.group("partial") and os.path.isdir(os.path.join(USER_DIR, n)):
                subs.append(n)
    except (OSError, ImportError):
        pass
    out.append({"key": "res", "label": "Built resources", "base": USER_DIR, "subs": subs,
                "note": "taken from your own game files and ROMs by the Mod Loader"})
    fbase = os.path.join(loader, "features")
    want = []   # (the shared "behaviour" folder holds every mod's: only this mod's own subfolder is listed)
    for s in [f for f in feats if MOD_ID_RE.match(f) and f != "behaviour"] + (["behaviour/" + mid] if MOD_ID_RE.match(mid) else []):
        if s not in want and os.path.isdir(os.path.join(fbase, *s.split("/"))):
            want.append(s)
    fsubs = want
    out.append({"key": "feat", "label": "Feature data and behaviour", "base": fbase, "subs": fsubs,
                "note": "written by the Mod Loader at each Start"})
    content, copy = _content_dir()
    psubs = []
    if content and MOD_ID_RE.match(mid):
        try:
            from hodlib import modpackage
            psubs = sorted(v["name"] for (hid, _pid), v in modpackage.installed(content).items() if hid == mid)
        except (OSError, ImportError):
            pass
    out.append({"key": "pkg", "label": "Package installed in the game" + (": " + copy if copy else ""), "base": content, "subs": psubs,
                "note": "put into the game copy by the Mod Loader's Start"})
    return out


def _plain(rbase, base, p):
    """Whether p (under base) is reached without a link or junction: its real path is where its name says it is."""
    rel = os.path.relpath(p, base)
    return os.path.normcase(os.path.realpath(p)) == os.path.normcase(os.path.join(rbase, rel))


def _walk_group(g, limit):
    """[(name, size, mtime_ns)] of the files under a group's folders; no links, no escapes, capped."""
    files = []
    base = g["base"]
    if not base or not os.path.isdir(base) or limit <= 0:
        return files, False
    rbase = os.path.realpath(base)
    for sub in g["subs"]:
        top = os.path.join(base, *sub.split("/"))
        if os.path.islink(top) or not _plain(rbase, base, top):
            continue
        for r, dirs, names in os.walk(top, followlinks=False):
            dirs[:] = sorted(d for d in dirs if not os.path.islink(os.path.join(r, d)) and _plain(rbase, base, os.path.join(r, d)))
            for n in sorted(names):
                p = os.path.join(r, n)
                try:
                    if os.path.islink(p) or not os.path.isfile(p) or not _plain(rbase, base, p):
                        continue
                    st = os.stat(p)
                except OSError:
                    continue
                files.append((g["key"] + "/" + os.path.relpath(p, base).replace(os.sep, "/"), st.st_size, st.st_mtime_ns))
                if len(files) >= limit:
                    return files, True
    return files, False


def external(modkey):
    """What the tab lists under "Outside the mod": {mod, groups: [{key, label, note, files: [{name, size}], bytes}], truncated}."""
    import time
    groups, cut = [], False
    left = MAX_ENTRIES   # (all groups together)
    for g in _ext_groups(modkey):
        files, c = _walk_group(g, left)
        left -= len(files)
        cut = cut or c
        groups.append({"key": g["key"], "label": g["label"], "note": g["note"],
                       "files": [{"name": n, "size": s} for n, s, _m in files], "bytes": sum(s for _n, s, _m in files)})
    _EXT_CACHE[modkey] = (time.monotonic(), groups)
    return {"mod": modkey, "groups": groups, "truncated": cut, "built": any(g["files"] for g in groups)}


def _ext_path(modkey, name):
    """The disk path of one outside file, or a ViewError: inside a group's folders only, no .. and no links."""
    parts = str(name or "").split("/")
    if len(parts) < 2 or any(p in ("", ".", "..") or "\\" in p or ":" in p or p.endswith((" ", ".")) for p in parts):
        raise ViewError("no such file")
    for g in _ext_groups(modkey):
        if g["key"] != parts[0]:
            continue
        rest = "/".join(parts[1:])
        if not g["base"] or not any(rest == s or rest.startswith(s + "/") for s in g["subs"]):
            raise ViewError("no such file")
        p = os.path.join(g["base"], *parts[1:])
        rbase = os.path.realpath(g["base"])
        cur = g["base"]
        for part in parts[1:]:   # (no link on the way: a junction inside a built folder can't lead out)
            cur = os.path.join(cur, part)
            if os.path.islink(cur):
                raise ViewError("no such file")
        if not _plain(rbase, g["base"], p) or not os.path.isfile(p):   # (a junction on the way: its real path differs)
            raise ViewError("no such file")
        return p
    raise ViewError("no such file")


class _ExtInfo:
    def __init__(self, name, size, mtime):
        self.filename, self.file_size, self.compress_size = name, size, size
        self.CRC = mtime & 0xFFFFFFFF

    def is_dir(self):
        return False


class ExtZip:
    """The part of ZipFile the viewers use (infolist, getinfo, open, read) over a mod's outside files."""

    def __init__(self, modkey):
        import time
        self.key = modkey
        got = _EXT_CACHE.get(modkey)
        self._groups = got[1] if got and time.monotonic() - got[0] < EXT_TTL else external(modkey)["groups"]

    def infolist(self):
        return [_ExtInfo(f["name"], f["size"], 0) for g in self._groups for f in g["files"]]

    def getinfo(self, name):
        try:
            p = _ext_path(self.key, name)
            st = os.stat(p)
        except (ViewError, OSError):
            raise KeyError(name)
        return _ExtInfo(name, st.st_size, st.st_mtime_ns)

    def open(self, info, mode="r"):
        name = info.filename if hasattr(info, "filename") else info
        try:
            return open(_ext_path(self.key, name), "rb")
        except (ViewError, OSError):
            raise KeyError(name)

    def read(self, info):
        with self.open(info) as f:
            return f.read()


def _entry(z, name):
    try:
        return z.getinfo(name)
    except KeyError:
        raise ViewError("no such file in the mod")


def _read(z, name, cap):
    """(the first cap bytes, whether more follow). Read in pieces: a packed bomb costs only cap."""
    info = _entry(z, name)
    with z.open(info) as f:
        data = f.read(cap + 1)
    return data[:cap], len(data) > cap or info.file_size > cap


# ------------------------------------------------------------------ one file

def kind_of(name, head=b""):
    ext = os.path.splitext(name)[1].lower()
    if ext in IMAGE_RAW:
        return "image"
    if ext == ".dds":
        return "dds"
    if ext in AUDIO_RAW:
        return "audio"
    if ext == ".xwb":
        return "wavebank"
    if ext in AUDIO_FFMPEG:
        return "audio-convert"
    if ext == ".opd":
        return "opd"
    if ext in TEXT_LANG or (ext == "" and _looks_text(head)):
        return "text"
    if ext not in (".dat", ".bin", ".wasm", ".exe", ".dll", ".zip", ".xwb", ".opd") and _looks_text(head) and head:
        return "text"
    return "hex"


def _looks_text(b):
    if not b:
        return True
    if b"\0" in b[:4096]:
        return False
    try:
        b[:4096].decode("utf-8")
    except UnicodeDecodeError as e:
        if e.start < min(len(b), 4096) - 4:
            return False
    return True


def hexdump(data, base=0):
    lines = []
    for i in range(0, len(data), 16):
        row = data[i:i + 16]
        hx = " ".join("%02x" % c for c in row[:8]) + "  " + " ".join("%02x" % c for c in row[8:])
        asc = "".join(chr(c) if 32 <= c < 127 else "." for c in row)
        lines.append("%08x  %-49s |%s|" % (base + i, hx, asc))
    return "\n".join(lines)


def opd_info(data):
    from hodlib import opd
    out = {"size": len(data), "magic": data[:4].decode("latin-1", "replace")}
    try:
        secs = opd.sections(data)
        out["sections"] = [{"offset": o, "size": s} for o, s in secs]
        out["frames"] = len(opd.records(data, "frame"))
        out["animations"] = len(opd.records(data, "anim"))
    except (ValueError, struct.error, IndexError) as e:
        out["note"] = "the sprite sections could not be read (%s)" % e
    return out


def file_view(src, name, offset=0):
    z = _open(src)
    info = _entry(z, name)
    ext = os.path.splitext(name)[1].lower()
    head, _more = _read(z, name, 8192)
    kind = kind_of(name, head)
    base = {"name": name, "size": info.file_size, "packed": info.compress_size, "kind": kind, "ext": ext}
    if kind == "text":
        data, cut = _read(z, name, MAX_TEXT)
        base.update(lang=TEXT_LANG.get(ext, "markup" if name == "hodmod.json" else "plain"),
                    text=data.decode("utf-8", "replace"), truncated=cut)
        base["editable"] = not src.startswith("x:") and not cut and "�" not in base["text"]   # (shown as it is, so saving it again keeps the bytes)
        if name.endswith(".json") or name == "hodmod.json":
            base["lang"] = "json"
    elif kind in ("image", "audio") and info.file_size > MAX_RAW:
        base.update(kind="hex", note="too large to play or show here (%d MiB)" % (info.file_size >> 20))
        base.update(_hex_page(z, name, offset, info.file_size))
    elif kind == "dds":
        try:
            blob, _ = _read(z, name, MAX_RAW)
            from hodlib import dds
            hd = dds.header(blob)
            base.update(width=hd["width"], height=hd["height"])
        except Exception as e:  # noqa: BLE001
            base.update(kind="hex", note="a DDS picture that can't be drawn: %s" % e)
            base.update(_hex_page(z, name, offset, info.file_size))
    elif kind == "opd":
        data, _ = _read(z, name, MAX_RAW)
        base["info"] = opd_info(data)
        try:
            base["sprite"] = sprite_summary(src, name)
        except (ViewError, ValueError, OSError, struct.error, IndexError, KeyError) as e:   # (drawn when it can be: else the info and hex)
            base["sprite_error"] = str(e)
        base.update(_hex_page(z, name, offset, info.file_size))
    elif kind == "wavebank":
        try:
            base["tracks"] = wavebank_tracks(_read(z, name, MAX_RAW)[0])
        except (ViewError, ValueError, struct.error, LookupError) as e:
            base.update(kind="hex", note="a sound bank that can't be read here: %s" % e)
        base.update(_hex_page(z, name, offset, info.file_size))
    elif kind == "audio-convert":
        base.update(_hex_page(z, name, offset, info.file_size))
    elif kind == "hex":
        base.update(_hex_page(z, name, offset, info.file_size))
    return base


def _hex_page(z, name, offset, size):
    offset = max(0, min(int(offset or 0), max(size - 1, 0))) // 16 * 16
    info = _entry(z, name)
    with z.open(info) as f:   # (a zip stream can't seek: read past the offset in pieces)
        left = offset
        while left > 0:
            got = f.read(min(left, 1 << 20))
            if not got:
                break
            left -= len(got)
        data = f.read(HEX_PAGE)
    return {"hex": hexdump(data, offset), "offset": offset, "page": HEX_PAGE, "has_more": offset + len(data) < size}


# ------------------------------------------------------------------ converted pictures and sounds

def _png(rgba):
    h, w = rgba.shape[:2]
    raw = b"".join(b"\0" + rgba[y].tobytes() for y in range(h))

    def chunk(t, d):
        c = t + d
        return struct.pack(">I", len(d)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + \
        chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")


def dds_png(src, name):
    from hodlib import dds
    blob, _ = _read(_open(src), name, MAX_RAW)
    return _png(dds.decode(blob))


def wavebank_tracks(blob):
    """[{index, format, seconds, bytes}] of an XACT wave bank (.xwb: the game's sounds and music), the first 512."""
    from hodlib import xact
    try:
        wb = xact.read_wavebank(blob)
    except (ValueError, struct.error, LookupError) as e:
        raise ViewError(str(e))
    return [{"index": i, "format": str(e.fmt), "seconds": round(e.duration / max(e.fmt.rate, 1), 2), "bytes": len(e.data),
             "loops": bool(e.loop_length)} for i, e in enumerate(wb.entries[:512])]


def _bank_entry_audio(blob, track):
    """(suffix, bytes) of one wave bank entry that ffmpeg or the browser reads: an XMA2 RIFF, or a WAV for PCM."""
    from hodlib import xact, xmatracks
    try:
        wb = xact.read_wavebank(blob)
    except (ValueError, struct.error, LookupError) as e:
        raise ViewError("not a wave bank this viewer can read (%s)" % e)
    if not 0 <= track < len(wb.entries):
        raise ViewError("no such track in the bank")
    e = wb.entries[track]
    if e.fmt.tag == xact.TAG_XMA:
        return ".wav", xmatracks.entry_to_riff(e)
    if e.fmt.tag == xact.TAG_PCM:
        pcm = e.pcm_samples()
        out = io.BytesIO()
        with wave.open(out, "wb") as w:
            w.setnchannels(e.fmt.channels)
            w.setsampwidth(2 if e.fmt.bits16 else 1)
            w.setframerate(e.fmt.rate)
            w.writeframes(pcm.astype("<i2").tobytes() if e.fmt.bits16 else pcm.tobytes())
        return "pcm", out.getvalue()
    raise ViewError("this track is %s: this viewer plays XMA and PCM" % xact.TAG_NAMES.get(e.fmt.tag, e.fmt.tag))


def audio_wav(src, name, track=0):
    from hodlib import ffmpegtools
    ext = os.path.splitext(name)[1].lower()
    if ext != ".xwb" and ext not in AUDIO_FFMPEG:   # (playlist and concat files would make ffmpeg read other files)
        raise ViewError("not a sound format this viewer converts")
    exe = ffmpegtools.path()
    blob, cut = _read(_open(src), name, MAX_RAW)
    if cut:
        raise ViewError("that sound is too large to convert here")
    if ext == ".xwb":
        ext, blob = _bank_entry_audio(blob, int(track or 0))
        if ext == "pcm":
            return blob
    if not exe:
        raise ViewError("ffmpeg is not set up (the Music tab can fetch it), so this sound can't be converted")
    with tempfile.TemporaryDirectory(prefix="hodview_") as d:
        inp, out = os.path.join(d, "in" + ext), os.path.join(d, "out.wav")
        with open(inp, "wb") as f:
            f.write(blob)
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            r = subprocess.run([exe, "-v", "error", "-y", *ffmpegtools.input_args(inp), "-t", "600", "-f", "wav", out],
                               capture_output=True, timeout=60, creationflags=flags)
        except (OSError, subprocess.TimeoutExpired):
            raise ViewError("ffmpeg could not convert that sound")
        if r.returncode != 0 or not os.path.isfile(out):
            raise ViewError("ffmpeg can't read that sound (%s)" % r.stderr.decode("utf-8", "replace").strip()[:200])
        with open(out, "rb") as f:
            return f.read()


# ------------------------------------------------------------------ sprites (.opd with its .csr pages and .col palettes)

_SPRITES = collections.OrderedDict()   # (src, name, the folder's files and checksums) -> (Sprite, missing)
_GAME_FILES = {}


def _game_files():
    """{lower-case file name: [paths]} of the game's sprite files (pages and palettes a mod's opd may use from the game)."""
    if not _GAME_FILES:
        try:
            from hodlib import library
            root = os.path.join(library.GAME_DATA, "data", "opd")
            for r, _d, files in os.walk(root):
                for f in files:
                    if f.lower().endswith((".csr", ".col")):
                        _GAME_FILES.setdefault(f.lower(), []).append(os.path.join(r, f))
        except (OSError, ImportError, AttributeError):
            pass
        _GAME_FILES.setdefault("", [])
    return _GAME_FILES


_SPRITE_LOCK = threading.Lock()   # (one sprite is built at a time: the page asks for many frames at once)
MAX_SPRITE_BYTES = 64 << 20      # all the files one sprite takes from the mod
MAX_CANVAS = 4_000_000           # pixels of one drawn frame
SAFE_FILE = re.compile(r"^[\w .()+-]{1,100}\Z")


def _sprite(src, name):
    """(Sprite, [missing file names]): the opd with the pages and palette it names, from beside it in the mod; any it
    lacks are taken from the player's game files when the game has exactly one such file."""
    from hodlib import sprites
    z = _open(src)
    folder = posixpath.dirname(name)
    sibs = {}
    for i in z.infolist():
        base = posixpath.basename(i.filename)
        if (not i.filename.endswith("/") and posixpath.dirname(i.filename) == folder and
                base.lower().endswith((".opd", ".csr", ".col")) and i.file_size <= MAX_RAW and SAFE_FILE.match(base)):
            sibs[base.lower()] = i
    key = (src, name, tuple(sorted((k, i.CRC, i.file_size) for k, i in sibs.items())))
    with _SPRITE_LOCK:
        got = _SPRITES.get(key)
        if got:
            _SPRITES.move_to_end(key)
            return got
        _entry(z, name)
        own = sibs.get(posixpath.basename(name).lower())
        if own is None:
            raise ViewError("not a sprite file")
        budget = [MAX_SPRITE_BYTES]

        def put(d, fname, data):
            budget[0] -= len(data)
            if budget[0] < 0:
                raise ViewError("this sprite holds too much data to draw here")
            with open(os.path.join(d, fname), "wb") as f:   # (names pass SAFE_FILE: no folders, no drive)
                f.write(data)

        with tempfile.TemporaryDirectory(prefix="hodopd_") as d:
            opd_name = posixpath.basename(name)
            put(d, opd_name, z.read(own))
            o = sprites.Opd(os.path.join(d, opd_name))
            if len(o.pages) > 64:
                raise ViewError("this sprite lists too many pages")
            have = {opd_name.lower()}
            decoded = [0]   # (the game reads each listed page: a page listed twice is decoded twice)
            missing = []
            index = None

            def take(fname_lower):
                i = sibs.get(fname_lower)
                if i is not None and fname_lower not in have:
                    put(d, posixpath.basename(i.filename), z.read(i))
                    have.add(fname_lower)
                return i.file_size if i is not None else 0

            def from_game(cands):
                nonlocal index
                if len(cands) == 1 and SAFE_FILE.match(os.path.basename(cands[0])):
                    with open(cands[0], "rb") as g:
                        put(d, os.path.basename(cands[0]), g.read(MAX_RAW))
                    have.add(os.path.basename(cands[0]).lower())
                    decoded[0] += os.path.getsize(os.path.join(d, os.path.basename(cands[0])))
                    return True
                return False

            for want in o.pages:
                w = want.lower()
                hit = [k for k in (w, w + ".csr") if k in sibs]   # (the exact name first, as Sprite looks)
                if not hit:
                    hit = [k for k in sibs if k.endswith(".csr") and k.startswith(w)]   # (a name cut at 15 characters)
                    hit = hit if len(hit) == 1 else []
                if hit:
                    decoded[0] += take(hit[0]) or sibs[hit[0]].file_size
                    if decoded[0] > MAX_SPRITE_BYTES:
                        raise ViewError("this sprite holds too much data to draw here")
                    continue
                index = index or _game_files()
                cands = index.get(w) or index.get(w + ".csr") or []
                if not cands and len(w) >= 8:   # (names are cut at 15 characters)
                    cands = [p for k, ps in index.items() if k and k.startswith(w) for p in ps]
                if not from_game(cands):
                    missing.append(want)
                elif decoded[0] > MAX_SPRITE_BYTES:
                    raise ViewError("this sprite holds too much data to draw here")
            col = next((k for k in (n.lower() for n in o.palettes) if k in sibs), None) or \
                next((k for k in sorted(sibs) if k.endswith(".col")), None)
            if col:
                take(col)
            else:   # (the palette the opd names, from the game)
                index = index or _game_files()
                if not any(from_game(index.get(n.lower()) or []) for n in o.palettes):
                    missing.append("a palette (.col)")
            spr = sprites.Sprite(os.path.join(d, opd_name))
        got = (spr, missing)
        _SPRITES[key] = got
        while len(_SPRITES) > 3:
            _SPRITES.popitem(last=False)
        return got


def sprite_summary(src, name):
    spr, missing = _sprite(src, name)
    o = spr.opd
    return {"frames": len(o.frames), "missing": missing, "palette": bool(spr.col is not None),
            "anims": [{"name": a.name, "keys": [[k[0], k[1]] if isinstance(k, (list, tuple)) else [k.frame, k.duration] for k in a.keys][:200]}
                      for a in o.anims[:200]]}


def sprite_frame_png(src, name, frame, anim=None):
    spr, _missing = _sprite(src, name)
    o = spr.opd
    if not 0 <= frame < len(o.frames):
        raise ViewError("no such frame")
    box = None
    if anim is not None and 0 <= anim < len(o.anims):   # (one canvas for the whole animation, so it does not jump)
        boxes = []
        for k in o.anims[anim].keys:
            fi = k[0] if isinstance(k, (list, tuple)) else k.frame
            b = o.frames[fi].bbox() if 0 <= fi < len(o.frames) else None
            if b:
                boxes.append(b)
        if boxes:
            box = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))
            if (box[2] - box[0]) * (box[3] - box[1]) > MAX_CANVAS:
                box = None
    bb = box or o.frames[frame].bbox()
    if bb and (bb[2] - bb[0]) * (bb[3] - bb[1]) > MAX_CANVAS:   # (part sizes and places come from the file)
        raise ViewError("this frame is too large to draw here")
    img, _ = spr.render(frame, box)
    return _png(img)


# ------------------------------------------------------------------ HTTP

def _send(h, code, ctype, body, cache="no-store"):
    h.send_response(code)
    h.send_header("Content-Type", ctype)
    h.send_header("Content-Length", str(len(body)))
    h.send_header("Cache-Control", cache)
    h.end_headers()
    h.wfile.write(body)


def _json(h, obj, code=200):
    _send(h, code, "application/json", json.dumps(obj).encode())


def _page_file(h, fname, ctype):
    with open(os.path.join(STATIC, fname), "rb") as f:
        _send(h, 200, ctype, f.read(), "no-cache")


def handle_get(h, url, q):
    """True when the path is this tab's."""
    p = url.path
    g = lambda k: (q.get(k) or [""])[0]   # noqa: E731
    if p in ("/hodmods", "/hodmods.html"):
        _page_file(h, "hodmods.html", "text/html; charset=utf-8")
        return True
    if p == "/hodmods.js":
        _page_file(h, "hodmods.js", "text/javascript; charset=utf-8")
        return True
    if p == "/hodmods.css":
        _page_file(h, "hodmods.css", "text/css")
        return True
    if not p.startswith("/api/modview/"):
        return False
    if g("src").startswith("p:"):   # (a file anywhere on the PC or a share: never opened for a bare address)
        _json(h, {"error": "unknown mod source"}, 404)
        return True
    from hodlib import modedit
    if modedit.handle_get(h, url, q):
        return True
    try:
        if p == "/api/modview/list":
            _json(h, {"mods": listing()})
        elif p == "/api/modview/external":
            _json(h, external(g("mod")))
        elif p == "/api/modview/mod":
            _json(h, mod_info(g("src")))
        elif p == "/api/modview/file":
            _json(h, file_view(g("src"), g("name"), g("offset") or 0))
        elif p == "/api/modview/raw":
            name = g("name")
            ext = os.path.splitext(name)[1].lower()
            ctype = IMAGE_RAW.get(ext) or AUDIO_RAW.get(ext)
            if not ctype:
                raise ViewError("not a picture or sound the browser plays")
            data, cut = _read(_open(g("src")), name, MAX_RAW)
            if cut:
                raise ViewError("too large")
            _send(h, 200, ctype, data)
        elif p == "/api/modview/image":
            _send(h, 200, "image/png", dds_png(g("src"), g("name")))
        elif p == "/api/modview/audio":
            _send(h, 200, "audio/wav", audio_wav(g("src"), g("name"), g("track") or 0))
        elif p == "/api/modview/opdframe":
            _send(h, 200, "image/png", sprite_frame_png(g("src"), g("name"), int(g("frame") or 0), int(g("anim")) if g("anim") != "" else None))
        else:
            h.send_error(404)
    except ViewError as e:
        _json(h, {"error": str(e)}, 404)
    except (OSError, ValueError, KeyError, IndexError, MemoryError, NotImplementedError, struct.error, wave.Error, zipfile.BadZipFile, zlib.error) as e:
        _json(h, {"error": "can't read that: %s" % e}, 400)
    return True


def upload(name, b64):
    try:
        data = base64.b64decode(str(b64 or ""), validate=False)
    except ValueError:
        raise ViewError("the file arrived damaged")
    if len(data) > MAX_UPLOAD:
        raise ViewError("that file is too large")
    if not zipfile.is_zipfile(io.BytesIO(data)):
        raise ViewError("that is not a .hodmod (not a zip file)")
    uid = hashlib.sha256(data).hexdigest()[:16]
    with _LOCK:
        _UPLOADS.pop(uid, None)
        _UPLOADS[uid] = (re.sub(r"[^\w .()+-]", "_", os.path.basename(str(name or "mod")))[:80], data)
        while len(_UPLOADS) > MAX_UPLOADS:
            _UPLOADS.pop(next(iter(_UPLOADS)))
    return {"src": "t:" + uid, "name": _UPLOADS[uid][0]}


def handle_post(h, url, body):
    """True when the path is this tab's. body: the request's bytes (JSON)."""
    if url.path.startswith("/api/modview/edit/"):
        from hodlib import modedit
        return modedit.handle_post(h, url, body)
    if url.path != "/api/modview/upload":
        return False
    try:
        req = json.loads(body or b"{}")
        if not isinstance(req, dict):
            raise ValueError
        _json(h, upload(req.get("name"), req.get("data")))
    except ViewError as e:
        _json(h, {"error": str(e)}, 400)
    except ValueError:
        _json(h, {"error": "bad request"}, 400)
    return True
