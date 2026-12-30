-- Leaps up when it sees you and keeps in the air beside you. Then it breathes fire or cuts at you with both claws
-- To turn round it flies a slow loop: be behind it then. Before the claws it backs off for a second.
local enemy = hod.enemy("enemy")

enemy.values = {x = 0, y = 0, side = -1, to_x = 0, to_y = 0, at_x = 0, at_y = 0, step = 0, turns = false}
enemy.first = "crouch"

local function look(me)                               -- turns to you, and keeps which way that is: 1 right, -1 left
  local x = me:dx("player")
  me:face("player")
  if x ~= 0 then me.side = x > 0 and 1 or -1 end
end

local function go(me, x, y)                           -- to this place, counted from where the state began
  local dt = me:frame_time()
  me:velocity((x - me.at_x) / dt, (y - me.at_y) / dt)
  me.at_x, me.at_y = x, y
end

local function alone(me)                             -- nobody within about a screen of it: then it hangs still, and comes no farther through the walls
  if math.abs(me:dx("player")) <= 384 and math.abs(me:dy("player") + 20) <= 240 and me:distance("player") < 1000 then return false end
  me:velocity(0, 0)
  return true
end

enemy.states.crouch = {
  on_enter = function(me)
    me:gravity(false)
    me:walls(false)
    show(me, "wait")
    look(me)
  end,
  each_frame = function(me)
    if math.abs(me:dx("player")) <= SEES and math.abs(me:dy("player") + 20) <= SEES_HIGH or me:was_hit() then return "leap" end
  end,
}

enemy.states.leap = {
  on_enter = function(me)
    look(me)
    show(me, "crouch")
    me.step = 0
  end,
  each_frame = function(me)
    local t = me:time_in_state() - CROUCH_FOR
    if t < 0 then return end
    if t >= LEAP_FOR then return "fly" end
    if me.step == 0 then
      me.step = 1
      show(me, "leap")
    end
    local left = 1 - t / LEAP_FOR                    -- backwards and up, slower and slower
    me:velocity(-me.side * LEAP_AWAY * left, -LEAP_UP * left)
  end,
}

enemy.states.fly = {
  on_enter = function(me)
    if me.turns then                                 -- (it has flown its loop)
      me:turn()
      me.side = -me.side
    end
    me.turns = false
    show(me, "fly")
    me.x, me.y = 0, 0
  end,
  each_frame = function(me)
    if alone(me) then return end
    local dt, x, y = me:frame_time(), me:dx("player") - me.side * BESIDE, me:dy("player") + 20 - ABOVE
    me:velocity(me.x, me.y)
    local far = math.max(1, math.sqrt(x * x + y * y))
    me.x, me.y = me.x + x / far * PULL * dt, me.y + y / far * PULL * dt
    local fast = math.sqrt(me.x ^ 2 + me.y ^ 2)
    if fast > FLY_SPEED then me.x, me.y = me.x / fast * FLY_SPEED, me.y / fast * FLY_SPEED end
    if not me:every(BEAT) then return end
    me:sound("SAR_EN_JDVIL_WING")
    if me:time_in_state() > BEAT / 2 then             -- after each beat of its wings it chooses
      if not me:facing_player() then return "turn_round" end
      if me:chance(ATTACKS) then return "breathe" end
      if me:chance(ATTACKS) then return "back_off" end
    end
  end,
}

enemy.states.turn_round = {
  on_enter = function(me)
    show(me, "turn")
    me.at_x, me.at_y = 0, 0
  end,
  each_frame = function(me)
    local way = 2 * math.pi * math.min(1, me:time_in_state() / TURN_FOR)
    go(me, me.side * LOOP_X * (1 - math.cos(way)), -LOOP_Y * math.sin(way))
    if me:time_in_state() >= TURN_FOR then
      show(me, "turned")
      me.turns = true
      return "fly"
    end
  end,
}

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

enemy.states.breathe = {
  on_enter = function(me)
    me:stop()
    me.step = 0
  end,
  each_frame = function(me)
    local before = me.step
    if shows(me, {{"fly", WARNS_FOR}, {"breath_in", BREATH_IN_FOR}, {"breathe", BREATHES_FOR}, {"breath_out", BREATH_OUT_FOR}}) then return "fly" end
    if me.step == 3 and before ~= 3 then
      me:sound("SAR_EN_JDVIL_FIRE")
      me:shoot("flame", {speed = 0, angle = 0})
    end
  end,
}

enemy.states.back_off = {
  on_enter = function(me)
    me:sound("SAR_EN_JDVIL_ATK")
    me:stop()
    me.step = 0
  end,
  each_frame = function(me)
    local before = me.step
    if shows(me, {{"fly", WARNS_FOR}, {"back", BACK_FOR}}) then return "cut" end
    if me.step == 2 and before ~= 2 then
      me.to_x = math.max(-CUT_FAR, math.min(CUT_FAR, me:dx("player")))    -- it cuts at where you are now
      me.to_y = me:dy("player") + 20 + CUT_LOW
      me:velocity(-me.side * BACK_X, -BACK_Y)
    end
  end,
}

enemy.states.cut = {
  on_enter = function(me)
    show(me, "cut")
    me.at_x, me.at_y = 0, 0
  end,
  each_frame = function(me)
    local way = math.min(1, me:time_in_state() / CUT_FOR) * math.pi / 2
    go(me, me.to_x * (1 - math.cos(way)), me.to_y * math.sin(way))
    if me:time_in_state() >= CUT_FOR then
      me.x = me.to_x * math.sin(math.pi / 2 / (CUT_FOR * 60))             -- its last speed ahead, a tick
      return "climb"
    end
  end,
}

enemy.states.climb = {
  on_enter = function(me) me.at_x, me.at_y = 0, 0 end,
  each_frame = function(me)
    local way = math.min(1, me:time_in_state() / CLIMB_FOR)
    go(me, me.x * CLIMB_FOR * 60 * (way - way * way / 2), -CLIMBS * (1 - math.cos(way * math.pi)) / 2)
    if way >= 1 then
      return "brake"
    end
  end,
}

enemy.states.brake = {
  on_enter = function(me)
    me:stop()
    show(me, "brake")
  end,
  each_frame = function(me)
    if me:time_in_state() >= BRAKE_FOR then return "fly" end
  end,
}
