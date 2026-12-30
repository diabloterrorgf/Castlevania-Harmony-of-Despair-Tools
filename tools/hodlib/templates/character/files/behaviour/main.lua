-- {{title}}: a starter character script (made by hodtools new). The character's own logic goes here. Players are
-- objects you reach with hod.players() and events' first argument; p.character is who a player plays, a value.
-- Starter behaviour: a little healing after each revive, and a log line at the start of every stage.

local HERO = hod.character("hero")   -- the mod's character (its "id" in hodmod.json), compared with ==
assert(HERO, "characters: hero")

local function mine(p) return p.character == HERO end

hod.on("revive", function(p)
  if mine(p) then hod.heal(p, 50) end
end)

hod.on("stage_start", function()
  for _, p in ipairs(hod.players()) do
    if mine(p) then hod.log("info", "{{id}}: the character is in this stage") end
  end
end)
