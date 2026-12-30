-- A great starfish that rolls along on its arms, one arm at a time, and rests after each
-- It tips over slowly at first and comes down fast: go past it while it rests. It never turns to follow you, only at walls; where the floor ends it rolls back.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, speed = 0, turned = 0, x = 0, y = 0, asks = false, over = false}
enemy.first = "land"

local HALF = 36                                       -- between two of its five arms it is 72 degrees round

local function hurts(me)                               -- its middle, and the end of each arm wherever it is: nothing between them
  me:attack_box(-20, -20, 20, 20)
  for arm = 0, 4 do
    local at = math.rad(72 * arm + me.turned)
    local x, y = 34 * math.sin(at), -34 * math.cos(at)
    me:attack_box(x - 7, y - 7, x + 7, y + 7)
  end
end

enemy.states.land = {                                 -- it falls until two of its arms stand on the floor
  on_enter = function(me)
    show(me, "star")
    me:gravity(true)
    me:stop()
    me:face("player")
    me.side = me:dx("player") > 0 and 1 or -1         -- 1 right, -1 left
  end,
  each_frame = function(me)
    hurts(me)
    if me:on_ground() then return "roll" end
  end,
}

enemy.states.roll = {                                 -- it tips over the arm in front: its middle goes round the arm's tip
  on_enter = function(me)
    if me.over or me:wall_ahead() or me:ledge_ahead() then
      me:turn()
      me.side = -me.side
    end
    me.over, me.asks = false, true
    me:gravity(false)
    me.speed, me.turned, me.x, me.y = 0, 0, 0, 0
  end,
  each_frame = function(me)
    local dt = me:frame_time()
    me.speed = me.speed + TIPS * dt
    me.turned = math.min(2 * HALF, me.turned + me.speed * dt)
    local at = math.rad(me.turned - HALF)
    local x, y = ARM * (math.sin(at) + math.sin(math.rad(HALF))), ARM * (math.cos(at) - math.cos(math.rad(HALF)))
    if me:wall_ahead() then x = me.x end
    me:velocity(me.side * (x - me.x) / dt, (me.y - y) / dt)
    me.x, me.y = x, y
    turned(me, me.side * me.turned)
    hurts(me)
    if me.turned >= 2 * HALF then return "rest" end
  end,
}

enemy.states.back = {                                 -- there was no floor under the next arm: the same way back, then it goes the other way
  on_enter = function(me)
    me:gravity(false)
    me.speed, me.turned, me.x, me.y = 0, 2 * HALF, 2 * ARM * math.sin(math.rad(HALF)), 0
  end,
  each_frame = function(me)
    local dt = me:frame_time()
    me.speed = me.speed + TIPS * dt
    me.turned = math.max(0, me.turned - me.speed * dt)
    local at = math.rad(me.turned - HALF)
    local x, y = ARM * (math.sin(at) + math.sin(math.rad(HALF))), ARM * (math.cos(at) - math.cos(math.rad(HALF)))
    me:velocity(me.side * (x - me.x) / dt, (me.y - y) / dt)
    me.x, me.y = x, y
    turned(me, me.side * me.turned)
    hurts(me)
    if me.turned <= 0 then return "rest" end
  end,
}

enemy.states.rest = {
  on_enter = function(me)
    me:sound("SAR_EN_HITOD_FOOT")                     -- the next arm came down
    turned(me, 0)                                      -- all its arms are the same
    me:gravity(not me.asks)
    me:stop()
    me.speed = 0                                      -- (how long it has rested here. Where another PC decides, the state is older than that: it would be over too soon, and hurt nobody while it waits for that PC's word)
  end,
  each_frame = function(me)
    hurts(me)
    me.speed = me.speed + me:frame_time()
    if me.asks then                                   -- is there floor under it? (a moment, a pixel a frame down)
      me:velocity(0, 60)
      if me.speed < 0.04 and not me:on_ground() then return end
      me.asks, me.over = false, not me:on_ground()
      me:gravity(true)
      me:stop()
      if me.over then return "back" end
    end
    if me:dy("home") < -LOST then me:teleport_home() end                 -- it rolled into a pit
    if me.speed >= (me:hard_mode() and RESTS_HARD or RESTS) - 0.001 and me:on_ground() then return "roll" end
  end,
}
