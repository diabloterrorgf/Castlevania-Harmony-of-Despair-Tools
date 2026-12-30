-- Ambush
-- When a player walks into a place, enemies come at three points. It happens once.
-- Change the enemy, the place (left, top, right, bottom) and the points: all in pixels, as the Level Editor shows them.
--@spawn zombi
local LEFT, TOP, RIGHT, BOTTOM = 600, 300, 900, 500
local POINTS = { {620, 400}, {750, 400}, {880, 400} }
local sprung = false

hod.every(0.2, function()
  if sprung or not hod.is_host() then return end      -- online, only the host makes enemies
  for _, p in ipairs(hod.players()) do
    local x, y = p.feet_x, p.feet_y
    if p.alive and x and y and x > LEFT and x < RIGHT and y > TOP and y < BOTTOM then
      sprung = true
      for _, at in ipairs(POINTS) do
        hod.spawn_enemy("zombi", at[1], at[2])
      end
      return
    end
  end
end)
