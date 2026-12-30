"""Exploding Barrels Example: things to pick up, throw and break (docs/research/OPENHOD_GRAB_OBJECTS.md), made without a script.

Writes "examples/levels/Exploding Barrels Example.json" and its pictures in examples/levels/assets (see example_level_kit.py). One hall of
120 x 68 cells, walked from left to right: a plain table, a barrel for the first enemy, three barrels in a row that go off one after
another, the second enemy, the boss chest. The barrel and its explosion are what a new object of the Enemy Maker starts with
(tools/hodlib/things_art.py); the table is drawn here. OpenHoD only, no DLC.
Run:  python examples/build_exploding_barrels_example.py"""
import os
import sys

import example_level_kit as kit

sys.path.insert(0, os.path.join(kit.ROOT, "tools"))
from hodlib import gamesounds, scriptenemies, things, things_art   # noqa: E402

FLOOR, ROOF = 62, 44
TABLE, BROKEN, STEPS = (44, 26), (72, 48), 5            # (pixels: the table, a picture of its breaking, how many of those)
WOOD = ((62, 34, 20), (112, 66, 34), (150, 94, 50), (182, 124, 72))
LINE = (32, 16, 10)

lv = kit.Level("Exploding Barrels Example", "Exploding Barrels\nExample", "c4a7e0d2-3b19-4f6e-8d57-91b2f0c6a835", 120, 68, bgm="BGM_1_2")
lv.open(6, ROOF, 114, FLOOR)
lv.fill((66, 125, 77, 148), (6, ROOF, 114, FLOOR))      # stained glass: 11 columns are one bay
lv.ledge(58, FLOOR - 4, 6)                              # somewhere to stand above the three barrels
lv.dress(kit.PINK)
for x in (10, 40, 82, 98):
    lv.candle(x, FLOOR)
lv.start(9 * 16, FLOOR)


# ---- its things: our own pictures, no script
def board(img, cx, cy, half, thick, turn, c):
    """A piece of wood, 2 * half long, turned by `turn` (radians)."""
    import math
    from PIL import ImageDraw
    ax, ay, bx, by = math.cos(turn) * half, math.sin(turn) * half, -math.sin(turn) * thick / 2, math.cos(turn) * thick / 2
    ImageDraw.Draw(img).polygon([(round(cx + s * ax + t * bx), round(cy + s * ay + t * by)) for s, t in ((-1, -1), (1, -1), (1, 1), (-1, 1))],
                                fill=c + (255,), outline=LINE + (255,))


