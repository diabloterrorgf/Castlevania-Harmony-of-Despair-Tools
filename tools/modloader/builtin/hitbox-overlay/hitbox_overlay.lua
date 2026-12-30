-- Hitbox overlay: draws the game's attack hitboxes, hurtboxes and collision cells over the world in different colours,
-- with a legend; keyboard keys (and optionally holding the left stick click) turn each layer and the whole overlay on and off.
-- Design: docs/research/HITBOX_OVERLAY_DESIGN.md. Everything here is read from the game as it runs, through the HoD
-- proxy's debug view (hod.collision_boxes, hod.cells, hod.cell_mask, hod.key); nothing is re-derived.
-- Data: "overlay" (overlay.json: the colour sets, your own colours, opacity, legend), "options" (the player's choices
-- in the Mod Loader: the keys, shown at start and the pad hold, the colour set, the box line width and fill). Art: the debug-font-art recipe's sprite (frame 0 a white block,
-- frames 32-126 a 5x7 font, 128-222 the same font in bold), tinted per vertex, and its second sprite (p_dbg01.opd: a
-- bold outlined font, frames 32-126) for the legend's text.
-- Needs a HoD proxy with the debug view (2026-12-03). An older proxy has none of these calls: the script then only
-- logs once and draws nothing.

local CFG = hod.data("overlay") or {}
local OPT = hod.data("options") or {}
local ok_api = type(hod.collision_boxes) == "function" and type(hod.cells) == "function" and
               type(hod.key) == "function" and type(hod.cell_mask) == "function"
if not ok_api then hod.log("warn", "Hitbox overlay: this HoD proxy has no debug view (hod.collision_boxes): nothing is drawn") end

local ART = hod.sprite("data/opd/skill/dbg/p_dbg00.opd")
-- Off Windows (the Mod Loader says so: _system among the options) every number the engine reads from the game costs a question to
-- the system, 14 or more a map cell: the whole view twice a frame took 25 to 60 ms on a phone, and the engine stops a handler at
-- 20. There the stage is read in smaller pieces and fewer a frame ("pieces", below).
local PIECES = OPT._system ~= nil and OPT._system ~= "windows"

-- ---------------------------------------------------------------------------------------------------- settings
local function key_opt(id, default)
  local v = OPT[id]
  if v == nil then v = default end
  if v == "off" or v == "" then return nil end
  return v
end
local KEYS = {all = key_opt("key_all", "F8"), hit = key_opt("key_hit", "F5"), hurt = key_opt("key_hurt", "F9"),
              cells = key_opt("key_cells", "F1"), ai = key_opt("key_ai", "END")}
