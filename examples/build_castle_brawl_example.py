"""Castle Brawl Example: a cramped one-screen arena for 1 to 6 players (T-editor-brawl-mockup), in Co-op and in Survival. Bone dogs with coffins on
their backs come out of two tunnels at the top, walk down over the shelves and into two tunnels at the bottom, and come out
at the top again, faster. Beaten ones leave five coins in all (one that nobody takes in time comes
back with the next); who holds all five wins at once, after three minutes whoever has most does, and a hit or a death makes a player lose one. The block in the middle shakes the castle, three times.
The dead come back as skeletons and fight on, also when nobody else is left ("skeletons_go_on"). In Survival the script ends the round, with
the coins as its points.

Writes "examples/levels/Castle Brawl Example.json" and its pictures in examples/levels/assets (see example_level_kit.py). The view is
40 x 22 cells, the game's closest zoom (3), in the middle of a level of 120 x 68: a smaller level makes the zoomed out view
jump. It is one boss room, whose camera lock keeps the view on it, in Survival too. The hall in it is 24 cells wide: 16 times a character's
width. The sizes in player heights and widths follow the old one-screen battles; the art is Chapter 1's own and what
castle_brawl_art.py draws. OpenHoD only: script enemies, stage blocks, boss rooms, skeletons that go on, a Survival round ended by a script. No DLC.
Run:  python examples/build_castle_brawl_example.py"""
import base64
import os
import sys

import castle_brawl_art as art
import example_level_kit as kit

sys.path.insert(0, os.path.join(kit.ROOT, "tools"))
from hodlib import identity   # noqa: E402

UUID = "7d2c1b64-95e3-4a0f-b1c8-2f6a90d3e758"
W, H = 120, 68
VX, VY, VW, VH = 40, 23, 40, 22                 # the view: its first column and row, its size
X, Y, AW = VX + 8, VY, 24                       # the hall in it (its rows are the view's)
TOP, MID, LOW, GROUND = 8, 12, 16, 20           # the floors' rows in it: one jump apart
TUNNEL = 3                                      # a tunnel's length and height
BLOCK = (11, 14)                                # the shaking block, 2 x 2 cells
SPARE = ((-38, 0), (-34, 0), (-30, 0))          # its looks after one, two and three blows, in closed corners far to the left
DARK = (206, 6)                                 # a nearly black cell of the art
SHELVES = ((0, 9, TOP), (15, 24, TOP), (5, 19, MID), (0, 8, LOW), (16, 24, LOW), (0, 24, GROUND))
STARTS = ((6, GROUND), (18, GROUND), (4, LOW), (20, LOW), (9, GROUND), (15, GROUND))

lv = kit.Level("Castle Brawl Example", "Castle Brawl\nExample", UUID, W, H, bgm="BGM_U_BONES_HURRY")     # (castle_brawl_music.py; examples/levels/music)


def box(x0, y0, x1, y1):
    """An area of the hall as one of the level."""
    return X + x0, Y + y0, X + x1, Y + y1


def dark(x0, y0, x1, y1, front=False):
    """Darkness behind who stands there, or in front of them: the foreground layer without collision."""
    a, b, c, d = box(x0, y0, x1, y1)
    (lv.fg if front else lv.bg)[b:d, a:c] = lv.art("bg", *DARK)


lv.open(*box(0, 3, AW, GROUND))
lv.fill((80, 73, 84, 90), box(0, 3, AW, GROUND))            # a blue wall
for x0, x1 in ((-3, 0), (AW, AW + 3)):                      # the way round, behind the rock at both sides
    lv.open(*box(x0, TOP + 1, x1, LOW))
    lv.fill((126, 66, 128, 75), box(x0, TOP + 1, x1, LOW), "fg")
for x0, x1 in ((0, TUNNEL), (AW - TUNNEL, AW)):             # the tunnels: a stone roof, darkness in them
    for floor in (TOP, GROUND):
        lv.solid(*box(x0, floor - TUNNEL - 1, x1, floor - TUNNEL)), dark(x0, floor - TUNNEL, x1, floor)
        dark(0 if x0 == 0 else AW - 2, floor - TUNNEL, 2 if x0 == 0 else AW, floor, front=True)   # who is this deep in it is unseen
    lv.solid(*box(x0, 3, x1, TOP - TUNNEL))
for x0, x1, y in SHELVES[:5]:
    a, b = (max(x0, TUNNEL), min(x1, AW - TUNNEL)) if y == LOW else (x0, x1)      # (the low shelves go on as the tunnels' roofs)
    lv.ledge(X + a, Y + y, b - a)

