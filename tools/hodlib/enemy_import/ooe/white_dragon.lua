-- A bony dragon that grows out of its place and sways to and fro; it breathes fire, spits balls of fire, or shoots forward with its whole length
-- Only its head can be hurt. Before each attack it comes to rest with its mouth open: hit it then, and be gone before it lets loose.
local enemy = hod.enemy("enemy")

enemy.values = {balls = 3, kind = 0, sent = 0, roars = 0, awake = false}
enemy.first = "sway"

-- Its poses, the same as in the pictures (hodlib/enemyimport_dragon.py): link n (the head: 16) stands n times a step away from its root.
-- The step ahead and down, how far it swings ahead and up and down, where both waves are (1: once round); k: ticks
local WAVE = 2 * math.pi
local LUNGES = {0, 20, 40, 60}                       -- degrees down
local LOOKS = {-30, 0, 30}

local function rests(k, lasts)                       -- how far a wave still goes that slows down to nothing in that time
  return k - k * k / (2 * lasts)
end

local poses = {
  sway = function(k) return 6 + math.sin(WAVE * k / 256), 0, 2, 2.5, k / 128, k / 64 end,
  breath_1 = function(k) return 5, 0, 2 * (1 - k / 24), 2.5, 0.5 + rests(k, 24) / 128, rests(k, 24) / 64 end,
  breath_2 = function() return 5, 0, 0, 2.5, 0.59375, 0.1875 end,
  breath_3 = function() return 5, 0, 0, 2.5, 0.59375, 0.1875 end,
  breath_4 = function(k) return 5 + k / 52, 0, 2 * math.min(1, k / 16), 2.5, 0.59375 + k / 128, 0.1875 + k / 64 end,
  lunge_1 = function(k) return math.max(2.5, 5 - k / 8), 0, 2 - k / 16, 2.5, 0.5 + k / 128, k / 64 end,
  lunge_2 = function(k) return 2.5, 0, 0, 2.5, 0.75, 0.5 + k / 60 end,
  lunge_3 = function(k, me)
    local a, u = math.rad(LUNGES[me.kind]), math.min(k, 16) / 2
    return 2.5 + u * math.cos(a), u * math.sin(a), 0, 2.5 * (1 - math.min(k, 16) / 16), 0.75, 0.5
  end,
  lunge_4 = function(k, me)
    local a, u = math.rad(LUNGES[me.kind]), k / 32
    local x, y = 2.5 + 8 * math.cos(a), 8 * math.sin(a)
    return x + (6 - x) * (1 - (1 - u) ^ 3), y * (1 - u), 2 * u, 2.5 * u, 0.75 + k / 128, 0.5 + k / 64
  end,
  balls_1 = function(k) return 5, 0, 2 * (1 - k / 60), 2.5, 0.5 + rests(k, 60) / 128, (k + rests(k, 60)) / 128 end,
  balls_2 = function(k) return 5, 0, -2.5 * math.abs(math.sin(WAVE * k / 64)), 2.5, 0.25, 0.703125 + k / 128 end,
  balls_3 = function(k, me)
    local from, u = (0.703125 + me.balls % 4 / 4) % 1, k / 32
    local far = from < 0.9 and 1 - from or 2 - from
    return 5 + u, 0, 2 * math.min(1, k / 16), 2.5, 0.75 + k / 128, from + far * u
  end,
}

local function place(me, n, k, pose)                 -- where link n is: pixels ahead and down (k: at that tick of its pose; left out: now)
  k = k or me:time_in_state() * 60
  local x, y, wide, high, a, b = poses[pose or me:state()](k, me)
  return n * (x + wide * math.sin(WAVE * (a + n / 16))), n * (y + high * math.sin(WAVE * (b + n / 32)))
end

local function side(me)                              -- the way it looks: 1 right, -1 left
  return me:facing_player() == (me:dx("player") > 0) and 1 or -1
end

local function body_hurts(me)                        -- each link every fourth frame, as in its own game
  local first = math.floor(me:time_in_state() * 60) % 4
  for n = first, 15, 4 do
    local x, y = place(me, n)
    me:attack_box(x - 4, y - 4, x + 4, y + 4)
  end
end

local function aims(me, up, k, pose)                 -- from its head to you: pixels ahead and down
  local x, y = place(me, 16, k, pose)
  return side(me) * me:dx("player") - x, me:dy("player") + 20 - up - y
end

local function nearest(list, value)
  local best = 1
  for i, v in ipairs(list) do
    if math.abs(v - value) < math.abs(list[best] - value) then best = i end
  end
  return best
end

