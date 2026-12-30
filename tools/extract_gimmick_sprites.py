"""Gimmick sprites for the editor: each gimmick type drawn with the game's own art instead of a badge.

  python tools/extract_gimmick_sprites.py [--review DIR]

Writes library/sprites/gimmicks/: one <name>.json + <name>.png per picture (the enemy sprite layout: a strip of
frames, its size and the origin to put on the gimmick's x/y) and index.json:

  { name: { "file": "name.json",                      the default picture
            "word": k, "variants": { "v": "name@v.json" } } }   parameter word k picks a look (chest style, ...)
  or "words": [j, k], "max": [mj, null], "variants": { "vj,vk": ... }   two words pick it (candle: mount, style); a
  value above its max counts as 0, and a key missing from the variants is tried with the last value 0

Pictures come from data/gimmick (sprite sets: p_*.opd + f_*.csr + c_*.col, or plain DDS textures) and, for
magnetHook, the common sprite set; the hidden and breakable walls' pictures of a DLC picture pack come from that
installed official DLC's own data/gimmick (ewall/bwall<pack>_<picture>.dds). Folder ↔ gimmick pairs and anchors were matched against the game: chests,
pendulums, gears, moving floors, the lift, mirrors and candles in Chapter 1.
"""
import argparse
import glob
import hashlib
import json
import os
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hodlib import dds, enemyclone, library  # noqa: E402
from hodlib.sprites import Sprite  # noqa: E402

DATA = os.path.join(library.GAME_DATA, "data")
OUT = os.path.join(library.ROOT, "library", "sprites", "gimmicks")


def O(path, anim=None, frame=None, frames=None, stack=None, pieces=None, largest=False, pal=0, origin=None):
    """A picture from a sprite set (path below data/gimmick, or '/opd/...' below data/).
    anim: first frame of that animation; frame/frames: frame indices drawn on one pivot; stack: [(anim, dy)] pieces
    hung one under the other ('end' = from the previous piece's bottom); pieces: [{frame, dy ('above' = on top of
    the previous piece)}]; largest: the biggest frame; pal: palette row offset; origin: 'pivot' (default) or an
    anchor name."""
    return {"kind": "opd", "path": path, "anim": anim, "frame": frame, "frames": frames, "stack": stack, "pieces": pieces,
            "largest": largest, "pal": pal, "origin": origin}


def D(path, anchor="bottom", crop=None, root=None):
    """A DDS texture (path below data/gimmick, or below root/gimmick: a DLC's data folder); anchor: where the gimmick's
    x/y sits on it."""
    return {"kind": "dds", "path": path, "anchor": anchor, "crop": crop, "root": root}


def wall_looks(prefix):
    """eraseWall / attackBreakWall pictures by (picture pack, picture): word 0 is the pack (0 = the base game, N = DLC
    package N), word 1 the picture, read as gimmick/<prefix>/<prefix><pack>_<picture>.dds: the base game's and those of
    each installed official DLC (only DLC that is installed is drawn; the editor shows no picture for the others)."""
    looks = {}
    roots = [(0, DATA)] + [(library.package_number(f), os.path.join(f, "data")) for f in library.official_folders()]
    for pack, root in roots:
        for p in sorted(glob.glob(os.path.join(glob.escape(os.path.join(root, "gimmick", prefix)), "%s%02d_*.dds" % (prefix, pack)))):
            tail = os.path.basename(p)[len(prefix) + 3:-4]
            if tail.isdigit():
                looks["%d,%d" % (pack, int(tail))] = D("%s/%s" % (prefix, os.path.basename(p)), "topleft", root=None if pack == 0 else root)
    return looks


def V(word, looks, default=0):
    return {"word": word, "looks": looks, "default": default}


# Candle styles, read from the game's own table in the player's default.xex (the candle's set-up, 82381100, reads it at 0x821D73F0 with
# title update 2; the update doesn't change it): one row of 8 bytes per style, grouped by mount (0 free, 1 ceiling, 2 floor); word 1
# counts within its mount's rows (past the end = row 0 of the mount; a mount of 3 or more = free). Row: (mount, sprite set destNN or
# -1 = the common set, idle animation (negative = still frame -a-1), broken frame, draw flags (2 = mirrored), glows, glow size, break
# sound), the signed ones i8.
CANDLE_ROW, CANDLE_ROWS, CANDLE_AT = ">BbbbBBBB", 51, 0x1D6F40
CANDLE_SUM = "185cc8df700f4d12f46d7bf8231a91b45229cf7d880acb5c8c335acb99dc6c90"   # (of the table's 408 bytes: it is the one we know)
COMMON_CANDLE = O("/opd/common/p_com00.opd", anim=34)


