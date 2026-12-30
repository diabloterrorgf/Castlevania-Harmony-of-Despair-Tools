-- Moldy Corpse (matan0): its own AI, written down (docs/research/ai_copies/matan0.md). Its think 0x8232ED70, state
-- +0xF3A4, sub-state +0xF3B8. Its gas is its own (attack own 1: its own breath, animation 7, the gas at frame 11). Its
-- death is always its own (a sound, its voice, pieces flying off, fading out).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("matan0")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {n = 0, ct = 0, mv = 0}

enemy.states.start = {
  on_enter = function(me)
    me:play("buried")
  end,
  each_frame = function(me)             -- state 1: a player within 200 px to either side, 100 px above to 80 px below, in its
    me:stop()                           -- room (0x82330848)
    if me:has_player() and math.abs(me:dx("player")) < 200 and me:dy("player") >= -100 and me:dy("player") <= 80
        and me:room("player") == me:room() then
      return "rise"
    end
  end,
}

enemy.states.rise = {                   -- state 2: animations 1, 2, 3 (three loops, a rising effect), 4, 5, each to its end
  on_enter = function(me)
    me:play("rise_1")
    me.n = 0
  end,
  each_frame = function(me)
    if me:animation_done() then
      me:play("rise_2")
      return "rise_2"
    end
  end,
}

enemy.states.rise_2 = function(me)
  if me:animation_done() then
    me:play("rise_3")
    return "rise_3"
  end
end

enemy.states.rise_3 = function(me)
  if me:animation_done() then
    me.n = me.n + 1
    if me.n > 2 then
      me:sound("SE_EN_MOLDCORPS_KINOKO")  -- (0x63, after its third loop)
      me:play("rise_4")
      return "rise_4"
    end
  end
end

enemy.states.rise_4 = function(me)
  if me:animation_done() then
    me:play("rise_5")
    return "rise_5"
  end
end

enemy.states.rise_5 = function(me)
  if me:animation_done() then
    return "stand"
  end
end

enemy.states.stand = function(me)       -- state 3: at least 1 s, then walks once a player is within 200 px to either side
  me:stop()
  if me:time_in_state() >= 1 and me:has_player() and math.abs(me:dx("player")) < 200 and me:dy("player") >= -100
      and me:dy("player") <= 80 and me:room("player") == me:room() then
    me:play("walk")
    me.ct = 0
    return "walk"
  end
end

-- state 4: animation 6 (looped); it lurches: 10 px/s plus 3 px/s a frame on some of its
enemy.states.walk = function(me)
  -- walk's frames, back to 10 on the others (about 33 px/s on average); its own check stops it at walls and ledges
  -- (it does not turn there); each frame 1 in 100: a player behind -> turn, a player within 100 px -> its gas
  local f = math.floor(me.ct * 60)      -- its walk animation's clock in 1/60 s ticks (64 a cycle)
  me.ct = me.ct + me:frame_time()
  if me:animation_done() or me.ct * 60 >= 64 then
    me.ct = 0
  end
  if me:wall_ahead() or me:ledge_ahead() then
    me:stop()
  else
    -- speed 10 px/s, +3 px/s a frame on ticks up to 18, 35-50 and past 64 of walk animation 6's clock (inner +0x14 in
    -- 1/60 s ticks, 0x8232F1BC..0x8232F210; not its key frame number, 27-30 here), back to 10 on the others
    if f <= 18 or f >= 35 and f <= 50 or f > 64 then
      me.mv = math.max(10, me.mv) + 3 * me:frame_time() * 60
    else
      me.mv = 10
    end
    me:walk_forward(me.mv)
  end
  if me:has_player() and not me:facing_player() and me:random_int(0, 99) == 0 then
    return "turn"
  end
  if me:has_player() and math.abs(me:dx("player")) < 100 and me:random_int(0, 99) == 0 then
    return "breath"
  end
end

enemy.states.turn = {                   -- state 5: animation 8 to its end, then faces the player and walks again
  on_enter = function(me)
    me:stop()
    me:play("turn")
  end,
  each_frame = function(me)
    if me:animation_done() then
      me:face("player")
      me:play("walk")
      me.ct = 0
      return "walk"
    end
  end,
}

enemy.states.breath = function(me)      -- state 6: its own gas breath (animation 7; the gas at its frame 11), then walks
  me:stop()
  me:own_attack(1)
  me:wait(0.4)                          -- (its own attack: about 24 frames)
  me:play("walk")
  me.ct = 0
  return "walk"
end
