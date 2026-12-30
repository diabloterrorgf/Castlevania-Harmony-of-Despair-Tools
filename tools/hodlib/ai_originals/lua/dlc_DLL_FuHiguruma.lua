-- Gyropyre (DLL_FuHiguruma): its own AI, written down (docs/research/ai_copies/DLL_FuHiguruma.md). Think 0x891118B8,
-- state +17600: 0 start, 1 roll 0x891119B8, 2 jump 0x89111AE0 (3 and 4 are never entered), 5 dying (its own).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FuHiguruma")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {home_room = 0, out = false}

enemy.states.start = function(me)       -- state 0: speed 0, then rolls
  me:stop()
  me.home_room = me:room()
  me.out = false
  return "roll"
end

enemy.states.roll = function(me)        -- state 1: 150 px/s = 2.5 px a frame
  me:walk_forward(150)
  -- its turn is where its room ends 64 px ahead; the copy turns once it has rolled out of its room
  if me:room() ~= me.home_room then
    if not me.out then
      me:turn()
      me.out = true
    end
  else
    me.out = false
  end
  if me:wall_ahead() or me:ledge_ahead() then
    return "jump"
  end
end

enemy.states.jump = {                   -- state 2: vy = -200 px/s, about 33 px high with the game's gravity
  on_enter = function(me)
    me:walk_forward(150)
    me:jump(33)
  end,
  each_frame = function(me)
    if me:room() ~= me.home_room then
      if not me.out then
        me:turn()
        me.out = true
      end
    else
      me.out = false
    end
    if me:wall_ahead() then             -- a wall ahead stops its speed across while in the air
      me:stop()
    else
      me:walk_forward(150)
    end
    if me:time_in_state() > 0.1 and me:on_ground() then
      return "roll"
    end
  end,
}
