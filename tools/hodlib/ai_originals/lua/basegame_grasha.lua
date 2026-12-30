-- Glasya Labolas (grasha): its own AI, written down (docs/research/ai_copies/grasha.md). Its think 0x82320D70, state =
-- +0xF3A4, step = +0xF3D0. Its "sees the player" check (0x82322610): the player within 200 px left / 180 px right of
-- its body and 100 px above / 80 px below, in its own room (0x823C3150 twice: no line test).
-- Its death is always its own (it breaks up into pieces and fades).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("grasha")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {seen = false, n = 0}

enemy.states.start = function(me)       -- state 0: idle loop, then state 1
  me:gravity(true)
  me:play("stand")
  me.seen = false
  return "idle"
end

enemy.states.idle = function(me)        -- state 1: stands on animation 10 (looped); decides at the end of each loop
  me:stop()
  if me:has_player() and me:dx("player") > -200 and me:dx("player") < 180 and me:dy("player") > -100
      and me:dy("player") < 80 and me:room("player") == me:room() then
    me.seen = true                      -- (+0xF3F4: once seen, it stays alert)
  end
  if me:animation_done() and me.seen then
    if me:has_player() and me:dx("player") > -200 and me:dx("player") < 180 and me:dy("player") > -100
        and me:dy("player") < 80 and me:room("player") == me:room() and not me:facing_player() then
      return "turn_start"               -- player seen behind it: state 3
    end
    local pick = me:random(0, 3)        -- one of three, at random (0x82320FF0)
    if me:facing_player() then
      if pick < 1 and not me:wall_ahead() then
        return "lunge_start"            -- state 4 (its own 76 px sweep ahead must be clear)
      end
      if pick >= 1 and pick < 2 then
        return "back_start"             -- state 5 (its own 76 px sweep behind must be clear)
      end
      if pick >= 2 then
        return "beam_start"             -- state 6
      end
    end
  end
end

enemy.states.turn_start = {             -- state 3, step 0: stops, plays 12
  on_enter = function(me)
    me:stop()
    me:play("turn")
  end,
  each_frame = function(me)             -- step 1: at the end of 12's loop it faces the player and goes back to 10
    if me:animation_done() then
      me:face("player")
      me:play("stand")
      return "idle"
    end
  end,
}

enemy.states.lunge_start = {            -- state 4, step 0: stops and crouches on 13
  on_enter = function(me)
    me:stop()
    me:play("crouch")
    me.n = 0
  end,
  each_frame = function(me)             -- step 1: six loops of 13, then 14 and a low hop forward
    if me:animation_done() then
      me.n = me.n + 1
    end
    if me.n > 5 then
      me:play("lunge")
      me:walk_forward(90)               -- vx = side x 90 px/s (0x821DAB1C)
      me:jump(12)                       -- vy = -120 px/s (0x821F98C0): a hop of about 12 px
      me:sound("SE_EN_GURA_JUMP")       -- (0x4E)
      return "lunge_air"
    end
  end,
}

enemy.states.lunge_air = function(me)   -- step 2: in the air; landing (sound 0x4D) -> step 3
  if me:time_in_state() > 0.1 and me:on_ground() then
    me:stop()                           -- (step 3 slows it with its own formula; here it stops)
    me:sound("SE_EN_GURA_CHAKUCHI")     -- its landing (0x4D), with dust
    return "lunge_land"
  end
end

enemy.states.lunge_land = function(me)  -- step 3: dust while 14 plays; at the end of 14's loop back to idle
  if me:animation_done() then
    me:play("stand")
    return "idle"
  end
end

enemy.states.back_start = {             -- state 5, step 0: stops and crouches on 15
  on_enter = function(me)
    me:stop()
    me:play("back_crouch")
    me.n = 0
  end,
  each_frame = function(me)             -- step 1: six loops of 15, then 16 and a slide backwards
    if me:animation_done() then
      me.n = me.n + 1
    end
    if me.n > 5 then
      me:play("back_step")
      me:walk_forward(90)               -- vx = side x -90 px/s (0x821C379C), no hop
      me:sound("SE_EN_GURA_CHAKUCHI")   -- (0x4D), with dust
      return "back_slide"
    end
  end,
}

enemy.states.back_slide = function(me)  -- steps 2-3: slides back (its own code slows it) until 16's loop ends
  if me:time_in_state() > 0.1 and me:animation_done() then
    me:stop()
    me:play("stand")
    return "idle"
  end
end

enemy.states.beam_start = function(me)  -- state 6: its own beam (attack own 1): wind-up 17 x 6, 18, 19, beam 100/60 s
  me:stop()
  me:own_attack(1)
  me:wait(2.6)                          -- (its own beam: about 154 frames, then its own code plays 10 and idles)
  return "idle"
end
