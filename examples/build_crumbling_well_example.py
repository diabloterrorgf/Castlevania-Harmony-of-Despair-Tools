"""Crumbling Well Example: a level script that changes blocks while you play.

Writes "examples/levels/Crumbling Well Example.json" (see example_level_kit.py). 160 x 72 cells, left to right: a bridge that
falls apart behind the players, a bridge that builds itself after a step on a plate, and three steps that come and go. A fall
costs nothing: both pits have planks back up. The spare blocks the script copies are in a closed corner at the top left.
OpenHoD with stage-blocks (and stage-orders for the plate and the last lever) only, no DLC.
Run:  python examples/build_crumbling_well_example.py"""
import example_level_kit as kit
from example_level_kit import PLANK, words

W, H, U, LOW, HIGH = 160, 72, 40, 54, 28        # rows: the ledges' floor, the pits' floor, the last ledge's floor
PIT1, PIT2 = (24, 56), (72, 104)                # columns [from, to)
SPARE = (6, 6)                                  # the spare piece: 4 x 1 cells
STEPS = ((125, 37), (130, 34), (135, 31))       # left column and row of each step, 4 cells wide

lv = kit.Level("Crumbling Well Example", "The Crumbling Well\nExample", "e27f60c9-15ab-4d83-b7f4-08c6d92a5be1", W, H, bgm="BGM_1_2")
lv.open(4, 14, 156, U)
for a, b in (PIT1, PIT2):
    lv.open(a, U, b, LOW)
lv.solid(140, HIGH, 156, U)
lv.open(5, 4, 11, 8)                            # the closed corner with the spare piece
for src, a, b in ((53, 14, 26), (56, 26, 34), (76, 34, LOW)):      # the well's blue wall, darker towards the top
    lv.fill((80, src, 84, src + b - a), (4, a, 156, b))
lv.fill((80, 56, 86, 60), (5, 4, 11, 8))


def bricks(x, y, n):
    """A row of n bricks that a player can jump up through and stand on."""
    lv.hit[y, x:x + n] = PLANK
    for k in range(n):
        lv.fg[y, x + k] = lv.art("fg", 194 + k % 4, 123)


bricks(PIT1[0], U, PIT1[1] - PIT1[0])           # the first bridge
bricks(*SPARE, 4)
for a, b in (PIT1, PIT2):                       # planks back up, at both ends of a pit
    for k, row in enumerate(range(LOW - 3, U, -3)):
        lv.plank(a + (0 if k % 2 == 0 else 2), row, 2)
        lv.plank(b - (2 if k % 2 == 0 else 4), row, 2, left=False)
lv.dress(kit.TAN)

lv.gimmick("footSwitch", 16 * 66, 16 * U - 1, words(1, 1), "plate")
lv.gimmick("switch", 16 * 146 + 8, 16 * HIGH, words(1, 1, 0, 0x30, 0x40), "last lever")
lv.boss_chest(16 * 152, HIGH)
lv.start(8 * 16, U)
lv.enemy("zombi", 16 * 40, 16 * LOW - 1)
lv.enemy("ya_skl", 16 * 88, 16 * LOW - 1)
lv.enemy("ya_skl", 16 * 114, 16 * U - 1)
for x in (14, 60, 70, 107, 118):
    lv.candle(x, U)
for x in (32, 48, 80, 96):
    lv.candle(x, LOW)
lv.candle(142, HIGH)


def box(x, y, w, h=1):
    return "%d, %d, %d, %d" % (16 * x, 16 * y, 16 * (x + w), 16 * (y + h))


lv.extra["level_script"] = """-- The crumbling well
-- WHAT TO LOOK AT: the script copies blocks to a new place (hod.copy_blocks) and puts a place back as it was made
-- (hod.restore_blocks). A piece of open gap can be copied too: so a bridge falls and the wall behind it stays. (There is
-- also hod.clear_blocks: it takes everything away, the wall behind too, and the level's far picture shows.) The spare piece is in the closed corner at the top left of the level: paint it
-- anew in the editor, and the second bridge and the steps look like it.
-- All numbers are pixels, as the editor shows them. Online only the host's calls change blocks, on every PC.
local SPARE = { %s }                       -- left, top, right, bottom of the spare piece

-- 1. A bridge that falls apart behind you, and is back ten seconds later
local LEFT, TOP, RIGHT, BOTTOM = %s
local PIECE = 32
local GAP = %d                                          -- so far to the right is the second pit: open, with the same wall
local falling = false

local function somebody_on_it()
  for _, p in ipairs(hod.players()) do
    local x, y = p.feet_x, p.feet_y
    if p.alive and x and x > LEFT and x < RIGHT and y > TOP - 8 and y <= TOP + 8 then return true end
  end
end

hod.every(0.1, function()
  if falling or not somebody_on_it() then return end
  falling = true
  local wait = 1
  for x = LEFT, RIGHT - 1, PIECE do
    hod.after(wait, function() hod.copy_blocks(x + GAP, TOP, x + GAP + PIECE, BOTTOM, x, TOP) end)
    wait = wait + 0.4
  end
  hod.after(wait + 10, function()
    hod.restore_blocks(LEFT, TOP, RIGHT, BOTTOM)
    falling = false
  end)
end)

-- 2. A bridge that builds itself, and 4. the end
hod.on("switched", function(name, on)
  if name == "plate" and on then
    local wait = 0.3
    for x = %d, %d, 64 do
      hod.after(wait, function() hod.copy_blocks(SPARE[1], SPARE[2], SPARE[3], SPARE[4], x, %d) end)
      wait = wait + 0.3
    end
  elseif name == "last lever" and on then
    hod.after(0.5, hod.clear_stage)                    -- every PC clears its own stage: the chest comes
  end
end)

-- 3. Three steps, one after the other: each is there for three seconds and away for three
local STEPS = { %s }     -- left and top of each step
for i, s in ipairs(STEPS) do
  hod.after(i * 1.5, function()
    local there = false
    local function change()
      there = not there
      if there then
        hod.copy_blocks(SPARE[1], SPARE[2], SPARE[3], SPARE[4], s[1], s[2])
      else
        hod.restore_blocks(s[1], s[2], s[1] + 64, s[2] + 16)
      end
    end
    change()
    hod.every(3, change)
  end)
end
""" % (box(*SPARE, 4), box(PIT1[0], U, PIT1[1] - PIT1[0]), 16 * (PIT2[0] - PIT1[0]), 16 * PIT2[0], 16 * PIT2[1] - 1, 16 * U,
       ", ".join("{ %d, %d }" % (16 * x, 16 * y) for x, y in STEPS)) + kit.signs([
    (4, 0, 24, U, "This bridge falls apart behind you.", "Don't stop. If you fall, planks lead back up."),
    (56, 0, 72, U, "Step on the plate and wait:", "the bridge builds itself."),
    (104, 0, 125, U, "Three steps come and go.", "The lowest comes first."),
    (140, 0, 156, HIGH, "The last lever ends the level: the chest comes.")])
if __name__ == "__main__":
    lv.write()