local START = OPT.start or "shown"          -- shown | hidden | shown_pad | hidden_pad (the pad: hold the left stick click 1 s)
local PAD = START == "shown_pad" or START == "hidden_pad"
local shown = START ~= "hidden" and START ~= "hidden_pad"
local layer = {hit = true, hurt = true, cells = true, ai = OPT.ai ~= "off"}
-- (the AI layer needs the proxy's room reads, 2026-12-08; an older proxy: the layer draws nothing)
local ok_rooms = type(hod.rooms) == "function" and type(hod.room_at) == "function" and type(hod.actors) == "function"
local ok_view = type(rawget(hod, "ai_view")) == "function"   -- (boss copies' areas: a proxy with hod.ai_view)
local ok_feed = type(rawget(hod, "debug_feed")) == "function"   -- (Game-sense's nav map: a proxy with hod.debug_feed)

-- Colours: the chosen set of overlay.json's "schemes" (option colors), then overlay.json's "colors" on top of it (a
-- colour named there wins: for your own colours, edit that file)
local SCHEMES = CFG.schemes or {}
local SCHEME = SCHEMES[OPT.colors or "standard"] or SCHEMES.standard or {}
local COL = CFG.colors or {}
local function rgb(name, default)
  local v = COL[name] or SCHEME[name] or default
  if type(v) == "string" then v = tonumber(v, 16) end
  return (v or 0xFFFFFF) & 0xFFFFFF
end
local function alpha(v, d) return math.floor(math.max(0, math.min(255, tonumber(v) or d))) end
local FILL_A = alpha(CFG.fill_alpha, 0x48)   -- (the cells' fill)
local LINE_A = alpha(CFG.line_alpha, 0xE0)
-- Boxes: option fill = outline_fill (an outline and a see-through fill), outline (no fill), light (a faint fill), solid
-- (a strong fill, no outline); option line = the outline's width in screen pixels (at a 1280-wide view)
local FILL_MODE = OPT.fill or "outline_fill"
local BOX_FILL_A = FILL_MODE == "outline" and 0 or FILL_MODE == "light" and 0x20 or FILL_MODE == "solid" and 0xA0 or FILL_A
local BOX_LINE = FILL_MODE ~= "solid"
local LINE_PX = tonumber(OPT.line) or tonumber(CFG.line_px) or 2
local LEGEND = CFG.legend ~= false
local C = {
  attack_player = rgb("attack_player", 0xFF8000), attack_enemy = rgb("attack_enemy", 0xFF2020),
  hurt = rgb("hurt", 0x30FF60), guard = rgb("guard", 0xFFE040), body = rgb("body", 0xC0C0C0),
  solid = rgb("solid", 0x3070FF), oneway = rgb("oneway", 0x40E0FF), ceiling = rgb("ceiling", 0xA060FF),
  half = rgb("half", 0x80A8FF), slope = rgb("slope", 0x20C0A0), hazard = rgb("hazard", 0xFF30C0),
  water = rgb("water", 0x2040C0), shape = rgb("shape", 0xFFFFFF),
  room = rgb("room", 0xFFFFFF), enemy_room = rgb("enemy_room", 0xFFA040), ai_target = rgb("ai_target", 0xFF4080),
  ai_wall = rgb("ai_wall", 0xFFFF40), ai_area = rgb("ai_area", 0x40FF40), ai_shape = rgb("ai_shape", 0xFF60FF),
  ai_probe = rgb("ai_probe", 0xA0FF00), ai_sight = rgb("ai_sight", 0xE0E0FF), ai_feed = rgb("ai_feed", 0xC0C0FF),
}

-- ---------------------------------------------------------------------------------------------- cell classes
-- Each code 0-255 gets a class: a list of pieces {colour name, top row, bottom row (exclusive), fill only}. Codes with
-- the same pieces share a class (1-127, merged into row runs by the proxy); slopes and collision_shapes cells are
-- drawn per cell (classes 128+). From the game's cell reads (COLLISION_SHAPES.md, the probes): 0x01 floor, 0x02
-- ceiling and walls, 0x04 hazard (not on a slope, not with 0x08, piece 0 or 1), 0x08 water, 0x20 / 0x30 the top /
-- bottom half, 0xC0 the slope's gradient, 0xFF a full block, 0x11-0x16 the collision_shapes codes.
local SLOPE, SHAPE = 129, 130
local CLASS = {}      -- class number -> pieces
local CODE_CLASS = {} -- code -> class number
local function pieces_of(c)
  if c == 0 then return nil end
  if c == 0xFF then return {{"solid", 0, 16}} end
  if c >= 0x11 and c <= 0x16 then return SHAPE end
  if c & 0xC0 ~= 0 then return SLOPE end
  local low, piece, haz, wat = c & 3, c & 0x30, c & 4 ~= 0, c & 8 ~= 0
  local out = {}
  if piece == 0x20 or piece == 0x30 then
    if haz then   -- (0x24 / 0x34 act as full cells: ledges like 0x01, or solid)
      out[#out + 1] = low == 3 and {"solid", 0, 16} or {"oneway", 0, 3}
    else
      local top = piece == 0x20 and 0 or 8
      if low == 1 then out[#out + 1] = {"oneway", top, top + 3}
      else out[#out + 1] = {"half", top, top + 8} end
    end
    if wat then out[#out + 1] = {"water", 0, 16, true} end
    return out
  end
  if haz and not wat then
    out[#out + 1] = {"hazard", 0, 16}
    return out
  end
  if low == 3 then out[#out + 1] = {"solid", 0, 16}
  elseif low == 1 then out[#out + 1] = {"oneway", 0, 3}
  elseif low == 2 then out[#out + 1] = {"ceiling", 0, 16} end
  if wat and low ~= 3 then out[#out + 1] = {"water", 0, 16, true} end
  return #out > 0 and out or nil
end
do
  local sig = {}
  for c = 0, 255 do
    local p = pieces_of(c)
    local k = 0
    if p == SLOPE or p == SHAPE then
      k = p
    elseif p then
      local s = {}
      for i, q in ipairs(p) do s[i] = q[1] .. ":" .. q[2] .. ":" .. q[3] end
      s = table.concat(s, ",")
      k = sig[s]
      if not k then
        k = #CLASS + 1
        CLASS[k], sig[s] = p, k
      end
    end
    CODE_CLASS[c] = k
  end
end

-- ---------------------------------------------------------------------------------------------- quads
-- A call of a handler has 200,000 instructions (memory counts: one for 16 bytes), and the engine turns a mod off that needs
-- more. Making a quad costs about 60, handing one over that is made already about 11: so what stands still (the cells) is made
-- once and kept, what moves is made in tables used again, and each part of a frame has its share. `spent`: about what this frame took
-- so far; what is made for later frames gets the rest (bench_overlay/budget.lua measures all of it).
local MAX_QUADS = 500   -- (hod.draw_quads: 2048 vertices a frame; a few left for safety)
-- The proxy's own overlay layer (hod.overlay, 2026-12-12: drawn in back buffer pixels at present time, sharp at every
-- zoom, the player's fonts and sizes from the Mod Loader's Settings, Overlay text): used whenever the proxy has it and
-- draws it (hod.overlay.ready()), with more quads; else the sprite route below (hod.draw_quads and the art's fonts)
local OVL = type(rawget(hod, "overlay")) == "table" and hod.overlay or nil
local OVL_QUADS, OVL_AI_QUADS = 1200, 340
local FRAME_MOST, WORK_MOST = 135000, 32000   -- (instructions: a frame's aim; at most for making what later frames show)
local NEW_MOST = 640   -- (vertices)
local use_ovl = false   -- (this frame's route)
local spent = 0
local BUFS = {{v = {}, pool = {}, len = 0}, {v = {}, pool = {}, len = 0}, {v = {}, pool = {}, len = 0}}   -- (boxes, AI, the cells at the view's edge)
local buf, V, nv, vlen, limit = BUFS[1], BUFS[1].v, 0, 0, MAX_QUADS * 4   -- the open list, how many vertices are in it, how long its table is
local vleft = 0         -- (the sprite route: the vertices left of the frame's)
local function open(i, most)
  buf = BUFS[i]
  V, nv, vlen, limit = buf.v, 0, buf.len, math.min(most, vleft, #buf.pool + NEW_MOST)   -- (new vertex tables cost most: a list grows over a few frames)
end
local function send(v)
  vleft = vleft - #v
  if use_ovl then OVL.quads(v) else hod.draw_quads{source = {ART, 0}, verts = v, list = 6, depth = 1e6} end
end
local function close()
  for i = nv + 1, vlen do V[i] = nil end
  buf.len, vlen = nv, nv
  if nv > 0 then send(V) end
end
local function longer(n)   -- (the open list's table gets n vertices: corners top-left, top-right, bottom-right, bottom-left)
  local pool = buf.pool
  for i = vlen + 1, n do
    local t = pool[i]
    if not t then
      local k = (i - 1) & 3
      t = {0, 0, (k == 1 or k == 2) and 1 or 0, k >= 2 and 1 or 0, 0}
      pool[i] = t
    end
    V[i] = t
    vlen = i
  end
end
local function quad(ax, ay, bx, by, cx, cy, dx, dy, col)   -- (top-left, top-right, bottom-right, bottom-left)
  local n = nv
  if n >= limit then return false end
  if n + 4 > vlen then longer(n + 4) end
  local a, b, c, d = V[n + 1], V[n + 2], V[n + 3], V[n + 4]
  a[1], a[2], a[5] = ax, ay, col
  b[1], b[2], b[5] = bx, by, col
  c[1], c[2], c[5] = cx, cy, col
  d[1], d[2], d[5] = dx, dy, col
  nv = n + 4
  return true
end
local function rect(x0, y0, x1, y1, col) return quad(x0, y0, x1, y0, x1, y1, x0, y1, col) end
local function line(ax, ay, bx, by, w, col)
  if ay == by then return quad(ax, ay - w * .5, bx, ay - w * .5, bx, ay + w * .5, ax, ay + w * .5, col) end
  if ax == bx then return quad(ax - w * .5, ay, ax + w * .5, ay, ax + w * .5, by, ax - w * .5, by, col) end
  local dx, dy = bx - ax, by - ay
  local len = (dx * dx + dy * dy) ^ .5
  local nx, ny = -dy / len * w * .5, dx / len * w * .5
  return quad(ax + nx, ay + ny, bx + nx, by + ny, bx - nx, by - ny, ax - nx, ay - ny, col)
end
local function outline(x0, y0, x1, y1, w, col)   -- (a rectangle's four edges, lines of width w along its sides)
  local n = nv
  if n + 12 >= limit then return false end
  if n + 16 > vlen then longer(n + 16) end
  local v, h, t = V, w * .5, nil
  local xa, xb, xc, xd, ya, yb, yc, yd = x0 - h, x0 + h, x1 - h, x1 + h, y0 - h, y0 + h, y1 - h, y1 + h
  t = v[n + 1] t[1], t[2], t[5] = x0, ya, col
  t = v[n + 2] t[1], t[2], t[5] = x1, ya, col
  t = v[n + 3] t[1], t[2], t[5] = x1, yb, col
  t = v[n + 4] t[1], t[2], t[5] = x0, yb, col
  t = v[n + 5] t[1], t[2], t[5] = xc, y0, col
  t = v[n + 6] t[1], t[2], t[5] = xd, y0, col
  t = v[n + 7] t[1], t[2], t[5] = xd, y1, col
  t = v[n + 8] t[1], t[2], t[5] = xc, y1, col
  t = v[n + 9] t[1], t[2], t[5] = x0, yc, col
  t = v[n + 10] t[1], t[2], t[5] = x1, yc, col
  t = v[n + 11] t[1], t[2], t[5] = x1, yd, col
  t = v[n + 12] t[1], t[2], t[5] = x0, yd, col
  t = v[n + 13] t[1], t[2], t[5] = xa, y0, col
  t = v[n + 14] t[1], t[2], t[5] = xb, y0, col
  t = v[n + 15] t[1], t[2], t[5] = xb, y1, col
  t = v[n + 16] t[1], t[2], t[5] = xa, y1, col
  nv = n + 16
  return true
end
local function argb(a, rgbv) return (a << 24) | rgbv end

-- ---------------------------------------------------------------------------------------------- boxes
local function role(b)
  local f = b.flags
  if b.query or f & 2 ~= 0 then return b.owner == "enemy" and "attack_enemy" or "attack_player", "hit" end
  if f & 0x10 ~= 0 then return "guard", "hurt" end
  if f & 8 ~= 0 then return "hurt", "hurt" end
  return "body", "hurt"
end
local CIRCLE = 12
local RING = {}          -- (the circle's corners, round once: cos, sin)
for i = 0, CIRCLE do RING[i * 2 + 1], RING[i * 2 + 2] = math.cos(i * 2 * math.pi / CIRCLE), math.sin(i * 2 * math.pi / CIRCLE) end
local VIEW = {0, 0, 0, 0}   -- this frame's view with a margin (a box larger than the view is cut to it)
local function draw_box(b, name, w)
  local fill, edge = BOX_FILL_A > 0 and argb(BOX_FILL_A, C[name]), BOX_LINE and argb(LINE_A, C[name])
  local kind, x0, y0, x1, y1 = b.kind, b.x0, b.y0, b.x1, b.y1
  if x1 - x0 > VIEW[3] - VIEW[1] or y1 - y0 > VIEW[4] - VIEW[2] then   -- (a stage-wide shape: drawn as its bounds cut to the view, whatever its kind)
    kind, x0, y0, x1, y1 = "rect", math.max(x0, VIEW[1]), math.max(y0, VIEW[2]), math.min(x1, VIEW[3]), math.min(y1, VIEW[4])
  end
  if kind == "circle" then
    local cx, cy, r = b.cx, b.cy, b.r
    if fill then   -- (fans over two of the ring's sides)
      for i = 1, CIRCLE * 2 - 3, 4 do
        quad(cx, cy, cx + RING[i] * r, cy + RING[i + 1] * r, cx + RING[i + 2] * r, cy + RING[i + 3] * r, cx + RING[i + 4] * r, cy + RING[i + 5] * r, fill)
      end
    end
    if edge then   -- (between two rings)
      local ri, ro = r - w * .5, r + w * .5
      local ax, ay, bx, by = cx + ro, cy, cx + ri, cy
      for i = 3, CIRCLE * 2 + 1, 2 do
        local c, s = RING[i], RING[i + 1]
        local dx, dy, ex, ey = cx + c * ro, cy + s * ro, cx + c * ri, cy + s * ri
        if not quad(ax, ay, dx, dy, ex, ey, bx, by, edge) then return end
        ax, ay, bx, by = dx, dy, ex, ey
      end
    end
  elseif kind == "quad" then
    local q = b.quad
    if fill then quad(q[1], q[2], q[3], q[4], q[5], q[6], q[7], q[8], fill) end
    for i = 0, edge and 3 or -1 do
      local j = (i + 1) % 4
      line(q[i * 2 + 1], q[i * 2 + 2], q[j * 2 + 1], q[j * 2 + 2], w, edge)
    end
  else
    if fill then rect(x0, y0, x1, y1, fill) end
    if edge then outline(x0, y0, x1, y1, w, edge) end
  end
end
local HURT, HURT_NAME = {}, {}
local function draw_boxes(vx0, vy0, vx1, vy1, w, ai)
  local boxes, n = hod.collision_boxes(), 0
  spent = spent + #boxes * 85
  -- (the more there are, the more only listing them costs: fewer are drawn then)
  if use_ovl then limit = math.min(limit, math.max(100, (FRAME_MOST - spent - 25000 - ai) // 65 | 0) * 4) end
  for i = 1, #boxes do   -- (hitboxes first: the hurtboxes draw over their fill and stay readable)
    local b = boxes[i]
    if b.x1 >= vx0 and b.x0 <= vx1 and b.y1 >= vy0 and b.y0 <= vy1 then
      local name, l = role(b)
      if layer[l] then
        if l == "hurt" then n = n + 1; HURT[n], HURT_NAME[n] = b, name
        elseif nv < limit then draw_box(b, name, w) end
      end
    end
  end
  for i = 1, n do
    if nv >= limit then break end
    draw_box(HURT[i], HURT_NAME[i], w)
  end
  for i = 1, n do HURT[i] = nil end
  spent = spent + nv * 16
end

-- ---------------------------------------------------------------------------------------------- pieces
-- The stage's cells and rooms, read CH x CH cells at a time, a few pieces a frame, and kept: first what the view lacks, then the
-- rooms around it (an enemy up to 512 px outside shows its room too), then, with nothing missing, the view's pieces over
-- again in turn (doors and mods change cells). A piece's quads are made once, when its cells are read or changed, and each
-- frame hands the view's pieces over: the picture is complete a moment after a stage's start; walking, it stays so.
-- Off Windows a read is dear (a question to the system for every number: at the top): smaller pieces and few of them.
local CH = PIECES and 8 or 16
local PER_FRAME, AGAIN = PIECES and 5 or 8, PIECES and 3 or 64   -- (pieces a frame while some are missing / over again)
local CALM, FEW = 20, 2              -- (off Windows, a stage's first frames, when a phone is slowest: that many pieces, no enemies yet)
local ENEMIES_EVERY = PIECES and 15 or 1   -- (frames between two looks at the game's object table: 8k questions a look)
local ROOMS_KEPT = PIECES and 1250 or 320  -- (pieces of rooms kept at most: the mod's memory)
local QUADS_KEPT = PIECES and 6500 or 9000              -- (cells' quads kept at most, about 600 bytes each)
local MAX_ROOM_CELLS = 7000          -- (a view of more cells shows no room borders)
local pace = 1                       -- (halved when the engine stopped a handler all the same: a slower machine)
local map_w, map_h = 0, 0            -- the stage in cells
local cpiece, cquads, nkept = {}, {}, 0     -- cells: piece key -> its codes; -> its quads' vertices (none: no key); how many quads
local shaped = {}                           -- piece key -> the frame its mod shapes were last looked at
local jobs, job1, jobn = {}, 1, 0           -- the pieces read whose quads aren't made yet, in turn: jobs[job1..jobn]
local rknown, rgrid, nrooms = {}, {}, 0     -- rooms: piece key -> true; cell row -> {column -> room}; how many pieces
local rlines = {}                           -- piece key -> its room borders {x0, y0, x1, y1, ...} in stage pixels
local whole_c, whole_r, whole_m = {}, {}, {}  -- (read_missing: the view's cells, its rooms, the rooms around it)
local turn, rturn, tick, enemies_kept = 0, 0, 0, nil
local function key_of(kx, ky) return ky << 16 | kx end
local purged   -- (the view the cells were last thinned out for)
local function forget_cells() cpiece, cquads, shaped, nkept, jobs, job1, jobn, whole_c, purged = {}, {}, {}, 0, {}, 1, 0, {}, nil end
-- Too many quads kept: the pieces outside the view go. -> whether there is room for more (a view of more than fit stays part empty)
local function thin_out(ka, la, kb, lb)
  local at = key_of(ka, la) << 32 | key_of(kb, lb)
  if purged ~= at then
    purged = at
    for key in pairs(cpiece) do
      local kx, ky = key & 0xFFFF, key >> 16
      if kx < ka or kx > kb or ky < la or ky > lb then
        cpiece[key] = nil
      end
      spent = spent + 12
    end
    for key, v in pairs(cquads) do
      if not cpiece[key] then nkept, cquads[key] = nkept - #v // 4, nil end
      spent = spent + 10
    end
    whole_c = {}
  end
  return nkept <= QUADS_KEPT
end
local function forget_rooms() rknown, rgrid, nrooms, rlines, whole_r, whole_m = {}, {}, 0, {}, {}, {} end
local function forget_stage()
  forget_cells() forget_rooms()
  turn, rturn, tick, enemies_kept = 0, 0, 0, nil
end
local function read_cells(kx, ky)
  local x, y = kx * CH, ky * CH
  local codes, cx0, cy0, w, h = hod.cells(x * 16, y * 16, (x + CH) * 16 - 1, (y + CH) * 16 - 1)
  if not codes then return false end
  local key = key_of(kx, ky)
  if cpiece[key] == codes and not (shaped[key] and tick - shaped[key] > 120 and job1 > jobn) then return true end   -- (a mod's shape may change under the same code: made again now and then, one at a time)
  cpiece[key], shaped[key] = codes, nil
  jobn = jobn + 1
  jobs[jobn] = {key = key, codes = codes, x = cx0 * 16, y = cy0 * 16, w = w, h = h, row = 0, v = {}, above = {}}
  return true
end

-- The quads of a piece's cells: a row at a time, neighbours of one class as one, and full blocks under each other as one
local function put(v, ax, ay, bx, by, cx, cy, dx, dy, col)   -- -> the two lower corners
  local n = #v
  local c, d = {cx, cy, 1, 1, col}, {dx, dy, 0, 1, col}
  v[n + 1], v[n + 2], v[n + 3], v[n + 4] = {ax, ay, 0, 0, col}, {bx, by, 1, 0, col}, c, d
  return c, d
end
local function put_rect(v, x0, y0, x1, y1, col) return put(v, x0, y0, x1, y0, x1, y1, x0, y1, col) end
local THICK_A = FILL_A + 0x20 <= 255 and FILL_A + 0x20 or 255
local SHAPE_COL = {solid = "shape", platform = "oneway", hazard = "hazard", ["hazard-platform"] = "hazard"}
local function slope_cell(v, x, y, c)
  -- height in the cell: ((c >> 4) & 3) * 4 + (x' >> ((c >> 6) - 1)), x' = 15 - x when c & 0x04 (the probes' formula)
  local shift, off = (c >> 6) - 1, ((c >> 4) & 3) * 4
  local function h(px) if c & 4 ~= 0 then px = 15 - px end return off + (px >> shift) end
  local h0, h1 = h(0), h(15) + 1
  if h0 > 16 then h0 = 16 end
  if h1 > 16 then h1 = 16 end
  local col = argb(THICK_A, C.slope)
  if c & 2 ~= 0 then   -- (a ceiling slope: solid from the cell's top down to the height)
    put(v, x, y, x + 16, y, x + 16, y + h1, x, y + h0, col)
    if c & 8 ~= 0 then put(v, x, y + h0, x + 16, y + h1, x + 16, y + 16, x, y + 16, argb(FILL_A, C.water)) end
  else                 -- (a floor slope: solid from the height up from the cell's bottom)
    put(v, x, y + 16 - h0, x + 16, y + 16 - h1, x + 16, y + 16, x, y + 16, col)
    if c & 8 ~= 0 then put(v, x, y, x + 16, y, x + 16, y + 16 - h1, x, y + 16 - h0, argb(FILL_A, C.water)) end
  end
end
local SPANS, nspans = {}, 0   -- (a pixel row's bits -> its runs {from, to (exclusive), ...})
local function spans_of(m)
  local s = SPANS[m]
  if s then return s end
  if nspans > 500 then SPANS, nspans = {}, 0 end
  s = {}
  local start
  for px = 0, 16 do
    local on = px < 16 and (m >> px) & 1 == 1
    if on and not start then start = px
    elseif not on and start then s[#s + 1], s[#s + 2] = start, px; start = nil end
  end
  SPANS[m], nspans = s, nspans + 1
  return s
end
local function shape_cell(v, x, y)
  local kind, water, rows = hod.cell_mask(x + 8, y + 8)
  if not kind then put_rect(v, x, y, x + 16, y + 16, argb(FILL_A, C.shape)) return end
  local col, r = argb(THICK_A, C[SHAPE_COL[kind] or "shape"]), 1
  while r <= 16 do   -- (rows of the same pixels as one)
    local m, r1 = rows[r], r + 1
    while r1 <= 16 and rows[r1] == m do r1 = r1 + 1 end
    if m ~= 0 then
      local s = spans_of(m)
      for i = 1, #s, 2 do put_rect(v, x + s[i], y + r - 1, x + s[i + 1], y + r1 - 1, col) end
    end
    r = r1
  end
  if water then put_rect(v, x, y, x + 16, y + 16, argb(FILL_A, C.water)) end
end
local WHOLE = {}   -- (class -> it is one full block, which grows downwards)
for k, p in ipairs(CLASS) do WHOLE[k] = #p == 1 and p[1][2] == 0 and p[1][3] == 16 end
local EMPTY = string.rep("\0", CH)
local function make_row(j)   -- (one row of a piece; -> false: that was the last)
  local w, r, v, above, here = j.w, j.row, j.v, j.above, {}
  local s, y = j.codes:sub(r * w + 1, r * w + w), j.y + r * 16
  if s ~= EMPTY and (w == CH or s:find("[^\0]")) then
    local c, had = 1, #v
    while c <= w do
      local code = s:byte(c)
      local k, c1 = CODE_CLASS[code], c + 1
      if k ~= 0 then
        local x = j.x + (c - 1) * 16
        if k == SLOPE then slope_cell(v, x, y, code)
        elseif k == SHAPE then shape_cell(v, x, y); shaped[j.key] = tick
        else
          while c1 <= w and CODE_CLASS[s:byte(c1)] == k do c1 = c1 + 1 end
          local x1, up = j.x + (c1 - 1) * 16, above[c]
          if up and up[1] == k and up[2] == c1 then
            up[3][2], up[4][2], here[c] = y + 16, y + 16, up
          else
            for _, p in ipairs(CLASS[k]) do
              local lc, ld = put_rect(v, x, y + p[2], x1, y + p[3], argb(p[4] and FILL_A or THICK_A, C[p[1]]))
              if WHOLE[k] then here[c] = {k, c1, lc, ld} end
            end
          end
        end
      end
      c = c1
    end
    spent = spent + 60 + w * 12 + (#v - had) * 32
  end
  spent = spent + 40
  j.above, j.row = here, r + 1
  return j.row < j.h
end
local function make_quads(left)   -- (what is read becomes quads, for at most `left` instructions but always one row)
  local till = spent + left
  while job1 <= jobn do
    local j = jobs[job1]
    if cpiece[j.key] ~= j.codes then   -- (changed again since)
      jobs[job1], job1 = nil, job1 + 1
    else
      repeat
        local more = make_row(j)
        if not more then
          local v = j.v
          nkept = nkept - (cquads[j.key] and #cquads[j.key] // 4 or 0) + #v // 4
          cquads[j.key] = #v > 0 and v or nil
          jobs[job1], job1 = nil, job1 + 1
        end
      until not more or spent >= till
    end
    if spent >= till then return end
  end
end

local function read_rooms(kx, ky)
  local x, y = kx * CH, ky * CH
  local runs = hod.rooms(x * 16, y * 16, (x + CH) * 16 - 1, (y + CH) * 16 - 1)
  if not runs then return false end
  local key = key_of(kx, ky)
  local changed = not rknown[key]
  if not changed then rknown[key], nrooms = nil, nrooms - 1 end   -- (known again once it is whole)
  -- (0 where there is no room, also one cell past the stage's edges: make_lines reads its neighbours)
  local xa, xb = x == 0 and -1 or x, x + CH - 1
  local ya, yb = y == 0 and -1 or y, y + CH - 1
  if xb >= map_w - 1 then xb = map_w end
  if yb >= map_h - 1 then yb = map_h end
  local at, n = 1, #runs
  for cy = ya, yb do
    local row = rgrid[cy]
    if not row then row = {}; rgrid[cy] = row end
    local cx = xa
    while at <= n and runs[at + 1] == cy do
      for i = cx, runs[at] - 1 do if row[i] ~= 0 then row[i], changed = 0, true end end
      local r = runs[at + 3]
      cx = runs[at] + runs[at + 2]
      for i = runs[at], cx - 1 do if row[i] ~= r then row[i], changed = r, true end end
      at = at + 4
    end
    for i = cx, xb do if row[i] ~= 0 then row[i], changed = 0, true end end
  end
  if changed then rlines[key], rlines[key_of(kx + 1, ky)], rlines[key_of(kx, ky + 1)] = nil, nil, nil end
  rknown[key], nrooms = true, nrooms + 1
  spent = spent + 4300 + CH * CH * 9
  return true
end
local function piece_range(x0, y0, x1, y1)   -- (stage pixels -> piece columns and rows on the stage; a > b: none)
  local px = CH * 16
  return math.max(0, x0 // px | 0), math.max(0, y0 // px | 0),
         math.min((map_w - 1) // CH, x1 // px | 0), math.min((map_h - 1) // CH, y1 // px | 0)
end
-- What of the pieces ka..kb, la..lb isn't known is read -> the reads left. whole: the range that was found complete last
-- (nothing to look for inside it); a look costs instructions, so one that found nothing also ends the frame's looking
local function read_missing(known, read, left, whole, ka, la, kb, lb)
  if left <= 0 or whole[1] and ka >= whole[1] and la >= whole[2] and kb <= whole[3] and lb <= whole[4] then return left end
  for ky = la, lb do
    for kx = ka, kb do
      if left <= 0 then return 0 end
      if not known[key_of(kx, ky)] then
        if not read(kx, ky) then return 0 end
        left = left - 1
      end
    end
  end
  whole[1], whole[2], whole[3], whole[4] = ka, la, kb, lb
  spent = spent + (kb - ka + 1) * (lb - la + 1) * 12
  return 0
end
-- This frame's reads. cells / rooms: which of them are shown
local function read_pieces(vx0, vy0, vx1, vy1, cells, rooms)
  local sw, sh = hod.stage_size()
  if not sw then return false end
  local w, h = sw // 16 | 0, sh // 16 | 0
  if w ~= map_w or h ~= map_h then forget_stage(); map_w, map_h = w, h end
  local stop = hod.last_stop and hod.last_stop()
  if stop then
    hod.clear_stop()
    pace = pace / 2
    for i = job1, jobn do cpiece[jobs[i].key] = nil end   -- (what was being made may be half made: read again)
    jobs, job1, jobn = {}, 1, 0
    whole_c, whole_r, whole_m = {}, {}, {}
  end
  tick = tick + 1
  local calm = PIECES and tick <= CALM
  local most = calm and FEW or PER_FRAME
  if rooms and not calm and (tick % ENEMIES_EVERY == 0 or not enemies_kept) then
    enemies_kept = hod.actors{kind = "enemy", max = 64} or {}
    if PIECES then most = 1 end
  end
  local ka, la, kb, lb = piece_range(vx0, vy0, vx1, vy1)
  if ka > kb or la > lb then return true end
  local all = math.max(1, most * pace // 1 | 0)
  local left = all
  if cells then
    -- (two cells beside the view, too: a piece is drawn a frame after it is read, and walking none may come late)
    local ma, mb, mc, md = piece_range(vx0 - 32, vy0 - 32, vx1 + 32, vy1 + 32)
    if jobn - job1 < 8 and (nkept <= QUADS_KEPT or thin_out(ma, mb, mc, md)) then left = read_missing(cpiece, read_cells, left, whole_c, ma, mb, mc, md) else left = 0 end
  end
  if rooms and (PIECES or ((vx1 - vx0) // 16 + 2) * ((vy1 - vy0) // 16 + 2) <= MAX_ROOM_CELLS) then
    local ra, rb, rc, rd = piece_range(vx0 - 512, vy0 - 512, vx1 + 512, vy1 + 512)
    if nrooms >= math.max(ROOMS_KEPT, (rc - ra + 1) * (rd - rb + 1) + 300) then forget_rooms() end
    if not PIECES then left = math.min(left, 2) end
    left = read_missing(rknown, read_rooms, left, whole_r, ka, la, kb, lb)
    left = read_missing(rknown, read_rooms, left, whole_m, ra, rb, rc, rd)
    if left > 0 and tick % 8 == 0 then   -- (nothing is missing; rooms hardly ever change)
      local cols = kb - ka + 1
      rturn = (rturn + 1) % (cols * (lb - la + 1))
      read_rooms(ka + rturn % cols, la + rturn // cols)
    end
  end
  if cells and left > 0 then
    local cols = kb - ka + 1
    local n = cols * (lb - la + 1)
    local again = math.min(n, PIECES and all or n, math.max(1, AGAIN * pace // 1 | 0))
    for _ = 1, again do
      turn = (turn + 1) % n
      read_cells(ka + turn % cols, la + turn // cols)
    end
    spent = spent + again * 95
  end
  return true
end
-- The view's cells: each piece's list as it is, at the view's edge the part inside it (the layer draws beside the game's picture, too)
local function draw_cells(x0, y0, x1, y1, most)
  local ka, la, kb, lb = piece_range(x0, y0, x1, y1)
  local px, left = CH * 16, most
  open(3, 1e9)
  for ky = la, lb do
    for kx = ka, kb do
      local v = cquads[key_of(kx, ky)]
      if v then
        local n, bx, by = #v, kx * px, ky * px
        if bx >= x0 and by >= y0 and bx + px <= x1 and by + px <= y1 then
          left = left - 45 - n * 11 // 4
          if left < 0 or nv + n > vleft then goto full end   -- (nv: the edge pieces' vertices, sent last)
          send(v)
        else
          local cx0, cy0, cx1, cy1 = x0 // 16 * 16, y0 // 16 * 16, x1 // 16 * 16 + 16, y1 // 16 * 16 + 16
          left = left - 60 - n * 22
          if left < 0 or nv + n > vleft then goto full end
          for i = 1, n, 4 do
            local a, b, c, d = v[i], v[i + 1], v[i + 2], v[i + 3]
            local l, r, t, u = a[1], b[1], a[2], c[2]
            if l < cx1 and r > cx0 and t < cy1 and u > cy0 then
              if b[2] == t and d[2] == u then   -- (a rectangle: cut)
                if l < cx0 then l = cx0 end
                if r > cx1 then r = cx1 end
                if t < cy0 then t = cy0 end
                if u > cy1 then u = cy1 end
                if not quad(l, t, r, t, r, u, l, u, a[5]) then goto full end
              elseif not quad(l, t, r, b[2], r, u, l, d[2], a[5]) then goto full end
            end
          end
        end
      end
    end
  end
  ::full::
  close()
  spent = spent + most - left
end
-- hod.room_at from what is kept: the walk along the row and the column ends outside this frame's view with its margin,
-- where no edge is drawn. nil: no room there, it doesn't reach the view, or not all of it read yet. A room already in
-- `done` (looked at in this frame) is answered without its extent: a crowd in one room would cost a walk each
local function kept_room_at(x, y, done)
  local cx, cy = x // 16 | 0, y // 16 | 0
  local row = rgrid[cy]
  local rm = row and row[cx]
  if not rm or rm == 0 then return nil elseif done[rm] then return rm end
  done[rm] = true   -- (also when it doesn't reach the view: one walk a room and frame)
  local a, c, u, d, v = cx, cx, cy, cy, nil
  while a > 0 and a * 16 >= VIEW[1] do
    v = row[a - 1]
    if v == nil then return nil elseif v ~= rm then break end
    a = a - 1
  end
  while c < map_w - 1 and (c + 1) * 16 <= VIEW[3] do
    v = row[c + 1]
    if v == nil then return nil elseif v ~= rm then break end
    c = c + 1
  end
  if (c + 1) * 16 <= VIEW[1] or a * 16 >= VIEW[3] then return nil end
  while u > 0 and u * 16 >= VIEW[2] do
    v = rgrid[u - 1] and rgrid[u - 1][cx]
    if v == nil then return nil elseif v ~= rm then break end
    u = u - 1
  end
  while d < map_h - 1 and (d + 1) * 16 <= VIEW[4] do
    v = rgrid[d + 1] and rgrid[d + 1][cx]
    if v == nil then return nil elseif v ~= rm then break end
    d = d + 1
  end
  return rm, a * 16, u * 16, (c + 1) * 16, (d + 1) * 16
end
local room_at = PIECES and kept_room_at or hod.room_at

-- ---------------------------------------------------------------------------------------------- text
-- The AI view's labels in the world: the overlay's first font, the art's 5x7 font, in bold (frames 128-222 = ASCII
-- 32-126 + 96, 6x7: hodlib/debug_font_art.py; user 2026-12-08: "go back to the very first one and make it bold"),
-- about its first size (scale: world units a texel, which the proxy's snap makes a whole number of back buffer pixels:
-- one at a 1280-wide view), each glyph BOLD5_ADV texels on from the last. (The legend has its own screen-space text:
-- below.)
local BOLD5_ADV = 7
local TEXT = {}   -- this frame's labels (drawn after the quads, so they lie over the boxes)
local function text(s, x, y, scale, rgbv) TEXT[#TEXT + 1] = {s, x, y, scale, rgbv} end
-- (the legend's backing this frame in 1280x720 screen pixels: the layer draws every quad before every text, so its
-- world labels that start inside the legend are left out rather than drawn over it)
local LBOX = {0, 0, -1, -1}

-- ---------------------------------------------------------------------------------------------- AI (how the AI reads the room)
-- Rooms as the game's AI reads them (the stage cell's room byte: the game's room of a point, which enemy AI compares
-- with its targets' rooms): every room border in view, each enemy's room tinted and labelled, the enemy's target
-- (target_x / target_y: the game's own, the nearest player for most enemies) as a line, and its wall senses
-- (wall_left / wall_right) as ticks. Design: docs/research/AI_VIEW_OVERLAY_DESIGN.md.
local AI_QUADS = 140   -- (the AI layer's share of the frame's quads)
local LINE_QUADS = 420   -- (the room borders', beside it: on the layer)
-- Room borders: every edge between two cells of different rooms (room 0 = none), kept for each piece (its cells' upper and
-- left edges, those of one line as one); made once the piece and the ones above and left of it are read
local function make_lines(kx, ky)
  local x0, y0 = kx * CH, ky * CH
  local x1, y1 = math.min(x0 + CH, map_w), math.min(y0 + CH, map_h)   -- (exclusive)
  local ex, ey = x1 == map_w and x1 or x1 - 1, y1 == map_h and y1 or y1 - 1   -- (the stage's last column and row: also their far edge)
  local t, n, since = {}, 0, {}
  for y = y0, ey do
    local ra, rb = rgrid[y], rgrid[y - 1]
    local start
    for x = x0, ex do
      local a = ra[x]
      if a ~= rb[x] and x < x1 then
        if not start then start = x end
      elseif start then
        t[n + 1], t[n + 2], t[n + 3], t[n + 4] = start * 16, y * 16, x * 16, y * 16
        n, start = n + 4, nil
      end
      if a ~= ra[x - 1] and y < y1 then
        if not since[x] then since[x] = y end
      elseif since[x] then
        t[n + 1], t[n + 2], t[n + 3], t[n + 4] = x * 16, since[x] * 16, x * 16, y * 16
        n, since[x] = n + 4, nil
      end
    end
    if start then
      t[n + 1], t[n + 2], t[n + 3], t[n + 4] = start * 16, y * 16, x1 * 16, y * 16
      n = n + 4
    end
  end
  for x, y in pairs(since) do
    t[n + 1], t[n + 2], t[n + 3], t[n + 4] = x * 16, y * 16, x * 16, y1 * 16
    n = n + 4
  end
  spent = spent + 200 + CH * CH * 22
  return t
end
local LINES_A_FRAME = PIECES and 8 or 4   -- (pieces whose borders are made in one frame at most)
local function draw_room_borders(x0, y0, x1, y1, w)
  if ((x1 - x0) // 16 + 2) * ((y1 - y0) // 16 + 2) > MAX_ROOM_CELLS then return end
  local col, left = argb(LINE_A, C.room), LINES_A_FRAME
  local ka, la, kb, lb = piece_range(x0, y0, x1, y1)
  for ky = la, lb do
    for kx = ka, kb do
      local key = key_of(kx, ky)
      local t = rlines[key]
      if not t and left > 0 and rknown[key] and (kx == 0 or rknown[key_of(kx - 1, ky)]) and (ky == 0 or rknown[key_of(kx, ky - 1)]) then
        t, left = make_lines(kx, ky), left - 1
        rlines[key] = t
      end
      for i = 1, t and #t or 0, 4 do
        local ax, ay, bx, by = t[i], t[i + 1], t[i + 2], t[i + 3]
        if bx >= x0 and ax <= x1 and by >= y0 and ay <= y1 then
          if not line(ax, ay, bx, by, w, col) then return end
        end
      end
    end
  end
end
-- A rect's outline cut to the view: only the edges inside it, each cut to the view's span
local function outline_in_view(x0, y0, x1, y1, w, col)
  local l, t, r, b = math.max(x0, VIEW[1]), math.max(y0, VIEW[2]), math.min(x1, VIEW[3]), math.min(y1, VIEW[4])
  if l >= r or t >= b then return end
  if y0 >= VIEW[2] then line(l, y0, r, y0, w, col) end
  if y1 <= VIEW[4] then line(l, y1, r, y1, w, col) end
  if x0 >= VIEW[1] then line(x0, t, x0, b, w, col) end
  if x1 <= VIEW[3] then line(x1, t, x1, b, w, col) end
end
local get = hod.get
local function sense(e) return get(e, "target_x"), get(e, "target_y"), get(e, "wall_left"), get(e, "wall_right") end
local function place(e) return get(e, "x"), get(e, "y") end
-- Game-sense's room read (hod.debug_feed "gamesense": hodsense play --overlay-feed writes it): its rooms' extents
-- (labelled), stand spots and the moves it has worked out, each in the colour the feed gives (else ai_feed). The
-- shapes are kept between frames and built again only when the feed changed (its stamp); at most FEED_SCAN looked at
-- a frame (the handler's instruction budget), under the AI layer's quads like the rest
local FEED_SCAN = 1200
local feed, feed_stamp
local function draw_feed(vx0, vy0, vx1, vy1, s, w)
  local f, st = hod.debug_feed("gamesense", feed_stamp, FEED_SCAN)
  if f == nil then feed, feed_stamp = nil, nil return end
  if f then feed, feed_stamp = f, st end   -- (false: unchanged, keep ours)
  if not feed then return end
  for i = 1, math.min(#feed, FEED_SCAN) do
    if nv >= limit then return end
    local q = feed[i]
    local c = q.color or C.ai_feed
    if q.kind == "point" then
      if q.x0 > vx0 and q.x0 < vx1 and q.y0 > vy0 and q.y0 < vy1 then
        rect(q.x0 - 1.5 * s, q.y0 - 1.5 * s, q.x0 + 1.5 * s, q.y0 + 1.5 * s, argb(0xC0, c))
      end
    elseif q.kind == "line" then
      if math.max(q.x0, q.x1) > vx0 and math.min(q.x0, q.x1) < vx1 and math.max(q.y0, q.y1) > vy0 and
         math.min(q.y0, q.y1) < vy1 then
        line(q.x0, q.y0, q.x1, q.y1, w * .5, argb(0x70, c))
      end
    elseif q.kind == "rect" then
      if q.x1 > vx0 and q.x0 < vx1 and q.y1 > vy0 and q.y0 < vy1 then
        outline_in_view(q.x0, q.y0, q.x1, q.y1, w, argb(0x90, c))
        if q.label ~= "" then text(q.label, math.max(q.x0, vx0) + 2 * s, math.min(q.y1, vy1) - 10 * s, s * .6, c) end
      end
    end
  end
end
local draw_view
local function draw_ai(vx0, vy0, vx1, vy1, s, w)
  local cap = limit   -- (the borders have their own share: the enemies' rooms, targets and senses come after)
  limit = math.min(cap, (use_ovl and LINE_QUADS or AI_QUADS * 6 // 10) * 4)
  draw_room_borders(vx0, vy0, vx1, vy1, w)
  limit = math.min(cap, nv + (use_ovl and OVL_AI_QUADS or AI_QUADS) * 4)
  local enemies = enemies_kept or {}
  local tinted = {}
  for _, e in ipairs(enemies) do
    if nv >= limit then return end
    local okp, x, y = pcall(place, e)   -- (an enemy gone since the list was made)
    if okp and x and y and x >= vx0 - 512 and x <= vx1 + 512 and y >= vy0 - 512 and y <= vy1 + 512 then
      local r, rx0, ry0, rx1, ry1 = room_at(x, y, tinted)   -- (hod.room_at takes no third)
      if r and rx0 and (PIECES or not tinted[r]) and rx1 > VIEW[1] and rx0 < VIEW[3] and ry1 > VIEW[2] and ry0 < VIEW[4] then   -- (its room, once per room: tinted, outlined thicker, labelled)
        tinted[r] = true
        rect(math.max(rx0, VIEW[1]), math.max(ry0, VIEW[2]), math.min(rx1, VIEW[3]), math.min(ry1, VIEW[4]),
             argb(0x18, C.enemy_room))
        outline_in_view(rx0, ry0, rx1, ry1, w * 2, argb(LINE_A, C.enemy_room))
        text("ROOM " .. r, math.max(rx0, vx0) + 4 * s, math.max(ry0, vy0) + 4 * s, s * .7, C.enemy_room)
      end
      rect(x - 2 * s, y - 2 * s, x + 2 * s, y + 2 * s, argb(0xFF, C.enemy_room))   -- (the point the room is read at)
      local oks, tx, ty, wl, wr = pcall(sense, e)
      if not oks then tx, wl, wr = nil, nil, nil end
      if tx and ty and (tx ~= 0 or ty ~= 0) then   -- (the game's (0, 0) = no target)
        line(x, y, tx, ty, w, argb(0xA0, C.ai_target))
        rect(tx - 3 * s, ty - 3 * s, tx + 3 * s, ty + 3 * s, argb(0xFF, C.ai_target))
      end
      if wl and wl ~= 0 then line(x - 12 * s, y - 8 * s, x - 12 * s, y + 8 * s, w * 2, argb(0xFF, C.ai_wall)) end
      if wr and wr ~= 0 then line(x + 12 * s, y - 8 * s, x + 12 * s, y + 8 * s, w * 2, argb(0xFF, C.ai_wall)) end
    end
  end
  if ok_view then draw_view(vx0, vy0, vx1, vy1, s, w) end
  if ok_feed then draw_feed(vx0, vy0, vx1, vy1, s, w) end   -- (last: the enemies' senses and areas first)
end
function draw_view(vx0, vy0, vx1, vy1, s, w)
  -- What the proxy's own enemy code decided this frame (hod.ai_view): a boss copy's mapped area (the room its values
  -- were moved into, labelled with the stock room they came from) and its table's shapes, labelled; for a base clone
  -- with an AI (src "engine") what its senses read this think: its target, the sight ray, the wall and ledge probes
  -- at the points asked and patrol's side, a "NO ..." answer fainter
  for _, a in ipairs(hod.ai_view() or {}) do
    if nv >= limit then return end
    local rm = a.room
    if rm and rm.x1 > VIEW[1] and rm.x0 < VIEW[3] and rm.y1 > VIEW[2] and rm.y0 < VIEW[4] then
      outline_in_view(rm.x0, rm.y0, rm.x1, rm.y1, w, argb(LINE_A, C.ai_area))
      local st = a.stock
      text(string.upper(a.who or "?") .. (st and string.format(" AREA (STOCK %d-%d)", math.floor(st.x0), math.floor(st.x1)) or " AREA"),
           math.max(rm.x0, vx0) + 4 * s, math.min(rm.y1, vy1) - 12 * s, s * .7, C.ai_area)
    end
    local engine = a.src == "engine"
    for _, q in ipairs(a.shapes or {}) do
      if nv >= limit then return end
      local lab = q.label or ""
      local c = not engine and C.ai_shape or lab == "TARGET" and C.ai_target or
                (lab == "SIGHT" or lab == "NO SIGHT") and C.ai_sight or C.ai_probe
      local col = argb(engine and lab:sub(1, 3) == "NO " and 0x80 or 0xFF, c)
      if q.kind == "rect" then
        if q.x1 > VIEW[1] and q.x0 < VIEW[3] and q.y1 > VIEW[2] and q.y0 < VIEW[4] then
          outline_in_view(q.x0, q.y0, q.x1, q.y1, w, col)
          text(lab, math.max(q.x0, vx0) + 2 * s, math.max(q.y0, vy0) + 2 * s, s * .6, c)
        end
      elseif q.kind == "point" then
        if q.x0 > VIEW[1] and q.x0 < VIEW[3] and q.y0 > VIEW[2] and q.y0 < VIEW[4] then
          line(q.x0 - 4 * s, q.y0, q.x0 + 4 * s, q.y0, w, col) line(q.x0, q.y0 - 4 * s, q.x0, q.y0 + 4 * s, w, col)
          text(lab, q.x0 + 5 * s, q.y0 - 9 * s, s * .6, c)
        end
      elseif q.kind == "line" then
        line(math.max(math.min(q.x0, VIEW[3]), VIEW[1]), math.max(math.min(q.y0, VIEW[4]), VIEW[2]),
             math.max(math.min(q.x1, VIEW[3]), VIEW[1]), math.max(math.min(q.y1, VIEW[4]), VIEW[2]), w, col)
        if q.x0 > vx0 and q.x0 < vx1 then text(lab, q.x0 + 3 * s, math.max(q.y0, vy0) + 14 * s, s * .6, c) end
      end
    end
  end
end

-- ---------------------------------------------------------------------------------------------- legend
local function draw_text(max_draws, s, vx0, vy0)
  if use_ovl then   -- (the layer: style "ai", size in screen pixels a 5x7 pixel = the texel scale at a 1280-wide view)
    local o = {style = "ai", size = 1, color = 0xFFFFFF}
    local k = 2 / s   -- (screen pixels a world pixel)
    for _, t in ipairs(TEXT) do
      local sx, sy = (t[2] - vx0) * k, (t[3] - vy0) * k
      if not (LEGEND and sx >= LBOX[1] and sx < LBOX[3] and sy >= LBOX[2] and sy < LBOX[4]) then
        o.size, o.color = math.max(.25, math.min(16, t[4] * k)), t[5]
        OVL.text(t[2], t[3], t[1], o)
      end
    end
    return
  end
  local draws = 0
  for _, t in ipairs(TEXT) do
    -- (snap, spec v0.67: the proxy puts the label's start on a whole back buffer pixel of the camera the game draws
    -- with and its texels on whole pixels, each glyph BOLD5_ADV texels on through pivot_x, so the letters keep their
    -- shape and stay on their box while the view scrolls. Rounded here, against hod.camera's view of the update, a
    -- label stepped a pixel back and forth; left at the world point, its strokes widened and thinned on alternate
    -- frames; user 2026-12-08: "It's more of a judder than a flicker")
    local s, x, y, scale, rgbv = t[1], t[2], t[3], t[4], t[5]
    local o = {scale_x = scale, scale_y = scale, tint = rgbv, list = 6, depth = 1e6, snap = true, pivot_x = 0}
    for i = 1, #s do
      local b = s:byte(i)
      if b > 32 and b < 127 and draws < max_draws then
        o.pivot_x = -(i - 1) * BOLD5_ADV
        hod.draw(ART, b + 96, x, y, o)
        draws = draws + 1
      end
    end
  end
end
local LEGEND_QUADS = 24   -- (the backing and up to 22 swatches: kept free of the cells)
local LEGEND_ROWS = {
  {"hit", "attack_player", "Player attack"}, {"hit", "attack_enemy", "Enemy attack"},
  {"hurt", "hurt", "Hurtbox"}, {"hurt", "guard", "Guard"}, {"hurt", "body", "Other body"},
  {"cells", "solid", "Solid"}, {"cells", "oneway", "One-way floor"}, {"cells", "ceiling", "Ceiling/wall"},
  {"cells", "half", "Half block"}, {"cells", "slope", "Slope"}, {"cells", "hazard", "Hazard"},
  {"cells", "water", "Water"}, {"cells", "shape", "Mod shape"},
  {"ai", "room", "Room border"}, {"ai", "enemy_room", "Enemy's room"}, {"ai", "ai_target", "AI target"},
  {"ai", "ai_wall", "AI wall sense"}, {"ai", "ai_area", "Boss copy area"}, {"ai", "ai_shape", "Boss AI shape"},
  {"ai", "ai_probe", "AI probe"}, {"ai", "ai_sight", "AI sight"}, {"ai", "ai_feed", "Game-sense"},
}
local function key_hint()
  local t = {}
  if KEYS.all then t[#t + 1] = KEYS.all .. " all" end
  if KEYS.hit then t[#t + 1] = KEYS.hit .. " hit" end
  if KEYS.hurt then t[#t + 1] = KEYS.hurt .. " hurt" end
  if KEYS.cells then t[#t + 1] = KEYS.cells .. " cells" end
  if KEYS.ai and ok_rooms then t[#t + 1] = KEYS.ai .. " AI" end
  return table.concat(t, "  ")
end
local HINT = key_hint()
-- The legend is drawn in screen space (hod.draw's space "screen", spec v0.66: the proxy places it with the camera the
-- game draws that frame with, on whole pixels), so it stays still and sharp while the view scrolls (user 2026-12-08:
-- "the Legend flickers as the screen scrolls and looks awful": made world-space from hod.camera in the update, it lagged
-- the scroll and landed between pixels). Its text is the second art sprite's bold outlined font (p_dbg01.opd, frames
-- 32-126 = the ASCII code; hodlib/debug_font_art.py: Aileron 11 px drawn heavier, ringed in black; user: "the font
-- used is still very bad", then "The in-legend text can now be smaller"), one texel per screen pixel of the 1280x720
-- screen, on a solid backing. B_ADV: its advances
-- ("0" + advance), ASCII 32-126 (debug_font_art.bold_advances; test_hitbox_overlay.py checks they match).
local BOLD = hod.sprite("data/opd/skill/dbg/p_dbg01.opd")
local B_ADV = "45589:94669945558888888888558898<98:988;:5998<::8:889:9<989656885998:95:95585;999:67598;7885558"
local B_LINE = 14   -- (screen pixels a line: the glyphs and their ring span 15, rings of two lines may touch)
local function bold_w(s)   -- (width in screen pixels)
  local n = 0
  for i = 1, #s do
    local b = s:byte(i)
    if b >= 32 and b < 127 then n = n + B_ADV:byte(b - 31) - 48 end
  end
  return n
end
-- Laid out in whole screen pixels of the 1280x720 screen (user 2026-12-08: just left of the stage timer, clear of the
-- player's HUD; three short columns)
local LEGEND_RIGHT, LEGEND_TOP, LEGEND_COLS = 1080, 10, 3   -- (its right edge and top)
local LEGEND_SW, LEGEND_TX, LEGEND_GAP = 8, 12, 10   -- (swatch size, label x after the swatch, between the columns)
local LV, LPOOL, nlv = {}, {}, 0   -- (the legend's quads: vertex tables reused frame to frame)
local LTEXT = {}   -- (its text this frame: {s, x, y, rgb})
local function lvert(x, y, u, v, col)
  nlv = nlv + 1
  local t = LPOOL[nlv]
  if not t then t = {0, 0, 0, 0, 0}; LPOOL[nlv] = t end
  t[1], t[2], t[3], t[4], t[5] = x, y, u, v, col
  LV[nlv] = t
end
local function lrect(x0, y0, x1, y1, col)   -- (top-left, top-right, bottom-right, bottom-left)
  lvert(x0, y0, 0, 0, col) lvert(x1, y0, 1, 0, col) lvert(x1, y1, 1, 1, col) lvert(x0, y1, 0, 1, col)
end
-- The layer's legend text: style "collision" (the player's font and size; default Segoe UI 125 %); its widths from
-- the proxy, the line its font's line height (text_width's second value; at least the art font's line scaled by how
-- much wider it draws), and the swatches and gaps scaled with the line (as the art's at B_LINE)
local LOPT = {style = "collision", size = 1, color = 0xFFFFFF, space = "screen"}
local L_SAMPLE = "Player attack Hurtbox"
local function legend_w(s) return use_ovl and OVL.text_width(s, LOPT) or bold_w(s) end
local function layout_legend()   -- -> the legend's characters to draw (its quads in LV, its text in LTEXT)
  nlv, LTEXT = 0, {}
  local rows = {}
  for _, r in ipairs(LEGEND_ROWS) do
    if layer[r[1]] and (r[1] ~= "ai" or ok_rooms) then rows[#rows + 1] = r end
  end
  local k, line = 1, B_LINE
  if use_ovl then
    local w, lh = OVL.text_width(L_SAMPLE, LOPT)
    k = math.max(.25, math.min(16, w / bold_w(L_SAMPLE)))
    line = math.ceil(math.max(B_LINE * k, math.min(16 * B_LINE, (tonumber(lh) or 0) * 1.1)))   -- (a little apart)
  end
  local m = line / B_LINE   -- (1 on the art's route: the layout as before)
  local sw, tx, gap = math.ceil(LEGEND_SW * m), math.ceil(LEGEND_TX * m), math.ceil(LEGEND_GAP * m)
  local per = math.max(1, math.ceil(#rows / LEGEND_COLS))
  local colw, colx = {}, {}
  for i, r in ipairs(rows) do
    local c = (i - 1) // per + 1
    colw[c] = math.max(colw[c] or 0, tx + legend_w(r[3]))
  end
  local wc = 0
  for c = 1, #colw do colx[c], wc = wc, wc + colw[c] + (c < #colw and gap or 0) end
  local x0, y0 = LEGEND_RIGHT - 6 - math.max(wc, legend_w(HINT)), LEGEND_TOP
  LBOX[1], LBOX[2], LBOX[3], LBOX[4] = x0 - 6, y0 - 4, LEGEND_RIGHT, y0 + (per + 1) * line + math.ceil(3 * m) + 3
  lrect(LBOX[1], LBOX[2], LBOX[3], LBOX[4], argb(0xE0, 0x000000))
  local chars = 0
  for i, r in ipairs(rows) do
    local xx, yy = x0 + colx[(i - 1) // per + 1], y0 + ((i - 1) % per) * line
    local sy = yy + (line - sw) // 2   -- (the swatch centred on its line: 3 above an 8 px one at 14)
    lrect(xx, sy, xx + sw, sy + sw, argb(0xFF, C[r[2]]))
    LTEXT[#LTEXT + 1] = {r[3], xx + tx, yy, 0xFFFFFF}
    chars = chars + #r[3]
  end
  LTEXT[#LTEXT + 1] = {HINT, x0, y0 + per * line + math.ceil(3 * m), 0xC0C0C0}
  for i = nlv + 1, #LV do LV[i] = nil end
  return chars + #HINT
end
local function draw_legend()   -- (after the world's draws: on top of them)
  if use_ovl then   -- (the layer: the screen's quads, then the text over them)
    if nlv > 0 then OVL.quads(LV, {space = LOPT.space}) end
    for _, t in ipairs(LTEXT) do
      LOPT.color = t[4]
      OVL.text(t[2], t[3], t[1], LOPT)
    end
    return
  end
  if nlv > 0 then hod.draw_quads{source = {ART, 0}, verts = LV, list = 6, depth = 1e6, space = "screen"} end
  for _, t in ipairs(LTEXT) do
    local s, px = t[1], t[2]
    local o = {tint = t[4], list = 6, depth = 1e6, space = "screen"}
    for i = 1, #s do
      local b = s:byte(i)
      if b >= 32 and b < 127 then
        if b > 32 then hod.draw(BOLD, b, px, t[3], o) end
        px = px + B_ADV:byte(b - 31) - 48
      end
    end
  end
end

-- ---------------------------------------------------------------------------------------------- keys and frame
local frame_no, seen = 0, {}
local PAD_HOLD, held_pad = 60, 0
local was, keys_now, keys_frame = {}, {}, -1
local function key_now(name)   -- (one read per key a frame: two actions on one key both see a tap)
  if keys_frame ~= frame_no then
    if keys_frame < frame_no - 2 then was, held_pad = {}, 0 end   -- (after a gap, a menu or a load: old taps are ignored)
    keys_now, keys_frame = {}, frame_no
  end
  local v = keys_now[name]
  if v == nil then
    local okk, d = pcall(hod.key, name)
    v = okk and d or false
    keys_now[name] = v
  end
  return v
end
local function pressed(action, name)   -- (edge state per action)
  if not name then return false end
  local down = key_now(name)
  local p = down and was[action] == false   -- (nil: the first read after a gap: ignored)
  was[action] = down
  return p
end
hod.on("frame", function() frame_no = frame_no + 1 end)
hod.on("stage_start", function() seen = {} forget_stage() end)

local function drawer(p)   -- (this machine's lowest-numbered player that updated lately draws, once a frame)
  seen[p.index] = frame_no
  for i = 0, p.index - 1 do
    if seen[i] and seen[i] >= frame_no - 2 then return false end
  end
  return true
end

local logged = false
hod.on("after_update", function(p)
  if not ok_api or not p.is_local or not drawer(p) then return end
  if pressed("all", KEYS.all) then shown = not shown end
  for _, l in ipairs({"hit", "hurt", "cells", "ai"}) do
    if pressed(l, KEYS[l]) then
      if shown then layer[l] = not layer[l] else shown, layer[l] = true, true end
    end
  end
  if PAD then
    held_pad = key_now("PAD_LS") and held_pad + 1 or 0   -- (held 1 s: the right stick click is the camera zoom)
    if held_pad == PAD_HOLD then shown = not shown end
  end
  if not shown then return end
  use_ovl = OVL ~= nil and OVL.ready() == true
  if not use_ovl and (not hod.sprite_ready(ART) or not hod.sprite_ready(BOLD)) then
    if not logged then hod.log("info", "Hitbox overlay: waiting for its art (data/opd/skill/dbg/p_dbg00.opd, p_dbg01.opd)") logged = true end
    return
  end
  local vx0, vy0, vx1, vy1 = hod.camera()
  if not vx0 then return end
  local s = (vx1 - vx0) / 640             -- (world pixels per screen pixel at a 1280-wide view, x2)
  local w = LINE_PX * s * .5
  VIEW[1], VIEW[2], VIEW[3], VIEW[4] = vx0 - 64 * s, vy0 - 64 * s, vx1 + 64 * s, vy1 + 64 * s
  TEXT = {}
  local ai_on = layer.ai and ok_rooms
  spent = 9000                            -- (the legend, the camera, the keys)
  if layer.cells or ai_on then read_pieces(vx0, vy0, vx1, vy1, layer.cells, ai_on) end
  -- The sprite route has MAX_QUADS a frame in all: the legend's and the AI layer's are kept free of the rest. The layer's boxes
  -- have a share, and the cells what the frame's instructions allow beside them and the AI layer
  vleft = use_ovl and 1e9 or (MAX_QUADS - (LEGEND and LEGEND_QUADS or 0)) * 4
  local ai_quads = ai_on and (use_ovl and OVL_AI_QUADS or AI_QUADS) or 0
  vleft = vleft - ai_quads * 4
  local ai_cost = ai_on and 12000 + (enemies_kept and #enemies_kept or 0) * 600 or 0
  if layer.hit or layer.hurt then
    open(1, (OVL_QUADS - OVL_AI_QUADS) * 4)
    draw_boxes(vx0, vy0, vx1, vy1, w, ai_cost)
    close()
  end
  if layer.cells then draw_cells(vx0, vy0, vx1, vy1, math.max(15000, FRAME_MOST - spent - ai_cost)) end
  vleft = vleft + ai_quads * 4   -- (its own share plus what the boxes and cells left)
  if ai_on then
    open(2, 1e9)
    draw_ai(vx0, vy0, vx1, vy1, s, w)
    close()
    spent = spent + ai_cost
  end
  local lchars = LEGEND and layout_legend() or 0   -- (its quads: LEGEND_QUADS, kept free of the world's above)
  draw_text(math.max(0, 480 - lchars), s, vx0, vy0)   -- (the world's labels: what the legend's text leaves of 480 draws)
  if LEGEND then draw_legend() end   -- (last: on top of the boxes, cells and labels)
  if layer.cells and spent < FRAME_MOST + 10000 then make_quads(math.max(0, math.min(WORK_MOST, FRAME_MOST - spent))) end   -- (what was read, for the next frames)
end)
