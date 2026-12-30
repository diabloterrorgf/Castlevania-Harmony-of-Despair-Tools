"""Icon pages and the writer of `openhod_items.json` for the shared package of format 2 mods (work package T4 of
MODS_100_INSTALL_PLAN.md, sections 2.2, 4 and 4.2). Pure functions: no loader state, nothing installed.

Icon pages. A cell is a 16x16 drawing as 512 bytes, A1R5G5B5 big-endian words, row by row (what item_icons.cell_pixels
reads). A page is a DDS 256 px wide in the stock sheet's own layout (128-byte header; cells 16 a row, row by row; a
cell's number is row * 16 + column), so a page of height H holds H cells. Pages are PAGE_HEIGHT high at most (4096 =
4,096 cells; if kit C-fork-tall-icon-pages fails, set it to 384 and there are more pages: nothing else changes). Cells go
in order of first use; equal drawings share one cell. A full page is PAGE_HEIGHT high; the last one takes the first of
256, 512, 1024 ... (and PAGE_HEIGHT itself) that holds its cells. Page k is `data/menu/ohicon/oh<k>_<sha8>.dds`
(sha8 = the first 8 hex digits of the sha256 of its bytes).

openhod_items.json (section 4): `items_json(...)` makes the dict from plain inputs, `dumps` the text, `read_items_json`
reads text or a dict back with the same strict shape the fork reads and raises ItemsJsonError naming the entry. The
writer and the checker share one validator, so what the writer makes always reads back."""
import hashlib
import json
import re
import struct
import uuid as _uuid

from . import item_icons as ic

PAGE_WIDTH = 256
PAGE_HEIGHT = 4096          # (cells = pixels high, 16 a row; a multiple of 16)
MIN_PAGE_HEIGHT = 256
CELL_BYTES = ic.CELL * ic.CELL * 2   # 512
HEADER = ic.HEADER
PAGE_DIR = "data/menu/ohicon/"
PAGE_NAME_RE = re.compile(r"data/menu/ohicon/oh(\d+)_([0-9a-f]{8})\.dds\Z")
MAX_WEAPON_FILES = 4
CHANCE_MAX = 10000          # (1/10,000)
VERSION = 1


class SharedIconError(ic.IconError):
    """A drawing, a cell or a page height that can't be packed."""


class ItemsJsonError(ValueError):
    """openhod_items.json input or text that the fork would not take."""


# ---------------------------------------------------------------- cells and pages

def png_to_cell(png):
    """The 512-byte cell of a 16x16 PNG (item_icons.png_icon: half or more opaque is drawn). SharedIconError (an
    item_icons.IconError) with the reason for another size, an empty drawing or a file Pillow can't read."""
    return pixels_to_cell(ic.icon_pixels(ic.png_icon(png)))


def pixels_to_cell(px):
    """The 512-byte cell of 256 A1R5G5B5 words (item_icons.icon_pixels form)."""
    if len(px) != ic.CELL * ic.CELL or any(not isinstance(p, int) or not 0 <= p <= 0xFFFF for p in px):
        raise SharedIconError("an icon is 256 pixels of 16 bits (%d given)" % len(px))
    return struct.pack(">256H", *px)


def _check_cell(cell, what="icon"):
    if not isinstance(cell, (bytes, bytearray)) or len(cell) != CELL_BYTES:
        raise SharedIconError("%s: a cell is %d bytes (16x16 pixels of 16 bits), not %s" % (
            what, CELL_BYTES, ("%d bytes" % len(cell)) if isinstance(cell, (bytes, bytearray)) else type(cell).__name__))
    return bytes(cell)


