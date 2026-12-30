-- A great floating head that circles around you. Then it opens its mouth and comes for you, or lashes out with its tongue
-- The tongue reaches far ahead of it, but only there: get behind it, it needs a moment to turn round.
local enemy = hod.enemy("enemy")

enemy.values = {x = 0, y = 0, clock = 0, rest = 0, turning = 0, step = 0, side = -1, from_x = 0, from_y = 0, bites = false, anew = false}
enemy.first = "start"

local plays = show
local function show(me, picture)
  plays(me, picture)
  me.anew = true                                     -- (the shimmer starts the same animation again, too)
end

local function look(me)                               -- turns to you, and keeps which way that is: 1 right, -1 left
  local x = me:dx("player")
  me:face("player")
  if x ~= 0 then me.side = x > 0 and 1 or -1 end
end

local function alone(me)                             -- nobody within about a screen of it: then it hangs still, and comes no farther through the walls
  if math.abs(me:dx("player")) <= 384 and math.abs(me:dy("player") + 20) <= 240 and me:distance("player") < 1000 then return false end
  me:velocity(0, 0)
  return true
end

local function pull(me, x, y, much, most)             -- faster and faster to this place, but never faster than that
  local far, dt = math.max(1, math.sqrt(x * x + y * y)), me:frame_time()
  me.x, me.y = me.x + x / far * much * dt, me.y + y / far * much * dt
  local fast = math.sqrt(me.x ^ 2 + me.y ^ 2)
  if fast > most then me.x, me.y = me.x / fast * most, me.y / fast * most end
  me:velocity(me.x, me.y)
end

-- Shows its pictures one after the other, by the state's own clock, so no frame is lost between two. true: the last one is over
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

local function struck(me)                             -- a blow while its mouth is wide open: it cries and is thrown back
  if not me:was_hit() then return end
  local x, y = me:dx("player"), me:dy("player")
  local far = math.max(1, math.sqrt(x * x + y * y))
  me.x, me.y = me.x - x / far * PUSHED, me.y - y / far * PUSHED
  me:sound("STRM_EN_ATAMA_V01")
end

local function stop_softly(me, lasts)                 -- what is left of the speed it came with
  local left = math.max(0, 1 - me:time_in_state() / lasts)
  me:velocity(me.from_x * left, me.from_y * left)
end

enemy.states.start = {
  on_enter = function(me)
    me:gravity(false)
    me:walls(false)
    look(me)
    show(me, "closed")
    me.rest = me:random(REST_LEAST, REST_MOST)
  end,
  each_frame = function(me) return "circle" end,
}

enemy.states.circle = {
  on_enter = function(me)
    me.turning = 0
    show(me, "closed")
  end,
  each_frame = function(me)
    if alone(me) then return end
    local dt, way = me:frame_time(), 2 * math.pi * me.clock / ROUND
    me.clock = me.clock + dt
    pull(me, me:dx("player") + RING_X * math.cos(way), me:dy("player") + 20 - ABOVE - RING_Y * math.abs(math.sin(way)), PULL, FLY_SPEED)
    if me.turning > 0 then                            -- it turns round, and glances about for a moment
      local before = me.turning
      me.turning = me.turning - dt
      if before > GLANCES_FOR and me.turning <= GLANCES_FOR then
        me:turn()
        me.side = -me.side
        show(me, "glance")
      elseif me.turning <= 0 then
        show(me, "blink")
      end
      return
    end
    if not me:facing_player() then
      me.turning = TURN_FOR + GLANCES_FOR
      show(me, "turn")
      return
    end
    me.rest = me.rest - dt
    if me.rest <= 0 then
      if me:chance(50) then return "gather" end
      if me:chance(50) then return "open" end
    end
  end,
}

enemy.states.open = {                                 -- its mouth opens, then it comes for you
  on_enter = function(me)
    me.step, me.from_x, me.from_y = 0, me.x, me.y
    me:sound("STRM_EN_ATAMA_V02")
  end,
  each_frame = function(me)
    stop_softly(me, OPEN_FOR)
    if shows(me, {{"open", OPEN_FOR}, {"gape", GAPE_FOR}}) then return "come" end
  end,
}

