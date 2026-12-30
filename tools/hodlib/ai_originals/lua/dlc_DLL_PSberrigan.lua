-- Slogra (DLL_PSberrigan): its own AI, written down (docs/research/ai_copies/DLL_PSberrigan.md). Think 0x88D119F0,
-- state +17600: 1 idle 0x88D11EF0, 2 pace 0x88D12058, 3 attack 0x88D12360, 4 lose spear (inline), 5 dying 0x88D127A8
-- (its own death); sub-state +17604, timers +17612 / +17616, armed flag +17624; its animation numbers through the
-- table at 0x88D01DA0 (armed / unarmed). A hit below half HP while armed (any state) makes it lose the spear.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_PSberrigan")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {seen = false, armed = false, t = 0, dir = 0, pside = 0, spd = 0, wind = 0, v = 0, dec = 0}

local function sign(x) return x > 0 and 1 or x < 0 and -1 or 0 end  -- 1, -1 or 0

enemy.states.start = function(me)
  me.seen = false
  me.armed = true
  return "idle"
end

enemy.states.idle = {                   -- state 1: idle animation, a random 2-3 s
  on_enter = function(me)
    if me:was_hit() and me.armed and me:hp_percent() < 50 then
      return "lose_spear"
    end
    me:velocity(0, me:vy())
    if me.armed then
      me:play("stand")
    else
      me:play("unarmed_stand")
    end
    me.t = me:random(2, 3)
  end,
  each_frame = function(me)
    if me:was_hit() then                -- a hit wakes it at once (below half HP while armed: it loses the spear)
      if me.armed and me:hp_percent() < 50 then
        return "lose_spear"
      end
      return "pace"
    end
    if me.seen and me:room("player") ~= me:room() then  -- its latched sight lasts while the player stays in its room
      me.seen = false
    end
    if me:time_in_state() >= me.t then
      -- 0x88D11C40 (256, 80, no direction): same room, |dx| <= 256, |dy| <= 80
      if me.seen or me:room("player") == me:room() and math.abs(me:dx("player")) <= 256
          and math.abs(me:dy("player")) <= 80 then
        me.seen = true
        return "pace"
      end
      return "idle"
    end
  end,
}

enemy.states.lose_spear = {             -- state 4: the spear flies off (an effect of its own), animation 8
  on_enter = function(me)
    me:velocity(0, me:vy())
    me.armed = false
    me:play("lose_spear")
  end,
  each_frame = function(me)
    if me:animation_done() then
      return "idle"
    end
  end,
}

enemy.states.pace = {                   -- state 2, sub 0: its walk: back toward its start beyond 200 px, else 50/50
  on_enter = function(me)
    if math.abs(me:dx("home")) > 200 then
      me.dir = sign(me:dx("home"))
    elseif me:chance(50) then
      me.dir = -1
    else
      me.dir = 1
    end
    me:face("player")                   -- it always faces the player (so it may back away)
    if me:dx("player") >= 0 then
      me.pside = 1
    else
      me.pside = -1
    end
    me.spd = 47.952                     -- px/s (59.94 on Hard), x 1.5 without the spear
    if me:hard_mode() then
      me.spd = 59.94
    end
    if not me.armed then
      me.spd = me.spd * 1.5
    end
    if me.armed then
      me:play("walk")
    else
      me:play("unarmed_walk")
    end
    me.t = me:random(2, 3)
  end,
  each_frame = function(me)
    if me:was_hit() and me.armed and me:hp_percent() < 50 then
      return "lose_spear"
    end
    if not me:on_ground() then          -- airborne: stops and starts pacing over
      me:velocity(0, me:vy())
      return "pace"
    end
    me:velocity(me.dir * me.spd, me:vy())
    -- a player within 60 x 16 px on its walking side, a ledge ahead, or its time: stop
    if math.abs(me:dx("player")) <= 60 and math.abs(me:dy("player")) <= 16 and me:dx("player") * me.dir >= 0
        or me:ledge_ahead() or me:time_in_state() >= me.t then
      return "pace_end"
    end
  end,
}

enemy.states.pace_end = {               -- a 1 s pause (none on Hard), then its attack
  on_enter = function(me)
    me:velocity(0, me:vy())
    if me.armed then
      me:play("stand")
    else
      me:play("unarmed_stand")
    end
    if me:hard_mode() then
      return "attack"
    end
  end,
  each_frame = function(me)
    if me:was_hit() and me.armed and me:hp_percent() < 50 then
      return "lose_spear"
    end
    if me:time_in_state() >= 1 then
      return "attack"
    end
  end,
}

enemy.states.attack = function(me)      -- state 3: only at a player in front (its side when it started pacing)
  me:velocity(0, me:vy())
  if me:dx("player") * me.pside < 0 then
    return "idle"
  end
  if math.abs(me:dx("player")) < 200 then
    return "lunge"
  end
  if not me.armed then
    return "idle"
  end
  return "thrust"
end

enemy.states.lunge = {                  -- the wind-up: 0.5 s (0.867 s without the spear)
  on_enter = function(me)
    if me:was_hit() and me.armed and me:hp_percent() < 50 then
      return "lose_spear"
    end
    if me.armed then
      me:play("lunge")
      me.wind = 0.5
      me.v = 119.88
      me.dec = 119.88
    else
      me:play("unarmed_lunge")
      me.wind = 0.867
      me.v = 179.82
      me.dec = 239.76
    end
  end,
  each_frame = function(me)
    if me:was_hit() and me.armed and me:hp_percent() < 50 then
      return "lose_spear"
    end
    if me:time_in_state() >= me.wind then
      if me.armed then
        me:sound("SE_PL_ATK_SPEAR")
      else
        me:sound("SE_PL_ATK_2HSWORD")
      end
      return "lunge_slide"
    end
  end,
}

enemy.states.lunge_slide = function(me)  -- slides forward, slowing (120 px/s by 120 a second; no spear 180 by 240)
  if me:was_hit() and me.armed and me:hp_percent() < 50 then
    return "lose_spear"
  end
  if me.v > 0 then
    me:velocity(me.pside * me.v, me:vy())
    me.v = me.v - me.dec * me:frame_time()
  else
    me:velocity(0, me:vy())
  end
  if me:animation_done() and me.v <= 0 then
    if me.armed then
      me:play("lunge_recover")
      return "lunge_end"
    end
    return "idle"
  end
end

enemy.states.lunge_end = function(me)
  me:velocity(0, me:vy())
  if me:animation_done() then
    return "idle"
  end
end

enemy.states.thrust = {                 -- the far thrust (armed only)
  on_enter = function(me)
    me:velocity(0, me:vy())
    me:play("thrust")
  end,
  each_frame = function(me)
    if me:was_hit() and me.armed and me:hp_percent() < 50 then
      return "lose_spear"
    end
    if me:animation_done() then
      -- its own spear shot (type 11, id 2) from 72 px in front and 7 px up:
      me:shoot("slogra spear", {x = 72, y = -7})  -- (72 px ahead, 7 px up: 0x88D126D8)
      me:play("thrust_2")
      return "thrust_b"
    end
  end,
}

enemy.states.thrust_b = function(me)
  if me:animation_done() then
    me:play("thrust_3")
    return "thrust_c"
  end
end

enemy.states.thrust_c = function(me)
  if me:animation_done() then
    return "idle"
  end
end
