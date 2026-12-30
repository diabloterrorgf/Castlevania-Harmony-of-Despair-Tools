"""Layer tile maps for OpenHoD (tilemap.py; T-recomp-fork-layer-tilemap): the .tmap against compose_layer, pages and
their edges, the budget rule on the 12 measured sizes, and the chapter package check. Run: py -3 -I tools/hodlib/test_tilemap.py"""
import os
import sys
import tempfile

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import build_package, tilemap, toolcaps  # noqa: E402

FAILS = []


def ok(what, cond):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def main():
    rng = np.random.default_rng(7)
    atlas = rng.integers(0, 256, (64, 1024, 4), np.uint8)
    with tempfile.TemporaryDirectory() as tmp:
        png = os.path.join(tmp, "tiles.png")
        Image.fromarray(atlas, "RGBA").save(png)
        w, h = 130, 70   # (3 x 2 pages... 2080 x 1120 px: pages 3 x 2)
        cells = np.zeros(w * h, np.uint32)
        cells[rng.integers(0, w * h, 3000)] = (1 << 24) | rng.integers(0, 4 * 64, 3000).astype(np.uint32)
        saved = build_package.tilesets_mod.atlas_path
        build_package.tilesets_mod.atlas_path = lambda key, bg: png
        try:
            layer = build_package.compose_layer(cells, ["custom:t"], w, h, None)
            tile = tilemap.tile_source(["custom:t"], build_package.tilesets_mod.atlas_path, Image.open)
            data = tilemap.build_tmap(cells, w, h, tile)
        finally:
            build_package.tilesets_mod.atlas_path = saved
    ok("the .tmap renders as compose_layer", (tilemap.render(data) == layer).all())
    rw, rh, tiles, rc = tilemap.read_tmap(data)
    ok("its size and tiles (each once)", (rw, rh) == (w, h) and len(tiles) == len(set(int(v) for v in cells if v)))
    ok("pages", tilemap.pages(w, h) == (3, 2))
    p = tilemap.compose_page(data, 1, 1, layer)
    ok("a page's own pixels", (p[8:8 + 112, 8:8 + 1008] == layer[1008:1120, 1008:2016]).all())
    ok("its gutter from the neighbours", (p[0:8, 0:8] == layer[1000:1008, 1000:1008]).all())
    ok("past the level the edge repeats", (p[8 + 111 + 1] == layer[1119, 1000:2024]).all())
    p0 = tilemap.compose_page(data, 0, 0, layer)
    ok("above and left of the level: clamped", (p0[0, 8:] == layer[0, 0:1016]).all() and (p0[8:, 0] == layer[0:1016, 0]).all())
    # the budget: the 12 sizes measured in game (LEVEL_EDITOR_FORK_SOURCE.md §2c)
    loads = [(280, 158), (400, 250), (300, 300), (512, 256), (256, 512), (320, 320)]
    crashes = [(460, 260), (352, 352), (448, 292), (512, 300), (512, 384), (512, 512)]
    ok("within budget: the sizes that load", not any(tilemap.over_budget(a, b) for a, b in loads))
    ok("over budget: the sizes that crash", all(tilemap.over_budget(a, b) for a, b in crashes))
    # what the game's graphics take: 8192 px a side, 512 cells (B-editor-long-level-garbled). One cell more, wide or tall: the layers from
    # their tiles however small the level is, its own far picture in the screen's size
    for a, b in ((512, 12), (16, 512), (513, 12), (16, 513), (640, 48), (640, 80), (80, 640), (1024, 128), (2048, 64), (64, 2048)):
        far, over = build_package.far_size(a, b), max(a, b) > 512
        ok("%d x %d cells: %s" % (a, b, "tiles" if over else "one picture a layer"), tilemap.over_budget(a, b) == over and
           max(far) <= 8192 and far == ((1920, 1080) if over else (a * 16, b * 16)))
    ok("a package with a tile map", tilemap.in_package(["data/arc/stage21_00_bg.tmap", "data/stage/x.dat"]))
    ok("a package without", not tilemap.in_package(["data/arc/stage21_00_bg.arc"]))
    ok("the placeholder is a 16 x 16 DDS", tilemap.placeholder_dds()[:4] == b"DDS ")
    bad = bytearray(data)
    bad[4] = 2
    try:
        tilemap.read_tmap(bytes(bad))
        ok("another version refused", False)
    except ValueError:
        ok("another version refused", True)
    build_smoke()
    # more different tiles than the fork reads (kMaxTiles): refused before any tile is drawn, exactly the limit is taken
    most, drawn = tilemap.MAX_TILES, []
    tilemap.MAX_TILES = 3
    try:
        tile1 = lambda v: drawn.append(v) or np.full((16, 16, 4), v, np.uint8)  # noqa: E731
        ok("the most tiles a map holds", len(tilemap.read_tmap(tilemap.build_tmap([0, 1, 2, 3, 3, 1], 3, 2, tile1))[2]) == 3)
        del drawn[:]
        try:
            tilemap.build_tmap([0, 1, 2, 3, 4, 1], 3, 2, tile1)
            ok("one tile more is refused", False)
        except ValueError as e:
            ok("one tile more is refused", "at most 3 different tiles; this one has 4" in str(e) and not drawn)
    finally:
        tilemap.MAX_TILES = most
    print("tilemap: %s" % ("%d failed" % len(FAILS) if FAILS else "all passed"))
    return 1 if FAILS else 0


