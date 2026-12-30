-- The hitbox overlay off Windows: it reads the stage in small pieces, few a frame. Run on a made-up stage beside the overlay
-- as it is on Windows (larger pieces, all of the view's over again every frame), with the engine's own counts of questions to the system
-- (one guarded read = one or two, bh_debugview.h over features.h behaviour_game_cell, counted 2026-12-29):
--   - no frame of the pieces asks more than MOST questions or takes more than 200,000 instructions (the handler's budget);
--   - once the view is complete the picture is the same, quad for quad inside the view: standing, walking, after a jump
--     of the camera, at the stage's edges, zoomed out, and after cells changed (a door);
--   - while walking no frame lacks anything.
-- host.exe pieces.lua (OVL = the overlay's Lua file); the last line says "0 failed".
local CELL_Q, ROOM_Q, GET_Q, MOST = 14, 15, 10, 11500
local SW, SH = 500, 120   -- cells
local fails, asked = 0, 0
local function check(ok, what) print((ok and "ok   " or "FAIL ") .. what) if not ok then fails = fails + 1 end end

local cells, rooms = {}, {}
local CODES = {0x03, 0xFF, 0x01, 0x02, 0x50, 0x54, 0x92, 0x23, 0x31, 0x04, 0x08, 0x13}
for y = 0, SH - 1 do
  for x = 0, SW - 1 do
    local i = y * SW + x
    local c = 0
    if y % 23 >= 21 then c = 3
    elseif y % 23 == 20 and x % 17 < 3 then c = CODES[(x // 17 + y) % #CODES + 1]
    elseif x % 61 == 0 then c = 0xFF
    elseif (x * 7 + y * 13) % 97 == 0 then c = CODES[(x + y) % #CODES + 1] end
    cells[i] = c
    rooms[i] = (y % 23 >= 21 or x % 61 == 0) and 0 or 1 + (x // 61 + (y // 23) * 3) % 200
  end
end
local cam = {0, 0, 1706, 720}
local enemies = {}
BOXES = {}
for i = 1, 40 do
  local x, y = 300 + i * 190, 150 + (i % 7) * 170
  BOXES[i] = {kind = i % 6 == 0 and "circle" or i % 5 == 0 and "quad" or "rect", x0 = x, y0 = y, x1 = x + 40, y1 = y + 60, cx = x + 20, cy = y + 30, r = 20,
              quad = {x, y, x + 41, y + 3, x + 40, y + 60, x - 2, y + 57}, flags = i % 3 == 0 and 2 or i % 4 == 0 and 0x10 or 8, owner = i % 2 == 0 and "enemy" or "player", query = false}
end
for i = 1, 24 do enemies[i] = {x = 90 + i * 320, y = 130 + (i % 5) * 368, target_x = 500, target_y = 300, wall_left = i % 2, wall_right = 0} end
local function rect(x0, y0, x1, y1)
  local a, b = math.max(0, x0 // 16 | 0), math.max(0, y0 // 16 | 0)
  local c, d = math.min(SW - 1, x1 // 16 | 0), math.min(SH - 1, y1 // 16 | 0)
  if a > c or b > d then return nil end
  return a, b, c - a + 1, d - b + 1
end
local function load_overlay(system, file)
  local on, out = {}, {quads = {}, text = {}}
  hod = {
    data = function(n)
      if n == "overlay" then return {legend = true} end
      return {_system = system}
    end,
    log = function() end, sprite = function() return 1 end, sprite_ready = function() return true end,
    key = function() return false end, camera = function() asked = asked + 20 return cam[1], cam[2], cam[3], cam[4] end,
    on = function(ev, fn) on[ev] = fn end, last_stop = function() return nil end, clear_stop = function() end,
    stage_size = function() asked = asked + 8 return SW * 16.0, SH * 16.0 end,
    collision_boxes = function() return BOXES end,
    cells = function(x0, y0, x1, y1)
      local a, b, w, h = rect(x0, y0, x1, y1)
      if not a then return nil end
      asked = asked + w * h * CELL_Q
      local t = {}
      for y = b, b + h - 1 do for x = a, a + w - 1 do t[#t + 1] = string.char(cells[y * SW + x]) end end
      return table.concat(t), a, b, w, h
    end,
    cell_runs = function(x0, y0, x1, y1, cls)
      local a, b, w, h = rect(x0, y0, x1, y1)
      if not a then return nil end
      asked = asked + w * h * CELL_Q
      local r = {}
      for y = b, b + h - 1 do
        local cur, start, code = 0, 0, 0
        for x = a, a + w do
          local v = x < a + w and cells[y * SW + x] or 0
          local k = x < a + w and cls:byte(v + 1) or 0
          if cur ~= 0 and (k ~= cur or cur >= 128) then
            r[#r + 1], r[#r + 2], r[#r + 3], r[#r + 4] = start, y, x - start, code
            cur = 0
          end
          if k ~= 0 and cur == 0 then cur, start, code = k, x, v end
        end
      end
      return r
    end,
    rooms = function(x0, y0, x1, y1)
      local a, b, w, h = rect(x0, y0, x1, y1)
      if not a then return nil end
      asked = asked + w * h * ROOM_Q
      local r = {}
      for y = b, b + h - 1 do
        local cur, start = 0, 0
        for x = a, a + w do
          local v = x < a + w and rooms[y * SW + x] or 0
          if cur ~= 0 and v ~= cur then r[#r + 1], r[#r + 2], r[#r + 3], r[#r + 4] = start, y, x - start, cur cur = 0 end
          if v ~= 0 and cur == 0 then cur, start = v, x end
        end
      end
      return r
    end,
    room_at = function(x, y)
      local cx, cy = x // 16 | 0, y // 16 | 0
      local function rd(a, b) asked = asked + ROOM_Q return rooms[b * SW + a] end
      local rm = rd(cx, cy)
      if rm == 0 then return nil end
      local a, c, u, d = cx, cx, cy, cy
      while a > 0 and rd(a - 1, cy) == rm do a = a - 1 end
      while c < SW - 1 and rd(c + 1, cy) == rm do c = c + 1 end
      while u > 0 and rd(cx, u - 1) == rm do u = u - 1 end
      while d < SH - 1 and rd(cx, d + 1) == rm do d = d + 1 end
      return rm, a * 16.0, u * 16.0, (c + 1) * 16.0, (d + 1) * 16.0
    end,
    actors = function() asked = asked + 8192 + 7 * #enemies local t = {} for i, e in ipairs(enemies) do t[i] = e end return t end,
    get = function(e, f) asked = asked + GET_Q return e[f] end,
    cell_mask = function() return nil end,
    overlay = {ready = function() return true end, text_width = function(s) return #s * 6, 12 end,
               quads = function(v, o) if not (o and o.space) then for i = 1, #v do local q = v[i] out.quads[#out.quads + 1] = {q[1], q[2], q[5]} end end end,
               text = function(x, y, s, o) if not o.space then out.text[#out.text + 1] = s .. "@" .. x .. "," .. y end end},
  }
  dofile(file or getenv("OVL"))
  return {on = on, out = out}
end
local win = load_overlay("windows", getenv("OVL_WINDOWS"))   -- (OVL_WINDOWS: another script to compare with)
local whod = hod
local old = load_overlay(nil, getenv("OVL_WINDOWS"))
local ohod = hod
local phone = load_overlay("android")
local phod = hod
local P = {index = 0, is_local = true}
local function frame(o, h)
  hod, o.out.quads, o.out.text, asked = h, {}, {}, 0
  o.on.frame()
  local n = steps(o.on.after_update, P)
  return asked, n
end
-- What lies inside the view (2 screen pixels in: a border on the view's very edge is cut), sorted. Rectangles as what they cover: in
-- columns of one cell, those of one colour that touch as one (the ways cut the same area at other places)
local function inside(o)
  local s = (cam[3] - cam[1]) / 640
  local vx0, vy0, vx1, vy1 = cam[1] + 2 * s, cam[2] + 2 * s, cam[3] - 2 * s, cam[4] - 2 * s
  local t, q, cols, n = {}, o.out.quads, {}, 0
  local function column(x0, x1, y0, y1, col)
    if x1 <= vx0 or x0 >= vx1 then return end
    local k = string.format("%.2f %.2f %x", math.max(x0, vx0), math.min(x1, vx1), col)
    local c = cols[k]
    if not c then c = {}; cols[k] = c end
    c[#c + 1] = {y0, y1}
  end
  for i = 1, #q, 4 do
    local a, b, c, d = q[i], q[i + 1], q[i + 2], q[i + 3]
    local x0, x1 = math.min(a[1], b[1], c[1], d[1]), math.max(a[1], b[1], c[1], d[1])
    local y0, y1 = math.min(a[2], b[2], c[2], d[2]), math.max(a[2], b[2], c[2], d[2])
    if x1 > vx0 and x0 < vx1 and y1 > vy0 and y0 < vy1 then
      local flat = (a[1] == d[1] and b[1] == c[1] and a[2] == b[2] and c[2] == d[2]) or (a[1] == b[1] and c[1] == d[1] and a[2] == d[2] and b[2] == c[2])
      if flat then
        y0, y1, n = math.max(y0, vy0), math.min(y1, vy1), n + 1
        if x0 % 16 == 0 and x1 % 16 == 0 then for x = x0, x1 - 16, 16 do column(x, x + 16, y0, y1, a[3]) end else column(x0, x1, y0, y1, a[3]) end
      else t[#t + 1] = string.format("q %.2f %.2f %.2f %.2f %.2f %.2f %.2f %.2f %x", a[1], a[2], b[1], b[2], c[1], c[2], d[1], d[2], a[3]) end
    end
  end
  for k, c in pairs(cols) do
    table.sort(c, function(a, b) return a[1] < b[1] or a[1] == b[1] and a[2] < b[2] end)
    local y0, y1
    for i = 1, #c + 1 do
      local r = c[i]
      if r and y1 == r[1] then y1 = r[2]
      else
        if y0 then t[#t + 1] = string.format("r %s %.2f %.2f", k, y0, y1) end
        if r then y0, y1 = r[1], r[2] end
      end
    end
  end
  for _, s in ipairs(o.out.text) do t[#t + 1] = s end
  table.sort(t)
  return t, n
end
local function same(a, b)
  if #a ~= #b then return false end
  for i = 1, #a do if a[i] ~= b[i] then return false end end
  return true
end
local most_q, most_n, win_q, win_n = 0, 0, 0, 0
local function both()
  local q, n = frame(phone, phod)
  most_q, most_n = math.max(most_q, q), math.max(most_n, n)
  q, n = frame(win, whod)
  win_q, win_n = math.max(win_q, q), math.max(win_n, n)
  local a, count = inside(phone)
  return same(a, (inside(win))), count
end
local function settle(what, frames)
  local first, same, n
  for i = 1, frames do
    same, n = both()
    if same and not first then first = i elseif not same then first = nil end
  end
  print(string.format("     most a frame so far: %d questions; instructions: %d in pieces, %d on Windows' way", most_q, most_n, win_n))
  check(first ~= nil and n > 30, string.format("%s: the same picture as on Windows (%d pieces of it) from frame %s of %d on", what, n, tostring(first), frames))
end
phone.on.stage_start() win.on.stage_start()
settle("a stage's start", 120)
-- walking: 6 px a frame to the right, 2 down
local lacking = 0
for i = 1, 400 do
  cam[1], cam[3], cam[2], cam[4] = cam[1] + 6, cam[3] + 6, cam[2] + 2, cam[4] + 2
  if not both() then lacking = lacking + 1 end
end
check(lacking == 0, "walking 2400 px: every frame the same picture (" .. lacking .. " not)")
cam = {5200.5, 900.25, 6906.5, 1620.25}
settle("the camera jumps", 120)
cam = {SW * 16 - 1706, SH * 16 - 720, SW * 16, SH * 16}
settle("the stage's corner", 120)
cam = {-200, -100, 1506, 620}
settle("a view past the stage's edge", 120)
cam = {1000, 300, 1000 + 2560 * .8, 300 + 1440 * .6}
settle("zoomed out", 240)
for y = 25, 40 do cells[y * SW + 100], cells[y * SW + 101] = 3, 3 end
settle("a door closes", 60)
frame(win, whod)
local a = inside(win)
for _ = 1, 60 do frame(old, ohod) end
frame(old, ohod)
check(same(a, (inside(old))), "a start without the system's name: as on Windows")
-- a fresh start at every place of the view in its pieces: the rows beside the view aren't read yet when it is complete
local bad = 0
for i = 0, 15 do
  cam = {2000 + i * 8, 900 + i * 8, 3706 + i * 8, 1620 + i * 8}
  phone.on.stage_start()
  for _ = 1, 70 do if not pcall(frame, phone, phod) then bad = bad + 1 break end end
end
check(bad == 0, "a fresh start at 16 places: no error (" .. bad .. " with one)")
cam = {500, 200, 4900, 2100}
settle("zoomed far out", 700)
-- a crowd in one large room
for y = 0, SH - 1 do for x = 0, SW - 1 do if x > 150 and x < 350 and y > 40 and y < 84 then rooms[y * SW + x] = 77 end end end
cam = {3000, 700, 4706, 1420}
for i = 1, 64 do enemies[i] = {x = 3020 + i * 25, y = 720 + (i * 37) % 600, target_x = 3500, target_y = 900, wall_left = 1, wall_right = 1} end
phone.on.stage_start() win.on.stage_start()
local few_q = most_q
most_q = 0
settle("64 enemies in one large room", 150)
print(string.format("     questions a frame with 64 enemies: at most %d", most_q))
most_q = few_q
check(most_q <= MOST, string.format("questions a frame: at most %d in pieces (%d on Windows' way: no cost there)", most_q, win_q))
check(most_n < math.max(160000, win_n), string.format("instructions a frame: at most %d in pieces, %d on Windows' way (the engine stops at 200000)", most_n, win_n))
-- the engine stopped the handler all the same: smaller pieces
enemies = {}
for _ = 1, 16 do frame(phone, phod) end
local stops = 1
phod.last_stop = function() return stops > 0 and {why = "time"} or nil end
phod.clear_stop = function() stops = 0 end
cam = {3000, 1000, 4706, 1720}
frame(phone, phod)
local top = 0
for i = 1, 40 do local q = frame(phone, phod) if q < 8192 then top = math.max(top, q) end end
check(top < 3500, "after a time stop: half the pieces a frame (" .. top .. " questions)")
print(fails .. " failed")
