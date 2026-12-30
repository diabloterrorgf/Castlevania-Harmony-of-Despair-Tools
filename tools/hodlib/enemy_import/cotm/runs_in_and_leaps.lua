-- Waits until you come near, runs at you, crouches, then shoots forward in one long flat leap
-- The crouch is the warning. The leap goes straight past you: jump over it, and hit it while it gets its breath back.
local enemy = hod.enemy("enemy")

enemy.values = {rise = 0, fast = 0, side = -1}
enemy.first = "stand"

local function how_far(me)                           -- in a straight line to your feet (you are seen at the middle of your body)
  local x, y = me:dx("player"), me:dy("player") + 20
  return math.sqrt(x * x + y * y)
end

local function side(me)                              -- where it looks: 1 right, -1 left; as before while you are exactly above or below it
  local x = me:dx("player")
  if x ~= 0 then me.side = me:facing_player() == (x > 0) and 1 or -1 end
  return me.side
end

enemy.states.stand = {
  on_enter = function(me)
    me:gravity(true)
    me:stop()
    me:play("stand")
  end,
  each_frame = function(me)
    me:face("player")
    side(me)
    if how_far(me) <= SEES then return "run" end
  end,
}

enemy.states.run = {
  on_enter = function(me) me:play("run") end,
  each_frame = function(me)
    local far = how_far(me)
    side(me)
    if far <= LEAP_FROM then return "crouch" end
    if far > LOSES_YOU then return "rest" end
    if me:wall_ahead() or me:ledge_ahead() then me:stop() else me:walk_forward(RUN_SPEED) end      -- (there it runs on the spot until it can leap at you)
  end,
}

enemy.states.crouch = function(me)
  me:stop()
  me:play("crouch")
  me:wait(CROUCH_FOR)
  return "leap"
end

enemy.states.leap = {
  on_enter = function(me)
    me:play("leap")
    me:gravity(false)                                -- it falls as in its own game
    me.rise, me.fast = LEAP_RISE, LEAP_SPEED
  end,
  each_frame = function(me)
    if me:time_in_state() > 0.1 and me.rise < 0 and me:on_ground() then return "land" end
    if me.fast > 0 and me:wall_ahead() then me.rise, me.fast = 0, 0 end    -- against a wall: it drops down
    me:velocity(side(me) * me.fast, -me.rise)
    me.rise = me.rise - FALL * me:frame_time()
  end,
}

enemy.states.land = function(me)
  me:gravity(true)
  me:stop()
  me:play("crouch")
  me:wait(CROUCH_FOR)
  return "rest"
end

enemy.states.rest = function(me)
  me:stop()
  me:play("stand")
  me:wait(REST_FOR)
  return "stand"
end
