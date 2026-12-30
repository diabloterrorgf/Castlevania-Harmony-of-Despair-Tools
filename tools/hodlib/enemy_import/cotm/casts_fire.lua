-- Two kinds of fire: small flames around itself that shoot off on their own ways, or big ones all over the screen that fly at you
local function small(me, k, wait)
  me:shoot_later("fire small", wait, {speed = SMALL_SPEED, angle = SMALL_WAYS[k] + 180, x = -SMALL_AT[2 * k - 1], y = SMALL_AT[2 * k]})
end

local function big(me, k, wait)
  local x, y = ahead_of_you(me) + HALF_SCREEN - BIG_AT[2 * k - 1], your_feet(me) - FLOOR + BIG_AT[2 * k]
  if in_reach(x, y) then me:shoot_later("fire 1", wait, {x = x, y = y}) end
end

spells = {small, big}
