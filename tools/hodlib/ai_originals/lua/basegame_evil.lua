-- Malachi (evil): its think 0x822DD1A0 (state +0xF3A4, next state +0xF3A8 set up by 0x822DD280)
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("evil")
enemy.first = "idle"
-- its own values (me.<name>) and what they start as
enemy.values = {t = 0}

enemy.states.idle = {
  on_enter = function(me)
    -- state 0: stands, animation 1 looped, velocity 0
    me:gravity(true)
    me:stop()
    me:play("stand")
  end,
  each_frame = function(me)
    -- every 1.0 s (+0xF3DC): a player within 480 px with a clear line of sight (0x822DE6D0)
    me:wait(1)
    if me:distance("player") < 480 and me:sees_player() then
      me:face("player")
      local d = me:distance("player")
      if d < 32 then
        return "float"
      end
      if d < 70 then
        return "attack"
      end
      -- a random whole number: 0x825C08C8 gives lo .. hi-1; above 0: float, else: cast
      local r
      if d >= 336 then
        r = me:random(-10, 10)
      elseif d >= 144 then
        r = me:random(-10, 5)
      else
        r = me:random(-15, 5)
      end
      if r >= 1 then
        return "float"
      end
      return "cast"
    end
  end,
}

enemy.states.float = {
  on_enter = function(me)
    -- state 1: velocity = 90 x normalise(+-1, -3) = 28.5 px/s forward, 85.4 px/s up (gravity on): about a 6 px hop
    me:play("hop")
    me:walk_forward(28.2)
    me:jump(6)
    me:wait(0.14)
    me:gravity(false)
    me:play("float")
    me.t = me:random(1.5, 2.2)
  end,
  each_frame = function(me)
    -- substate 1: hangs (gravity off), drifts forward; a wall bounce adds 0.75 s (0x822DD730 with its check 0x822DEA40)
    me:walk_forward(28.2)
    if me:every(0.2) then               -- its sound 145 every 0.2 s while it hangs (0x822DD928)
      me:sound("SE_EN_EVIL_WING")
    end
    if me:wall_ahead() then
      me:turn()
      me.t = me.t + 0.75
    end
    if me:time_in_state() >= me.t then
      return "drop"
    end
  end,
}

enemy.states.drop = function(me)
  -- substate 2: gravity on, falls; lands -> animation 6, velocity 0
  me:gravity(true)
  if me:on_ground() then
    me:stop()
    me:play("land")
    return "landed"
  end
end

enemy.states.landed = function(me)
  -- substate 3: back to idle when animation 6 ends
  me:wait(0.1)
  if me:animation_done() then
    return "idle"
  end
end

enemy.states.attack = function(me)
  -- state 2: animation 0 once (its melee hit), back to idle when it ends (0x822DDCC8)
  me:stop()
  me:attack("claw")
  -- its sound 152 (claw) "once its animation 0 reaches frame 14" (docs/research/ai_copies/evil.md, sound 152, 0x822DDD14).
  -- From the animation's second frame (the first can still show the frame of the animation before); the time cap is the
  -- old 14 / 60 s (an older engine says frame 0 always), widened to 1 s once a frame number has been seen
  local cap = 14 / 60
  while not (me:animation_frame() >= 14 and me:time_in_state() > 0.05) and me:time_in_state() < cap do
    if me:animation_frame() > 0 then
      cap = 1
    end
    me:wait(0.01)
  end
  me:sound("SE_EN_EVIL_TSUME")
  while not me:animation_done() do
    me:wait(0.05)
  end
  return "idle"
end

enemy.states.cast = function(me)
  -- state 3 (0x822DDDB0): its magic object 32 px in front; attack own asks for its own state 3 (+0xF3A8 = 3), which
  -- plays its animations 2 and 3 itself and releases the spell on its timer (+0xF408, about 0.9 s in), holds 2.0 s,
  -- then animation 2 again (about 3.2 s in all). Nothing here plays an animation meanwhile (the engine plays no
  -- `anim` / `attack N` while its own attack runs); it stands meanwhile
  me:stop()
  me:own_attack(1)
  me:wait(3.2)
  return "idle"
end
