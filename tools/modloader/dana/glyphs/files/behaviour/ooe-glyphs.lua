-- Five Order of Ecclesia glyphs for Shanoa on the behaviour API (glyphs mod version 10): the weapons Arcus, Ascia and
-- Scutum and the spells Umbra and Cubus. A port of Dana's test-build shot modules (CVHDmods, test rounds 1-8,
-- docs/shanoa_glyphs_port/src/shanoa_glyph_*_module.cpp) to scripts: the movement, timings and terrain rules are
-- the same, in 60 Hz ticks; the damage and blocking go through the engine (hod.strike, hod.clear_enemy_shots).
--   * Each glyph's row is claimed ("handled": the game makes no object). Its cast starts it on every machine that
--     sees it (the looks); only the caster's machine strikes.
--   * Weapon damage is the game's own skill power for the weapon row (WEPN ATK pair over glyph mastery + STR, as
--     82533878 gives category-10 shots); Umbra's is the glyph's spell power (power + INT).
--   * Art: OoE's own sprites from the player's ROM, 1:1 (frame k = OoE frame k), drawn with hod.draw; turned and
--     stretched frames (the axe's spin, Umbra's ribbon) are drawn as one quad over the frame's rectangle.
--   * Scutum: while its weapon slot's button is held (at least min_ticks), the shield is up over her head and enemy
--     shots that reach it end (hod.clear_enemy_shots). It deals no damage. Other machines follow a "scutum" message.
--   * Cubus: a block forms in front of her on the 16 px grid, falls until it lands on a floor or on another Cubus
--     block (they stack), stays, then crumbles; falling, it hits enemies. A landed block's cell is solid terrain
--     (hod.solid_box, HoD Tools after 0.6.1), so players and enemies stand on it. Nothing is sent online: every
--     machine runs the cast and makes its own cells.
local S = hod.data("ooe-glyphs")
local CU = S.centre_up or 0   -- (p.x, p.y is the body's centre already)
local A, X, SC, U, CB = S.arcus, S.ascia, S.scutum, S.umbra, S.cubus
-- The mod's own items by name: each is claimed, so the game makes no object of its own.
local ITEM = {}
for _, k in ipairs({"arcus", "ascia", "scutum", "umbra", "cubus"}) do
  ITEM[k] = assert(hod.item(k), "the mod's item " .. k .. " is missing")
  hod.claim_skill{item = ITEM[k], result = "handled"}
end

local SPRITES = hod.data("assets").sprites
local ART = {arcus = hod.sprite(SPRITES["arx00"].path), ascia = hod.sprite(SPRITES["asx00"].path),
             spark = hod.sprite(SPRITES["asx01"].path), scutum = hod.sprite(SPRITES["scx00"].path),
             umbra = hod.sprite(SPRITES["umx00"].path), cubus = hod.sprite(SPRITES["cbx00"].path)}
-- OoE rap03 animation 0 (sparkle, draw, release): {frame, ticks}; 64 ticks, the string goes at 53 (frame 10)
local BOW = {{12, 2}, {13, 3}, {14, 2}, {15, 2}, {16, 2}, {1, 2}, {2, 3}, {3, 3}, {4, 3}, {5, 3}, {6, 4}, {7, 4},
             {8, 3}, {9, 17}, {10, 1}, {11, 2}, {10, 3}, {11, 5}}
local UMBRA_FLY = {0, 1, 2, 3, 2, 1}      -- OoE ram08 animation 0, 4 ticks a frame
local UMBRA_SWIRL = 4
local SCUTUM_FRAME, ARROW_FRAME, AXE_FRAME = 0, 0, 0
local PI = math.pi
local ANGLE = 2 * PI / 65536             -- one OoE angle unit
local BTN = {main_hand = 0x20, off_hand = 0x40}   -- the weapon slots in the held-button mask

local VALID_ELEMENT = {}
if type(hod.elements) == "table" then for _, v in pairs(hod.elements) do VALID_ELEMENT[v] = true end end
local function element(bits) return VALID_ELEMENT[bits] and bits or nil end
local EL = {arcus = element(4), ascia = element(1), umbra = element(128), cubus = element(2)}

local players = {}     -- [p] = {acc, shots = {}, scutum = shield or nil}
local remote_up = {}   -- [p] = Scutum up on the owner's machine (the "scutum" message)

local function state(p)
  local s = players[p]
  if not s then
    s = {acc = 0, shots = {}}
    players[p] = s
  end
  return s
end
local function dir_of(p) return p.facing == -1 and -1 or 1 end
local function finite(v) return type(v) == "number" and v == v and v > -1e9 and v < 1e9 end
local function solid(x, y) return hod.wall(x, y) == true or (hod.floor_push(x, y) or 0) ~= 0 end
-- Solid terrain only: a one-way platform is open from below and from the side (the game's own ceiling push-out
-- ignores it, as it does for a jumping player); floor_push sees platforms too, so it is only for landing.
local function hard(x, y)
  if not hod.ceiling_push then return solid(x, y) end
  return hod.wall(x, y) == true or (hod.ceiling_push(x, y) or 0) ~= 0
end
-- A floor entered from above: solid ground always, a platform only when the point was not already inside it.
local function lands(x, y, from_y) return solid(x, y) and (hard(x, y) or not solid(x, from_y)) end
local function wrap(a)
  while a > PI do a = a - 2 * PI end
  while a < -PI do a = a + 2 * PI end
  return a
end
local function add(p, shot)
  local s = state(p)
  if #s.shots < 16 then s.shots[#s.shots + 1] = shot end
end

local warned = {}
local noted = {}   -- (the first few of each, so a test run's log shows how far a glyph got)
local function note(key, fmt, ...)
  noted[key] = (noted[key] or 0) + 1
  if noted[key] <= 3 then hod.log("info", "ooe-glyphs: " .. string.format(fmt, ...)) end
end
local function power_of(p, level, key)
  if not p.is_local then return nil end
  local v = hod.skill_power(p, ITEM[key], level)
  if not finite(v) or v <= 0 then
    v = (ITEM[key].kind == "weapon" and finite(p.weapon_atk) and p.weapon_atk > 0) and p.weapon_atk or 1
    if not warned[key] then
      warned[key] = true
      hod.log("warn", "ooe-glyphs: " .. key .. ": the game's skill power could not be read, using " .. v)
    end
  end
  return math.min(v, 1e6)
end

-- a frame turned by `angle` (radians, y down), stretched along its x by `stretch`, mirrored first when flip
local function draw_turned(spr, frame, x, y, angle, flip, stretch, opacity)
  local rx, ry, rw, rh = hod.frame_rect(spr, frame)
  if not rx then   -- (not drawn yet: once, invisible, which teaches the engine its rectangle; as Refectio's plume)
    hod.draw(spr, frame, x, y, {opacity = 0})
    return
  end
  local c, s = math.cos(angle), math.sin(angle)
  local tint = math.floor(255 * hod.clamp(opacity or 1, 0, 1) + 0.5) << 24 | 0xFFFFFF
  local corners = {{rx, ry, 0, 0}, {rx + rw, ry, 1, 0}, {rx + rw, ry + rh, 1, 1}, {rx, ry + rh, 0, 1}}
  local verts = {}
  for i = 1, 4 do
    local q = corners[i]
    local lx, ly = q[1] * (stretch or 1), q[2]
    if flip then lx = -lx end
    verts[i] = {x + c * lx - s * ly, y + s * lx + c * ly, q[3], q[4], tint}
  end
  hod.draw_quads{source = {spr, frame}, verts = verts}
end

-- ---- Arcus: the bow plays where she attacked; at the release it looses the arrow ----------------------------------
hod.on("cast", function(p, e)
  note("arcus cast", "arcus cast: alive %s, at %s %s, centre_up %s", tostring(p.alive), tostring(p.x), tostring(p.y), tostring(CU))
  if not p.alive or not finite(p.x) then return "handled" end
  local d = dir_of(p)
  add(p, {k = "bow", t = 0, dir = d, x = p.x + d * A.hand_forward, y = p.y - CU + A.hand_down,
          power = power_of(p, e.level, "arcus")})
  return "handled"
end, {filter = {item = ITEM.arcus}})

local function step_bow(p, s, q)
  q.t = q.t + 1
  if q.t == A.release_tick then
    add(p, {k = "arrow", t = 0, dir = q.dir, x = q.x - q.dir * A.nock_back, y = q.y, power = q.power})
  end
  return q.t < A.bow_ticks
end
local function bow_frame(t)
  local at = 0
  for _, st in ipairs(BOW) do
    at = at + st[2]
    if t < at then return st[1] end
  end
  return BOW[#BOW][1]
end
local function step_arrow(p, s, q)
  q.t = q.t + 1
  q.x = q.x + q.dir * A.arrow_speed
  local boxes = hod.enemy_boxes{x = q.x, y = q.y, hw = A.hit_hw, hh = A.hit_hh}
  local box = boxes and boxes[1]
  if box then
    note("arrow", "arrow reached an enemy at %s %s, power %s", tostring(q.x), tostring(q.y), tostring(q.power))
    if p.is_local and q.power then
      hod.strike{owner = p, x = q.x, y = q.y, hw = A.hit_hw, hh = A.hit_hh, power = q.power, elements = EL.arcus,
                 life = 0.12, target = box.enemy, key = 0, ["repeat"] = A.repeat_seconds}
    end
    return false   -- (it ends on its first enemy)
  end
  if p.is_local and q.power then   -- (no enemy here: a plain strike, for candles; a targeted one reaches only enemies.
    hod.strike{owner = p, x = q.x, y = q.y, hw = A.hit_hw, hh = A.hit_hh, power = q.power, elements = EL.arcus,
               life = 1 / 30, key = 0, ["repeat"] = A.repeat_seconds}   -- the shared key: one hit an enemy)
  end
  return not solid(q.x + q.dir * 8, q.y) and q.t < A.arrow_ticks
end

-- ---- Ascia: a high lob, spinning, through enemies; terrain clangs it off and it fades ------------------------------
hod.on("cast", function(p, e)
  note("ascia cast", "ascia cast: alive %s, at %s %s, centre_up %s", tostring(p.alive), tostring(p.x), tostring(p.y), tostring(CU))
  if not p.alive or not finite(p.x) then return "handled" end
  local d = dir_of(p)
  add(p, {k = "axe", t = 0, dir = d, x = p.x + d * X.hand_forward, y = p.y - CU - X.hand_up, vx = d * X.throw_x,
          vy = X.throw_y, rot = 0, fading = false, power = power_of(p, e.level, "ascia")})
  return "handled"
end, {filter = {item = ITEM.ascia}})

-- (the clang and the spark, on every machine that sees the axe; the sound is the test build's kClangCue, 48)
local function impact(p, x, y, d)
  hod.sound("SE_HIT_N_AVOID", x, y)
  add(p, {k = "spark", t = 0, dir = d, x = x, y = y})
end
local function step_axe(p, s, q)
  q.t = q.t + 1
  if q.fading then   -- hopped off terrain: no hits, flickers out
    if not hard(q.x + q.vx, q.y) then q.x = q.x + q.vx else q.vx = 0 end
    local fy = q.y + q.vy
    if not (q.vy > 0 and lands(q.x, fy, q.y) or q.vy <= 0 and hard(q.x, fy)) then q.y = fy else q.vy = 0 end
    q.vy = q.vy + X.gravity * 2
    q.rot = q.rot + q.dir * X.spin * 0.5
    return q.t < X.fade_ticks
  end
  local nx, ny = q.x + q.vx, q.y + q.vy
  if q.t > 2 then
    -- (rising, only solid terrain stops it: it flies up through one-way platforms; falling, it lands on them)
    local side, corner = hard(nx, q.y), hard(nx, ny)
    local vertical
    if q.vy > 0 then
      vertical = lands(q.x, ny, q.y) or (not side and not corner and lands(nx, ny, q.y))
    else
      vertical = hard(q.x, ny)
    end
    if side or vertical or corner then
      if vertical and q.vy > 0 then        -- floor: hop
        impact(p, q.x, q.y + 8, q.dir)
        q.vy, q.vx = X.floor_hop, q.vx * X.slide
      elseif vertical then                 -- ceiling: drop
        impact(p, q.x, q.y - 8, q.dir)
        q.vy, q.vx = X.ceiling_drop, q.vx * X.slide
      else                                 -- wall: fall back a little
        impact(p, q.x + (q.vx > 0 and 8 or -8), q.y, q.dir)
        q.vx, q.vy = q.vx * X.wall_back, math.max(q.vy, 0)
      end
      q.fading, q.t = true, 0
      return true
    end
  end
  q.x, q.y = nx, ny
  q.vy = q.vy + X.gravity
  q.rot = q.rot + q.dir * X.spin
  if p.is_local and q.power then   -- (each enemy once a repeat window: the classic axe passes through)
    hod.strike{owner = p, x = q.x, y = q.y, hw = X.hit_half, hh = X.hit_half, power = q.power, elements = EL.ascia,
               life = 1 / 30, key = 1, ["repeat"] = X.repeat_seconds}
  end
  return q.t < X.ticks
end
local function step_spark(p, s, q)
  q.t = q.t + 1
  return q.t < 4 * X.spark_step
end

-- ---- Scutum: up while its slot's button is held ------------------------------------------------------------------
local function scutum_slot(p)
  local held, found = p.held or 0, nil
  for _, k in ipairs({"main_hand", "off_hand"}) do
    if hod.get(p, "equip." .. k) == ITEM.scutum and (found == nil or held & BTN[k] ~= 0) then found = k end
  end
  return found
end
hod.on("cast", function(p, e)
  note("scutum cast", "scutum cast: alive %s, at %s %s, centre_up %s", tostring(p.alive), tostring(p.x), tostring(p.y), tostring(CU))
  if not p.alive then return "handled" end
  local s = state(p)
  if s.scutum then s.scutum.t = 0 else s.scutum = {t = 0, sent = nil, resend = 0} end
  return "handled"
end, {filter = {item = ITEM.scutum}})
hod.net.on("scutum", function(sender, value)
  if sender and not sender.is_local then remote_up[sender] = value == 1 end
end)
local function step_scutum(p, s, sh, dt)
  sh.t = sh.t + 1
  local up
  if p.is_local then
    local slot = scutum_slot(p)
    up = slot ~= nil and (p.held or 0) & BTN[slot] ~= 0
  else
    up = remote_up[p] == true
  end
  local keep = sh.t < SC.max_ticks and (up or sh.t < SC.min_ticks)
  if p.is_local then
    local want = keep and 1 or 0
    sh.resend = sh.resend - 1 / 60
    if want ~= sh.sent or (keep and sh.resend <= 0) then
      if hod.net.send(p, "scutum", want) then sh.sent, sh.resend = want, SC.resend_seconds end
    end
    if keep then
      -- (the call measures from her position, 1 px under feet_y; block_dy is from her body's centre, as the test build's guard)
      local centre = finite(p.y) and finite(p.feet_y) and p.y - (p.feet_y + 1) or -22
      hod.clear_enemy_shots(p, SC.block_radius, dir_of(p) * SC.forward, math.floor(centre + SC.block_dy + 0.5))
    end
  end
  return keep
end

-- ---- Umbra: OoE's soul (020755C0): brakes and curls up, then zooms at the nearest enemy ---------------------------
hod.on("cast", function(p, e)
  if not p.alive or not finite(p.x) then return "handled" end
  local d = dir_of(p)
  local x, y = p.x + d * U.hand_forward, p.y - CU
  local ax, ay = x + d * U.ahead, y
  local foe, ex, ey = hod.nearest_enemy(x, y, U.seek_range)
  add(p, {k = "soul", t = 0, zoom = false, summoning = true, dir = d, x = x, y = y, heading = d > 0 and 0 or PI,
          speed = 3.0 * U.speed_scale, rate = 0, rate_top = false, ax = ax, ay = ay,
          tx = foe and ex or ax, ty = (foe and ey or ay) - U.raise, hx = {}, hy = {},
          power = power_of(p, e.level, "umbra")})
  return "handled"
end, {filter = {item = ITEM.umbra}})

local function step_soul(p, s, q)
  q.t = q.t + 1
  if q.summoning then
    if q.t >= U.summon_ticks then q.summoning, q.t = false, 0 end
    return true
  end
  local scale = U.speed_scale
  if not q.zoom then                       -- OoE phase 0: brake, turn faster
    q.speed = q.speed * 0.96
    if q.speed < 0.5 * scale then
      q.rate, q.zoom = q.rate / 16, true
      local e, ex, ey = hod.nearest_enemy(q.x, q.y, U.seek_range)
      q.tx, q.ty = e and ex or q.ax, e and ey or q.ay
    end
    q.rate = q.rate + 0x10 * ANGLE
  else                                     -- phase 1: zoom to the point
    if not q.rate_top then
      q.rate = q.rate + 0x10 * ANGLE
      if q.rate > 0x555 * ANGLE then q.rate_top = true end
    else
      q.rate = q.rate * 0.98
    end
    if q.speed < 5.0 * scale then q.speed = q.speed * 1.08 end
  end
  local want = math.atan(q.ty - q.y, q.tx - q.x)
  q.heading = wrap(q.heading + hod.clamp(wrap(want - q.heading), -q.rate, q.rate))
  q.x, q.y = q.x + math.cos(q.heading) * q.speed, q.y + math.sin(q.heading) * q.speed
  table.insert(q.hx, 1, q.x)
  table.insert(q.hy, 1, q.y)
  if #q.hx > 64 then q.hx[65], q.hy[65] = nil, nil end
  if p.is_local and q.power then   -- (passes through: each enemy once a repeat window while it touches)
    hod.strike{owner = p, x = q.x, y = q.y, hw = U.hit_hw, hh = U.hit_hh, power = q.power, elements = EL.umbra,
               life = 1 / 30, key = 2, ["repeat"] = U.repeat_seconds}
  end
  local cx, cy = p.x or q.x, (p.y or q.y) - CU
  return q.t < U.max_ticks and math.sqrt((q.x - cx) ^ 2 + (q.y - cy) ^ 2) <= U.leave_range
end

-- ---- Cubus: OoE ram10 (0 the block, 0-6 crumble, 14-20 the flash it forms from), as Dana's module --------------
-- Phases: "form" (the flash, in front of her), "fall" (to a floor or a landed block; hits what it falls on),
-- "stay" (solid; falls again, keeping its time, if what holds it goes), "crumble".
local TILE, HALF = 16, 8
local cubes = {}       -- every Cubus block on this machine, any owner (they stack on each other)

local function cube_below(self, x, bottom)
  for _, b in ipairs(cubes) do
    if b ~= self and b.ph == "stay" and math.abs(b.x - x) < TILE then
      local top = b.y - HALF
      if bottom >= top and bottom <= top + TILE then return top end
    end
  end
  return nil
end
-- (one 16 x 16 cell, [x - 8, x + 8) x [y - 8, y + 8): the block's centre is snapped to the grid on both axes, x at
-- the cast and y on landing, as the behaviour API spec's Cubus note says. A block that rests 8 px into a cell (on a
-- half ledge 0x21 / 0x31, or on such a block) is b.half: solid as the bottom half (0x33) of the cell above, flush with
-- its drawn top, when the proxy has hod.solid_box's "bottom" shape. An older proxy makes the whole cell, so the first
-- such cell is read back once: without the shape, blocks keep to whole cells (8 px up on a half ledge).)
local HALF_CELLS = nil   -- (nil: not known yet; true: bottom halves work; false: whole cells only)
local function cube_box(b)
  if b.half then return b.x - HALF, b.y - TILE, b.x + HALF, b.y end
  return b.x - HALF, b.y - HALF, b.x + HALF, b.y + HALF
end
local function cube_solid_on(p, b)
  if b.cell or not hod.solid_box then return end
  local x0, y0, x1, y1 = cube_box(b)
  local ticks = math.min(3600, math.max(1, CB.stay_ticks - b.stayed))
  local ok, n = pcall(hod.solid_box, p, x0, y0, x1, y1, ticks, b.half and "bottom" or nil)
  b.cell = (ok and (n or 0) > 0) or nil
  if b.cell and b.half and HALF_CELLS == nil and hod.cell then
    local code = hod.cell(b.x, b.y - 4)
    if code == 0x33 then HALF_CELLS = true elseif code == 0x03 then HALF_CELLS = false end
    note("cubus half", "cubus: half cells %s (cell read 0x%02X)", tostring(HALF_CELLS), code or 0)
  end
  if b.half and HALF_CELLS == false then   -- (the whole cell was made: the block sits in it, 8 px up)
    b.half, b.y = false, b.y - HALF
  end
end
local function cube_solid_off(p, b)
  if b.cell and hod.solid_clear then pcall(hod.solid_clear, p, cube_box(b)) end
  b.cell = nil
end
local function cube_drop(b)
  for i, c in ipairs(cubes) do if c == b then table.remove(cubes, i) return end end
end

hod.on("cast", function(p, e)
  if not p.alive or not finite(p.x) then return "handled" end
  local s, n = state(p), 0
  for _, q in ipairs(s.shots) do if q.k == "cube" then n = n + 1 end end
  if n >= CB.max_blocks then return "handled" end   -- (the cells are shared: at most 64 for the whole mod)
  local d = dir_of(p)
  local x = p.x + d * CB.forward
  local b = {k = "cube", ph = "form", t = 0, dir = d, x = math.floor(x / TILE) * TILE + HALF, y = p.y - CU - CB.up,
             vy = 0, stayed = 0, power = power_of(p, e.level, "cubus")}
  cubes[#cubes + 1] = b
  add(p, b)
  return "handled"
end, {filter = {item = ITEM.cubus}})

-- Ground under a landed block. Its cell is snapped onto the grid, but a stock ledge can have its top inside the cell
-- below (half-height platforms 0x21/0x31 at row 8, slopes), so the whole cell under it is probed, not just its top row.
local function cube_ground(b)
  local bottom = b.y + HALF
  if cube_below(b, b.x, bottom + 1) then return true end
  for dy = 1, TILE - 1 do   -- (not the next cell down: an empty cell under it is no ground)
    if solid(b.x, bottom + dy) then return true end
  end
  return false
end
local function step_cube(p, s, b)
  b.t = b.t + 1
  if b.ph == "form" then
    if b.t >= CB.form_ticks then b.ph, b.t, b.vy = "fall", 0, 0 end
  elseif b.ph == "fall" then
    if b.settled then   -- (a block that has landed keeps using its time while it falls again)
      b.stayed = b.stayed + 1
      if b.stayed >= CB.stay_ticks then b.ph, b.t = "crumble", 0 return true end
    end
    b.vy = math.min(b.vy + CB.gravity, CB.max_fall)
    local landed, surface = false, nil
    for _ = 1, math.max(1, math.ceil(b.vy)) do
      local top = cube_below(b, b.x, b.y + HALF + 1)
      if top then surface, landed = top, true break end
      if solid(b.x, b.y + HALF + 1) then surface, landed = b.y + HALF + 1, true break end
      b.y = b.y + 1
    end
    if p.is_local and b.power then   -- (falling onto an enemy hits it: each enemy once in 2 s)
      hod.strike{owner = p, x = b.x, y = b.y, hw = HALF, hh = HALF, power = b.power, elements = EL.cubus,
                 life = 1 / 30, key = 3, ["repeat"] = 2}   -- (2 s, the engine's most)
    end
    if landed then
      b.ph, b.t, b.settled = "stay", 0, true
      -- (its bottom onto the grid, or onto a cell's middle when half cells may work: one cell, not two)
      local step = HALF_CELLS == false and TILE or HALF
      local bottom = math.floor(surface / step) * step
      b.y, b.half = bottom - HALF, bottom % TILE ~= 0
      cube_solid_on(p, b)
    elseif b.t >= CB.max_fall_ticks then   -- (fell out of the stage: nothing to land on)
      b.ph, b.t = "crumble", 0
    end
  elseif b.ph == "stay" then
    b.stayed = b.stayed + 1
    -- (the points tested are in the cell under the block, never in its own solid cell)
    if not cube_ground(b) then
      cube_solid_off(p, b)
      b.ph, b.t, b.vy = "fall", 0, 0     -- (falls again and keeps the time it has stayed)
    elseif b.stayed >= CB.stay_ticks then
      cube_solid_off(p, b)
      b.ph, b.t = "crumble", 0
    end
  elseif b.t >= CB.crumble_ticks then
    cube_drop(b)
    return false
  end
  return true
end
local function cube_frame(b)
  if b.ph == "form" then return 14 + math.min(6, b.t // CB.frame_ticks) end
  if b.ph == "crumble" then return math.min(6, b.t // CB.frame_ticks) end
  return 0
end

-- ---- every frame of a player: their glyphs step in 60 Hz ticks, then draw ----------------------------------------
local STEP = {bow = step_bow, arrow = step_arrow, axe = step_axe, spark = step_spark, soul = step_soul,
              cube = step_cube}

local function draw(p, s)
  for _, q in ipairs(s.shots) do
    if q.k == "bow" or q.k == "axe" then note("draw " .. q.k, "drawing %s at %s %s, art ready: %s", q.k, tostring(q.x),
      tostring(q.y), tostring(hod.sprite_ready(q.k == "bow" and ART.arcus or ART.ascia))) end
  end
  for _, q in ipairs(s.shots) do
    local flip = q.dir < 0
    if q.k == "bow" and hod.sprite_ready(ART.arcus) then
      hod.draw(ART.arcus, bow_frame(q.t), q.x, q.y, {flip = flip})
    elseif q.k == "arrow" and hod.sprite_ready(ART.arcus) then
      hod.draw(ART.arcus, ARROW_FRAME, q.x, q.y, {flip = flip})
    elseif q.k == "axe" and hod.sprite_ready(ART.ascia) then
      if not q.fading or (q.t // 2) % 2 == 0 then draw_turned(ART.ascia, AXE_FRAME, q.x, q.y, q.rot, flip) end
    elseif q.k == "spark" and hod.sprite_ready(ART.spark) then
      hod.draw(ART.spark, math.min(3, q.t // X.spark_step), q.x, q.y, {flip = flip, blend = "add"})
    elseif q.k == "soul" and hod.sprite_ready(ART.umbra) then
      if q.summoning then
        hod.draw(ART.umbra, UMBRA_SWIRL, q.x, q.y, {flip = flip})
      else
        local n = #q.hx
        local back = math.min(n, U.trail_back + 1)
        local dx, dy = q.x - (q.hx[back] or q.x), q.y - (q.hy[back] or q.y)
        local len = math.sqrt(dx * dx + dy * dy)
        local along = len > 0.5 and math.atan(dy, dx) or q.heading
        local stretch = hod.clamp(0.7 + 0.3 * len / U.art_trail, 0.6, 1.6)
        draw_turned(ART.umbra, UMBRA_FLY[(q.t // 4) % 6 + 1], q.x, q.y, along, false, stretch)
      end
    elseif q.k == "cube" then
      local ready = hod.sprite_ready(ART.cubus)
      note("cubus art " .. tostring(hod.stage and hod.stage()), "cubus on %s: art ready %s, phase %s, frame %d, at %s %s",
        tostring(hod.stage and hod.stage()), tostring(ready), q.ph, cube_frame(q), tostring(q.x), tostring(q.y))
      if ready then hod.draw(ART.cubus, cube_frame(q), q.x, q.y) end
    end
  end
  local sh = s.scutum
  if sh and hod.sprite_ready(ART.scutum) and finite(p.x) then
    local d = dir_of(p)
    hod.draw(ART.scutum, SCUTUM_FRAME, p.x + d * SC.forward, p.y + SC.dy, {flip = d < 0})
  end
end

hod.on("frame", function(p, dt)
  local s = players[p]
  if not s then return end
  if not p.alive then
    for _, q in ipairs(s.shots) do if q.k == "cube" then cube_solid_off(p, q) cube_drop(q) end end
    players[p] = nil
    return
  end
  if dt > 0 and dt < 0.25 then
    s.acc = math.min(s.acc + dt * 60, 4)
    while s.acc >= 1 do
      s.acc = s.acc - 1
      local keep = {}
      for _, q in ipairs(s.shots) do
        if STEP[q.k](p, s, q) then keep[#keep + 1] = q end
      end
      s.shots = keep
      if s.scutum and not step_scutum(p, s, s.scutum) then s.scutum = nil end
    end
  end
  draw(p, s)
  if #s.shots == 0 and not s.scutum then players[p] = nil end
end, {filter = {player = true}})

hod.on("stage_end", function() players, remote_up, cubes = {}, {}, {} end)   -- (the engine frees the cells)