def candle_styles(image):
    """The rows of the candles' table in a flat image of the game's program, [] when it isn't there."""
    size = CANDLE_ROWS * struct.calcsize(CANDLE_ROW)
    if hashlib.sha256(image[CANDLE_AT:CANDLE_AT + size]).hexdigest() != CANDLE_SUM:
        return []
    return list(struct.iter_unpack(CANDLE_ROW, image[CANDLE_AT:CANDLE_AT + size]))


def candle_looks(game_data=None):
    """{"mount,style": picture} for every row of the table; only the common candle without the game's program."""
    try:
        rows = candle_styles(enemyclone.unpack(os.path.join(game_data or library.GAME_DATA, "default.xex")))
    except (OSError, enemyclone.CloneError) as e:
        print("the candles' looks can't be read (%s)" % e)
        rows = []
    looks, count = {}, {}
    for mount, dest, anim, _broken, flags, glows, glow_size, _sound in rows:
        style = count.get(mount, 0); count[mount] = style + 1
        path = "/opd/common/p_com00.opd" if dest < 0 else "candle/dest%02d/p_dest%02d.opd" % (dest, dest)
        pic = O(path, anim=anim) if anim >= 0 else O(path, frame=-anim - 1)
        pic["mirror"] = bool(flags & 2)
        pic["glow"] = (glows, glow_size)   # (the game puts a glow on the centre of each of the frame's first boxes)
        looks["%d,%d" % (mount, style)] = pic
    return looks or {"0,0": COMMON_CANDLE}


