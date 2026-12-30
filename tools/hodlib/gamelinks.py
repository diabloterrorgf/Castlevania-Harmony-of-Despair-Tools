"""Links to the game's own data in a .hodchapter: what a level has from the game or an official DLC is named in the pack and never
copied into it (docs/research/CHAPTER_LINKS.md). The player's own game and DLC make those files again when the chapter is installed,
before anything else is done with them, and a SHA-256 says that they are the ones of the level's maker.

Three kinds of file are left out of a pack:
  a whole file    the same bytes as a file of the game (a far background)
  a part of one   a few bytes of its own and then a part of a file of the game: the collision (.hit2) of a stage copied as it is, whose
                  list of rooms the tools write anew, and its placements (_set.dat), which the game's file has something after
  a picture       a layer (.arc with one 32-bit picture, .tmap) or a wall picture, of 16 x 16 cells of which some are cells of the
                  game's stage pictures, also mirrored. The others, the maker's own, are in the pack as pixels

In the pack:
  links.json          {"version": 1, "sources": [{"package": 0 | an official DLC's number, "file": "data/arc/stage00_00_bg.arc",
                       "sha256"}], "files": {"data/stage/stage31_00_far.dds": {"size", "sha256", "from": source} |
                       {"size", "sha256", "from": source, "skip": bytes, "head": base64} |
                       {"size", "sha256", "cells": "links/0.cells", "kind": "arc" | "dds" | "tmap", "mips", "name", "content"}}}
                      skip, head: the file is head, then the source from byte skip on, as much as size says
                      size, sha256: of the file as it was when the pack was made; the pack's content hash counts them
                      (modlist.pack_hash), so a level has the same hash whether its files are linked or carried.
                      content: for an .arc, the SHA-256 of what is in it, which is what an install compares (another zlib packs
                      the same picture into other bytes). name: the picture's name in the .arc
  links/<n>.cells     little-endian: "OHCL", u32 version 1, width and height in cells, tiles T, own tiles N; T times u16 source,
                      u16 how; T u32 cell in that source; N x 1024 bytes RGBA; width x height u32: 0 empty, else 1 + tile.
                      source 0xFFFF: the next of the own tiles. how: 1 mirrored left-right, 2 upside down, 4 see-through pixels
                      are 0 (as an imported picture may have them)
A source is a .dds, or the first file of an .arc: its largest level, decoded as hodlib/dds.py does it on 2026-12-27 (5 and 6 bit
colours c * 255 // 31 and // 63; the colours between them (2a + b) // 3, or (a + b) // 2). Its cells are counted from 0 row by row,
width / 16 rounded up in a row; what lies past its right or lower edge is 0. A picture comes out as a DDS as dds.argb_header has it,
with mips 2 a second level of the averages of 2 x 2 pixels, rounded down. An .arc made of tiles has one file. "content" is the
SHA-256 over, for each file in it: its name, a 0 byte, its size in decimal, a line feed, its bytes.
A reader refuses a version above its own as "newer". A writer uses the lowest version that can say what it has to.
tests/chapter_links_v1.zip holds a pack of version 1 that has to come out the same for good.

Nothing here needs the editor's library: cells are taken from the game's files, only the ones a level uses."""
import base64
import functools
import hashlib
import json
import os
import re
import struct
import sys
import threading
import zipfile
import zlib

import numpy as np

from . import dds, gamepaths, officialdlc, safejson, tilemap
from .arc import MAX_ENTRY, read_arc, write_arc

NAME, FOLDER, VERSION = "links.json", "links/", 1
CELL = 16
TILE = CELL * CELL * 4
MAGIC, HEAD = b"OHCL", struct.Struct("<4s5I")
TMAP = b"OHTM\x01\0\0\0"      # (a .tmap of version 1, whatever version tilemap.py writes one day)
OWN = 0xFFFF
NEWER = "made with a newer version of the tools: update them to install it"
MIRROR, FLIP, CLEAR = 1, 2, 4
MIN_SIZE = 256          # (smaller files are a few words the tools write themselves, such as 000info/packageNN.dat)
FEW = 16                # (so many different tiles make a level need a DLC that nothing else of it needs)
MAX_JSON = 1 << 20
MAX_HEAD = 64 << 10       # (a .hit2 has at most 255 rooms with their neighbours before its cells)
HIT = struct.Struct(">4sHHII")
MAX_CELLS = 4095
MAX_FILE = 512 << 20
MAX_MAKES = 1 << 30      # (all a pack's links make together)
MAX_OPENS = 2000         # (so often an install opens one of the game's layers for them: each time about a tenth of a second)
OPEN = 40 << 20          # ... what that counts for in trouble()'s budget: a layer unpacked
SHA_RE = re.compile(r"^[0-9a-f]{64}\Z")
PART = r"[A-Za-z0-9_][A-Za-z0-9_.\-]{0,63}"
FILE_RE = re.compile(r"^data(/%s){1,6}\Z" % PART)
CELLS_RE = re.compile(r"^links/[0-9]{1,4}\.cells\Z")
# (the only files a part of a game file is for, and so many a package can have of them: a head is bytes of whoever sent the pack)
PART_RE = re.compile(r"^data/stage/[^/]+_(hit\.hit2|set(_hard)?\.dat)\Z")
MAX_PARTS = 8
PICTURE_RE = re.compile(r"^data/(arc/stage[^/]+_(fg|bg)\.(arc|tmap)|gimmick/[eb]wall/[^/]+\.dds)\Z")
# What the pack itself has to say when it is only looked at: its texts, definitions and the names in its music banks. The tools
# write these; none is ever a link.
NEVER_RE = re.compile(r"(\.(xsb|txrc|json|lua|dll|so|xex|exe)|_def\.dat|/packages?[0-9]*\.dat)\Z", re.I)


