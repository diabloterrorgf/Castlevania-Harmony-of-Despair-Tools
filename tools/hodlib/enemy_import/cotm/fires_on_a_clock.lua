-- Stands guard and fires one fast bullet every few seconds
-- It looks at you a moment before it fires and not again until the next time: that is when to jump past it.
local enemy = hod.enemy("enemy")

enemy.values = {clock = 0, aims = false, fired = false}
enemy.first = "wake"

local function on_your_screen(me)                    -- it only fires at you while you can see it, too
  return math.abs(me:dx("player")) <= 300 and math.abs(me:dy("player") + 20) <= 180
end

enemy.states.wake = function(me)
  me:face("player")
  me.clock = me:random(0, EVERY)                     -- several of them don't fire at the same time
  return "stand"
end

enemy.states.stand = {
  on_enter = function(me) me:play("stand") end,
  each_frame = function(me)
    me.clock = me.clock + me:frame_time()
    if me.clock >= EVERY then
      me.clock = me.clock - EVERY
      me.aims = true
      me:face("player")
    end
    if me.aims and me.clock >= AIM_FOR then
      me.aims = false
      if on_your_screen(me) then return "fire" end
    end
  end,
}

enemy.states.fire = {
  on_enter = function(me)
    me:play("fire")
    me.aims, me.fired = false, false
  end,
  each_frame = function(me)
    me.clock = me.clock + me:frame_time()
    local t = me:time_in_state()
    if not me.fired and t >= BULLET_AFTER then
      me.fired = true
      me:shoot("bullet", {speed = BULLET_SPEED, x = MOUTH_X, y = MOUTH_Y})
    end
    if t >= FIRE_FOR then return "stand" end
  end,
}
