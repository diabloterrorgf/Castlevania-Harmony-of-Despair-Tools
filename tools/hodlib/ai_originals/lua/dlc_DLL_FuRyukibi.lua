-- Chimyriad (DLL_FuRyukibi): think 0x89291AD0, state +17600 through a jump table (0x89281DE8):
-- 0 measure 0x89291CF8, 1 wait / 3 choose 0x89293200, 2 rise 0x892920E0, 4 glide 0x892921A0,
-- 5 flip 0x892923F8, 6 charge 0x89292960, 7 stream 0x89292C18, 8 dying 0x89292F00, 9 delay
-- partners_dead: how many of Oxocutioner / Decapiclops in its room have died (+17676; the script has no
-- sensor for it: it stays 0 unless you set it)
-- Its own states (`own state N`, 2026-12-09; AI_ENGINE_SHARED_RULES.md section 8,
-- docs/research/ai_copies/DLL_FuRyukibi_OWN_STATE.md): its rise, glide, flip, charge and stream run by its own
-- code, after the room measure the engine runs at its start. When the engine refuses one (no measure, another
-- room, not at its hover height) no time passed (t0) and the script copy below runs instead
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FuRyukibi")
enemy.first = "measure"
-- its own values (me.<name>) and what they start as
enemy.values = {spd = 0, pause = 0, partners_dead = false, upright = false, charges = 0, rise_tries = 0}

enemy.states.measure = {
  on_enter = function(me)
    me:gravity(false)
    me:walls(false)
    me:stop()
    me.spd = 1.67                       -- 100 px/s, 150 on Hard
    me.pause = 1.5                      -- its delay between moves, 1.0 on Hard
    if me:hard_mode() then
      me.spd = 2.5
      me.pause = 1
    end
    me.partners_dead = false
    me.upright = true
    me.charges = 0
    me.rise_tries = 0
  end,
  each_frame = function(me)
    me:stop()
    -- state 1: a player in its room
    if me:has_player() and me:room("player") == me:room() then
      return "rise"
    end
  end,
}

enemy.states.rise = function(me)
  me:stop()
  local t0 = me:time_in_state()
  me:own_state(2)
  if me:time_in_state() - t0 >= 0.05 then
    return "choose"
  end
  -- (refused: its room measure may not be done yet; asked again for up to 3 s before the script copy)
  me.rise_tries = me.rise_tries + 1
  if me.rise_tries < 12 then
    me:wait(0.25)
    return "rise"
  end
  return "rise_script"
end

enemy.states.rise_script = function(me)
  -- 1 s up to 100 px above the floor it measured (not expressible: it hovers where it is)
  me:hover()
  me:wait(1)
  return "choose"
end

enemy.states.choose = {
  on_enter = function(me)
    me:stop()
    local act = 4
    local r = me:random(0, 100)
    if not me.partners_dead then
      if r >= 70 then
        act = 7
      end
    elseif me.partners_dead then
      if me.charges < 3 then
        r = me:random(0, 80)
      end
      if r >= 40 and r < 65 then
        act = 7
      elseif r >= 65 and r < 90 then
        act = 6
      elseif r >= 90 then
        act = 5
      end
    else
      if me.upright then
        act = 5
      elseif r >= 40 and r < 70 then
        act = 7
      elseif r >= 70 then
        act = 6
      end
    end
    if act == 6 then
      me.charges = math.min(me.charges + 1, 3)
    end
    if act == 5 and me.partners_dead then
      me.charges = 0
    end
    me:wait(me.pause)
    local t0 = me:time_in_state()
    if act == 4 then
      me:own_state(4)
    elseif act == 5 then
      me:own_state(5)
    elseif act == 6 then
      me:own_state(6)
    else
      me:own_state(7)
    end
    if me:time_in_state() - t0 >= 0.05 then
      if act == 5 then
        me.upright = not me.upright
      end
      return "choose"
    end
    if act == 4 then
      return "glide"
    end
    if act == 5 then
      return "flip"
    end
    if act == 6 then
      return "charge"
    end
  end,
  each_frame = function(me)
    -- to the nearer wall spot at 100 px/s (the script goes the way it faces until a wall)
    me:walk_forward(me.spd * 60)
    if me:wall_ahead() then
      me:stop()
      me:turn()
      me:wait(0.35)
      -- 13 shots of its own, one every 0.35 s (type 0, id 89):
      me:shoot("chimyriad shot", {x = 0, y = 36})  -- (each beat a pair: 36 px below it and 32 px above; 0x89294348)
      me:shoot("chimyriad shot", {x = 0, y = -32})
      me:wait(4.55)
      return "choose"
    end
    -- (a guard: it gives up after 8 s without a wall)
    if me:time_in_state() > 8 then
      return "choose"
    end
  end,
}

enemy.states.glide = function(me)
  -- to one of 15 spots across the room at 100 px/s: approximated by a random direction and time
  if me:chance(50) then
    me:face("left")
  else
    me:face("right")
  end
  me:walk_forward(me.spd * 60)
  me:wait(me:random(0.3, 3))
  me:stop()
  me:wait(1)
  -- dips 56 px over 0.3 s, holds 0.5 s, rises over 0.3 s (not expressible: it holds still)
  me:wait(1.1)
  return "choose"
end

enemy.states.charge = function(me)
  -- to the nearer wall spot at 100 px/s, sink 48 px, then across at 300 px/s
  me:walk_forward(me.spd * 60)
  if me:wall_ahead() then
    me:stop()
    me:turn()
    me:wait(1)
    return "charge_run"
  end
  -- (a guard: after 8 s without a wall it sweeps back from where it is)
  if me:time_in_state() > 8 then
    me:stop()
    me:turn()
    return "charge_run"
  end
end

enemy.states.charge_run = function(me)
  me:walk_forward(300)
  -- drops shots (type 0, id 89) every 2 s on the way: not in our shot list
  if me:wall_ahead() or me:time_in_state() > 6 then
    me:stop()
    me:wait(1)
    return "choose"
  end
end

enemy.states.flip = function(me)
  -- sinks, vanishes, turns upside down, comes back (not expressible: it holds still)
  me:stop()
  me:wait(2)
  me.upright = not me.upright
  return "choose"
end