def long_levels(p, far, scratch, W, H):
    """Levels of 512 and 513 cells, wide and tall, built with a far picture of their own: every picture of the package is one the game's
    graphics take (8192 px a side). And a chapter made before that rule: its install says so."""
    import base64
    import struct
    from hodlib import chapterpack, version
    from hodlib.arc import read_arc

    def make(w, h, where):
        q = dict(p, width=w, height=h, far_image=far, far_fit="cover", hard=None, normal=dict(
            p["normal"], enemies=[], spawners=[], gimmicks=[], players=[[65 + 32 * i, 160] for i in range(4)]))
        for key, dt in (("fg", "<u4"), ("bg", "<u4"), ("hit", "<u2")):
            a, b = np.zeros((h, w), dt), np.frombuffer(base64.b64decode(p[key]), dt).reshape(H, W)[:h, :w]
            a[:b.shape[0], :b.shape[1]] = b
            q[key] = base64.b64encode(a.tobytes()).decode()
        r = build_package.build(q, install=False, out_dir=os.path.join(scratch, where))
        arc = os.path.join(r["path"], "data", "arc")
        pics = [read_arc(open(os.path.join(arc, n), "rb").read())[0][1] for n in sorted(os.listdir(arc)) if n.endswith(".arc")]
        pics.append(open(os.path.join(r["path"], "data", "stage", "stage31_97_far.dds"), "rb").read())
        return r, [struct.unpack_from("<2I", b, 12)[::-1] for b in pics], tilemap.in_package(["data/arc/" + n for n in os.listdir(arc)])
    for w, h in ((512, 16), (16, 512), (513, 16), (16, 513)):
        r, sizes, tiles = make(w, h, "long%dx%d" % (w, h))
        ok("%d x %d cells built: every picture at most 8192 px a side, %s" % (w, h, "layers from tiles" if max(w, h) > 512 else "layers as pictures"),
           max(max(s) for s in sizes) <= 8192 and tiles == (max(w, h) > 512))
    rule = tilemap.over_budget
    said = {}
    for made in ("before", "now"):
        tilemap.over_budget = rule if made == "now" else lambda w, h: False   # (as builders before 2026-12-26 did for such a level)
        try:
            r, sizes, tiles = make(513, 16, "made_" + made)
        finally:
            tilemap.over_budget = rule
        pack = os.path.join(scratch, made + ".hodchapter")
        chapterpack.export_package(r["path"], os.path.join(r["path"], r["content_id"] + ".header"), pack, {
            "title": "zz", "titles": {}, "author": "", "preferred_chapter": 0, "package": 31, "stage": "stage31_97", "map": "map31_97", "music": [],
            "editor_id": "zztilemap", "uuid": p["uuid"], "music_packs": [], "needs_hodmods": r["needs_hodmods"], "made_with": version.made_with(version.EDITOR, level_format=8)})
        said[made] = chapterpack.install(pack, os.path.join(scratch, "content_" + made), os.path.join(scratch, "headers"), 40, 40).get("notes") or []
    ok("a chapter with a layer over 8192 px: its install says that it was made with an older Level Editor", said["before"] == [chapterpack.OLD_LONG_NOTE])
    ok("... one made now: nothing to say", said["now"] == [])


