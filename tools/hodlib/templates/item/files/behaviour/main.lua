-- {{title}}: a starter item script (made by hodtools new). While a player wears the boots, ATK goes up.
-- Pattern (HODMOD_REFERENCE_FOR_AI.md, "Equipment effects"): check what is worn in after_update, not only in an
-- "equip" handler. "equip" fires only for a CHANGE (boots already worn when a stage starts send nothing), and rules made
-- after load are dropped when a stage ends, so stage_start forgets them and the next update makes them again.

local S = hod.data("settings")
local IT = hod.data("items")   -- this start's numbers for the mod's item_slots (the Mod Loader writes them)
local BOOTS = IT.boots and IT.boots.id
assert(math.type(BOOTS) == "integer", "items: boots, the item's game id")
assert(type(S.atk_bonus) == "number", "settings: atk_bonus")

local function wearing(p)
  for slot = 0, 14 do
    if hod.get(p, "equip." .. slot) == BOOTS then return true end
  end
  return false
end

local made = {}   -- player index -> the handle of the modifier made for that player

hod.on("stage_start", function() made = {} end)

hod.on("after_update", function(p, dt)
  local key = p.index
  local on = wearing(p)
  if on and not made[key] then
    made[key] = hod.modifier{player = p, stat = "atk", add = S.atk_bonus}
  elseif not on and made[key] then
    hod.withdraw(made[key])   -- puts back exactly what was there before
    made[key] = nil
  end
end)
