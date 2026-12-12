-- {{title}}: a starter character script (made by hodtools new). It runs for the character on Simon's host; the
-- character's own logic goes here. Players are objects you reach with hod.players() and events' first argument;
-- p.character is the character's game id (the seat the Mod Loader gave it at this start: hod.data("characters")).
-- Starter behaviour: a little healing after each revive, and a log line at the start of every stage.

local CH = hod.data("characters")   -- the start's ids for the mod's characters: CH.hero.id, .bit, .index, .base, .uuid
assert(CH.hero and math.type(CH.hero.id) == "integer", "characters: hero")

local function mine(p) return p.character == CH.hero.id end

hod.on("revive", function(p)
  if mine(p) then hod.heal(p, 50) end
end)

hod.on("stage_start", function()
  for _, p in ipairs(hod.players()) do
    if mine(p) then hod.log("info", "{{id}}: the character is in this stage") end
  end
end)
