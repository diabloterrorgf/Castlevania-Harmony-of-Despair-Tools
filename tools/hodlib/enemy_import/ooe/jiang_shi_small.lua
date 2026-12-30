-- A small stiff dead man whom Jiang Shi calls out of the ground; he hops at you and never stops
-- He turns only after a hop, and slowly: let him pass under you. When Jiang Shi falls, he falls too.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, down = 0, flies = false}
enemy.first = "rise"

enemy.states.rise = {                                -- nobody can hit him while he comes out, and he hurts nobody
  on_enter = function(me)
    me:stop()
    me:face("player")
    if me:dx("player") ~= 0 then me.side = me:dx("player") > 0 and 1 or -1 end
    show(me, "rise")
  end,
  each_frame = function(me)
    if me:time_in_state() >= RISES_FOR then return "out" end
  end,
}

enemy.states.out = {
  on_enter = function(me) show(me, "out") end,
  each_frame = function(me)
    if me:time_in_state() >= OUT_FOR then return "hop" end
  end,
}

enemy.states.hop = {
  on_enter = function(me)
    me:stop()
    me:face(me.side > 0 and "right" or "left")
    me.flies = false
    show(me, "hop")
  end,
  each_frame = function(me)
    if me:time_in_state() < CROUCH_FOR then return end
    if not me.flies then
      me.flies, me.down = true, -HOP_UP
      me:gravity(false)                              -- (he falls as in his own game)
    elseif me.down > 0 and me:on_ground() then
      me:gravity(true)
      return "land"
    end
    me.down = me.down + FALLS * me:frame_time()
    me:velocity(me.side * HOP_SPEED, me.down)
  end,
}

enemy.states.land = {
  on_enter = function(me)
    me:stop()
    show(me, "land")
  end,
  each_frame = function(me)
    if me:time_in_state() < LAND_FOR then return end
    return me:dx("player") * me.side < 0 and "turn" or "hop"
  end,
}

enemy.states.turn = {
  on_enter = function(me) show(me, "turn") end,
  each_frame = function(me)
    if me:time_in_state() < TURN_FOR then return end
    me.side = -me.side                               -- (he faces that way as he hops)
    return "hop"
  end,
}
