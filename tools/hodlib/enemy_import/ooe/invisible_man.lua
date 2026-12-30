-- Stands and taps its foot, then runs at you and kicks, or leaps up and dives down on you foot first
-- It turns round only between its moves: when it has run past you, or landed, its back is open.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, rise = 0, awake = false}
enemy.first = "stand"

local function shown(me, picture, percent)           -- all but invisible; it can be made out only while it strikes
  show(me, picture)
  me:opacity(percent or HARDLY_SEEN)
end

local function go(me, speed)
  if speed <= 0 or me:wall_ahead() or me:ledge_ahead() then me:stop() else me:walk_forward(speed) end
end

local function near(me)
  return math.abs(me:dx("player")) < NEAR
end

enemy.states.stand = {
  on_enter = function(me)
    me:stop()
    shown(me, "stand")
    if me.waits_over and not me.awake then           -- it sheds its clothes, once
      me.awake = true
      me:sound("SAR_EN_INVIS_FUKU")
    end
    if me.waits_over then me:sound("STRM_EN_INVIS_V01") end      -- it mutters: that tells you where it is
    me.rise = TAP                                    -- (when it looks where you are again)
  end,
  each_frame = function(me)
    local t = me:time_in_state()
    if t < me.rise then return end
    me:face("player")
    me.rise = me.rise + TAP
    if t <= STANDS_FOR and not me:hard_mode() then return end
    if near(me) then return "kick" end
    if me:chance(RUNS) then return "run" end
    return "crouch"
  end,
}

enemy.states.run = {
  on_enter = function(me) shown(me, "run") end,
  each_frame = function(me)
    go(me, RUN_SPEED)
    if me:time_in_state() < RUN_LAP then return end
    if not me:facing_player() or me:wall_ahead() or me:ledge_ahead() then return "stand" end
    if not near(me) then return "run" end
    if me:chance(KICKS) then return "kick" end
    return "stand"
  end,
}

enemy.states.kick = {
  on_enter = function(me) shown(me, "kick", SEEN) end,
  each_frame = function(me)
    local t = me:time_in_state()
    go(me, KICK_SPEED * (1 - math.sin(math.pi / 2 * math.min(1, t / KICK_FOR))))
    if t >= KICK_FOR then return "stand" end
  end,
}

enemy.states.crouch = {
  on_enter = function(me)
    me:stop()
    shown(me, "crouch")
    me.side = me:facing_player() == (me:dx("player") > 0) and 1 or -1            -- the way it looks: 1 right, -1 left
  end,
  each_frame = function(me)
    if me:time_in_state() >= CROUCH_FOR then return "leap" end
  end,
}

enemy.states.leap = {
  on_enter = function(me)
    me:gravity(false)
    shown(me, "leap")
    me.rise = LEAP_RISE
  end,
  each_frame = function(me)
    me:velocity(me.side * LEAP_SPEED, -me.rise)
    me.rise = me.rise - FALL * me:frame_time()
    if me.rise <= SLOW_RISE then return "aim" end
  end,
}

enemy.states.aim = {                                 -- it hangs at the top for a moment
  on_enter = function(me) shown(me, "aim") end,
  each_frame = function(me)
    me:velocity(me.side * LEAP_SPEED, -math.max(0, me.rise))
    me.rise = me.rise - FALL * me:frame_time()
    if me:time_in_state() >= AIM_FOR then return "dive" end
  end,
}

enemy.states.dive = {
  on_enter = function(me)
    shown(me, "dive", SEEN)
    me:velocity(me.side * DIVE_SPEED, DIVE_FALL)
  end,
  each_frame = function(me)
    if me:on_ground() and me:time_in_state() > 0 then return "land" end
    me:velocity(me.side * DIVE_SPEED, DIVE_FALL)
  end,
}

enemy.states.land = {
  on_enter = function(me)
    me:gravity(true)
    shown(me, "land")
  end,
  each_frame = function(me)
    local t = me:time_in_state()
    go(me, LAND_SPEED * (1 - math.sin(math.pi / 2 * math.min(1, t / LAND_FOR))))
    if t >= LAND_FOR then return "stand" end
  end,
}
