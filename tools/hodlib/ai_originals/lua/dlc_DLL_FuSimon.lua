-- Hellmont (DLL_FuSimon): its own AI, written down (docs/research/ai_copies/DLL_FuSimon.md). Think 0x88F11828,
-- state +17600: 0 walk 0x88F118B0, 1 chase 0x88F11A08, 2 swing 0x88F11CD8, 3 dying (its own).
-- In range 0x88F120A0: same room, |dx| < 128, -80 < dy < 80.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FuSimon")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {spd = 0, pause = 0, lost = 0}

enemy.states.start = function(me)
  me.spd = 0.67                         -- 40 px/s, 64 on Hard
  if me:hard_mode() then
    me.spd = 1.07
  end
  return "walk"
end

enemy.states.walk = function(me)        -- state 0
  me:walk_forward(me.spd * 60)
  if me:wall_ahead() or me:ledge_ahead() then
    me:turn()
  end
  if me:has_player() and me:room("player") == me:room() and math.abs(me:dx("player")) < 128
      and math.abs(me:dy("player")) < 80 then
    me.pause = 0.8
    me:face("player")
    me.lost = 0
    return "chase"
  end
end

enemy.states.chase = function(me)       -- state 1
  if me:has_player() and me:room("player") == me:room() and math.abs(me:dx("player")) < 128
      and math.abs(me:dy("player")) < 80 then
    me.lost = 0
  else
    me.lost = me.lost + me:frame_time()
    if me.lost > 5 then
      return "walk"
    end
  end
  if me:wall_ahead() or me:ledge_ahead() then  -- it stands at a wall or ledge (no turn)
    me:stop()
  else
    me:walk_forward(me.spd * 60)
  end
  if me:every(0.5) then
    if not me:facing_player() then
      me:stop()
      me:face("player")
    end
  end
  if me.pause < 0.8 then                -- its swing pause +17624, up to 0.8 s
    me.pause = me.pause + me:frame_time()
  elseif me:facing_player() and math.abs(me:dx("player")) < 80 and math.abs(me:dy("player")) < 80 then
    return "swing"
  end
end

enemy.states.swing = {                  -- state 2: animation 1 once
  on_enter = function(me)
    me:stop()
    me:play("swing")
  end,
  each_frame = function(me)
    if me:animation_frame() == 4 then   -- its whip hurts only on key frame 4 (0x88F11D74): 8..48 px ahead, 16..22 px up
      me:attack_box(8, -22, 48, -16)
    end
    if me:has_player() and me:room("player") == me:room() and math.abs(me:dx("player")) < 128
        and math.abs(me:dy("player")) < 80 then
      me.lost = 0
    else
      me.lost = me.lost + me:frame_time()
      if me.lost > 5 then
        return "walk"
      end
    end
    if me:animation_done() then
      me.pause = 0
      return "chase"
    end
  end,
}
