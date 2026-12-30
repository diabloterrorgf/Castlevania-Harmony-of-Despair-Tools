-- Three whirlwinds beside it: one flies at you, the others come round from both sides
local WINDS = {"wind", "wind 2", "wind 3"}

spells = {function(me, k, wait)
  me:shoot_later(WINDS[k], wait, {x = -WIND_AT[2 * k - 1], y = WIND_AT[2 * k]})
end}
