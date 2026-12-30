-- Reinforcements
-- Every 20 seconds one more enemy comes at a place of the level, while fewer than five came.
-- Change the enemy's name and the place (pixels; the Level Editor shows them).
--@spawn zombi
local X, Y = 800, 400
local came = 0

hod.on("stage_start", function()
  came = 0
end)

hod.every(20, function()
  if hod.is_host() and came < 5 and hod.spawn_enemy("zombi", X, Y) then
    came = came + 1
  end
end)
