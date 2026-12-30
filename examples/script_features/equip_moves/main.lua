-- Example: movement changes that follow a worn item (jump, air jumps, backdash, dive kick).
--
-- Watch for two engine rules (spec "Equipment moves"):
--  * the "equip" event fires only for a CHANGE: an item already worn when a stage starts sends nothing;
--  * a modifier made after the mod's load is a stage rule: the engine drops it when the stage clears.
-- So a modifier made only in an "equip" handler is gone in the next stage. This script checks what is worn in
-- after_update instead, and withdraws exactly what it made when the item comes off.

local BOOTS = hod.item("boots")   -- the mod's item (its "id" in hodmod.json): a value, compared with ==
assert(BOOTS, "items: boots")

local function wearing(p, item)
  for slot = 0, 14 do
    if hod.get(p, "equip." .. slot) == item then return true end
  end
  return false
end

local made = {}   -- player index -> the modifier handles this item made

hod.on("stage_start", function() made = {} end)   -- the engine dropped last stage's modifiers

hod.on("after_update", function(p, dt)
  local key, on = p.index, wearing(p, BOOTS)
  if on and not made[key] then
    made[key] = {
      hod.modifier{player = p, stat = "jump",      scale = 1.25},  -- percent of the take-off speed: about 1.5x the height
      hod.modifier{player = p, stat = "air_jumps", add = 1},       -- a count (native 1, held at 0-3): a triple jump
      hod.modifier{player = p, stat = "backdash",  scale = 1.5},   -- percent: the ground backdash 1.5x as fast and far
      hod.modifier{player = p, stat = "kick",      scale = 1.5},   -- percent (10-400): the dive kick, angle kept
    }
  elseif not on and made[key] then
    for _, h in ipairs(made[key]) do hod.withdraw(h) end   -- puts back exactly what was there; nothing to save
    made[key] = nil
  end
end)
