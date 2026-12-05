-- Charlotte: Jonathan's leftover jump kick (built-in mod).
-- Her module still holds the jump kick every character has (TryJumpKick, state 22), switched off: its "may this
-- character kick" answer is 0 for her. hod.modifier stat "can_kick" (spec "Equipment moves 2") starts from that 0;
-- add = 1 lets her kick. Her kick's two motions (45 straight down, 46 diagonal) still name Jonathan's animation
-- numbers; the mod's "motions" (in hodmod.json, not here) give them her own kick frames, which the Mod Loader adds
-- to her sprite file from the player's own copy.
-- Every copy of every player (local and remote) gets its own modifier. A modifier made after the mod's load is a
-- stage rule (dropped when the stage ends): made again in each stage.

local CHARLOTTE = 7   -- the character id the game runs her as (her module's id function; p.character)

local made = {}       -- player handle -> the modifier, or false for another character

hod.on("stage_start", function() made = {} end)

hod.on("before_update", function(p)
  local c = made[p] == nil and p.character   -- (nil while it can't be read: asked again next update)
  if c then
    made[p] = c == CHARLOTTE and hod.modifier{player = p, stat = "can_kick", add = 1} or false
  end
end)
