-- Fish Head (DLL_PSfishh): its own AI, written down (docs/research/ai_copies/DLL_PSfishh.md). Think 0x88691A30,
-- state +17600: 1 idle (in the think), 2 attack 0x88691C78 (driven by its animation), 3 dying 0x88692080.
-- It never moves and never falls (its setup turns gravity off); its death is always its own.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_PSfishh")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {t = 0}

enemy.states.start = function(me)
  me:gravity(false)
  me:stop()
  return "idle"
end

enemy.states.idle = function(me)        -- state 1: a hit, or a player in its room within 128 x 80 px
  me:stop()
  if me:was_hit() or me:room("player") == me:room() and math.abs(me:dx("player")) < 128
      and math.abs(me:dy("player")) < 80 then
    if me:hard_mode() then
      me.t = me:random(1, 1.5)          -- (its pause on Hard)
    else
      me.t = me:random(1.5, 2.5)
    end
    if not me:facing_player() then
      me:play("turn")                   -- its turning animation; at its end it turns around
      return "turning"
    end
    return "hold"
  end
end

enemy.states.turning = function(me)
  if me:animation_done() then
    me:turn()
    me:play("mouth_closed")
    return "hold"
  end
end

enemy.states.hold = function(me)        -- sub 0: holds its pause, then opens its mouth
  if me:time_in_state() >= me.t then
    me:play("mouth_open")
    return "opening"
  end
end

enemy.states.opening = function(me)     -- sub 1: at the mouth animation's end it spits
  if me:animation_done() then
    me:play("spit")
    -- its own spit (shot type 11, id 1, from 24 px in front and 2 px below, 1.2 x its attack power):
    me:shoot("fish head spit", {x = 24, y = 2})  -- (24 px ahead, 2 px down: 0x88691E68)
    return "closing"
  end
end

enemy.states.closing = function(me)     -- sub 2: mouth closed, back to watching
  if me:animation_done() then
    me:play("mouth_closed")
    return "idle"
  end
end
