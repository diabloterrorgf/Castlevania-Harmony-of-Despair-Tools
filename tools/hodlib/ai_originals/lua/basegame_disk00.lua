-- Disc Armor (disk00): its own AI, written down (docs/research/ai_copies/disk00.md). Its think 0x822DAE38 runs state 0
-- stand, 1 walk, 2 back away and 3 throw (+0xF3A4); each state's entry plays its animation and sets its timers. Its disc
-- throw is its own code (attack own 1: the disc, the wait for its return, the catch). Its death is always its own (it
-- breaks apart with a sound, then is removed).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("disk00")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {guard = 0, look = 0, lonely = 0, left = 0, fr_seen = false, side = 0}

local function sign(x) return x > 0 and 1 or x < 0 and -1 or 0 end  -- 1, -1 or 0

enemy.states.start = function(me)       -- its activation: faces left (9 in 20) or right (11 in 20)
  me.guard = me:setting("Pattern")      -- the level editor's box (bit 0): 1 = a guard that never walks
  if me:random_int(-10, 9) > 0 then
    me:face("left")
  else
    me:face("right")
  end
  return "stand"
end

enemy.states.stand = {                  -- entering state 0: animation 0 (looped); its first look after 4 s (1.2 s for the guard)
  on_enter = function(me)
    me:stop()
    me:play("stand")
    me.look = 4
    if me.guard == 1 then
      me.look = 1.2
    end
    me.lonely = 0
  end,
  each_frame = function(me)             -- state 0: looks every 0.4 s
    me:stop()
    me.look = me.look - me:frame_time()
    if me.look < 0 then
      me.look = 0.4
      -- it sees a player in its own room, with no wall between them, within 256 px
      local seen = me:has_player() and me:room("player") == me:room() and me:sees_player() and me:distance("player") <= 256
      if not seen then
        me.lonely = me.lonely + 0.4     -- (seeing no one for 4 s more: it turns round and walks; the guard never)
        if me.guard == 0 and me.lonely > 4 then
          me:turn()
          return "walk"
        end
      elseif me.guard == 1 then
        me:face("player")
        return "throw"
      elseif me:distance("player") < 64 then
        return "back_away"
      elseif me:distance("player") > 128 then
        me:face("player")
        return "walk"
      else
        return "throw"
      end
    end
  end,
}

enemy.states.walk = {                   -- entering state 1: animation 1 (looped); walks 4 s, looks every 0.4 s
  on_enter = function(me)
    me:play("walk")
    me.look = 0.4
    me.left = 4
  end,
  each_frame = function(me)             -- state 1: 28 px/s ahead
    me.look = me.look - me:frame_time()
    me.left = me.left - me:frame_time()
    if me.left < 0 then
      return "stand"
    end
    -- (an older engine always says 0: then fr_seen stays 0 and the old way runs)
    if me:animation_frame() > 0 and me:time_in_state() > 0.05 then
      me.fr_seen = true
    end
    -- no movement on its walk animation's step frames 7, 8, 11, 12, 13 (disk00.md: "0 when the walk animation's frame is 7,
    -- 8, 11, 12 or 13")
    if me.fr_seen and (me:animation_frame() == 7 or me:animation_frame() == 8 or me:animation_frame() == 11
        or me:animation_frame() == 12 or me:animation_frame() == 13) then
      me:stop()
    else
      me:walk_forward(28)
    end
    if me:wall_ahead() then             -- its own check (a wall at its side, or no floor under it): turns, 4 s more
      me:turn()
      me.left = 4
    elseif me.look < 0 then
      me.look = 0.4
      if me:has_player() and me:room("player") == me:room() and me:sees_player() and me:distance("player") <= 256
          and me:distance("player") > 64 and me:distance("player") < 128 then
        return "throw"
      end
    end
  end,
}

enemy.states.back_away = {              -- entering state 2: faces the player, animation 1 (played backwards); 2 s
  on_enter = function(me)
    me:face("player")
    me:play("walk")
    me.side = sign(me:dx("player"))     -- (the side it now faces: left when the player is not to its right)
    if me.side == 0 then
      me.side = -1
    end
    me.look = 0.4
    me.left = 2
  end,
  each_frame = function(me)             -- state 2: 28 px/s backwards, still facing the player
    me.look = me.look - me:frame_time()
    me.left = me.left - me:frame_time()
    if me.left < 0 then
      return "stand"
    end
    -- (an older engine always says 0: then fr_seen stays 0 and the old way runs)
    if me:animation_frame() > 0 and me:time_in_state() > 0.05 then
      me.fr_seen = true
    end
    -- (the same step frames of the walk animation: disk00.md "state 1 walk / 2 back away")
    if me.fr_seen and (me:animation_frame() == 7 or me:animation_frame() == 8 or me:animation_frame() == 11
        or me:animation_frame() == 12 or me:animation_frame() == 13) then
      me:velocity(0, me:vy())
    else
      me:velocity(-me.side * 28, me:vy())
    end
    if me.look < 0 then
      me.look = 0.4
      if me:has_player() and me:room("player") == me:room() and me:sees_player() and me:distance("player") <= 256
          and me:distance("player") > 64 and me:distance("player") < 128 then
        return "throw"
      end
    end
  end,
}

-- state 3, its own code (attack own 1): faces, animation 2, the disc at its frame 21;
enemy.states.throw = function(me)
  me:stop()                             -- it waits for the disc to come back, then catches it (animation 3, sound 197)
  me:face("player")
  me:own_attack(1)                      -- state 3: its own throw, the disc's flight and its catch
  me:wait(2.5)
  return "stand"
end

enemy.states.caught = function(me)      -- when the catch ends: the guard stands; the others stand (9 in 20) or back away
  me:stop()
  if me:animation_done() and me:time_in_state() > 0.5 then
    if me.guard == 1 then
      return "stand"
    end
    if me:random_int(-10, 9) > 0 then
      return "stand"
    end
    return "back_away"
  end
end
