-- A ghost that glows and fades as it drifts to and fro. When it sees you it floats at you and slows down close by
-- When you are behind it it fades away, and comes back turned to you: strike it while it glows, it is hard to see after that.
local enemy = hod.enemy("enemy")

local BRAKES, BRAKES_MORE = 3, 0.9                   -- how hard it slows down close by (3: it loses half its speed in a quarter of a second), and how much harder right at you

enemy.values = {side = -1, x = 0, y = 0, base = 0, at_y = 0, wave = 0, glow = 0, gone = 0, angry = false, hit = false, cries = false, back = false}
enemy.first = "drift"

local function slow(me, v, by)                       -- what is left of a speed that loses one part in "by" each tick
  return v * (1 - 1 / by) ^ (me:frame_time() * 60)
end

local function shine(me)                             -- it glows and fades; true: in this frame it is at its darkest, once each time
  local before = me.glow
  me.glow = (before + me:frame_time() / GLOW_LAP) % 1
  me.solid = 50 + 50 * math.sin(2 * math.pi * me.glow)
  me:opacity(me.solid)
  return before < 0.75 and me.glow >= 0.75
end

local function alone(me)                             -- nobody within about a screen of it: then it hangs still, and comes no farther through the walls
  if math.abs(me:dx("player")) <= 384 and math.abs(me:dy("player") + 20) <= 240 and me:distance("player") < 1000 then return false end
  me:velocity(0, 0)
  return true
end

local function comes_back(me)                          -- it has faded away: it turns round, and is there again on its other side
  if me.back then
    me:turn()
    me.side = -me.side
    me:teleport(me.side * COMES_BACK, 0)
  end
  me.back = false
end

local function bob(me)                               -- up and down around the height it flies at
  local dt = me:frame_time()
  me.wave = (me.wave + dt / WAVE_LAP) % 1
  local y = WAVE * math.sin(2 * math.pi * me.wave)
  local vy = me.y + (y - me.at_y) / dt
  me.at_y = y
  me:velocity(me.x, vy)
end

local function limit(v)
  return math.max(-FLY_SPEED, math.min(FLY_SPEED, v))
end

-- One way of its flight towards you: pulled when you are more than "still" away; nearer than "near" it slows down, the harder the closer it is
local function towards(me, v, off, still, near, pull)
  local dt, far = me:frame_time(), math.abs(off)
  if far > still then v = v + (off > 0 and pull or -pull) * dt end
  if far < near then v = v * math.exp(-(BRAKES + BRAKES_MORE * (1 - far / near)) * dt) end
  return limit(v)
end

enemy.states.drift = {
  on_enter = function(me)
    me:gravity(false)
    me:walls(false)
    show(me, "float")
    comes_back(me)
    if me.gone == 0 then
      me:face("player")
      me.side = me:dx("player") > 0 and 1 or -1
      me.x, me.wave, me.glow = me.side * FLY_SPEED, me:random(0, 1), me:random(0, 1)
      me.at_y = WAVE * math.sin(2 * math.pi * me.wave)     -- (it starts somewhere on its wave)
    end
    me.gone = 0
  end,
  each_frame = function(me)
    shine(me)
    if me:was_hit() then me.hit = true end            -- (from then on, for good)
    local x = me:dx("player") * me.side
    if me.hit or x >= 0 and x <= SEES and math.abs(me:dy("player") + 20) <= SEES then
      me.angry = true
      me.cries = me:chance(33)
      return "chase"
    end
    me.x = limit(me.x + me.side * PULL_X * me:frame_time())
    bob(me)
    me.gone = me.gone + math.abs(me.x) * me:frame_time()
    if me.gone > WANDERS then return "fade" end
  end,
}

