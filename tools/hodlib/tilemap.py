"""Stage layers as tile maps, for OpenHoD (T-recomp-fork-layer-tilemap; docs/research/LEVEL_EDITOR_FORK_SOURCE.md §2c).

The stock game draws a stage's fg and bg from one A8R8G8B8 texture each, the size of the whole level, and a level past
the console's texture budget crashes while it loads (build_package's size check). OpenHoD can draw a layer from its
tiles instead: the level is built with <stage>_bg.tmap / _fg.tmap in data/arc beside tiny placeholder arcs, and the
fork composes 1024 x 1024 pages around the camera from the tiles (the fork's src/hod/tilemap.h).

.tmap (little-endian): "OHTM", u32 version 1, u32 width and height in cells, u32 tile count T, u32 0, then T tiles of
16 x 16 RGBA (the layer's own tiles, each once, in first-use order), then width x height u32 cells, rows top to bottom:
0 empty, else 1 + the tile's index. The pixels are exactly compose_layer's (build_package.py), tile for tile.

A page (col, row) holds the level pixels from (col * 1008 - 8, row * 1008 - 8), 1024 a side: 63 cells of its own and
an 8 px gutter; outside the level the edge pixel repeats. compose_page is the reference the fork's composer is tested
against (make_vectors writes the fork test's vectors).
"""
import struct

import numpy as np

CELL = 16
PAGE_CELLS = 63
PAGE_PX = PAGE_CELLS * CELL      # 1008
GUTTER = 8
PAGE_TEX = PAGE_PX + 2 * GUTTER  # 1024
VERSION = 1
MAGIC = b"OHTM"
MAX_CELLS = 4095
MAX_TILES = 1 << 18             # (the fork's kMaxTiles: src/hod/tilemap.h)
MAX_PICTURE = 8192              # px a side: the game's graphics keep a picture's width and height in 13 bits each
FEATURE = "layer-tilemap"        # (the fork's feature id: openhod.json / the mod host's kFeatures)


def too_long(w, h):
    """Whether a picture of w x h px is longer on a side than the game's graphics take. They take such a side modulo 8192:
    layers 10240 px wide were read as 2048, the walls strips all over the sky (B-editor-long-level-garbled)."""
    return max(w, h) > MAX_PICTURE


def dds_too_long(data):
    """Whether a DDS file's picture is too long for the game."""
    return data[:4] == b"DDS " and len(data) >= 20 and too_long(*struct.unpack_from("<2I", data, 12))


