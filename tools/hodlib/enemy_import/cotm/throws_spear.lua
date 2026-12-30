-- It throws its spear straight ahead.
enemy.states.throw = {
  on_enter = function(me)
    me:stop()
    me:play("throw")
    me.thrown = false
  end,
  each_frame = function(me)
    if not me.thrown and me:time_in_state() >= THROW_AFTER then
      me.thrown = true
      me:shoot("spear", {speed = THROW_SPEED, x = HAND_X, y = HAND_Y})
    end
    if me:animation_done() then
      me.side = me:chance(50) and 1 or -1
      return "walk"
    end
  end,
}
