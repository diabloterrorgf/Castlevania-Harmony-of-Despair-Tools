-- A big eye that sleeps until you are under it or near it, then hangs around above your head
-- It never stays at one place for long, and it hurts by touch: strike it when it comes down. A blow throws it back, and for a second it keeps its eye shut.
local enemy = hod.enemy("enemy")

enemy.values = {x = 0, y = 0, to_x = 0, to_y = 0, clock = 0, blink = 0, pose = 0, shut = 0, side = -1, hurt = 0, struck = false, beat = -1}
enemy.first = "sleep"

local function alone(me)                             -- nobody within about a screen of it: then it hangs still, and comes no farther through the walls
  if math.abs(me:dx("player")) <= 384 and math.abs(me:dy("player") + 20) <= 240 and me:distance("player") < 1000 then return false end
  me:velocity(0, 0)
  return true
end

local function aim(me)                               -- another place in the air above you
  me.to_x = me:random(-BESIDE, BESIDE)
  me.to_y = -(ABOVE + me:random(0, ABOVE_MORE))
  me.clock = 0
end

local function steer(me, v, off)                     -- one way of its flight: at full pull from afar, softer when it is there
  local pull = math.abs(off) > CLOSE and PULL or PULL / 2
  v = v + (off > 0 and pull or -pull) * me:frame_time()
  return math.max(-FLY_SPEED, math.min(FLY_SPEED, v))
end

enemy.states.sleep = {
  on_enter = function(me)
    me:gravity(false)
    me:walls(false)
    show(me, "closed")
    me:face("player")
  end,
  each_frame = function(me)
    if me:was_hit() then                              -- (it is up at once then)
      me.struck = true
      return "fly"
    end
    if math.abs(me:dx("player")) <= WAKES_X and math.abs(me:dy("player") + 20) <= WAKES_Y then return "wake" end
  end,
}

enemy.states.wake = {
  on_enter = function(me) show(me, "open") end,
  each_frame = function(me)
    if me:time_in_state() >= OPEN_FOR then return "fly" end
  end,
}

local POSES = {"hang", "swing", "trail"}              -- its tail: straight down, or behind it, the faster it flies
local BLINKING = {"blink", "blink_swing", "blink_trail"}
local STRUCK = {"struck", "struck_swing", "struck_trail"}

local function pose(me)
  local fast = math.abs(me.x)
  local now = fast < SLOW and 1 or fast < FAST and 2 or 3
  local shut = me.hurt > LAST_BLINK and 2 or me.blink <= 0 and 1 or 0
  if now ~= me.pose or shut ~= me.shut then
    me.pose, me.shut = now, shut
    show(me, (shut == 2 and STRUCK or shut == 1 and BLINKING or POSES)[now])
  end
  if fast >= SLOW then
    me:face(me.x > 0 and "right" or "left")
    me.side = me.x > 0 and 1 or -1
  end
end

local sparks = function(me, on) end                  -- (what else is seen while it makes its lightning: floating_eye_sparks.lua)

enemy.states.fly = {
  on_enter = function(me)
    me.x, me.y = 0, 0
    me.blink, me.pose, me.shut = me:random(BLINKS, 2 * BLINKS), 0, 0
    me.hurt = 0
    if me.struck then me.hurt, me.blink = HURT_FOR, 0 end
    me.struck = false
    me.side = me:dx("player") > 0 and 1 or -1
    aim(me)
  end,
  each_frame = function(me)
    if me:was_hit() then                              -- thrown away from you, and then to another place
      local x, y = me:dx("player"), me:dy("player")
      local far = math.max(1, math.sqrt(x * x + y * y))
      me.x, me.y, me.hurt, me.blink = -x / far * PUSHED, -y / far * PUSHED, HURT_FOR, 0
      aim(me)
    end
    if alone(me) then
      sparks(me, false)
      return
    end
    local x, y = me:dx("player") + me.to_x, me:dy("player") + 20 + me.to_y
    me.x, me.y = steer(me, me.x, x), steer(me, me.y, y)
    me:velocity(me.x, me.y)
    me.clock = me.clock + me:frame_time()
    me.hurt = math.max(0, me.hurt - me:frame_time())
    if me.hurt <= LAST_BLINK then me.blink = me.blink - me:frame_time() end
    if me.blink <= -BLINK_FOR then me.blink = me:random(BLINKS, 2 * BLINKS) end
    pose(me)
    if LIGHTNING ~= "" then                           -- at the tip of its tail, and it goes along with it
      local beat = math.floor(me:time_in_state() / LIGHTNING_EACH)      -- (by how long it has been flying, the same on every PC of an online game: a ball more or less on one of them shifts nothing)
      local on = me.hurt <= 0 and math.abs(me:dx("player")) <= LIGHTNING_AT
      sparks(me, on)
      if beat ~= me.beat and on then
        local back = (me.pose - 1) / 2                -- (each ball is seen a moment longer than the next one takes to come, and hurts no longer then)
        me:shoot(LIGHTNING, {speed = math.sqrt(me.x ^ 2 + me.y ^ 2), angle = -math.deg(math.atan(me.y, me.x * me.side)), x = -TAIL_X * back, y = TAIL_LONG - TAIL_UP * back})
      end
      me.beat = beat
    end
    if me.clock > TRIES_FOR or x * x + y * y <= THERE ^ 2 then aim(me) end
  end,
}
