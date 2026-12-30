"""What the build scripts of the example levels share (build_long_rampart_example.py and the others): a level is drawn as a
plan of solid and open cells, then "dressed" with pieces of Chapter 1's own art. A level holds tile NUMBERS of the
game's tileset, never the game's pictures. Where it shows a part of Chapter 1 as it is there, the file only says which part
(hodlib/gamepieces.py): the editor takes it from the player's own game.

A build needs the editor's library (start the Level Editor once: it reads the player's own game into library/).
Cells are 16 px. Rows count down from the top. Positions of players, enemies and objects are pixels in the finished level."""
import base64
import json
import os
import struct
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from hodlib import gamepieces   # noqa: E402
from hodlib.stage import g_word, x_word, y_word   # noqa: E402

LEVELS = os.path.join(ROOT, "examples", "levels")
STAGE = "stage00_00"      # Chapter 1: the one tileset the examples use
SOLID, PLANK = 0x03, 0x21   # collision: a full block; a plank (stand on it, jump up through it)
BG_ATLAS = 0x800000       # a tile number of the background's own atlas
STAND = "00" * 10


def words(*v):
    """A gimmick's settings: 32-bit words, a float as its bits."""
    return b"".join(struct.pack(">f", q) if isinstance(q, float) else struct.pack(">I", q & 0xFFFFFFFF) for q in v).hex()


class Art:
    """The cells of a stage in the library: .fg and .bg hold tile numbers ready for a level whose first tileset it is."""

    def __init__(self, stage=STAGE):
        folder = os.path.join(ROOT, "library", stage)
        try:
            with open(os.path.join(folder, "stage.json"), encoding="utf-8") as f:
                meta = json.load(f)
            raw = open(os.path.join(folder, "cells.bin"), "rb").read()
        except OSError:
            raise SystemExit("no library/%s: start the Level Editor once, so that it reads your game" % stage)
        w, h = meta["width"], meta["height"]
        n = w * h
        fg = np.frombuffer(raw[:4 * n], "<u4").reshape(h, w)
        bg = np.frombuffer(raw[4 * n:8 * n], "<u4").reshape(h, w)
        self.fg = np.where(fg > 0, fg | 1 << 24, 0).astype(np.uint32)
        self.bg = np.where(bg > 0, bg | 1 << 24 | BG_ATLAS, 0).astype(np.uint32)

    def __call__(self, layer, x, y):
        return int(getattr(self, layer)[y, x])


# What solid rock looks like: for each side that is open the row or column of Chapter 1 it is drawn from.
# "top": (first x, how many, y) and "top2" the row under it; "left"/"right": (x, first y, how many); "fill": (x, y, w, h);
# corners: (x, y)
GREY = dict(top=(113, 7, 98), top2=(113, 7, 99), bottom=(113, 12, 88), left=(125, 66, 9), right=(128, 66, 9),
            fill=(126, 66, 2, 9), nw=(137, 98), ne=(132, 98), sw=(125, 91), se=(128, 91))
PINK = dict(top=(18, 24, 147), top2=(91, 3, 142), bottom=(94, 2, 127), left=(90, 141, 4), right=(96, 134, 3),
            fill=(91, 141, 3, 4), nw=(93, 132), ne=(96, 132), sw=(93, 127), se=(96, 127))
TAN = dict(top=(194, 26, 123), top2=(194, 26, 125), bottom=(178, 10, 111), left=(87, 78, 12), right=(160, 102, 6),
           fill=(89, 78, 6, 13), nw=(173, 108), ne=(176, 108), sw=(173, 103), se=(176, 103))