def page_header(height):
    """The 128-byte DDS header of a page, byte for byte as the stock icon00_*.dds (flags 0x81007, linear size =
    width * height * 2, A1R5G5B5 masks, caps 0x1000, and the stock's 0xDC in the first reserved word)."""
    if not isinstance(height, int) or height < ic.CELL or height % ic.CELL:
        raise SharedIconError("a page height is a multiple of %d, not %r" % (ic.CELL, height))
    hdr = bytearray(HEADER)
    hdr[0:4] = b"DDS "
    struct.pack_into("<7I", hdr, 4, 124, 0x81007, height, PAGE_WIDTH, PAGE_WIDTH * height * 2, 0, 0)
    struct.pack_into("<I", hdr, 32, 0xDC)
    struct.pack_into("<8I", hdr, 76, 32, 0x41, 0, 16, 0x7C00, 0x03E0, 0x001F, 0x8000)
    struct.pack_into("<I", hdr, 108, 0x1000)
    return bytes(hdr)


def build_page(cells, height):
    """One page of `height` px: `cells` (512-byte each, kept as given, no sharing) at cell 0, 1, ...; the rest empty
    (transparent). SharedIconError when they don't fit."""
    cols = PAGE_WIDTH // ic.CELL
    if len(cells) > height // ic.CELL * cols:
        raise SharedIconError("%d cells do not fit a page of %d px (%d cells)" % (len(cells), height, height))
    body = bytearray(PAGE_WIDTH * height * 2)
    for n, c in enumerate(cells):
        c = _check_cell(c)
        x0, y0 = n % cols * ic.CELL, n // cols * ic.CELL
        for y in range(ic.CELL):
            at = ((y0 + y) * PAGE_WIDTH + x0) * 2
            body[at:at + ic.CELL * 2] = c[y * ic.CELL * 2:(y + 1) * ic.CELL * 2]
    return page_header(height) + bytes(body)


def cell_at(page, cell):
    """The 512 bytes of cell number `cell` of a page (a stock sheet too). IconError outside the sheet or not a sheet."""
    cols = PAGE_WIDTH // ic.CELL
    width, height = ic.sheet_size(page)
    if not 0 <= cell < height // ic.CELL * cols:
        raise SharedIconError("cell %d is outside the page (%d cells)" % (cell, height))
    x0, y0 = cell % cols * ic.CELL, cell // cols * ic.CELL
    return b"".join(page[HEADER + ((y0 + y) * width + x0) * 2:HEADER + ((y0 + y) * width + x0 + ic.CELL) * 2]
                    for y in range(ic.CELL))


def _last_height(n, page_height):
    h = MIN_PAGE_HEIGHT
    while h < page_height and h < n:   # (a page of H px holds H cells)
        h *= 2
    return min(h, page_height)