CHEST = "coffer/p_coffer00.opd"
SPEC = {
    # chests: style 0 is the plain wooden chest; styles 1-5 the trimmed chest in palette rows 0-4 (style 1 green,
    # 3 light blue, 5 purple, as in Chapter 1)
    "treasureBox": V(0, {0: O(CHEST, anim=0), 1: O(CHEST, anim=4), 2: O(CHEST, anim=4, pal=1), 3: O(CHEST, anim=4, pal=2),
                         4: O(CHEST, anim=4, pal=3), 5: O(CHEST, anim=4, pal=4), 6: O(CHEST, anim=0)}),
    "bell": O("bell/p_bell00.opd", frame=0),
    # pendulum: word 0 picks the arm (furiko_0-4) and the ball at its end (table 821D5F9C: looks 0-3 the small ball
    # tama_s, look 4 the big one tama_l)
    "furiko": V(0, {k: O("furiko/p_furiko.opd", stack=[(2 + k, 0), (0, "end")]) for k in range(4)} |
                {4: O("furiko/p_furiko.opd", stack=[(6, 0), (1, "end")])}),
    # gear0: word 0 picks the file and picture (table 821D6920): 0-3 gear0, 4-7 gear1, 8-9 gear2, 10 the large gear
    "gear0": V(0, {k: O("gear0/p_gear0.opd", anim=k) for k in range(4)} | {4 + k: O("gear0/p_gear1.opd", anim=k) for k in range(4)} |
                  {8 + k: O("gear0/p_gear2.opd", anim=k) for k in range(2)} | {10: O("gear0/p_lgear0.opd", anim=0)},
               default=1),   # (11 or more keeps the game's default, 1)
    # gearobj: word 0 picks the picture (table 821D6958): 0-3 from gear00, 4-25 from gear01
    "gearobj": V(0, {k: O("gearobj/p_gear00.opd", anim=k) for k in range(4)} | {4 + k: O("gearobj/p_gear01.opd", anim=k) for k in range(22)}),
    # breakable cells: word 0 is the cell type, frames 0-5 of the cell set (each block of the grid is one cell)
    "cellController": V(0, {k: O("cell0/p_hd_cell0.opd", frame=k) for k in range(6)}),
    "candle.glow": D("candle/candle_light.dds", "center"),
    # moving floors: word 0 is the look (0 gold tile ... 5 orange bar), as the inspector lists them
    "moveFloor": V(0, {k: O("movef00/p_movef00.opd", anim=k) for k in range(6)}),
    "moveFloor2": V(0, {k: O("movef00/p_movef00.opd", anim=k) for k in range(6)}),
    "rotateNeedle": O("rotatd/p_rotatd.opd", anim=0),
    # one blade per spoke type (the editor draws each spoke turned around the hub)
    "rotateNeedle.spoke": V(2, {k: O("rotatd/p_rotatd.opd", anim=k) for k in range(4)}),
    "balance": O("libra/p_hd_libra0.opd", anim=0),
    "balance.pan": O("libra/p_hd_libra0.opd", anim=1),
    # lever: word 0 = 1 draws the lever with its handle (frame 1), 0 the stub without it (frame 7); frame 0 is the base
    "switch": V(0, {0: O("switch/p_hd_sw00.opd", frames=[0, 7]), 1: O("switch/p_hd_sw00.opd", frames=[0, 1])}, default=1),
    "footSwitch": O("switch/p_hd_sw00.opd", frame=5),
    "attackSwitch": O("switch/p_hd_sw00.opd", frames=[0, 1]),
    "searchSwitch": O("search00/p_hd_search00.opd", anim=2),
    # the gold stand ("menu stand", a half and its mirror) with the menu book above it; frames 1-16 ("kira") are only
    # its shine, a mask over placeholder palette rows
    "menuSwitch": O("menu00/p_hd_menu00.opd", pieces=[{"frame": 0}, {"frame": 17, "dy": "above"}]),
    "elevator": O("elev0/p_hd_elev0.opd", anim=0),
    "drawBridge": O("bridge/p_bridge.opd", largest=True),
    "sluice": O("sluice/p_hd_sluice0.opd", anim=5),
    "sluiceWater": O("sluice/p_hd_sluice0.opd", anim=7),
    # crumbling floors: word 0 is the model (0 rock A, 1 rock C, 2 rock B)
    "footBreakFloor": V(0, {0: O("bbrock/p_hd_bbrock00.opd", anim=0), 1: O("bbrock/p_hd_bbrock02.opd", anim=0),
                            2: O("bbrock/p_hd_bbrock01.opd", anim=0)}),
    # iron maiden: word 0 = 1 adds the stand (anim 0) under it; the trap and other kinds have none (draw 82394E18)
    "ironMaiden": V(0, {0: O("ironma/p_ironma.opd", stack=[(1, 0), (2, 0)]), 1: O("ironma/p_ironma.opd", stack=[(1, 0), (0, 0), (2, 0)]),
                        2: O("ironma/p_ironma.opd", stack=[(1, 0), (2, 0)])}),
    "PushBox": O("box00/p_box00.opd", frame=0),
    "firePillar": O("fire00/p_hd_fire00.opd", anim=0),
    "fafniFloor": O("gyuka0/p_hd_gyuka.opd", frame=0),
    "turnFloor": O("yuka0/p_yuka0.opd", anim=0),
    "magnetHook": O("/opd/common/p_com00.opd", anim=0x2F),
    # candles: the mount (word 0) and the style (word 1) pick a row of the game's style table
    "candle": {"words": [0, 1], "max": [2, None], "looks": candle_looks, "default": "0,0"},   # (read when the pictures are made)
    "warpMirror": D("wmirror00/wmirror00_00.dds", "bottom"),
    "warpFrame": D("wpicture00/wpicture00_01.dds", "center"),
    # shutters: word 0 is the type; the texture holds the three heights side by side
    "shutterV": V(0, {0: D("shutter/shutter0.dds", "top", (0, 0, 16, 192)), 1: D("shutter/shutter0.dds", "top", (16, 0, 16, 112)),
                      2: D("shutter/shutter0.dds", "top", (32, 0, 16, 96)), 3: D("shutter/shutter0.dds", "top", (48, 0, 16, 192))}),
    "shutterH": D("shutter/shutter1.dds", "topleft", (0, 0, 432, 40)),
    "bossDoor": D("shutter/shutter_boss.dds", "bottom"),
    # hidden and breakable walls: word 0 is the picture pack (0 = base game, N = DLC N), word 1 the picture
    "eraseWall": {"words": [0, 1], "max": [None, None], "looks": wall_looks("ewall"), "default": "0,0"},
    "attackBreakWall": {"words": [0, 1], "max": [None, None], "looks": wall_looks("bwall"), "default": "0,0"},
    "cloud": D("cloud/cloud00.dds", "center"),
    "clockHand": D("clockhand00/clockhand00.dds", "bottom", (0, 0, 32, 128)),
    "piano": D("piano/pianokey.dds", "bottom"),
    "guillotine": D("gilotine/gilotin00_01.dds", "top"),
    "SearchLight": D("search00/hd_search00_00.dds", "top", (0, 0, 96, 320)),
    "ceilingGuillotine": D("needleCeil/houtyo00/houtyo00_01.dds", "top"),
    "ceilingEgypt": D("needleCeil/tenjo/tenjyo00_01.dds", "top"),
    "ceilingPocky": O("needleCeil/toge/p_toge.opd", largest=True),
}