class Level:
    def __init__(self, name, title, uuid, w, h, bgm="BGM_1_1", far=STAGE):
        self.name, self.title, self.uuid, self.w, self.h, self.bgm, self.far = name, title, uuid, w, h, bgm, far
        self.fg = np.zeros((h, w), np.uint32)
        self.bg = np.zeros((h, w), np.uint32)
        self.hit = np.full((h, w), SOLID, np.uint16)
        self.enemies, self.gimmicks, self.players = [], [], []
        self.extra = {}
        self.art = Art()

    # ---- the plan: x1 and y1 are the first column and row that are no longer in the area
    def open(self, x0, y0, x1, y1):
        self.hit[y0:y1, x0:x1] = 0

    def solid(self, x0, y0, x1, y1):
        self.hit[y0:y1, x0:x1] = SOLID

    # ---- the art
    def dress(self, m, area=None):
        """Draws the solid cells of the area (all of them by default) in one of the materials above."""
        x0, y0, x1, y1 = area or (0, 0, self.w, self.h)
        rock = self.hit == SOLID

        def is_rock(x, y):
            return not (0 <= x < self.w and 0 <= y < self.h) or bool(rock[y, x])
        for y in range(y0, y1):
            for x in range(x0, x1):
                if not rock[y, x] or self.fg[y, x]:
                    continue
                up, down, left, right = is_rock(x, y - 1), is_rock(x, y + 1), is_rock(x - 1, y), is_rock(x + 1, y)
                if not up:
                    at = m["nw"] if not left else m["ne"] if not right else (m["top"][0] + x % m["top"][1], m["top"][2])
                elif not down:
                    at = m["sw"] if not left else m["se"] if not right else (m["bottom"][0] + x % m["bottom"][1], m["bottom"][2])
                elif not left:
                    at = (m["left"][0], m["left"][1] + y % m["left"][2])
                elif not right:
                    at = (m["right"][0], m["right"][1] + y % m["right"][2])
                elif not is_rock(x, y - 2):
                    at = (m["top2"][0] + x % m["top2"][1], m["top2"][2])
                else:
                    fx, fy, fw, fh = m["fill"]
                    at = (fx + x % fw, fy + y % fh)
                self.fg[y, x] = self.art("fg", *at)

    def stamp(self, src, at, layer="bg", to=None, times=(1, 1)):
        """Puts the piece src = (x0, y0, x1, y1) of the stage's layer at the level's cell `at`, `times` side by side and
        one under the other; to: the level's layer ("bg" art stays behind the players, "fg" art covers them)."""
        x0, y0, x1, y1 = src
        piece = np.tile(getattr(self.art, layer)[y0:y1, x0:x1], (times[1], times[0]))
        out, (ax, ay) = getattr(self, to or layer), at
        for y in range(piece.shape[0]):
            for x in range(piece.shape[1]):
                if piece[y, x] and 0 <= ax + x < self.w and 0 <= ay + y < self.h:
                    out[ay + y, ax + x] = piece[y, x]

    def fill(self, src, area, layer="bg", to=None):
        """Fills the area with a piece of the stage, repeated and cut off at the area's edges."""
        x0, y0, x1, y1 = area
        sx0, sy0, sx1, sy1 = src
        piece = getattr(self.art, layer)[sy0:sy1, sx0:sx1]
        out = getattr(self, to or layer)
        for y in range(max(0, y0), min(self.h, y1)):
            for x in range(max(0, x0), min(self.w, x1)):
                v = piece[(y - y0) % piece.shape[0], (x - x0) % piece.shape[1]]
                if v:
                    out[y, x] = v

    def ledge(self, x, y, n):
        """A pink stone ledge, n cells wide (2 or more): jump up through it, as through a plank."""
        self.hit[y, x:x + n] = PLANK
        for k in range(n):
            self.fg[y, x + k] = self.art("fg", 66 if k == 0 else 70 if k == n - 1 else 67 + k % 3, 134)

    def slab(self, x, y, n):
        """A framed stone slab, n cells wide (2 or more), solid."""
        self.solid(x, y, x + n, y + 1)
        for k in range(n):
            self.fg[y, x + k] = self.art("bg", 117 if k == 0 else 120 if k == n - 1 else 118 + k % 2, 81)

    def plank(self, x, y, n, left=True):
        """A wooden plank, n cells wide (an even number): jump up through it. left: its bracket is at its left end."""
        self.hit[y, x:x + n] = PLANK
        for k in range(n):
            self.fg[y, x + k] = self.art("fg", (129 if left else 132) + k % 2, 89 if left else 93)
        for k in range(2):
            c = self.art("fg", (129 if left else 132) + k, 90 if left else 94)
            if c:
                self.fg[y + 1, x + k + (0 if left else n - 2)] = c

    # ---- who and what stands in it (pixels; feet: a floor's row)
    def start(self, x, floor):
        self.players = [[x_word(x + 24 * k, 1), y_word(16 * floor - 1)] for k in range(6)]

    def enemy(self, name, x, y, right=False, **more):
        self.enemies.append(dict({"x": x_word(x, right), "y": y_word(y), "name": name, "flags": 0, "params": "00" * 8}, **more))

    def gimmick(self, name, x, y, params, script_name=None):
        g = {"x": g_word(x), "y": g_word(y), "name": name, "params": params, "mid": STAND, "flags": 0}
        self.gimmicks.append(dict(g, script_name=script_name) if script_name else g)

    def candle(self, cx, floor, style=15):
        self.gimmick("candle", 16 * cx + 8, 16 * floor - 1, words(2, style))

    def boss_chest(self, x, floor):
        """The chest that ends the level: it appears when the stage is cleared, and opening it ends the stage. What is in it
        is what Chapter 1's own boss chest holds on Normal."""
        self.gimmick("treasureBox", x, 16 * floor, words(4, 0, 9, 0x12D, 0xD0000, 30, 0xD0024, 30, 0x70001, 100, 0x60001, 80, 0x30039, 50))

    # ---- the file
    def problems(self):
        """A solid cell without a tile in either layer, or a placement inside the rock or outside the level."""
        from hodlib.stage import g_px, x_px, y_px
        out = ["cell %d, %d is solid and has no tile" % (x, y) for y, x in np.argwhere((self.hit > 0) & (self.fg == 0) & (self.bg == 0))[:5]]
        for what, px, py in [("player", x_px(a), y_px(b)) for a, b in self.players] + [(e["name"], x_px(e["x"]), y_px(e["y"])) for e in self.enemies] + \
                [(g["name"], g_px(g["x"]), g_px(g["y"]) - 1) for g in self.gimmicks if g["name"] not in ("moveFloor", "shutterV")]:
            cx, cy = px // 16, py // 16
            if not (0 <= cx < self.w and 0 <= cy < self.h) or self.hit[cy, cx] == SOLID:
                out.append("%s at %d, %d stands in the rock" % (what, px, py))
        return out

    def project(self):
        def b64(a, dtype):
            return base64.b64encode(a.astype(dtype).tobytes()).decode()
        place = {"players": self.players, "player_floats": "", "spawners": [], "enemies": self.enemies, "gimmicks": self.gimmicks}
        return dict({"uuid": self.uuid, "name": self.name, "title": self.title, "width": self.w, "height": self.h, "tilesets": [STAGE],
                     "fg": b64(self.fg, "<u4"), "bg": b64(self.bg, "<u4"), "hit": b64(self.hit | 1 << 8, "<u2"),   # (one room: number 1)
                     "far": self.far, "bgm": self.bgm, "bgm_boss": "BGM_1_B1", "area": 0, "flag34": 0, "boss_room": 0, "spawner_x": "px",
                     "format": 14 if self.extra.get("level_script") else 2,   # (tools/hodlib/version.py: as the editor saves them)
                     "normal": place, "hard": json.loads(json.dumps(place))}, **self.extra)

    def write(self):
        bad = self.problems()
        if bad:
            raise SystemExit(self.name + ": " + "; ".join(bad))
        path = os.path.join(LEVELS, self.name + ".json")
        gamepieces.write(path, gamepieces.link(self.project()))
        print("written", path)


