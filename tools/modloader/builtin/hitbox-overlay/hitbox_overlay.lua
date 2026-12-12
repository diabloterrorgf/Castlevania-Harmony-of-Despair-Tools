-- Hitbox overlay: draws the game's attack hitboxes, hurtboxes and collision cells over the world in different colours,
-- with a legend; keyboard keys (and optionally holding the left stick click) turn each layer and the whole overlay on and off.
-- Design: docs/research/HITBOX_OVERLAY_DESIGN.md. Everything here is read from the game as it runs, through the HoD
-- proxy's debug view (hod.collision_boxes, hod.cell_runs, hod.cell_mask, hod.key); nothing is re-derived.
-- Data: "overlay" (overlay.json: the colour sets, your own colours, opacity, legend), "options" (the player's choices
-- in the Mod Loader: the keys, shown at start and the pad hold, the colour set, the box line width and fill). Art: the debug-font-art recipe's sprite (frame 0 a white block,
-- frames 32-126 a 5x7 font, 128-222 the same font in bold), tinted per vertex, and its second sprite (p_dbg01.opd: a
-- bold outlined font, frames 32-126) for the legend's text.
-- Needs a HoD proxy with the debug view (2026-12-03). An older proxy has none of these calls: the script then only
-- logs once and draws nothing.

local CFG = hod.data("overlay") or {}
local OPT = hod.data("options") or {}
local ok_api = type(hod.collision_boxes) == "function" and type(hod.cell_runs) == "function" and
               type(hod.key) == "function" and type(hod.cell_mask) == "function"
if not ok_api then hod.log("warn", "Hitbox overlay: this HoD proxy has no debug view (hod.collision_boxes): nothing is drawn") end

local ART = hod.sprite("data/opd/skill/dbg/p_dbg00.opd")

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
local CLASS_BYTES     -- the 256-byte class string hod.cell_runs takes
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
  local bytes = {}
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
    CODE_CLASS[c], bytes[c + 1] = k, string.char(k)
  end
  CLASS_BYTES = table.concat(bytes)
end

