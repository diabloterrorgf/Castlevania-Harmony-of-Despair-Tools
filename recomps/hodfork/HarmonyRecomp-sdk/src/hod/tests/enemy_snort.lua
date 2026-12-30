-- Snort: paces its spot, notices a player on its floor, squeals, chases, bites, pauses, goes home.
-- (tools/hodlib/scratch/m3.py has the same enemy in the old AI language; test_bh_enemyscript.cpp runs both side by side)
local boar = hod.enemy("snort")

local WALK_SPEED, RUN_SPEED, TROT_SPEED = 36, 96, 48   -- pixels a second
local NOTICES, NOTICES_AGAIN, LOSES_SIGHT = 160, 120, 260   -- pixels to the player
local BITE_REACH, PATCH, TERRITORY = 30, 96, 320
local SAME_FLOOR, SAME_FLOOR_WHILE_RUNNING = 48, 64

local function intruder(me, how_near)
  return me:distance("player") < how_near and math.abs(me:dy("player")) < SAME_FLOOR
end

local function player_got_away(me)
  return me:distance("player") > LOSES_SIGHT or math.abs(me:dx("home")) > TERRITORY
      or math.abs(me:dy("player")) > SAME_FLOOR_WHILE_RUNNING
end

boar.first = "patrol"

boar.states.patrol = {
  on_enter = function(me) me:play("walk") end,
  each_frame = function(me)
    me:patrol(WALK_SPEED)
    if me:dx("home") > PATCH then me:face("right") end
    if me:dx("home") < -PATCH then me:face("left") end
    if intruder(me, NOTICES) then return "notice" end
  end,
}

boar.states.notice = function(me)
  me:stop()
  me:face("player")
  me:play("alert")
  me:say("!")
  me:wait(0.5)
  return "chase"
end

boar.states.chase = {
  on_enter = function(me) me:play("run") end,
  each_frame = function(me)
    me:walk_toward("player", RUN_SPEED)
    if me:distance("player") < BITE_REACH then return "bite" end
    if player_got_away(me) or me:wall_ahead() or me:ledge_ahead() then return "rest" end
  end,
}

boar.states.bite = function(me)
  me:stop()
  me:face("player")
  me:attack("bite")
  me:wait(0.6)
  return "rest"
end

boar.states.rest = function(me)
  me:stop()
  me:play("stand")
  me:wait(1)
  return "decide"
end

boar.states.decide = function(me)
  if intruder(me, NOTICES) then
    if not me:wall_ahead() and not me:ledge_ahead() then return "chase" end
    me:face("player")
    me:wait(0.5)
    return "decide"
  end
  return "home"
end

boar.states.home = {
  on_enter = function(me) me:play("walk") end,
  each_frame = function(me)
    me:go_home(TROT_SPEED)
    if intruder(me, NOTICES_AGAIN) then return "notice" end
    if math.abs(me:dx("home")) < 4 then return "patrol" end
  end,
}
