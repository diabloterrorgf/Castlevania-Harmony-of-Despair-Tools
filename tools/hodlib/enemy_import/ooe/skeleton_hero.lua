-- Walks up to you, steps in with a great stroke of its sword and rests before the next one
-- Sparks fly off its blade, level and as high as your knees: jump them, then hit it as it steps back. Close to it, it strikes again and again. At a wall or an edge it walks off for a while.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, sent = false}
enemy.first = "rest"

local function in_reach(me)
  return math.abs(me:dx("player")) < STRIKES_AT
end

local function room_behind(me)                       -- is there floor, and no wall, behind it? (it can only look ahead)
  me:turn()
  local free = not me:wall_ahead() and not me:ledge_ahead()
  me:turn()
  return free
end

enemy.states.come = {
  on_enter = function(me) show(me, "walk") end,
  each_frame = function(me)
    me:face("player")
    if in_reach(me) then return "strike" end
    if me:wall_ahead() or me:ledge_ahead() then return "walk_off" end
    me:walk_forward(WALK_SPEED)
  end,
}

enemy.states.walk_off = {
  on_enter = function(me)
    me:turn()
    show(me, "walk")
  end,
  each_frame = function(me)
    if way_on(me) then me:walk_forward(WALK_SPEED) end
    if me:time_in_state() >= OFF_FOR then return "come" end
  end,
}

enemy.states.rest = {
  on_enter = function(me)
    me:stop()
    show(me, "rest")
  end,
  each_frame = function(me)
    me:face("player")
    if in_reach(me) then return "strike" end
    if me:time_in_state() >= RESTS_FOR then return "come" end
  end,
}

enemy.states.strike = {                              -- a step in, a stand, and a step back with the blow
  on_enter = function(me)
    show(me, "strike")
    me.sent = false
    me.side = me:facing_player() == (me:dx("player") > 0) and 1 or -1            -- the way it looks: 1 right, -1 left
  end,
  each_frame = function(me)
    local t = me:time_in_state()
    if t >= STRIKE_FOR then return "back" end
    if t >= BLOW_AT and not me.sent then             -- sparks fly off the blade, level and far
      me.sent = true
      me:shoot("wave", {speed = WAVE_SPEED, angle = 0, x = WAVE_X, y = -WAVE_Y})
    end
    if t < STEPS_IN + 0.01 and not me:wall_ahead() and not me:ledge_ahead() then me:walk_forward(STEP_SPEED)
    elseif t >= BLOW_AT and t < BLOW_AT + BLOW_FOR and room_behind(me) then me:velocity(-me.side * STEP_SPEED, me:vy())
    else me:stop() end
  end,
}

enemy.states.back = {
  on_enter = function(me) show(me, "back") end,
  each_frame = function(me)
    if room_behind(me) then me:velocity(-me.side * STEP_SPEED, me:vy()) else me:stop() end
    if me:time_in_state() >= BACK_FOR then return "rest" end
  end,
}
