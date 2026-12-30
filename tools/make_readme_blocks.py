"""docs/images/readme/new-blocks.png: the collision blocks OpenHoD adds, drawn as the Level Editor draws them (shapes.js
drawShapeCell: SHAPE_KINDS' colours, the blocking face of a one-way block as a bar). Nothing of the game's art is used.
  .venv/Scripts/python.exe -I tools/make_readme_blocks.py"""
import json
import os
import zipfile

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "images", "readme", "new-blocks.png")
KIND = {"solid": "#e05a40", "hazard": "#40e040", "oneway-wall-right": "#ff9a3c", "oneway-wall-left": "#ff9a3c",
        "oneway-ceiling": "#c070ff", "oneway-floor": "#20c8b0", "player-only": "#ff4fd8"}
FACE = {"oneway-wall-right": (0, 0, 3, 16), "oneway-wall-left": (13, 0, 16, 16), "oneway-ceiling": (0, 13, 16, 16),
        "oneway-floor": (0, 0, 16, 3)}
SHOW = [[("half-left", "Half,\nleft"), ("half-right", "Half,\nright"), ("quarter-top-left", "Quarter,\ntop left"),
         ("quarter-top-right", "Quarter,\ntop right"), ("quarter-bottom-left", "Quarter,\nbottom left"),
         ("quarter-bottom-right", "Quarter,\nbottom right")],
        [("oneway-wall-right", "Stops\ngoing right"), ("oneway-wall-left", "Stops\ngoing left"),
         ("oneway-ceiling", "One-way\nceiling"), ("oneway-floor", "One-way\nfloor"),
         ("water-hazard", "Water\nthat hurts"), ("water-hazard-bottom", "Spikes\nunder water"),
         ("player-only-45", "Player-only\nstairs")]]
Z, STEP, PAD, ROW = 5, 112, 16, 138   # (pixels for one of the game's, a block's place, the edge, a row)
BG, GRID, TEXT, WATER = "#1b1d23", "#4a4f5c", "#e8e8ec", "#5ec8ff"


def cell(img, s, x, y):
    size = 16 * Z
    c = Image.new("RGB", (size, size), WATER if s.get("water") else "#2a2d36")
    d = ImageDraw.Draw(c)
    col = KIND[s["kind"]]

    def rect(a, b, e, f, fill):
        d.rectangle((a * Z, b * Z, e * Z - 1, f * Z - 1), fill=fill)
    if s["kind"] == "player-only":   # (45 degrees, rising to the right; nothing solid under them)
        d.line([(0, size - 1), (size - 1, 0)], fill="#ff8a20", width=Z)
        rect(0, 0, 4, 4, col)
    for r in s.get("rects") or []:
        if s["kind"] in FACE:
            rect(*r, "#" + "".join("%02x" % int(int(col[i:i + 2], 16) * .3 + v * .7) for i, v in ((1, 42), (3, 45), (5, 54))))
            rect(*FACE[s["kind"]], col)
        else:
            rect(*r, col)
            if s["kind"] == "hazard":
                for k in range(-16, 16, 4):   # (hatched, inside the block's own part)
                    for t in range(size):
                        px, py = k * Z + t, size - 1 - t
                        if r[0] * Z <= px < r[2] * Z and r[1] * Z <= py < r[3] * Z:
                            d.point([(px, py), (px + 1, py)], fill="#1a6fd0")
    d.rectangle((0, 0, size - 1, size - 1), outline=GRID)
    img.paste(c, (x, y))


def main():
    with zipfile.ZipFile(os.path.join(ROOT, "tools", "modloader", "mods", "collision-shapes.hodmod")) as z:
        shapes = {s["id"]: s for s in json.loads(z.read("hodmod.json"))["levels"]["collision_shapes"]}
    font = ImageFont.load_default(14)
    img = Image.new("RGB", (PAD * 2 + STEP * max(map(len, SHOW)) - (STEP - 16 * Z), PAD * 2 + ROW * len(SHOW) - 12), BG)
    d = ImageDraw.Draw(img)
    for j, row in enumerate(SHOW):
        for i, (sid, name) in enumerate(row):
            x, y = PAD + i * STEP, PAD + j * ROW
            cell(img, shapes[sid], x, y)
            d.multiline_text((x + 8 * Z, y + 16 * Z + 6), name, fill=TEXT, font=font, anchor="ma", align="center")
    img.save(OUT, optimize=True)
    print(OUT, img.size)


if __name__ == "__main__":
    main()
