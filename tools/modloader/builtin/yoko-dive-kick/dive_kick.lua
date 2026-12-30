-- Yoko: dive kick (built-in mod, version 3; Charlotte's dive kick script for Yoko).
-- Her module (official DLC package 14) holds the jump kick every character has (TryJumpKick, state 22), switched off:
-- its "may this character kick" answer is 0 for her. hod.modifier stat "can_kick" (spec "Equipment moves 2") starts
-- from that 0; add = 1 lets her kick. Her kick's two motions (45 straight down, 46 diagonal) name two of her own
-- animations (22 standing, 21 a crouching attack); the mod's "motions" (in hodmod.json, not here) give them her
-- kick frames, which the Mod Loader adds to her sprite file from the player's own copy.
-- Every copy of every player (local and remote) gets its own modifier. A modifier made after the mod's load is a
-- stage rule (dropped when the stage ends): made again in each stage. The same script runs on the HoD proxy and on
-- OpenHoD (no memory write on either: OPENHOD_GAME_API.md section 7a).

local YOKO = 8   -- the character id the game runs her as (her module's id function; p.character)

local made = {}  -- player handle -> the modifier, or false for another character

hod.on("stage_start", function() made = {} end)

hod.on("before_update", function(p)
  local c = made[p] == nil and p.character   -- (nil while it can't be read: asked again next update)
  if c then
    made[p] = c == YOKO and hod.modifier{player = p, stat = "can_kick", add = 1} or false
  end
end)
