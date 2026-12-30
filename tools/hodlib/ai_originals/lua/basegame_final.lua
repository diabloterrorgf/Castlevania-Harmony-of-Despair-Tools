-- Final Guard (final): its think sub_8230EE50 calls the state function in +0xF448 (a jointed model, no sprite)
-- It never turns. It stands for 1-2 s, then picks a move by how far the player is (sub_823133B0).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("final")
enemy.first = "start"

enemy.states.start = function(me)
  me:gravity(true)
  me:walls(true)
  return "idle"
end

enemy.states.idle = function(me)        -- sub_82310E58: stands (model animation 15), waits random(1, 2) s
  me:stop()
  me:wait(me:random(1, 2))
  return "choose"
end

enemy.states.choose = function(me)      -- sub_823133B0
  local ad = math.abs(me:dx("player"))
  if not me:facing_player() then        -- player behind (sub_82313C60)
    if me:chance(9.1) then              -- 1 in 11
      return "move5"
    end
    return "step_back"
  end
  if me:wall_ahead() or me:ledge_ahead() then  -- front blocked: its sweep 112 px ahead (sub_82313D20)
    return "step_back"
  end
  if ad < 112 then
    local r = me:random(0, 31)
    if r < 10 then
      return "move3"
    elseif r < 20 then
      return "move4"
    elseif r < 25 then
      return "move5"
    elseif r < 26 then
      return "move6"
    elseif r < 27 then
      return "move7"
    elseif r < 29 then
      return "move8"
    end
    return "step_back"
  end
  if ad < 208 then
    local r = me:random(0, 30)
    if r < 1 then
      return "move3"
    elseif r < 2 then
      return "move4"
    elseif r < 7 then
      return "move5"
    elseif r < 17 then
      return "move6"
    elseif r < 27 then
      return "move7"
    elseif r < 28 then
      return "move8"
    end
    return "step_forward"
  end
  if me:chance(9.1) then                -- far: 1 in 11 move 5, else a step forward
    return "move5"
  end
  return "step_forward"
end

enemy.states.step_forward = function(me)  -- sub_823110F0: model animation 2, moved by the animation (root motion)
  me:walk_forward(60)                   -- STAND-IN speed and length: the real step is one cycle of its walk animation
  me:wait(1)
  return "choose"
end

enemy.states.step_back = function(me)   -- sub_823113E8: model animation 3, backward (it never turns)
  me:walk_away("player", 60)            -- STAND-IN speed and length
  me:wait(1)
  return "choose"
end

enemy.states.move3 = function(me)       -- sub_82311708: model animation 6
  me:stop()
  me:wait(1.5)                          -- STAND-IN length (its model animation)
  return "idle"
end

enemy.states.move4 = function(me)       -- sub_82311BC8: model animation 10
  me:stop()
  me:wait(1.5)
  return "idle"
end

enemy.states.move5 = function(me)       -- sub_82311E40: model animations 9, 13, 12
  me:stop()
  me:wait(1.5)
  return "idle"
end

enemy.states.move6 = function(me)       -- sub_82312348: model animation 4
  me:stop()
  me:wait(1.5)
  return "idle"
end

enemy.states.move7 = function(me)       -- sub_82312740: model animation 5
  me:stop()
  me:wait(1.5)
  return "idle"
end

enemy.states.move8 = function(me)       -- sub_82312BC8: model animations 7, 8, 14
  me:stop()
  me:wait(1.5)
  return "idle"
end