def table():
    from PIL import Image, ImageDraw
    w, h = TABLE
    img = Image.new("RGBA", TABLE, (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for x in (5, w - 10):                               # the legs, and the bar between them
        d.rectangle((x, 6, x + 4, h - 1), fill=WOOD[1] + (255,), outline=LINE + (255,))
        d.line((x + 1, 7, x + 1, h - 2), fill=WOOD[2] + (255,))
    d.rectangle((9, 16, w - 10, 18), fill=WOOD[0] + (255,), outline=LINE + (255,))
    d.rectangle((0, 0, w - 1, 6), fill=WOOD[2] + (255,), outline=LINE + (255,))
    d.line((1, 1, w - 2, 1), fill=WOOD[3] + (255,))
    for x in (12, 27):
        d.line((x, 4, x + 7, 4), fill=WOOD[1] + (255,))
    return img


def broken(k):
    """Picture k of its breaking: the top in two halves and the legs fly apart, turn and get smaller."""
    from PIL import Image
    img = Image.new("RGBA", BROKEN, (0, 0, 0, 0))
    t = (k + 1) / STEPS
    cx, foot, size = BROKEN[0] / 2, BROKEN[1], 1 - 0.6 * max(0, t - 0.5) * 2
    for side in (-1, 1):
        board(img, cx + side * (11 + 13 * t), foot - 23 - 14 * t + 26 * t * t, 10 * size, 6 * size, side * 1.9 * t, WOOD[2])
        board(img, cx + side * (15 + 10 * t), foot - 11 - 6 * t + 9 * t * t, 9 * size, 4 * size, 1.57 + side * 2.6 * t, WOOD[1])
    return img


PIC = {"barrel": "exploding_barrels_barrel.png", "table": "exploding_barrels_table.png"}
PIC.update({"blast_%d" % k: "exploding_barrels_blast_%d.png" % k for k in range(things_art.STEPS)})
PIC.update({"broken_%d" % k: "exploding_barrels_broken_%d.png" % k for k in range(STEPS)})


def draw():
    out = {"barrel": things_art.barrel(), "table": table()}
    out.update({"blast_%d" % k: things_art.blast(k) for k in range(things_art.STEPS)})
    out.update({"broken_%d" % k: broken(k) for k in range(STEPS)})
    return out


def thing(eid, code, name, stands, breaks, size, half, box, sound, obj, ticks, **stats):
    """A level's entry of a thing: the picture it stands with, those it breaks with (each `size` wide and high, centred on its middle)."""
    images = [PIC[stands]] + [PIC[b] for b in breaks]
    w, h = things_art.SIZE if stands == "barrel" else TABLE
    foot = size[1] // 2 + h // 2 if stands == "barrel" else size[1]
    own = {"v": 1, "name": "DLL_" + code, "stem": eid, "images": images,
           "frames": [{"src": 0, "pivot": [w // 2, h], "boxes": [box]}] + [{"src": k + 1, "pivot": [size[0] // 2, foot]} for k in range(len(breaks))],
           "anims": [{"name": "stand", "keys": [[0, 60]], "loop": True}, {"name": "break", "keys": [[k + 1, ticks] for k in range(len(breaks))], "loop": False}],
           "move": {"think": "idle", "gravity": True, "box": "auto", "half": half}, "touch": False,
           "sound_on": {"death": gamesounds.names().index(sound)}, "object": dict(things.NEW, **{"break": 1}, **obj)}
    e = {"id": eid, "base": "own", "name": name, "desc": "", "bestiary": False, "hp": 1, "attack": 0, "defense": 0, "defense2": 0,
         "points": 0, "common": 0, "common_chance": 0, "rare": 0, "rare_chance": 0, "soul": 0, "soul_chance": 0, "resist": [0] * 11}
    e.update(stats)
    return dict(e, own={"name": own["name"], "thing": True, "def": scriptenemies.describe(dict(e, own=own))})


BARREL = thing("barrel", "XBARL", "Exploding barrel", "barrel", ["blast_%d" % k for k in range(things_art.STEPS)], (things_art.BOOM, things_art.BOOM), 12,
               things_art.BOX, "SE_UNI_BOMB_M", {"blast": {"size": 60, "enemies": 80, "players": 40, "deadly": False}}, 4)
DESK = thing("table", "XTABL", "Table", "table", ["broken_%d" % k for k in range(STEPS)], BROKEN, 18, [1, 1, 43, 26], "SE_UNI_BOMB_S",
             {"breaks": False}, 4, hp=30)
lv.enemy("@table", 18 * 16, 16 * FLOOR - 1)
for x in (30, 62, 65, 68, 76, 88):                      # (three in a row: 48 pixels apart, a blast reaches 60)
    lv.enemy("@barrel", x * 16, 16 * FLOOR - 1)
for x in (48, 94):
    lv.enemy("axe_am", x * 16, 16 * FLOOR - 1)
lv.boss_chest(106 * 16, FLOOR)

SCRIPT = """-- Exploding Barrels Example
-- WHAT TO LOOK AT: the barrels and the table have no script. They are made in the Enemy Maker ("Object to throw or break"), and
-- the level's setting "Players can pick up things" is on. This script only shows the texts and ends the stage: a barrel that
-- breaks is a "death" event, too, so it asks whether it was a thing.
local left = 2

hod.on("death", function(e)                            -- every PC counts, so every PC ends its stage
  local info = hod.enemy_info(e)
  if info and info.object then return end              -- a barrel or the table
  left = left - 1
  if left == 0 then hod.after(2, hod.clear_stage) end
end, { filter = { kind = "enemy" } })
""" + kit.signs([
    (6, ROOF, 24, FLOOR, "Stand beside the table and press RT to pick it up.", "RT again throws it, down + RT puts it down."),
    (24, ROOF, 40, FLOOR, "A barrel explodes when it hits something.", "Throw it at the Axe Armor, and stay away from it."),
    (56, ROOF, 72, FLOOR, "One explosion sets off the next.", "Hit the first barrel from far away."),
    (74, ROOF, 90, FLOOR, "Two barrels for the second Axe Armor."),
    (98, ROOF, 114, FLOOR, "When both Axe Armors are beaten, the chest comes.")])
lv.extra.update(format=22, level_script=SCRIPT, custom_enemies=[BARREL, DESK], **{things.KEY: True})


def main():
    folder = os.path.join(kit.LEVELS, "assets")
    os.makedirs(folder, exist_ok=True)
    for n, im in draw().items():
        im.save(os.path.join(folder, PIC[n]), optimize=True)
    lv.write()


if __name__ == "__main__":
    main()
