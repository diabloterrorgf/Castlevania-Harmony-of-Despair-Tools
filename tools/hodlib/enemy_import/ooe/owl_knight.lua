-- A knight in armour whose owl sits behind his shoulder; he sends it at you with a wave of his arm
-- He strikes only when you are close, and runs forward with the blow: jump over him then. Beat his owl first and he mourns it, but after that he is half again as fast.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, way = 0, speed = 0, clock = 0, call = 0, step = 0, drawn = false, owned = false, angry = false}
enemy.first = "guard"

local function near(me, beside, up)                  -- are your feet in this box round him?
  return math.abs(me:dx("player")) <= beside and math.abs(me:dy("player") + 20) <= up
end

local function look(me)                              -- he turns to you; side: 1 right, -1 left
  me:face("player")
  if me:dx("player") ~= 0 then me.side = me:dx("player") > 0 and 1 or -1 end
end

local function ticks(me)                             -- the clock his owl goes by too: both woke at the same moment
  me.clock = me.clock + me:frame_time()
  if me.clock > me.call + LATE then me.call = me.call + CALLS end
end

local function lost(me)                              -- his owl was beaten: he notices it once
  return me.owned and not me.angry and me:let_go_alive("owl") == 0
end

local function can_step(me, way)                     -- is there floor, and no wall, where he wants to go? (he can only look ahead)
  if way < 0 then me:turn() end
  local free = not me:wall_ahead() and not me:ledge_ahead()
  if way < 0 then me:turn() end
  return free
end

local function choose(me)
  if lost(me) then return "mourn" end
  look(me)
  local close = near(me, NEAR, NEAR_UP)
  if not me.angry and me.clock >= me.call - EARLY and not close and near(me, CALLS_AT, NEAR_UP) then
    return me.drawn and "sheathe" or "send"
  end
  if close and me:chance(STRIKES) then return me.drawn and "slash" or "draw" end
  me.way = close and -1 or 1
  return "walk"
end

enemy.states.guard = {
  on_enter = function(me)
    me:stop()
    look(me)                                         -- (before he lets it go: his owl looks the way he does)
    me.owned = me:let_go("owl")
    show(me, "stand")
  end,
  each_frame = function(me)
    if near(me, WAKES, WAKES) or me:was_hit() then return "wake" end
    if not near(me, 300, 200) then look(me) end      -- (as long as you can't see him well: from which side will you come?)
  end,
}

enemy.states.wake = {                                -- he waits until his owl is in the air
  on_enter = function(me)
    me.clock, me.call = 0, WAKE_FOR
    look(me)
  end,
  each_frame = function(me)
    ticks(me)
    if lost(me) then return "mourn" end
    if me:time_in_state() >= WAKE_FOR then return "send" end
  end,
}

enemy.states.send = {
  on_enter = function(me)
    me:stop()
    me.call = me.call + CALLS
    show(me, "send")
  end,
  each_frame = function(me)
    ticks(me)
    if me:time_in_state() >= SEND_FOR then return choose(me) end
  end,
}

enemy.states.sheathe = {                             -- he needs his hand free for that
  on_enter = function(me)
    me:stop()
    me.drawn = false
    show(me, "sheathe")
  end,
  each_frame = function(me)
    ticks(me)
    if me:time_in_state() >= SHEATHE_FOR then return "send" end
  end,
}

enemy.states.walk = {                                -- a few steps to you, or away from you when you are close
  on_enter = function(me)
    show(me, me.angry and (me.drawn and "hurry_drawn" or "hurry") or me.drawn and "walk_drawn" or "walk")
  end,
  each_frame = function(me)
    ticks(me)
    if lost(me) then return "mourn" end
    if can_step(me, me.way) then me:velocity(me.side * me.way * (me.angry and ANGRY_SPEED or WALK_SPEED), me:vy()) else me:stop() end
    if me:time_in_state() >= (me.angry and WALK_FOR / 2 or WALK_FOR) then return choose(me) end
  end,
}

local function strikes(picture, after, lasts)        -- he winds up, and the blow carries him forward
  return {
    on_enter = function(me)
      me:stop()
      me.drawn, me.speed = true, 0
      show(me, picture)
    end,
    each_frame = function(me)
      ticks(me)
      local t = me:time_in_state()
      if t >= after then
        me.speed = me.speed == 0 and BLOW_SPEED or me.speed * BLOW_KEEPS ^ (me:frame_time() * 60)
        if can_step(me, 1) then me:velocity(me.side * me.speed, me:vy()) else me:stop() end
      end
      if t >= lasts then
        me:stop()
        return choose(me)
      end
    end,
  }
end

enemy.states.draw = strikes("draw", DRAW_AFTER, DRAW_FOR)
enemy.states.slash = strikes("slash", SLASH_AFTER, SLASH_FOR)

enemy.states.mourn = {
  on_enter = function(me)
    me:stop()
    me.angry, me.step = true, 0
    if me.drawn then show(me, "sheathe") else me.step = SHEATHE_FOR end
    me.drawn = false
  end,
  each_frame = function(me)
    ticks(me)
    if me.step > 0 or me:time_in_state() >= SHEATHE_FOR then
      if me.step >= 0 then
        me.step = -me:time_in_state() - 0.001
        show(me, "kneel")
      end
    end
    if me.step < 0 and me:time_in_state() + me.step >= MOURN_FOR then return choose(me) end
  end,
}
