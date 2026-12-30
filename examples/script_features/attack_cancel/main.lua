-- Example: drop a hit with the "attack" and "hurt" answers.
-- Rule used here: a player with less than 10 MP deals no whip damage and no native sub-weapon damage.
--
-- "attack": the answer {cancel = true} drops the player's own native hit (a whip: its damage only) and ends the chain.
--   Limit: the hit still touches breakables and gimmicks, and an enemy may still flinch or make a sound.
-- "hurt": a native sub-weapon does NOT go through "attack". Its damage reaches "hurt", whose sixth argument `by` is
--   the player behind the source (nil if none). Register this handler WITHOUT a character filter: a filter matches
--   the target's character, so an enemy target would never reach it. For an enemy target {cancel = true} gives damage 0.

local MIN_MP = 10

hod.on("attack", function(p, hit)
  if hod.get(p, "mp") < MIN_MP then return {cancel = true} end
end)

hod.on("hurt", function(target, source, amount, elements, status, by)
  if by ~= nil and hod.get(by, "mp") < MIN_MP then return {cancel = true} end
end)
