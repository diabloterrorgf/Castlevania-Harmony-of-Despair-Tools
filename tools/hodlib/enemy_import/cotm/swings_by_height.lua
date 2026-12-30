local function your_feet(me)                         -- how far below it your feet are (you are seen at the middle of your body)
  return me:dy("player") + 20
end

local function height_of(me)                         -- you are clearly above it, clearly below it, or neither
  local up = math.deg(math.atan(-your_feet(me) - 0.5, math.abs(me:dx("player"))))   -- (it stands half a pixel higher: low when you are inside it)
  return up > 22.5 and "high" or up < -22.5 and "low" or "middle"
end

local SWINGS = {
  low = {"swing_low", LOW_FOR, "holy", LOW_X, LOW_Y, "holy 3", LOW_BEAM_X, LOW_BEAM_Y, LOW_BEAM_FAST, LOW_BEAM_DOWN},
  middle = {"swing", MIDDLE_FOR, "holy 1", MIDDLE_X, MIDDLE_Y, "holy 4", MIDDLE_BEAM_X, MIDDLE_BEAM_Y, MIDDLE_BEAM_FAST, MIDDLE_BEAM_DOWN},
  high = {"swing_high", HIGH_FOR, "holy 2", HIGH_X, HIGH_Y, "holy 5", HIGH_BEAM_X, HIGH_BEAM_Y, HIGH_BEAM_FAST, HIGH_BEAM_DOWN},
}

-- It swings its sword at the height you are at. A light stands there for a moment, then a beam flies out of it.
enemy.states.attack = function(me)
  local swing, swing_for, light, x, y, beam, beam_x, beam_y, fast, down = table.unpack(SWINGS[height_of(me)])
  me:play(swing)
  me:wait(swing_for)
  me:shoot(light, {speed = 0, x = x, y = y})
  me:wait(BEAM_AFTER)
  me:shoot(beam, {speed = math.sqrt(fast * fast + down * down), angle = math.deg(math.atan(-down, fast)), x = x + beam_x, y = y + beam_y})
  me:wait(REST)
  return "march"
end
