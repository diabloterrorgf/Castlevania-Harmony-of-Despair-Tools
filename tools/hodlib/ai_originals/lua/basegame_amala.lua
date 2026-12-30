-- Amalaric Sniper (amala): its own AI, written down (docs/research/ai_copies/amala.md). Its think's states 1-9 below;
-- its aimed shot is its own code (attack own 1: animation 2, its sound, the bullet at frame 53, then its rest; attack own 2:
-- its special).
-- It floats: no walls, no gravity. Its death is always its own (it fades out).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("amala")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {side = 0, dirx = 0, diry = 0, still = 0, flipped = false, hidden = 0, sp = 0, tx = 0, ty = 0}

local function sign(x) return x > 0 and 1 or x < 0 and -1 or 0 end  -- 1, -1 or 0

enemy.states.start = function(me)       -- its placement: "Hidden" waits unseen; else it appears at once
  me.side = 1                           -- the side it faces (1 right, -1 left)
  me.dirx = -1                          -- its drift direction (a unit vector; its appearance leaves it pointing left)
  me.diry = 0
  me.still = 0
  me.flipped = false
  me.hidden = me:setting("Hidden")
  if me.hidden == 1 then
    me:hide()
    return "wait"
  end
  return "drop"
end

enemy.states.wait = function(me)        -- state 1: unseen until a player in its room is within 400 px across and up or down
  me:velocity(0, 0)
  if me:has_player() and math.abs(me:dx("player")) < 400 and math.abs(me:dy("player")) < 400
      and me:room("player") == me:room() then
    return "drop"
  end
end

enemy.states.drop = {                   -- state 2: shown 50 px up, it drops back (8 px a frame, 0.3 less each frame)
  on_enter = function(me)
    me:show()
    me:teleport(0, -50)
  end,
  each_frame = function(me)
    local f = me:time_in_state() * 60
    me:velocity(0, math.max(8 - 0.3 * f, 1) * 60)
    if me:time_in_state() > 0 and me:dy("home") <= 0 then
      me:velocity(0, 0)
      me:sound("SE_EN_AMALA_SHUTUGEN")  -- its appearing sound
      return "appear"
    end
  end,
}

enemy.states.appear = {                 -- state 3: animation 3 and a fade-in (5 % a frame), 50 frames and the animation's end
  on_enter = function(me)
    me:play("appear")
  end,
  each_frame = function(me)
    local f = me:time_in_state() * 60
    me:opacity(math.min(100, 5 * f))
    if f > 50 and me:animation_done() then
      me:play("hover")
      me:opacity(100)
      if me.hidden == 1 then
        return "aim"                    -- (after the Hidden wait it starts aiming at once)
      end
      return "drift"
    end
  end,
}

enemy.states.drift = function(me)       -- state 4: 25 px/s, its direction nudged at random toward its start each frame
  local kx = me:random(0, 0.03)
  local ky = me:random(0, 0.03)
  if me:dx("home") < 0 then
    kx = -kx
  elseif me:dx("home") == 0 then
    kx = 0
  end
  if me:dy("home") < 0 then
    ky = -ky
  elseif me:dy("home") == 0 then
    ky = 0
  end
  me.dirx = me.dirx + kx * me:frame_time() * 60
  me.diry = me.diry + ky * me:frame_time() * 60
  if me:distance("home") > 150 or me:room() ~= me:room("home") then
    me.dirx = me:dx("home")             -- too far from its start (150 px) or out of its room: heads straight back
    me.diry = me:dy("home")
  end
  local n = math.sqrt(me.dirx * me.dirx + me.diry * me.diry)
  if n > 0 then
    me.dirx = me.dirx / n
    me.diry = me.diry / n
  end
  me:velocity(me.dirx * 25, me.diry * 25)
  if me:has_player() and math.abs(me:dx("player")) < 400 and math.abs(me:dy("player")) < 400
      and me:room("player") == me:room() then
    me.hidden = 1                       -- (it has seen a player: from now on it comes back to aiming)
    me:velocity(0, 0)
    return "aim"
  end
  if me:animation_done() and me.dirx * me.side < 0 then
    return "turn"                       -- moving the other way: turns over
  end
end

