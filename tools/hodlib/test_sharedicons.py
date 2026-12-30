"""hodlib/sharedicons.py: icon pages and the openhod_items.json writer/checker (work package T4).

Synthetic (always): 1,500 icons found again at their page and cell with the same pixels at page heights 4096 and 384,
duplicates share a cell, last page heights, a picture of the wrong size refused, the json round trip and its refusals.
Golden (the player's own game files, skipped when absent): the header and pixel layout against the stock
icon00_*.dds sheets.

  .venv/Scripts/python.exe -I tools/hodlib/test_sharedicons.py
"""
import io
import json
import os
import random
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import item_icons as ic  # noqa: E402
from hodlib import sharedicons as si  # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def raises(exc, fn, *words):
    try:
        fn()
    except exc as e:
        return all(w in str(e) for w in words)
    return False


def cells(n, seed=1):
    rnd = random.Random(seed)
    return [struct.pack(">256H", *(0x8000 | rnd.randrange(0x8000) for _ in range(256))) for _ in range(n)]


def heights(pages):
    return [ic.sheet_size(d)[1] for _n, d in pages]


def roundtrip(n, ph):
    cs = cells(n)
    pages, where = si.pack_pages(cs, ph)
    ok = len(where) == n and all(si.cell_at(pages[p][1], c) == cs[i] for i, (p, c) in enumerate(where))
    ok = ok and all(ic.cell_pixels(pages[p][1], c) == list(struct.unpack(">256H", cs[i]))
                    for i, (p, c) in enumerate(where[::97]) for i in [where.index((p, c))])
    return pages, where, ok


def stock_dir():
    try:
        with open(os.environ.get("HOD_PATHS_JSON") or os.path.join(ROOT, "paths.json"), encoding="utf-8") as f:
            base = json.load(f)["game_data"]
    except (OSError, ValueError, KeyError):
        return None
    d = os.path.join(base, "data", "gimmick", "icon")
    return d if os.path.isdir(d) else None


U = "11111111-2222-4333-8444-555555555555"
V = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"