# The signs of an example: a text in the upper part of the screen while this PC's player is in an area of the level. An
# example's script ends with this part. The first area that fits counts, so a small one inside a large one comes first.
SIGNS_LUA = """
-- The signs: a text while your player is in an area (left, top, right, bottom in pixels).
local SIGNS = {
%s}

hod.on("frame", function()
  if not hod.overlay.ready() then return end
  for _, p in ipairs(hod.players()) do
    if p.is_local and p.feet_x and p.feet_y then
      for _, s in ipairs(SIGNS) do
        if p.feet_x >= s[1] and p.feet_x < s[3] and p.feet_y >= s[2] and p.feet_y <= s[4] then
          for line = 5, #s do
            local w = hod.overlay.text_width(s[line], { size = 1.5 })
            hod.overlay.text(640 - w / 2, 130 + (line - 5) * 28, s[line], { size = 1.5, space = "screen", outline = true })
          end
          return
        end
      end
    end
  end
end)
"""


def signs(rows):
    """The script's part for the signs: rows of (left column, top row, right column, bottom row, line, ...)."""
    return SIGNS_LUA % "".join("  { %d, %d, %d, %d, %s },\n" % (16 * a, 16 * b, 16 * c, 16 * d, ", ".join(json.dumps(t) for t in text)) for a, b, c, d, *text in rows)