bx, by = X + BLOCK[0], Y + BLOCK[1]                         # the block, and its place after each blow (with the wall behind)
for k, rows in enumerate(("##/##", "# /##", "  /##", "  /  ")):
    x, y = (bx, by) if k == 0 else (X + SPARE[k - 1][0], Y + SPARE[k - 1][1])
    if k:
        lv.open(x, y, x + 2, y + 2)
        lv.bg[y:y + 2, x:x + 2] = lv.bg[by:by + 2, bx:bx + 2]
    for r, row in enumerate(rows.split("/")):
        for c, v in enumerate(row):
            if v == "#":
                lv.hit[y + r, x + c] = kit.SOLID
    lv.dress(kit.TAN, (x, y, x + 2, y + 2))
lv.dress(kit.GREY)
for x0, x1 in ((-4, 0), (AW, AW + 4)):                      # nobody shall see the way round: plain rock over its edges
    lv.fill((126, 66, 128, 75), box(x0, TOP, x1, LOW + 2), "fg")
lv.players = [[kit.x_word(16 * (X + x), x < 12), kit.y_word(16 * (Y + y) - 1)] for x, y in STARTS]

# ---- its enemies, made from scratch: pictures, boxes and a script
DOG_LUA = """-- A bone dog. It walks the way it looks, falls from shelf to shelf, and goes round and round.
local dog = hod.enemy("bone_dog")

dog.first = "arrive"
dog.values = {laps = 0, goes = ""}    -- goes: where its next walk begins: "home", "left", "right" ("": where it stands)

local LEFT, RIGHT = %(left)d, %(right)d      -- the hall's sides, from the view's left edge
local DEEP = 11 * 16                  -- this far under its tunnel is the ground floor

-- Online every PC moves its own dog and is told which state the dog is in, with its values. What a state does after a wait is lost
-- on a PC that hears of the next state first, and a state of one frame may never be heard of. So a new place is a value, and "walk"
-- sets the dog there at its start.

-- Just called: unseen for a moment, then set on its shelf and turned to the hall. (Without this it would slip through the shelf,
-- or walk against the rock at the tunnel's end)
dog.states.arrive = function(me)
  me:hide()
  me:stop()
  me:wait(0.3)
  me.goes = "home"
  return "walk"
end

dog.states.walk = {
  on_enter = function(me)
    if me:time_in_state() < 1 then           -- (else it is an old walk, told again: the dog stays where it is)
      if me.goes == "home" then
        me:teleport_home()
      elseif me.goes == "right" then
        me:teleport(RIGHT + me:room_left(), 0)
      elseif me.goes == "left" then
        me:teleport(LEFT + me:room_left(), 0)
      end
    end
    if me:dx("home") - me:room_left() < (LEFT + RIGHT) / 2 then      -- (away from its home's side, always)
      me:face("right")
    else
      me:face("left")
    end
    me:show()
    me:harmless(false)                       -- (it may have lain on its coffin)
    me:play("walk")
  end,
  each_frame = function(me)
    me:walk_forward(42 + 16 * math.min(me.laps, 4))
    if me:was_hit() then
      return "down"
    end
    local x = -me:room_left()
    if me:dy("home") < -DEEP then            -- the ground floor: into the tunnel
      if x < LEFT + 18 or x > RIGHT - 18 then
        return "tunnel"
      end
    elseif x < LEFT - 6 then                 -- out at one side, in at the other
      me.goes = "right"
      return "walk"
    elseif x > RIGHT + 6 then
      me.goes = "left"
      return "walk"
    end
  end,
}

dog.states.tunnel = function(me)
  me:hide()
  me:stop()
  me:wait(1.2)
  me.laps = me.laps + 1
  me.goes = "home"
  return "walk"
end

-- The block shook the castle, or a weak blow: it lies on its coffin and hurts nobody
dog.states.down = function(me)
  me.goes = ""
  me:play("down")
  me:stop()
  me:harmless(true)
  me:wait(6)
  return "walk"
end
""" % {"left": 16 * (X - VX), "right": 16 * (X - VX + AW)}
KEEPER_LUA = """-- Nobody sees it: while it lives, the boss room keeps the camera on the hall.
local keeper = hod.enemy("keeper")

keeper.states.wait = function(me)
  me:hide()
  me:harmless(true)
  me:gravity(false)
  me:stop()
end
"""
ASSETS = os.path.join(kit.LEVELS, "assets")
PICTURES = art.draw()
PIC = {n: "castle_brawl_%s.png" % n for n in PICTURES}


