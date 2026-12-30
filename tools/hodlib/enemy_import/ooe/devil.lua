-- Throws flames and frost from close by, and flies over to you when you are far away
-- When it swings its arm the claw strikes right in front of it, and frost runs off along the floor: get well behind it, or jump the frost from farther off.
local enemy = hod.enemy("enemy")

local REST = 0.12                                    -- seconds it stands between two moves

enemy.values = {side = -1, plan = "", ahead = 0, fall = 0, flight = 0, fired = false, blocked = false}
enemy.first = "stand"

local function near(me)                              -- you are close enough for its attacks: before it, or just behind its back
  local x = me:dx("player") * me.side
  return x <= NEAR and x >= -NEAR_BEHIND and math.abs(me:dy("player") + 20) <= SEES_HIGH
end

local function look(me)                               -- turns to you, and keeps which way that is: 1 right, -1 left
  local x = me:dx("player")
  me:face("player")
  if x ~= 0 then me.side = x > 0 and 1 or -1 end
end

local WAYS = 32                                      -- so many ways its flame can point: "shot23d1e8", "shot23d1e8 1" ... each a little further down
local MOVES = {{"leap_and_fire", 50}, {"leap_ahead", 25}, {"frost", 25}}      -- out of 100

local function choose(me)
  local roll = me:random(0, 100)
  for _, move in ipairs(MOVES) do
    roll = roll - move[2]
    if roll < 0 then return move[1] end
  end
  return MOVES[1][1]
end

local function flame(up)                              -- its flame that points this way: degrees up from straight ahead
  local n = math.floor(-up / 360 * WAYS + 0.5) % WAYS
  return n == 0 and "shot23d1e8" or "shot23d1e8 " .. n
end

local function fly(me)                                -- one frame in the air: it falls as in its own game
  me.fall = me.fall + FALLS * me:frame_time()
  me:velocity(me.side * me.ahead, me.fall)
end

local function lift(me, ahead)
  me:gravity(false)
  show(me, "fly")
  me:teleport(0, -LIFT)
  me.ahead, me.fall = ahead, -LEAP_UP
end

enemy.states.stand = {
  on_enter = function(me)
    me:stop()
    look(me)
    show(me, "stand")
  end,
  each_frame = function(me)
    if me:time_in_state() < REST then return end
    if near(me) then
      me.plan = choose(me)
      return me.plan == "frost" and "frost" or "crouch"
    end
    if me.blocked and me:time_in_state() < WAITS_FOR then return end      -- (a wall stopped it: it doesn't try again at once)
    me.blocked, me.plan = false, "fly_over"
    return "crouch"
  end,
}

enemy.states.crouch = {                               -- before each leap
  on_enter = function(me)
    look(me)
    show(me, "crouch")
  end,
  each_frame = function(me)
    if me:time_in_state() >= CROUCH_FOR then return me.plan end
  end,
}

enemy.states.leap_ahead = {
  on_enter = function(me) lift(me, LEAP_AHEAD) end,
  each_frame = function(me)
    fly(me)
    if me.fall > 0 and me:on_ground() then
      me:stop()                                        -- (else it would be pressed into the floor once more, and through a thin one)
      return "land"
    end
  end,
}

enemy.states.leap_and_fire = {                        -- up, then it hangs there while it throws one flame at your head
  on_enter = function(me) lift(me, HOP_AHEAD) end,
  each_frame = function(me)
    fly(me)
    if me.fall > -TURNS_AT then return "fire_down" end
  end,
}

enemy.states.fire_down = {
  on_enter = function(me)
    me:velocity(0, 0)
    show(me, "fire_down")
    me.fired = false
  end,
  each_frame = function(me)
    if not me.fired and me:time_in_state() >= FIRE_DOWN_AFTER then
      me.fired = true
      local x, y = me:dx("player") * me.side - FLAME_X, me:dy("player") + 20 - CHEST + FLAME_DOWN_Y
      local up = x > 0 and -math.deg(math.atan(y, x)) or 0
      me:shoot(flame(up), {speed = FLAME_SPEED, angle = up, x = FLAME_X, y = -FLAME_DOWN_Y})
    end
    if me:time_in_state() >= FIRE_DOWN_FOR then
      me.fall = 0
      return "come_down"
    end
  end,
}

enemy.states.fly_over = {                             -- up, straight on until it sees you, down again
  on_enter = function(me)
    lift(me, HOP_AHEAD)
    me.flight = FLY_FOR + me:random(-FLY_VARIES, FLY_VARIES)
  end,
  each_frame = function(me)
    if me.ahead == HOP_AHEAD then
      fly(me)
      if me.fall <= -TURNS_AT then return end
      me.ahead = FLY_SPEED
      show(me, "fly")
    end
    me:velocity(me.side * me.ahead, 0)
    me.flight = me.flight - me:frame_time()
    if me.flight <= 0 or near(me) then
      me.fall, me.blocked = 0, me:wall_ahead()
      return "come_down"
    end
  end,
}

enemy.states.come_down = {
  on_enter = function(me) show(me, "fly") end,
  each_frame = function(me)
    fly(me)
    if me.fall > 0 and me:on_ground() then
      me:stop()                                        -- (else it would be pressed into the floor once more, and through a thin one)
      return "land"
    end
  end,
}

enemy.states.land = {
  on_enter = function(me)
    me:gravity(true)
    me:stop()
    show(me, "land")
  end,
  each_frame = function(me)
    if me:time_in_state() < LAND_FOR then return end
    if me.plan == "leap_ahead" and near(me) and me:chance(65) then return "flames" end      -- (it leapt at you for that)
    return "stand"
  end,
}

enemy.states.flames = {                               -- three at once: straight, up and down
  on_enter = function(me)
    look(me)
    show(me, "flames")
    me.fired = false
  end,
  each_frame = function(me)
    if not me.fired and me:time_in_state() >= FLAMES_AFTER then
      me.fired = true
      for i = -1, 1 do
        me:shoot(flame(i * FLAMES_ASIDE), {speed = FLAME_SPEED, angle = i * FLAMES_ASIDE, x = FLAME_X, y = -FLAME_Y})
      end
    end
    if me:time_in_state() >= FLAMES_FOR then return "stand" end
  end,
}

enemy.states.frost = {
  on_enter = function(me)
    look(me)
    show(me, "frost")
    me.fired = false
  end,
  each_frame = function(me)
    if not me.fired and me:time_in_state() >= FROST_AFTER then
      me.fired = true
      me:shoot("shot23cdc8", {speed = FROST_SPEED, angle = 0, x = FROST_X, y = 0})
    end
    if me:time_in_state() >= FROST_FOR then return "stand" end
  end,
}
