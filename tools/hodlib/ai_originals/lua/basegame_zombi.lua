-- Zombie (zombi): its own AI, written down (docs/research/ai_copies/zombi.md). Its think's states 4 (underground),
-- 0 (rise), 1 (start walking), 2 (walk) and 3 (sink) below; its death is always its own (its sprite fades out).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("zombi")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {rise_room = 0}

enemy.states.start = function(me)       -- its activation: hidden, harmless, underground for RandInt(1, 20) x 0.1 s
  me:stop()
  me:hide()
  me:harmless(true)
  me:wait(me:random_int(1, 19) * 0.1)
  return "rise"
end

enemy.states.rise = {                   -- state 0: shown, the room it rises in kept, turned to the player, its sounds
  on_enter = function(me)
    me:show()
    me:harmless(false)
    me:stop()
    me:face("player")
    me.rise_room = me:room()            -- (it sinks when it walks into another room)
    me:sound("SE_EN_ZOMBI_COME")
    if me:random_int(0, 9) < 5 then     -- half the time also its voice
      me:sound("VX_ZONBIE_COME")
    end
    me:play("rise")                     -- rising, once
  end,
  each_frame = function(me)             -- state 1: when animation 0 has ended, animation 1 (looped) and off it walks
    if me:animation_done() then
      me:play("walk")
      return "walk"
    end
  end,
}

enemy.states.walk = function(me)        -- state 2: straight ahead, never turning; 30 px/s (45 on Hard)
  if me:hard_mode() then
    me:walk_forward(45)
  else
    me:walk_forward(30)
  end
  if me:time_in_state() > 10 then       -- its 10 s walk timer
    return "sink"
  end
  if me:wall_ahead() or me:ledge_ahead() then  -- its wall-hit flag / its own probe 16 px ahead
    return "sink"
  end
  if me:room() ~= me.rise_room then     -- it left the room it rose in
    return "sink"
  end
end

enemy.states.sink = {                   -- state 3: stops, animation 2 (sinking) once
  on_enter = function(me)
    me:stop()
    me:play("sink")
  end,
  each_frame = function(me)
    if me:animation_done() then         -- then hidden, back on its starting spot at once, turned to the player
      me:hide()
      me:harmless(true)
      me:teleport_home()
      me:face("player")
      return "underground"
    end
  end,
}

enemy.states.underground = function(me)  -- state 4: RandInt(1, 10) x 0.1 s, then it rises again
  me:stop()
  me:wait(me:random_int(1, 9) * 0.1)
  return "rise"
end
