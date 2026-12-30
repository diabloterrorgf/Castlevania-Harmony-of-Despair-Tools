-- Treant (ent): its own think 0x8230AA28, state = +0x133DC, step = +0x13404. It never turns its picture: a player
-- behind it makes it walk backwards ("move toward player" does that here, as its side never changes).
-- Its walking speed comes from its 3D model's walk motion, not from its code: 0.5 below is a stand-in, not a real
-- number. Its attacks are model motions with no sprite animation, so they are only waits here.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("ent")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {aware = false}

enemy.states.start = function(me)       -- state 0 -> 1
  me:gravity(true)
  me.aware = false
  return "idle"
end

enemy.states.idle = function(me)        -- state 1: model motion 0 (idle loop); decides when a loop ends
  me:stop()
  if math.abs(me:dx("player")) < 300 and math.abs(me:dy("player")) < 150 then
    me.aware = true                     -- (+0x13434, sub_8224EEB8 box -300..300 x -150..150)
  end
  -- (stand-in for "at the end of its idle loop": the loop's length is the model's)
  if me.aware and me:time_in_state() > 2 then
    return "decide"
  end
end

enemy.states.decide = function(me)      -- the choice it makes at a loop's end (also from walk)
  if me:chance(50) then
    if me:facing_player() and math.abs(me:dx("player")) < 100 and math.abs(me:dy("player")) < 150
        and not me:wall_ahead() and not me:ledge_ahead() then
      return "swing"                    -- state 5
    end
  else
    if me:facing_player() and math.abs(me:dx("player")) < 150 and math.abs(me:dy("player")) < 150
        and not me:wall_ahead() and not me:ledge_ahead() then
      return "slam"                     -- state 4
    end
  end
  if math.abs(me:dx("player")) < 300 and math.abs(me:dy("player")) < 150 then
    return "walk"                       -- state 2 (player ahead) or 3 (player behind: it walks backwards)
  end
  return "idle"
end

enemy.states.walk = function(me)        -- states 2 / 3: model motion 1 (forward) or 2 (backwards), footsteps and leaves
  me:walk_toward("player", 30)          -- (stand-in speed: see the top)
  if me:wall_ahead() or me:ledge_ahead() then
    me:stop()                           -- (its own 80 / 120 px checks: it can't go on -> the other way or idle)
    return "idle"
  end
  if me:time_in_state() > 2.2 then      -- (its walk loop: leaves fall at 0.9-1.0 s and 2.1-2.2 s into it)
    return "decide"
  end
end

enemy.states.swing = function(me)       -- state 5: model motion 3 (sound 0x82); then walks on or idles
  me:stop()
  me:wait(1.6)
  return "after_attack"
end

enemy.states.slam = function(me)        -- state 4: model motion 5 (sound 0x12D, debris at 1.85-1.95 s)
  me:stop()
  me:wait(2)
  return "after_attack"
end

enemy.states.after_attack = function(me)
  if math.abs(me:dx("player")) < 300 and math.abs(me:dy("player")) < 150 then
    return "walk"
  end
  return "idle"
end
