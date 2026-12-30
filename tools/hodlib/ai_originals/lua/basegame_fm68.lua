-- Merman (fm68): its think 0x822DF750 -> 0x822E0F98 (state +0xF3A4), entry 0x822DF850 (jump table 0x821DEF00)
-- Its water states 6 / 7 follow `in_water` (the game's IsWaterAt at its position).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("fm68")
enemy.first = "wander"
-- its own values (me.<name>) and what they start as
enemy.values = {w = 0, phase = 0, leap_vy = 0}

enemy.states.wander = {
  on_enter = function(me)
    -- state 0: animation 0 looped, vx +-40 px/s, random side (random -50..49 above 0: right). No `anim 0` here: this
    -- copy runs beside its own AI (its attack works only there), whose own think plays its animations; an `anim 0`
    -- landing while its own walk had started its wind-up by itself froze it in its state 2 (it waits for key 12 of
    -- animation 1). The engine now ignores `anim` / `attack N` in its states 2-4 however the attack began
    me:stop()
    if me:chance(49) then
      me:face("right")
    else
      me:face("left")
    end
    me.w = 0
  end,
  each_frame = function(me)
    -- 0x822E0018: turn at a wall / ledge (its check 0x822E18E0) or when +0xF3BC (4.0 s) runs out
    me:walk_forward(40.2)
    if me:wall_ahead() or me:ledge_ahead() then
      me:turn()
      me.w = me:time_in_state()
    end
    if me:time_in_state() - me.w >= 4 then
      me:turn()
      me.w = me:time_in_state()
    end
    if me:in_water() then
      return "swim"
    end
    -- looks for a player after 0.5 s, then every 0.25 s: within 180 px and in the same room (0x822E1640, 0x823C3150)
    if me:time_in_state() > 0.5 then
      if me:every(0.25) then
        if me:distance("player") <= 180 and me:room("player") == me:room() then
          return "approach"
        end
      end
    end
  end,
}

enemy.states.approach = {
  on_enter = function(me)
    -- state 1 (0x822E0190): 40 px/s toward the player, re-aimed every 1 s
    me:face("player")
  end,
  each_frame = function(me)
    me:walk_forward(40.2)
    if me:every(1) then
      me:face("player")
    end
    if me:wall_ahead() or me:ledge_ahead() then
      me:turn()
    end
    if me:in_water() then
      return "swim"
    end
    local d = me:distance("player")
    if d > 180 or d < 30 or me:room("player") ~= me:room() then
      return "wander"
    end
    if d < 60 then
      return "wind_up"
    end
  end,
}

enemy.states.wind_up = function(me)
  -- attack own: its own next state 2 (+0xF3A8). State 2 stops it (velocity 0) and plays animation 1 once; at its key 12
  -- (about 1.85 s) state 3. Nothing here plays an animation meanwhile: its state 2 waits on its own animation 1
  -- (another one would freeze it there), and the engine ignores `anim` / `attack N` while its own attack runs (its
  -- states 2-4, also when its own walk started it)
  me:stop()
  me:own_attack(1)
  -- its state 2 ends when animation 1 shows frame 12 (0x822E11F4: sub_823D4098(.., 1) == 12, then state 3). Its own
  -- state starts a frame later, so a frame number counts only once a lower one has shown after 0.05 s (the walk's
  -- own frame can still show first). The time cap is the old 1.85 s (an older engine says frame 0 always), widened
  -- to 4 s once a frame number has been seen
  local cap = 1.85
  local low = false
  while not (low and me:animation_frame() >= 12) and me:time_in_state() < cap do
    if me:animation_frame() > 0 then
      cap = 4
    end
    if me:time_in_state() > 0.05 and me:animation_frame() < 12 then
      low = true
    end
    me:wait(0.01)
  end
  return "recoil"
end

enemy.states.recoil = function(me)
  -- state 3: its spit (+0xF3FC, made by its vt+108) at its start, and it backs off at 100 px/s (away from the side it
  -- faces), slowing by 1.2 x its speed a second, for 0.8 s (its own code moves it: the AI's moves wait)
  me:wait(0.8)
  return "recover"
end

enemy.states.recover = function(me)
  -- state 4: animation 2 once (0.6 s), velocity 0; wander when it ends
  me:wait(0.6)
  return "wander"
end

enemy.states.swim = function(me)
  -- state 6 (0x822E0558): collision and gravity off, at the water's surface, bobbing: vy = 15 x sin(phase) px/s,
  -- the phase a quarter turn a second; it faces the player every 1 s; after 2 s, a player within 40 px across and
  -- above it -> leap (state 7). Out of the water -> wander
  me:walls(false)
  me:gravity(false)
  if not me:in_water() then
    me:walls(true)
    me:gravity(true)
    return "wander"
  end
  me.phase = me.phase + 90 * me:frame_time()
  me:velocity(0, 15 * math.sin(math.rad(me.phase)))
  if me:every(1) then
    me:face("player")
  end
  if me:time_in_state() > 2 and math.abs(me:dx("player")) <= 40 and me:dy("player") < 0 then
    return "leap"
  end
end

enemy.states.leap = {
  on_enter = function(me)
    -- state 7 (0x822E0970): out at 400 px/s up, collision off, the game's gravity (600 px/s each second) slowing it:
    -- about 130 px high; it lands on a floor (collision back on once it falls) or drops back into the water
    me:walls(false)
    me.leap_vy = -400
    me:velocity(0, me.leap_vy)
  end,
  each_frame = function(me)
    me.leap_vy = me.leap_vy + 600 * me:frame_time()
    me:velocity(0, me.leap_vy)
    if me.leap_vy > 0 then
      me:walls(true)
      if me:in_water() then
        return "swim"
      end
      me:gravity(true)
      me:stop()
      if me:on_ground() then
        return "wander"
      end
    end
  end,
}
