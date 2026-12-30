-- R. Black Leopard (DLL_FCpanther): its own AI, written down (docs/research/ai_copies/DLL_FCpanther.md). Think
-- 0x88291960, state +17600: 0 crouch 0x88291AB8, 1 run 0x88291BA0, 2 hop 0x88291DC0, 3 high leap 0x88291EA8,
-- 4 dying (its own code). It never turns toward the player.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FCpanther")
enemy.first = "crouch"
-- its own values (me.<name>) and what they start as
enemy.values = {from_hop = false, turned_once = false, room_wait = 0, slow = false}

enemy.states.crouch = {                 -- state 0, on entering: stands, animation 0; its home room = the room it is in
  on_enter = function(me)
    me:stop()
    me:play("crouch")
  end,
  each_frame = function(me)
    if me:was_hit() then                -- hurt while crouching: it runs (its OnDamaged)
      return "run"
    end
    if me:room("player") == me:room() and math.abs(me:dx("player")) < 80 and math.abs(me:dy("player")) < 128 then
      return "run"
    end
  end,
}

enemy.states.run = {                    -- state 1, on entering: after its very first hop it turns around, once in its life
  on_enter = function(me)
    if me.from_hop and not me.turned_once then
      me.turned_once = true
      me:turn()
    end
    me.from_hop = false
    me:play("run")
    me:walk_forward(150)                -- 150 px/s the way it faces
  end,
  each_frame = function(me)
    if me:wall_ahead() then
      me:turn()
    else
      local out = false
      if me.room_wait > 0 then          -- (after a room turn it does not look again for 1 s)
        me.room_wait = me.room_wait - me:frame_time()
      elseif me:room() ~= me:room("home") then
        me.room_wait = 1
        out = true
      end
      if out then                       -- out of its home room: turns back
        me:turn()
      elseif me:ledge_ahead() then
        return "hop"
      elseif me:hard_mode() and me:room("player") == me:room() and math.abs(me:dx("player")) < 60
          and me:dy("player") < -40 and me:dy("player") > -80 then
        return "leap"                   -- Hard only: a high leap at a player 40-80 px above it
      end
    end
  end,
}

enemy.states.hop = {                    -- state 2: vy -120 px/s (about 12 px high), animation 1 once, off the ledge
  on_enter = function(me)
    me:play("hop")
    me:jump(12)
    me.slow = false
  end,
  each_frame = function(me)
    if me:wall_ahead() then             -- against a wall its sideways speed drops to 16 px/s for the rest of the jump
      me.slow = true
    end
    if me.slow then
      me:walk_forward(0.267 * 60)
    else
      me:walk_forward(150)
    end
    if me:vy() / 60 >= 0 and me:on_ground() then
      me.from_hop = true
      return "run"
    end
  end,
}

enemy.states.leap = {                   -- state 3: vy -250 px/s (about 52 px high), otherwise as the hop
  on_enter = function(me)
    me:play("hop")
    me:jump(52)
    me.slow = false
  end,
  each_frame = function(me)
    if me:wall_ahead() then
      me.slow = true
    end
    if me.slow then
      me:walk_forward(0.267 * 60)
    else
      me:walk_forward(150)
    end
    if me:vy() / 60 >= 0 and me:on_ground() then
      me.from_hop = false
      return "run"
    end
  end,
}
