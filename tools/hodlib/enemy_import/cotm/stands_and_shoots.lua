-- Stands guard: it waits, then shoots its arrows, over and over
-- It looks at you once, when it wakes up, and never turns round: you can get behind it.
local enemy = hod.enemy("enemy")

enemy.values = {made = 0, drawn = 0}
enemy.first = "wake"

enemy.states.wake = function(me)
  me:face("player")
  return "stand"
end

enemy.states.stand = {
  on_enter = function(me) me:play("stand") end,
  each_frame = function(me)
    if me:time_in_state() >= WAIT then return "shoot" end
  end,
}

enemy.states.shoot = {
  on_enter = function(me)
    me:play("shoot")
    me.made, me.drawn = 0, 1
  end,
  each_frame = function(me)
    local t = me:time_in_state()
    if me.made < me.drawn and t >= me.made * SHOOT_FOR + ARROW_AFTER then
      me.made = me.made + 1
      me:shoot("arrow", {speed = ARROW_SPEED, x = HAND_X, y = HAND_Y})
    end
    if t >= me.drawn * SHOOT_FOR then
      if me.drawn >= ARROWS then return "stand" end
      me.drawn = me.drawn + 1
      me:play("shoot")
    end
  end,
}
