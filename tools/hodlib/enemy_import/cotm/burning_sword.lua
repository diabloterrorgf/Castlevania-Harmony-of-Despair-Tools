-- It raises its sword, waits, and dashes at you; flames run along the blade.
enemy.states.attack = function(me)
  me:play("ready")
  me:wait(HOLD)
  return "swing"
end

enemy.states.swing = {
  on_enter = function(me) me:play("swing") end,
  each_frame = function(me)
    if me:time_in_state() >= SWING_FOR then return "dash" end
  end,
}

local FLAMES = {
  {"fire", 0, FIRE_X1, FIRE_Y1}, {"fire 1", FIRE_T2, FIRE_X2, FIRE_Y2}, {"fire 2", FIRE_T3, FIRE_X3, FIRE_Y3},
  {"fire 3", FIRE_T4, FIRE_X4, FIRE_Y4}, {"fire 4", FIRE_T5, FIRE_X5, FIRE_Y5}, {"fire 5", FIRE_T6, FIRE_X6, FIRE_Y6},
}

enemy.states.dash = {
  on_enter = function(me)
    me:play("dash")
    me.made = 0
  end,
  each_frame = function(me)
    local t = me:time_in_state()
    local speed = me:ledge_ahead() and 0 or math.max(0, DASH_SPEED - DASH_SLOWER * math.floor(t * 60) / 60)      -- (it never dashes over an edge)
    me:velocity(me.side * speed, me:vy())
    local flame = FLAMES[me.made + 1]
    if flame and t >= flame[2] then
      me:shoot(flame[1], {speed = 0, x = flame[3], y = flame[4]})
      me.made = me.made + 1
    end
    if t >= DASH_FOR then
      me:stop()
      return "march"
    end
  end,
}
