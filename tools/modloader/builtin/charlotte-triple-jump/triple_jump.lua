-- Charlotte: triple jump (built-in mod; idea: Dana, danacrysalis, from the HarmonyRecomp Discord).
-- Every Charlotte gets one more air jump: hod.modifier stat "air_jumps" (spec "Equipment moves"), which starts from
-- her own count (1) and is held at 0-3 by the engine. The engine counts her air-jump state's enters since the last
-- landing and frees the game's air-jump byte while the count is below 2; the game's own rules stay: landing, a new
-- jump and the kick's bounce give the jumps back, and in water every swim stroke does (the count starts again there).
-- Every copy of every player (local and remote) gets its own modifier, so each machine counts the same way.
-- A modifier made after the mod's load is a stage rule (dropped when the stage ends): made again in each stage.

local CHARLOTTE = 7   -- the character id the game runs her as (her module's id function; p.character)

local made = {}       -- player handle -> the modifier, or false for another character

hod.on("stage_start", function() made = {} end)

hod.on("before_update", function(p)   -- (before her update: the modifier holds this frame already)
  local c = made[p] == nil and p.character   -- (nil while it can't be read: asked again next update)
  if c then
    made[p] = c == CHARLOTTE and hod.modifier{player = p, stat = "air_jumps", add = 1} or false
  end
end)
