-- R. Zombie (DLL_FCzombi): its own AI, written down (docs/research/ai_copies/DLL_FCzombi.md). Think 0x88411A00,
-- state +17600: 0 buried 0x88411B68, 1 rising 0x88411C80, 2 walk 0x88411DB0, 3 fall (inline), 4 dying (its own).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FCzombi")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {myroom = 0, spd = 0, cool = 0, flick = false}

enemy.states.start = {
  on_enter = function(me)
    me:hide()                           -- buried: invisible and harmless
    me:harmless(true)
    me.myroom = me:room()               -- its home room (+543)
    me.spd = 1                          -- 60 px/s
    if me:hard_mode() then              -- Hard: 90 px/s
      me.spd = 1.5
    end
    me.cool = 0
  end,
  each_frame = function(me)             -- state 0
    me:stop()
    if me:has_player() and me:room("player") == me:room() and math.abs(me:dx("player")) < 128
        and math.abs(me:dy("player")) < 64 then
      me:face("player")
      return "rising"
    end
  end,
}

enemy.states.rising = function(me)      -- state 1: 1 s, flickering every frame; its touch hurts from now on
  me:stop()
  me:harmless(false)
  me.flick = not me.flick
  if me.flick then
    me:show()
  else
    me:hide()
  end
  if me:time_in_state() >= 1 then
    me:show()
    return "walk"
  end
end

enemy.states.walk = function(me)        -- state 2: vx = side * 60 px/s; turns at a wall; walks off ledges
  me:walk_forward(me.spd * 60)
  if me:wall_ahead() then
    me:turn()
  end
  if me.cool > 0 then                   -- its room-edge turn, at most once a second
    me.cool = me.cool - me:frame_time()
  elseif me:room() ~= me.myroom then
    me.cool = 1
    me:turn()
  end
  if not me:on_ground() then
    return "fall"
  end
end

enemy.states.fall = function(me)        -- state 3: vx = 0 until it lands; then the room it is in is its home room
  me:stop()
  if me:on_ground() then
    me.myroom = me:room()
    return "walk"
  end
end