def build_smoke():
    """A 352 x 352 cell level (it crashes the stock game): refused for a stock game, tile maps for OpenHoD."""
    import base64
    import json
    import shutil
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    src = os.path.join(root, "projects", "suite_ch1.json")
    if not os.path.exists(src):
        print("skip the build check (no projects/suite_ch1.json)")
        return
    p = json.load(open(src, encoding="utf-8"))
    p.update(package=31, chapter=31, stage="stage31_97", name="zz_tilemap_test", id="zztilemap")
    w0, h0 = int(p["width"]), int(p["height"])
    W = H = 352

    def grow(key, dt):
        a = np.frombuffer(base64.b64decode(p[key]), dt).reshape(h0, w0)
        b = np.zeros((H, W), dt)
        b[:h0, :w0] = a
        p[key] = base64.b64encode(b.tobytes()).decode()
    for key, dt in (("fg", "<u4"), ("bg", "<u4"), ("hit", "<u2")):
        grow(key, dt)
    p["width"], p["height"] = W, H
    scratch = tempfile.mkdtemp(prefix="tilemap_")
    saved = tilemap.openhod_target
    try:
        tilemap.openhod_target = lambda: False
        try:
            build_package.build(dict(p), install=False, out_dir=os.path.join(scratch, "a"))
            ok("a stock game refuses a 352 x 352 level", False)
        except ValueError as e:
            ok("a stock game refuses a 352 x 352 level, naming OpenHoD", "OpenHoD" in str(e))
        tilemap.openhod_target = lambda: True
        r = build_package.build(dict(p), install=False, out_dir=os.path.join(scratch, "b"))
        arc = os.path.join(r["path"], "data", "arc")
        names = sorted(os.listdir(arc))
        ok("OpenHoD: both layers as tile maps beside their arcs", names == [
            "stage31_97_bg.arc", "stage31_97_bg.tmap", "stage31_97_fg.arc", "stage31_97_fg.tmap"])
        for layer in ("bg", "fg"):
            data = open(os.path.join(arc, "stage31_97_%s.tmap" % layer), "rb").read()
            tw, th, _, _ = tilemap.read_tmap(data)
            ok("the %s map is the level's size" % layer, (tw, th) == (W, H))
            ok("the %s arc is a small placeholder" % layer, os.path.getsize(os.path.join(arc, "stage31_97_%s.arc" % layer)) < 8192)
        # past 512 cells: only a marked test level, only on OpenHoD
        big = dict(p, width=4095, height=4095)
        feats, has, is_fork = [], toolcaps.has_feature, toolcaps.is_fork   # (the stamp's: a level over 512 cells needs "wide-placements" too)
        toolcaps.has_feature = lambda name, exe=None: name in feats
        for what, q, openhod, word in (
                ("marked, an OpenHoD without wide placements", dict(big, test_size=True), True, "newer OpenHoD"),
                ("unmarked", big, True, "4,194,304"), ("marked, stock game", dict(big, test_size=True), False, "16..512"),
                ("marked, 4096 cells", dict(big, test_size=True, width=4096), True, "16..4095"),
                ("unmarked, 4096 cells a side", dict(big, width=4096, height=16), True, "16..4095"),
                ("unmarked, one cell column past 2048 x 2048", dict(big, width=2049, height=2048), True, "4,194,304"),
                ("unmarked, an OpenHoD without wide placements", dict(big, width=513, height=16), True, "newer OpenHoD"),
                ("unmarked, stock game", dict(big, width=513, height=16), False, "16..512")):
            tilemap.openhod_target = lambda v=openhod: v
            toolcaps.is_fork = lambda exe, v=openhod: v
            feats[:] = [] if "without" in what else ["wide-placements"]
            try:
                build_package.build(q, install=False, out_dir=os.path.join(scratch, "c"))
                ok("over 512 cells refused: " + what, False)
            except ValueError as e:
                ok("over 512 cells refused: " + what, word in str(e))
        # over 512 cells a side with a far picture of its own: the size of the screen, not of the level
        from PIL import Image
        from hodlib import dds, library
        name = "zz_test_far_wide.png"
        asset = os.path.join(library.ROOT, "projects", "assets", name)
        os.makedirs(os.path.dirname(asset), exist_ok=True)
        Image.new("RGB", (64, 36), (200, 40, 40)).save(asset)
        try:
            tilemap.openhod_target, toolcaps.is_fork = (lambda: True), (lambda exe: True)
            feats[:] = ["wide-placements"]
            q = dict(p, width=600, height=H, far_image=name, far_fit="cover")
            for key, dt in (("fg", "<u4"), ("bg", "<u4"), ("hit", "<u2")):
                a = np.zeros((H, 600), dt)
                a[:, :W] = np.frombuffer(base64.b64decode(p[key]), dt).reshape(H, W)
                q[key] = base64.b64encode(a.tobytes()).decode()
            r = build_package.build(q, install=False, out_dir=os.path.join(scratch, "d"))
            with open(os.path.join(r["path"], "data", "stage", "stage31_97_far.dds"), "rb") as f:
                pic = np.array(dds.decode(f.read()))
            ok("600 cells wide, an own far picture: 1920 x 1080", pic.shape[:2] == (1080, 1920) and pic[540, 960, 0] > 180)
            long_levels(p, name, scratch, W, H)
        finally:
            os.remove(asset)
        toolcaps.has_feature, toolcaps.is_fork = has, is_fork
    finally:
        tilemap.openhod_target = saved
        shutil.rmtree(scratch, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