def enemy(eid, code, name, lua, frames, anims, gravity, **stats):
    """A level's entry of an enemy made from scratch (tools/hodlib/scriptenemies.py): its pictures by name, no code."""
    images = list(dict.fromkeys(PIC[p] for p, _ in frames))
    own = {"v": 1, "name": "DLL_" + code, "stem": eid.replace("_", "")[:10], "images": images,
           "frames": [{"src": images.index(PIC[p]), "pivot": [art.DOG[0] // 2, art.DOG[1]], "boxes": [b]} for p, b in frames],
           "anims": [{"name": n, "keys": [[k, t] for k in ks], "loop": True} for n, ks, t in anims],
           "move": {"think": "ai", "gravity": gravity, "box": "auto", "half": 8}}
    e = {"id": eid, "base": "own", "name": name, "desc": "", "bestiary": False, "hp": 30, "attack": 20, "defense": 0, "defense2": 0,
         "points": 100, "common": 0, "common_chance": 0, "rare": 0, "rare_chance": 0, "soul": 0, "soul_chance": 0, "resist": [0] * 11}
    return dict(e, own={"name": own["name"], "def": {"v": 1, "own": own, "lua": lua}}, **stats)


UP, DOWN = [3, 3, 25, 23], [4, 8, 26, 23]             # (the pictures look left)
DOG = enemy("bonedog", "BDOGS", "Coffin Hound", DOG_LUA, [("walk_%d" % k, UP) for k in range(6)] + [("down_%d" % k, DOWN) for k in range(4)],
            (("walk", range(6), 6), ("down", range(6, 10), 7)), True, hp=12)    # (a weak first weapon: the first hit topples it, the second beats it)
KEEPER = enemy("keeper", "BKEEP", "Castle Brawl's camera", KEEPER_LUA, [("walk_0", UP)], (("wait", (0,), 60),), True, hp=9999)
DOG_UUID = str(identity.migrate_level_enemy(UUID, "bonedog"))


# ---- the level's script (HOLES: where a dog comes, and the way it is to look. Two things the game does to it, so its own script sets it on its
# shelf and turns it to the hall, state "arrive": at its first update the game stands it on the floor below it, which it looks for 16 px at a
# time: from right above a shelf it finds the empty lower half of the shelf's cells and puts the dog under it. And hod.spawn_enemy turns it the
# other way, a fault of OpenHoD on 26 December: called 12 px higher, dogs stood on the shelf and walked against the rock, unseen, for a whole
# film. Don't turn the numbers here round instead: that would be wrong once the fault is mended)
def cells(x0, y0, x1, y1):
    return ", ".join(str(16 * v) for v in (x0, y0, x1, y1))


SCRIPT = open(os.path.join(kit.ROOT, "examples", "castle_brawl.lua"), encoding="utf-8").read()
for key, v in {"DOG": DOG_UUID, "LEFT": 16 * X, "RIGHT": 16 * (X + AW), "TOP": 16 * Y,
               "BLOCK": cells(bx, by, bx + 2, by + 2), "TUNNEL": 16 * TUNNEL,
               "LOOKS": ", ".join("{ %s }" % cells(X + a, Y + b, X + a + 2, Y + b + 2) for a, b in SPARE),
               "SHELVES": ", ".join("{ %d, %d, %d }" % (16 * (X + a), 16 * (X + b), 16 * (Y + y)) for a, b, y in SHELVES),
               "STARTS": ", ".join("{ %d, %d }" % (16 * (X + a), 16 * (Y + y)) for a, y in STARTS),
               "HOLES": ", ".join("{ %d, %d, %d }" % (16 * X + a, 16 * (Y + TOP) - 1, f) for a, f in ((18, 1), (16 * AW - 18, -1)))}.items():
    assert "@%s@" % key in SCRIPT, key
    SCRIPT = SCRIPT.replace("@%s@" % key, str(v))

# ---- what stands in it
plain = lv.gimmicks[:]
survival = {"players": lv.players, "player_floats": "", "spawners": [], "enemies": [], "gimmicks": plain}
lv.boss_chest(16 * (X + 12), Y + GROUND)                # (Co-op's end. In Survival the script ends the round)
lv.enemy("@keeper", 16 * (X + 12), 16 * (Y + 5))
hit = (lv.hit | 1 << 8).astype("<u2")
hit[VY:VY + VH, VX:VX + VW] += 1 << 8                   # the view is room 2
k = lv.enemies[-1]
lv.extra.update(hit=base64.b64encode(hit.tobytes()).decode(), format=19, skeletons_go_on=True, level_script=SCRIPT, custom_enemies=[DOG, KEEPER], survival=survival,
                boss_rooms=[{"room": 2, "end": "none", "camera": True, "survival_camera": True, "bar": False, "doors": [], "bind": [{"x": k["x"], "y": k["y"], "name": "*"}]}])


def main():
    os.makedirs(ASSETS, exist_ok=True)
    for n, im in PICTURES.items():
        im.save(os.path.join(ASSETS, PIC[n]), optimize=True)
    lv.write()


if __name__ == "__main__":
    main()
