"""Twenty Foes Example: a script calls enemies in by name, wave after wave, and ends the stage after the twentieth.

Writes "examples/levels/Twenty Foes Example.json" (see example_level_kit.py). One hall of 120 x 68 cells: the lower floor at
row 62, the gallery at row 37 with two openings, planks up to it. No enemy is placed in the level: all of them come from the
script, whose first lines are those of the editor's "Enemies it calls in" list. OpenHoD only, no DLC.
Run:  python examples/build_twenty_foes_example.py"""
import example_level_kit as kit

FLOOR, GALLERY = 62, 37
HOLES = ((32, 40), (80, 88))

lv = kit.Level("Twenty Foes Example", "Twenty Foes\nExample", "9fba5de1-26a8-4e2f-8b58-6b0d3a6f4b11", 120, 68, bgm="BGM_1_2")
lv.open(6, 39, 114, FLOOR)
lv.open(6, 17, 114, GALLERY)
for a, b in HOLES:
    lv.open(a, GALLERY, b, 39)
lv.fill((66, 125, 77, 148), (6, 39, 114, FLOOR))         # stained glass: 11 columns are one bay
lv.fill((16, 102, 25, 112), (6, 17, 114, 27))            # the gallery: dark windows over arches, 9 columns are one bay
lv.fill((16, 113, 25, 123), (6, 27, 114, 39))
for a, b in HOLES:                                       # the way up: planks, 3 rows apart
    for k, row in enumerate(range(FLOOR - 3, GALLERY - 1, -3)):
        lv.plank(a if k % 2 == 0 else b - 4, row, 4, left=k % 2 == 0)
for x in (15, 52, 102):                                  # somewhere to stand above the crowd
    lv.ledge(x, FLOOR - 4, 6)
lv.dress(kit.PINK)
for x in (12, 26, 46, 66, 74, 94, 108):
    lv.candle(x, FLOOR)
    lv.candle(x, GALLERY)
lv.start(54 * 16, FLOOR)
lv.boss_chest(60 * 16, FLOOR)

SCRIPT = """-- Twenty foes
-- The script calls the enemies in, wave after wave. When twenty are beaten, the boss chest comes and the stage is won.
-- WHAT TO LOOK AT: no enemy is placed in this level. The names in the "--@spawn" lines come from the list
-- "Enemies it calls in" under the script. Add an enemy there, put it into a wave below, and press Play.
--@spawn zombi
--@spawn ya_skl
--@spawn nirus
--@spawn axe_am
local GOAL = 20
-- A wave: { the enemy, x, y } for each one that comes (pixels, as the editor shows them).
local WAVES = {
  { { "zombi", 480, 990 }, { "zombi", 1360, 990 }, { "zombi", 1520, 990 } },
  { { "ya_skl", 320, 990 }, { "ya_skl", 1600, 990 }, { "nirus", 640, 990 }, { "nirus", 1264, 990 } },
  { { "zombi", 400, 990 }, { "zombi", 1440, 990 }, { "ya_skl", 960, 580 }, { "ya_skl", 1120, 580 }, { "nirus", 960, 990 } },
  { { "axe_am", 320, 990 }, { "axe_am", 1600, 990 }, { "nirus", 480, 990 }, { "nirus", 1440, 990 } },
}
local wave, beaten, late = 0, 0, 0
local quiet = -10                                      -- half seconds without an enemy; below 0: the stage's opening runs too
local tickets = {}

local function any_left()
  for _, ticket in ipairs(tickets) do
    local e = hod.spawned(ticket)                      -- nil: not there yet, false: it couldn't come or is gone
    if e == nil or (e and e.alive) then return true end
  end
  return false
end

local function next_wave()
  wave = wave % #WAVES + 1                             -- after the last wave the first one comes again
  tickets = {}
  for _, w in ipairs(WAVES[wave]) do
    local ticket = hod.spawn_enemy(w[1], w[2], w[3], { facing = w[2] > 960 and -1 or 1 })
    if ticket then tickets[#tickets + 1] = ticket end
  end
end

hod.every(0.5, function()                              -- online only the host calls enemies in
  if beaten >= GOAL or not hod.is_host() then return end
  quiet, late = any_left() and 0 or quiet + 1, late + 1
  if quiet >= 6 or late >= 90 then                     -- three seconds without an enemy, or 45 since the last wave
    quiet, late = 0, 0
    next_wave()
  end
end)

hod.on("death", function(e)                            -- every PC counts, so every PC ends its stage
  beaten = beaten + 1
  if beaten == GOAL then hod.after(2, hod.clear_stage) end
end, { filter = { kind = "enemy" } })

hod.on("frame", function()
  if not hod.overlay.ready() then return end
  local text = wave == 0 and beaten == 0 and hod.is_host() and "Every enemy here is called in by the level's script"
    or beaten < GOAL and "Left: " .. (GOAL - beaten) or "The chest is in the middle of the hall"
  local w = hod.overlay.text_width(text, { size = 2 })
  hod.overlay.text(640 - w / 2, 90, text, { size = 2, space = "screen", outline = true })
end)
"""
lv.extra["level_script"] = SCRIPT
if __name__ == "__main__":
    lv.write()
