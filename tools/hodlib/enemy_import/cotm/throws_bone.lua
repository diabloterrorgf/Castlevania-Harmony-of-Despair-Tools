-- It throws a bone: harder the farther away you are, higher when you are above it.
enemy.states.throw = {
  on_enter = function(me)
    me:stop()
    me:play("throw")
    me.thrown = false
  end,
  each_frame = function(me)
    if not me.thrown and me:time_in_state() >= THROW_AFTER then
      me.thrown = true
      local across, up = math.min(math.abs(me:dx("player")), THROW_REACH_X), math.min(math.abs(your_feet(me)), THROW_REACH_Y)
      local fast = me:facing_player() and across * THROW_PER_PIXEL or me:random(0, THROW_BLIND)
      local rise = THROW_RISE
      if your_feet(me) < 0 then rise = rise + (across + up) // THROW_STEP * THROW_RISE_MORE end   -- you are above: higher, in steps
      me:shoot("bone", {speed = math.sqrt(fast * fast + rise * rise), angle = math.deg(math.atan(rise, fast)), x = HAND_X, y = HAND_Y})
    end
    if me:animation_done() then
      me.side = me:chance(50) and 1 or -1
      return "walk"
    end
  end,
}
