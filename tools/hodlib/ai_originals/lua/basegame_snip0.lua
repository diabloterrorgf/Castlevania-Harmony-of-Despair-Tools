-- Lerajie (snip0): its own AI, written down (docs/research/ai_copies/snip0.md). Its think's states 0 (rest), 1 / 2
-- (hops), 4 (wary) below; its two shots are its own code (attack own 1: the shot from rest, state 3; attack own 2: the
-- wary shot, state 5), so its aim, its arrow, its voice and its wait for the arrow to be gone are its own.
-- It sees a player in its own room within 384 px: on either side at rest, only in front when wary.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("snip0")
enemy.first = "rest"
-- its own values (me.<name>) and what they start as
enemy.values = {look = 0, fell = false, misses = 0}

enemy.states.rest = {                   -- state 0 entry: animation 0 looped, its look-around and check timers
  on_enter = function(me)
    me:stop()
    me:play("stand")
    me.look = me:random(1.5, 2.5)       -- turns round every 1.5-2.5 s
  end,
  each_frame = function(me)             -- state 0
    me:stop()
    if me:time_in_state() >= me.look then
      me:turn()
      me.look = me:time_in_state() + me:random(1.5, 2.5)
    end
    if me:every(1) then                 -- it checks once a second
      if me:has_player() and me:room("player") == me:room() and me:distance("player") <= 384 then
        me:face("player")
        if me:distance("player") < 64 then
          return "hop_back"             -- state 2
        end
        return "shot"                   -- state 3: its own shot (attack own 1)
      end
    end
  end,
}

enemy.states.hop_back = function(me)    -- state 2 entry: 150 px/s backwards, 250 px/s up, animation 14, its jump sound
  me:play("hop")
  me:sound("SE_EN_RERAIE_JUMP")
  me:walk_forward(150)
  me:jump(54)                           -- (-250 px/s rises about 54 px under the game's gravity)
  me.fell = false
  me:wait(0.1)
  return "hop__loop"
end

enemy.states.hop_fwd = function(me)     -- state 1 entry: 150 px/s forwards, 250 px/s up, animation 14
  me:play("hop")
  me:sound("SE_EN_RERAIE_JUMP")
  me:walk_forward(150)
  me:jump(54)
  me.fell = false
  me:wait(0.1)
  return "hop__loop"
end

enemy.states.hop__loop = function(me)   -- states 1 and 2
  if me:wall_ahead() then               -- its own wall check turns it and ends the hop: it becomes wary
    me:stop()
    me:turn()
    return "wary"
  end
  if not me.fell and me:vy() / 60 >= 0 then  -- animation 15 once it falls
    me.fell = true
    me:play("fall")
  end
  if me:on_ground() then                -- landed: its landing sound, back to rest
    me:stop()
    me:sound("SE_PL_LAND_1")
    return "rest"
  end
end

enemy.states.wary = function(me)        -- state 4 entry: animation 12; notices only players it faces
  me:stop()
  me:play("wary")
  me.misses = 0
  return "wary__loop"
end

enemy.states.wary__loop = function(me)  -- state 4
  if me:every(1) then
    if me:has_player() and me:room("player") == me:room() and me:distance("player") <= 384 and me:facing_player() then
      return "wary_shot"                -- state 5: its own wary shot (attack own 2)
    else
      me.misses = me.misses + 1
      if me.misses > 5 then             -- 6 checks without a sighting: jumps forward (state 1)
        return "hop_fwd"
      end
    end
  end
end

-- state 3, its own code (attack own 1): draws, holds 2 s, shoots, waits for the arrow
enemy.states.shot = function(me)
  me:own_attack(1)
  me:wait(2.5)
  return "rest"
end

enemy.states.wary_shot = function(me)   -- state 5, its own code (attack own 2): the same, then wary again
  me:own_attack(2)
  me:wait(2.5)
  me.misses = 0
  return "wary__loop"
end
