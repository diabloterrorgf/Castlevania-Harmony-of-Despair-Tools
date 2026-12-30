-- Walks at you and spits fire from a distance, which throws it back; in the water it floats, and leaps out when you stand above it
-- It opens its mouth for almost two seconds before it spits. Come close: it can't spit at you there.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, rise = 0, spat = false, spin = 0, turned = false, dry = 0, back = 0, wet = false, goes = true}
enemy.first = "think"

local function looks(me)                              -- keeps the way it looks: 1 right, -1 left
  local x = me:dx("player")
  if x ~= 0 then me.side = me:facing_player() == (x > 0) and 1 or -1 end
end

local function way_free(me)                           -- one that was in the water goes over an edge, back into it; one on dry land stays on its platform
  return not me:wall_ahead() and (me.wet or not me:ledge_ahead())
end

local function decide(me)                             -- what to do now; nothing: go on
  if not me:facing_player() then return "turn" end
  local x, y = math.abs(me:dx("player")), me:dy("player") + 20
  if x >= SPITS_FROM and x <= SPITS_TO and y >= -SPITS_UP and y <= SPITS_DOWN then return "spit" end
end

enemy.states.think = {
  on_enter = function(me)
    me:gravity(true)
    turned(me, 0)
    me:stop()
  end,
  each_frame = function(me)
    if me:in_water() then return "float" end
    return decide(me) or "walk"
  end,
}

enemy.states.turn = {
  on_enter = function(me)
    me:stop()
    show(me, "turn")
    me.turned = false
  end,
  each_frame = function(me)
    if not me.turned and me:time_in_state() >= TURNS_AT then
      me.turned = true
      me:turn()
    end
    if me:time_in_state() >= TURNS_FOR then return "think" end
  end,
}

enemy.states.walk = {
  on_enter = function(me)
    me.goes = way_free(me)
    show(me, me.goes and "walk" or "rest")
  end,
  each_frame = function(me)
    if me:in_water() then
      me.rise = -me:vy()                              -- it sinks as fast as it fell
      return "dive"
    end
    if me:dy("home") < -LOST then me:teleport_home() end                 -- it fell out of the level
    local goes = way_free(me)
    if goes ~= me.goes then
      me.goes = goes
      show(me, goes and "walk" or "rest")
    end
    if goes then me:walk_forward(WALK_SPEED) else me:stop() end
    if me:time_in_state() < LAP or not me:on_ground() then return end
    return decide(me) or "walk"
  end,
}

enemy.states.spit = {
  on_enter = function(me)
    me:stop()
    looks(me)
    show(me, "spit")
    me.spat = false
  end,
  each_frame = function(me)
    local t = me:time_in_state()
    if not me.spat and t >= SPITS_AFTER then
      me.spat = true
      me:shoot("fireball", {speed = SPIT_SPEED, x = SPIT_X, y = -SPIT_Y})
      me:turn()                                       -- (it can only look ahead)
      me.back = way_free(me) and BACK_SPEED or 0
      me:turn()
      me:gravity(false)
      me.rise = BACK_UP
    end
    if not me.spat then return end
    me.rise = me.rise - BACK_FALLS * me:frame_time()  -- its own fire throws it back
    if t >= SPITS_AFTER + 0.1 and me:on_ground() then return "land" end
    if me:in_water() then return "dive" end
    if me:dy("home") < -LOST then me:teleport_home() end
    me:velocity(-me.side * me.back, -me.rise)
  end,
}

enemy.states.land = {
  on_enter = function(me)
    turned(me, 0)
    me:gravity(true)
    me:stop()
    show(me, "rest")
  end,
  each_frame = function(me)
    if me:time_in_state() >= RESTS_FOR then return "think" end
  end,
}
