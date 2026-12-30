"""Lever House Example: a level script that opens doors, throws levers back and starts a lift.

Writes "examples/levels/Lever House Example.json" (see example_level_kit.py). 154 x 72 cells: three halls with the floor at
row 60, a lift shaft at the right, and a gallery over the halls with the floor at row 30, where the last lever and the boss
chest are. Every lever, door, plate and lift has a name ("Name for the script" in its settings); the script works them by
these names. OpenHoD with stage-orders only, no DLC.
Run:  python examples/build_lever_house_example.py"""
import example_level_kit as kit
from example_level_kit import words

W, H, F, UP = 154, 72, 60, 30
LIFT = 135                                      # the lift's first column of three

lv = kit.Level("Lever House Example", "The Lever House\nExample", "c1a4d7b2-3e59-4f0c-8d26-7b90e5a1f364", W, H, bgm="BGM_1_1")
HALLS = ((4, 50), (54, 106), (110, 134))
for a, b in HALLS:
    lv.open(a, F - 16, b, F)
lv.open(134, UP - 14, 150, F)                   # the shaft
lv.open(40, UP - 10, 134, UP)                   # the gallery
for x in (50, 106):                             # the doorways, 4 cells high as in Chapter 1
    lv.open(x, F - 4, x + 4, F)
lv.open(LIFT, F, LIFT + 3, F + 1)               # the lift's bed, for the eye: the lift stands level with the floor

for a, b in HALLS + ((50, 54), (106, 110)):
    lv.fill((81, 101, 93, 109), (a, F - 16, b, F - 8))      # green stone with windows
    lv.fill((129, 90, 132, 98), (a, F - 8, b, F))           # a grate
lv.fill((129, 64, 141, 86), (138, UP - 14, 150, UP + 8))    # the machine over the shaft
lv.fill((125, 66, 129, 78), (134, UP - 14, 138, F))
lv.fill((125, 66, 129, 78), (138, UP + 8, 150, F))
lv.fill((146, 65, 154, 75), (40, UP - 10, 134, UP))         # brick and wood
lv.bg[F, LIFT:LIFT + 3] = lv.art("bg", 129, 95)
lv.dress(kit.GREY)
lv.hit[F, LIFT:LIFT + 3] = kit.SOLID             # flat: a lift pushes who stands under it to its side, and that has to be free (he slid into the rock, EC1_4)
lv.hit[UP, 134] = kit.PLANK                     # the gap between the gallery and the lift: a rider passes up through it
lv.fg[UP, 134] = lv.art("fg", 129, 89)


def lever(name, x, floor, one_use=False):
    lv.gimmick("switch", 16 * x + 8, 16 * floor, words(1, int(one_use), 0, 0x30, 0x40), name)


def door(name, x):
    lv.gimmick("shutterV", 16 * x, 16 * F - 72, words(1, -96, 1.0, 0), name)


lever("timed lever", 22, F)
door("timed door", 52)
for k, x in enumerate((64, 78, 92)):
    lever(("sun", "moon", "star")[k], x, F)
door("puzzle door", 108)
lv.gimmick("footSwitch", 16 * 120, 16 * F - 1, words(1, 1), "plate")        # stays down after one step
lift_x = 16 * LIFT + 24
lv.gimmick("moveFloor", lift_x, 16 * F, words(3, 0, 0, 64, 1, lift_x, 16 * F, lift_x, 16 * UP - 64), "lift")   # waits for its order; it can't pause, so it
# goes 64 px higher than the gallery: two seconds to step off to the left
lever("last lever", 60, UP, one_use=True)
lv.boss_chest(16 * 50, UP)

lv.start(8 * 16, F)
lv.enemy("zombi", 16 * 100, 16 * F - 1)
lv.enemy("ya_skl", 16 * 112, 16 * UP - 1, right=True)
lv.enemy("ya_skl", 16 * 84, 16 * UP - 1, right=True)
for x in (12, 34, 58, 71, 85, 114, 128):
    lv.candle(x, F)
for x in (44, 74, 96, 124):
    lv.candle(x, UP)

HINT = "First the night's light, then the day's, the smallest last."
lv.extra["level_script"] = """-- The lever house
-- WHAT TO LOOK AT: click a lever, a door, the plate or the lift in the editor. Each has a "Name for the script" in its
-- settings, and this script works it by that name: hod.switch(name, true) opens a door, pulls a lever or starts the lift,
-- false shuts, throws back or stops it. "switched" tells the script what the players do.
-- Online every PC runs this script, but only the host's hod.switch moves things. The game keeps all PCs the same.
local OPEN_FOR = 9                                     -- seconds the first door stays open
local ORDER = { "moon", "sun", "star" }                -- the right order of the three levers
local right = 0                                        -- how many are right so far
local shuts_in = 0                                     -- seconds left at the first door
local through = false                                  -- somebody got past it: it stays open

hod.on("switched", function(name, on)
  if name == "timed lever" and on then                 -- 1. a door that shuts again
    hod.switch("timed door", true)
    shuts_in = OPEN_FOR

  elseif name == "plate" and on then                   -- 3. a step on the plate starts the lift
    hod.switch("lift", true)

  elseif name == "last lever" and on then              -- 4. the end: every PC clears its own stage, the chest comes
    hod.after(0.5, hod.clear_stage)

  elseif on and right < #ORDER and (name == "sun" or name == "moon" or name == "star") then   -- 2. the puzzle
    if name == ORDER[right + 1] then
      right = right + 1
      if right == #ORDER then hod.switch("puzzle door", true) end
    else                                               -- wrong: all three go back
      right = 0
      hod.after(0.5, function()
        for _, lever in ipairs(ORDER) do hod.switch(lever, false) end
      end)
    end
  end
end)

hod.every(0.5, function()
  if through then return end
  for _, p in ipairs(hod.players()) do
    if p.feet_x and p.feet_x > 880 then                -- behind the first door
      through = true
      hod.switch("timed door", true)
      return
    end
  end
  if shuts_in <= 0 then return end
  shuts_in = shuts_in - 0.5
  if shuts_in <= 0 then
    hod.switch("timed door", false)
    hod.switch("timed lever", false)                   -- the lever is ready for the next try
  end
end)
""" + kit.signs([
    (4, F - 16, 34, F, "Pull the lever, then run:", "the door shuts again after nine seconds."),
    (62, F - 16, 67, F, "THE SUN", HINT), (76, F - 16, 81, F, "THE MOON", HINT), (90, F - 16, 95, F, "THE STAR", HINT),
    (54, F - 16, 106, F, "Three levers open the next door.", HINT),
    (110, F - 16, 134, F, "A step on the plate starts the lift.", "At the top, step off to the left."),
    (56, UP - 10, 66, UP, "The last lever ends the level: the chest comes.")])
if __name__ == "__main__":
    lv.write()
