-- A place that heals
-- Who stands in it gets 5 HP and 5 MP back every second.
-- Change the place: left, top, right, bottom in pixels, as the Level Editor shows them.
local LEFT, TOP, RIGHT, BOTTOM = 600, 300, 700, 500

hod.every(1, function()
  for _, p in ipairs(hod.players()) do
    local x, y = p.feet_x, p.feet_y
    -- each player's own machine heals its own player
    if p.is_local and p.alive and x and y and x > LEFT and x < RIGHT and y > TOP and y < BOTTOM then
      if p.hp < p.hp_max then hod.heal(p, 5) end
      if p.mp < p.mp_max then hod.restore_mp(p, 5) end
    end
  end
end)
