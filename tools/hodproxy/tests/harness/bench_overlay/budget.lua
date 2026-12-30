-- The Hitbox overlay's cost of a frame (budget.c counts as the script engine does), on the game's own chapters (STAGES: "W H\n",
-- the cells' codes, their rooms: test_hitbox_overlay.py makes them from a game's files) or the made-up stages below: every
-- view of a chapter at the shapes a window or a phone has, the whole stage in view, boxes and enemies as in a full room. No
-- frame may take more than MOST of the 200,000 instructions the engine gives a call.
local MOST = tonumber(getenv("MOST") or 175000)
local SYSTEM = getenv("SYSTEM") or "windows"
local quiet, charge = quiet, charge
local fails = 0
local function check(ok, what) print((ok and "ok   " or "FAIL ") .. what) if not ok then fails = fails + 1 end end
local W, H, codes, rooms = 0, 0, {}, {}   -- (codes, rooms: a string a row)
local cam, boxes, enemies = {0, 0, 1280, 720}, {}, {}
local quads_drawn, live = 0, 0

local function rect(x0, y0, x1, y1)
  local a, b = math.max(0, x0 // 16 | 0), math.max(0, y0 // 16 | 0)
  local c, d = math.min(W - 1, x1 // 16 | 0), math.min(H - 1, y1 // 16 | 0)
  if a > c or b > d then return nil end
  local w, h = c - a + 1, d - b + 1
  if w > 16384 then w = 16384 end
  if w * h > 16384 then h = 16384 // w end
  return a, b, w, h
end
local function runs_of(src, cls, x0, y0, x1, y1)
  local a, b, w, h = rect(x0, y0, x1, y1)
  if not a then return nil end
  charge(8 + w * h // 8 + 4096)
  local r = {}
  for y = b, b + h - 1 do
    local cur, start, code = 0, 0, 0
    for x = a, a + w do
      local v = x < a + w and src[y]:byte(x + 1) or 0
      local k = x < a + w and (cls and cls:byte(v + 1) or v) or 0
      if cur ~= 0 and (k ~= cur or cls and cur >= 128) then
        r[#r + 1], r[#r + 2], r[#r + 3], r[#r + 4] = start, y, x - start, code
        cur = 0
      end
      if k ~= 0 and cur == 0 then cur, start, code = k, x, v end
    end
  end
  if #r > 4096 * 4 then for i = #r, 4096 * 4 + 1, -1 do r[i] = nil end end
  charge(#r // 4 * 4 + #r)
  return r
end
local function mock(f) return function(...) quiet(true) local t = table.pack(f(...)) quiet(false) return table.unpack(t, 1, t.n) end end
local on = {}
local held = {}
hod = {
  data = function(n) if n == "overlay" then return {legend = getenv("LEGEND") ~= "0"} end return {_system = SYSTEM, fill = getenv("FILL"), ai = getenv("AI")} end,
  log = function() end, sprite = function() return 1 end,
  on = function(ev, fn) on[ev] = fn end, last_stop = function() return nil end, clear_stop = function() end,
  sprite_ready = function() return true end,
  key = mock(function(n) charge(8) return held[n] or false end),
  camera = mock(function() charge(8) return cam[1], cam[2], cam[3], cam[4] end),
  stage_size = mock(function() charge(8) return W * 16.0, H * 16.0 end),
  collision_boxes = mock(function()
    charge(8 * (2 + 2 * #boxes) + #boxes * (6 + 1 + 28))
    local t = {}
    for i, b in ipairs(boxes) do
      local c = {} for k, v in pairs(b) do c[k] = v end
      if b.kind == "quad" then charge(12) end
      t[i] = c
    end
    return t
  end),
  cells = mock(function(x0, y0, x1, y1)
    local a, b, w, h = rect(x0, y0, x1, y1)
    if not a then return nil end
    charge(8 + w * h // 8 + (w * h + 24) // 16)
    local t = {}
    for y = b, b + h - 1 do t[#t + 1] = codes[y]:sub(a + 1, a + w) end
    return table.concat(t), a, b, w, h
  end),
  cell_runs = mock(function(x0, y0, x1, y1, cls) return runs_of(codes, cls, x0, y0, x1, y1) end),
  rooms = mock(function(x0, y0, x1, y1) return runs_of(rooms, nil, x0, y0, x1, y1) end),
  cell_mask = mock(function()
    charge(32 + 24)
    local r = {} for i = 1, 16 do r[i] = i % 2 == 0 and 0x0FF0 or 0xF00F end
    return "solid", false, r
  end),
  room_at = mock(function(x, y)
    charge(32)
    local cx, cy = x // 16 | 0, y // 16 | 0
    if cx < 0 or cy < 0 or cx >= W or cy >= H then return nil end
    local function rd(a, b) return rooms[b]:byte(a + 1) end
    local rm = rd(cx, cy)
    if rm == 0 then return nil end
    local a, c, u, d = cx, cx, cy, cy
    while a > 0 and rd(a - 1, cy) == rm do a = a - 1 end
    while c < W - 1 and rd(c + 1, cy) == rm do c = c + 1 end
    while u > 0 and rd(cx, u - 1) == rm do u = u - 1 end
    while d < H - 1 and rd(cx, d + 1) == rm do d = d + 1 end
    charge((c - a + d - u) // 8)
    return rm, a * 16.0, u * 16.0, (c + 1) * 16.0, (d + 1) * 16.0
  end),
  actors = mock(function() charge(32 + #enemies * 8 + 512) local t = {} for i, e in ipairs(enemies) do t[i] = e end return t end),
  get = mock(function(e, f) charge(8) return e[f] end),
  ai_view = nil,
  overlay = {
    ready = function() return true end,
    text_width = mock(function(s) charge(16 + #s) return #s * 6, 12 end),
    quads = mock(function(v, o)
      charge(16 + 2 * #v + #v // 4 * 36 // 16)
      if #v % 4 ~= 0 then error("vertices") end
      if not (o and o.space) then
        quads_drawn = quads_drawn + #v // 4
      end
    end),
    text = mock(function(x, y, s) charge(16 + #s) end),
  },
}
dofile(getenv("OVL"))
local P = {index = 0, is_local = true}
local function frame() on.frame() quads_drawn = 0 return measure(on.after_update, P) end

local function fill(nb, ne)   -- (nb boxes in the view, half of them with an outline only as the player chose; ne enemies)
  boxes, enemies = {}, {}
  local vw, vh = cam[3] - cam[1], cam[4] - cam[2]
  for i = 1, nb do
    local x, y = cam[1] + (i * 397) % vw, cam[2] + (i * 211) % vh
    boxes[i] = {kind = i % 6 == 0 and "circle" or i % 5 == 0 and "quad" or "rect", x0 = x, y0 = y, x1 = x + 40, y1 = y + 60, cx = x + 20, cy = y + 30, r = 20,
                quad = {x, y, x + 40, y, x + 40, y + 60, x, y + 60}, flags = i % 3 == 0 and 2 or 8, owner = i % 2 == 0 and "enemy" or "player", query = false}
  end
  for i = 1, ne do
    enemies[i] = {x = cam[1] + (i * 383) % vw, y = cam[2] + (i * 97) % vh, target_x = cam[1] + 300.0, target_y = cam[2] + 200.0, wall_left = i % 2, wall_right = 1}
  end
end
local CROWDS = {{40, 24}, {300, 64}, {1024, 64}}   -- (boxes, enemies)
if getenv("CROWD") then local a, b = getenv("CROWD"):match("(%d+),(%d+)") CROWDS = {{tonumber(a), tonumber(b)}} end
local VIEWS = {{"1280x720", 1280, 720}, {"1920x1080", 1920, 1080}, {"2400x1080", 2400, 1080}, {"3440x1440", 3440, 1440}, {"fit stage 16:9"}, {"fit stage 32:9"}}
local function look(name)
  for _, v in ipairs(VIEWS) do
    local vw, vh = v[2], v[3]
    if not vw then
      local r = v[1]:find("32:9") and 32 / 9 or 16 / 9
      vw, vh = math.max(W * 16.0, H * 16.0 * r), math.max(H * 16.0, W * 16.0 / r)
    end
    local worst, w_parts, at, maxq = 0, "", "", 0
    for _, crowd in ipairs(CROWDS) do
      local most, parts, where, stops = 0, "", "", 0
      for y = 0, math.max(0, H * 16 - vh), math.max(1, math.max(0, H * 16 - vh) // 3) do
        for x = 0, math.max(0, W * 16 - vw), math.max(1, math.max(0, W * 16 - vw) // 3) do
          cam = {x + 0.0, y + 0.0, x + vw + 0.0, y + vh + 0.0}
          fill(crowd[1], crowd[2])
          on.stage_start()
          for i = 1, tonumber(getenv("FRAMES") or 40) do
            if i > 20 then cam[1], cam[3] = cam[1] + 6, cam[3] + 6 end
            local used, code, al, calls, mem = frame()
            maxq, live = math.max(maxq, quads_drawn), math.max(live, mem)
            if used > most then most, parts, where = used, string.format("code %d memory %d calls %d", code, al, calls), string.format("%d,%d frame %d", x, y, i) end
          end
        end
      end
      if most > worst then worst, w_parts, at = most, parts, where end
      check(most <= MOST, string.format("%s %s, %d boxes, %d enemies: at most %d instructions a frame (%.0f %%; %s; at %s), %d quads", name, v[1], crowd[1], crowd[2], most, most / 2000, parts, where, maxq))
    end
  end
end
-- made-up: a checkerboard of slopes and of every kind of cell (nothing in the game is as full), and one of large plain blocks
local function made(name, w, h, f)
  W, H = w, h
  codes, rooms = {}, {}
  for y = 0, h - 1 do
    local c, r = {}, {}
    for x = 0, w - 1 do c[x + 1], r[x + 1] = string.char(f(x, y)), string.char(1 + (x // 40 + (y // 23) * 7) % 200) end
    codes[y], rooms[y] = table.concat(c), table.concat(r)
  end
  look(name)
end
for n in (getenv("STAGES") or ""):gmatch("[^;]+") do
  W, H, codes, rooms = stage(n)
  look(n:match("([^/\\]+)%.bin$"))
end
if not getenv("NO_MADE") then
  made("plain rooms", 300, 170, function(x, y) return (y % 23 >= 21 or x % 40 == 0) and 3 or 0 end)
  made("every cell another", 300, 170, function(x, y) return ({0x50, 1, 0x92, 3, 0x23, 2, 4, 0x54, 8})[(x * 5 + y * 7) % 9 + 1] end)
  made("a mod's shapes", 300, 170, function(x, y) return (x + y) % 3 == 0 and 0x13 or 0 end)
end
print(string.format("     memory: at most %.1f MB, the mock's with it (the engine stops a mod at 16)", live / 1048576))
check(live < 13 * 1048576, "memory")
print(string.format("%d failed", fails))
