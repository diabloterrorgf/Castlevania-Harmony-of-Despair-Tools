-- {{title}}: a starter enemy script (made by hodtools new). It runs beside the Bat's own code (think "beside" in the
-- manifest's behaviour.enemies) and does one visible thing: it logs when each enemy first thinks, so hodproxy.log shows
-- the enemy and the script are hooked up. Replace it with your own behaviour.
-- Events with filter {enemy = "enemy1"} are this mod's enemy (the id in behaviour.enemies).
local seen = 0

hod.on("think", function(e, dt)
  local v = hod.vars(e)   -- a table that lives as long as the object does
  if not v.id then
    seen = seen + 1
    v.id = seen
    hod.log("info", string.format("{{id}}: enemy #%d at x=%.0f y=%.0f", v.id, e.x, e.y))
  end
end, {filter = {enemy = "enemy1"}})

hod.log("info", "{{id}}: loaded")
