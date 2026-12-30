-- Trudges up to you with his shovel in his hand and throws it; without it he gropes for you with both hands or butts you from a step away
-- Jump the shovel, then stay behind him: he turns slowly.
local enemy = hod.enemy("enemy")

enemy.values = {thrown = false, laps = 0, armed = true}
enemy.first = "ready"

local function sees(me, ahead, up, down)             -- are you in this box before him? (measured to your feet)
  local x, y = math.abs(me:dx("player")), me:dy("player") + 20
  return me:facing_player() and x <= ahead and y >= -up and y <= down
end

local function go(me, speed)
  if speed <= 1 or me:wall_ahead() or me:ledge_ahead() then me:stop() else me:walk_forward(speed) end
end

local function quick(me)                             -- on Hard his arms and legs are twice as fast
  return me:hard_mode() and 2 or 1
end

local function shows(me, picture)                    -- until he has thrown it he carries his shovel
  show(me, me.armed and picture .. "_sh" or picture)
end

local function shows_quick(me, picture)
  shows(me, me:hard_mode() and "fast_" .. picture or picture)
end

local function stands_still(t)                       -- two of the pictures of his walk stand on the spot
  return t >= HALT_1 and t < HALT_1_TO or t >= HALT_2 and t < HALT_2_TO
end

enemy.states.ready = {
  on_enter = function(me)
    me:stop()
    shows(me, "idle")
  end,
  each_frame = function(me)
    if sees(me, SEES, SEES_UP, SEES_UP) then return "throw" end
    if me:was_hit() then return "walk" end           -- (from behind: he sets out, and turns)
    if me:time_in_state() >= IDLE_FOR then
      me:face("player")
      return "ready"
    end
  end,
}

enemy.states.walk = {
  on_enter = function(me) shows_quick(me, "walk") end,
  each_frame = function(me)
    local t = me:time_in_state() * quick(me) + 0.001
    go(me, stands_still(t) and 0 or me:hard_mode() and WALK_HARD or WALK_SPEED)
    if t < WALK_LAP then return end
    if not me:facing_player() then return "turn" end
    if sees(me, GRABS, GRABS_UP, REACH_DOWN) then return "grope" end
    if sees(me, BUTTS, GRABS_UP, REACH_DOWN) then return "butt" end
    if sees(me, SEES, GRABS_UP, THROWS_DOWN) and me:chance(THROWS) then return "throw" end
    if me:wall_ahead() or me:ledge_ahead() then return "rest" end
    return "walk"
  end,
}

enemy.states.turn = {
  on_enter = function(me)
    me:stop()
    shows(me, "turn")
  end,
  each_frame = function(me)
    if me:time_in_state() < TURN_FOR then return end
    me:turn()
    shows_quick(me, "walk")                                -- (or his last picture of turning would be seen the other way round)
    return "walk"
  end,
}

enemy.states.throw = {                               -- a long stride, and it flies
  on_enter = function(me)
    show(me, "throw")                                -- (in these pictures he always has one, until it flies)
    me.thrown, me.armed = false, false
  end,
  each_frame = function(me)
    local t = me:time_in_state() + 0.001
    if t >= STRIDE_AT and t < STRIDE_AT + 2 / 60 then go(me, 480)        -- (as fast as the game moves anyone)
    elseif t >= STRIDE_AT then go(me, STRIDE_SPEED * (1 - (t - STRIDE_AT - 2 / 60) / STRIDE_FOR))
    else me:stop() end
    if t >= SHOVEL_AFTER and not me.thrown then
      me.thrown = true
      me:shoot(SHOVEL, {speed = SHOVEL_SPEED, angle = 0, x = SHOVEL_X, y = -SHOVEL_Y})
    end
    if t >= THROW_FOR then return "walk" end
  end,
}

enemy.states.butt = {
  on_enter = function(me)
    me:stop()
    shows(me, "butt")
  end,
  each_frame = function(me)
    local t = me:time_in_state() - BUTT_AT + 0.001
    go(me, t >= 0 and t < BUTT_GOES and (me:hard_mode() and BUTT_HARD or BUTT_SPEED) * (1 - math.cos(math.pi / 2 * (1 - t / BUTT_GOES))) or 0)
    if me:time_in_state() >= BUTT_FOR then return "walk" end
  end,
}

enemy.states.grope = {                               -- he stretches his hands out, long before he moves
  on_enter = function(me)
    me:stop()
    shows_quick(me, "grope")
  end,
  each_frame = function(me)
    if me:time_in_state() * quick(me) < GROPE_FOR then return end
    if not me:facing_player() then return "turn" end
    if sees(me, GRABS, HOLDS_UP, REACH_DOWN) then return "reach" end
    return "stagger"
  end,
}

enemy.states.stagger = {
  on_enter = function(me) shows_quick(me, "stagger") end,
  each_frame = function(me)
    local t = me:time_in_state() * quick(me) + 0.001
    go(me, (t % STAGGER_LAP >= STILL_1 and t % STAGGER_LAP < STILL_1_TO or t % STAGGER_LAP >= STILL_2 and t % STAGGER_LAP < STILL_2_TO) and 0 or me:hard_mode() and STAGGER_HARD or STAGGER_SPEED)
    if not me:facing_player() or me:wall_ahead() or me:ledge_ahead() then return "rest" end
    if sees(me, GRABS, HOLDS_UP, REACH_DOWN) then return "clutch" end
  end,
}

local function grab(picture, from, lasts)
  return {
    on_enter = function(me)
      me:stop()
      shows_quick(me, picture)
    end,
    each_frame = function(me)
      local t = me:time_in_state() * quick(me)
      if t >= from and t < from + HANDS_FOR then me:attack_box(36, -38, 44, -HANDS_LOW) end           -- (a little lower than in the pictures: they reach the smallest too)
      if t < lasts then return end
      if sees(me, GRABS, HOLDS_UP, REACH_DOWN) then return "squeeze" end
      return "rest"
    end,
  }
end

enemy.states.reach = grab("reach", REACH_AT, REACH_FOR)
enemy.states.clutch = grab("clutch", CLUTCH_AT, CLUTCH_FOR)

enemy.states.squeeze = {
  on_enter = function(me) shows(me, "hug") end,
  each_frame = function(me)
    me:attack_box(8, -44, 34, -14)                   -- whoever stands in his arms
    if me:time_in_state() >= SQUEEZE_FOR or not sees(me, GRABS, HOLDS_UP, REACH_DOWN) then return "let_go" end
  end,
}

enemy.states.let_go = {
  on_enter = function(me) shows(me, "let_go") end,
  each_frame = function(me)
    if me:time_in_state() >= LET_GO_FOR then return "rest" end
  end,
}

enemy.states.rest = {
  on_enter = function(me)
    me:stop()
    shows(me, "idle")
  end,
  each_frame = function(me)
    if me:time_in_state() < IDLE_FOR and not me:was_hit() then return end
    if not me:facing_player() then return "turn" end
    if sees(me, GRABS, GRABS_UP, REACH_DOWN) then return "grope" end
    if sees(me, BUTTS, BUTTS, REACH_DOWN) then return "butt" end
    if me:chance(MOVES_ON) then return "walk" end
    return "rest"
  end,
}
