-- Example: read this machine's camera.
-- hod.camera() -> x0, y0, x1, y1: the view in stage pixels (y down, like p.x and p.y), or nil without a camera.
-- Each machine has its own camera, so use it only for what this machine owns (a summon's hit box belongs to its
-- owner's machine). Not game-checked yet (spec check D7-3): compare the box with p.x / p.y at the screen's edges.

-- on_screen(x, y [, margin]): is a stage point in this machine's view? (a helper to copy)
local function on_screen(x, y, margin)
  local x0, y0, x1, y1 = hod.camera()
  if not x0 then return false end
  margin = margin or 0
  return x >= x0 - margin and x <= x1 + margin and y >= y0 - margin and y <= y1 + margin
end

local ticks = 0
hod.on("tick", function(p, dt)
  if p ~= nil then return end          -- the global tick: p == nil
  ticks = ticks + 1
  if ticks % 120 ~= 0 then return end  -- about every 2 s
  local x0, y0, x1, y1 = hod.camera()
  if x0 then
    hod.log("info", "camera view", on_screen(x0 + 1, y0 + 1) and "ok", x0, y0, x1, y1, "width", x1 - x0, "height", y1 - y0)
  end
end)

-- Use it, for example, to size an area to the screen: hod.strike{...} with hw = (x1 - x0) / 2, hh = (y1 - y0) / 2
-- centred on the view, instead of a fixed 320 x 180 box (see the spec's call rules for hod.strike).
