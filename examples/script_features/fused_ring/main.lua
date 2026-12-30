-- Example: one ring with two of the game's own ring abilities (spec "Equipment abilities").
--
-- The ring is a copy of the Thief Ring (its LCK +10 kept) with its own ability cleared (hodmod.json: "set" ability and
-- ability_value 0), so all of its abilities come from here:
--   ability.thief_ring  (id 14) the drop roll's ring count: each count boosts every item drop chance; chests count it too
--   ability.master_ring (id 12) the mastery boost
-- A grant goes into the game's own equipment sum, by the game's rule for that id, so it stacks with what the player
-- wears: this ring plus a real Thief Ring counts as two Thief Rings (counts are whole numbers, at most 6; chests stop
-- at 2, as for worn rings). Any id 1-43 works, and other names are in the spec's table (spiked_boots, combo_boots, ...).
--
-- The same pattern as "Equipment moves": check what is worn in after_update (an item already worn when a stage starts
-- sends no "equip" event), forget the handles at stage_start (modifiers made after the load are stage rules), and
-- withdraw exactly what this script made when the ring comes off. The engine has the game sum the equipment again
-- whenever the grants change, so the totals rise and fall at once.

local RING = hod.item("ring")   -- the mod's item (its "id" in hodmod.json): a value, compared with ==
assert(RING, "items: ring")

local GRANTS = {
  {stat = "ability.thief_ring", add = 1},
  {stat = "ability.master_ring", add = 1},
}

local function wearing(p)
  for slot = 0, 14 do
    if hod.get(p, "equip." .. slot) == RING then return true end
  end
  return false
end

local made = {}   -- player index -> the handles the ring made for that player

hod.on("stage_start", function() made = {} end)   -- (the engine dropped last stage's rules)

hod.on("after_update", function(p, dt)
  local key, on = p.index, wearing(p)
  if on and not made[key] then
    local h = {}
    for _, g in ipairs(GRANTS) do
      h[#h + 1] = hod.modifier{player = p, stat = g.stat, add = g.add}
    end
    made[key] = h
  elseif not on and made[key] then
    for _, h in ipairs(made[key]) do hod.withdraw(h) end
    made[key] = nil
  end
end)
