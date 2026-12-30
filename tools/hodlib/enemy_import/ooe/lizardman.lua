-- Waits behind its shield, comes up to you in short steps, runs when you are far, and slashes with its tail low behind it
-- It draws back before the slash: jump then. After a run it slides past and stands with its back open.
local enemy = hod.enemy("enemy")

enemy.values = {shakes = 0, awake = false}
enemy.first = "wait"

local function clock(me)                             -- how long it has done this, 0 in the first frame of it
  return me:time_in_state() - me:frame_time() + 0.0001
end

local function away(me)
  return math.abs(me:dx("player"))
end

local function go(me, speed)
  if speed <= 0 or me:wall_ahead() or me:ledge_ahead() then me:stop() else me:walk_forward(speed) end
end

enemy.states.wait = {
  on_enter = function(me)
    me:stop()
    show(me, "wait")
  end,
  each_frame = function(me)
    me:face("player")
    if me:was_hit() then return "wake" end
    if me:time_in_state() < WAIT_LAP then return end
    local y = me:dy("player") + 20
    if away(me) <= SEES and y >= -SEES_UP and y <= SEES_DOWN then return "wake" end
    if me:chance(SHAKES) then return "shake" end
    return "wait"
  end,
}

enemy.states.shake = {                               -- it rattles its tail two or three times
  on_enter = function(me)
    show(me, "shake")
    me.shakes = me:random_int(2, 3)
  end,
  each_frame = function(me)
    me:face("player")
    if me:was_hit() then return me:hard_mode() and "run" or "wake" end
    if me:time_in_state() >= SHAKE_LAP * me.shakes then return "wait" end
  end,
}

enemy.states.wake = {
  on_enter = function(me) show(me, "wake") end,
  each_frame = function(me)
    me:face("player")
    if me:time_in_state() >= WAKE_FOR then return "come" end
  end,
}

enemy.states.come = {
  on_enter = function(me) show(me, "come") end,
  each_frame = function(me)
    local t = me:time_in_state()
    go(me, clock(me) < COME_STEP and COME_SPEED or 0)
    if t < COME_LAP then return end
    me:face("player")
    if away(me) < SLASHES_AT then return "draw" end
    if away(me) > RUNS_AT then return "run" end
    if me:wall_ahead() or me:ledge_ahead() then return "wait" end
    return "come"
  end,
}

enemy.states.retreat = {
  on_enter = function(me) show(me, "retreat") end,
  each_frame = function(me)
    local t = me:time_in_state()
    if clock(me) < RETREAT_STEP then
      me:turn()                                      -- it can only look ahead: is there floor behind it?
      local free = not me:wall_ahead() and not me:ledge_ahead()
      me:turn()
      local side = me:facing_player() == (me:dx("player") > 0) and 1 or -1
      me:velocity(free and -side * RETREAT_SPEED or 0, me:vy())
    else
      me:stop()
    end
    if t < RETREAT_LAP then return end
    me:face("player")
    if away(me) < SLASHES_AT then return "draw" end
    if me:chance(COMES_BACK) then return "come" end
    return "retreat"
  end,
}

enemy.states.draw = {                                -- the tail goes back, and hangs there for a moment
  on_enter = function(me)
    me:stop()
    show(me, "draw")
  end,
  each_frame = function(me)
    if me:time_in_state() >= DRAW_FOR then return "slash" end
  end,
}

enemy.states.slash = {
  on_enter = function(me) show(me, "slash") end,
  each_frame = function(me)
    local t = me:time_in_state()
    go(me, SLASH_SPEED * (1 - clock(me) / SLASH_GOES))
    if t < SLASH_FOR then return end
    me:face("player")
    if away(me) < TOO_NEAR then return "retreat" end
    if away(me) < SLASHES_AT then return "draw" end
    if away(me) > RUNS_AT then return "run" end
    return "come"
  end,
}

enemy.states.run = {
  on_enter = function(me) show(me, "run") end,
  each_frame = function(me)
    go(me, RUN_SPEED)
    if me:time_in_state() < RUN_LAP then return end
    me:face("player")
    if away(me) < DASHES_AT then return "dash" end
    if me:wall_ahead() or me:ledge_ahead() then return "wait" end
    return "run"
  end,
}

enemy.states.dash = {                                -- slashes as it slides, then stands a while
  on_enter = function(me) show(me, "slide") end,     -- (the slash, with fading copies of itself behind it)
  each_frame = function(me)
    local t = me:time_in_state()
    go(me, clock(me) < DASH_GOES and DASH_SPEED * (1 - math.sin(math.pi / 2 * clock(me) / DASH_GOES)) or 0)
    if t >= DASH_FOR then return "wait" end
  end,
}
