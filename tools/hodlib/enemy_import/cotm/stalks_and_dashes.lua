-- Stalks you from a distance, then dashes in, slashes and springs away
-- It backs off when you come close. After a few steps it crouches: that is the moment to get out of its way.
local enemy = hod.enemy("enemy")

enemy.values = {steps = 0, way = 1, rise = 0, side = -1}
enemy.first = "stalk"

local function your_feet(me)                         -- how far below it your feet are (you are seen at the middle of your body)
  return me:dy("player") + 20
end

local function too_near(me)
  return math.abs(me:dx("player")) <= TOO_NEAR_X and math.abs(your_feet(me) - 15) <= TOO_NEAR_Y      -- (seen from 15 pixels below its feet: three cells down is too far)
end

local function side(me)                              -- where it looks: 1 right, -1 left; as before while you are exactly above or below it
  local x = me:dx("player")
  if x ~= 0 then me.side = me:facing_player() == (x > 0) and 1 or -1 end
  return me.side
end

local function edge_behind(me)                       -- does the floor end at its back? (it can only look ahead)
  me:turn()
  local edge = me:ledge_ahead()
  me:turn()
  return edge
end

local function wall_behind(me)
  me:turn()
  local wall = me:wall_ahead()
  me:turn()
  return wall
end

enemy.states.stalk = {
  on_enter = function(me)
    me:gravity(true)
    me:face("player")
    me.steps = me.steps + 1                          -- (a leap away counts as one, so it never does only that)
    if me.steps > STEPS then return "crouch" end
    if too_near(me) and not wall_behind(me) and not edge_behind(me) then return "leap" end
    me:play("walk")
    me.way = math.abs(me:dx("player")) > KEEP_AWAY and 1 or -1   -- towards you, or back
  end,
  each_frame = function(me)
    local way = side(me)
    if me.way > 0 and me:ledge_ahead() or me.way < 0 and edge_behind(me) then me:stop() else me:velocity(way * me.way * STALK_SPEED, me:vy()) end
    if me:time_in_state() >= STEP_FOR then return "stalk" end
  end,
}

enemy.states.crouch = function(me)
  me.steps = 0
  me:stop()
  me:play("crouch")
  me:wait(CROUCH_FOR)
  return "dash"
end

enemy.states.dash = {
  on_enter = function(me) me:play("dash") end,
  each_frame = function(me)
    side(me)
    if math.abs(me:dx("player")) <= DASH_ENDS or not me:facing_player() or me:wall_ahead() or me:ledge_ahead() or me:time_in_state() >= DASH_FOR then return "slash" end
    me:walk_forward(DASH_SPEED)
  end,
}

enemy.states.slash = function(me)
  me:stop()
  me:play("slash")
  me:wait(SLASH_FOR)
  return "leap"
end

enemy.states.leap = {
  on_enter = function(me)
    me:play("leap")
    me:gravity(false)                                -- it falls as in its own game
    me.rise = LEAP_RISE
  end,
  each_frame = function(me)
    if me:time_in_state() > 0.1 and me.rise < 0 and me:on_ground() then
      me:stop()
      return "stalk"
    end
    me:velocity(-side(me) * LEAP_SPEED, -me.rise)
    me.rise = me.rise - FALL * me:frame_time()
  end,
}
