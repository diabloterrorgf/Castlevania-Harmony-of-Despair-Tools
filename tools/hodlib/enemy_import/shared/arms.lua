
local ARM_ROOT, ARM_DOWN = 6, 2                      -- pixels: where its two arms begin, to both sides of its point and below it
local ARM_JOINTS, ARM_JOINT = 10, 4                  -- an arm has so many joints, each so many pixels long. The first is hidden by its body
local ARM_WAVE, ARM_LAP = 25.3, 128 / 60             -- degrees, seconds: waves run down its arms as it flies
local ARM_UP = 22.5                                  -- degrees: how far each joint is bent when it holds its arms up
local HAND, HAND_LAP = 8, 48 / 60                    -- from this joint on it is the hand, which opens and closes, in seconds

-- How far joint n is bent against the one above it while it flies
local function arm_wave(n, clock)
  return ARM_WAVE * math.sin(2 * math.pi * (clock / ARM_LAP + (n - 2) / 16))
end

-- The same, so many seconds after it stopped waving
local function arm_waved(me, n, ago)
  return arm_wave(n, (me.waves or me.clock) - ago)
end

-- Lays both arms, the same on both sides. In every frame of every state. bend(n): how far joint n is bent outwards, in degrees; left out: as it flies
local function arms(me, bend)
  me.waves = (me.waves or me.clock) + me:frame_time()                    -- (a clock of its own: it goes on where nobody is near)
  local lap = me.waves / HAND_LAP % 1
  local open = 1 + math.floor(8 * math.min(lap, 1 - lap) + 0.5)
  local x, y, way = 0, ARM_DOWN, 90
  for n = 1, ARM_JOINTS do
    if n > 1 then way = way + (bend and bend(n) or arm_waved(me, n, 0)) end
    local to_x, to_y = x + ARM_JOINT * math.cos(math.rad(way)), y + ARM_JOINT * math.sin(math.rad(way))
    if n > 1 then
      local left, right = n - 1, n - 1 + ARM_JOINTS - 1
      local name = n < HAND and "arm" or "hand" .. open
      me:part_play("arm", left, name .. "_l_" .. n)  -- (the left one is the right one's mirror picture, laid the other way round)
      me:part_move("arm", left, -ARM_ROOT + (x + to_x) / 2, (y + to_y) / 2, way - 180)
      me:part_show("arm", left, true)                -- (in every frame: a word of the PC that decides may just have hidden them)
      me:part_play("arm", right, name .. "_" .. n)
      me:part_move("arm", right, ARM_ROOT - (x + to_x) / 2, (y + to_y) / 2, 180 - way)
      me:part_show("arm", right, true)
    end
    x, y = to_x, to_y
  end
end
