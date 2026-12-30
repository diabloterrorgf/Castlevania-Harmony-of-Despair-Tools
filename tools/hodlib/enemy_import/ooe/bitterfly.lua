-- Flutters round you, fades away when you leave it behind, and appears again above you
-- A hit that doesn't kill it makes it angry: for a moment it comes at you faster.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, clock = 0, far = 0, laps = 0, to_x = 0, to_y = 0}
enemy.first = "flutter"

local function look(me)                               -- turns to you, and keeps which way that is: 1 right, -1 left
  local x = me:dx("player")
  me:face("player")
  if x ~= 0 then me.side = x > 0 and 1 or -1 end
end

local function head(me)                               -- how far your head is below it (you are seen at the middle of your body)
  return me:dy("player") + 20 - HEAD
end

-- One frame of its flight: ahead at this speed, up and down in a small wave, and slowly to your height
local function flutter(me, speed, wave, lap, drift, near)
  local dt, turn = me:frame_time(), 2 * math.pi / lap
  local bob = wave * (math.sin(turn * (me.clock + dt)) - math.sin(turn * me.clock)) / dt
  local off = head(me) + wave * math.sin(turn * me.clock)      -- from the middle of its wave
  local sink = off > near and drift or off < -near and -drift or 0
  me.clock = me.clock + dt
  me:velocity(me.side * speed, bob + sink)
end

local function hard(me, normal, more)                -- a number that is another one in hard mode
  return me:hard_mode() and more or normal
end

local function flies_on(me, lap, drift, near)        -- as it does while it isn't angry
  flutter(me, hard(me, FLY_SPEED, FLY_SPEED_HARD), hard(me, WAVE, WAVE_HARD), lap, drift, near)
end

local function start(me, picture)
  me.clock = 0
  me:gravity(false)
  me:walls(false)
  show(me, picture)
end

enemy.states.flutter = {
  on_enter = function(me)
    look(me)
    start(me, "flutter")
    me.far = 0
  end,
  each_frame = function(me)
    if me:was_hit() then return "angry" end
    flies_on(me, hard(me, LAP, ANGRY_LAP), hard(me, SINK_SPEED, SINK_SPEED_HARD), SAME_HEIGHT)
    me.far = math.sqrt(me:dx("player") ^ 2 + head(me) ^ 2) >= FAR and me.far + me:frame_time() or 0
    if me.clock >= LAP then
      if me.far >= FAR_FOR then return "fade" end
      me.clock = 0
      look(me)
    end
  end,
}

enemy.states.fade = {
  on_enter = function(me) start(me, "fade") end,
  each_frame = function(me)
    flies_on(me, FADE_FOR, 0, 0)
    me:opacity(100 - 77 * math.min(1, me.clock / FADE_FOR))
    if me.clock >= FADE_FOR then return "gone" end
  end,
}

enemy.states.gone = function(me)
  me:stop()
  me:hide()
  me:wait(GONE_FOR)
  local way = math.rad(me:random(TURN_FROM, TURN_FROM + TURN_MORE))     -- above you, to your right
  me.to_x = me:dx("player") + math.cos(way) * APPEARS - me:dx("home")   -- (measured from its home: every PC of an online game then has the same place)
  me.to_y = head(me) + math.sin(way) * APPEARS - me:dy("home")
  return "appear"
end

enemy.states.appear = {
  on_enter = function(me)
    me:teleport(me:dx("home") + me.to_x, me:dy("home") + me.to_y)
    me:opacity(23)
    me:show()
    look(me)
    start(me, "fade")
  end,
  each_frame = function(me)
    flies_on(me, FADE_FOR, 0, 0)
    me:opacity(23 + 77 * math.min(1, me.clock / FADE_FOR))
    if me.clock >= FADE_FOR then
      me:opacity(100)
      return "flutter"
    end
  end,
}

enemy.states.angry = {
  on_enter = function(me)
    start(me, hard(me, "angry", "angry_fast"))
    me.laps = 0
  end,
  each_frame = function(me)
    flutter(me, hard(me, ANGRY_SPEED, ANGRY_SPEED_HARD), ANGRY_WAVE, ANGRY_LAP, hard(me, ANGRY_SINK, ANGRY_SINK_HARD), 0)
    if me.clock >= (me.laps + 1) * hard(me, ANGRY_LAP, ANGRY_LAP / 2) then      -- in hard mode it looks for you twice as often
      me.laps = me.laps + 1
      look(me)
      if me.laps >= hard(me, ANGRY_LAPS, ANGRY_LAPS_HARD) then return "flutter" end
    end
  end,
}