-- ---------------------------------------------------------------------------------------------- quads
local MAX_QUADS = 500   -- (hod.draw_quads: 2048 vertices a frame; a few left for safety)
-- The proxy's own overlay layer (hod.overlay, 2026-12-12: drawn in back buffer pixels at present time, sharp at every
-- zoom, the player's fonts and sizes from the Mod Loader's Settings, Overlay text): used whenever the proxy has it and
-- draws it (hod.overlay.ready()), with more quads (the handler's instruction budget of 200,000, not the 2048 vertices,
-- is the limit there: a mod shape cell's rows cost about 100 instructions a quad); else the sprite route below
-- (hod.draw_quads and the art's fonts)
local OVL = type(rawget(hod, "overlay")) == "table" and hod.overlay or nil
local OVL_QUADS, OVL_AI_QUADS = 1200, 340
local use_ovl = false   -- (this frame's route)
local POOL, V = {}, {}   -- the vertex tables (reused frame to frame) and this frame's list of them
local nv, limit = 0, MAX_QUADS * 4
local function vert(x, y, u, v, col)
  nv = nv + 1
  local t = POOL[nv]
  if not t then t = {0, 0, 0, 0, 0}; POOL[nv] = t end
  t[1], t[2], t[3], t[4], t[5] = x, y, u, v, col
  V[nv] = t
end
local function quad(ax, ay, bx, by, cx, cy, dx, dy, col)   -- (top-left, top-right, bottom-right, bottom-left)
  if nv >= limit then return false end
  vert(ax, ay, 0, 0, col) vert(bx, by, 1, 0, col) vert(cx, cy, 1, 1, col) vert(dx, dy, 0, 1, col)
  return true
end
local function rect(x0, y0, x1, y1, col) return quad(x0, y0, x1, y0, x1, y1, x0, y1, col) end
local function line(ax, ay, bx, by, w, col)
  local dx, dy = bx - ax, by - ay
  local len = math.sqrt(dx * dx + dy * dy)
  if len <= 0 then return true end
  local nx, ny = -dy / len * w * .5, dx / len * w * .5
  return quad(ax + nx, ay + ny, bx + nx, by + ny, bx - nx, by - ny, ax - nx, ay - ny, col)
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
local PASSES = {"hit", "hurt"}   -- (the box layers in draw order: hurtboxes over the hitboxes' fill)
local VIEW = {0, 0, 0, 0}   -- this frame's view with a margin (a box larger than the view is cut to it)
local function draw_box(b, name, w)
  local fill, edge = BOX_FILL_A > 0 and argb(BOX_FILL_A, C[name]), BOX_LINE and argb(LINE_A, C[name])
  local big = b.x1 - b.x0 > VIEW[3] - VIEW[1] or b.y1 - b.y0 > VIEW[4] - VIEW[2]
  if big then   -- (a stage-wide shape: drawn as its bounds cut to the view, whatever its kind)
    b = {kind = "rect", x0 = math.max(b.x0, VIEW[1]), y0 = math.max(b.y0, VIEW[2]), x1 = math.min(b.x1, VIEW[3]),
         y1 = math.min(b.y1, VIEW[4])}
  end
  if b.kind == "circle" then
    local px, py = {}, {}
    for i = 0, CIRCLE do
      local a = i * 2 * math.pi / CIRCLE
      px[i], py[i] = b.cx + math.cos(a) * b.r, b.cy + math.sin(a) * b.r
    end
    if fill then
      for i = 0, CIRCLE - 2, 2 do quad(b.cx, b.cy, px[i], py[i], px[i + 1], py[i + 1], px[i + 2], py[i + 2], fill) end
    end
    if edge then for i = 0, CIRCLE - 1 do line(px[i], py[i], px[i + 1], py[i + 1], w, edge) end end
  elseif b.kind == "quad" then
    local q = b.quad
    if fill then quad(q[1], q[2], q[3], q[4], q[5], q[6], q[7], q[8], fill) end
    for i = 0, edge and 3 or -1 do
      local j = (i + 1) % 4
      line(q[i * 2 + 1], q[i * 2 + 2], q[j * 2 + 1], q[j * 2 + 2], w, edge)
    end
  else
    local x0, y0, x1, y1 = b.x0, b.y0, b.x1, b.y1
    if fill then rect(x0, y0, x1, y1, fill) end
    if edge then
      line(x0, y0, x1, y0, w, edge) line(x1, y0, x1, y1, w, edge) line(x1, y1, x0, y1, w, edge) line(x0, y1, x0, y0, w, edge)
    end
  end
end

-- ---------------------------------------------------------------------------------------------- cells
local SHAPE_COL = {solid = "shape", platform = "oneway", hazard = "hazard", ["hazard-platform"] = "hazard"}
local function slope_cell(x, y, c)
  -- height in the cell: ((c >> 4) & 3) * 4 + (x' >> ((c >> 6) - 1)), x' = 15 - x when c & 0x04 (the probes' formula)
  local shift, off = (c >> 6) - 1, ((c >> 4) & 3) * 4
  local function h(px) if c & 4 ~= 0 then px = 15 - px end return off + (px >> shift) end
  local h0, h1 = h(0), h(15) + 1
  if h0 > 16 then h0 = 16 end
  if h1 > 16 then h1 = 16 end
  local col = argb(FILL_A + 0x20 <= 255 and FILL_A + 0x20 or 255, C.slope)
  if c & 2 ~= 0 then   -- (a ceiling slope: solid from the cell's top down to the height)
    quad(x, y, x + 16, y, x + 16, y + h1, x, y + h0, col)
    if c & 8 ~= 0 then quad(x, y + h0, x + 16, y + h1, x + 16, y + 16, x, y + 16, argb(FILL_A, C.water)) end
  else                 -- (a floor slope: solid from the height up from the cell's bottom)
    quad(x, y + 16 - h0, x + 16, y + 16 - h1, x + 16, y + 16, x, y + 16, col)
    if c & 8 ~= 0 then quad(x, y, x + 16, y, x + 16, y + 16 - h1, x, y + 16 - h0, argb(FILL_A, C.water)) end
  end
end
local function shape_cell(x, y)
  local kind, water, rows = hod.cell_mask(x + 8, y + 8)
  if not kind then return rect(x, y, x + 16, y + 16, argb(FILL_A, C.shape)) end
  local col = argb(FILL_A + 0x20 <= 255 and FILL_A + 0x20 or 255, C[SHAPE_COL[kind] or "shape"])
  for r = 1, 16 do
    local m, start = rows[r], nil
    for px = 0, m ~= 0 and 16 or -1 do
      local on = px < 16 and (m >> px) & 1 == 1
      if on and not start then start = px
      elseif not on and start then
        if not rect(x + start, y + r - 1, x + px, y + r, col) then return false end
        start = nil
      end
    end
  end
  if water then rect(x, y, x + 16, y + 16, argb(FILL_A, C.water)) end
  return true
end
-- The view's cell rows in bands hod.cell_runs reads whole (at most CELLS_CALL cells a call; a larger area is cut at
-- its bottom rows: zoomed out, the floor's cells were left out, user 2026-12-12 "the zoom out also seemed to remove the
-- tile colorings for the floor entirely"): {y0, y1, ...} in stage pixels, each band whole cell rows, none read twice
local CELLS_CALL = 16384
local function cell_bands(x0, y0, x1, y1)
  local cols = math.floor(x1 / 16) - math.floor(x0 / 16) + 1
  local rows = math.max(1, CELLS_CALL // math.max(1, cols))
  local t, r, last = {}, math.floor(y0 / 16), math.floor(y1 / 16)
  while r <= last do
    local r1 = math.min(last, r + rows - 1)
    t[#t + 1], t[#t + 2] = r * 16, r1 * 16 + 15
    r = r1 + 1
  end
  return t
end
local function draw_cells(x0, y0, x1, y1)
  local bands = cell_bands(x0, y0, x1, y1)
  for b = 1, #bands, 2 do
    local runs = hod.cell_runs(x0, bands[b], x1, bands[b + 1], CLASS_BYTES)
    for i = 1, runs and #runs or 0, 4 do
      local cx, cy, n, code = runs[i] * 16, runs[i + 1] * 16, runs[i + 2] * 16, runs[i + 3]
      local k = CODE_CLASS[code]
      if k == SLOPE then slope_cell(cx, cy, code)
      elseif k == SHAPE then shape_cell(cx, cy)
      else
        for _, p in ipairs(CLASS[k]) do
          if not rect(cx, cy + p[2], cx + n, cy + p[3], argb(p[4] and FILL_A or FILL_A + 0x20 <= 255 and FILL_A + 0x20 or 255, C[p[1]])) then
            return
          end
        end
      end
      if nv >= limit then return end
    end
  end
end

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
local MAX_ROOM_CELLS = 7000   -- (a view of more cells skips the borders: the handler's instruction budget)
local function room_grid(x0, y0, x1, y1)   -- (cell -> room over the view, from the proxy's row runs)
  if ((x1 - x0) // 16 + 2) * ((y1 - y0) // 16 + 2) > MAX_ROOM_CELLS then return nil end
  local runs = hod.rooms(x0, y0, x1, y1)
  if not runs or #runs == 0 then return nil end
  local cx0, cy0, cx1, cy1 = math.huge, math.huge, -math.huge, -math.huge
  for i = 1, #runs, 4 do
    local cx, cy, n = runs[i], runs[i + 1], runs[i + 2]
    if cx < cx0 then cx0 = cx end
    if cx + n - 1 > cx1 then cx1 = cx + n - 1 end
    if cy < cy0 then cy0 = cy end
    if cy > cy1 then cy1 = cy end
  end
  -- dense rows cy0 - 1 .. cy1 + 1, each cx0 - 1 .. cx1 + 1, 0 where no room (the border pass then reads no nils)
  local g = {}
  for y = cy0 - 1, cy1 + 1 do
    local row = {}
    for x = cx0 - 1, cx1 + 1 do row[x] = 0 end
    g[y] = row
  end
  for i = 1, #runs, 4 do
    local row, r = g[runs[i + 1]], runs[i + 3]
    for x = runs[i], runs[i] + runs[i + 2] - 1 do row[x] = r end
  end
  return g, cx0, cy0, cx1, cy1
end
-- Every border between two cells of different rooms (room 0 = none), in one pass over the rows: horizontal borders
-- merged along x as the row is read, vertical ones merged along y through each column's open start (Lua's per-handler
-- instruction budget: one pass, no calls per cell).
local function draw_room_borders(g, cx0, cy0, cx1, cy1, w)
  local col = argb(LINE_A, C.room)
  local open = {}   -- column x -> the row its vertical border started at
  for y = cy0, cy1 + 1 do
    local ra, rb = g[y], g[y - 1]
    local start
    for x = cx0, cx1 + 1 do
      local a = ra[x]
      if a ~= rb[x] and x <= cx1 then   -- (horizontal border above cell (x, y))
        if not start then start = x end
      elseif start then
        if not line(start * 16, y * 16, x * 16, y * 16, w, col) then return end
        start = nil
      end
      local ys = open[x]
      if a ~= ra[x - 1] and y <= cy1 then   -- (vertical border left of cell (x, y))
        if not ys then open[x] = y end
      elseif ys then
        if not line(x * 16, ys * 16, x * 16, y * 16, w, col) then return end
        open[x] = nil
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
local function num(e, f) local ok, v = pcall(hod.get, e, f) return ok and type(v) == "number" and v or nil end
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
  local g, cx0, cy0, cx1, cy1 = room_grid(vx0, vy0, vx1, vy1)
  if g then   -- (the borders take at most 60 % of the AI share: the enemies' rooms, targets and senses come after)
    local cap = limit
    limit = math.min(cap, nv + (use_ovl and OVL_AI_QUADS or AI_QUADS) * 4 * 6 // 10)
    draw_room_borders(g, cx0, cy0, cx1, cy1, w)
    limit = cap
  end
  local enemies = hod.actors{kind = "enemy", max = 64} or {}
  local tinted = {}
  for _, e in ipairs(enemies) do
    if nv >= limit then return end
    local x, y = num(e, "x"), num(e, "y")
    if x and y and x >= vx0 - 512 and x <= vx1 + 512 and y >= vy0 - 512 and y <= vy1 + 512 then
      local r, rx0, ry0, rx1, ry1 = hod.room_at(x, y)
      if r and not tinted[r] and rx1 > VIEW[1] and rx0 < VIEW[3] and ry1 > VIEW[2] and ry0 < VIEW[4] then   -- (its room, once per room: tinted, outlined thicker, labelled)
        tinted[r] = true
        rect(math.max(rx0, VIEW[1]), math.max(ry0, VIEW[2]), math.min(rx1, VIEW[3]), math.min(ry1, VIEW[4]),
             argb(0x18, C.enemy_room))
        outline_in_view(rx0, ry0, rx1, ry1, w * 2, argb(LINE_A, C.enemy_room))
        text("ROOM " .. r, math.max(rx0, vx0) + 4 * s, math.max(ry0, vy0) + 4 * s, s * .7, C.enemy_room)
      end
      rect(x - 2 * s, y - 2 * s, x + 2 * s, y + 2 * s, argb(0xFF, C.enemy_room))   -- (the point the room is read at)
      local tx, ty = num(e, "target_x"), num(e, "target_y")
      if tx and ty and (tx ~= 0 or ty ~= 0) then   -- (the game's (0, 0) = no target)
        line(x, y, tx, ty, w, argb(0xA0, C.ai_target))
        rect(tx - 3 * s, ty - 3 * s, tx + 3 * s, ty + 3 * s, argb(0xFF, C.ai_target))
      end
      local wl, wr = num(e, "wall_left"), num(e, "wall_right")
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
hod.on("stage_start", function() seen = {} end)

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
  local ai_on = layer.ai and ok_rooms
  local maxq, aiq = use_ovl and OVL_QUADS or MAX_QUADS, use_ovl and OVL_AI_QUADS or AI_QUADS
  local body = (maxq - (LEGEND and LEGEND_QUADS or 0)) * 4   -- (the quads below the legend's)
  nv, limit, TEXT = 0, body - (ai_on and aiq * 4 or 0), {}   -- (the AI layer's share kept free of the rest)
  if layer.hit or layer.hurt then
    local boxes = hod.collision_boxes()
    for _, pass in ipairs(PASSES) do   -- (hitboxes first: the hurtboxes draw over their fill and stay readable)
      if layer[pass] then
        for i = 1, #boxes do
          if nv >= limit then break end
          local b = boxes[i]
          if b.x1 >= vx0 and b.x0 <= vx1 and b.y1 >= vy0 and b.y0 <= vy1 then
            local name, l = role(b)
            if l == pass then draw_box(b, name, w) end
          end
        end
      end
    end
  end
  if layer.cells then draw_cells(vx0, vy0, vx1, vy1) end
  if ai_on then   -- (its own share, AI_QUADS, plus what the boxes and cells left)
    limit = body
    draw_ai(vx0, vy0, vx1, vy1, s, w)
  end
  local lchars = LEGEND and layout_legend() or 0   -- (its quads: LEGEND_QUADS, kept free of the world's above)
  for i = nv + 1, #V do V[i] = nil end
  if nv > 0 then
    if use_ovl then OVL.quads(V) else hod.draw_quads{source = {ART, 0}, verts = V, list = 6, depth = 1e6} end
  end
  draw_text(math.max(0, 480 - lchars), s, vx0, vy0)   -- (the world's labels: what the legend's text leaves of 480 draws)
  if LEGEND then draw_legend() end   -- (last: on top of the boxes, cells and labels)
end)