enemy.states.come = {
  on_enter = function(me)
    me.x, me.y = 0, 0
    show(me, "pant")
    me.bites = true                                  -- (its teeth are heard when this ends)
  end,
  each_frame = function(me)
    struck(me)
    pull(me, me:dx("player"), me:dy("player") + 20 - ABOVE, COME_PULL, COME_SPEED)
    if me:time_in_state() >= COME_FOR or not me:facing_player() or math.abs(me:dx("player")) <= BITES_X and math.abs(me:dy("player")) <= BITES_Y then return "close" end      -- (it shuts when it has you)
  end,
}

enemy.states.gather = {
  on_enter = function(me)
    me.step, me.from_x, me.from_y = 0, me.x, me.y
    me:sound("STRM_EN_ATAMA_V02")
  end,
  each_frame = function(me)
    stop_softly(me, GATHERS_FOR)
    if shows(me, {{"glance", GLANCE_FOR}, {"strain", GATHERS_FOR - GLANCE_FOR}, {"open", OPEN_FOR}, {"gape", GAPE_FOR}}) then return "take_aim" end
  end,
}

enemy.states.take_aim = {                             -- to a place in front of you, until its tongue can reach you
  on_enter = function(me)
    me.x, me.y = 0, 0
    show(me, "pant")
  end,
  each_frame = function(me)
    struck(me)
    pull(me, me:dx("player") - me.side * BEFORE_YOU, me:dy("player") + 20 - AIM_ABOVE, AIM_PULL, FLY_SPEED)
    if me:time_in_state() >= AIM_FOR or not me:facing_player() then return "close" end
    local x, y = me:dx("player") * me.side, me:dy("player") + 20
    if x >= 0 and x <= REACHES and y >= LASH_FROM and y <= REACHES then return "lash" end
  end,
}

enemy.states.lash = {
  on_enter = function(me)
    me:stop()
    me.step = 0
    me:sound("SAR_EN_ATAMA_BERO")
    me:sound("STRM_EN_ATAMA_V03")
  end,
  each_frame = function(me)
    local over = shows(me, {{"pant", OUT_AFTER}, {"tongue", LASH_FOR - OUT_AFTER - IN_AFTER}, {"pant", IN_AFTER}})
    if me.step == 2 and not over then me:attack_box(TONGUE_NEAR, TONGUE_TOP, TONGUE_FAR, TONGUE_BOTTOM) end
    if over then return "close" end
  end,
}

enemy.states.close = {
  on_enter = function(me)
    me:stop()
    show(me, "shut")
    if me.bites then me:sound("SAR_EN_ATAMA_KAMI") end
    me.bites = false
    me.x, me.y = 0, 0
  end,
  each_frame = function(me)
    if me:time_in_state() < SHUT_FOR then return end
    me.rest = me:random(REST_LEAST, REST_MOST)
    return "circle"
  end,
}

-- Three faint copies of its head circle closely around it, all the time. The tongue has none: there they show the open mouth alone
local function shimmer(me, dt)
  local s = me.shimmering
  if not s then
    s = {at = 0}
    me.shimmering = s
  end
  local name = (me.picture == "tongue" and "pant" or me.picture) .. (me.side > 0 and "_r" or "")      -- (the game mirrors an enemy, never its parts)
  local anew = s.name ~= name or me.anew and me.picture ~= "tongue"
  s.name, me.anew = name, false
  for n = 1, 3 do
    local way = 2 * math.pi * (s.at / SHIMMER_LAP - n / 3)
    if anew then
      me:part_play("shimmer", n, name)
      me:part_show("shimmer", n, true)
    end
    me:part_move("shimmer", n, SHIMMER_FAR * math.cos(way), SHIMMER_FAR * math.sin(way))
    me:part_opacity("shimmer", n, 32)
  end
  s.at = s.at + dt
end

for _, state in pairs(enemy.states) do               -- (at the start of every state and behind each of its frames)
  local enter, frame = state.on_enter, state.each_frame
  state.on_enter = function(me)
    if enter then enter(me) end
    shimmer(me, me:frame_time())                     -- (it has a frame of its own)
  end
  state.each_frame = function(me)
    local to = frame(me)
    shimmer(me, me:frame_time())
    return to
  end
end
