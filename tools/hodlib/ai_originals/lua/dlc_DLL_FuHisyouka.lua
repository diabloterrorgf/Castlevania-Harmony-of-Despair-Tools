-- Flying Flower (DLL_FuHisyouka): its own AI, written down (docs/research/ai_copies/DLL_FuHisyouka.md). Think
-- 0x88F91920, state +17600: 0 idle 0x88F919E8, 1 ready 0x88F91AD0, 2 hop 0x88F91BD0, 4 dying (its own).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FuHisyouka")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {side = 0, lost = 0, fall = 0}

local function sign(x) return x > 0 and 1 or x < 0 and -1 or 0 end  -- 1, -1 or 0

enemy.states.start = function(me)
  me.side = 1
  return "idle"
end

enemy.states.idle = {                   -- state 0: animation 1, gravity on
  on_enter = function(me)
    me:gravity(true)
    me:stop()
    me:play("stand")
  end,
  each_frame = function(me)             -- a hit, or a player in its room within 128 x 128
    if me:was_hit() then
      me.lost = 0
      return "ready"
    end
    if me:has_player() and me:room("player") == me:room() and math.abs(me:dx("player")) < 128
        and math.abs(me:dy("player")) < 128 then
      return "ready"
    end
  end,
}

enemy.states.ready = {                  -- state 1
  on_enter = function(me)
    me:gravity(true)
    me:stop()
    me:play("stand")
  end,
  each_frame = function(me)             -- +17636: the time no player is in its room, counted only here
    if me:has_player() and me:room("player") == me:room() then
      me.lost = 0
    else
      me.lost = me.lost + me:frame_time()
      if me.lost > 5 then
        return "idle"
      end
    end
    if me:time_in_state() > 0.1 then
      return "hop"
    end
  end,
}

enemy.states.hop = {                    -- state 2: its side, then the hop with its own gravity
  on_enter = function(me)
    if me:hard_mode() or me:random_int(0, 9999) < 6000 then
      me:face("player")
    end
    if me:has_player() and me:dx("player") ~= 0 then
      me.side = sign(me:dx("player"))
      if not me:facing_player() then
        me.side = 0 - me.side
      end
    end
    me:gravity(false)
    me:play("hop")
    me.fall = -110
    me:velocity(me.side * 80, me.fall)
  end,
  each_frame = function(me)
    if me:wall_ahead() then
      me:turn()
      me.side = 0 - me.side
    end
    me.fall = me.fall + 320 * me:frame_time()
    me:velocity(me.side * 80, me.fall)
    if me.fall > 0 and me:on_ground() then
      return "ready"
    end
  end,
}
