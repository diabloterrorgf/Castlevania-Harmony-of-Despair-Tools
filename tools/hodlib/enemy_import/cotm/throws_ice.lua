-- It waits, then strikes twice, high and low. Each time it holds its weapon out for a moment and sends ice straight ahead.
local function strike(me, swing, swing_for, throw, throw_for, height)
  me:play(swing)
  me:wait(swing_for)
  me:play(throw)
  me:shoot("ice", {speed = ICE_SPEED, x = ICE_AHEAD, y = height})
  me:wait(throw_for)
end

enemy.states.attack = function(me)
  me:wait(READY)
  strike(me, "swing", SWING_FOR, "throw", THROW_FOR, ICE_HIGH)
  strike(me, "swing_low", SWING_LOW_FOR, "throw_low", THROW_LOW_FOR, ICE_LOW)
  return "march"
end
