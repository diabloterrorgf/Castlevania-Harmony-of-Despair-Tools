-- Example mod "example-mod-enemies": the Mist Bat (DLL_ExBat, a clone of the Bat) runs the Bat's own code; this
-- script runs beside it (think "beside" in the manifest's behaviour.enemies) and only says when each one first
-- thinks, so you can see in hodproxy.log that the enemy and its script are hooked up. Replace it with your own.
local seen = 0

hod.on("think", function(e, dt)
  local v = hod.vars(e)
  if not v.id then
    seen = seen + 1
    v.id = seen
    hod.log("info", string.format("example-mod-enemies: Mist Bat #%d at x=%.0f y=%.0f", v.id, e.x, e.y))
  end
end, {filter = {enemy = "mistbat"}})

hod.log("info", "example-mod-enemies: loaded")
