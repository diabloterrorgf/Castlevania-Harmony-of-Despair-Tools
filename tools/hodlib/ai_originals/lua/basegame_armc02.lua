-- Bat (armc02): its own AI, written down (docs/research/ai_copies/armc02.md). Its think's states 1-3 below; it has no
-- collision of its own (it flies through walls). Its activation first lifts it to the ceiling above its spot (its own
-- start-up code). Its death is always its own (a sound, then it is removed).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("armc02")
enemy.first = "hang"
-- its own values (me.<name>) and what they start as
enemy.values = {flaps = 0, side = 0, speed = 0, climb = 0, amp = 0, rate = 0, cur = 0, phase = 0, fade = 0}

enemy.states.hang = {                   -- state 1: hangs (animation 0, looped) until a player is in its box below it
  on_enter = function(me)
    me:velocity(0, 0)
    me:play("hang")
  end,
  each_frame = function(me)             -- its box: 200 px in front, 32 px behind, 0-160 px down, the player in its room
    me:velocity(0, 0)
    if me:has_player() and me:room("player") == me:room() and me:dy("player") >= 0 and me:dy("player") <= 160 then
      if me:facing_player() and math.abs(me:dx("player")) <= 200 or not me:facing_player()
          and math.abs(me:dx("player")) <= 32 then
        me:play("take_off")             -- it starts flapping
        me.flaps = 0
        return "takeoff"
      end
    end
  end,
}

enemy.states.takeoff = function(me)     -- state 2: flaps (animation 1, looped) for two wing cycles
  me:velocity(0, 0)
  if me:animation_done() then
    me.flaps = me.flaps + 1
  end
  if me.flaps >= 2 then
    me.side = 1                         -- it flies toward the player's side, and never turns back
    if me:dx("player") < 0 then
      me.side = -1
    end
    me.speed = me:random_int(600, 1199) * 0.1  -- 60-120 px/s
    me.climb = 0.5                      -- its climb or sink toward the player's height, px a frame
    me.amp = 1                          -- its wave, px a frame at its peak
    me.rate = 0.05                      -- its wave's phase step, radians a frame
    if me:hard_mode() then
      me.speed = me:random_int(1200, 1799) * 0.1
      me.climb = 1
      me.amp = 2
      me.rate = 0.1
    end
    me.amp = me.amp + me:random_int(-30, 29) * 0.01
    me.cur = 0
    me.phase = 0
    me.fade = 0
    me:play("fly")
    if me.side > 0 then
      me:face("right")
    else
      me:face("left")
    end
    return "fly"
  end
end

enemy.states.fly = function(me)         -- state 3: flies on with a wave, climbing or sinking toward the player's height
  local up = 0
  if me:has_player() and me:dy("player") >= 50 then
    up = me.climb
  elseif me:has_player() and me:dy("player") <= -50 then
    up = -me.climb
  end
  local wave = me.amp * math.sin(math.rad(me.phase * 180 / 3.14159265))
  -- its speed ramps up at 10 x its speed a second
  me.cur = math.min(me.speed, me.cur + me.speed * 10 * me:frame_time())
  me.phase = me.phase + me.rate * me:frame_time() * 60
  me:velocity(me.side * me.cur, (up + wave) * 60)  -- (its height moves (climb + wave) x dt x 60 px a frame)
  if me:room() ~= me:room("home") then  -- out of the room it started in: fades out (240 of 255 a second), then is gone
    local a = 255 - me.fade * 240
    if a <= 0 then
      return "gone"
    end
    me:opacity(a * 100 / 255)
    me.fade = me.fade + me:frame_time()
  end
  if me:animation_done() then
    me:sound("SE_EN_BAT_WING")          -- a flap sound at each wing cycle's end
  end
end

enemy.states.gone = function(me)        -- state 5: hidden (its own code removes it here)
  me:velocity(0, 0)
  me:opacity(0)
  me:hide()
  me:harmless(true)
end
