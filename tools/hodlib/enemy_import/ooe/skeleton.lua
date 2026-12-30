-- Walks to and fro before you, now a little nearer, now a little farther, and throws bones at you in a high arc
-- The bone comes down where you stood: keep walking. Close to you it only backs away.
local enemy = hod.enemy("enemy")

enemy.values = {thrown = false, stepped = false}
enemy.first = "wait"

local function near(me, x, up)                       -- (measured from its feet to yours)
  return math.abs(me:dx("player")) <= x and math.abs(me:dy("player") + 20 - FEET) <= up
end

local function turns_to_you(me)                      -- at the second step of each round
  local late = me:time_in_state() % LAP >= STEP_FOR
  if late and not me.stepped then me:face("player") end
  me.stepped = late
  return not late
end

local function can_step(me, way)                     -- is there floor, and no wall, where it wants to go? (it can only look ahead)
  if way < 0 then me:turn() end
  local free = not me:wall_ahead() and not me:ledge_ahead()
  if way < 0 then me:turn() end
  return free
end

local function go(me, way)
  if not can_step(me, way) then return me:stop() end
  local side = me:facing_player() == (me:dx("player") > 0) and 1 or -1
  me:velocity(side * way * WALK_SPEED, me:vy())
end

enemy.states.wait = {
  on_enter = function(me)
    me:stop()
    show(me, "walk")
  end,
  each_frame = function(me)
    me:face("player")
    if me:was_hit() or near(me, WAKES, WAKES) then return "come" end
  end,
}

enemy.states.come = {
  on_enter = function(me)
    show(me, "walk")
    me.stepped = false
  end,
  each_frame = function(me)
    local first = turns_to_you(me)
    go(me, 1)
    if first and math.abs(me:dx("player")) < THROWS_AT and me:chance(THROWS * me:frame_time() * 60) then return "throw" end
    if near(me, TOO_NEAR, TOO_NEAR) then return "back_off" end
  end,
}

enemy.states.back_off = {
  on_enter = function(me)
    show(me, "walk")
    me.stepped = false
  end,
  each_frame = function(me)
    local first = turns_to_you(me)
    go(me, -1)
    if not near(me, WAKES, TOO_NEAR) then return "come" end
    if first and not near(me, TOO_NEAR, TOO_NEAR) and me:chance(THROWS_BACK * me:frame_time() * 60) then return "throw" end
  end,
}

enemy.states.throw = {                               -- a step, a stand while it lets go, and it walks on
  on_enter = function(me)
    me:face("player")
    show(me, "throw")
    me.thrown = false
  end,
  each_frame = function(me)
    local t = me:time_in_state()
    if t < STANDS_FROM or t >= STANDS_TO then go(me, 1) else me:stop() end
    if t >= BONE_AFTER and not me.thrown then
      me.thrown = true
      local ahead, up = me:facing_player() and math.abs(me:dx("player")) / BONE_THERE or 0, BONE_RISE
      me:shoot(BONE, {speed = math.sqrt(ahead * ahead + up * up), angle = math.deg(math.atan(up, ahead)), x = BONE_X, y = -BONE_Y})
    end
    if t < THROW_FOR then return end
    me:face("player")
    if near(me, TOO_NEAR, TOO_NEAR) then return "back_off" end
    return "come"
  end,
}
