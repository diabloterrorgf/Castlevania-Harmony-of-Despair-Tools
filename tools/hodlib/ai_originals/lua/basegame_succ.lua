-- Yorick (succ): its own AI, written down (docs/research/ai_copies/succ.md). Think 0x82356AE0 (state +0xF3A4).
-- Its kick (state 3: its skull kicked ahead with its kick sound) is its own code: attack own 1. Its death is always its
-- own (it breaks into five falling pieces). Walk speed 35 px/s (+0xF418) = 0.58 px a frame.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("succ")
enemy.first = "start"

enemy.states.start = function(me)       -- state 0: walk direction set, then state 1
  return "walk_in"
end

enemy.states.walk_in = {                -- (entering state 1: animation 0)
  on_enter = function(me)
    me:play("walk")
  end,
  each_frame = function(me)             -- state 1
    me:walk_forward(34.8)
    if me:every(1) then                 -- every 1 s (+0xF428) it turns toward the player if walking away from them
      me:face("player")
    end
    if me:wall_ahead() and me:on_ground() then  -- its own cell check 10 px ahead: on the ground it hops (200 px/s up)
      me:jump(24)
    end
    if me:every(0.5) then               -- every 0.5 s: a player in its room within 200 px across and 100 px up/down
      if me:on_ground() and me:has_player() and me:room("player") == me:room() and math.abs(me:dx("player")) < 200
          and math.abs(me:dy("player")) < 100 then
        if me:random_int(0, 2) ~= 0 then  -- its own rolls: 2 in 3 ...
          if me:random_int(0, 4) ~= 0 then  -- ... then 4 in 5 an attack, else its kick
            return "attack"
          end
          return "kick"
        end
      end
    end
  end,
}

enemy.states.attack = {                 -- state 4: stops, faces the player, plays animation 1 once through
  on_enter = function(me)
    me:stop()
    me:face("player")
    me:play("kick")
  end,
  each_frame = function(me)
    if me:animation_done() then
      me:face("player")
      return "walk_in"
    end
  end,
}

enemy.states.kick = function(me)        -- state 3: animation 1; at its 6th frame its kick sound and its skull (its own code)
  me:stop()
  me:face("player")
  me:own_attack(1)                      -- state 3: its own kick (the skull at frame 6)
  me:wait(0.7)
  return "walk_in"
end