def opd_path(rel):
    return os.path.join(DATA, rel.lstrip("/")) if rel.startswith("/") else os.path.join(DATA, "gimmick", rel)


def anchor_origin(w, h, anchor):
    return {"bottom": [w // 2, h], "top": [w // 2, 0], "center": [w // 2, h // 2], "topleft": [0, 0]}[anchor]


def render_opd(spec):
    sp = Sprite(opd_path(spec["path"]))
    if spec["pal"]:
        for f in sp.opd.frames:
            for pt in f.parts:
                pt.pal += spec["pal"]
    first = lambda a: sp.opd.anims[a].keys[0][0]   # noqa: E731
    if spec["pieces"]:
        pieces = []
        for p in spec["pieces"]:
            f = p["frame"] if "frame" in p else first(p["anim"])
            y = 0
            if p.get("dy") == "above" and pieces:
                prev, b = sp.opd.frames[pieces[-1][0]].bbox(), sp.opd.frames[f].bbox()
                y = pieces[-1][1] + prev[1] - b[3] - 2
            elif isinstance(p.get("dy"), int):
                y = p["dy"]
            pieces.append((f, y))
    elif spec["stack"]:
        pieces, y = [], 0
        for a, dy in spec["stack"]:
            fr = first(a)
            if dy == "end" and pieces:
                prev = sp.opd.frames[pieces[-1][0]].bbox()
                y = pieces[-1][1] + prev[3]
            elif dy != "end":
                y = dy
            pieces.append((fr, y))
    elif spec["frames"] is not None:
        pieces = [(f, 0) for f in spec["frames"]]
    elif spec["frame"] is not None:
        pieces = [(spec["frame"], 0)]
    elif spec["anim"] is not None:
        pieces = [(first(spec["anim"]), 0)]
    else:   # the biggest frame
        def area(i):
            b = sp.opd.frames[i].bbox()
            return (b[2] - b[0]) * (b[3] - b[1]) if b else 0
        pieces = [(max(range(len(sp.opd.frames)), key=area), 0)]
    boxes = [(sp.opd.frames[f].bbox(), y) for f, y in pieces]
    boxes = [(b, y) for b, y in boxes if b]
    if not boxes:
        raise ValueError("empty frame")
    x0 = min(b[0] for b, _ in boxes); y0 = min(b[1] + y for b, y in boxes)
    x1 = max(b[2] for b, _ in boxes); y1 = max(b[3] + y for b, y in boxes)
    img = np.zeros((y1 - y0, x1 - x0, 4), np.uint8)
    for f, y in pieces:
        layer, _ = sp.render(f, (x0, y0 - y, x1, y1 - y))
        m = layer[..., 3] > 0
        img[m] = layer[m]
    origin = [-x0, -y0] if not spec["origin"] else anchor_origin(x1 - x0, y1 - y0, spec["origin"])
    return img, origin, "%s %s" % (os.path.basename(spec["path"]), [f for f, _ in pieces])


def render_dds(spec):
    im = dds.decode(open(os.path.join(spec.get("root") or DATA, "gimmick", spec["path"]), "rb").read())
    im = (im if isinstance(im, Image.Image) else Image.fromarray(im)).convert("RGBA")
    if spec["crop"]:
        x, y, w, h = spec["crop"]
        im = im.crop((x, y, x + w, y + h))
    return np.asarray(im), anchor_origin(im.width, im.height, spec["anchor"]), os.path.basename(spec["path"])


def glow_spots(spec, origin, count):
    """Where a candle's glows go, in picture pixels: the centres of the first `count` boxes of the frame drawn."""
    sp = Sprite(opd_path(spec["path"]))
    f = spec["frame"] if spec["frame"] is not None else sp.opd.anims[spec["anim"]].keys[0][0]
    fr = sp.opd.frames[f]
    if not fr.hitboxes:   # (the common candle has no boxes: its glow sits on the picture's middle)
        b = fr.bbox()
        return [[int(origin[0] + (b[0] + b[2]) / 2), int(origin[1] + (b[1] + b[3]) / 2)]] if b else []
    return [[int(origin[0] + x + bw / 2 - fr.ox), int(origin[1] + y + bh / 2 - fr.oy)] for x, y, bw, bh in fr.hitboxes[:count]]


def build(spec):
    img, origin, desc = (render_opd if spec["kind"] == "opd" else render_dds)(spec)
    h, w = img.shape[:2]
    glows = glow_spots(spec, origin, spec["glow"][0]) if spec.get("glow") and spec["glow"][0] and spec["kind"] == "opd" else []
    if spec.get("mirror"):   # drawn flipped left/right about its x
        img, origin = np.ascontiguousarray(img[:, ::-1]), [w - origin[0], origin[1]]
        glows = [[w - x, y] for x, y in glows]
        desc += " mirrored"
    out = {"img": img, "frames": 1, "w": w, "h": h, "origin": [int(origin[0]), int(origin[1])], "durations": [0],
           "source": spec["path"], "anim": desc}
    if glows:   # (candles: each glow's centre in the picture and its half-size in pixels)
        out["glows"], out["glow_r"] = glows, spec["glow"][1]
    return out


def save(name, r):
    Image.fromarray(r["img"]).save(os.path.join(OUT, name + ".png"))
    meta = {k: v for k, v in r.items() if k != "img"}
    meta["image"] = name + ".png"
    meta["v"] = hashlib.sha1(r["img"].tobytes()).hexdigest()[:10]   # the editor adds it to the picture's URL
    json.dump(meta, open(os.path.join(OUT, name + ".json"), "w"), indent=1)
    return name + ".json"


def review(results, path):
    cells = list(results.items())
    cw, ch, cols = 150, 150, 10
    sheet = Image.new("RGBA", (cw * cols, ch * ((len(cells) + cols - 1) // cols)), (70, 70, 90, 255))
    d = ImageDraw.Draw(sheet)
    for k, (n, r) in enumerate(cells):
        x, y = (k % cols) * cw, (k // cols) * ch
        im = Image.fromarray(r["img"])
        s = min(1.0, (cw - 10) / max(1, im.width), (ch - 24) / max(1, im.height))
        im2 = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.NEAREST)
        sheet.alpha_composite(im2, (x + 5, y + 16))
        ox, oy = x + 5 + int(r["origin"][0] * s), y + 16 + int(r["origin"][1] * s)
        d.line([(ox - 4, oy), (ox + 4, oy)], fill=(255, 0, 0, 255)); d.line([(ox, oy - 4), (ox, oy + 4)], fill=(255, 0, 0, 255))
        d.text((x + 2, y + 2), n[:24], fill=(255, 255, 0, 255))
    sheet.save(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--review")
    args = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    index, results, missing = {}, {}, []
    for name, spec in SPEC.items():
        if "looks" in spec:
            entry = {"word": spec["word"], "variants": {}} if "word" in spec else {"words": spec["words"], "max": spec["max"], "variants": {}}
            for v, look in (spec["looks"]() if callable(spec["looks"]) else spec["looks"]).items():
                try:
                    r = build(look)
                except Exception as e:  # noqa: BLE001 - report and carry on
                    missing.append(("%s@%s" % (name, v), "%s: %s" % (type(e).__name__, e)))
                    continue
                entry["variants"][str(v)] = save("%s@%s" % (name, v), r)
                results["%s@%s" % (name, v)] = r
            if not entry["variants"]:
                continue
            entry["file"] = entry["variants"].get(str(spec["default"])) or next(iter(entry["variants"].values()))
            index[name] = entry
        else:
            try:
                r = build(spec)
            except Exception as e:  # noqa: BLE001
                missing.append((name, "%s: %s" % (type(e).__name__, e)))
                continue
            index[name] = {"file": save(name, r)}
            results[name] = r
    json.dump(index, open(os.path.join(OUT, "index.json"), "w"), indent=1)
    keep = {"index.json"} | {n + ext for n in results for ext in (".json", ".png")}
    for f in os.listdir(OUT):   # pictures of an earlier version (e.g. candle looks numbered the old way)
        if f not in keep and f.endswith((".json", ".png")):
            os.remove(os.path.join(OUT, f))
    for n, why in missing:
        print("MISSING", n, "-", why)
    print("%d gimmick types with pictures (%d pictures)" % (len(index), len(results)))
    if args.review:
        os.makedirs(args.review, exist_ok=True)
        items = list(results.items())
        for i in range(0, len(items), 60):
            review(dict(items[i:i + 60]), os.path.join(args.review, "gimmicks_%d.png" % (i // 60)))


if __name__ == "__main__":
    main()
