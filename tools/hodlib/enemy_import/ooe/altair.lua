-- An eagle that carries a Flea Man to you and lets him fall just in front of you; when enough of them hop about, it swoops at you itself
-- Hit it before it is there, and its Flea Man is gone with it. When it stops in the air and rears up, it is about to swoop: go towards it, and it passes over you.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, x = 0, y = 0, since = 0, climbs = 0}
enemy.first = "circle"

local function feet(me) return me:dy("player") + 20 end

local function look(me)                              -- it will fly to you; side: 1 right, -1 left
  if me:dx("player") ~= 0 then me.side = me:dx("player") > 0 and 1 or -1 end
end

local function begins(me, picture)                   -- each move: it looks where it flies (in on_enter, so on every PC)
  me:face(me.side > 0 and "right" or "left")
  show(me, picture)
end

local function below(me, ahead, least, most)         -- are you in front of it, no farther than that, and so far below?
  local x = me:dx("player") * me.side
  return x >= 0 and x <= ahead and feet(me) >= least and feet(me) <= most
end

local function comes_back(me, ahead)              -- far past you it turns round in time, with another one or without; ahead: also when you overtook it
  me.since = me.since + me:frame_time()
  if not me:has_player() or math.abs(me:dx("player")) > 600 or math.abs(feet(me)) > 600 then return "circle" end      -- (it lost you)
  local x = me:dx("player") * me.side
  if me.since < COMES_EVERY * (me:hard_mode() and 0.5 or 1) or x > -FAR_PAST and not (ahead and x > 0) then return end
  look(me)
  me.since = 0
  me.climbs = feet(me) - HEIGHT                      -- (and back to its height above the floor you stand on, bit by bit)
  return me:let_go_alive("flea_man") < MOST and "carry" or "prowl"
end

local function flies(me, speed)
  local most = CARRY_SPEED * me:frame_time()
  local step = math.max(-most, math.min(most, me.climbs))
  me.climbs = me.climbs - step
  me:velocity(me.side * speed, step / me:frame_time())
end

enemy.states.circle = {                              -- to and fro where it was placed, until you come near
  on_enter = function(me)
    me:gravity(false)
    me:walls(false)
    begins(me, "carry")
  end,
  each_frame = function(me)
    if me:has_player() and math.abs(me:dx("player")) <= SEES and math.abs(feet(me)) <= SEES_UP then
      look(me)
      return "carry"
    end
    if me:dx("home") * me.side < -ROUND then
      me.side = -me.side
      me:face(me.side > 0 and "right" or "left")
    end
    me.climbs = me:dy("home")
    flies(me, CARRY_SPEED)
  end,
}

enemy.states.carry = {
  on_enter = function(me) begins(me, "carry") end,
  each_frame = function(me)
    flies(me, CARRY_SPEED)
    if below(me, DROP_AHEAD, -DROP_ABOVE, DROP_BELOW) then return "drop" end
    return comes_back(me)
  end,
}

enemy.states.drop = {
  on_enter = function(me)
    me:let_go("flea_man")
    me.since = 0
    show(me, "drop")
  end,
  each_frame = function(me)
    me:velocity(me.side * CARRY_SPEED, 0)
    if me:time_in_state() >= DROP_FOR then return "leave" end
  end,
}

enemy.states.leave = {
  on_enter = function(me) begins(me, "fly") end,
  each_frame = function(me)
    me:velocity(me.side * FLY_SPEED, 0)
    return comes_back(me, true)
  end,
}

enemy.states.prowl = {                               -- it carries nobody
  on_enter = function(me)
    me.since = 0
    begins(me, "fly")
  end,
  each_frame = function(me)
    flies(me, FLY_SPEED)
    if below(me, REARS_AHEAD, REARS_LEAST, REARS_MOST) then return "rear" end
    return comes_back(me)
  end,
}

enemy.states.rear = {
  on_enter = function(me)
    me.x = FLY_SPEED
    show(me, "rear")
  end,
  each_frame = function(me)
    me.x = me.x * REAR_SLOWS ^ (me:frame_time() * 60)
    me:velocity(me.side * me.x, 0)
    if me:time_in_state() >= REAR_FOR then return "swoop" end
  end,
}

enemy.states.swoop = {                               -- down in front of you, and up again faster and faster
  on_enter = function(me)
    me.x, me.y = SWOOP_SPEED, SWOOP_DOWN
    show(me, "swoop")
  end,
  each_frame = function(me)
    me:velocity(me.side * me.x, me.y)
    me.x = me.x + SWOOP_FASTER * me:frame_time()
    me.y = me.y - SWOOP_LIFTS * me:frame_time()
    if me.y < 0 and feet(me) >= HEIGHT + CLIMBS or me:time_in_state() > 3 then return "leave" end
  end,
}
