-- Stands and throws bones
-- It looks at you and throws a bone every 2 seconds, when you are near enough.
local enemy = hod.enemy("enemy")
local NEAR = 250                -- pixels: how close you must be

enemy.states.stand = function(me)
  me:stop()
  me:face("player")
  if me:distance("player") < NEAR and me:every(2) then
    me:shoot("bone", {speed = 180, angle = 30})   -- pixels a second; degrees up
  end
end