enemy.states.chase = {
  on_enter = function(me)
    comes_back(me)
    if me.cries then me:sound("STRM_EN_SPKTR_V01") end
    me.cries = false
  end,
  each_frame = function(me)
    shine(me)
    if alone(me) then return end
    if me:was_hit() then me.hit = true end
    local x, y = me:dx("player"), me:dy("player") + 20 + me.at_y - HIGHER / 2      -- (y: from the height it flies at to a little above your feet)
    if x * me.side < 0 then return "fade" end
    me.x = towards(me, me.x, x, me.hit and 0 or NEAR, me.hit and 0 or NEAR, PULL_X)      -- (struck once, it doesn't stop before you any more)
    me.y = towards(me, me.y, y, HIGHER / 2, me.hit and HIGHER / 2 or SAME_HEIGHT, PULL_Y)
    bob(me)
  end,
}

enemy.states.fade = {                                 -- it slows down until it can't be seen; then it turns round
  on_enter = function(me) end,
  each_frame = function(me)
    me.x, me.y = slow(me, me.x, FADE_SLOWS), slow(me, me.y, FADE_SLOWS)
    bob(me)
    if me:was_hit() then me.hit, me.angry = true, true end
    if not shine(me) then return end
    me.back = true
    if me.angry then return "chase" end
    me.gone = -WANDERS
    return "drift"
  end,
}

-- The lantern in his hand. It stays bright while he fades, so it tells you where he is; when he changes sides it is in his other hand, at the same place
local LIGHTS = 10                                    -- its light lingers: so many lights, one behind the other (the last one of its data is the newest)
local BRIGHT, FAINT = 0.5, 0.04                      -- how solid the newest is, and the oldest
local LIGHT_WIDE = 17                                -- pixels
local HANGS, SWINGS = 8, 45                          -- pixels from the hand down to its flame, and how far it swings, in degrees
local FLICKERS = 4 / 60                              -- seconds: the glow round its flame is there half of that time
local TOO_FAR = 12                                   -- pixels in one frame: he was put somewhere else, so all of it goes along

local function lights_up(me)                         -- whenever a state begins: what another PC told may be from before he turned, or from before the lantern was lit
  if not me.lamp then me.lamp = {time = 0, aside = 0, swing = me.glow + me.wave, was = {}} end      -- (on every PC: each one's own)
  local looks = me.side > 0 and "right" or "left"
  for n = 1, LIGHTS do me:part_show("trail", n, true) end
  me:part_opacity("glow", 1, 53)
  me:part_show("lamp", 1, true)
  me:part_show("hand", 1, true)
  me:part_play("lamp", 1, "lamp_" .. looks)
  me:part_play("hand", 1, "hand_" .. looks)
end

-- One light lies over the other. So each only adds what makes it as bright as it should be together with the older ones under it: all of them while he
-- hangs still, few when he flies
local function shines(me, places)
  for n = 1, LIGHTS do
    local p, through = places[n], 1
    for older = 1, n - 1 do
      local o = places[older]
      local apart = math.sqrt((p.x - o.x) ^ 2 + (p.y - o.y) ^ 2) / LIGHT_WIDE
      if apart < 1 then through = through * (1 - o.adds * math.sqrt(1 - apart)) end
    end
    local all = FAINT + (BRIGHT - FAINT) * (n - 1) / (LIGHTS - 1)
    p.adds = math.max(0, 1 - (1 - all) / through)
    me:part_move("trail", n, p.x, p.y)
    me:part_opacity("trail", n, 100 * p.adds)
  end
end

local function swings(me)                            -- in each frame of each state
  local lamp, was = me.lamp, me.lamp.was
  local now, other_hand = lamp.time + me:frame_time(), lamp.side ~= me.side
  lamp.time, lamp.aside = now, lamp.aside * math.exp(-5 * me:frame_time())
  if other_hand then
    lamp.side = me.side
    lights_up(me)
  end
  local turn = SWINGS * math.sin(2 * math.pi * (lamp.swing + now / SWING_LAP))
  local x, y = -me.side * LAMP_BEHIND, LAMP_BELOW
  me:part_move("hand", 1, 0, 0)
  me:part_opacity("hand", 1, me.solid or 100)        -- (he is solid until he begins to glow)
  local hook_x, hook_y = x - me:dx("home"), y - me:dy("home")                    -- (places in the room are told from his home)
  if lamp.x then
    local far_x, far_y = hook_x - lamp.x, hook_y - lamp.y
    if other_hand and math.abs(far_x) > TOO_FAR then   -- (another PC told that he has turned, and he isn't on his other side here yet: it glides over to that hand)
      lamp.aside = lamp.aside - far_x
    elseif math.abs(far_x) > TOO_FAR or math.abs(far_y) > TOO_FAR then
      for _, p in ipairs(was) do p.x, p.y = p.x + far_x, p.y + far_y end
    end
  end
  lamp.x, lamp.y = hook_x, hook_y
  x, hook_x = x + lamp.aside, hook_x + lamp.aside
  me:part_move("lamp", 1, x, y, turn)
  local flame_x, flame_y = x - HANGS * math.sin(math.rad(turn)), y + HANGS * math.cos(math.rad(turn))
  me:part_move("glow", 1, flame_x, flame_y)
  me:part_show("glow", 1, now % FLICKERS < FLICKERS / 2)
  was[#was + 1] = {at = now, x = flame_x - x + hook_x, y = flame_y - y + hook_y}
  while #was > 2 and was[2].at <= now - TRAIL_FOR do table.remove(was, 1) end
  local i, places = #was, {}
  for n = LIGHTS, 1, -1 do                           -- each where the flame was a while ago
    local at = now - TRAIL_FOR * (LIGHTS - n) / (LIGHTS - 1)
    while i > 1 and was[i].at > at do i = i - 1 end
    local older, newer = was[i], was[i + 1] or was[i]
    local part = math.max(0, math.min(1, (at - older.at) / math.max(newer.at - older.at, 0.001)))
    places[n] = {x = older.x + (newer.x - older.x) * part - hook_x + x, y = older.y + (newer.y - older.y) * part - hook_y + y}
  end
  shines(me, places)
end

for _, state in pairs(enemy.states) do
  local begins, frame = state.on_enter, state.each_frame
  state.on_enter = function(me)
    begins(me)
    lights_up(me)
    swings(me)
  end
  state.each_frame = function(me)
    local to = frame(me)
    swings(me)
    return to
  end
end
