-- Notices you and chases
-- It walks up and down, stops when it sees you, runs after you, and gives up when you get away.
local enemy = hod.enemy("enemy")
local WALK_SPEED, RUN_SPEED = 30, 90    -- pixels a second
local SEES, LOSES = 160, 300            -- pixels

enemy.first = "patrol"                  -- the state it begins with

enemy.states.patrol = function(me)
  me:patrol(WALK_SPEED)
  if me:distance("player") < SEES then
    return "notice"                     -- "return" goes to another state
  end
end

enemy.states.notice = function(me)
  me:stop()
  me:face("player")
  me:say("!")                           -- shown in this preview only
  me:wait(0.5)                          -- half a second
  return "chase"
end

enemy.states.chase = function(me)       -- runs again and again, 60 times a second, until a "return"
  me:walk_toward("player", RUN_SPEED)
  if me:distance("player") > LOSES or me:ledge_ahead() then
    return "patrol"
  end
end
