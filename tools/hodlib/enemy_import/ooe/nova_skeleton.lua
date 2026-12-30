-- Steps up to you, or back when you are too close, gathers a spell for more than a second and shoots a long beam
-- The beam stays at the height of its chest: duck under it or get behind it while it gathers.
local enemy = hod.enemy("enemy")

enemy.values = {way = 1, shot = false}
enemy.first = "stand"

local function sees(me, ahead, up, down, behind)     -- are you in this box before it? (measured from its feet to yours)
  local x, y = math.abs(me:dx("player")), me:dy("player") + 20 - FEET
  if not me:facing_player() then x = -x end
  return x <= ahead and x >= -(behind or 0) and y >= -up and y <= down
end

enemy.states.stand = {
  on_enter = function(me)
    me:stop()
    show(me, "stand")
  end,
  each_frame = function(me)
    if me:time_in_state() < STAND_FOR then return end
    if me:was_hit() or sees(me, SEES, SEES_UP, SEES_DOWN, SEES_BEHIND) then
      me:face("player")
      return "step"
    end
  end,
}

enemy.states.step = {                                -- one round of its steps, then it looks whether the beam would reach you
  on_enter = function(me)
    me.way = math.abs(me:dx("player")) <= TOO_NEAR and -1 or 1
    show(me, "walk")
  end,
  each_frame = function(me)
    if me.way < 0 then me:turn() end                 -- (it can only look ahead)
    local free = not me:wall_ahead() and not me:ledge_ahead()
    if me.way < 0 then me:turn() end
    local side = me:facing_player() == (me:dx("player") > 0) and 1 or -1
    me:velocity(free and side * me.way * WALK_SPEED or 0, me:vy())
    if me:time_in_state() < LAP then return end
    if me:hard_mode() and sees(me, SCREEN, SCREEN_UP, SCREEN_UP, SCREEN) or sees(me, BEAM_AHEAD, BEAM_UP, BEAM_DOWN) then return "gather" end
    me:face("player")
    return free and "step" or "stand"                -- (at a wall or an edge it waits)
  end,
}

enemy.states.gather = {
  on_enter = function(me)
    me:stop()
    show(me, "gather")
    me:sound("SAR_PL_G_START")
  end,
  each_frame = function(me)
    if me:time_in_state() >= GATHER_FOR then return "beam" end
  end,
}

enemy.states.beam = {
  on_enter = function(me)
    show(me, "beam_out")
    me.shot = false
  end,
  each_frame = function(me)
    if not me.shot then
      me.shot = true
      me:shoot("beam", {speed = 0, angle = 0})
    end
    if me:time_in_state() >= BEAM_FOR then return "stand" end
  end,
}
