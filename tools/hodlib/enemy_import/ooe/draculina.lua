-- Rises from her rest when you come near and glides about above you: she drops on you when she is right over you, else she sends out a bat
-- Keep moving, so that she is never straight above you. While she sends the bat she hangs still in the air: hit her then. One blow is enough for the bat.
local enemy = hod.enemy("enemy")

enemy.values = {to_x = 0, to_y = 0, x = 0, y = 0, clock = 0, step = 0}
enemy.first = "rests"

local function feet(me)                              -- how far your feet are below her (you are seen at the middle of your body)
  return me:dy("player") + 20
end

local function pick(me)                              -- a new place to be, somewhere above you
  me.to_x, me.to_y = me:random(-AROUND, AROUND), -(ABOVE + me:random(0, ABOVE_MORE))
  me.clock = 0
end

local function slows(me, by)                         -- she runs out: one part in "by" of her speed is lost each tick
  local keeps = (1 - 1 / by) ^ (me:frame_time() * 60)
  me.x, me.y = me.x * keeps, me.y * keeps
  me:velocity(me.x, me.y)
end

local function pull(speed, off, dt)                  -- faster towards her place; near it gently, and braked
  local far = math.abs(off) > NEAR
  if not far then speed = speed * (1 - 1 / BRAKES) ^ (dt * 60) end
  speed = speed + (off > 0 and 1 or -1) * (far and PULL_FAR or PULL_NEAR) * dt
  return math.max(-TOP_SPEED, math.min(TOP_SPEED, speed))
end

-- Shows her pictures one after the other, by the state's own clock. true: the last one is over
local function shows(me, list)
  local t, n = me:time_in_state(), 1
  while n <= #list and t >= list[n][2] - 0.001 do
    t, n = t - list[n][2], n + 1
  end
  if n > #list then return true end
  if n ~= me.step then
    me.step = n
    show(me, list[n][1])
  end
  return false
end

enemy.states.rests = {
  on_enter = function(me)
    me:face("player")
    show(me, "rest")
  end,
  each_frame = function(me)
    if me:was_hit() or math.abs(me:dx("player")) <= WAKES and math.abs(feet(me)) <= WAKES_UP then return "rises" end
  end,
}

enemy.states.rises = {                               -- she gets up
  on_enter = function(me)
    show(me, "wake")
    if me:chance(50) then me:sound(me:chance(50) and "STRM_EN_DRAKL_V01" or "STRM_EN_DRAKL_V04") end
  end,
  each_frame = function(me)
    if me:time_in_state() >= WAKE_FOR then return "takes_off" end
  end,
}

local function climbs(picture, from)                 -- up, faster at first, and she spreads her wings. from: how far above her point it begins
  return {
    on_enter = function(me)
      me:gravity(false)
      me:walls(false)
      me:face("player")
      if from > 0 then me:teleport(0, -from) end
      me.x, me.y, me.step = 0, -CLIMB_SPEED, 0
    end,
    each_frame = function(me)
      slows(me, CLIMB_SLOWS)
      if shows(me, {{picture, CLIMB_FOR}, {"spread", SPREAD_FOR}}) then return "glide" end
    end,
  }
end

enemy.states.takes_off = climbs("climb", STANDS_UP)
enemy.states.goes_up = climbs("up", 0)

enemy.states.glide = {
  on_enter = function(me)
    show(me, "glide")
    pick(me)
  end,
  each_frame = function(me)
    local dt = me:frame_time()
    if not me:has_player() or math.abs(me:dx("player")) > 600 or math.abs(feet(me)) > 600 then return me:velocity(0, 0) end      -- nobody left to go for, or you got away: she hangs where she is
    me:face("player")
    local x, y = me:dx("player") + me.to_x, feet(me) + me.to_y
    me.x, me.y = pull(me.x, x, dt), pull(me.y, y, dt)
    me:velocity(me.x, me.y)
    me.clock = me.clock + dt
    local there = x * x + y * y <= THERE * THERE
    if not there and me.clock <= GIVES_UP then return end
    if math.abs(me:dx("player")) < OVER_YOU then return "aims" end
    if there and me:chance(SENDS) then
      me.clock = (1.5 - (me:time_in_state() / BEAT + 0.5) % 1) * BEAT        -- (to the end of a beat of her wings, half a one at least)
      return "settles"
    end
    pick(me)
  end,
}

enemy.states.aims = {                                -- to a place straight above you, gently off and gently there, and a short stop
  on_enter = function(me)
    me.to_x, me.to_y = me:dx("player"), feet(me) - DIVES_FROM
    me.clock = math.max(AIMS_LEAST, math.sqrt(me.to_x ^ 2 + me.to_y ^ 2) / AIM_SPEED)
    show(me, "aim")
  end,
  each_frame = function(me)
    local t = me:time_in_state()
    local pace = t < me.clock and math.pi / 2 / me.clock * math.sin(math.pi * t / me.clock) or 0
    me:velocity(me.to_x * pace, me.to_y * pace)
    if t >= me.clock + STOPS_FOR then return "dives" end
  end,
}

enemy.states.dives = {                               -- down with a kick
  on_enter = function(me)
    me.x, me.y, me.step = 0, FALL_SPEED, 0
  end,
  each_frame = function(me)
    if me:time_in_state() < DROPS_FOR then
      me.y = me.y + FALL * me:frame_time()
      me:velocity(0, me.y)
    else
      slows(me, BRAKES)
    end
    if shows(me, {{"drop", DROPS_FOR}, {"kick", KICK_FOR}, {"kick_end", KICK_END_FOR}}) then return "goes_up" end
  end,
}

local function bat(me)                               -- at your chest: ahead, or down, never up or behind her
  local x = me:random(-BAT_CIRCLES, BAT_CIRCLES) - 4   -- (it circled her: now a bit before her, now behind; it is seen after its first step)
  local ahead, up = math.max(1, math.abs(me:dx("player")) - x), BAT_AIMS - BAT_UP - feet(me)
  me:shoot("bat", {speed = BAT_SPEED, angle = math.max(-90, math.min(0, math.deg(math.atan(up, ahead)))), x = x, y = -BAT_UP})
end

enemy.states.settles = {                             -- she comes to rest, her wings still beating
  each_frame = function(me)
    me:face("player")
    slows(me, SEND_SLOWS)
    if me:time_in_state() >= me.clock then return "sends" end
  end,
}

enemy.states.sends = {                               -- she opens her arms, and the bat flies out
  on_enter = function(me)
    me.step = 0
    me:face("player")
    me:sound(me:chance(50) and "STRM_EN_DRAKL_V02" or "STRM_EN_DRAKL_V06")
  end,
  each_frame = function(me)
    slows(me, SEND_SLOWS)
    local before = me.step
    if shows(me, {{"opens", OPENS_FOR}, {"holds", HOLDS_FOR}, {"closes", CLOSES_FOR}}) then return "glide" end
    if before == 1 and me.step == 2 then bat(me) end
  end,
}
