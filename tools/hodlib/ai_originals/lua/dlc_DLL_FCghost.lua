-- R. Ghost (DLL_FCghost): its own AI, written down (docs/research/ai_copies/DLL_FCghost.md). Think 0x88191798,
-- state +17600: 0 hidden, 1 appear 0x88191930, 2 drift 0x881919E0, 3 dying (its own code). No collision of its own.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FCghost")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {vis = false}

enemy.states.start = {                  -- its activation 0x88191650: both pictures hidden, its touch box off
  on_enter = function(me)
    me:gravity(false)
    me:walls(false)
    me:stop()
    me:hide()
    me:harmless(true)
  end,
  each_frame = function(me)             -- state 0: still until a player in its room is within 128 px across and up or down
    me:stop()
    if me:has_player() and me:room("player") == me:room() and math.abs(me:dx("player")) < 128
        and math.abs(me:dy("player")) < 128 then
      return "appear"
    end
  end,
}

enemy.states.appear = {                 -- state 1: turns to the player, then flickers in for 1 s (shown every other frame)
  on_enter = function(me)
    me:face("player")
    me.vis = false
  end,
  each_frame = function(me)
    if me:time_in_state() >= 1 then
      me:show()
      return "drift"
    end
    me.vis = not me.vis
    if me.vis then
      me:show()
    else
      me:hide()
    end
  end,
}

enemy.states.drift = {                  -- state 2: its touch box on; every 0.5 s (the first at once) a new velocity
  on_enter = function(me)
    me:harmless(false)
  end,
  each_frame = function(me)
    if me:every(0.5) then
      if me:has_player() then
        local d = me:distance("player")
        local ux = 0
        local uy = 0
        if d > 0 then                   -- the unit direction to the player
          ux = me:dx("player") / d
          uy = me:dy("player") / d
        end
        local spd = 40                  -- px/s; 50 on Hard
        if me:hard_mode() then
          spd = 50
        end
        me:velocity((ux + me:random(-0.1, 0.1)) * spd, (uy + me:random(-0.1, 0.1)) * spd)
        me:face("player")
      end
    end
  end,
}
