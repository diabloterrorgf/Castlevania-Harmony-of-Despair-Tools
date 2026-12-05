-- Example: the debug tools for mod makers (Behaviour API follow-up B). Needs a HoD proxy and tools newer than
-- 0.7.3-SUPERALPHA. Turn the mod's Debug option on in the Mod Loader: the hod.debug calls below do nothing without it
-- (they return false), so a mod can ship with them left in. Open the Mod Loader's "Mod log..." to see the log live.
--
-- What it shows:
--   hod.debug.box / text / line / point: drawn over the game this frame (call them every frame), in stage pixels or,
--     with {space = "screen"}, in a 1280x720 view of this machine's camera;
--   hod.debug.watch(name, value): a value in a small table at the screen's top-left (one row per name);
--   hod.log levels and the log's tick / player columns: "[info] 12.345 t=901 p1 after_update main:30: ...".

local ticks = 0

hod.on("after_update", function(p, dt)
  if not p.is_local then return end            -- (draw only for this machine's own player)
  ticks = ticks + 1

  if not (p.box_left and p.hp and p.hp_max and p.x and p.y and p.facing) then return end   -- (a field the game
  -- can't give now reads nil)
  -- the player's body box, with its centre point and a line to where it faces
  hod.debug.box({x0 = p.box_left, y0 = p.box_top, x1 = p.box_right, y1 = p.box_bottom}, 0x30FF60, {fill = 40})
  hod.debug.point(p.x, p.y, 0xFFE040, {size = 4})
  hod.debug.line(p.x, p.y, p.x + 40 * p.facing, p.y, 0xFF8000, {width = 2})
  hod.debug.text(p.box_left, p.box_top - 10, string.format("HP %d/%d", math.floor(p.hp), math.floor(p.hp_max)), {color = 0xFFFFFF})

  -- a fixed note on the screen, whatever the camera does
  hod.debug.text(8, 700, "DEBUG TOOLS EXAMPLE", {space = "screen", color = 0x80FFFFFF})

  -- live values: one row each, updated every frame
  hod.debug.watch("x", math.floor(p.x))
  hod.debug.watch("y", math.floor(p.y))
  hod.debug.watch("held", string.format("0x%X", p.held or 0))
  hod.debug.watch("ticks", ticks)

  -- the log: debug lines only in debug mode; every line says the tick and the player (t=..., p1)
  if ticks % 300 == 0 then
    hod.log("debug", "still running", ticks)
    hod.log("info", "position", p.x, p.y)
  end
end)

-- hod.debug.assert(cond, msg) in debug mode fails the mod closed right where a wrong state shows up (off debug mode:
-- nothing); hod.debug.on() says whether the mod's Debug option is on
hod.on("stage_start", function()
  ticks = 0
  hod.debug.assert(ticks == 0, "ticks start at 0")
  hod.log("info", "debug mode is", hod.debug.on() and "on" or "off")
end)
