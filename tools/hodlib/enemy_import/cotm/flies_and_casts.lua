-- Flies to its place, hovers there and casts
local enemy = hod.enemy("enemy")

enemy.values = {angle = 0, speed = 0, beat = 0, near = false, spell = 1, way = 1, over = 0, under = 0, side = 1, made = 0, let = false, floats = false}
enemy.first = "arrive"

local spot                                           -- where its place is: how far to the right, how far down

local function your_feet(me)                         -- how far below it your feet are (you are seen at the middle of your body)
  return me:dy("player") + 20
end

local function ahead_of_you(me)                      -- how far you are ahead of it (below 0: behind it)
  return me:facing_player() and math.abs(me:dx("player")) or -math.abs(me:dx("player"))
end

local function in_reach(x, y)                        -- a shot can start at most 512 pixels away: one that you ran away from is left out
  return math.abs(x) <= 500 and math.abs(y) <= 500
end

local function bob(me)                               -- it always floats up and down a little: its speed down
  me.beat = (me.beat + me:frame_time() / BOB_FOR) % 1
  return BOB * 2 * math.pi / BOB_FOR * math.cos(2 * math.pi * me.beat)
end

-- Could it still reach the point at this speed? Not when the point lies inside the circle it flies while turning.
local function reaches(me, x, y, off, speed)
  local round = speed / math.rad(TURN_SPEED)         -- how wide it turns
  local side = off < 0 and -1 or 1
  local a = math.rad(me.angle)
  local across, down = x + math.sin(a) * round * side, y - math.cos(a) * round * side
  return across * across + down * down >= round * round
end

local function steer(me, x, y)                       -- towards a point that far away, in a soft curve
  local dt = me:frame_time()
  local off = (math.deg(math.atan(y, x)) - me.angle + 180) % 360 - 180
  local most = TURN_SPEED * dt
  local faster, slower = math.min(TOP_SPEED, me.speed + SPEED_UP * dt), math.max(0, me.speed - SPEED_UP * dt)
  if math.abs(off) <= most or reaches(me, x, y, off, faster) then me.speed = faster
  elseif not reaches(me, x, y, off, me.speed) then me.speed = slower end
  me.angle = me.angle + math.max(-most, math.min(most, off))
end

enemy.states.arrive = function(me)
  me:gravity(false)
  me:walls(false)
  me.angle = me:dx("player") < 0 and 180 or 0
  return "fly"
end

enemy.states.fly = {
  on_enter = function(me)
    me:play("walk")
    me.near = false
  end,
  each_frame = function(me)
    local x, y = spot(me)
    local brakes = me.near                           -- (from the frame after it got there)
    me.near = me.near or math.abs(x) <= NEAR and math.abs(y) <= NEAR
    if brakes then
      me.speed = me.speed - SLOW_DOWN * me:frame_time()
      if me.speed <= 0 then
        me.speed = 0
        me:velocity(0, 0)                            -- (else it floats on for a frame, and drifts away over time)
        return "cast"
      end
    else
      steer(me, x, y)
    end
    local a = math.rad(me.angle)
    if math.abs(math.cos(a)) > 0.01 then me:face(math.cos(a) < 0 and "left" or "right") end
    me:velocity(math.cos(a) * me.speed, math.sin(a) * me.speed + bob(me))
  end,
}

enemy.states.hover = {
  on_enter = function(me) me:play("walk") end,
  each_frame = function(me)
    if me:time_in_state() >= HOVER_FOR then
      me:velocity(0, 0)
      return "fly"
    end
    me:velocity(0, bob(me))
  end,
}
