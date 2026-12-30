-- It swings its sword a few times, each time at any of three heights, and turns to you before each swing.
-- Each swing leaves a dark ball in the air: a warning first, then it shoots off.
local SWINGS = {
  {"swing_low", LOW_FOR, LOW_X, LOW_Y, 0},
  {"swing", MIDDLE_FOR, MIDDLE_X, MIDDLE_Y, 0},
  {"swing_high", HIGH_FOR, HIGH_X, HIGH_Y, HIGH_RISE},
}

enemy.states.attack = function(me)
  for _ = 1, me:random_int(SWINGS_MIN, SWINGS_MAX) do
    local swing, swing_for, x, y, rise = table.unpack(SWINGS[me:random_int(1, 3)])
    me:face("player")
    me:play(swing)
    me:wait(swing_for)
    me:shoot("dark 1", {speed = 0, x = x, y = y})
    me:wait(WARN_FOR)
    me:shoot("dark", {speed = math.sqrt(DARK_SPEED * DARK_SPEED + rise * rise), angle = math.deg(math.atan(rise, DARK_SPEED)), x = x, y = y})
  end
  return "march"
end
