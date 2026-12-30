-- Kung Fugu (DLL_FuFugubara): its own AI, written down (docs/research/ai_copies/DLL_FuFugubara.md). Think 0x88E91880,
-- state +17600: 0 walk 0x88E91998, 1 attack (inline in think, its shot 0x88E91E20), 2 dying 0x88E91B78 (its own).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FuFugubara")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {spd = 0}

enemy.states.start = function(me)
  me.spd = 40 / 60                      -- 40 px/s; 64 px/s on Hard
  if me:hard_mode() then
    me.spd = 64 / 60
  end
  return "walk"
end

enemy.states.walk = function(me)        -- state 0: turns at a wall or a ledge
  me:walk_forward(me.spd * 60)
  if me:wall_ahead() or me:ledge_ahead() then
    me:turn()
  end
  -- after 1 s of walking: a player in its room, in front, |dx| < 128, -32 < dy < 80
  if me:time_in_state() >= 1 then
    if me:has_player() and me:room("player") == me:room() and me:facing_player() and math.abs(me:dx("player")) < 128
        and me:dy("player") > -32 and me:dy("player") < 80 then
      return "attack"
    end
  end
end

enemy.states.attack = function(me)      -- state 1: stops, animation 1, its shot forward from 8 px above its feet, 1 s
  me:stop()
  me:play("shoot")
  me:shoot("fugu shot", {x = 0, y = -8})  -- (its own shot: type 0, id 80)
  me:wait(1)
  return "walk"
end