def main():
    # 1,500 icons, page height 4096: one page of 2048, every icon back at its page and cell
    pages, where, ok = roundtrip(1500, 4096)
    check(ok and len(pages) == 1 and heights(pages) == [2048], "1500 icons at 4096: one page 256x2048, all found again")
    check(where == [(0, i) for i in range(1500)], "cells are taken in order of first use")
    check(all(n == "data/menu/ohicon/oh0_%s.dds" % __import__("hashlib").sha256(d).hexdigest()[:8] for n, d in pages),
          "page name is oh0_<sha8 of the file>.dds")
    # page height 384: three full pages and a last one of 384 (the 256 step is too small for 348)
    pages, where, ok = roundtrip(1500, 384)
    check(ok and heights(pages) == [384, 384, 384, 384] and where[-1] == (3, 347), "1500 icons at 384: 4 pages, all found again")
    # 5000 icons at 4096: a full page and one of 1024 (904 cells)
    pages, where, ok = roundtrip(5000, 4096)
    check(ok and heights(pages) == [4096, 1024] and where[4095] == (0, 4095) and where[4096] == (1, 0),
          "5000 icons at 4096: pages 4096 and 1024")
    pages, where, ok = roundtrip(4096, 4096)
    check(ok and heights(pages) == [4096], "4096 icons fill one page of 4096 (last cell 4095)")
    check([ic.sheet_size(d) for _n, d in pages] == [(256, 4096)], "item_icons reads the 4096 page as a sheet")
    # last page heights
    for n, h in ((1, 256), (256, 256), (257, 512), (512, 512), (513, 1024), (2049, 4096)):
        check(heights(si.pack_pages(cells(n), 4096)[0]) == [h], "%d cells -> page height %d" % (n, h))
    check(heights(si.pack_pages(cells(300), 384)[0]) == [384], "300 cells at 384 -> one page of 384")
    check(si.pack_pages([]) == ([], []), "no icons, no pages")
    # duplicates
    a, b = cells(2, 7)
    pages, where = si.pack_pages([a, b, a, a, b])
    check(where == [(0, 0), (0, 1), (0, 0), (0, 0), (0, 1)] and heights(pages) == [256], "equal drawings share a cell")
    check(si.cell_at(pages[0][1], 2) == bytes(512) and si.cell_at(pages[0][1], 255) == bytes(512), "unused cells are empty")
    p1, _ = si.pack_pages([a, b])
    p2, _ = si.pack_pages([a, b])
    p3, _ = si.pack_pages([b, a])
    check(p1 == p2 and p1[0][0] != p3[0][0], "same cells give the same page and name; another order another name")
    # wrong sizes and bad heights
    check(raises(si.SharedIconError, lambda: si.pack_pages([a, b"x" * 100]), "icon 1", "512 bytes"),
          "a cell of the wrong size is refused with its position")
    check(raises(si.SharedIconError, lambda: si.pack_pages([a], 300), "multiple of 16"), "a page height not a multiple of 16 is refused")
    check(raises(si.SharedIconError, lambda: si.cell_at(pages[0][1], 256), "outside"), "cell_at outside the page is refused")
    # PNG -> cell
    try:
        from PIL import Image
    except ImportError:
        Image = None
    if Image:
        def png(size, fill=(200, 100, 50, 255)):
            buf = io.BytesIO()
            Image.new("RGBA", size, fill).save(buf, "PNG")
            return buf.getvalue()
        c = si.png_to_cell(png((16, 16)))
        px = 0x8000 | (200 >> 3) << 10 | (100 >> 3) << 5 | (50 >> 3)
        check(c == struct.pack(">H", px) * 256, "a 16x16 PNG becomes 256 A1R5G5B5 words (big-endian)")
        check(si.png_to_cell(png((16, 16), (9, 9, 9, 0)) if False else png((16, 16), (200, 100, 50, 255))) == c, "same PNG, same cell")
        check(raises(ic.IconError, lambda: si.png_to_cell(png((32, 32))), "32x32", "16x16"), "a 32x32 PNG is refused: 'is 32x32, not 16x16'")
        check(raises(ic.IconError, lambda: si.png_to_cell(png((16, 16), (0, 0, 0, 0))), "empty"), "an empty PNG is refused")
        check(raises(ic.IconError, lambda: si.png_to_cell(b"not a png"), "PNG"), "a damaged PNG is refused")
    else:
        print("skip PNG tests (no Pillow)")
    # stock sheets (player's files)
    sd = stock_dir()
    if sd:
        for name in ("item", "sub", "armor", "weapon"):
            p = os.path.join(sd, "icon00_%s.dds" % name)
            if not os.path.isfile(p):
                continue
            stock = open(p, "rb").read()
            w, h = ic.sheet_size(stock)
            check(si.page_header(h) == stock[:128], "header of a %d px page equals stock icon00_%s.dds" % (h, name))
            cs = [si.cell_at(stock, n) for n in range(h)]
            check(si.build_page(cs, h) == stock, "page built from the stock cells equals icon00_%s.dds byte for byte" % name)
    else:
        print("skip stock sheet checks (no game files found)")
    # json
    doc = si.items_json(
        ["data/menu/ohicon/oh0_3f2a91c0.dds"],
        [{"uuid": U, "icon": {"page": 0, "cell": 37}, "weapon_art": {"files": ["wp/p_1a2b3c4d.opd"]}},
         {"uuid": V, "icon": {"like": U}, "weapon_art": {"like": U}}, {"uuid": "00000000-0000-4000-8000-000000000000"}],
        [{"stage": "stage00_03", "hard": True, "style": 4, "x": 1234, "y": 560, "add": [{"uuid": U, "chance": 300}],
          "remove": [V]}],
        [{"enemy": U, "record": "zombie", "add": [{"uuid": V, "chance": 250}]}])
    check(len(doc["items"]) == 2, "an item with neither icon nor art is left out")
    text = si.dumps(doc)
    check(si.read_items_json(text) == doc and si.read_items_json(text.encode()) == doc and text.endswith("\n"),
          "json round trip (text, bytes)")
    check(list(doc) == ["version", "icon_pages", "items", "chests", "drops"], "keys in section 4 order")
    empty = si.items_json([])
    check(si.read_items_json(si.dumps(empty)) == empty, "empty file round trip")

    def bad(mutate, *words):
        d = json.loads(si.dumps(doc))
        mutate(d)
        return raises(si.ItemsJsonError, lambda: si.read_items_json(d), *words)
    check(bad(lambda d: d.update(version=2), "version"), "version 2 refused")
    check(bad(lambda d: d.update(extra=1), "unknown key", "extra"), "unknown key refused")
    check(bad(lambda d: d["items"][0].update(uuid="nope"), "items[0].uuid"), "bad uuid names its entry")
    check(bad(lambda d: d["items"][0]["icon"].update(page=1), "items[0].icon.page"), "icon page past the list refused")
    check(bad(lambda d: d["items"][0]["icon"].update(cell=4096), "items[0].icon.cell"), "icon cell past the page refused")
    check(bad(lambda d: d["items"][0]["weapon_art"].update(files=["../x.opd"]), "weapon_art.files[0]"), "art path with .. refused")
    check(bad(lambda d: d["items"][0]["weapon_art"].update(files=["a.opd"] * 5), "1 to 4"), "5 art files refused")
    check(bad(lambda d: d["chests"][0]["add"][0].update(chance=10001), "chests[0].add[0].chance"), "chance over 10,000 refused")
    check(bad(lambda d: d["drops"][0].update(record=""), "drops[0].record"), "empty record name refused")
    check(bad(lambda d: d["icon_pages"].__setitem__(0, "oh0.dds"), "icon_pages[0]"), "bad page name refused")
    check(bad(lambda d: d["items"].append(dict(d["items"][0])), "twice"), "item listed twice refused")
    check(raises(si.ItemsJsonError, lambda: si.read_items_json("{not json"), "not JSON"), "bad json text refused")
    check(raises(si.ItemsJsonError, lambda: si.items_json([], [{"uuid": U, "icon": {"page": 0, "cell": 0}}]),
                 "items[0].icon.page"), "writer refuses an icon without pages")
    check(si.items_json(["data/menu/ohicon/oh0_3f2a91c0.dds"], [{"uuid": U, "icon": {"page": 0, "cell": 300}}],
                        page_height=384)["items"][0]["icon"]["cell"] == 300, "cell 300 is fine for pages of 384")
    # pack output feeds the writer
    pg, wh = si.pack_pages(cells(3))
    d2 = si.items_json([n for n, _d in pg], [{"uuid": U, "icon": {"page": wh[1][0], "cell": wh[1][1]}}])
    check(si.read_items_json(si.dumps(d2)) == d2, "pack_pages names feed items_json")
    print("\n%s" % ("ALL OK" if not FAILS else "%d FAILED" % len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
