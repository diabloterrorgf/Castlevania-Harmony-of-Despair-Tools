-- The boss calls for help
-- While the fight in a boss room runs, an enemy comes every 15 seconds. It ends when the boss is beaten.
-- The level needs a boss room (Level settings, Boss rooms). Change the enemy and the place (pixels, inside the room).
--@spawn armc02
local X, Y = 800, 300
local timers = {}                                      -- one for each boss room

hod.on("boss_room", function(room, state)
  if timers[room] then hod.cancel(timers[room]) end
  timers[room] = nil
  if state == "fight" and hod.is_host() then           -- online, only the host makes enemies
    timers[room] = hod.every(15, function()
      hod.spawn_enemy("armc02", X, Y)
    end)
  end
end)
