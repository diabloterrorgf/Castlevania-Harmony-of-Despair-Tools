-- Prismatic Plodders: a silly example item for mod makers (examples/silly_soma_item).
-- While Soma wears the boots: his jumps reach half their height, every stat the engine can change drops by 1, and his
-- body pulses through the rainbow. Taken off: all of it goes back. A format 2 mod: the script runs as api 2 on OpenHoD,
-- so items and characters are values found by name (hod.item, hod.character), never numbers.
--
-- The pattern (spec "Equipment moves", and the overview "Equipment effects"): check what is worn in after_update, not
-- only in an "equip" handler, because
--   * "equip" fires only for a CHANGE: boots already worn when a stage starts send no event;
--   * modifiers and body overrides made after the mod's load are stage rules: the engine drops them when the stage
--     clears, so stage_start forgets what was made and the next update makes it again.
-- Taking the boots off withdraws exactly what this script made: hod.withdraw puts back what was there before (other
-- items' modifiers on the same stats keep working), and hod.body_override(p) with no options clears the tint.

local S = hod.data("settings")
local PLODDERS = hod.item("plodders")   -- the mod's item (its "id" in hodmod.json): a value, compared with ==
assert(PLODDERS, "items: plodders, the boots")
local WEARER = type(S.character) == "string" and hod.character(S.character)
assert(WEARER, "settings: character, the name of who the boots are for (\"game:character/soma\")")
assert(type(S.jump_height) == "number" and S.jump_height > 0 and S.jump_height <= 4, "settings: jump_height 0..4")
assert(type(S.stat_change) == "number", "settings: stat_change")
assert(type(S.rainbow_seconds) == "number" and S.rainbow_seconds >= 0.1 and S.rainbow_seconds <= 60,
       "settings: rainbow_seconds 0.1..60")

-- "jump" scales the take-off speed in percent; the height goes with the square of the speed, so half the height is
-- sqrt(0.5) of the speed (about 71 %)
local JUMP_SCALE = math.sqrt(S.jump_height)

local RAINBOW = {period = S.rainbow_seconds}
for i, c in ipairs(S.rainbow) do
  RAINBOW[i] = math.tointeger(tonumber(c))
  assert(RAINBOW[i] and RAINBOW[i] >= 0 and RAINBOW[i] <= 0xFFFFFF, "settings: rainbow, colours \"0xRRGGBB\"")
end
assert(#RAINBOW >= 1 and #RAINBOW <= 8, "settings: rainbow, 1..8 colours")

local function wearing(p)
  for slot = 0, 14 do
    if hod.get(p, "equip." .. slot) == PLODDERS then return true end
  end
  return false
end

local made = {}   -- player index -> the modifier handles the boots made for that player

hod.on("stage_start", function() made = {} end)   -- (the engine dropped last stage's rules)

hod.on("after_update", function(p, dt)
  local key = p.index
  local on = p.character == WEARER and wearing(p)
  if on and not made[key] then
    local h = {hod.modifier{player = p, stat = "jump", scale = JUMP_SCALE}}
    for _, stat in ipairs(S.stats) do
      h[#h + 1] = hod.modifier{player = p, stat = stat, add = S.stat_change}
    end
    made[key] = h
    hod.body_override(p, {tint = RAINBOW})   -- the engine cycles the colours itself (no per-frame call)
    hod.log("info", "Prismatic Plodders on: jump x" .. string.format("%.2f", JUMP_SCALE) .. ", stats " .. S.stat_change)
  elseif not on and made[key] then
    for _, h in ipairs(made[key]) do hod.withdraw(h) end
    made[key] = nil
    hod.body_override(p)   -- (no options: this mod's override for p is cleared, the game's colours are back)
    hod.log("info", "Prismatic Plodders off")
  end
end)
