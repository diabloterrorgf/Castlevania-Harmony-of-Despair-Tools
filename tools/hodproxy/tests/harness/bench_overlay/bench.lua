-- Mock hod for the hitbox overlay: a busy screen (NB boxes, NR cell runs incl. slopes, no shape cells; legend), timing per frame
local NB, NR = tonumber(getenv("NB") or 100), tonumber(getenv("NR") or 400)
local handlers = {}
local draws, qv = 0, 0
hod = {
  data = function(n) if n == "overlay" then return {legend = true} end return {} end,
  log = function() end, sprite = function() return 1 end, sprite_ready = function() return true end,
  key = function() return false end, camera = function() return 0, 0, 1280, 720 end,
  on = function(ev, fn) handlers[ev] = fn end,
  collision_boxes = function()
    local t = {}
    for i = 1, NB do
      local x, y = (i * 37) % 1200, (i * 53) % 650
      local k = i % 10 == 0 and "circle" or (i % 7 == 0 and "quad" or "rect")
      t[i] = {kind = k, x0 = x, y0 = y, x1 = x + 40, y1 = y + 60, cx = x + 20, cy = y + 30, r = 20,
              quad = {x, y, x + 40, y, x + 40, y + 60, x, y + 60}, flags = (i % 3 == 0) and 2 or 8,
              owner = (i % 2 == 0) and "enemy" or "player"}
    end
    return t
  end,
  cell_runs = function(x0, y0, x1, y1, cls)
    local r = {}
    for i = 0, NR - 1 do
      local code = (i % 9 == 0) and 0x50 or ((i % 13 == 0) and 0x23 or 0x03)
      r[#r + 1], r[#r + 2], r[#r + 3], r[#r + 4] = (i * 3) % 80, (i * 7) % 45, 1 + i % 4, code
    end
    return r
  end,
  cell_mask = function() local rows = {} for i = 1, 16 do rows[i] = (i % 2 == 0) and 0x0FF0 or 0xF00F end return "solid", false, rows end,
  draw_quads = function(o) qv = #o.verts end,
  draw = function() draws = draws + 1 end,
  cells = function() end,
}
dofile(getenv("OVL"))
local p = {index = 0, is_local = true}
local N = 2000
for i = 1, 50 do handlers.frame() handlers.after_update(p) end   -- warm-up
collectgarbage("collect")
local t0 = now_us()
for i = 1, N do handlers.frame() handlers.after_update(p) end
local t1 = now_us()
print(string.format("boxes %d runs %d: %.1f us a frame (Lua, interpreter), %d verts, %d letters a frame", NB, NR, (t1 - t0) / N, qv, draws / (N + 50)))
