-- Ice appears around you and falls slantwise, each piece as fast as it likes
spells = {function(me, k, wait)
  local x, y = ahead_of_you(me) - ICE_AT[2 * k - 1], your_feet(me) + ICE_AT[2 * k]
  if in_reach(x, y) then me:shoot_later("ice 1", wait, {speed = ICE_SPEED[k], angle = ICE_ANGLE, x = x, y = y}) end
end}
