-- Specter (spec00): its own AI, written down (docs/research/ai_copies/spec00.md). Think 0x822E6720, state +0xF3A4
-- (asked for in +0xF3A8, entered by 0x822E6780). Speeds: it accelerates 30 px/s^2 up to 100 px/s, brakes 45 px/s^2 to
-- turn. Every frame (0x822E64A8) it floats 20 px up and down (once in 4 s) and its picture fades in and out
-- (|sin|, once in 4 s). Its death is always its own (it fades out, with its sound).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("spec00")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {near = 0, spd = 0, wave = 0, glow = 0}

enemy.states.start = function(me)
  me.near = me:random(64, 80)           -- 64 + random 0..16 px (picked again each time state 0 starts)
  me.spd = 0
  me.wave = me:random(0, 360)           -- (its two phases start at random)
  me.glow = me:random(0, 180)
  return "glide"
end

-- state 0 (0x822E6C80): glides on, facing the player; turns when the player is behind and farther than `near`
enemy.states.glide = function(me)
  me.wave = me.wave + 90 * me:frame_time()  -- (its float: 20 px, pi/2 rad a second)
  me.glow = me.glow + 45 * me:frame_time()  -- (its fade: pi/4 rad a second)
  if me.glow > 360 then
    me.glow = 0
  end
  me:offset(0, 20 * math.sin(math.rad(me.wave)))
  me:opacity(math.abs(math.sin(math.rad(me.glow))) * 100)
  me.spd = math.min(me.spd + 0.0083, 1.67)
  me:walk_forward(math.abs(me.spd * 60))
  if me.spd >= 1 then                   -- its decisions wait until it is up to 60 px/s
    if me:distance("home") >= 576 then
      return "go_home"                  -- 0x822E7AA0: 576 px or more from home
    end
    if me:distance("player") > me.near and not me:facing_player() then
      return "brake"
    end
    if me:every(1) then                 -- its 1 s timer +0xF3FC; a player within 192 px (0x822E7B18) starts the chase
      if me:distance("player") < 192 then
        if me:facing_player() then
          return "chase"
        end
        return "brake"
      end
    end
  end
end

-- state 1 (0x822E6F80): brakes, flips round (its picture moves 11.5 px), then glides again
enemy.states.brake = function(me)
  me.wave = me.wave + 90 * me:frame_time()
  me.glow = me.glow + 45 * me:frame_time()
  if me.glow > 360 then
    me.glow = 0
  end
  me:offset(0, 20 * math.sin(math.rad(me.wave)))
  me:opacity(math.abs(math.sin(math.rad(me.glow))) * 100)
  me.spd = me.spd - 0.0125
  me:walk_forward(math.max(me.spd, 0) * 60)
  if me.spd <= 0 then
    me.spd = 0
    me:turn()
    me.near = me:random(64, 80)
    return "glide"
  end
end

-- state 2 (0x822E7130): flies at the player, accelerating as in glide, until within 8 px
enemy.states.chase = function(me)
  me.wave = me.wave + 90 * me:frame_time()
  me.glow = me.glow + 45 * me:frame_time()
  if me.glow > 360 then
    me.glow = 0
  end
  me:offset(0, 20 * math.sin(math.rad(me.wave)))
  me:opacity(math.abs(math.sin(math.rad(me.glow))) * 100)
  me.spd = math.min(me.spd + 0.0083, 1.67)
  me:fly_toward("player", math.abs(me.spd * 60))
  if me:distance("player") < 8 then
    me.near = me:random(64, 80)
    return "glide"
  end
  if me:distance("home") >= 576 then
    return "go_home"
  end
end

-- state 3 (0x822E74C0): flies back toward home until within 28.8 px
enemy.states.go_home = function(me)
  me.wave = me.wave + 90 * me:frame_time()
  me.glow = me.glow + 45 * me:frame_time()
  if me.glow > 360 then
    me.glow = 0
  end
  me:offset(0, 20 * math.sin(math.rad(me.wave)))
  me:opacity(math.abs(math.sin(math.rad(me.glow))) * 100)
  me.spd = math.min(me.spd + 0.0083, 1.67)
  me:go_home(math.abs(me.spd * 60))
  if me:distance("home") < 28.8 then
    me.near = me:random(64, 80)
    return "glide"
  end
end