def pack_pages(cells, page_height=None):
    """(pages, where): `cells` is a list of 512-byte cells (one per icon, in item order); `pages` is [(name, bytes)],
    name = "data/menu/ohicon/oh<k>_<sha8>.dds"; `where[i]` = (page, cell) of cells[i]. Equal cells share one place;
    new drawings take the next cell in order of first use. `page_height` (default PAGE_HEIGHT) is the most a page holds.
    Empty input gives no pages. SharedIconError for a cell of the wrong size (message names its position)."""
    ph = PAGE_HEIGHT if page_height is None else page_height
    if not isinstance(ph, int) or ph < MIN_PAGE_HEIGHT or ph % ic.CELL:
        raise SharedIconError("a page height is a multiple of %d from %d, not %r" % (ic.CELL, MIN_PAGE_HEIGHT, ph))
    seen, order, where = {}, [], []
    for i, c in enumerate(cells):
        c = _check_cell(c, "icon %d" % i)
        if c not in seen:
            seen[c] = len(order)
            order.append(c)
        where.append(seen[c])
    pages = []
    for k, start in enumerate(range(0, len(order), ph)):
        chunk = order[start:start + ph]
        data = build_page(chunk, _last_height(len(chunk), ph))
        pages.append(("%soh%d_%s.dds" % (PAGE_DIR, k, hashlib.sha256(data).hexdigest()[:8]), data))
    return pages, [(n // ph, n % ph) for n in where]


# ---------------------------------------------------------------- openhod_items.json

def _fail(where, why):
    raise ItemsJsonError("%s: %s" % (where, why))


def _uuid_ok(v, where):
    try:
        ok = isinstance(v, str) and str(_uuid.UUID(v)) == v
    except ValueError:
        ok = False
    if not ok:
        _fail(where, "not a lower-case uuid with hyphens (%r)" % (v,))
    return v


def _int(v, where, lo, hi):
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        _fail(where, "must be a whole number from %d to %d (%r)" % (lo, hi, v))
    return v


def _keys(d, where, required, optional=()):
    if not isinstance(d, dict):
        _fail(where, "must be an object")
    extra = sorted(set(d) - set(required) - set(optional))
    if extra:
        _fail(where, "unknown key %s" % ", ".join(extra))
    for k in required:
        if k not in d:
            _fail(where, "missing %s" % k)


def _art_file(v, where):
    if (not isinstance(v, str) or not v.endswith(".opd") or v.startswith("/") or "\\" in v or ":" in v or
            any(p in ("", ".", "..") for p in v.split("/"))):
        _fail(where, "a weapon art file is a relative path with / under data/opd/weapon/, ending .opd (%r)" % (v,))
    return v


def _adds(lst, where):
    if not isinstance(lst, list) or not lst:
        _fail(where, "must be a list with at least one entry")
    out = []
    for i, a in enumerate(lst):
        w = "%s[%d]" % (where, i)
        _keys(a, w, ("uuid", "chance"))
        out.append({"uuid": _uuid_ok(a["uuid"], w + ".uuid"), "chance": _int(a["chance"], w + ".chance", 1, CHANCE_MAX)})
    return out


def _items_doc(doc, page_height):
    _keys(doc, "openhod_items.json", ("version", "icon_pages", "items", "chests", "drops"))
    if doc["version"] != VERSION or isinstance(doc["version"], bool):
        _fail("version", "must be %d (%r)" % (VERSION, doc["version"]))
    pages = doc["icon_pages"]
    if not isinstance(pages, list):
        _fail("icon_pages", "must be a list")
    for k, p in enumerate(pages):
        m = PAGE_NAME_RE.match(p) if isinstance(p, str) else None
        if not m or int(m.group(1)) != k or m.group(1) != str(k):
            _fail("icon_pages[%d]" % k, "must be %soh%d_<8 hex>.dds (%r)" % (PAGE_DIR, k, p))
    out = {"version": VERSION, "icon_pages": list(pages), "items": [], "chests": [], "drops": []}
    if not isinstance(doc["items"], list):
        _fail("items", "must be a list")
    seen = set()
    for i, it in enumerate(doc["items"]):
        w = "items[%d]" % i
        _keys(it, w, ("uuid",), ("icon", "weapon_art"))
        if _uuid_ok(it["uuid"], w + ".uuid") in seen:
            _fail(w, "the item uuid is listed twice")
        seen.add(it["uuid"])
        e = {"uuid": it["uuid"]}
        if "icon" in it:
            ico = it["icon"]
            if isinstance(ico, dict) and "like" in ico:
                _keys(ico, w + ".icon", ("like",))
                e["icon"] = {"like": _uuid_ok(ico["like"], w + ".icon.like")}
            else:
                _keys(ico, w + ".icon", ("page", "cell"))
                pg = _int(ico["page"], w + ".icon.page", 0, max(len(pages) - 1, 0))
                if not pages:
                    _fail(w + ".icon.page", "there are no icon_pages")
                e["icon"] = {"page": pg, "cell": _int(ico["cell"], w + ".icon.cell", 0, page_height - 1)}
        if "weapon_art" in it:
            art = it["weapon_art"]
            if isinstance(art, dict) and "like" in art:
                _keys(art, w + ".weapon_art", ("like",))
                e["weapon_art"] = {"like": _uuid_ok(art["like"], w + ".weapon_art.like")}
            else:
                _keys(art, w + ".weapon_art", ("files",))
                fl = art["files"]
                if not isinstance(fl, list) or not 1 <= len(fl) <= MAX_WEAPON_FILES:
                    _fail(w + ".weapon_art.files", "must be a list of 1 to %d files" % MAX_WEAPON_FILES)
                e["weapon_art"] = {"files": [_art_file(f, "%s.weapon_art.files[%d]" % (w, n)) for n, f in enumerate(fl)]}
        if len(e) == 1:
            _fail(w, "has neither icon nor weapon_art")
        out["items"].append(e)
    if not isinstance(doc["chests"], list):
        _fail("chests", "must be a list")
    for i, c in enumerate(doc["chests"]):
        w = "chests[%d]" % i
        _keys(c, w, ("stage", "hard", "style", "x", "y"), ("add", "remove"))
        if not isinstance(c["stage"], str) or not c["stage"]:
            _fail(w + ".stage", "must be a stage name")
        if not isinstance(c["hard"], bool):
            _fail(w + ".hard", "must be true or false")
        e = {"stage": c["stage"], "hard": c["hard"], "style": _int(c["style"], w + ".style", 0, 255),
             "x": _int(c["x"], w + ".x", 0, 0xFFFF), "y": _int(c["y"], w + ".y", 0, 0xFFFF)}
        if "add" in c:
            e["add"] = _adds(c["add"], w + ".add")
        if "remove" in c:
            rm = c["remove"]
            if not isinstance(rm, list) or not rm:
                _fail(w + ".remove", "must be a list with at least one uuid")
            e["remove"] = [_uuid_ok(u, "%s.remove[%d]" % (w, n)) for n, u in enumerate(rm)]
        if "add" not in e and "remove" not in e:
            _fail(w, "has neither add nor remove")
        out["chests"].append(e)
    if not isinstance(doc["drops"], list):
        _fail("drops", "must be a list")
    for i, d in enumerate(doc["drops"]):
        w = "drops[%d]" % i
        _keys(d, w, ("enemy", "record", "add"))
        if not isinstance(d["record"], str) or not d["record"]:
            _fail(w + ".record", "must be a record name")
        out["drops"].append({"enemy": _uuid_ok(d["enemy"], w + ".enemy"), "record": d["record"],
                             "add": _adds(d["add"], w + ".add")})
    return out


def items_json(icon_pages, items=(), chests=(), drops=(), page_height=None):
    """The `openhod_items.json` dict (validated). icon_pages: the page names from pack_pages, in order. items: dicts
    {uuid, icon: {page, cell} or {like: uuid}, weapon_art: {files: [...]} or {like: uuid}}; an item with neither is
    left out. chests: {stage, hard, style, x, y, add: [{uuid, chance}], remove: [uuid]}. drops: {enemy, record,
    add: [{uuid, chance}]}. ItemsJsonError names the entry that is wrong."""
    ph = PAGE_HEIGHT if page_height is None else page_height
    kept = [it for it in items if isinstance(it, dict) and ("icon" in it or "weapon_art" in it)]
    return _items_doc({"version": VERSION, "icon_pages": list(icon_pages), "items": kept, "chests": list(chests),
                       "drops": list(drops)}, ph)


def dumps(doc):
    """The file's text: compact, keys in the section 4 order, ASCII, one trailing newline."""
    return json.dumps(doc, separators=(",", ":"), ensure_ascii=True) + "\n"


def read_items_json(text, page_height=None):
    """Read `openhod_items.json` back (bytes, text or an already loaded dict) as the fork does, but strict: any bad
    entry, unknown key or other version raises ItemsJsonError (the fork logs and drops it, or turns all off). Returns the
    normalised dict."""
    if isinstance(text, (bytes, bytearray)):
        text = bytes(text).decode("utf-8")
    try:
        doc = json.loads(text) if isinstance(text, str) else text
    except ValueError as e:
        raise ItemsJsonError("not JSON (%s)" % e) from None
    return _items_doc(doc, PAGE_HEIGHT if page_height is None else page_height)
