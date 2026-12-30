-- A one-eyed fruit with feelers that hops round you in the air. When its eye opens wide it burns the floor, from below itself outwards
-- The beam only shows where it goes, the fire hurts: when a star gathers before its eye, get behind it. It hangs still then: hit it.
local enemy = hod.enemy("enemy")

enemy.values = {clock = 0, x = 0, y = 0, at = 0, turning = 0, step = 0, wide = 0, floor = 0, lands = 0, last = 0, smokes = 0}
enemy.first = "start"

local function feet(me)                              -- how far below it your feet are
  return me:dy("player") + 20
end

local function near(me)                              -- far from everybody it hangs still, as in its game off the screen: it flies through walls and would come from anywhere
  return me:has_player() and math.abs(me:dx("player")) <= 384 and math.abs(feet(me)) <= 240
end

local function lifts(me, t)                          -- its arms go up as it takes aim, fast and then slower, and stay up
  arms(me, function(n) return ARM_UP + (arm_waved(me, n, t) - ARM_UP) * 0.75 ^ (t * 60) end)
end

local function hop(me)                               -- where to: a point that goes round above you
  local turn = 2 * math.pi * me.clock / RING_LAP
  local x = me:dx("player") + RING_X * math.cos(turn)
  local y = feet(me) - ABOVE + RING_Y * math.sin(turn)
  local far = math.max(1, math.sqrt(x * x + y * y))
  me.x, me.y, me.at, me.last = x / far * HOP, y / far * HOP, 0, 0
end

enemy.states.start = {
  on_enter = function(me)
    me.clock = me:random(0, RING_LAP)                 -- each one is somewhere else on its round, its arms too
    arms(me)                                          -- (it has them while it waits for you, too)
  end,
  each_frame = function() return "hop" end,
}

enemy.states.hop = {                                 -- each hop starts and ends gently
  on_enter = function(me)
    me:gravity(false)
    me:walls(false)
    show(me, "fly")
    me.turning = 0
    hop(me)
  end,
  each_frame = function(me)
    arms(me)
    if not near(me) then return me:velocity(0, 0) end
    local dt = me:frame_time()
    me.clock, me.at = me.clock + dt, me.at + dt
    if me.at > HOP_FOR + dt / 2 then                 -- there: it fires, or hops on
      if me.turning <= 0 and math.sqrt(me:dx("player") ^ 2 + (feet(me) - AIMS) ^ 2) < SEES and me:chance(FIRES) then return "wind_up" end
      me:velocity(0, 0)
      hop(me)
    else
      local way = (1 - math.cos(math.pi * math.min(1, me.at / HOP_FOR))) / 2
      me:velocity(me.x * (way - me.last) / dt, me.y * (way - me.last) / dt)
      me.last = way
    end
    if me.turning > 0 then
      me.turning = me.turning - dt
      if me.turning <= 0 then
        me:face("player")
        show(me, "fly")
      end
    elseif not me:facing_player() then
      me.turning = TURN_FOR
      show(me, "turn")
    end
  end,
}

enemy.states.wind_up = {                             -- its eye closes and opens wide, then a star gathers before it
  on_enter = function(me)
    me:velocity(0, 0)
    me.step, me.wide, me.floor = 0, 0, feet(me)
    show(me, "aim")
  end,
  each_frame = function(me)
    me:velocity(0, 0)
    me.clock = me.clock + me:frame_time()
    lifts(me, me:time_in_state())
    me.floor = math.max(me.floor, feet(me))          -- the floor: the lowest your feet have been
    if me.wide == 0 and me:time_in_state() >= AIM_FOR then      -- it stays open until the fire is over
      me.wide = 1
      show(me, "wide")
    end
    if me.step == 0 and me:time_in_state() >= OPENS_FOR then
      me.step = 1
      me:shoot("star", {speed = 0, x = 0, y = 0})
    end
    if me:time_in_state() >= OPENS_FOR + GATHERS_FOR then return "burn" end
  end,
}

enemy.states.burn = {                                -- ray after ray, from straight down outwards; where each lands, a fire
  on_enter = function(me)
    me.step, me.lands, me.smokes = 0, 0, 0
    me.floor = math.min(math.max(me.floor, 8), 480)                 -- (you are above it: it burns the air just below itself)
  end,
  each_frame = function(me)
    local t, far = me:time_in_state(), 500             -- (nothing starts farther from it than that)
    me:velocity(0, 0)
    me.clock = me.clock + me:frame_time()
    lifts(me, OPENS_FOR + GATHERS_FOR + t)
    if me.step < RAYS and t >= me.step * RAY_EACH - 0.001 then
      local way = SWINGS * (1 - math.cos(math.pi / 2 * me.step / (RAYS - 1)))
      local long = me.floor / math.cos(math.rad(way))
      me:shoot("ray", {speed = long / RAY_FOR, angle = way - 90, x = 0, y = 0})
      me:sound("SAR_EN_POKMN_LASER")
      me.step = me.step + 1
    end
    if me.lands < RAYS and t >= LANDS + me.lands * RAY_EACH - 0.001 then
      local way = SWINGS * (1 - math.cos(math.pi / 2 * me.lands / (RAYS - 1)))
      local x = me.floor * math.tan(math.rad(way))
      if x < far then
        me:shoot("fire", {speed = 0, x = x, y = me.floor + 4})
        me:sound("SAR_EN_POKMN_FIRE")
      end
      me.lands = me.lands + 1
    end
    if me.smokes < me.lands and t >= LANDS + me.smokes * RAY_EACH + SMOKE_AFTER - 0.001 then       -- thick smoke rises where each stood, by turns one of two clouds; it hurts nobody
      local way = SWINGS * (1 - math.cos(math.pi / 2 * me.smokes / (RAYS - 1)))
      local x = me.floor * math.tan(math.rad(way))
      if x < far then me:shoot(me.smokes % 2 == 0 and "smoke 1" or "smoke 2", {speed = 0, x = x, y = me.floor + 4}) end
      me.smokes = me.smokes + 1
    end
    if me.lands >= RAYS and t >= BURNS_FOR + RESTS then return "hop" end
  end,
}
