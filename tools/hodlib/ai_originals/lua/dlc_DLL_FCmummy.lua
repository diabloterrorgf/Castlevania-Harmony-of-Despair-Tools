-- R. Mummy Man (DLL_FCmummy): its own AI, written down (docs/research/ai_copies/DLL_FCmummy.md). Think 0x88B91BA8,
-- state +17600: 0 start, 1 wait, 2 decide 0x88B922F0, 7 pause 0x88B91FF8, 4 throw 0x88B91F38, 3 walk 0x88B91DD0,
-- 5 throw again (inline), 6 dying (its own). Its bandage is shot (0, 76) of Origins, not one of our shots yet: the
-- shoot lines are comments until it is added. It faces the way it was placed; it has no sounds of its own.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FCmummy")
enemy.first = "wait"
-- its own values (me.<name>) and what they start as
enemy.values = {next_ = 0, walk_time = 0, side = 0}

enemy.states.wait = {                   -- state 1: standing (animation 0) until a player is in its room
  on_enter = function(me)
    me:stop()
    me:play("stand")
  end,
  each_frame = function(me)
    if me:has_player() and me:room("player") == me:room() then
      return "decide"
    end
  end,
}

enemy.states.decide = function(me)      -- state 2 (and state 1's wake): the walk time, the side, then the pause
  me.next_ = 4                          -- (the command after the pause: 4 throw)
  if not (me:has_player() and me:room("player") == me:room()) then
    me.next_ = 1                        -- no player in its room: back to waiting, after the pause
  end
  me.walk_time = me:random(0.5, 2)
  if me:hard_mode() then
    me.walk_time = me:random(0.3, 1.5)
  end
  me.side = 0                           -- 50 % toward the player, else right or left (50/50)
  if me:random_int(0, 9999) >= 5000 then
    me.side = 1
    if me:random_int(0, 9999) >= 5000 then
      me.side = 2
    end
  end
  return "pause"
end

enemy.states.pause = function(me)       -- state 7: stands (animation 0) for 2 s (1.5 s on Hard)
  me:stop()
  me:play("stand")
  if me:hard_mode() then
    me:wait(1.5)
  else
    me:wait(2)
  end
  if me.next_ == 1 then
    return "wait"
  end
  return "throw"
end

enemy.states.throw = function(me)       -- state 4: turns to the side, animation 2 for 1 s, a bandage straight ahead
  me:stop()
  if me.side == 0 then
    me:face("player")
  elseif me.side == 1 then
    me:face("right")
  else
    me:face("left")
  end
  me:play("throw")
  me:wait(1)
  me:shoot("mummy bandage", {angle = 0, x = 0, y = -24})  -- (its shot (0, 76); on Hard also angle 17 and angle 31)
  if me:hard_mode() then
    me:shoot("mummy bandage", {angle = 17, x = 0, y = -24})
    me:shoot("mummy bandage", {angle = 31, x = 0, y = -24})
  end
  return "walk"
end

enemy.states.walk = {                   -- state 3: animation 1, 50 px/s (100 on Hard) the way it faces, for the walk time
  on_enter = function(me)
    me:play("walk")
  end,
  each_frame = function(me)
    if me:hard_mode() then
      me:walk_forward(1.667 * 60)
    else
      me:walk_forward(49.98)
    end
    if me:wall_ahead() or me:ledge_ahead() then  -- its own turn: a wall on that side, or no floor ahead
      me:turn()
    end
    if me:time_in_state() >= me.walk_time then
      return "throw_again"
    end
  end,
}

enemy.states.throw_again = function(me)  -- state 5: stops, animation 2 for 1 s, another bandage the way it now faces
  me:stop()
  me:play("throw")
  me:wait(1)
  me:shoot("mummy bandage", {angle = 0, x = 0, y = -24})  -- (on Hard also angle 17 and angle 31)
  if me:hard_mode() then
    me:shoot("mummy bandage", {angle = 17, x = 0, y = -24})
    me:shoot("mummy bandage", {angle = 31, x = 0, y = -24})
  end
  return "decide"
end
