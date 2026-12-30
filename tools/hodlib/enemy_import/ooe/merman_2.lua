-- Spits fire from a distance and throws itself at you when you come near, sliding along on its belly
-- Jump when it crouches: it slides through under you and needs a moment to get up. In the water it floats and leaps like its cousin.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, rise = 0, spat = false, spin = 0, turned = false, dry = 0, wet = false, goes = true}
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
  if y < -SPITS_UP or y > SPITS_DOWN then return end
  if x <= SLIDES_AT then return "crouch" end
  if x >= SPITS_FROM and x <= SPITS_TO then return "spit" end
end

local function hops(me, ahead)                        -- one frame in the air. true: it is down again
  me.rise = me.rise - FALLS * me:frame_time()
  if me.rise < 0 and me:time_in_state() > 0.1 and me:on_ground() then return true end
  if me:dy("home") < -LOST then me:teleport_home() end                   -- it fell out of the level
  me:velocity(me:wall_ahead() and 0 or me.side * ahead, -me.rise)
end

enemy.states.think = {
  on_enter = function(me)
    me:gravity(true)
    turned(me, 0)
    me:stop()
    looks(me)
    show(me, "ready")
  end,
  each_frame = function(me)
    if me:in_water() then return "float" end
    return decide(me) or "walk"
  end,
}

enemy.states.turn = {                                 -- with a little hop
  on_enter = function(me)
    me:gravity(false)
    show(me, "turn")
    me.turned, me.rise = false, HOP_UP
  end,
  each_frame = function(me)
    if not me.turned and me:time_in_state() >= TURNS_AT then
      me.turned = true
      me:turn()
    end
    if hops(me, 0) then return "think" end
  end,
}

enemy.states.walk = {
  on_enter = function(me)
    me.goes = way_free(me)
    show(me, me.goes and "walk" or "ready")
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
      show(me, goes and "walk" or "ready")
    end
    if goes then me:walk_forward(WALK_SPEED) else me:stop() end
    if me:time_in_state() < LAP or not me:on_ground() then return end
    return decide(me) or "walk"
  end,
}

enemy.states.spit = {
  on_enter = function(me)
    me:stop()
    show(me, "spit")
    me.spat = false
  end,
  each_frame = function(me)
    local t = me:time_in_state()
    if not me.spat and t >= SPITS_AFTER then
      me.spat = true
      me:shoot("fireball", {speed = SPIT_SPEED, x = SPIT_X, y = -SPIT_Y})
    end
    if t >= SPIT_FOR then return "think" end
  end,
}

enemy.states.crouch = {
  on_enter = function(me)
    me:stop()
    looks(me)
    show(me, "crouch")
  end,
  each_frame = function(me)
    if me:time_in_state() >= CROUCHES_FOR then return "throw" end
  end,
}

enemy.states.throw = {
  on_enter = function(me)
    me:gravity(false)
    show(me, "throw")
    me.rise = THROWS_UP
  end,
  each_frame = function(me)
    if hops(me, SLIDE_SPEED) then                     -- down already: on along the floor at full speed
      me.rise = 0
      me:velocity(me:wall_ahead() and 0 or me.side * SLIDE_SPEED, 0)
      if me:time_in_state() >= THROWS_FOR then return "slide" end
    end
  end,
}

enemy.states.slide = {                                -- slower and slower, never over an edge
  on_enter = function(me)
    me:gravity(true)
    show(me, "slide")
  end,
  each_frame = function(me)
    local t = math.min(1, (me:time_in_state() - me:frame_time()) / SLIDES_FOR)
    if me:wall_ahead() or me:ledge_ahead() then me:stop() else me:walk_forward(SLIDE_SPEED * (1 - math.sin(t * math.pi / 2))) end
    if t >= 1 then return "get_up" end
  end,
}

enemy.states.get_up = {
  on_enter = function(me)
    me:gravity(false)
    show(me, "leap")
    me.rise = HOP_UP
  end,
  each_frame = function(me)
    if not hops(me, 0) then return end
    me:face("player")
    return "think"
  end,
}

enemy.states.land = {
  on_enter = function(me)
    turned(me, 0)
    me:gravity(true)
    me:stop()
    show(me, "crouch")
  end,
  each_frame = function(me)
    if me:time_in_state() >= CROUCHES_FOR then return "think" end
  end,
}
