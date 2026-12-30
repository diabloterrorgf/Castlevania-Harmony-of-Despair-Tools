-- A boss with two phases
-- It walks at you and fires. Below half of its HP it gets angry: faster, and three shots at once.
local enemy = hod.enemy("enemy")

enemy.first = "calm"
enemy.values = {volleys = 0}            -- a value of its own, me.volleys, and what it starts as

local function fan(me, speed)           -- a helper: three shots, one up, one straight, one down
  for i = -1, 1 do
    me:shoot("fireball", {speed = speed, angle = 25 * i})
  end
end

enemy.states.calm = function(me)
  me:walk_toward("player", 30)
  if me:every(3) then
    me:shoot("fireball", {speed = 120})
  end
  if me:hp_percent() < 50 then
    return "roar"
  end
end

enemy.states.roar = function(me)
  me:stop()
  me:say("!!")
  me:wait(1)
  return "angry"
end

enemy.states.angry = function(me)
  me:walk_toward("player", 60)
  if me:every(1.5) then
    fan(me, 180)
    me.volleys = me.volleys + 1
  end
  if me.volleys >= 3 then               -- after three volleys it needs a rest
    me.volleys = 0
    return "tired"
  end
end

enemy.states.tired = function(me)
  me:stop()
  me:wait(2)
  return "angry"
end
