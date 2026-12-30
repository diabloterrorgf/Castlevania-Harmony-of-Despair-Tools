-- Shuffles to and fro without looking at you, and turns only at walls and edges
-- Its touch hurts more than its bones look: jump over it.
local enemy = hod.enemy("enemy")

enemy.first = "walk"

local function steps(me, from, lasts)                -- how fast it goes in a step that began then: quick at first, then none
  local t = me:time_in_state() - from + 0.001
  if t < 0 or t > lasts then return 0 end
  return STEP_SPEED * math.cos(math.pi / 2 * t / lasts)
end

enemy.states.walk = {
  on_enter = function(me) show(me, "walk") end,
  each_frame = function(me)
    local free, speed = way_on(me), math.max(steps(me, STEP_1, STEP_1_FOR), steps(me, STEP_2, STEP_2_FOR))
    if speed <= 1 or not free then me:stop() else me:walk_forward(speed) end
    if me:time_in_state() >= WALK_FOR then return "walk" end
  end,
}
