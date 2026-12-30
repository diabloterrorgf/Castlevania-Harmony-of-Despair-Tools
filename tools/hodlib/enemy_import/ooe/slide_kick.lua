-- Walks up to you, stands still for a second, then slides at you with a kick or throws something from afar
-- Before the slide it hops on the spot: jump then. Behind its back you are safe for a second, as it looks round only after it stood still.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, speed = 0, fall = 0, fired = false, turned = -1}
enemy.first = "wait"

local function zone(me)                              -- where you are, seen from it
  local x, y = me:dx("player") * me.side, me:dy("player") + 20
  if math.abs(x) > FAR or y < -SEES_UP or y > SEES_DOWN then return "away" end
  return x <= -1 and "behind" or x <= NEAR and "near" or x <= THROWS_AT and "middle" or "far"
end

local function look(me)                               -- turns to you, and keeps which way that is: 1 right, -1 left
  local x = me:dx("player")
  me:face("player")
  if x ~= 0 then me.side = x > 0 and 1 or -1 end
end

local function faces(me)                             -- it looks the way "side" says (at a state's beginning: what an old state does last can be lost with two PCs)
  me:face(me.side > 0 and "right" or "left")
end

local function free(me)                               -- floor and no wall ahead
  return not me:wall_ahead() and not me:ledge_ahead()
end

enemy.states.wait = {
  on_enter = function(me)
    show(me, "stand")
    look(me)
  end,
  each_frame = function(me)
    if math.abs(me:dx("player")) <= WAKES and math.abs(me:dy("player") + 20) <= SEES_UP or me:was_hit() then
      look(me)
      return "choose"
    end
  end,
}

enemy.states.stand = {
  on_enter = function(me)
    me:stop()
    show(me, "stand")
    me.fired = false
  end,
  each_frame = function(me)
    if not me.fired and me:time_in_state() >= WINGS_AFTER then      -- one beat of its wings
      me.fired = true
      me:sound(WING_SOUND)
    end
    if me:time_in_state() >= STAND_FOR then return "choose" end
  end,
}

enemy.states.choose = {
  on_enter = function(me)
    me:stop()
    faces(me)
    show(me, "stand")
  end,
  each_frame = function(me)
    local where, roll = zone(me), me:random(0, 100)
    if where == "behind" then return "turn" end
    if where == "near" then return roll < 50 and "hop" or roll < 75 and "lift" or "stand" end
    if where == "middle" then return roll < 50 and "lift" or "walk" end
    return where == "far" and "walk" or "stand"
  end,
}

enemy.states.turn = {
  on_enter = function(me) show(me, "turn") end,
  each_frame = function(me)
    if me:time_in_state() < TURN_FOR then return end
    me.side = -me.side
    return "choose"
  end,
}

enemy.states.walk = {                                 -- faster and faster, until you are near
  on_enter = function(me)
    look(me)
    show(me, "start")
    me.speed, me.fired, me.turned = 0, false, -1
  end,
  each_frame = function(me)
    if not me.fired and me:time_in_state() >= START_FOR then
      me.fired = true
      show(me, "walk")
    end
    me.speed = math.min(WALK_SPEED, me.speed + WALK_FASTER * me:frame_time())
    if not free(me) then
      if me.turned >= 0 and me:time_in_state() - me.turned < 0.5 then return "stand" end      -- (it has just turned round: no room for a walk)
      me:turn()
      me.side, me.turned = -me.side, me:time_in_state()
      if not free(me) then                            -- (no room to walk at all: it stays as it was)
        me:turn()
        me.side = -me.side
        return "stand"
      end
    end
    me:walk_forward(me.speed)
    if zone(me) == "near" then return "slow_down" end
  end,
}

enemy.states.slow_down = {
  on_enter = function(me) show(me, "slow_down") end,
  each_frame = function(me)
    me.speed = math.max(0, me.speed - WALK_SLOWS * me:frame_time())
    if free(me) then me:walk_forward(me.speed) else me:stop() end
    if me:time_in_state() >= SLOW_FOR then return "stand" end
  end,
}

enemy.states.hop = {                             -- straight up, really: the warning
  on_enter = function(me)
    show(me, "kick_ready")
    me:gravity(false)
    me.fall = -HOP_UP
  end,
  each_frame = function(me)
    me.fall = me.fall + HOP_FALLS * me:frame_time()
    me:velocity(0, me.fall)
    if me.fall > 0 and me:on_ground() then return "kick" end
  end,
}

enemy.states.kick = {
  on_enter = function(me)
    me:gravity(true)
    show(me, "kick")
    me:sound(KICK_SOUND)
    if me:chance(50) then me:sound(string.format("%s%d", VOICE, me:random_int(3, 5))) end
    me.speed = KICK_SPEED
  end,
  each_frame = function(me)
    if free(me) then me:walk_forward(me.speed) else me:stop() end
    local x = math.abs(me:dx("player"))               -- it brakes when it is at you, or after a while
    if x < KICK_ENDS or me:time_in_state() > KICK_RUNS then me.speed = math.max(0, me.speed - KICK_SLOWS * me:frame_time()) end
    if me:time_in_state() >= KICK_FOR then return "stand" end
  end,
}

enemy.states.lift = {
  on_enter = function(me)
    look(me)
    me.fired = false
    show(me, "lift")
    if me:chance(50) then me:sound(string.format("%s%d", VOICE, me:random_int(1, 2))) end
  end,
  each_frame = function(me)
    if not me.fired and me:time_in_state() >= LIFT_FOR - 0.001 then
      me.fired = true
      show(me, "throw")
      me:shoot(SHOT, {speed = SHOT_SPEED, angle = -SHOT_DOWN, x = SHOT_X, y = -SHOT_Y})
    end
    if me:time_in_state() >= LIFT_FOR + THROW_FOR then return "stand" end
  end,
}
