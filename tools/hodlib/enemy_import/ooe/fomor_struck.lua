enemy.states.staggers = {
  on_enter = function(me)
    show(me, "hurt")
    pick(me)
    me.x, me.y = me:random(-THROWN, THROWN), me:random(-THROWN, THROWN)
    me.step = 0
  end,
  each_frame = function(me)
    glides(me)
    if me.step == 0 and me:time_in_state() >= HURT_FOR then
      me.step = 1
      show(me, "glide")
    end
    if me:time_in_state() >= STAGGERS_FOR then return "fade" end
  end,
}

enemy.states.fade = {
  on_enter = function(me)
    me:velocity(0, 0)
    me:harmless(true)
    show(me, "fade")
  end,
  each_frame = function(me)
    me:velocity(0, 0)
    if me:time_in_state() >= FADE_FOR then
      me:hide()
      return "gone"
    end
  end,
}

enemy.states.gone = {
  each_frame = function(me)
    me:velocity(0, 0)
    if me:time_in_state() < GONE_FOR then return end
    return "appear"
  end,
}

enemy.states.appear = {
  on_enter = function(me)                            -- (here, not as he is gone: what is done as a state ends can be lost on the other PCs)
    local side = me:chance(50) and 1 or -1
    me:teleport(me:dx("player") + side * me:random(SIDE_LEAST, SIDE_MOST), feet(me) - me:random(OVER_LEAST, OVER_MOST))
    me:face("player")
    show(me, "appear")
    me:show()
  end,
  each_frame = function(me)
    me:velocity(0, 0)
    if me:time_in_state() < APPEAR_FOR then return end
    me:harmless(false)
    return "glide"
  end,
}
