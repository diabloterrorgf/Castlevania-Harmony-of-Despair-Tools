-- Hops toward you
-- Small hops, and now and then a big one.
local enemy = hod.enemy("enemy")

enemy.first = "rest"

enemy.states.rest = function(me)
  me:stop()
  me:face("player")
  me:wait(me:random(0.4, 1))            -- some time between 0.4 and 1 second
  return "hop"
end

enemy.states.hop = function(me)
  me:walk_forward(80)
  if me:chance(25) then                 -- one time in four
    me:jump(90)                         -- pixels high
  else
    me:jump(35)
  end
  me:wait(0.1)                          -- so that it has left the ground
  return "in_the_air"
end

enemy.states.in_the_air = function(me)
  if me:on_ground() then
    return "rest"
  end
end