def over_budget(w, h):
    """Whether a w x h cell level's layers can't be one picture each: too long (a side over 512 cells), or past the stock
    texture budget (build_package's measured rule: each side rounded up to 1024 px, at most 8192 x 4096 in all)."""
    pad = lambda cells: -(-cells * CELL // 1024) * 1024  # noqa: E731
    return too_long(w * CELL, h * CELL) or pad(w) * pad(h) > 8192 * 4096


def openhod_target():
    """Whether the game this tool works on (toolcaps.tool_exe) is OpenHoD: only it draws a level's layers from tile maps,
    so only it takes a level over the stock texture budget."""
    from . import toolcaps
    return toolcaps.is_openhod()


def in_package(names):
    """Whether a package's file names (package-relative, / separated) hold a layer tile map."""
    return any(n.startswith("data/arc/") and n.endswith(".tmap") for n in names)


def tile_source(tilesets, atlas_path, open_image):
    """A function cell value -> the tile's 16 x 16 RGBA, with compose_layer's lookup (the bg atlas for a stock
    tileset's bg tiles, the same error for a tile outside its tileset)."""
    atlases = {}

    def tile(v):
        ts, t = (v >> 24) - 1, v & 0xFFFFFF
        key = tilesets[ts]
        bg = bool(t & 0x800000) and not key.startswith("custom:")
        t &= 0x7FFFFF
        if (key, bg) not in atlases:
            atlases[key, bg] = np.asarray(open_image(atlas_path(key, bg)).convert("RGBA"))
        a = atlases[key, bg]
        r, c = divmod(t, 64)
        if (r + 1) * CELL > a.shape[0]:
            raise ValueError("tile %d is outside tileset %s (was it re-imported smaller?)" % (t, key))
        return a[r * CELL:(r + 1) * CELL, c * CELL:(c + 1) * CELL]
    return tile


def build_tmap(cells, w, h, tile):
    """A layer's .tmap bytes from its cells (n = w * h values in the project's encoding) and tile(v) -> 16x16 RGBA."""
    if not (0 < w <= MAX_CELLS and 0 < h <= MAX_CELLS):
        raise ValueError("a tile map is at most %d cells a side" % MAX_CELLS)
    cells = np.asarray(cells, np.uint32).reshape(-1)
    if cells.size != w * h:
        raise ValueError("cells don't match the level size")
    different = int(np.count_nonzero(np.unique(cells)))
    if different > MAX_TILES:   # (the fork's reader refuses the file: the stage would show see-through layers)
        raise ValueError("a layer of the level holds at most %d different tiles; this one has %d: use fewer, or smaller, "
                         "imported pictures" % (MAX_TILES, different))
    index, tiles = {}, []
    out = np.zeros(w * h, "<u4")
    for i in np.nonzero(cells)[0]:
        v = int(cells[i])
        if v not in index:
            index[v] = len(tiles)
            tiles.append(np.ascontiguousarray(tile(v), np.uint8))
        out[i] = index[v] + 1
    blob = b"".join(t.tobytes() for t in tiles)
    return MAGIC + struct.pack("<5I", VERSION, w, h, len(tiles), 0) + blob + out.tobytes()


def read_tmap(data):
    """(w, h, tiles as (T, 16, 16, 4) uint8, cells as a (h, w) uint32 array) from .tmap bytes."""
    if data[:4] != MAGIC:
        raise ValueError("not a tile map")
    ver, w, h, t, _ = struct.unpack_from("<5I", data, 4)
    if ver != VERSION:
        raise ValueError("tile map version %d" % ver)
    if len(data) != 24 + t * CELL * CELL * 4 + w * h * 4:
        raise ValueError("tile map length")
    tiles = np.frombuffer(data, np.uint8, t * CELL * CELL * 4, 24).reshape(t, CELL, CELL, 4)
    cells = np.frombuffer(data, "<u4", w * h, 24 + t * CELL * CELL * 4).reshape(h, w)
    return w, h, tiles, cells


def strip_cells(data, mask):
    """.tmap bytes with the cells where mask (h x w bool) is true emptied and the tiles only they used dropped (a chapter
    export leaves ROM art out, romtiles.py). Other cells keep their tiles, in their order."""
    w, h, tiles, cells = read_tmap(data)
    cells = cells.copy()
    cells[np.asarray(mask, bool).reshape(h, w)] = 0
    used = np.zeros(len(tiles) + 1, bool)
    used[cells.reshape(-1)] = True
    used[0] = False
    remap = np.zeros(len(tiles) + 1, "<u4")
    remap[used] = np.arange(1, int(used.sum()) + 1)
    blob = np.ascontiguousarray(tiles[used[1:]], np.uint8).tobytes()
    return MAGIC + struct.pack("<5I", VERSION, w, h, int(used.sum()), 0) + blob + remap[cells].astype("<u4").tobytes()


def set_cells(data, put):
    """.tmap bytes with cells set to given tiles: put is {flat cell index (y * w + x): 16 x 16 RGBA}. A tile already in
    the list (by its pixels) is reused, else appended once, so setting the same cells again changes nothing. Raises
    ValueError past the fork's tile limit."""
    w, h, tiles, cells = read_tmap(data)
    cells = cells.copy().reshape(-1)
    have = {}
    for i, t in enumerate(tiles):
        have.setdefault(t.tobytes(), i)
    new = []
    for idx in sorted(put):
        raw = np.ascontiguousarray(put[idx], np.uint8).tobytes()
        if raw not in have:
            have[raw] = len(tiles) + len(new)
            new.append(raw)
        cells[idx] = have[raw] + 1
    if len(tiles) + len(new) > MAX_TILES:
        raise ValueError("a tile map holds at most %d different tiles (this layer would need %d)" % (
            MAX_TILES, len(tiles) + len(new)))
    blob = np.ascontiguousarray(tiles, np.uint8).tobytes() + b"".join(new)
    return MAGIC + struct.pack("<5I", VERSION, w, h, len(tiles) + len(new), 0) + blob + cells.astype("<u4").tobytes()


def render(data):
    """The whole layer as compose_layer makes it, from .tmap bytes (tests)."""
    w, h, tiles, cells = read_tmap(data)
    out = np.zeros((h * CELL, w * CELL, 4), np.uint8)
    for y, x in zip(*np.nonzero(cells)):
        out[y * CELL:(y + 1) * CELL, x * CELL:(x + 1) * CELL] = tiles[cells[y, x] - 1]
    return out


def compose_page(data, col, row, layer=None):
    """Page (col, row): 1024 x 1024 RGBA (layer: render(data) when the caller has it)."""
    img = render(data) if layer is None else layer
    hh, ww = img.shape[:2]
    ys = np.clip(np.arange(PAGE_TEX) + row * PAGE_PX - GUTTER, 0, hh - 1)
    xs = np.clip(np.arange(PAGE_TEX) + col * PAGE_PX - GUTTER, 0, ww - 1)
    return img[ys][:, xs]


def pages(w, h):
    """(columns, rows) of pages a w x h cell level has."""
    return -(-w * CELL // PAGE_PX), -(-h * CELL // PAGE_PX)


def placeholder_dds():
    """The placeholder arcs' picture: 16 x 16, see-through (the fork never draws it)."""
    from . import dds
    return dds.encode_argb(np.zeros((CELL, CELL, 4), np.uint8), mips=2)


def fnv64(b):
    h = 1469598103934665603
    for x in b:
        h = ((h ^ x) * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    return h


def make_vectors(path):
    """Writes the fork test's vectors (src/hod/tests/tilemap_vectors.inc): a 70 x 66 cell layer of three tiles made
    with compose_layer's tile lookup, its .tmap bytes, and each page DDS's FNV-1a 64 as dds.encode_argb makes it from
    compose_layer's picture cropped (and edge-clamped) to the page."""
    from . import dds
    from PIL import Image
    rng = np.random.default_rng(1213)
    atlas = rng.integers(0, 256, (CELL * 2, 1024, 4), np.uint8)
    atlas[:, :, 3] = np.where(atlas[:, :, 3] > 128, 255, atlas[:, :, 3])
    w, h = 70, 66
    cells = np.zeros(w * h, np.uint32)
    pick = rng.integers(0, 4, w * h)
    tiles = (0, 1 << 24 | 0, 1 << 24 | 5, 1 << 24 | 64 + 7)
    for i, p in enumerate(pick):
        cells[i] = tiles[p]
    import os
    import tempfile
    from . import build_package
    with tempfile.TemporaryDirectory() as tmp:
        png = os.path.join(tmp, "tiles.png")
        Image.fromarray(atlas, "RGBA").save(png)
        tile = tile_source(["custom:vec"], lambda key, bg: png, Image.open)
        data = build_tmap(cells, w, h, tile)
        # (compose_layer's own picture, from the same atlas file)
        saved = build_package.tilesets_mod.atlas_path
        build_package.tilesets_mod.atlas_path = lambda key, bg: png
        try:
            layer = build_package.compose_layer(cells, ["custom:vec"], w, h, None)
        finally:
            build_package.tilesets_mod.atlas_path = saved
    assert (render(data) == layer).all()
    assert build_package.CELL == CELL
    cols, rows = pages(w, h)
    lines = ["// Generated by HoD Tools hodlib/tilemap.py make_vectors: do not edit. A 70 x 66 cell layer's .tmap and",
             "// the FNV-1a 64 of each page's DDS, [row][column].",
             "static const unsigned char kVecTmap[] = {"]
    for i in range(0, len(data), 24):
        lines.append("  " + ",".join(str(b) for b in data[i:i + 24]) + ",")
    lines.append("};")
    lines.append("static const unsigned long long kVecPages[%d][%d] = {" % (rows, cols))
    for r in range(rows):
        hs = [fnv64(dds.encode_argb(compose_page(data, c, r, layer), mips=2)) for c in range(cols)]
        lines.append("  {" + ", ".join("0x%016xull" % v for v in hs) + "},")
    lines.append("};")
    with open(path, "w", encoding="ascii", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    return path


if __name__ == "__main__":
    import sys
    print(make_vectors(sys.argv[1]))
