-- A great spider that walks at you, spits poison in an arc and hops back when you come close
-- The spit lands where you stand: keep moving. After a hop it stands still for more than half a second.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, rise = 0, spat = false, back = 0}
enemy.first = "stand"

-- Are you ahead of it, no farther than that? above and below its point, measured to your feet
local function near(me, ahead, up, down)
  local y = me:dy("player") + 20
  return math.abs(me:dx("player")) <= ahead and y >= -up and y <= down
end

local function looks(me)                              -- keeps the way it looks: 1 right, -1 left
  local x = me:dx("player")
  if x ~= 0 then me.side = me:facing_player() == (x > 0) and 1 or -1 end
end

enemy.states.stand = {
  on_enter = function(me)
    me:gravity(true)
    me:stop()
    show(me, "stand")
    looks(me)
  end,
  each_frame = function(me)
    if not me:facing_player() then return "turn" end
    if near(me, HOPS_AT, HOPS_AT, HOPS_AT) then return "crouch" end
    if near(me, SPITS_AT, SPITS_UP, SPITS_DOWN) and me:chance(SPITS) then return "spit" end
    if near(me, WALKS_AT, SPITS_UP, SPITS_DOWN) and not me:ledge_ahead() then return "walk" end
  end,
}

enemy.states.turn = {
  on_enter = function(me) show(me, "turn") end,
  each_frame = function(me)
    if me:time_in_state() < TURNS_FOR then return end
    me:turn()
    show(me, "stand")
    return "stand"
  end,
}

enemy.states.walk = {                                 -- after each round of its steps it looks where you are
  on_enter = function(me) show(me, "walk") end,
  each_frame = function(me)
    local free = not me:wall_ahead() and not me:ledge_ahead()
    if free then me:walk_forward(WALK_SPEED) else me:stop() end
    if me:time_in_state() < LAP then return end
    if not me:facing_player() then return "turn" end
    if not free or near(me, HOPS_AT, CLOSE, CLOSE) then return "crouch" end
    if near(me, SPITS_AT, CLOSE, CLOSE) and me:chance(SPITS_WALKING) then return "spit" end
    return "walk"
  end,
}

enemy.states.crouch = {
  on_enter = function(me)
    me:stop()
    looks(me)
    show(me, "crouch")
  end,
  each_frame = function(me)
    if me:time_in_state() >= CROUCHES_FOR then return "hop" end
  end,
}

enemy.states.hop = {                                  -- backwards; higher when a wall is behind it
  on_enter = function(me)
    show(me, "hop")
    me:turn()
    me.rise = me:wall_ahead() and HOP_UP + OVER_WALL or HOP_UP
    me.back = me:ledge_ahead() and 0 or HOP_BACK      -- right at an edge: up and down on the spot (from farther away it may hop over it, as in its own game)
    me:turn()
    me:gravity(false)                                 -- it falls as in its own game
  end,
  each_frame = function(me)
    me.rise = me.rise - FALLS * me:frame_time()
    if me.rise < 0 and me:time_in_state() > 0.1 and me:on_ground() then return "land" end
    if me:dy("home") < -LOST then me:teleport_home() end                 -- it fell out of the level
    me:velocity(-me.side * me.back, -me.rise)
  end,
}

enemy.states.land = {
  on_enter = function(me)
    me:gravity(true)
    me:stop()
    show(me, "land")
  end,
  each_frame = function(me)
    if me:time_in_state() >= LANDS_FOR then return "stand" end
  end,
}

enemy.states.spit = {
  on_enter = function(me)
    me:stop()
    show(me, "spits")
    me.spat = false
  end,
  each_frame = function(me)
    local t = me:time_in_state()
    if not me.spat and t >= SPITS_AFTER then
      me.spat = true
      local ahead = math.abs(me:dx("player")) + SPIT_BACK
      local speed = math.max(SPIT_LEAST, math.min(SPIT_MOST, ahead / SPIT_FAR * 60))         -- the farther, the faster: it comes down at your feet
      me:shoot("poison", {speed = speed * math.sqrt(2), angle = 45, x = -SPIT_BACK, y = -SPIT_Y})
    end
    if t >= SPIT_FOR then return "stand" end
  end,
}
