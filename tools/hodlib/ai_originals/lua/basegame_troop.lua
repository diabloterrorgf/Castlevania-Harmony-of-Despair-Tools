-- Gurkha Master (troop): its own AI, written down (docs/research/ai_copies/troop.md). Its think 0x823643D8 runs the
-- state function at +0xF3C8 (set by 0x82364788). It is a 3D model that moves by its animations' own motion: the
-- speeds and times of its walk, step back and lunge below are placeholders (not in its code); the ranges, the room
-- test, the 2 s rest, the 1-in-5 choice and the floor checks are. Its two attacks are its own code (attack own 1 / 2:
-- its model animations 4 and 5, its blade, sounds and effects). Its death is always its own.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("troop")
enemy.first = "rest"
-- its own values (me.<name>) and what they start as
enemy.values = {awake = false}

enemy.states.rest = function(me)        -- 0x82364CF0: model animation 0, stands 2 s, then decides (0x82364808)
  me:stop()
  me:wait(2)
  return "decide"
end

enemy.states.decide = function(me)      -- 0x82364808
  if not me.awake and me:has_player() and me:room("player") == me:room() and me:distance("player") < 250 then
    me.awake = true                     -- +0xF3C0: once a player in its room came within 250 px it stays awake
  end
  if not me.awake then
    return "rest"
  end
  if me:distance("player") > 128 then
    if not me:ledge_ahead() and not me:wall_ahead() then
      return "walk"                     -- 0x82366FA8: open space with floor under it 64 px ahead
    end
    return "attack_b"
  end
  if not me:facing_player() then
    me:face("player")                   -- player behind: it turns round and decides again
  end
  local pick = me:random_int(0, 4)      -- its random number mod 5
  if pick == 0 then
    if not me:ledge_ahead() and not me:wall_ahead() then
      return "lunge"
    end
    return "attack_b"
  end
  if pick == 1 then
    return "attack_a"
  end
  if pick == 2 then
    return "attack_b"
  end
  if pick == 3 then
    if not me:ledge_ahead() and not me:wall_ahead() then
      return "walk"
    end
    return "attack_b"
  end
  return "step_back"                    -- (its check for floor behind it is not expressible: it tries anyway)
end

enemy.states.walk = function(me)        -- 0x82364DC8: model animation 1 once, then decides again
  me:walk_forward(60)                   -- (placeholder speed: its model's motion)
  me:wait(1)
  me:stop()
  return "decide"
end

enemy.states.step_back = function(me)   -- 0x82364EE0: model animation 3 once, then decides again
  me:walk_away("player", 60)            -- (placeholder speed)
  me:wait(0.6)
  me:stop()
  return "decide"
end

enemy.states.lunge = function(me)       -- 0x82364FF8: model animation 2 once (an effect at its end), then rests
  me:walk_forward(120)                  -- (placeholder speed)
  me:wait(0.6)
  me:stop()
  return "rest"
end

-- 0x823651A8: its own attack A (model animation 4; its blade flies with its own physics)
enemy.states.attack_a = function(me)
  me:stop()
  me:own_attack(1)                      -- its own attack A (beside its own AI; refused unless it rests)
  me:wait(2)                            -- (its model animation's length: not read)
  return "rest"
end

-- 0x82365880: its own attack B (model animation 5, 500 px/s, the cells it passes checked)
enemy.states.attack_b = function(me)
  me:stop()
  me:own_attack(2)                      -- its own attack B (beside its own AI; refused unless it rests)
  me:wait(2)                            -- (its model animation's length: not read)
  return "rest"
end