# The official DLC each of its stages is in; every other stage is the base game's.
STAGE_DLC = {"stage00_03": 2, "stage00_04": 1, "stage00_09": 3, "stage00_10": 4, "stage00_11": 7}
ORIGINALS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "game_pictures.json")
_CARRY = []             # (tests: carry_all)


class LinkError(ValueError):
    pass


def _need(cond, what):
    if not cond:
        raise LinkError("damaged links (%s)" % what)


def _sha(data):
    return hashlib.sha256(data).hexdigest()


@functools.lru_cache(None)
def originals():
    """{"package:file": SHA-256} of the stage pictures and far backgrounds of the game and its DLC as they were sold."""
    try:
        with open(ORIGINALS, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


_SHAS = {}


def file_sha(path):
    """A file's SHA-256, kept while its size and time stay the same."""
    st = os.stat(path)
    key = os.path.normcase(os.path.abspath(path)), st.st_size, st.st_mtime_ns
    if key not in _SHAS:
        with open(path, "rb") as f:
            _SHAS[key] = _sha(f.read())
    return _SHAS[key]


def stages_of(project, walls=True, assets=None):
    """The keys of the game's stages a level paints with or has the far background of. walls: those the pictures of its walls were
    painted from too; with assets (the folder of the level's pictures) only of walls whose picture is there: another isn't in the
    built level either."""
    keys, used = project.get("tilesets") or [], set()
    for layer in ("fg", "bg"):
        v = np.frombuffer(base64.b64decode(project.get(layer) or ""), "<u4")
        used |= {int(n) for n in np.unique(v >> 24)} - {0}
    out = {keys[n - 1] for n in used if n <= len(keys)}
    from . import ownwalls, survivalarena   # (walls with a picture painted from tiles: ownwalls.py)
    own = project.get("own_walls") if isinstance(project.get("own_walls"), dict) else {}
    for kind, n in {ownwalls.uses(g) for m in survivalarena.PLACEMENT_MODES for g in (project.get(m) or {}).get("gimmicks") or []} - {None} if walls else ():
        e = (own.get(kind) or [])[n:n + 1]
        c = e[0].get("cells") if e and isinstance(e[0], dict) else None
        if isinstance(c, dict) and (assets is None or os.path.isfile(os.path.join(assets, os.path.basename(str(e[0].get("image") or ""))))):
            names = c["ts"] if isinstance(c.get("ts"), list) else keys
            for layer in ("fg", "bg"):
                try:
                    b = base64.b64decode(c.get(layer) or "")
                except (ValueError, TypeError):   # (a painting cut short: its picture is there all the same)
                    continue
                out |= {names[n - 1] for n in {int(v) for v in np.unique(np.frombuffer(b, "<u4", len(b) // 4) >> 24)} - {0}
                        if n <= len(names) and isinstance(names[n - 1], str)}
    if not project.get("far_rom") and not project.get("far_image"):
        out.add(project.get("far") or "stage00_00")
    return sorted(k for k in out if isinstance(k, str) and re.match(r"stage\w{1,16}\Z", k))


def arc_sha(entries):
    """SHA-256 of what an .arc holds: each file's name, size and bytes, in order (as modlist._arc_sha)."""
    h = hashlib.sha256()
    for name, data in entries:
        h.update(name.encode("utf-8") + b"\0%d\n" % len(data))
        h.update(data)
    return h.hexdigest()


# ---------------------------------------------------------------- the player's game
def _inside(root, rel):
    """The file `rel` in a folder, whatever the case of its names there (systems differ), or None."""
    p = os.path.join(root, *rel.split("/"))
    if os.path.isfile(p):
        return p
    p = root
    for part in rel.split("/"):
        try:
            hit = next((n for n in sorted(os.listdir(p)) if n.lower() == part.lower()), None)
        except OSError:
            return None
        if hit is None:
            return None
        p = os.path.join(p, hit)
    return p if os.path.isfile(p) else None


class Game:
    """The files of one game and its official DLC. content_dir, game_data: default the ones the tools found."""

    def __init__(self, content_dir=None, game_data=None):
        if content_dir is None or game_data is None:
            from . import library
            content_dir, game_data = content_dir or library.CONTENT, game_data or library.GAME_DATA
        self.roots = {0: game_data} if os.path.isdir(os.path.join(game_data, "data")) else {}
        for number, names in officialdlc.folders(content_dir).items():
            self.roots[number] = os.path.join(content_dir, names[0])

    def path(self, package, rel):
        return _inside(self.roots[package], rel) if package in self.roots else None

    def files(self):
        """[(package, "data/...", path, size, time)] of every file."""
        out = []
        for package, root in sorted(self.roots.items()):
            for at, dirs, names in os.walk(os.path.join(root, "data")):
                dirs.sort()
                for n in sorted(names):
                    p = os.path.join(at, n)
                    rel = os.path.relpath(p, root).replace("\\", "/")
                    if FILE_RE.match(rel):
                        st = os.stat(p)
                        out.append((package, rel, p, st.st_size, st.st_mtime_ns))
        return out


def dlc_name(number):
    return gamepaths.OFFICIAL_NAMES.get(number, "package %d" % number)


# ---------------------------------------------------------------- cells of a picture
class Picture:
    """A picture's 16 x 16 cells, each decoded only when asked for: a phone has no room for a whole layer more than once.
    A cell over the right or lower edge is see-through there, as the editor's library has it."""

    def __init__(self, data):
        hd = dds.header(data)
        self.w, self.h = hd["width"], hd["height"]
        _need(0 < self.w <= 16384 and 0 < self.h <= 16384, "a picture of the game")
        self.cols, self.rows = -(-self.w // CELL), -(-self.h // CELL)
        self.count = self.cols * self.rows
        self.kind = hd["fourcc"].decode("latin-1") if hd["fourcc"] in (b"DXT1", b"DXT3", b"DXT5") else ""
        if self.kind:
            self.bw, self.bh, size = (self.w + 3) // 4, (self.h + 3) // 4, 8 if self.kind == "DXT1" else 16
            self.px = np.frombuffer(data, ">u2", self.bw * self.bh * size // 2, 128).reshape(self.bh, self.bw, size // 2)
        elif hd["bits"] == 32:
            self.px = np.frombuffer(data, np.uint8, self.w * self.h * 4, 128).reshape(self.h, self.w, 4)
        else:   # (small ones only: the game's 16-bit pictures)
            self.kind, self.px = "rgba", dds.decode(data)

    def cells(self, which):
        """(n, 16, 16, 4) RGBA of the cells with these numbers (row by row)."""
        which = np.asarray(which, np.int64)
        y, x = which // self.cols, which % self.cols
        if self.kind.startswith("DXT"):
            by, bx = y[:, None] * 4 + np.arange(4), x[:, None] * 4 + np.arange(4)
            got = self.px[np.minimum(by, self.bh - 1)[:, :, None], np.minimum(bx, self.bw - 1)[:, None, :]]
            out = dds._decode_dxt(got.astype("<u2").tobytes(), CELL, CELL * len(which), self.kind).reshape(-1, CELL, CELL, 4).copy() \
                if len(which) else np.zeros((0, CELL, CELL, 4), np.uint8)
        else:
            py, px = y[:, None] * CELL + np.arange(CELL), x[:, None] * CELL + np.arange(CELL)
            out = self.px[np.minimum(py, self.h - 1)[:, :, None], np.minimum(px, self.w - 1)[:, None, :]]
            if self.kind != "rgba":
                out = out[..., [1, 2, 3, 0]]
        if self.w % CELL:
            out[x == self.cols - 1, :, self.w % CELL:] = 0
        if self.h % CELL:
            out[y == self.rows - 1, self.h % CELL:] = 0
        return out


def picture_of(rel, data):
    """The Picture in a file of the game (an .arc's first, or a .dds)."""
    if rel.lower().endswith(".arc"):
        entries = read_arc(data)
        _need(entries, "%s is empty" % rel)
        data = entries[0][1]
    return Picture(data)


def _clear(cells):
    out = cells.copy()
    out[out[..., 3] == 0] = 0
    return out


def _turned(cells, how):
    if how & MIRROR:
        cells = cells[:, :, ::-1]
    if how & FLIP:
        cells = cells[:, ::-1]
    return _clear(cells) if how & CLEAR else cells


@functools.lru_cache(None)
def _weights():   # (not made when this is imported: a phone's app lists its mods without numpy)
    return np.frombuffer(b"".join(hashlib.sha256(b"cell %d" % i).digest()[:8] for i in range(CELL * CELL)), "<u8") | np.uint64(1)


def _hash(cells):
    """A 64-bit number for each cell (a match is compared pixel by pixel before it is used)."""
    v = np.ascontiguousarray(cells).reshape(len(cells), TILE).view("<u4").astype(np.uint64)
    return (v * _weights()).sum(1, dtype=np.uint64)


def _colours(cells):
    v = np.sort(np.ascontiguousarray(cells).reshape(len(cells), TILE).view("<u4"), 1)
    return (np.diff(v, axis=1) != 0).sum(1) + 1


# ---------------------------------------------------------------- which cells the game has
_INDEX, _INDEX_LOCK = {}, threading.Lock()


def _index_file():
    return os.path.join(gamepaths.loader_data(), "game_cells.npz")


def _index(files):
    """(hashes sorted, package, source number, cell) of the cells of every stage picture and wall picture of the game, as they
    are and with see-through pixels 0, each once for each package, and the sources' names. Kept in memory and in a file, for as long as the game's files stay the same."""
    pics = [f for f in files if PICTURE_RE.match(f[1]) and not f[1].endswith(".tmap")]
    key = _sha(json.dumps([2] + [(p, rel, size, t) for p, rel, _, size, t in pics]).encode())
    names = [(p, rel) for p, rel, _, _, _ in pics]
    with _INDEX_LOCK:
        if key in _INDEX:
            return _INDEX[key] + (names,)
        try:
            with np.load(_index_file(), allow_pickle=False) as z:
                if str(z["key"]) == key:
                    got = tuple(z[n] for n in ("hash", "package", "source", "cell"))
                    if len({len(a) for a in got}) == 1 and (not len(got[2]) or got[2].max() < len(names)):
                        _INDEX.clear()
                        _INDEX[key] = got
                        return got + (names,)
        except (OSError, ValueError, KeyError, EOFError, zipfile.BadZipFile, zlib.error, RuntimeError, NotImplementedError):
            pass
        got = _make_index(pics)
        _INDEX.clear()
        _INDEX[key] = got
        try:
            os.makedirs(gamepaths.loader_data(), exist_ok=True)
            tmp = "%s.%d.%d.tmp" % (_index_file(), os.getpid(), threading.get_ident())
            with open(tmp, "wb") as f:
                np.savez_compressed(f, key=np.array(key), hash=got[0], package=got[1], source=got[2], cell=got[3])
            os.replace(tmp, _index_file())
        except OSError:   # (made again next time)
            try:
                os.remove(tmp)
            except OSError:
                pass
        return got + (names,)


def _cells_of_file(job):
    number, (package, rel, path, _, _) = job
    try:
        with open(path, "rb") as f:
            pic = picture_of(rel, f.read())
    except (OSError, ValueError, NotImplementedError, struct.error):   # (one that can't be read is linked to by nothing)
        return None
    hashes, cells = [], []
    for at in range(0, pic.count, 4096):
        which = np.arange(at, min(at + 4096, pic.count))
        got = pic.cells(which)
        some = got[..., 3].reshape(len(got), -1).any(1)
        got, which = got[some], which[some]
        as_is, clear = _hash(got), _hash(_clear(got))   # (both: a level may have either, _turned)
        other = as_is != clear
        hashes += [as_is, clear[other]]
        cells += [which, which[other]]
    h, first = np.unique(np.concatenate(hashes), return_index=True)
    return h, np.full(len(h), package, np.uint16), np.full(len(h), number, np.uint16), np.concatenate(cells)[first].astype(np.uint32)


def _make_index(pics):
    from concurrent.futures import ThreadPoolExecutor
    # (each takes some 200 MB for a large layer: a phone, which makes a pack only for a room, does one at a time)
    with ThreadPoolExecutor(1 if hasattr(sys, "getandroidapilevel") else 4) as pool:
        parts = [p for p in pool.map(_cells_of_file, enumerate(pics)) if p]
    if not parts:
        return np.zeros(0, np.uint64), np.zeros(0, np.uint16), np.zeros(0, np.uint16), np.zeros(0, np.uint32)
    h, p, s, c = (np.concatenate(a) for a in zip(*parts))
    order = np.lexsort((c, s, p, h))
    h, p, s, c = h[order], p[order], s[order], c[order]
    keep = np.r_[True, (h[1:] != h[:-1]) | (p[1:] != p[:-1])]
    return h[keep], p[keep], s[keep], c[keep]


# ---------------------------------------------------------------- the files a picture is in
def _open_picture(rel, data):
    """(kind, mips, name in the .arc, w, h, grid, tiles) of a layer or wall picture of the tools' making, else None."""
    try:
        if rel.endswith(".tmap"):
            w, h, tiles, grid = tilemap.read_tmap(data)
            return ("tmap", 0, "", w, h, grid, tiles) if data[:8] == TMAP else None
        name, pic = "", data
        if rel.endswith(".arc"):
            entries = read_arc(data)
            if len(entries) != 1:
                return None
            name, pic = entries[0]
        hd = dds.header(pic)
        w, h, mips = hd["width"], hd["height"], hd["mips"]
        if name and not _name(name):   # (no reader would take it)
            return None
        if hd["bits"] != 32 or hd["fourcc"].strip(b"\0") or not w or not h or w % CELL or h % CELL or mips not in (1, 2) or \
                max(w, h) > MAX_CELLS * CELL or not name.isascii():
            return None
        p = Picture(pic)
    except (ValueError, IndexError, struct.error, NotImplementedError):
        return None
    grid, tiles, seen = np.zeros(p.count, "<u4"), [], {}
    for at in range(0, p.count, 4096):
        got = p.cells(np.arange(at, min(at + 4096, p.count)))
        some = np.nonzero(got.reshape(len(got), -1).any(1))[0]
        for i in some:
            raw = got[i].tobytes()
            if raw not in seen:
                seen[raw] = len(tiles) + 1
                tiles.append(got[i])
            grid[at + i] = seen[raw]
    tiles = np.stack(tiles) if tiles else np.zeros((0, CELL, CELL, 4), np.uint8)
    return ("arc" if rel.endswith(".arc") else "dds"), mips, name, w // CELL, h // CELL, grid.reshape(h // CELL, w // CELL), tiles


def _picture_bytes(kind, mips, w, h, grid, tiles):
    """The .tmap or the 32-bit DDS of a grid of tiles, exactly as tilemap.build_tmap and dds.encode_argb write them. The picture
    is filled row by row: nothing but the result is as large as the layer."""
    if kind == "tmap":
        return b"".join((TMAP, struct.pack("<4I", w, h, len(tiles), 0),
                         np.ascontiguousarray(tiles, np.uint8).tobytes(), grid.astype("<u4").tobytes()))
    pw, ph = w * CELL, h * CELL
    top = pw * ph * 4
    whole = bytearray(128 + top + (top // 4 if mips == 2 else 0))
    out = np.frombuffer(whole, np.uint8)
    out[:128] = np.frombuffer(dds.argb_header(pw, ph, mips), np.uint8)
    one = out[128:128 + top].reshape(ph, pw, 4)
    two = out[128 + top:].reshape(ph // 2, pw // 2, 4) if mips == 2 else None
    withnone = np.concatenate([np.zeros((1, CELL, CELL, 4), np.uint8), tiles])[..., [3, 0, 1, 2]]
    for y in range(h):
        if not grid[y].any():
            continue
        row = withnone[grid[y]].transpose(1, 0, 2, 3).reshape(CELL, pw, 4)
        one[y * CELL:(y + 1) * CELL] = row
        if two is not None:
            q = row.astype(np.uint16)
            two[y * CELL // 2:(y + 1) * CELL // 2] = (q[0::2, 0::2] + q[1::2, 0::2] + q[0::2, 1::2] + q[1::2, 1::2]) // 4
    return whole


# ---------------------------------------------------------------- making a pack
class Maker:
    """Takes a package's files one by one and keeps the links of those that are the game's; see chapterpack._write_pack.
    stages: the keys of the game's stages the level is made of, dlc: numbers of official DLC it is known to take something from. Raises
    LinkError when one of those, or the game itself, isn't here: its pictures would go into the pack as copies."""

    def __init__(self, content_dir=None, game_data=None, stages=(), dlc=()):
        self.game = Game(content_dir, game_data)
        self.sources, self.files, self.cells, self.pictures, self.waiting = [], {}, {}, {}, {}
        self.dlc, self.stages = {n for n in dlc if n in officialdlc.BY_NUMBER} | {STAGE_DLC[k] for k in stages if k in STAGE_DLC}, set(stages)
        self.by_size, self.opens = {}, 0
        if _CARRY:
            return
        if 0 not in self.game.roots:
            raise LinkError("the game's own files were not found, and a chapter is only made beside the game its art comes from")
        gone = [dlc_name(p) for p in sorted(self.dlc) if p not in self.game.roots]
        if gone:
            raise LinkError("its art comes from your own %s DLC, which is not in your game now, and a chapter never carries copies of it: "
                            "add %s first" % (" and ".join(gone), "it" if len(gone) == 1 else "them"))
        self.all = self.game.files()
        for f in self.all:
            if f[3] >= MIN_SIZE:
                self.by_size.setdefault(f[3], []).append(f)

    def _source(self, package, rel):
        at = next((i for i, s in enumerate(self.sources) if (s["package"], s["file"]) == (package, rel)), None)
        if at is None:
            at = len(self.sources)
            self.sources.append({"package": package, "file": rel, "sha256": file_sha(self.game.path(package, rel))})
        return at

    def same_file(self, data):
        """(package, file) of the game's file with these very bytes, or None (the base game's first)."""
        same = self.by_size.get(len(data))
        if not same:
            return None
        sha = _sha(data)
        return next(((p, rel) for p, rel, path, _, _ in same if file_sha(path) == sha), None)

    def take(self, rel, data):
        """Whether the pack leaves this file out: it is linked, or a picture that rest() decides about."""
        if _CARRY or len(data) < MIN_SIZE or not FILE_RE.match(rel) or NEVER_RE.search(rel):
            return False
        same = self.same_file(data)
        if same:
            self.files[rel] = {"size": len(data), "sha256": _sha(data), "from": self._source(*same)}
            return True
        part = self._part(rel, data)
        if part:
            self.files[rel] = part
            return True
        got = _open_picture(rel, data) if PICTURE_RE.match(rel) else None
        if not got or not len(got[6]):
            return False
        self.waiting[rel] = data, got
        return True

    def _part(self, rel, data):
        """The entry of a copied stage's collision or placements, or None."""
        hit = rel.endswith(".hit2")
        if not PART_RE.match(rel) or hit and data[:4] != b"*HT*":
            return None
        at = HIT.unpack_from(data)[3] if hit else 0
        if not at <= min(MAX_HEAD, len(data)):
            return None
        for package, name, path, size, _ in self.all:
            if not name.endswith(".hit2" if hit else ".dat") or not name.startswith("data/stage/") or size < len(data) - at:
                continue
            with open(path, "rb") as f:
                src = f.read()
            skip = HIT.unpack_from(src)[3] if hit and src[:4] == b"*HT*" and len(src) >= HIT.size else 0
            if (not hit or src[4:8] == data[4:8]) and len(data) - at >= MIN_SIZE and src[skip:skip + len(data) - at] == data[at:]:
                return {"size": len(data), "sha256": _sha(data), "from": self._source(package, name), "skip": skip,
                        "head": base64.b64encode(data[:at]).decode("ascii")}
        return None

    def _used(self, package, rel):
        if (package, rel) not in self.pictures:
            while len(self.pictures) > 1:   # (a layer of the game is up to 50 MB)
                self.pictures.pop(next(iter(self.pictures)))
            with open(self.game.path(package, rel), "rb") as f:
                self.pictures[package, rel] = picture_of(rel, f.read())
        return self.pictures[package, rel]

    def _found(self, tiles):
        """{tile: {package: (how it is turned, row of the index)}}"""
        hashes, packages = _index(self.all)[:2]
        found = {}
        for how in (0, MIRROR, FLIP, MIRROR | FLIP):
            want = _hash(_turned(tiles, how))
            lo, hi = np.searchsorted(hashes, want, "left"), np.searchsorted(hashes, want, "right")
            for t in np.nonzero(hi > lo)[0]:
                for r in range(lo[t], hi[t]):
                    found.setdefault(int(t), {}).setdefault(int(packages[r]), (how, int(r)))
        return found

    def rest(self):
        """Links the pictures, once all files were taken. Yields (file, bytes) of those that are carried after all.
        Which DLC they may link to is decided for the whole level: one it needs anyway, else one with FEW or more of its tiles."""
        found = {rel: self._found(got[6]) for rel, (_, got) in sorted(self.waiting.items())}
        order = [0] + sorted({s["package"] for s in self.sources} - {0} | self.dlc)
        left = {}      # a tile no package of `order` has -> the packages that have it
        for rel, by_tile in found.items():
            tiles = self.waiting[rel][1][6]
            for t, by in by_tile.items():
                if not set(by) & set(order):
                    left[tiles[t].tobytes()] = set(by)
        while left:
            count = {p: 0 for by in left.values() for p in by}
            for raw, by in left.items():
                for p in by:
                    count[p] += raw != raw[:4] * (CELL * CELL)   # (one of a single colour is nobody's)
            p = max(count, key=lambda p: (count[p], -p))
            if count[p] < FEW:   # (a few tiles two games share are no reason to need a DLC)
                break
            order.append(p)
            left = {raw: by for raw, by in left.items() if p not in by}
        for rel, by_tile in found.items():
            data, got = self.waiting.pop(rel)
            pick = {t: next(by[p] for p in order if p in by) for t, by in by_tile.items() if set(by) & set(order)}
            if not self._link(rel, data, got, pick):
                yield rel, data

    def _link(self, rel, data, got, pick):
        kind, mips, name, w, h, grid, tiles = got
        sources, cells, names = _index(self.all)[2:]
        links, before = np.zeros((len(tiles), 2), "<u2"), len(self.sources)
        links[:, 0] = OWN
        at = np.zeros(len(tiles), "<u4")
        groups = {}
        for t, (how, r) in pick.items():
            groups.setdefault(int(sources[r]), []).append((t, how, int(cells[r])))
        for s, some in sorted(groups.items()):
            pic = self._used(*names[s])
            pixels = pic.cells([c for _, _, c in some])
            for (t, how, c), px in zip(some, pixels):
                for h2 in (how, how | CLEAR):
                    if (_turned(px[None], h2)[0] == tiles[t]).all():
                        links[t] = self._source(*names[s]), h2
                        at[t] = c
                        break
        mine = links[:, 0] == OWN
        opens = self.opens + len(np.unique(links[~mine, 0]))
        if mine.all() or len(tiles) > w * h or opens > MAX_OPENS:   # (no reader would take it)
            del self.sources[before:]
            return False
        blob = b"".join((HEAD.pack(MAGIC, 1, w, h, len(tiles), int(mine.sum())), links.tobytes(), at.tobytes(),
                         np.ascontiguousarray(tiles[mine]).tobytes(), grid.astype("<u4").tobytes()))
        entry = {"size": len(data), "sha256": _sha(data), "cells": "%s%d.cells" % (FOLDER, len(self.cells)), "kind": kind}
        if kind != "tmap":
            entry["mips"] = mips
        if kind == "arc":
            entry.update(name=name, content=arc_sha(read_arc(data)))
        try:   # (made again from the game as an install does: anything else than the file itself, and it is carried)
            _make(entry, blob, self.sources, self._used)
        except LinkError:
            del self.sources[before:]
            return False
        self.cells[entry["cells"]], self.files[rel], self.opens = blob, entry, opens
        return True

    def changed(self):
        """The files of the game that the level is made of and that are not the original ones here (ORIGINALS): others can't
        install what links to them, and tiles that are in no file of the game any more are carried."""
        used = {(s["package"], s["file"]) for s in self.sources} | {
            (STAGE_DLC.get(k, 0), rel % k) for k in self.stages for rel in ("data/arc/%s_fg.arc", "data/arc/%s_bg.arc", "data/stage/%s_far.dds")}
        out = []
        for package, rel in sorted(used):
            sha, path = originals().get("%d:%s" % (package, rel)), self.game.path(package, rel)
            if sha and path and file_sha(path) != sha:
                out.append(rel)
        return out

    def finish(self):
        """{name in the zip: bytes} of the links; {} when the pack has none."""
        if not self.files:
            return {}
        used = sorted({f["from"] for f in self.files.values() if "from" in f} |
                      {int(s) for b in self.cells.values() for s in np.unique(_read_cells(b)[4][:, 0]) if s != OWN})
        _need(used == list(range(len(self.sources))), "sources")
        blob = json.dumps({"version": VERSION, "sources": self.sources, "files": dict(sorted(self.files.items()))}, indent=1)
        return {NAME: blob.encode("utf-8"), **self.cells}

    def check(self, path):
        """Raises LinkError when the finished pack holds a file of the game all the same."""
        with zipfile.ZipFile(path) as z:
            for i in z.infolist():
                if i.file_size in self.by_size and not NEVER_RE.search(i.filename):
                    same = self.same_file(z.read(i))
                    if same:
                        raise LinkError("%s is the game's own %s: a chapter to share never holds one" % (i.filename, same[1]))


# ---------------------------------------------------------------- reading a pack
def _read_cells(blob):
    """(w, h, grid, own tiles, links (T, 2), cells (T,)) of a .cells file, every number checked."""
    _need(len(blob) >= HEAD.size, "cells")
    magic, version, w, h, t, n = HEAD.unpack_from(blob)
    _need(magic == MAGIC, "cells")
    if version > 1:
        raise LinkError(NEWER)
    _need(version == 1, "cells")
    _need(1 <= w <= MAX_CELLS and 1 <= h <= MAX_CELLS and n <= t, "cells")
    _need(t <= w * h, "tiles that no cell uses")
    if t > tilemap.MAX_TILES:
        raise LinkError("a layer holds at most %d different tiles (this one has %d)" % (tilemap.MAX_TILES, t))
    _need(len(blob) == HEAD.size + 8 * t + TILE * n + 4 * w * h, "cells")
    links = np.frombuffer(blob, "<u2", 2 * t, HEAD.size).reshape(t, 2)
    cells = np.frombuffer(blob, "<u4", t, HEAD.size + 4 * t)
    own = np.frombuffer(blob, np.uint8, TILE * n, HEAD.size + 8 * t).reshape(n, CELL, CELL, 4)
    grid = np.frombuffer(blob, "<u4", w * h, HEAD.size + 8 * t + TILE * n).reshape(h, w)
    _need((links[:, 0] == OWN).sum() == n and (links[:, 1] <= 7).all() and grid.max() <= t, "cells")
    return w, h, grid, own, links, cells


def _make(entry, blob, sources, picture):
    """The file of a picture entry; for an .arc what is in it, [(name, bytes)]. picture(package, file) -> Picture.
    Raises LinkError when it isn't what the pack's maker had."""
    w, h, grid, own, links, cells = _read_cells(blob)
    _need(entry["kind"] == "tmap" or w * h * TILE * 5 // 4 + 128 <= MAX_ENTRY, "a picture that is too large")
    tiles = np.zeros((len(links), CELL, CELL, 4), np.uint8)
    tiles[links[:, 0] == OWN] = own
    for s in np.unique(links[:, 0]):
        if s == OWN:
            continue
        _need(s < len(sources), "cells")
        pic = picture(sources[s]["package"], sources[s]["file"])
        which = np.nonzero(links[:, 0] == s)[0]
        _need(cells[which].max() < pic.count, "a cell outside the game's picture")
        for how in np.unique(links[which, 1]):
            some = which[links[which, 1] == how]
            for at in range(0, len(some), 4096):
                part = some[at:at + 4096]
                tiles[part] = _turned(pic.cells(cells[part]), int(how))
    data = _picture_bytes(entry["kind"], entry.get("mips", 0), w, h, grid, tiles)
    if entry["kind"] == "arc":
        if arc_sha([(entry["name"], data)]) != entry["content"]:
            raise LinkError("differs")
        return [(entry["name"], data)]
    if len(data) != entry["size"] or _sha(data) != entry["sha256"]:
        raise LinkError("differs")
    return data


class Links:
    """The links of a pack, checked (someone else's file)."""

    def __init__(self, z):
        info = z.getinfo(NAME)
        _need(info.file_size <= MAX_JSON, "size")
        try:
            d = safejson.loads(z.read(NAME).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise LinkError("damaged links") from None
        _need(isinstance(d, dict), "version")
        if d.get("version") != VERSION:
            raise LinkError(NEWER if isinstance(d.get("version"), int) and d["version"] > VERSION else "damaged links (version)")
        self.sources, self.files, names, cells, parts = [], {}, set(z.namelist()), set(), 0
        _need(isinstance(d.get("sources"), list) and len(d["sources"]) < OWN and isinstance(d.get("files"), dict), "files")
        for s in d["sources"]:
            _need(isinstance(s, dict) and type(s.get("package")) is int and (s["package"] == 0 or s["package"] in officialdlc.BY_NUMBER) and
                  _name(s.get("file")) and _hex(s.get("sha256")), "a source")
            self.sources.append({k: s[k] for k in ("package", "file", "sha256")})
        _need(len({(s["package"], s["file"].lower()) for s in self.sources}) == len(self.sources), "a source that is there twice")
        for rel, f in d["files"].items():
            _need(_name(rel) and not NEVER_RE.search(rel) and isinstance(f, dict), "a file")
            _need(type(f.get("size")) is int and 0 < f["size"] <= MAX_FILE and _hex(f.get("sha256")), rel)
            e = {"size": f["size"], "sha256": f["sha256"]}
            if "from" in f:
                _need(type(f["from"]) is int and 0 <= f["from"] < len(self.sources), rel)
                e["from"] = f["from"]
                if "skip" in f or "head" in f:
                    _need(type(f.get("skip")) is int and 0 <= f["skip"] <= MAX_FILE and isinstance(f.get("head"), str) and
                          len(f["head"]) <= MAX_HEAD * 4 // 3 + 4, rel)
                    try:
                        e.update(skip=f["skip"], head=base64.b64decode(f["head"], validate=True))
                    except ValueError:
                        raise LinkError("damaged links (%s)" % rel) from None
                    parts += 1
                    _need(PART_RE.match(rel) and parts <= MAX_PARTS and len(e["head"]) <= min(MAX_HEAD, f["size"]), rel)
                    if rel.endswith(".hit2"):   # (nothing but a .hit2's own beginning: its cells start where the head ends)
                        _need(len(e["head"]) >= HIT.size and HIT.unpack_from(e["head"])[::3] == (b"*HT*", len(e["head"])), rel)
                    else:
                        _need(not e["head"] and not e["skip"], rel)
            else:
                kind = f.get("kind")
                _need(PICTURE_RE.match(rel) and kind == {".arc": "arc", ".tmap": "tmap", ".dds": "dds"}[os.path.splitext(rel)[1]], rel)
                _need(isinstance(f.get("cells"), str) and CELLS_RE.match(f["cells"]) and f["cells"] in names and f["cells"] not in cells, rel)
                cells.add(f["cells"])
                e.update(kind=kind, cells=f["cells"])
                if kind != "tmap":
                    _need(type(f.get("mips")) is int and f["mips"] in (1, 2), rel)
                    e["mips"] = f["mips"]
                # (what it makes, from the file's own numbers: an .arc's size says how small it packs, not how large it is)
                try:
                    with z.open(f["cells"]) as c:
                        magic, version, w, h, t, _ = HEAD.unpack(c.read(HEAD.size).ljust(HEAD.size, b"\0"))
                except (zlib.error, zipfile.BadZipFile, EOFError, OSError, RuntimeError):
                    raise LinkError("damaged links (%s)" % rel) from None
                _need(magic == MAGIC, rel)
                if version > 1:
                    raise LinkError(NEWER)
                _need(t <= w * h, "%s: tiles that no cell uses" % rel)   # (work that "makes" doesn't count)
                e["makes"] = 24 + t * TILE + w * h * 4 if kind == "tmap" else 128 + w * h * TILE * (5 if e["mips"] == 2 else 4) // 4
                _need(e["makes"] <= MAX_FILE and (kind == "arc" or e["makes"] == f["size"]), rel)
                if kind == "arc":
                    _need(isinstance(f.get("name"), str) and _name(f["name"]) and _hex(f.get("content")), rel)
                    e.update(name=f["name"], content=f["content"])
            self.files[rel] = e
        low = [r.lower() for r in self.files]
        if self.makes() > MAX_MAKES:   # (here, so that nobody who only looks at a pack makes more than an install would)
            raise LinkError("too large")
        _need(len(set(low)) == len(low) and not {"package/" + r for r in low} & {n.lower() for n in names}, "a file that is there twice")

    def packages(self):
        """The numbers of the official DLC it takes something from."""
        return sorted({s["package"] for s in self.sources} - {0})

    def pairs(self):
        """[(name in the zip, SHA-256)] of the files it stands for, as modlist.pack_hash counts them."""
        return [("package/" + rel, f["sha256"]) for rel, f in self.files.items()]

    def size(self):
        """Bytes of the files as they were in the maker's package: about what an install needs on the disk."""
        return sum(f["size"] for f in self.files.values())

    def makes(self):
        """Bytes an install works through, an .arc's picture unpacked."""
        return sum(max(f["size"], f.get("makes", 0)) for f in self.files.values())

    def refusal(self, game):
        """Why its files can't be made on this PC, or "": looked at before an install changes anything."""
        gone = [dlc_name(p) for p in self.packages() if p not in game.roots]
        if gone:
            return "its art comes from your own %s DLC, which is not installed: add %s first" % (
                " and ".join(gone), "it" if len(gone) == 1 else "them")
        if 0 not in game.roots and any(s["package"] == 0 for s in self.sources):
            return "its art comes from the game's own files, which were not found"
        lost = [s["file"] for s in self.sources if not game.path(s["package"], s["file"])]
        return "its art comes from the game's file %s, which is missing here" % lost[0] if lost else ""

    def trouble(self, z, game, budget=None):
        """refusal(), and what an install would find out only half way: a file of this game that isn't the maker's and that the
        chapter's pictures don't come out of. Costs the files' hashes, and only where one differs the work of making them. budget
        ([bytes left], for somebody who looks at many packs): past it that work is left to the install, which looks again."""
        why = self.refusal(game)
        if why or all(file_sha(game.path(s["package"], s["file"])) == s["sha256"] for s in self.sources):
            return why
        if budget is not None:
            if self.makes() > budget[0]:
                return ""
            budget[0] -= self.makes()
        most = MAX_OPENS if budget is None else min(MAX_OPENS, budget[0] // OPEN)
        opened = []
        try:
            for _ in self.make(z, game, opened, most):
                pass
        except LinkError as e:
            return "" if len(opened) > most and most < MAX_OPENS else str(e)
        finally:
            if budget is not None:
                budget[0] = max(0, budget[0] - len(opened) * OPEN)
        return ""

    def make(self, z, game, opened=None, most=None):
        """Yields (file, bytes) of everything it stands for, made from the player's game; for an .arc made of tiles what is in it,
        [(name, bytes)], since an install renames and packs that itself. Raises LinkError when one can't be made or isn't what the pack's maker had.
        opened: a list that gets each of the game's layers it opens, at most `most` of them."""
        opened, most = [] if opened is None else opened, MAX_OPENS if most is None else most
        why = self.refusal(game)
        if why:
            raise LinkError(why)
        kept = {}

        def data_of(package, rel):
            try:
                with open(game.path(package, rel), "rb") as f:
                    return f.read()
            except OSError as e:
                raise LinkError("the game's file %s can't be read (%s)" % (rel, e.strerror or e)) from None

        def picture(package, rel):
            if (package, rel) not in kept:
                opened.append(rel)
                if len(opened) > most:
                    raise LinkError("too large")
                kept.clear()   # (one of the game's layers in memory at a time)
                try:
                    kept[package, rel] = picture_of(rel, data_of(package, rel))
                except (ValueError, struct.error, NotImplementedError, IndexError) as e:
                    raise LinkError("the game's file %s can't be read (%s)" % (rel, e)) from None
            return kept[package, rel]
        for rel, f in self.files.items():
            try:
                if "from" in f:
                    s = self.sources[f["from"]]
                    data = data_of(s["package"], s["file"])
                    if "skip" in f:
                        data = f["head"] + data[f["skip"]:f["skip"] + f["size"] - len(f["head"])]
                    if len(data) != f["size"] or _sha(data) != f["sha256"]:
                        raise LinkError("differs")
                else:
                    data = _make(f, z.read(f["cells"]), self.sources, picture)
            except LinkError as e:
                if str(e) != "differs":
                    raise
                raise LinkError(self._differs(game, rel)) from None
            yield rel, data

    def _differs(self, game, rel):
        for s in self.sources:
            if file_sha(game.path(s["package"], s["file"])) != s["sha256"]:
                return "your game's file %s%s is not the one this chapter was made with" % (
                    s["file"], " (%s DLC)" % dlc_name(s["package"]) if s["package"] else "")
        return "damaged links (%s comes out different)" % rel


def _name(v):
    return isinstance(v, str) and len(v) <= 200 and bool(FILE_RE.match(v)) and \
        not any(p != p.rstrip(" .") or officialdlc_odd(p) for p in v.split("/"))


def officialdlc_odd(part):
    from . import ziputil
    return ziputil.odd_part(part)


def _hex(v):
    return isinstance(v, str) and bool(SHA_RE.match(v))


def carry_all():
    """For tests: from here on this process makes packs as the tools before links did, with every file in them."""
    _CARRY.append(True)


def file_of(z, rel, game=None):
    """The bytes of a package's file as an install gets them, carried or linked (tests; reads the whole pack's links)."""
    links = read(z)
    if not links or rel not in links.files:
        return z.read("package/" + rel)
    links.files = {rel: links.files[rel]}
    data = dict(links.make(z, game or Game()))[rel]
    return write_arc(data) if isinstance(data, list) else data


def read(z):
    """The Links of an open pack, or None when it has none. Raises LinkError."""
    return Links(z) if NAME in z.namelist() else None