local function plays(picture, lasts, next, sound, last)      -- a pose after the other, and its body hurts all the while (last: done at its end)
  return {
    on_enter = function(me)
      show(me, picture)
      if sound then me:sound(sound) end
    end,
    each_frame = function(me)
      body_hurts(me)
      if me:time_in_state() < lasts then return end
      if last then last(me) end
      return next
    end,
  }
end

enemy.states.sway = {
  on_enter = function(me)
    me:gravity(false)
    me:walls(false)
    me:stop()
    if not me.awake then me:face("player") end       -- it can't turn: it is rooted the way it looks when you first come near
    show(me, "sway")
  end,
  each_frame = function(me)
    me.awake = true
    body_hurts(me)
    if me:time_in_state() < SWAYS_FOR then return end
    if not me:has_player() then return "sway" end
    if me:chance(BALLS_CHANCE) then return "balls_1" end
    local x, y = aims(me, 16, me:random(0, 256))      -- (from any moment of its sway: here it always begins at the same one, so that its poses join)
    if math.abs(x) < NEAR and math.abs(y) < NEAR_UP then return "breath_1" end
    return "lunge_1"
  end,
}

enemy.states.breath_1 = plays("breath_1", 24 / 60, "breath_2", GROWL)
enemy.states.breath_2 = plays("breath_2", GATHERS_FOR, "breath_3")
enemy.states.breath_3 = {
  on_enter = function(me)
    show(me, "breath_3")
    me.sent, me.roars = 0, 1
  end,
  each_frame = function(me)
    body_hurts(me)
    local t = me:time_in_state()
    if t >= BREATHES_FOR then return "breath_4" end
    if t >= me.roars * ROARS_EACH then
      me.roars = me.roars + 1
      me:sound(FIRE)
    end
    if t < me.sent * FLAME_EACH then return end
    me.sent = me.sent + 1
    local x, y = place(me, 16)
    local down = 45 * math.sin(WAVE * t * 60 / 64)
    me:shoot("flame", {speed = FLAME_SPEED, angle = -down + me:random(-SPREAD, SPREAD), x = x + MOUTH * math.cos(math.rad(down)), y = y + MOUTH * math.sin(math.rad(down))})
  end,
}
enemy.states.breath_4 = plays("breath_4", 52 / 60, "sway")

enemy.states.balls_1 = plays("balls_1", 1, "balls_2", nil, function(me)          -- it looks at you once, and spits that way
  local x, y = aims(me, 48, 0, "balls_2")
  me.kind = nearest(LOOKS, x > 0 and math.deg(math.atan(y, x)) or 0)
end)
enemy.states.balls_1.on_enter = function(me)
  show(me, "balls_1")
  me:sound(GROWL)
  me.balls = me:random_int(BALLS_LEAST, BALLS_MOST)
end
enemy.states.balls_2 = {
  on_enter = function(me)
    me.sent = 0
    show(me, string.format("balls_2_%d", me.kind))
  end,
  each_frame = function(me)
    body_hurts(me)
    local t = me:time_in_state()
    if t >= me.balls * BALL_EACH then return "balls_3" end
    if t < me.sent * BALL_EACH then return end
    me.sent = me.sent + 1
    local x, y = place(me, 16)
    me:sound(SPIT)
    me:shoot("ball", {speed = BALL_SPEED, angle = -LOOKS[me.kind], x = x, y = y})
  end,
}
enemy.states.balls_3 = {
  on_enter = function(me) show(me, string.format("balls_3_%d", (me.balls % 4 + 1))) end,
  each_frame = function(me)
    body_hurts(me)
    if me:time_in_state() >= 32 / 60 then return "sway" end
  end,
}

enemy.states.lunge_1 = plays("lunge_1", 32 / 60, "lunge_2")
enemy.states.lunge_2 = plays("lunge_2", GATHERS_FOR, "lunge_3", nil, function(me)       -- it takes aim: straight ahead or down, never up, as in its own game
  local x, y = math.abs(me:dx("player")), math.abs(me:dy("player") + 20 - 16)
  me.kind = nearest(LUNGES, math.deg(math.atan(y, x)))
end)
enemy.states.lunge_3 = {
  on_enter = function(me)
    show(me, string.format("lunge_3_%d", me.kind))
    me:sound(SNAP)
    me.sent = 0
  end,
  each_frame = function(me)
    body_hurts(me)
    local t = me:time_in_state()
    if t >= 16 / 60 and me.sent == 0 then
      me.sent = 1
      show(me, string.format("stretched_%d", me.kind))
    end
    if t >= 16 / 60 + STRETCHED_FOR then return "lunge_4" end
  end,
}
enemy.states.lunge_4 = {
  on_enter = function(me) show(me, string.format("lunge_4_%d", me.kind)) end,
  each_frame = function(me)
    body_hurts(me)
    if me:time_in_state() >= 32 / 60 then return "sway" end
  end,
}
