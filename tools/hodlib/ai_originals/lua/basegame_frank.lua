-- The Creature (frank): its states are functions kept in +0xF3F8; think 0x82316600 runs the current one.
-- Speeds: px/s / 60 (frank has its own step, no 8 px cap). Timers in seconds, from its state code.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("frank")
enemy.first = "sleep"
-- its own values (me.<name>) and what they start as
enemy.values = {last = 0}

enemy.states.sleep = function(me)
  -- 0x823178C8 idle + 0x82316E80: it stays idle until a player is in its room (at any
  -- distance), or within 256 px with no wall between them (0x82316FF4)
  me:stop()
  me:play("stand")
  while not me:has_player() or me:room("player") ~= me:room()
      and (me:distance("player") >= 256 or not me:sees_player()) do
    me:wait(0.1)
  end
  return "think"
end

enemy.states.think = function(me)
  -- 0x82316E80 picks the next action (+0xF404, the last pick in +0xF400), then 0x823179E8 stands 1 s (anim 0)
  me:stop()
  me:play("stand")
  local adx = math.abs(me:dx("player"))
  local nxt = 0
  if not me:facing_player() then
    nxt = 1
  elseif adx < 5 then
    nxt = 3
  elseif adx < 60 then
    local r = me:random(0, 65)
    if r < 10 then
      nxt = 3
    elseif r < 50 then
      if me.last ~= 4 and not me:wall_ahead() then
        nxt = 4
      else
        nxt = 5
      end
    elseif r < 60 then
      if me.last == 6 then
        nxt = 5
      else
        nxt = 6
      end
    elseif me.last == 7 then
      nxt = 6
    else
      nxt = 7
    end
  elseif adx < 250 then
    local r = me:random(0, 55)
    if r < 5 or adx >= 150 and r < 10 then
      nxt = 2
    elseif r < 10 then
      nxt = 3
    elseif r < 30 then
      if me.last ~= 5 then
        nxt = 5
      else
        nxt = 6
      end
    elseif r < 50 then
      if me.last == 6 then
        nxt = 5
      else
        nxt = 6
      end
    elseif me.last == 7 then
      nxt = 6
    else
      nxt = 7
    end
  else
    nxt = 2
  end
  if nxt >= 4 then
    me.last = nxt
  end
  me:wait(1)
  if nxt == 1 then
    return "turn"
  elseif nxt == 2 then
    return "step_forward"
  elseif nxt == 3 then
    return "step_back"
  elseif nxt == 4 then
    return "grab"
  elseif nxt == 5 then
    return "front_attack"
  elseif nxt == 6 then
    return "aimed_attack"
  else
    return "leap"
  end
end

enemy.states.turn = function(me)
  -- 0x82317FC8: animation 12 for 0.35 s, turned toward the player (0x82316D90)
  me:stop()
  me:play("turn")
  me:face("player")
  me:wait(0.35)
  return "think"
end

enemy.states.step_forward = function(me)
  -- 0x82317D20: two steps at 40 px/s (0.36-0.61 s and 0.96-1.18 s), animation 0
  me:play("stand")
  me:stop()
  me:wait(0.36)
  me:walk_forward(40.2)
  me:wait(0.25)
  me:stop()
  me:wait(0.35)
  me:walk_forward(40.2)
  me:wait(0.22)
  me:stop()
  return "think"
end

enemy.states.step_back = function(me)
  -- 0x82317E70: the same two steps backwards (-40 px/s)
  me:play("stand")
  me:stop()
  me:wait(0.36)
  me:walk_forward(40.2)
  me:wait(0.25)
  me:stop()
  me:wait(0.35)
  me:walk_forward(40.2)
  me:wait(0.22)
  me:stop()
  return "think"
end

enemy.states.grab = function(me)
  -- 0x823180E8: animation 1; from 0.78 to 1.05 s it grabs a player near a point 54 px ahead
  me:stop()
  me:play("grab")
  me:wait(0.78)
  me:sound("SE_EN_FRANKEN_TSUKAMI")     -- (its grab sound as the grab begins)
  if me:distance("player") < 54 then
    return "throw"
  end
  me:wait(0.27)
  if me:distance("player") < 54 then
    return "throw"
  end
  me:wait(1.05)
  return "think"
end

enemy.states.throw = function(me)
  -- 0x82318528: animation 2, the held player carried along its path (0.1 / 0.2 / 0.3 / 0.8 / 1.1 s) and thrown
  me:stop()
  me:play("throw")
  me:wait(1.1)
  return "think"
end

enemy.states.front_attack = function(me)
  -- 0x82318BE8 -> 0x82318D60 -> 0x82318E20: animation 7 for 2.48 s, 8 looped for 4.5 s (its hurting effect,
  -- made 37 px in front of it, runs meanwhile), then 9 for 0.28 s
  me:stop()
  me:play("attack_wind_up")
  me:sound("SE_EN_FRANKEN_TAME")        -- (its sound with animation 7)
  me:wait(2.48)
  me:play("attack")
  me:wait(4.5)
  me:play("attack_recover")
  me:wait(0.28)
  return "think"
end

enemy.states.aimed_attack = function(me)
  -- 0x82318EF0: animation 14 for 0.48 s; 0x82318FE8 + its vt+0x6C: body animation 23, the arm aims at the
  -- player for up to 2 s while the player stays in front
  me:stop()
  me:play("aim_wind_up")
  me:wait(0.48)
  me:play("aim")
  while me:facing_player() and me:time_in_state() < 2.48 do
    me:wait(0.05)
  end
  -- 0x823191B0: recoil at -100 px/s for 0.18 s; 0x82319390: the attack runs up to 2.5 s
  me:walk_forward(100.2)
  me:wait(0.18)
  me:stop()
  me:wait(2.5)
  -- 0x823195F8: animation 15 for 0.28 s
  me:play("aim_recover")
  me:wait(0.28)
  return "think"
end

enemy.states.leap = function(me)
  -- 0x823196F8: animation 3; at 0.4 s it takes off up at 240 px/s with the speed to reach the spot it picked
  -- in 1.4 s; 0x823198E8 its own arc; 0x82319E08 on landing: animation 4 for 1.28 s
  me:stop()
  me:play("leap")
  me:wait(0.4)
  me:sound("SE_EN_FRANKEN_JUMP")        -- (its take-off sound)
  me:walk_forward(math.abs(me:dx("player")) / 84 * 60)
  me:jump(48)
  me:wait(0.2)
  while not me:on_ground() and me:time_in_state() < 3 do
    me:wait(0.05)
  end
  me:stop()
  me:play("land")
  me:sound("SE_EN_FRANKEN_CHAKUTI")     -- (its landing sound)
  me:wait(1.28)
  return "think"
end
