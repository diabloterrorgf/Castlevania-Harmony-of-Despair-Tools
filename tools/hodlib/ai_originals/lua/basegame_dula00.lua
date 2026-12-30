-- Dullahan (dula00): a command in +0xF3AC (switch at 0x82302658) with a step in +0xF3B4; its jointed model
-- (+0xF4C0) plays the body's actions. Rough: walk speed / durations come from that model and were not read.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("dula00")
enemy.first = "wake"

enemy.states.wake = function(me)
  -- 0x823087D8 its own wake check (not decoded); the script starts when a player is alive
  me:stop()
  while not me:has_player() do
    me:wait(0.2)
  end
  return "pause"
end

enemy.states.pause = {
  on_enter = function(me)
    -- command 12 (0x82305580): stands, no speed, 0.5 s, then 0x82302B70 decides
    me:stop()
    me:wait(0.5)
  end,
  each_frame = function(me)
    -- 0x82302B70: turn first if the player is on its other side (command 5)
    if not me:facing_player() then
      return "turn"
    end
    local adx = math.abs(me:dx("player"))
    local tol = me:random(0, 100)
    if adx >= 140 - tol and adx <= 140 + tol then
      -- 0x82307620: kind by weights 40 / 30 / 30
      local r = me:random(0, 100)
      if r < 40 then
        if not me:wall_ahead() then
          return "attack"
        end
      elseif r < 70 then
        if not me:wall_ahead() then
          return "leap_attack"
        end
      else
        return "stand"
      end
      if me:chance(50) then
        return "step_back"
      end
      return "stand"
    elseif adx < 140 then
      return "step_back"
    else
      return "walk"
    end
  end,
}

enemy.states.turn = function(me)
  -- command 5 (0x823037A0): its turn (sprite animation 6, flipped at its midpoint)
  me:stop()
  me:play("turn")
  me:face("player")
  me:wait(0.5)
  return "pause"
end

enemy.states.walk = function(me)
  -- command 3 (0x82303360): one walk cycle of its model toward the player (speed not read: 1 is a stand-in)
  me:walk_forward(60)
  me:wait(1)
  me:stop()
  return "pause"
end

enemy.states.step_back = function(me)
  -- command 4 (0x82303550): one step cycle backwards (speed not read: 1 is a stand-in)
  me:walk_forward(60)
  me:wait(1)
  me:stop()
  return "pause"
end

enemy.states.attack = function(me)
  -- commands 6 / 7 (0x82303BA0 / 0x82304028): a sword attack of its model (which one by a flag it samples every 0.3 s)
  me:stop()
  me:wait(1)
  return "pause"
end

enemy.states.leap_attack = function(me)
  -- command 8 (0x823044B0): a jump at about 104.65 px/s forward and 348.84 px/s up, then its landing
  me:walk_forward(104.4)
  me:jump(100)
  me:wait(0.2)
  while not me:on_ground() and me:time_in_state() < 3 do
    me:wait(0.05)
  end
  me:stop()
  me:wait(0.5)
  return "pause"
end

enemy.states.stand = function(me)
  -- command 10 (0x82304E80): a standing action of its model, then the pause
  me:stop()
  me:wait(1)
  return "pause"
end
