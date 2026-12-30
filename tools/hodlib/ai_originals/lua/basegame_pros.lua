-- Persephone (pros), its own AI read from its think sub_82343830: a 20-way switch on +0x127DC (table 0x821DEED8).
-- Only her main loop is here (states 0-8 and the attack choice); her other mode (+0x12809) and the later attack
-- states are left out. She turns with her own turn (sub_82346618) toward her target at most once per animation cycle.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("pros")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {atk_snd = false}

enemy.states.start = function(me)
  me:stop()
  me:play("stand")                      -- state 0
  return "wait"
end

enemy.states.wait = function(me)        -- states 1 / 2: a target within 300 px either side and 100 px up or down
  me:stop()                             -- (sub_82346420 box 300, 300, 100, 100) and in the same kind of map cell
  if me:has_player() and math.abs(me:dx("player")) < 300 and math.abs(me:dy("player")) < 100 then
    me:face("player")
    me:play("wind_up")                  -- state 1 -> 4: animation 1 with a sound
    return "windup"
  end
end

enemy.states.windup = function(me)      -- state 4: animation 1 to its end, animation 2 (state 5) to its end
  if me:animation_done() then
    me:face("player")
    me:play("wind_up_2")
    return "windup2"
  end
end

enemy.states.windup2 = function(me)
  if me:animation_done() then
    me:face("player")
    me:play("walk")                     -- state 5 -> 6: walking, 50 px/s
    return "walk"
  end
end

enemy.states.walk = function(me)        -- state 6: at each cycle's end faces her target and walks 50 px/s
  me:walk_forward(49.98)
  if me:was_hit() then
    return "flinch"
  end
  if not me:has_player() then
    me:stop()
    me:play("stand")
    return "wait"
  end
  if me:animation_done() then
    me:face("player")
    -- within 120 px and up to 150 px above (box 120, 120, 150, 0): stops, animation 4 with a sound (state 7)
    if math.abs(me:dx("player")) < 120 and me:dy("player") > -150 and me:dy("player") <= 0 then
      me:stop()
      me:play("brace")
      return "brace"
    end
  end
end

enemy.states.brace = function(me)       -- state 7: animation 4 to its end, then a slow approach
  me:stop()
  if me:animation_done() then
    me:face("player")
    me:play("creep")
    return "creep"
  end
end

enemy.states.creep = function(me)       -- state 8: animation 5, 30 px/s once its tick count passes 35
  -- (0x823442C8: the sprite's tick counter +0x14, 1/60 s a tick, > 35: vx 30 px/s, else 0; a time, not a frame)
  if me:time_in_state() < 36 / 60 then
    me:stop()
  else
    me:walk_forward(30)
  end
  if me:was_hit() then
    return "flinch"
  end
  if not me:has_player() then
    me:stop()
    me:play("stand")
    return "wait"
  end
  if me:animation_done() then
    me:face("player")
    if math.abs(me:dx("player")) >= 180 or me:dy("player") < -150 or me:dy("player") > 0 then
      me:play("walk")                   -- out of her 180 px box: walking again
      return "walk"
    end
    if math.abs(me:dx("player")) < 60 then
      me:stop()
      return "choose"
    end
  end
end

enemy.states.choose = function(me)      -- sub_82346870: a roll of 0-100 times |dx| / 60 (kept within 0.5-1.5)
  local k = math.min(1.5, math.max(0.5, math.abs(me:dx("player")) / 60))
  local r = me:random(0, 100) * k
  if r <= 35 then
    return "attack_a"                   -- 0: animation 6 (state 10)
  end
  if r <= 70 then
    return "attack_b"                   -- 2: 40 px/s, animation 15 (state 11)
  end
  if me:chance(50) then
    return "attack_a"                   -- 1: (with a sound and a 120 px/s move along an angle: not read)
  end
  return "attack_b"                     -- 3: (40 px/s and a 200 setting: not read)
end

enemy.states.attack_a = {               -- state 10 and after (not read in detail)
  on_enter = function(me)
    me:stop()
    me.atk_snd = false
    me:play("attack")
  end,
  each_frame = function(me)
    -- state 10: once its tick count reaches 55 (0x82344B18, latch +0x127E1) her voice VX_PROS_ATK (by name,
    -- 0x82344B38) and sound 74; the effect animation 7 on her second sprite can't be played by the copy
    if not me.atk_snd and me:time_in_state() >= 54.5 / 60 then
      me:voice("VX_PROS_ATK")
      me:sound("SE_EN_PUROS_KICK")
      me.atk_snd = true
    end
    if me:animation_done() then
      me:play("creep")
      return "creep"
    end
  end,
}

enemy.states.attack_b = {               -- states 11-14: animations 15, 16, then 17 / 19 and 18 (not read in detail)
  on_enter = function(me)
    me:walk_forward(40.02)
    me:play("attack_2")
  end,
  each_frame = function(me)
    if me:animation_done() then
      me:stop()
      me:play("creep")
      return "creep"
    end
  end,
}

enemy.states.flinch = {                 -- state 17 (her hit flag +0x12810, checked before every state): animation 9
  on_enter = function(me)
    me:stop()
    me:play("flinch")
  end,
  each_frame = function(me)
    if me:animation_done() then
      me:face("player")
      me:play("walk")
      return "walk"
    end
  end,
}