enemy.states.aim = function(me)         -- state 5: keeps 100 px on its side of the player and 80 px above, shoots when still
  local gx = me:dx("player") - 100 * me.side
  local gy = me:dy("player") - 80
  local d = math.sqrt(gx * gx + gy * gy)
  if d > 1 then
    me.sp = 0.6                         -- 0.6 px a frame, slower within 100 px of its spot (d x 0.006)
    if d < 100 then
      me.sp = d * 0.006
    end
    me:velocity(gx / d * me.sp * 60, gy / d * me.sp * 60)
    me.still = 0
  else
    me:velocity(0, 0)
    me.still = me.still + me:frame_time()
  end
  if me.still > me:random(0.5, 2) then  -- still longer than a fresh random 0.5-2 s (rolled each frame): its aimed shot
    me.still = 0
    me:own_attack(1)
    return "shoot"
  end
  if me:animation_done() and me:random_int(0, 14) == 0 and me:dy("player") < -96 then
    return "rise"                       -- 1 in 15 at an animation's end, the player more than 96 px above it
  end
  if me:animation_done() and me:random_int(0, 59) == 0 and math.abs(me:dx("player")) < 300
      and math.abs(me:dy("player")) < 300 and me:room("player") == me:room() then
    me:own_attack(2)                    -- its special: 16 shots of its own, then 1 s
    return "special"                    -- 1 in 60 at an animation's end, the player within 300 px
  end
  if me:animation_done() and me:dx("player") * me.side < 0 then
    return "turn"                       -- the player on its other side: turns over
  end
end

enemy.states.turn = function(me)        -- state 6: turns over in 20 frames (its picture tips 5 degrees a frame, flips at 9)
  local f = math.floor(me:time_in_state() * 60)
  if f <= 9 then
    me:rotate(5 * f * me.side)
  elseif f <= 20 then
    if not me.flipped then
      me.flipped = true
      me.side = -me.side
      if me.side > 0 then
        me:face("right")
      else
        me:face("left")
      end
    end
    me:rotate((5 * f - 93) * -me.side)
  else
    me.flipped = false
    me:rotate(0)
    if me.hidden == 1 then
      return "aim"
    end
    return "drift"
  end
end

enemy.states.rise = {                   -- state 7: its turn-over, then a dash at 3.5 px a frame to 100 px beside / 80 above
  on_enter = function(me)
    me:play("rise")
    -- (its goal, fixed now, from its start: beside the player on its side)
    me.tx = me:dx("player") - me:dx("home") - 100
    if me:dx("player") < 0 then
      me.tx = me:dx("player") - me:dx("home") + 100
    end
    me.ty = me:dy("player") - me:dy("home") - 80
    me.sp = 3.5
    me.side = sign(me:dx("player"))
    if me.side == 0 then
      me.side = 1
    end
    me:face("player")
  end,
  each_frame = function(me)
    local f = math.floor(me:time_in_state() * 60)
    if f <= 9 then
      me:rotate(5 * f * me.side)
    elseif f <= 20 then
      me:rotate((5 * f - 93) * -me.side)
    else
      me:rotate(0)
    end
    local gx = me.tx + me:dx("home")
    local gy = me.ty + me:dy("home")
    local d = math.sqrt(gx * gx + gy * gy)
    if f > 60 then
      me.sp = me.sp * 0.9               -- after 1 s it brakes (x 0.9 a frame) until its animation ends
    end
    if d > 0 and f > 30 then
      me:velocity(gx / d * me.sp * 60, gy / d * me.sp * 60)
    else
      me:velocity(0, 0)
    end
    if f > 61 and me:animation_done() then
      me:velocity(0, 0)
      me:play("hover")
      return "aim"
    end
  end,
}

-- state 8: its own code: animation 2, sound 90, the bullet at frame 53, animation 1 for 1 s
enemy.states.shoot = function(me)
  me:velocity(0, 0)
  if me:time_in_state() > 141 / 60 then
    me:play("hover")
    return "aim"
  end
end

enemy.states.special = function(me)     -- state 9: its own code (tips 5 frames, animation 5, its 16 shots, 60 frames)
  me:velocity(0, 0)
  if me:time_in_state() > 216 / 60 then
    me:play("hover")
    return "aim"
  end
end
