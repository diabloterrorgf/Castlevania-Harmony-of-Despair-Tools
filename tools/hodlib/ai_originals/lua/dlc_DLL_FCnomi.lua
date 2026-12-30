-- R. Hunchback = Fleaman (DLL_FCnomi): its own AI, written down (docs/research/ai_copies/DLL_FCnomi.md). Think
-- 0x88891E18 -> 0x88891E30 (normal), state +17600: 0 wait, 1 pause, 2 hop, 3 leap, 4 carried, 5 drop, 6 dying (its own
-- code). Its hops set its speed once (the game's gravity does the rest): `velocity` keeps that, with `vy` as it falls.
-- `fresh` marks a state's first frame (its code's "entered" byte); `side` is the side it faces (-1 / 1).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FCnomi")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {gone = 0, fresh = false, high = false, known = false, side = 0, keep = false, back = false}

enemy.states.start = function(me)
  me.gone = 0                           -- seconds with no player in its room (5: back to the wait)
  me.fresh = true
  if me:setting("Mode") == 1 then       -- "rides an eagle": without its eagle it drops at once (see the notes)
    return "drop"
  end
  return "wait"
end

enemy.states.drop = function(me)        -- state 5: stands still in the air, anim 2, falls until it lands
  if me.fresh then
    me.fresh = false
    me:stop()
    me:play("hop")
    me:gravity(true)
  end
  if me:on_ground() then
    me.fresh = true
    return "pause"
  end
end

-- state 0: crouched (anim 0) until a player in its room is within 128 px both ways, or it is hit
enemy.states.wait = function(me)
  if me.fresh then
    me.fresh = false
    me:stop()
    me:play("crouch")
  end
  if me:was_hit() or me:has_player() and me:room("player") == me:room() and math.abs(me:dx("player")) < 128
      and math.abs(me:dy("player")) < 128 then
    me.gone = 0
    me.fresh = true
    return "pause"
  end
end

enemy.states.pause = function(me)       -- state 1: stands (anim 1) 0.1 s, then a hop, or a leap when the player is close
  if me.fresh then
    me.fresh = false
    me:stop()
    me:play("stand")
  end
  if me:has_player() and me:room("player") == me:room() then
    me.gone = 0
  else
    me.gone = me.gone + me:frame_time()
    if me.gone > 5 then                 -- 5 s with no player in its room: back to the wait
      me.fresh = true
      return "wait"
    end
  end
  if me:time_in_state() > 0.1 then
    me.fresh = true
    if me.high then                     -- it landed against a wall after a low hop
      me.high = false
      return "leap"
    end
    if me:has_player() and me:room("player") == me:room() and math.abs(me:dx("player")) < 32
        and math.abs(me:dy("player")) < 32 then
      return "leap"
    end
    return "hop"
  end
end

enemy.states.hop = function(me)         -- state 2: a low hop, 140 px/s ahead and 90 px/s up (anim 2, once)
  local up = me:vy() / 60
  if me.fresh then
    me.fresh = false
    if not me.known then                -- (the side it was placed facing, read once)
      me.known = true
      me.side = 1
      if me:dx("player") < 0 then
        me.side = -1
      end
      if not me:facing_player() then
        me.side = -me.side
      end
    end
    if me.keep then                     -- after landing at a wall: the same way again
      me.keep = false
    elseif me.back then                 -- after a leap that landed at a wall: turns around
      me.back = false
      me.side = -me.side
    elseif me:hard_mode() or me:random_int(0, 9999) < 4000 then
      me.side = -1                      -- 40 % (always on Hard): turns to the player
      if me:dx("player") > 0 then
        me.side = 1
      end
    end
    if me.side == 1 then
      me:face("right")
    else
      me:face("left")
    end
    me:play("hop")
    up = -1.5
  end
  local ahead = me.side * 140
  if me:wall_ahead() then
    ahead = me.side * 16                -- against a wall it only creeps
  end
  me:velocity(ahead, up * 60)
  if me:room("player") ~= me:room() or not me:has_player() then
    me.gone = me.gone + me:frame_time()
  else
    me.gone = 0
  end
  if up >= 0 and me:on_ground() then    -- landed
    if me:wall_ahead() then
      me.keep = true                    -- at a wall: next a leap, the same way
      me.high = true
    end
    me.fresh = true
    return "pause"
  end
end

enemy.states.leap = function(me)        -- state 3: a high leap, 60 px/s ahead and 250 px/s up (anim 2, once)
  local up = me:vy() / 60
  if me.fresh then
    me.fresh = false
    if not me.known then
      me.known = true
      me.side = 1
      if me:dx("player") < 0 then
        me.side = -1
      end
      if not me:facing_player() then
        me.side = -me.side
      end
    end
    if me.keep then
      me.keep = false
    elseif me.back then
      me.back = false
      me.side = -me.side
    elseif me:hard_mode() or me:random_int(0, 9999) < 4000 then
      me.side = -1
      if me:dx("player") > 0 then
        me.side = 1
      end
    end
    if me.side == 1 then
      me:face("right")
    else
      me:face("left")
    end
    me:play("hop")
    up = -250 / 60
  end
  local ahead = me.side * 60
  if me:wall_ahead() then
    ahead = me.side * 16
  end
  me:velocity(ahead, up * 60)
  if me:room("player") ~= me:room() or not me:has_player() then
    me.gone = me.gone + me:frame_time()
  else
    me.gone = 0
  end
  if up >= 0 and me:on_ground() then
    if me:wall_ahead() then
      me.back = true                    -- at a wall: it turns around before its next jump
    end
    me.fresh = true
    return "pause"
  end
end
