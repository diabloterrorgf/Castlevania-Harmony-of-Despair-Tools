-- Cave Troll (cyupa): its own AI, written down (docs/research/ai_copies/cyupa.md). Its think 0x822FE178 runs states 1
-- wait, 2 hop, 3 decide, 4 turn and its three attacks (+0xF3A4, steps +0xF3C8). Its gravity is 0.7 of the normal (its
-- state 0). Its attacks are its own code: attack own 1 its close attack (a hit object of its own), 2 its leap, 3 its
-- flail. Most of its animations are on its second set of sprites, which `anim` can't play. Its death is its own.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("cyupa")
enemy.first = "wait"
-- its own values (me.<name>) and what they start as
enemy.values = {side = 0}

local function sign(x) return x > 0 and 1 or x < 0 and -1 or 0 end  -- 1, -1 or 0

enemy.states.wait = function(me)        -- state 1: until a player is in its box (300 px across, 150 up or down) or it is hit
  me:stop()
  if me:was_hit() then                  -- (its hit handler: state 1 -> 2, without turning)
    return "hop"
  end
  if me:has_player() and math.abs(me:dx("player")) < 300 and math.abs(me:dy("player")) < 150 then
    me:face("player")
    return "hop"
  end
end

enemy.states.hop = {                    -- state 2 step 0: a small hop ahead, 60 px/s across and 150 px/s up
  on_enter = function(me)
    me.side = sign(me:dx("player"))     -- (the side it faces)
    if not me:facing_player() then
      me.side = -me.side
    end
    if me.side == 0 then
      me.side = 1
    end
    me:velocity(me.side * 60, -150)
  end,
  each_frame = function(me)             -- state 2 steps 1-4: keeps 60 px/s across until it lands; the landing sound
    me:velocity(me.side * 60, me:vy())
    if me:time_in_state() > 0.05 and me:on_ground() and me:vy() / 60 >= 0 then
      me:sound("SE_EN_CHUPA_CHAKUCHI")
      return "decide"
    end
  end,
}

enemy.states.decide = function(me)      -- state 3: stands; 0.1 s later it picks by the distance across, every frame until
  me:velocity(0, me:vy())               -- one is possible
  if me:time_in_state() > 0.1 and me:has_player() then
    local d = math.abs(me:dx("player"))
    if d < 100 then
      if d < 30 then
        return "flail"
      end
      if d < 70 then
        return "grab"
      end
      if not me:wall_ahead() then       -- (its own sweep: the leap only with the way clear on both sides)
        return "leap"
      end
    elseif not me:facing_player() and me:dx("player") ~= 0 then
      return "turn_round"               -- the player behind it
    elseif not me:wall_ahead() then     -- (its own sweep ahead: the hop only with the way clear)
      return "hop"
    end
  end
end

enemy.states.turn_round = {             -- state 4: stands, animation 2 on its first sprite
  on_enter = function(me)
    me:velocity(0, me:vy())
    me:play("turn")
  end,
  each_frame = function(me)             -- when animation 2 has ended and 0.2 s passed: turns, then picks without its sweep
    me:velocity(0, me:vy())
    if me:animation_done() and me:time_in_state() > 0.2 then
      local d = math.abs(me:dx("player"))
      me:turn()
      if d < 100 then
        if d < 70 then
          return "grab"
        end
        return "leap"
      end
      return "hop"
    end
  end,
}

enemy.states.grab = {                   -- state 6, its own code (attack own 1): stops, faces; after 0.5 s (0.3 s on Hard) a
  on_enter = function(me)
    me:velocity(0, me:vy())             -- hit object 10 px ahead of it, held 1 s
    me:face("player")
    me:own_attack(1)                    -- state 6: its own close attack
  end,
  each_frame = function(me)
    me:velocity(0, me:vy())
    if me:time_in_state() > 1.5 or me:hard_mode() and me:time_in_state() > 1.3 then
      return "decide"
    end
  end,
}

enemy.states.leap = {                   -- state 5, its own code (attack own 2): faces, winds up (animation 5), leaps straight
  on_enter = function(me)
    me:velocity(0, me:vy())             -- up at 300 px/s; 0.5 s later it stops in the air, turns its body toward the player,
    me:face("player")                   -- holds a hit object at its head for 0.8 s, springs back and falls, landing with a sound
    me:own_attack(2)                    -- state 5: its own leap
  end,
  each_frame = function(me)
    if me:time_in_state() > 1 and me:on_ground() then
      return "decide"
    end
  end,
}

enemy.states.flail = {                  -- state 7, its own code (attack own 3): faces, animation 3, then about 2 s of its
  on_enter = function(me)
    me:velocity(0, me:vy())             -- second sprite's animation 15, then animation 4 for 2 s with a sound every 0.25 s
    me:face("player")                   -- and dust every 0.1 s
    me:own_attack(3)                    -- state 7: its own flail
  end,
  each_frame = function(me)
    me:velocity(0, me:vy())
    if me:time_in_state() > 4 then
      return "decide"
    end
  end,
}
