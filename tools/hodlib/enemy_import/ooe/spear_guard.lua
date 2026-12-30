-- Strolls about until you come near, then creeps up and thrusts: a long low stab, or a rush with the spear held high
-- Both leave it stretched out for a while: jump over it and hit it from behind. It looks for you again only when it takes its next step.
-- Once hurt it throws its spear at you as soon as you are three steps away. After that it has none, and can only run into you, or run away.
local enemy = hod.enemy("enemy")

enemy.values = {since = 0, missed = 0, stepped = false, step = 0, struck = false, thrown = false, aim_x = 0, aim_y = 0}
enemy.first = "stroll"

local function sees(me, ahead, up, down)             -- are you in front of it, this near? (measured to your feet)
  local y = me:dy("player") + 20
  return me:facing_player() and math.abs(me:dx("player")) <= ahead and y >= -up and y <= down
end

local function room_behind(me)                       -- is there floor, and no wall, behind it? (it can only look ahead)
  me:turn()
  local free = not me:wall_ahead() and not me:ledge_ahead()
  me:turn()
  return free
end

local function go(me, speed)
  if speed <= 1 or me:wall_ahead() or me:ledge_ahead() then me:stop() else me:walk_forward(speed) end
end

enemy.states.stroll = {
  on_enter = function(me) show(me, "stroll") end,
  each_frame = function(me)
    me.since = me.since + me:frame_time()
    if me:wall_ahead() or me:ledge_ahead() then me.since = 0
    elseif me.since > STROLLS_FOR then
      me:turn()
      me.since = 0
    end
    if way_on(me) then me:walk_forward(STROLL_SPEED) end
    if me:was_hit() then
      me.struck = true
      return "creep"
    end
    if sees(me, NOTICES, LEVEL, LEVEL) then return "creep" end
    local y = me:dy("player") + 20
    if math.abs(me:dx("player")) > OVER_X then return end
    if y >= -OVER_UP and y <= 0 then return "stab_up" end
    if y >= 0 and y <= UNDER_DOWN then return "stab_down" end
  end,
}

enemy.states.creep = {                               -- one short step in each round, and it looks where you are as it takes it
  on_enter = function(me)
    if me.struck then me:face("player") end           -- struck from behind as it strolled about
    show(me, "creep")
    me.missed, me.stepped, me.struck = 0, false, false
  end,
  each_frame = function(me)
    local t = me:time_in_state() % LAP
    me.since = me.since + me:frame_time()
    if t < STEP_AT - 0.001 then
      me.stepped = false
      me:stop()
    else
      if not me.stepped then me:face("player") end
      me.stepped = true
      go(me, STEP_SPEED - STEP_SLOWS * (t - STEP_AT))
    end
    if not sees(me, WATCHES, LEVEL, LEVEL) then
      me.missed = me.missed + me:frame_time()
      if me.missed > GIVES_UP then return "stroll" end
      return
    end
    me.missed = 0
    if math.abs(me:dx("player")) < THRUSTS_AT and me:chance(THRUSTS * me:frame_time() * 60) then
      if me:chance(50) then return "stab" end
      return "rush"
    end
    if me:hp_percent() < 100 and math.abs(me:dx("player")) >= GUARDS_AT and me:chance(HURLS * me:frame_time() * 60) then return "hurl" end
    if math.abs(me:dx("player")) >= GUARDS_AT and t >= STEP_AT and me:chance(GUARDS * me:frame_time() * 60) then return "guard" end
  end,
}

enemy.states.stab = {
  on_enter = function(me)
    me:stop()
    show(me, "stab")
  end,
  each_frame = function(me)
    local t = me:time_in_state()
    me.since = me.since + me:frame_time()
    if t >= STAB_FOR then return "creep" end
    go(me, t < STAB_AT and 0 or STAB_SPEED - STAB_SLOWS * (t - STAB_AT))
  end,
}

enemy.states.rush = {
  on_enter = function(me)
    me:stop()
    show(me, "rush")
  end,
  each_frame = function(me)
    local t = me:time_in_state()
    me.since = me.since + me:frame_time()
    if t >= RUSH_FOR then return "creep" end
    if t >= BACK_AT and t < BACK_AT + BACK_FOR and room_behind(me) then           -- it draws back first
      me:velocity(me:facing_player() == (me:dx("player") > 0) and -BACK_SPEED * 0.5 or BACK_SPEED * 0.5, me:vy())
    elseif t >= RUSH_AT then
      go(me, RUSH_SPEED - RUSH_SLOWS * (t - RUSH_AT))
    else
      me:stop()
    end
  end,
}

local function plays(picture, lasts, next)            -- it stands while the picture runs
  return {
    on_enter = function(me)
      me:stop()
      show(me, picture)
    end,
    each_frame = function(me)
      me.since = me.since + me:frame_time()
      if me:time_in_state() >= lasts then return next end
    end,
  }
end

enemy.states.stab_up = plays("stab_up", STAB_UP_FOR, "stroll")
enemy.states.stab_down = plays("stab_down", STAB_DOWN_FOR, "stroll")
enemy.states.guard = plays("guard", GUARD_FOR, "creep")         -- it shakes its spear at you

local EACH, MOST = 5.625, 8                          -- its spear points along its fall: "spear" thrown level, "spear up 1" ... 8 and "spear down 1" ... 8 for steeper ones, so many degrees apart

local function spear(up)                              -- the one for a throw that starts this many degrees upwards
  local n = math.max(-MOST, math.min(MOST, math.floor(up / EACH + 0.5)))
  return n == 0 and "spear" or n > 0 and "spear up " .. n or "spear down " .. -n
end

enemy.states.hurl = {                                -- it swings its spear round over its head and throws it at the place where you stood as it began
  on_enter = function(me)
    me:stop()
    show(me, "hurl")
    me.thrown, me.aim_x, me.aim_y = false, me:dx("player"), me:dy("player")
  end,
  each_frame = function(me)
    local t = me:time_in_state()
    if t >= HURLS_AFTER and not me.thrown then
      me.thrown = true
      local takes = math.max(math.abs(me.aim_x) / SPEAR_SPEED, 1 / 60)           -- (how long it flies until it is there)
      local up = -(me.aim_y + SPEAR_Y) / takes + SPEAR_FALL * takes / 2
      local angle = math.deg(math.atan(up, SPEAR_SPEED))
      me:shoot(spear(angle), {speed = math.sqrt(SPEAR_SPEED ^ 2 + up ^ 2), angle = angle, x = 0, y = -SPEAR_Y})
      me:sound("SAR_EN_AKNGT_ATK2")
    end
    if t >= HURL_FOR then return me:chance(50) and "bare" or "flee" end
  end,
}

enemy.states.bare = {                                -- without its spear: it comes at you in short steps, for good
  on_enter = function(me)
    show(me, "bare")
    me.stepped = false
  end,
  each_frame = function(me)
    local t = me:time_in_state() % BARE_LAP
    if t < BARE_STEP - 0.001 then
      me.stepped = false
      me:stop()
    else
      if not me.stepped then me:face("player") end
      me.stepped = true
      go(me, STEP_SPEED - STEP_SLOWS * (t - BARE_STEP))
    end
  end,
}

enemy.states.flee = {                                -- or it runs from you, twice as fast
  on_enter = function(me) show(me, "flee") end,
  each_frame = function(me)
    me:face("away")
    local t = 2 * me:time_in_state() % BARE_LAP
    go(me, t < BARE_STEP - 0.001 and 0 or STEP_SPEED - STEP_SLOWS * (t - BARE_STEP) / 2)
  end,
}
