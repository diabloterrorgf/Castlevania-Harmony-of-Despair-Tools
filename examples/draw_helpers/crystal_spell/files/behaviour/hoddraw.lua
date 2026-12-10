-- hoddraw.lua: drawing helpers for behaviour mods, 2D and 3D, on the API's own hod.draw / hod.draw_quads (no proxy
-- change). Copy this file into your mod as files/behaviour/hoddraw.lua, list it as a script ({"id": "hoddraw", "lua":
-- "files/behaviour/hoddraw.lua"}) and load it at the top of your main script: local D = require("hoddraw").
-- Reference and how-to: examples/draw_helpers/README.md (and docs/HODMOD_REFERENCE_FOR_AI.md "Drawing helpers").
--
-- The rules it works inside (BEHAVIOUR_API_SPEC.md §5.7, bh_draw_api.h):
--   * hod.draw_quads draws quads of ONE sprite frame: 4 vertices each, in order top-left, top-right, bottom-right,
--     bottom-left (any convex quad; a triangle is a quad with its last corner repeated); x/y stage pixels; u/v 0..1
--     across the frame (outside 0..1 is refused, so this file clamps); color 0xAARRGGBB.
--   * 2048 quad corners and 512 draws a frame in a player's draw list. Everything here counts against one shared
--     budget (D.frame()), cuts detail when it would go over, and says so in the mod log.
--   * Draws only from a player's own update (after_update, frame, tick ...). No depth buffer: one depth for a whole
--     draw_quads call, so a 3D mesh is drawn back to front (painter's order); textures are affine (no perspective
--     correction), so big faces are split into smaller ones.
--   * Lua budget: 200,000 instructions a handler call, 1,000,000 a mod a frame. The example spell costs about 80,000
--     instructions a frame (README.md "Cost"); hoddraw.h (C, for WebAssembly) does the same work for far less.
-- All colours are 0xAARRGGBB integers (D.rgb(0xRRGGBB, alpha) makes one). Angles are radians.

local D = {}
D.VERSION = 1
D.MAX_VERTS = 2048        -- (quad corners a frame in a player's draw list)
D.MAX_DRAWS = 512         -- (draws a frame in a player's draw list: each draw_quads call, each hod.draw)

local floor, ceil, sqrt, sin, cos, abs, pi = math.floor, math.ceil, math.sqrt, math.sin, math.cos, math.abs, math.pi
local min, max, atan = math.min, math.max, math.atan
local TAU = 2 * pi

-- ================================================================================================ numbers, colours

function D.clamp(x, a, b) if x < a then return a elseif x > b then return b end return x end
function D.lerp(a, b, t) return a + (b - a) * t end
function D.smoothstep(a, b, x)
  local t = (x - a) / (b - a)
  if t < 0 then t = 0 elseif t > 1 then t = 1 end
  return t * t * (3 - 2 * t)
end

local function c255(x)
  if x ~= x then return 0 end   -- (NaN)
  x = floor(x + 0.5)
  if x < 0 then return 0 elseif x > 255 then return 255 end
  return x
end
D.c255 = c255

-- argb(a, r, g, b): each 0-255 (rounded, clamped)
function D.argb(a, r, g, b) return (c255(a) << 24) | (c255(r) << 16) | (c255(g) << 8) | c255(b) end
-- rgb(0xRRGGBB [, alpha 0..1 = 1])
function D.rgb(rgbv, alpha) return (c255((alpha or 1) * 255) << 24) | (floor(rgbv) & 0xFFFFFF) end
-- the four channels of a colour
function D.channels(c) return c >> 24 & 255, c >> 16 & 255, c >> 8 & 255, c & 255 end

local function lerp_color(c1, c2, t)
  if c1 == c2 then return c1 end
  if t <= 0 then return c1 elseif t >= 1 then return c2 end
  local a1, r1, g1, b1 = c1 >> 24 & 255, c1 >> 16 & 255, c1 >> 8 & 255, c1 & 255
  local a2, r2, g2, b2 = c2 >> 24 & 255, c2 >> 16 & 255, c2 >> 8 & 255, c2 & 255
  return (floor(a1 + (a2 - a1) * t + 0.5) << 24) | (floor(r1 + (r2 - r1) * t + 0.5) << 16) |
         (floor(g1 + (g2 - g1) * t + 0.5) << 8) | floor(b1 + (b2 - b1) * t + 0.5)
end
D.lerp_color = lerp_color

-- the colour's red, green and blue times k (alpha kept): shading
local function shade(c, k)
  if k == 1 then return c end
  return (c & 0xFF000000) | (c255((c >> 16 & 255) * k) << 16) | (c255((c >> 8 & 255) * k) << 8) | c255((c & 255) * k)
end
D.shade = shade
-- the colour's alpha times k
local function fade(c, k)
  if k >= 1 then return c end
  return (c255((c >> 24 & 255) * k) << 24) | (c & 0xFFFFFF)
end
D.fade = fade
-- tint_of(color) -> 0xRRGGBB, opacity share: a colour split for hod.draw (its tint takes 0xRRGGBB only; anything over
-- 0xFFFFFF is an error that turns the mod off). The alpha byte becomes an opacity share (multiplied into the draw's
-- opacity); alpha 0, as in a plain 0xRRGGBB, counts as opaque, so RGB colours stay visible.
local function tint_of(c)
  c = floor(c) & 0xFFFFFFFF
  local a = c >> 24
  return c & 0xFFFFFF, a == 0 and 1 or a / 255
end
D.tint_of = tint_of

-- ================================================================================================ easing and tweens

local E = {}
D.ease = E
function E.linear(t) return t end
function E.in_quad(t) return t * t end
function E.out_quad(t) return t * (2 - t) end
function E.in_out_quad(t) if t < .5 then return 2 * t * t end return -1 + (4 - 2 * t) * t end
function E.in_cubic(t) return t * t * t end
function E.out_cubic(t) t = t - 1 return t * t * t + 1 end
function E.in_out_cubic(t) if t < .5 then return 4 * t * t * t end t = 2 * t - 2 return t * t * t / 2 + 1 end
function E.in_sine(t) return 1 - cos(t * pi / 2) end
function E.out_sine(t) return sin(t * pi / 2) end
function E.in_out_sine(t) return (1 - cos(pi * t)) / 2 end
function E.in_expo(t) if t <= 0 then return 0 end return 2 ^ (10 * t - 10) end
function E.out_expo(t) if t >= 1 then return 1 end return 1 - 2 ^ (-10 * t) end
function E.out_back(t) local c = 1.70158 t = t - 1 return 1 + (c + 1) * t * t * t + c * t * t end
function E.in_back(t) local c = 1.70158 return (c + 1) * t * t * t - c * t * t end
function E.out_elastic(t)
  if t <= 0 then return 0 elseif t >= 1 then return 1 end
  return 2 ^ (-10 * t) * sin((t * 10 - 0.75) * TAU / 3) + 1
end
function E.out_bounce(t)
  local n, d = 7.5625, 2.75
  if t < 1 / d then return n * t * t
  elseif t < 2 / d then t = t - 1.5 / d return n * t * t + .75
  elseif t < 2.5 / d then t = t - 2.25 / d return n * t * t + .9375 end
  t = t - 2.625 / d
  return n * t * t + .984375
end

local Tween = {}
Tween.__index = Tween
-- D.tween{from = 0, to = 1, time = 1 (seconds), ease = "out_cubic" | function, delay = 0, loop = false, yoyo = false}
-- tw:update(dt) -> value (also tw.value); tw.done once a non-looping tween ends; tw:reset()
function D.tween(o)
  local e = o.ease or "linear"
  if type(e) == "string" then e = E[e] or error("hoddraw: no ease " .. e) end
  local t = setmetatable({from = o.from or 0, to = o.to or 1, time = max(o.time or 1, 1e-6), ease = e,
                          delay = o.delay or 0, loop = o.loop or false, yoyo = o.yoyo or false}, Tween)
  t:reset()
  return t
end
function Tween:reset() self.t, self.done, self.value = -self.delay, false, self.from end
function Tween:update(dt)
  self.t = self.t + (dt or 1 / 60)
  local k = self.t / self.time
  if k < 0 then k = 0 end
  if self.loop then
    if self.yoyo then k = k % 2 if k > 1 then k = 2 - k end else k = k % 1 end
  elseif k >= 1 then
    k, self.done = 1, true
  end
  self.value = self.from + (self.to - self.from) * self.ease(k)
  return self.value
end

-- ================================================================================================ random (math.random is not in the sandbox)

local Rng = {}
Rng.__index = Rng
-- D.rng(seed) -> r: r:next() in [0, 1), r:range(a, b), r:int(a, b). xorshift32: the same seed, the same numbers.
function D.rng(seed)
  local s = floor(seed or 1) & 0xFFFFFFFF
  if s == 0 then s = 0x9E3779B9 end
  return setmetatable({s = s}, Rng)
end
function Rng:next()
  local x = self.s
  x = x ~ ((x << 13) & 0xFFFFFFFF)
  x = x ~ (x >> 17)
  x = x ~ ((x << 5) & 0xFFFFFFFF)
  self.s = x
  return x / 4294967296.0
end
function Rng:range(a, b) return a + (b - a) * self:next() end
function Rng:int(a, b) return a + floor((b - a + 1) * self:next()) end
local RNG = D.rng(12345)   -- (the default for the particle system)

-- ================================================================================================ the frame budget

-- One budget for everything this file draws in a frame: D.frame() at the start of each drawing handler call (a
-- player's draw list is filled per player update). A quad that would pass the limit is cut (not drawn) and counted;
-- the next D.frame() then lowers D.detail (the share of the asked-for segments that shapes use, 0.25..1) and logs
-- it once in a while; a frame well under the limit raises it again.
local B = {limit = 2000, used = 0, draws = 0, draw_limit = 480, cut = 0, cut_total = 0, detail = 1, frames = 0,
           logged_at = -100000, quiet = false}
D.budget = B

-- D.frame{limit = 2000 (vertices, at most 2048), draws = 480, quiet = false} ; returns the budget table
function D.frame(o)
  B.frames = B.frames + 1
  if B.cut > 0 then
    B.detail = max(0.25, B.detail * 0.7)
    if not B.quiet and B.frames - B.logged_at >= 600 then
      B.logged_at = B.frames
      if hod and hod.log then
        hod.log("warn", string.format("hoddraw: over the vertex budget (%d): %d quads cut last frame; detail now %.2f",
                                      B.limit, B.cut, B.detail))
      end
    end
  elseif B.used < B.limit * 0.6 and B.detail < 1 then
    B.detail = min(1, B.detail + 0.02)
  end
  if o then
    if o.limit and o.limit == o.limit then B.limit = min(D.MAX_VERTS, max(4, floor(o.limit))) end
    if o.draws and o.draws == o.draws then B.draw_limit = min(D.MAX_DRAWS, max(1, floor(o.draws))) end
    if o.quiet ~= nil then B.quiet = o.quiet end
  end
  B.used, B.draws, B.cut = 0, 0, 0
  return B
end
function D.remaining() return B.limit - B.used end
function D.stats() return {used = B.used, limit = B.limit, draws = B.draws, cut = B.cut, cut_total = B.cut_total,
                          detail = B.detail} end
-- segments for a round shape of radius r (more for bigger ones, times D.detail), even, 6..max_seg (64)
function D.segments(r, max_seg)
  if r ~= r then r = 1 end   -- (NaN)
  local n = floor(sqrt(max(r, 1)) * 4 * B.detail)
  n = max(6, min(max_seg or 64, n))
  return n + (n & 1)
end
local function take_draw()
  if B.draws >= B.draw_limit then B.cut = B.cut + 1 B.cut_total = B.cut_total + 1 return false end
  B.draws = B.draws + 1
  return true
end

-- one hod.draw call (a sprite quad, 4 corners): a draw and 4 vertices of the frame's budget, or false (counted as cut)
-- when either is spent; nothing is spent then
local function take_quad_draw()
  if B.draws >= B.draw_limit or B.limit - B.used < 4 then
    B.cut = B.cut + 1 B.cut_total = B.cut_total + 1
    return false
  end
  B.draws = B.draws + 1
  B.used = B.used + 4
  return true
end

-- ================================================================================================ batches

-- A batch collects quads of one sprite frame with one set of draw options, then draws them with ONE hod.draw_quads
-- call (b:flush()). D.batch(sprite, frame [, opts]): opts blend ("alpha" | "add"), layer, list, depth, palette,
-- palette_of, relative (hod.draw_quads' own options), uv = {u0, v0, u1, v1}: the part of the frame the shapes
-- map their texture onto (default the whole frame), and size = quads to make room for now (make batches at load
-- with the size they will use: a new vertex table costs about 40 instructions the first time, in the handler that
-- first needs it).
local Batch = {}
Batch.__index = Batch
local DRAW_KEYS = {"blend", "layer", "list", "depth", "palette", "palette_of", "relative"}

function D.batch(sprite, frame, o)
  o = o or {}
  local uv = o.uv or {0, 0, 1, 1}
  -- V is the vertex list hod.draw_quads reads and also the pool of vertex tables, reused frame to frame: n are in
  -- use, hw exist (the ones past n are taken out only while the batch is drawn)
  local b = setmetatable({sprite = sprite, frame = frame or 0, n = 0, hw = 0, V = {}, T = {},
                          u0 = uv[1], v0 = uv[2], us = uv[3] - uv[1], vs = uv[4] - uv[2]}, Batch)
  b.remap = not (b.u0 == 0 and b.v0 == 0 and b.us == 1 and b.vs == 1)
  local pre = min(floor(o.size or 0), D.MAX_VERTS // 4) * 4
  for i = 1, pre do b.V[i] = {0, 0, 0, 0, 0} end
  b.hw = pre
  local args = {source = {sprite, frame or 0}, verts = b.V}
  for _, k in ipairs(DRAW_KEYS) do if o[k] ~= nil then args[k] = o[k] end end
  b.args = args
  return b
end

-- one vertex: the frame's local u/v (0..1) -> the batch's uv part, clamped to 0..1 (draw_quads refuses others)
local function push(b, x, y, u, v, c)
  local n = b.n + 1
  b.n = n
  local V = b.V
  local t = V[n]
  if not t then t = {0, 0, 0, 0, 0} V[n] = t b.hw = n end
  if b.remap then u, v = b.u0 + u * b.us, b.v0 + v * b.vs end
  if u < 0 then u = 0 elseif u > 1 then u = 1 end
  if v < 0 then v = 0 elseif v > 1 then v = 1 end
  t[1] = x t[2] = y t[3] = u t[4] = v t[5] = c
end
-- four vertices (one quad) in one call: the hot path (about 20 instructions a vertex)
local function push4(b, x1, y1, u1, v1, c1, x2, y2, u2, v2, c2, x3, y3, u3, v3, c3, x4, y4, u4, v4, c4)
  local n = b.n
  local V = b.V
  if n + 4 > b.hw then
    for i = b.hw + 1, n + 4 do V[i] = {0, 0, 0, 0, 0} end
    b.hw = n + 4
  end
  if b.remap then
    local u0, v0, us, vs = b.u0, b.v0, b.us, b.vs
    u1, v1, u2, v2, u3, v3, u4, v4 = u0 + u1 * us, v0 + v1 * vs, u0 + u2 * us, v0 + v2 * vs,
                                     u0 + u3 * us, v0 + v3 * vs, u0 + u4 * us, v0 + v4 * vs
  end
  if u1 < 0 then u1 = 0 elseif u1 > 1 then u1 = 1 end
  if v1 < 0 then v1 = 0 elseif v1 > 1 then v1 = 1 end
  if u2 < 0 then u2 = 0 elseif u2 > 1 then u2 = 1 end
  if v2 < 0 then v2 = 0 elseif v2 > 1 then v2 = 1 end
  if u3 < 0 then u3 = 0 elseif u3 > 1 then u3 = 1 end
  if v3 < 0 then v3 = 0 elseif v3 > 1 then v3 = 1 end
  if u4 < 0 then u4 = 0 elseif u4 > 1 then u4 = 1 end
  if v4 < 0 then v4 = 0 elseif v4 > 1 then v4 = 1 end
  local t = V[n + 1]
  t[1] = x1 t[2] = y1 t[3] = u1 t[4] = v1 t[5] = c1
  t = V[n + 2]
  t[1] = x2 t[2] = y2 t[3] = u2 t[4] = v2 t[5] = c2
  t = V[n + 3]
  t[1] = x3 t[2] = y3 t[3] = u3 t[4] = v3 t[5] = c3
  t = V[n + 4]
  t[1] = x4 t[2] = y4 t[3] = u4 t[4] = v4 t[5] = c4
  b.n = n + 4
end

-- room for k more quads in the frame budget (each 4 corners); counts the ones that don't fit as cut
local function reserve(k)
  if not (k > 0) then return 0 end   -- (also NaN)
  local room = (B.limit - B.used) // 4
  if k <= room then B.used = B.used + 4 * k return k end
  if room < 0 then room = 0 end
  B.used = B.used + 4 * room
  B.cut, B.cut_total = B.cut + (k - room), B.cut_total + (k - room)
  return room
end
D.reserve = reserve

-- b:quad(x1, y1, u1, v1, c1,  x2, y2, u2, v2, c2,  x3 ..., x4, y4, u4, v4, c4) -> true, or false when the budget is
-- spent. Corners in drawing order (top-left, top-right, bottom-right, bottom-left for an upright quad); u/v the
-- local 0..1 texture coordinates.
function Batch:quad(x1, y1, u1, v1, c1, x2, y2, u2, v2, c2, x3, y3, u3, v3, c3, x4, y4, u4, v4, c4)
  if reserve(1) == 0 then return false end
  push4(self, x1, y1, u1, v1, c1,
        x2, y2, u2, v2, c2,
        x3, y3, u3, v3, c3,
        x4, y4, u4, v4, c4)
  return true
end
-- b:tri(...three corners...): a quad with its last corner repeated
function Batch:tri(x1, y1, u1, v1, c1, x2, y2, u2, v2, c2, x3, y3, u3, v3, c3)
  if reserve(1) == 0 then return false end
  push4(self, x1, y1, u1, v1, c1,
        x2, y2, u2, v2, c2,
        x3, y3, u3, v3, c3,
        x3, y3, u3, v3, c3)
  return true
end
-- the quads drawn so far (since the last flush)
function Batch:count() return self.n // 4 end
-- forget the quads without drawing them (their budget stays spent this frame)
function Batch:clear() self.n = 0 end
-- draws the batch with one hod.draw_quads call and empties it -> true when drawn (false: empty, the draw list was
-- full, or the draw count is spent)
function Batch:flush()
  local n = self.n
  if n == 0 then return false end
  local ok = false
  if take_draw() then
    local V, T, hw = self.V, self.T, self.hw
    for i = n + 1, hw do T[i] = V[i] V[i] = nil end
    ok = hod.draw_quads(self.args)
    for i = n + 1, hw do V[i] = T[i] T[i] = nil end
  end
  self.n = 0
  return ok
end

-- ================================================================================================ 2D shapes

-- b:rect(x0, y0, x1, y1, color) / b:rect_gradient(x0, y0, x1, y1, top_left, top_right, bottom_right, bottom_left)
function Batch:rect(x0, y0, x1, y1, c)
  return self:quad(x0, y0, 0, 0, c, x1, y0, 1, 0, c, x1, y1, 1, 1, c, x0, y1, 0, 1, c)
end
function Batch:rect_gradient(x0, y0, x1, y1, c1, c2, c3, c4)
  return self:quad(x0, y0, 0, 0, c1, x1, y0, 1, 0, c2, x1, y1, 1, 1, c3, x0, y1, 0, 1, c4)
end

-- b:line(x1, y1, x2, y2, width, color [, color2]): a straight band, color at the start, color2 at the end
function Batch:line(x1, y1, x2, y2, w, c1, c2)
  c2 = c2 or c1
  local dx, dy = x2 - x1, y2 - y1
  local len = sqrt(dx * dx + dy * dy)
  if not (len > 1e-9) then return true end   -- (a zero or NaN length)
  local nx, ny = -dy / len * w * .5, dx / len * w * .5
  return self:quad(x1 - nx, y1 - ny, 0, 0, c1, x2 - nx, y2 - ny, 1, 0, c2, x2 + nx, y2 + ny, 1, 1, c2,
                   x1 + nx, y1 + ny, 0, 1, c1)
end

-- b:beam(x1, y1, x2, y2, width, core, edge [, u0, u1]): a band whose middle is core and both edges edge (alpha 0 for a
-- soft beam): two quads. The texture runs u0..u1 (default 0..1) along it, v across.
function Batch:beam(x1, y1, x2, y2, w, core, edge, u0, u1)
  local dx, dy = x2 - x1, y2 - y1
  local len = sqrt(dx * dx + dy * dy)
  if not (len > 1e-9) then return true end   -- (a zero or NaN length)
  u0, u1 = u0 or 0, u1 or 1
  local nx, ny = -dy / len * w * .5, dx / len * w * .5
  -- both quads or neither: reserve(2) with room for one would spend that one and leave half a beam
  if (B.limit - B.used) // 4 < 2 then
    B.cut, B.cut_total = B.cut + 2, B.cut_total + 2
    return false
  end
  B.used = B.used + 8
  push4(self, x1 - nx, y1 - ny, u0, 0, edge,
        x2 - nx, y2 - ny, u1, 0, edge,
        x2, y2, u1, .5, core,
        x1, y1, u0, .5, core)
  push4(self, x1, y1, u0, .5, core,
        x2, y2, u1, .5, core,
        x2 + nx, y2 + ny, u1, 1, edge,
        x1 + nx, y1 + ny, u0, 1, edge)
  return true
end

-- b:circle(cx, cy, r, color [, {center = color, segments = n, angle = rotation of the texture}]): a filled disc, the
-- texture's centre on the disc's centre (a radial gradient with center = another colour). 2 segments a quad.
function Batch:circle(cx, cy, r, c, o)
  local cc, n, rot = c, nil, 0
  if o then cc, n, rot = o.center or c, o.segments, o.angle or 0 end
  n = n or D.segments(r)
  n = n + (n & 1)
  local step = TAU / n
  local k = reserve(n // 2)
  for q = 0, k - 1 do
    local a0 = q * 2 * step
    local c0, s0 = cos(a0), sin(a0)
    local c1, s1 = cos(a0 + step), sin(a0 + step)
    local c2, s2 = cos(a0 + 2 * step), sin(a0 + 2 * step)
    local t0, t1, t2 = a0 + rot, a0 + step + rot, a0 + 2 * step + rot
    push4(self, cx, cy, .5, .5, cc,
          cx + c0 * r, cy + s0 * r, .5 + cos(t0) * .5, .5 + sin(t0) * .5, c,
          cx + c1 * r, cy + s1 * r, .5 + cos(t1) * .5, .5 + sin(t1) * .5, c,
          cx + c2 * r, cy + s2 * r, .5 + cos(t2) * .5, .5 + sin(t2) * .5, c)
  end
  return k == n // 2
end
-- b:glow(cx, cy, r, color): a soft round glow (the colour in the middle, alpha 0 at the edge); best in an "add" batch
function Batch:glow(cx, cy, r, c, o)
  return self:circle(cx, cy, r, c & 0xFFFFFF, {center = c, segments = o and o.segments})
end

-- b:ring(cx, cy, r_in, r_out, color_in [, color_out [, {a0, a1, segments, uv = "around" | "radial"}]]): a ring, or with
-- a0..a1 an arc of it (a0 < a1, radians, 0 = right, growing clockwise on screen). uv "around" (default) runs the
-- texture's u along the ring (a0 -> a1) and v from the outer edge (0) to the inner (1); "radial" lays the texture
-- flat over the ring's square, as b:circle does.
function Batch:ring(cx, cy, r0, r1, ci, co, o)
  co = co or ci
  local a0, a1, n, radial = 0, TAU, nil, false
  if o then
    a0, a1, n, radial = o.a0 or 0, o.a1 or (o.a0 or 0) + TAU, o.segments, o.uv == "radial"
  end
  local span = a1 - a0
  if not (span > 0) then return true end   -- (also NaN)
  n = n or max(2, floor(D.segments(r1) * span / TAU + 0.5))
  local k = reserve(n)
  local step = span / n
  local inv = r1 > 0 and .5 / r1 or 0
  for i = 0, k - 1 do
    local aa, ab = a0 + i * step, a0 + (i + 1) * step
    local ca, sa, cb, sb = cos(aa), sin(aa), cos(ab), sin(ab)
    local oxa, oya, oxb, oyb = ca * r1, sa * r1, cb * r1, sb * r1
    local ixa, iya, ixb, iyb = ca * r0, sa * r0, cb * r0, sb * r0
    if radial then
      push4(self, cx + oxa, cy + oya, .5 + oxa * inv, .5 + oya * inv, co,
            cx + oxb, cy + oyb, .5 + oxb * inv, .5 + oyb * inv, co,
            cx + ixb, cy + iyb, .5 + ixb * inv, .5 + iyb * inv, ci,
            cx + ixa, cy + iya, .5 + ixa * inv, .5 + iya * inv, ci)
    else
      local ua, ub = i / n, (i + 1) / n
      push4(self, cx + oxa, cy + oya, ua, 0, co,
            cx + oxb, cy + oyb, ub, 0, co,
            cx + ixb, cy + iyb, ub, 1, ci,
            cx + ixa, cy + iya, ua, 1, ci)
    end
  end
  return k == n
end
-- b:circle_outline(cx, cy, r, width, color [, opts]): a ring of that width centred on r
function Batch:circle_outline(cx, cy, r, w, c, o) return self:ring(cx, cy, r - w * .5, r + w * .5, c, c, o) end
-- b:arc(cx, cy, r, a0, a1, width, color [, color_out [, opts]]): part of a circle's outline
function Batch:arc(cx, cy, r, a0, a1, w, c, co, o)
  local oo = {a0 = a0, a1 = a1, segments = o and o.segments, uv = o and o.uv}
  return self:ring(cx, cy, r - w * .5, r + w * .5, c, co or c, oo)
end
-- b:pie(cx, cy, r, a0, a1, color [, {center = color, segments}]): a filled slice
function Batch:pie(cx, cy, r, a0, a1, c, o)
  local cc, n = c, nil
  if o then cc, n = o.center or c, o.segments end
  local span = a1 - a0
  if not (span > 0) then return true end   -- (also NaN)
  n = n or max(2, floor(D.segments(r) * span / TAU + 0.5))
  n = n + (n & 1)
  local step = span / n
  local k = reserve(n // 2)
  for q = 0, k - 1 do
    local a = a0 + q * 2 * step
    local c0, s0, c1, s1, c2, s2 = cos(a), sin(a), cos(a + step), sin(a + step), cos(a + 2 * step), sin(a + 2 * step)
    push4(self, cx, cy, .5, .5, cc,
          cx + c0 * r, cy + s0 * r, .5 + c0 * .5, .5 + s0 * .5, c,
          cx + c1 * r, cy + s1 * r, .5 + c1 * .5, .5 + s1 * .5, c,
          cx + c2 * r, cy + s2 * r, .5 + c2 * .5, .5 + s2 * .5, c)
  end
  return k == n // 2
end

-- b:polygon(points, color [, {center = color}]): a filled CONVEX polygon; points = {x1, y1, x2, y2, ...} (3 or more
-- corners, either winding). Fanned from its centre: two corners a quad where the pair spans less than half a turn.
-- The texture is laid flat over the polygon's bounding box.
function Batch:polygon(pts, c, o)
  local m = #pts // 2
  if m < 3 then return true end
  local cc = o and o.center or c
  local area = 0   -- (counter-clockwise on screen: walk it the other way, so every quad reaches draw_quads clockwise)
  for i = 1, m do
    local j = i % m + 1
    area = area + pts[2 * i - 1] * pts[2 * j] - pts[2 * j - 1] * pts[2 * i]
  end
  if area < 0 then
    local r = {}
    for i = m, 1, -1 do r[#r + 1] = pts[2 * i - 1] r[#r + 1] = pts[2 * i] end
    pts = r
  end
  local mx, my, x0, y0, x1, y1 = 0, 0, pts[1], pts[2], pts[1], pts[2]
  for i = 1, m do
    local x, y = pts[2 * i - 1], pts[2 * i]
    mx, my = mx + x, my + y
    if x < x0 then x0 = x elseif x > x1 then x1 = x end
    if y < y0 then y0 = y elseif y > y1 then y1 = y end
  end
  mx, my = mx / m, my / m
  local iw, ih = x1 > x0 and 1 / (x1 - x0) or 0, y1 > y0 and 1 / (y1 - y0) or 0
  local cu, cv = (mx - x0) * iw, (my - y0) * ih
  local i, all = 1, true
  while i <= m do   -- (edge i runs from corner i to the next)
    local ax, ay = pts[2 * i - 1], pts[2 * i]
    local j = i % m + 1
    local bx, by = pts[2 * j - 1], pts[2 * j]
    local k2 = j % m + 1
    local cxp, cyp = pts[2 * k2 - 1], pts[2 * k2]
    -- edges i and i + 1 as one quad when both are left and the angle a-centre-c is under half a turn
    local cross = (ax - mx) * (cyp - my) - (ay - my) * (cxp - mx)
    local cross1 = (ax - mx) * (by - my) - (ay - my) * (bx - mx)
    if i + 1 <= m and cross * cross1 > 0 then
      if reserve(1) == 0 then all = false break end
      push4(self, mx, my, cu, cv, cc,
            ax, ay, (ax - x0) * iw, (ay - y0) * ih, c,
            bx, by, (bx - x0) * iw, (by - y0) * ih, c,
            cxp, cyp, (cxp - x0) * iw, (cyp - y0) * ih, c)
      i = i + 2
    else
      if reserve(1) == 0 then all = false break end
      push4(self, mx, my, cu, cv, cc,
            ax, ay, (ax - x0) * iw, (ay - y0) * ih, c,
            bx, by, (bx - x0) * iw, (by - y0) * ih, c,
            bx, by, (bx - x0) * iw, (by - y0) * ih, c)
      i = i + 1
    end
  end
  return all
end
-- the corners of a regular polygon: {x1, y1, ...} (angle: the first corner's, 0 = right)
function D.ngon_points(cx, cy, r, sides, angle)
  local pts, a = {}, angle or 0
  for i = 0, sides - 1 do
    local t = a + i * TAU / sides
    pts[2 * i + 1], pts[2 * i + 2] = cx + cos(t) * r, cy + sin(t) * r
  end
  return pts
end
function Batch:ngon(cx, cy, r, sides, angle, c, o) return self:polygon(D.ngon_points(cx, cy, r, sides, angle), c, o) end
-- b:polygon_outline(points, width, color): the closed outline of any polygon
function Batch:polygon_outline(pts, w, c) return self:strip(pts, {width = w, color = c, closed = true}) end
-- b:star(cx, cy, r_out, r_in, points, angle, color [, center_color]): a filled star, one quad a point
function Batch:star(cx, cy, ro, ri, n, angle, c, cc)
  cc = cc or c
  local half = pi / n
  local k = reserve(n)
  local inv = ro > 0 and .5 / ro or 0
  for i = 0, k - 1 do
    local a = (angle or 0) + i * 2 * half
    local xa, ya = cos(a - half) * ri, sin(a - half) * ri
    local xt, yt = cos(a) * ro, sin(a) * ro
    local xb, yb = cos(a + half) * ri, sin(a + half) * ri
    push4(self, cx, cy, .5, .5, cc,
          cx + xa, cy + ya, .5 + xa * inv, .5 + ya * inv, c,
          cx + xt, cy + yt, .5 + xt * inv, .5 + yt * inv, c,
          cx + xb, cy + yb, .5 + xb * inv, .5 + yb * inv, c)
  end
  return k == n
end

-- b:strip(points, opts): a band along a path, the frame's texture laid along it: points {x1, y1, x2, y2, ...} (2 or
-- more). opts: width (number, or function(t) with t 0..1 along the path), color (number, or function(t)), color2
-- (with a number color: a gradient to it), closed (joins the end to the start), u0, u1 (the texture's u at the
-- start and end, default 0..1: stretched) or tile = pixels (the texture repeats every tile pixels; scroll = an offset
-- in repeats: animate it to make the texture flow), miter = longest join as a share of the width (default 2).
-- v runs 0 on the path's right side (above it for a path going right) to 1 on its left.
-- Returns true when every quad fit in the budget.
local SX, SY, SW, SC, ST, SNX, SNY = {}, {}, {}, {}, {}, {}, {}
function Batch:strip(pts, o)
  o = o or {}
  local m = #pts // 2
  if m < 2 then return true end
  local closed = o.closed and m >= 3
  local wv, cv, c2 = o.width or 4, o.color or 0xFFFFFFFF, o.color2
  local wf, cf = type(wv) == "function", type(cv) == "function"
  local miter = o.miter or 2
  -- arc length
  local total = 0
  ST[1] = 0
  local cnt = closed and m + 1 or m
  for i = 1, cnt do
    local a = (i - 1) % m + 1
    SX[i], SY[i] = pts[2 * a - 1], pts[2 * a]
    if i > 1 then
      local dx, dy = SX[i] - SX[i - 1], SY[i] - SY[i - 1]
      total = total + sqrt(dx * dx + dy * dy)
      ST[i] = total
    end
  end
  if not (total > 1e-9) then return true end   -- (also NaN)
  -- widths, colours, join normals (scaled so the band keeps its width at a bend, up to the miter limit)
  for i = 1, cnt do
    local t = ST[i] / total
    SW[i] = (wf and wv(t) or wv) * .5
    SC[i] = cf and cv(t) or (c2 and lerp_color(cv, c2, t) or cv)
    local pi_, ni_ = i - 1, i + 1
    if closed then
      if pi_ < 1 then pi_ = cnt - 1 end
      if ni_ > cnt then ni_ = 2 end
    end
    local tx, ty = 0, 0
    local n1x, n1y, n2x, n2y
    if pi_ >= 1 then
      local dx, dy = SX[i] - SX[pi_], SY[i] - SY[pi_]
      local l = sqrt(dx * dx + dy * dy)
      if l > 1e-9 then n1x, n1y = -dy / l, dx / l tx, ty = tx + dx / l, ty + dy / l end
    end
    if ni_ <= cnt then
      local dx, dy = SX[ni_] - SX[i], SY[ni_] - SY[i]
      local l = sqrt(dx * dx + dy * dy)
      if l > 1e-9 then n2x, n2y = -dy / l, dx / l tx, ty = tx + dx / l, ty + dy / l end
    end
    local l = sqrt(tx * tx + ty * ty)
    if l > 1e-9 then
      local nx, ny = -ty / l, tx / l
      local ref = n1x and (nx * n1x + ny * n1y) or (n2x and (nx * n2x + ny * n2y)) or 1
      local s = 1 / max(ref, 1 / miter)
      SNX[i], SNY[i] = nx * s, ny * s
    else
      SNX[i], SNY[i] = n1x or n2x or 0, n1y or n2y or 0
    end
  end
  local tile, u0, u1 = o.tile, o.u0 or 0, o.u1 or 1
  local all = true
  for i = 1, cnt - 1 do
    local ax, ay, bx, by = SX[i], SY[i], SX[i + 1], SY[i + 1]
    local wa, wb = SW[i], SW[i + 1]
    local rax, ray = ax - SNX[i] * wa, ay - SNY[i] * wa        -- right side (v 0)
    local lax, lay = ax + SNX[i] * wa, ay + SNY[i] * wa        -- left side (v 1)
    local rbx, rby = bx - SNX[i + 1] * wb, by - SNY[i + 1] * wb
    local lbx, lby = bx + SNX[i + 1] * wb, by + SNY[i + 1] * wb
    local ca, cb = SC[i], SC[i + 1]
    if not tile then
      local ua, ub = u0 + (u1 - u0) * ST[i] / total, u0 + (u1 - u0) * ST[i + 1] / total
      if reserve(1) == 0 then all = false break end
      push4(self, rax, ray, ua, 0, ca,
            rbx, rby, ub, 0, cb,
            lbx, lby, ub, 1, cb,
            lax, lay, ua, 1, ca)
    else
      -- the texture repeats: split the segment where u wraps (draw_quads takes u in 0..1 only)
      local sc = o.scroll or 0
      local ua, ub = ST[i] / tile + sc, ST[i + 1] / tile + sc
      local f0, uu0 = 0, ua - floor(ua)
      local span = ub - ua
      local bound = floor(ua) + 1
      while true do
        local last = bound >= ub
        local f1 = last and 1 or (bound - ua) / span
        local uu1 = last and (ub - ceil(ub) + 1) or 1
        if reserve(1) == 0 then all = false break end
        local q0x, q0y = rax + (rbx - rax) * f0, ray + (rby - ray) * f0
        local q1x, q1y = rax + (rbx - rax) * f1, ray + (rby - ray) * f1
        local p0x, p0y = lax + (lbx - lax) * f0, lay + (lby - lay) * f0
        local p1x, p1y = lax + (lbx - lax) * f1, lay + (lby - lay) * f1
        local c0, c1 = lerp_color(ca, cb, f0), lerp_color(ca, cb, f1)
        push4(self, q0x, q0y, uu0, 0, c0,
              q1x, q1y, uu1, 0, c1,
              p1x, p1y, uu1, 1, c1,
              p0x, p0y, uu0, 1, c0)
        if last then break end
        f0, uu0, bound = f1, 0, bound + 1
      end
      if not all then break end
    end
  end
  return all
end
-- b:polyline(points, width, color [, opts]): a band along a path (b:strip with one width and colour)
function Batch:polyline(pts, w, c, o)
  local oo = {width = w, color = c}
  if o then for k, v in pairs(o) do oo[k] = v end end
  return self:strip(pts, oo)
end

-- ================================================================================================ trails and echoes

-- D.history_points(p, count, step [, dx, dy]) -> {x1, y1, ...}: p's position now and step updates apart before that
-- (count points, newest first), from hod.body_history (48 updates kept: count * step must stay under 48), moved by
-- (dx, dy) (dx is mirrored when p faced left then). Fewer points when the history is shorter.
function D.history_points(p, count, step, dx, dy)
  local pts = {}
  dx, dy = dx or 0, dy or 0
  for k = 0, count - 1 do
    local n = k * (step or 1)
    if n > 47 then break end
    local x, y, _, facing = hod.body_history(p, n)
    if not x then break end
    pts[#pts + 1] = x + dx * (facing or 1)
    pts[#pts + 1] = y + dy
  end
  return pts
end

-- b:trail(p, opts): a ribbon behind p along its past positions (newest first): opts count (8), step (2), dx, dy
-- (an offset from p's position, e.g. its hand), width (16, narrowing to 0 at the tail), color (head) and color2
-- (tail; default the head's colour with alpha 0), tile/scroll as b:strip.
function Batch:trail(p, o)
  o = o or {}
  local pts = D.history_points(p, o.count or 8, o.step or 2, o.dx, o.dy)
  if #pts < 4 then return true end
  local w, c = o.width or 16, o.color or 0xFFFFFFFF
  local c2 = o.color2 or (c & 0xFFFFFF)
  return self:strip(pts, {width = function(t) return w * (1 - t) end, color = c, color2 = c2, tile = o.tile,
                          scroll = o.scroll})
end

-- D.afterimages(p, opts) -> draws made: copies of p's body as it was count * step ... step updates ago, oldest first,
-- with hod.draw (one draw each). opts: count (4), step (4; count * step at most 47), sprite (default hod.body_sprite(p)),
-- tint (0xRRGGBB, or 0xAARRGGBB: the alpha scales opacity and fade; alpha 0 = opaque), blend ("add"), opacity (of
-- the newest, 0.6) and fade (of the oldest, 0.15), relative
-- ("before_body": behind the player), layer / list / depth, flip_left (true: mirror the copies of a player who faced
-- left then; [unchecked in the game] the body's frames face right).
function D.afterimages(p, o)
  o = o or {}
  local spr = o.sprite or hod.body_sprite(p)
  if not spr then return 0 end
  local count, step = o.count or 4, o.step or 4
  local op0, op1 = o.opacity or 0.6, o.fade or 0.15
  local tint, share
  if o.tint then tint, share = tint_of(o.tint) op0, op1 = op0 * share, op1 * share end
  local made = 0
  for k = count, 1, -1 do
    local n = k * step
    if n > 47 then n = 47 end
    local x, y, frame, facing = hod.body_history(p, n)
    if x and frame and frame >= 0 then
      if not take_quad_draw() then break end
      local t = count > 1 and (k - 1) / (count - 1) or 0
      local args = {opacity = op0 + (op1 - op0) * t, blend = o.blend or "add",
                    relative = o.relative or "before_body", flip = (o.flip_left ~= false) and facing == -1 or nil}
      if tint then args.tint = tint end
      if o.layer then args.layer = o.layer elseif o.list then args.list = o.list end
      if o.depth then args.depth = o.depth end
      if hod.draw(spr, frame, x, y, args) then made = made + 1 end
    end
  end
  return made
end

-- ================================================================================================ particles

-- D.particles(max) -> ps: a pool of up to max particles (structure of arrays; at most 512). ps:emit(n, opts) adds up
-- to n (fewer when the pool is full: the rest are counted in ps.dropped) and returns how many; ps:update(dt) moves
-- them; ps:draw(batch [, opts]) adds one quad each; ps.count.
-- emit opts: x, y, spread_x, spread_y (a box they start in), speed, speed_var, angle, arc (angle +- arc/2; default a
-- full turn), vx, vy (added), life (seconds), life_var, size, size_end, color, color_end (the colour over the life;
-- default the start colour with alpha 0), gravity (px/s², down), drag (share of the speed lost a second, 0..1), spin
-- (radians a second, +- spin_var), rng (a D.rng; default the shared one).
local PS = {}
PS.__index = PS
local PS_KEYS = {"x", "y", "vx", "vy", "age", "life", "s0", "s1", "c0", "c1", "g", "drag", "rot", "spin"}
function D.particles(maxn)
  local ps = setmetatable({max = min(floor(maxn or 128), 512), count = 0, dropped = 0}, PS)
  for _, k in ipairs(PS_KEYS) do ps[k] = {} end
  return ps
end
function PS:emit(n, o)
  o = o or {}
  local r = o.rng or RNG
  local free = self.max - self.count
  local k = min(n, free)
  if k < n then self.dropped = self.dropped + (n - k) end
  local speed, sv, ang, arc = o.speed or 60, o.speed_var or 0, o.angle or 0, o.arc or TAU
  local life, lv = o.life or 1, o.life_var or 0
  local c0 = o.color or 0xFFFFFFFF
  local c1 = o.color_end or (c0 & 0xFFFFFF)
  for _ = 1, k do
    local i = self.count + 1
    self.count = i
    local a = ang + (r:next() - .5) * arc
    local s = speed + (r:next() * 2 - 1) * sv
    self.x[i] = (o.x or 0) + (r:next() * 2 - 1) * (o.spread_x or 0)
    self.y[i] = (o.y or 0) + (r:next() * 2 - 1) * (o.spread_y or 0)
    self.vx[i] = cos(a) * s + (o.vx or 0)
    self.vy[i] = sin(a) * s + (o.vy or 0)
    self.age[i] = 0
    self.life[i] = max(1e-3, life + (r:next() * 2 - 1) * lv)
    self.s0[i] = o.size or 4
    self.s1[i] = o.size_end or self.s0[i]
    self.c0[i], self.c1[i] = c0, c1
    self.g[i] = o.gravity or 0
    self.drag[i] = o.drag or 0
    self.rot[i] = r:next() * TAU
    self.spin[i] = (o.spin or 0) + (r:next() * 2 - 1) * (o.spin_var or 0)
  end
  return k
end
-- removes particle i (the last one moves into its place)
local function ps_kill(ps, i)
  local j = ps.count
  if i ~= j then for _, k in ipairs(PS_KEYS) do local t = ps[k] t[i] = t[j] end end
  ps.count = j - 1
end
function PS:update(dt)
  dt = dt or 1 / 60
  local x, y, vx, vy, age, life, g, drag, rot, spin =
    self.x, self.y, self.vx, self.vy, self.age, self.life, self.g, self.drag, self.rot, self.spin
  local i = 1
  while i <= self.count do
    local a = age[i] + dt
    if a >= life[i] then
      ps_kill(self, i)
    else
      age[i] = a
      local d = drag[i]
      if d > 0 then local k = max(0, 1 - d * dt) vx[i], vy[i] = vx[i] * k, vy[i] * k end
      vy[i] = vy[i] + g[i] * dt
      x[i], y[i] = x[i] + vx[i] * dt, y[i] + vy[i] * dt
      rot[i] = rot[i] + spin[i] * dt
      i = i + 1
    end
  end
end
function PS:clear() self.count = 0 end
-- ps:draw(batch [, {rotate = true (spin the quads), stretch = k (stretch along the velocity by k * speed px)}])
-- -> quads drawn (the newest are cut first when the budget runs out)
function PS:draw(b, o)
  local n = self.count
  local k = reserve(n)
  local rotate = not o or o.rotate ~= false
  local stretch = o and o.stretch
  local x, y, age, life, s0, s1, c0, c1, rot, vx, vy =
    self.x, self.y, self.age, self.life, self.s0, self.s1, self.c0, self.c1, self.rot, self.vx, self.vy
  for i = 1, k do
    local t = age[i] / life[i]
    local h = (s0[i] + (s1[i] - s0[i]) * t) * .5
    local c = lerp_color(c0[i], c1[i], t)
    local px, py = x[i], y[i]
    if stretch then
      local sx, sy = vx[i], vy[i]
      local sp = sqrt(sx * sx + sy * sy)
      if sp > 1e-6 then
        local ux, uy = sx / sp, sy / sp
        local l = h + sp * stretch * .5
        push4(b, px - ux * l + uy * h, py - uy * l - ux * h, 0, 0, c,
              px + ux * l + uy * h, py + uy * l - ux * h, 1, 0, c,
              px + ux * l - uy * h, py + uy * l + ux * h, 1, 1, c,
              px - ux * l - uy * h, py - uy * l + ux * h, 0, 1, c)
      else
        push4(b, px - h, py - h, 0, 0, c,
              px + h, py - h, 1, 0, c,
              px + h, py + h, 1, 1, c,
              px - h, py + h, 0, 1, c)
      end
    elseif rotate then
      local cr, sr = cos(rot[i]) * h, sin(rot[i]) * h
      push4(b, px - cr + sr, py - sr - cr, 0, 0, c,
            px + cr + sr, py + sr - cr, 1, 0, c,
            px + cr - sr, py + sr + cr, 1, 1, c,
            px - cr - sr, py - sr + cr, 0, 1, c)
    else
      push4(b, px - h, py - h, 0, 0, c,
            px + h, py - h, 1, 0, c,
            px + h, py + h, 1, 1, c,
            px - h, py + h, 0, 1, c)
    end
  end
  return k
end

-- ================================================================================================ text and screen space

-- D.to_world(sx, sy) -> x, y: a screen point (1280x720 of this machine's view, 0, 0 top-left) in stage pixels, and
-- the stage pixels a screen pixel is (nil without a camera). D.to_screen(x, y) the other way.
function D.to_world(sx, sy)
  local x0, y0, x1, y1 = hod.camera()
  if not x0 then return nil end
  local k = (x1 - x0) / 1280
  return x0 + sx * k, y0 + sy * (y1 - y0) / 720, k
end
function D.to_screen(x, y)
  local x0, y0, x1, y1 = hod.camera()
  if not x0 then return nil end
  return (x - x0) * 1280 / (x1 - x0), (y - y0) * 720 / (y1 - y0)
end

-- D.text(font_sprite, s, x, y [, opts]) -> glyphs drawn: text in the debug font (the debug-font-art recipe's sprite:
-- frames 32-126 are the ASCII characters, 5x7 in 6x8 cells), one hod.draw a glyph. opts: scale (1), color
-- (0xRRGGBB or 0xAARRGGBB, white; the alpha is multiplied into opacity, alpha 0 = opaque), opacity, space ("world": stage pixels, default; "screen": x, y on the 1280x720 screen and the
-- scale in screen pixels), align ("left" | "center" | "right"), layer / list / depth, blend. "\n" starts a new line.
function D.text(font, s, x, y, o)
  o = o or {}
  local scale = o.scale or 1
  if o.space == "screen" then
    local wx, wy, k = D.to_world(x, y)
    if not wx then return 0 end
    x, y, scale = wx, wy, scale * k
  end
  local tint, share = tint_of(o.color or 0xFFFFFF)
  local args = {scale_x = scale, scale_y = scale, tint = tint}
  if o.opacity or share < 1 then args.opacity = (o.opacity or 1) * share end
  if o.blend then args.blend = o.blend end
  if o.layer then args.layer = o.layer elseif o.list then args.list = o.list end
  if o.depth then args.depth = o.depth end
  local adv, made, line = 6 * scale, 0, 0
  for ln in (s .. "\n"):gmatch("([^\n]*)\n") do
    local lx = x
    if o.align == "center" then lx = x - #ln * adv * .5 elseif o.align == "right" then lx = x - #ln * adv end
    for i = 1, #ln do
      local ch = ln:byte(i)
      if ch > 32 and ch < 127 then
        if not take_quad_draw() then return made end
        if hod.draw(font, ch, lx + (i - 1) * adv, y + line * 8 * scale, args) then made = made + 1 end
      end
    end
    line = line + 1
  end
  return made
end

-- ================================================================================================ 3D: meshes

-- A mesh: vertices in its own space (x right, y UP, z toward the viewer; units: stage pixels at scale 1) and faces
-- of 3 or 4 vertex numbers, counter-clockwise seen from outside (the side that is drawn).
-- D.mesh{verts = {{x, y, z}, ...} or {x1, y1, z1, ...}, faces = {{a, b, c [, d], uv = {u1, v1, u2, v2, ...}, color =
-- 0xAARRGGBB}, ...}, normals = per-vertex normals (same forms as verts; for smooth shading), convex = true (turns
-- every face outward from the centre: for closed convex shapes)}
local Mesh = {}
Mesh.__index = Mesh
local DEF_QUV = {0, 1, 1, 1, 1, 0, 0, 0}
local DEF_TUV = {0, 1, 1, 1, .5, 0, 0, 0}

local function flat3(list, i)
  if type(list[1]) == "table" then local v = list[i] return v[1], v[2], v[3] end
  return list[3 * i - 2], list[3 * i - 1], list[3 * i]
end

-- the face's normal from its corners (not normalised): (c - a) x (d - b) for a quad, (b - a) x (c - a) for a triangle
local function face_normal(m, f)
  local a, b, c, d = m.fa[f], m.fb[f], m.fc[f], m.fd[f]
  local vx, vy, vz = m.vx, m.vy, m.vz
  local ux, uy, uz, wx, wy, wz
  if d > 0 then
    ux, uy, uz = vx[c] - vx[a], vy[c] - vy[a], vz[c] - vz[a]
    wx, wy, wz = vx[d] - vx[b], vy[d] - vy[b], vz[d] - vz[b]
  else
    ux, uy, uz = vx[b] - vx[a], vy[b] - vy[a], vz[b] - vz[a]
    wx, wy, wz = vx[c] - vx[a], vy[c] - vy[a], vz[c] - vz[a]
  end
  return uy * wz - uz * wy, uz * wx - ux * wz, ux * wy - uy * wx
end

-- reverses face f's winding (b <-> d for a quad, b <-> c for a triangle; its uvs with it)
local function flip_face(m, f)
  local o = (f - 1) * 8
  local uv = m.fuv
  if m.fd[f] > 0 then
    m.fb[f], m.fd[f] = m.fd[f], m.fb[f]
    uv[o + 3], uv[o + 7] = uv[o + 7], uv[o + 3]
    uv[o + 4], uv[o + 8] = uv[o + 8], uv[o + 4]
  else
    m.fb[f], m.fc[f] = m.fc[f], m.fb[f]
    uv[o + 3], uv[o + 5] = uv[o + 5], uv[o + 3]
    uv[o + 4], uv[o + 6] = uv[o + 6], uv[o + 4]
  end
end

-- turns each face so its normal points away from centre_of(face) -> x, y, z (the mesh's own space)
local function orient(m, centre_of)
  local vx, vy, vz = m.vx, m.vy, m.vz
  for f = 1, m.nf do
    local nx, ny, nz = face_normal(m, f)
    local a, b, c, d = m.fa[f], m.fb[f], m.fc[f], m.fd[f]
    local cx, cy, cz = vx[a] + vx[b] + vx[c], vy[a] + vy[b] + vy[c], vz[a] + vz[b] + vz[c]
    if d > 0 then cx, cy, cz = (cx + vx[d]) / 4, (cy + vy[d]) / 4, (cz + vz[d]) / 4
    else cx, cy, cz = cx / 3, cy / 3, cz / 3 end
    local ox, oy, oz = centre_of(cx, cy, cz)
    if nx * (cx - ox) + ny * (cy - oy) + nz * (cz - oz) < 0 then flip_face(m, f) end
  end
end

local function finish(m)
  m.fnx, m.fny, m.fnz = {}, {}, {}
  for f = 1, m.nf do
    local nx, ny, nz = face_normal(m, f)
    local l = sqrt(nx * nx + ny * ny + nz * nz)
    if l > 1e-12 then nx, ny, nz = nx / l, ny / l, nz / l end
    m.fnx[f], m.fny[f], m.fnz[f] = nx, ny, nz
  end
  return m
end

function D.mesh(o)
  local m = setmetatable({vx = {}, vy = {}, vz = {}, fa = {}, fb = {}, fc = {}, fd = {}, fuv = {}, fcol = {},
                          nv = 0, nf = 0}, Mesh)
  local nv = type(o.verts[1]) == "table" and #o.verts or #o.verts // 3
  for i = 1, nv do m.vx[i], m.vy[i], m.vz[i] = flat3(o.verts, i) end
  m.nv = nv
  if o.normals then
    m.vnx, m.vny, m.vnz = {}, {}, {}
    for i = 1, nv do
      local x, y, z = flat3(o.normals, i)
      local l = sqrt(x * x + y * y + z * z)
      if l > 1e-12 then x, y, z = x / l, y / l, z / l end
      m.vnx[i], m.vny[i], m.vnz[i] = x, y, z
    end
  end
  for f, face in ipairs(o.faces) do
    local quad = face[4] ~= nil
    for k = 1, quad and 4 or 3 do
      local v = face[k]
      if type(v) ~= "number" or v < 1 or v > nv or v % 1 ~= 0 then
        error("hoddraw: face " .. f .. " corner " .. k .. " is not a vertex number", 2)
      end
    end
    m.fa[f], m.fb[f], m.fc[f], m.fd[f] = face[1], face[2], face[3], quad and face[4] or 0
    local uv = face.uv or (quad and DEF_QUV or DEF_TUV)
    local base = (f - 1) * 8
    for k = 1, 8 do m.fuv[base + k] = uv[k] or 0 end
    m.fcol[f] = face.color or false
  end
  m.nf = #o.faces
  if o.convex then
    local cx, cy, cz = 0, 0, 0
    for i = 1, nv do cx, cy, cz = cx + m.vx[i], cy + m.vy[i], cz + m.vz[i] end
    cx, cy, cz = cx / nv, cy / nv, cz / nv
    orient(m, function() return cx, cy, cz end)
  end
  return finish(m)
end

-- a cube of side size (default 64), centred; each face carries the whole texture
function D.cube(size)
  local h = (size or 64) * .5
  local v = {{-h, -h, h}, {h, -h, h}, {h, h, h}, {-h, h, h}, {-h, -h, -h}, {h, -h, -h}, {h, h, -h}, {-h, h, -h}}
  return D.mesh{verts = v, faces = {{1, 2, 3, 4}, {6, 5, 8, 7}, {2, 6, 7, 3}, {5, 1, 4, 8}, {4, 3, 7, 8}, {5, 6, 2, 1}}}
end

-- a crystal: a ring of `sides` corners of radius r at height 0, a tip at +top and one at -bottom, and with belt > 0 a
-- prism band of that height in the middle (the ring doubled). D.crystal(16, 40, 24, 6). An octahedron is
-- D.crystal(r, r, r, 4). Each face carries the whole texture (its tip at the top centre).
function D.crystal(r, top, bottom, sides, belt)
  r, top, bottom, sides, belt = r or 16, top or 40, bottom or 24, sides or 6, belt or 0
  local verts, faces = {{0, top + belt * .5, 0}, {0, -bottom - belt * .5, 0}}, {}
  for i = 0, sides - 1 do
    local a = i * TAU / sides
    verts[#verts + 1] = {cos(a) * r, belt * .5, sin(a) * r}
  end
  local lo = 2
  if belt > 0 then
    lo = 2 + sides
    for i = 0, sides - 1 do
      local a = i * TAU / sides
      verts[#verts + 1] = {cos(a) * r, -belt * .5, sin(a) * r}
    end
  end
  for i = 0, sides - 1 do
    local a, b = 3 + i, 3 + (i + 1) % sides
    faces[#faces + 1] = {a, b, 1, uv = {0, 1, 1, 1, .5, 0}}
    local la, lb = lo + 1 + i, lo + 1 + (i + 1) % sides
    faces[#faces + 1] = {lb, la, 2, uv = {0, 0, 1, 0, .5, 1}}
    if belt > 0 then faces[#faces + 1] = {la, lb, b, a} end
  end
  return D.mesh{verts = verts, faces = faces, convex = true}
end
function D.octahedron(r) return D.crystal(r, r, r, 4) end

-- a sphere (an orb) of radius r with lon x lat segments (default 12 x 8): the texture wrapped round it (u around,
-- v top to bottom); smooth normals
function D.sphere(r, lon, lat)
  r, lon, lat = r or 32, lon or 12, lat or 8
  local verts, normals, faces = {}, {}, {}
  for i = 0, lat do
    local t = i / lat * pi
    local y, rr = cos(t), sin(t)
    for j = 0, lon do
      local a = j / lon * TAU
      local nx, nz = cos(a) * rr, sin(a) * rr
      verts[#verts + 1] = {nx * r, y * r, nz * r}
      normals[#normals + 1] = {nx, y, nz}
    end
  end
  local row = lon + 1
  for i = 0, lat - 1 do
    for j = 0, lon - 1 do
      local a, b = i * row + j + 1, i * row + j + 2
      local c, d = (i + 1) * row + j + 2, (i + 1) * row + j + 1
      local u0, u1, v0, v1 = j / lon, (j + 1) / lon, i / lat, (i + 1) / lat
      if i == 0 then
        faces[#faces + 1] = {a, c, d, uv = {(u0 + u1) * .5, v0, u1, v1, u0, v1}}
      elseif i == lat - 1 then
        faces[#faces + 1] = {a, b, d, uv = {u0, v0, u1, v0, (u0 + u1) * .5, v1}}
      else
        faces[#faces + 1] = {a, b, c, d, uv = {u0, v0, u1, v0, u1, v1, u0, v1}}
      end
    end
  end
  return D.mesh{verts = verts, faces = faces, normals = normals, convex = true}
end

-- a torus (a thick ring) in the x-z plane: centre radius R, tube radius r, seg x tube_seg segments (default 16 x 6);
-- u around the ring, v around the tube; smooth normals
function D.torus(R, r, seg, tseg)
  R, r, seg, tseg = R or 32, r or 8, seg or 16, tseg or 6
  local verts, normals, faces = {}, {}, {}
  for i = 0, seg do
    local a = i / seg * TAU
    local ca, sa = cos(a), sin(a)
    for j = 0, tseg do
      local b = j / tseg * TAU
      local cb, sb = cos(b), sin(b)
      verts[#verts + 1] = {(R + r * cb) * ca, r * sb, (R + r * cb) * sa}
      normals[#normals + 1] = {cb * ca, sb, cb * sa}
    end
  end
  local row = tseg + 1
  for i = 0, seg - 1 do
    for j = 0, tseg - 1 do
      local a, b = i * row + j + 1, (i + 1) * row + j + 1
      local c, d = (i + 1) * row + j + 2, i * row + j + 2
      faces[#faces + 1] = {a, b, c, d, uv = {i / seg, j / tseg, (i + 1) / seg, j / tseg, (i + 1) / seg, (j + 1) / tseg,
                                             i / seg, (j + 1) / tseg}}
    end
  end
  local m = D.mesh{verts = verts, faces = faces, normals = normals}
  orient(m, function(x, _, z)   -- (outward from the tube's centre line)
    local l = sqrt(x * x + z * z)
    if l < 1e-9 then return 0, 0, 0 end
    return x / l * R, 0, z / l * R
  end)
  return finish(m)
end

-- a flat w x h rectangle facing +z (toward the viewer), the whole texture on it. Draw it with two_sided = true to
-- see its back too.
function D.plane(w, h)
  w, h = (w or 64) * .5, (h or 64) * .5
  return D.mesh{verts = {{-w, -h, 0}, {w, -h, 0}, {w, h, 0}, {-w, h, 0}}, faces = {{1, 2, 3, 4}}}
end

-- a cylinder along y: radius r, height h, seg sides (default 12), caps (default true); u around, v top to bottom on
-- the side, the texture laid flat on the caps
function D.cylinder(r, h, seg, caps)
  r, h, seg = r or 16, h or 48, seg or 12
  local verts, faces = {}, {}
  for j = 0, seg do
    local a = j / seg * TAU
    verts[#verts + 1] = {cos(a) * r, h * .5, sin(a) * r}
    verts[#verts + 1] = {cos(a) * r, -h * .5, sin(a) * r}
  end
  for j = 0, seg - 1 do
    local t0, b0, t1, b1 = 2 * j + 1, 2 * j + 2, 2 * j + 3, 2 * j + 4
    faces[#faces + 1] = {b0, b1, t1, t0, uv = {j / seg, 1, (j + 1) / seg, 1, (j + 1) / seg, 0, j / seg, 0}}
  end
  if caps ~= false then
    verts[#verts + 1] = {0, h * .5, 0}
    verts[#verts + 1] = {0, -h * .5, 0}
    local ct, cb = #verts - 1, #verts
    for j = 0, seg - 1 do
      local a0, a1 = j / seg * TAU, (j + 1) / seg * TAU
      local u0, v0, u1, v1 = .5 + cos(a0) * .5, .5 + sin(a0) * .5, .5 + cos(a1) * .5, .5 + sin(a1) * .5
      faces[#faces + 1] = {2 * j + 1, 2 * j + 3, ct, uv = {u0, v0, u1, v1, .5, .5}}
      faces[#faces + 1] = {2 * j + 4, 2 * j + 2, cb, uv = {u1, v1, u0, v0, .5, .5}}
    end
  end
  return D.mesh{verts = verts, faces = faces, convex = true}
end

-- ================================================================================================ 3D: camera and projection

-- D.camera{mode = "perspective" | "ortho", focal = 400, distance = 400, near = 8, x, y}: the eye stands distance
-- pixels in front of the stage plane (z = 0), looking at it; a point at depth z (toward the viewer) is drawn scaled
-- by focal / (distance - z) toward the vanishing point (x, y) in stage pixels (left out: the object's own position,
-- so each object has its own vanishing point; give hod.camera()'s centre for one shared one). With focal ==
-- distance, things at z = 0 are drawn 1:1. "ortho": no perspective, every point scaled by focal / distance.
-- Points nearer than near pixels to the eye are not drawn (their faces are dropped).
function D.camera(o)
  o = o or {}
  local c = {mode = o.mode or "perspective", focal = o.focal or 400, distance = o.distance or 400, near = o.near or 8,
             x = o.x, y = o.y}
  if c.distance <= c.near and c.mode == "perspective" then error("hoddraw: camera distance must be over near", 2) end
  return c
end
D.default_camera = D.camera()

-- D.project(cam, x, y, z [, ex, ey]) -> sx, sy, scale (nil when nearer than near): a point in stage pixels (y down, z
-- toward the viewer) on the screen plane, (ex, ey) the vanishing point when the camera has none
local function project(cam, x, y, z, ex, ey)
  ex, ey = cam.x or ex or x, cam.y or ey or y
  local s
  if cam.mode == "ortho" then
    s = cam.focal / cam.distance
  else
    local d = cam.distance - z
    if d < cam.near then return nil end
    s = cam.focal / d
  end
  return ex + (x - ex) * s, ey + (y - ey) * s, s
end
D.project = project

-- D.transform{x, y (stage pixels: where the mesh's origin goes), z = 0, rx, ry, rz (radians: turned about x, then y,
-- then z), scale = 1 (or sx, sy, sz)} -> the 3x3 matrix and offset (also kept in the table as t.m)
function D.transform(t)
  local cx, sx = cos(t.rx or 0), sin(t.rx or 0)
  local cy, sy = cos(t.ry or 0), sin(t.ry or 0)
  local cz, sz = cos(t.rz or 0), sin(t.rz or 0)
  local s = t.scale or 1
  local kx, ky, kz = (t.sx or 1) * s, (t.sy or 1) * s, (t.sz or 1) * s
  local m = t.m or {}
  m[1], m[2], m[3] = cz * cy * kx, (cz * sy * sx - sz * cx) * ky, (cz * sy * cx + sz * sx) * kz
  m[4], m[5], m[6] = sz * cy * kx, (sz * sy * sx + cz * cx) * ky, (sz * sy * cx - cz * sx) * kz
  m[7], m[8], m[9] = -sy * kx, cy * sx * ky, cy * cx * kz
  -- the rotation alone, for normals
  m[10], m[11], m[12] = cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx
  m[13], m[14], m[15] = sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx
  m[16], m[17], m[18] = -sy, cy * sx, cy * cx
  t.m = m
  return m
end

-- D.light{x, y, z (the direction TOWARD the light, the mesh's y-up space; default up, left, front), ambient = 0.35,
-- strength = 1}
function D.light(o)
  o = o or {}
  local x, y, z = o.x or -0.5, o.y or 0.7, o.z or 0.6
  local l = sqrt(x * x + y * y + z * z)
  if not (l > 1e-6) then x, y, z, l = 0, 1, 0, 1 end   -- (no direction: from above)
  return {x = x / l, y = y / l, z = z / l, ambient = o.ambient or 0.35, strength = o.strength or 1}
end
D.default_light = D.light()

-- ================================================================================================ 3D: render

-- scratch (reused every call): the mesh's vertices in stage space and on screen
local WX, WY, WZ, PX, PY, PV = {}, {}, {}, {}, {}, {}
local VIS, KEY, FSH, VI, VC = {}, {}, {}, {}, {}
local CI = {}   -- (corner intensities)
local GX, GY, GU, GV, GC, TIDX = {}, {}, {}, {}, {}, {}   -- (a face's sub-grid)
local function by_depth(a, b) return KEY[a] > KEY[b] end

-- the shaded colour of face f's corner vertex v (or of the face when flat)
local function lit(L, nx, ny, nz)
  if not L then return 1 end
  local d = nx * L.x + ny * L.y + nz * L.z
  if d < 0 then d = 0 end
  return L.ambient + (1 - L.ambient) * d * L.strength
end

-- emits face f's sub-grid (n x n for a quad, n rows of a triangle) into batch b from its corners' stage positions
-- (in emit order k = 1..4: index into the mesh) -> quads emitted
local function emit_face(b, cam, ex, ey, n, ids, quad, uvb, fuv, cols)
  if n == 1 then
    -- (the corners are projected already)
    local i1, i2, i3 = ids[1], ids[2], ids[3]
    local k1, k2, k3 = uvb[1], uvb[2], uvb[3]
    local i4, k4, c4 = i3, k3, cols[3]
    if quad then i4, k4, c4 = ids[4], uvb[4], cols[4] end
    push4(b, PX[i1], PY[i1], fuv[k1], fuv[k1 + 1], cols[1],
          PX[i2], PY[i2], fuv[k2], fuv[k2 + 1], cols[2],
          PX[i3], PY[i3], fuv[k3], fuv[k3 + 1], cols[3],
          PX[i4], PY[i4], fuv[k4], fuv[k4 + 1], c4)
    return 1
  end
  -- the corners' stage positions, uvs and colours
  local ax, ay, az = WX[ids[1]], WY[ids[1]], WZ[ids[1]]
  local bx, by, bz = WX[ids[2]], WY[ids[2]], WZ[ids[2]]
  local cx, cy, cz = WX[ids[3]], WY[ids[3]], WZ[ids[3]]
  local au, av = fuv[uvb[1]], fuv[uvb[1] + 1]
  local bu, bv = fuv[uvb[2]], fuv[uvb[2] + 1]
  local cu, cv = fuv[uvb[3]], fuv[uvb[3] + 1]
  local ca, cb, cc = cols[1], cols[2], cols[3]
  if quad then
    local dx, dy, dz = WX[ids[4]], WY[ids[4]], WZ[ids[4]]
    local du, dv, cd = fuv[uvb[4]], fuv[uvb[4] + 1], cols[4]
    local flat = ca == cb and cb == cc and cc == cd
    local persp, F, Dd = cam.mode ~= "ortho", cam.focal, cam.distance
    local os = F / Dd
    local row, inv = n + 1, 1 / n
    local k = 0
    for i = 0, n do
      local t = i * inv
      -- the row's left (a..d) and right (b..c) ends, then along the row (bilinear, in stage space)
      local lx, ly, lz, lu, lv = ax + (dx - ax) * t, ay + (dy - ay) * t, az + (dz - az) * t, au + (du - au) * t, av + (dv - av) * t
      local rx, ry, rz, ru, rv = bx + (cx - bx) * t, by + (cy - by) * t, bz + (cz - bz) * t, bu + (cu - bu) * t, bv + (cv - bv) * t
      local sx_, sy_, sz_, su_, sv_ = (rx - lx) * inv, (ry - ly) * inv, (rz - lz) * inv, (ru - lu) * inv, (rv - lv) * inv
      local cl, cr
      if not flat then cl, cr = lerp_color(ca, cd, t), lerp_color(cb, cc, t) end
      for j = 0, n do
        local x, y, z = lx + sx_ * j, ly + sy_ * j, lz + sz_ * j
        local sc = persp and F / (Dd - z) or os
        k = k + 1
        GX[k], GY[k] = ex + (x - ex) * sc, ey + (y - ey) * sc
        GU[k], GV[k] = lu + su_ * j, lv + sv_ * j
        GC[k] = flat and ca or lerp_color(cl, cr, j * inv)
      end
    end
    for i = 0, n - 1 do
      local k1 = i * row + 1
      for _ = 1, n do
        local k2 = k1 + 1
        local k3, k4 = k2 + row, k1 + row
        push4(b, GX[k1], GY[k1], GU[k1], GV[k1], GC[k1],
              GX[k2], GY[k2], GU[k2], GV[k2], GC[k2],
              GX[k3], GY[k3], GU[k3], GV[k3], GC[k3],
              GX[k4], GY[k4], GU[k4], GV[k4], GC[k4])
        k1 = k2
      end
    end
    return n * n
  end
  -- a triangle: grid G(i, j) = a + (b - a) j/n + (c - a) i/n, i + j <= n; a pair of small triangles as one
  -- parallelogram quad, the last of each row alone
  local flat = ca == cb and cb == cc
  local persp, F, Dd = cam.mode ~= "ortho", cam.focal, cam.distance
  local os = F / Dd
  local inv = 1 / n
  local k = 0
  for i = 0, n do
    TIDX[i] = k
    local t = i * inv
    for j = 0, n - i do
      local s = j * inv
      local wa = 1 - s - t
      local x, y, z = ax * wa + bx * s + cx * t, ay * wa + by * s + cy * t, az * wa + bz * s + cz * t
      local sc = persp and F / (Dd - z) or os
      k = k + 1
      GX[k], GY[k] = ex + (x - ex) * sc, ey + (y - ey) * sc
      GU[k], GV[k] = au * wa + bu * s + cu * t, av * wa + bv * s + cv * t
      if flat or wa >= 1 then GC[k] = ca
      else GC[k] = lerp_color(ca, lerp_color(cb, cc, t / (s + t)), s + t) end
    end
  end
  local made = 0
  for i = 0, n - 1 do
    local r0, r1 = TIDX[i], TIDX[i + 1]
    for j = 0, n - i - 1 do
      local p1, p2, p4 = r0 + j + 1, r0 + j + 2, r1 + j + 1
      local p3 = j < n - i - 1 and r1 + j + 2 or p4
      push4(b, GX[p1], GY[p1], GU[p1], GV[p1], GC[p1],
            GX[p2], GY[p2], GU[p2], GV[p2], GC[p2],
            GX[p3], GY[p3], GU[p3], GV[p3], GC[p3],
            GX[p4], GY[p4], GU[p4], GV[p4], GC[p4])
      made = made + 1
    end
  end
  return made
end

-- quads a face takes at subdivision n
local function face_cost(quad, n) if quad then return n * n end return n * (n + 1) // 2 end
D.face_cost = face_cost

-- D.render(batch, mesh, t, opts) -> faces drawn, subdivision used, faces cut: draws the mesh into the batch,
-- back faces culled and the rest sorted back to front, then split into smaller faces. t = a D.transform table
-- ({x, y, z, rx, ry, rz, scale}: the matrix is remade from it each call). opts: camera (D.default_camera), color
-- (0xAARRGGBB, white; a face's own colour wins), light (a D.light, or false for none; default D.default_light),
-- smooth (shade per vertex from the mesh's normals), subdivide (1-8, default 2: each face split n x n; lowered,
-- then far faces cut, to stay in the budget), max_quads (300: the most quads one call emits, which keeps a call near
-- 100,000 instructions or under), faces = "front" (default: back faces culled), "back" (only the faces turned away:
-- the far side of an open shape, e.g. a ring's back half drawn behind the body) or "both" (two_sided = true is the
-- same), glow = {batch = an "add" batch, color = 0xAARRGGBB, rim = 2 (power: the glow is strongest on faces seen
-- edge-on; 0 = even)}: each drawn face again into the glow batch, unsplit.
local IDS, UVB, COLS = {}, {}, {}
function D.render(b, mesh, t, o)
  o = o or {}
  local cam = o.camera or D.default_camera
  local L = o.light
  if L == nil then L = D.default_light end
  local base = o.color or 0xFFFFFFFF
  local smooth = o.smooth and mesh.vnx
  local m = D.transform(t)
  local tx, ty, tz = t.x or 0, t.y or 0, t.z or 0
  local ex, ey = cam.x or tx, cam.y or ty
  local vx, vy, vz = mesh.vx, mesh.vy, mesh.vz
  -- vertices: mesh space (y up) -> stage space (y down) -> screen (and with smooth shading, each vertex's colour)
  local persp, F, Dd, near = cam.mode ~= "ortho", cam.focal, cam.distance, cam.near
  local os = F / Dd
  local vnx, vny, vnz = mesh.vnx, mesh.vny, mesh.vnz
  for i = 1, mesh.nv do
    local x, y, z = vx[i], vy[i], vz[i]
    local wx = tx + m[1] * x + m[2] * y + m[3] * z
    local wy = ty - (m[4] * x + m[5] * y + m[6] * z)
    local wz = tz + m[7] * x + m[8] * y + m[9] * z
    WX[i], WY[i], WZ[i] = wx, wy, wz
    local sc = os
    if persp then
      local d = Dd - wz
      if d < near then sc = nil else sc = F / d end
    end
    if sc then PX[i], PY[i], PV[i] = ex + (wx - ex) * sc, ey + (wy - ey) * sc, true else PV[i] = false end
    if smooth and L then
      local ax, ay, az = vnx[i], vny[i], vnz[i]
      local k = lit(L, m[10] * ax + m[11] * ay + m[12] * az, m[13] * ax + m[14] * ay + m[15] * az,
                    m[16] * ax + m[17] * ay + m[18] * az)
      VI[i], VC[i] = k, shade(base, k)
    end
  end
  -- faces: drop the ones with a corner too near, cull the back ones (screen winding), key by depth
  local fa, fb, fc, fd = mesh.fa, mesh.fb, mesh.fc, mesh.fd
  local nvis = 0
  local faces = o.faces or (o.two_sided and "both") or "front"
  local want_front, want_back = faces ~= "back", faces ~= "front"
  for f = 1, mesh.nf do
    local a, bb, c, d = fa[f], fb[f], fc[f], fd[f]
    if PV[a] and PV[bb] and PV[c] and (d == 0 or PV[d]) then
      local area = (PX[a] * PY[bb] - PX[bb] * PY[a]) + (PX[bb] * PY[c] - PX[c] * PY[bb])
      local z
      if d > 0 then
        area = area + (PX[c] * PY[d] - PX[d] * PY[c]) + (PX[d] * PY[a] - PX[a] * PY[d])
        z = (WZ[a] + WZ[bb] + WZ[c] + WZ[d]) * .25
      else
        area = area + (PX[c] * PY[a] - PX[a] * PY[c])
        z = (WZ[a] + WZ[bb] + WZ[c]) / 3
      end
      -- (a face wound counter-clockwise in the mesh's y-up space comes out counter-clockwise on the y-down screen:
      --  a negative area here; it is emitted reversed below, so every quad reaches draw_quads clockwise as its
      --  top-left, top-right, bottom-right, bottom-left order is)
      local front = area < 0
      if (front and want_front) or (not front and want_back and area > 0) then
        nvis = nvis + 1
        VIS[nvis] = f
        KEY[f] = -z       -- (far first: the smallest z, the largest key)
        FSH[f] = front
      end
    end
  end
  for i = nvis + 1, #VIS do VIS[i] = nil end
  if nvis == 0 then return 0, 0, 0 end
  if nvis > 1 then table.sort(VIS, by_depth) end
  -- detail: the biggest subdivision that fits the budget (glow faces counted), then cut the farthest faces
  local glow = o.glow
  local nq, ntri = 0, 0
  for i = 1, nvis do if fd[VIS[i]] > 0 then nq = nq + 1 else ntri = ntri + 1 end end
  local per_glow = glow and 1 or 0
  local n = floor(D.clamp(o.subdivide or 2, 1, 8))
  if n > 1 and B.detail < 1 then n = max(1, floor(n * B.detail + 0.5)) end
  local room = min((B.limit - B.used) // 4, o.max_quads or 300)
  while n > 1 and nq * (face_cost(true, n) + per_glow) + ntri * (face_cost(false, n) + per_glow) > room do n = n - 1 end
  local first, need = 1, nq * (1 + per_glow) + ntri * (1 + per_glow)
  if n == 1 then
    while first <= nvis and need > room do
      need = need - (1 + per_glow)
      first = first + 1
    end
  end
  local cut = first - 1
  if cut > 0 then B.cut, B.cut_total = B.cut + cut * (1 + per_glow), B.cut_total + cut * (1 + per_glow) end
  -- emit, back to front
  local fuv, fcol = mesh.fuv, mesh.fcol
  local fnx, fny, fnz = mesh.fnx, mesh.fny, mesh.fnz
  local drawn = 0
  local gb, gcol, grim = glow and glow.batch, glow and (glow.color or 0x80FFFFFF), glow and (glow.rim or 2)
  for i = first, nvis do
    local f = VIS[i]
    local quad = fd[f] > 0
    local col = fcol[f] or base
    local front = FSH[f]
    local ob = (f - 1) * 8
    -- emit order: clockwise on screen: a front face reversed (a, d, c, b), a back face of a two-sided mesh as wound
    IDS[1], UVB[1] = fa[f], ob + 1
    if quad then
      if not front then IDS[2], IDS[3], IDS[4], UVB[2], UVB[3], UVB[4] = fb[f], fc[f], fd[f], ob + 3, ob + 5, ob + 7
      else IDS[2], IDS[3], IDS[4], UVB[2], UVB[3], UVB[4] = fd[f], fc[f], fb[f], ob + 7, ob + 5, ob + 3 end
    else
      if not front then IDS[2], IDS[3], UVB[2], UVB[3] = fb[f], fc[f], ob + 3, ob + 5
      else IDS[2], IDS[3], UVB[2], UVB[3] = fc[f], fb[f], ob + 5, ob + 3 end
    end
    local k = quad and 4 or 3
    -- the face's normal turned with the mesh (y up), flipped for a back face
    local nx0, ny0, nz0 = fnx[f], fny[f], fnz[f]
    local rnx = m[10] * nx0 + m[11] * ny0 + m[12] * nz0
    local rny = m[13] * nx0 + m[14] * ny0 + m[15] * nz0
    local rnz = m[16] * nx0 + m[17] * ny0 + m[18] * nz0
    if not front then rnx, rny, rnz = -rnx, -rny, -rnz end
    if smooth and L then
      for c = 1, k do
        local v = IDS[c]
        if not front then   -- (a back face's corner: the normal turned round)
          local ax, ay, az = -vnx[v], -vny[v], -vnz[v]
          COLS[c] = shade(col, lit(L, m[10] * ax + m[11] * ay + m[12] * az, m[13] * ax + m[14] * ay + m[15] * az,
                                   m[16] * ax + m[17] * ay + m[18] * az))
        elseif col == base then COLS[c] = VC[v]
        else COLS[c] = shade(col, VI[v]) end
      end
    else
      local c1 = shade(col, lit(L, rnx, rny, rnz))
      COLS[1], COLS[2], COLS[3], COLS[4] = c1, c1, c1, c1
    end
    reserve(face_cost(quad, n))
    emit_face(b, cam, ex, ey, n, IDS, quad, UVB, fuv, COLS)
    if gb then
      local r = 1 - abs(rnz)
      local g = grim > 0 and fade(gcol, r ^ grim) or gcol
      if (g >> 24) > 0 then
        reserve(1)
        COLS[1], COLS[2], COLS[3], COLS[4] = g, g, g, g
        emit_face(gb, cam, ex, ey, 1, IDS, quad, UVB, fuv, COLS)
      end
    end
    drawn = drawn + 1
  end
  return drawn, n, cut
end

-- D.billboard(batch, cam, x, y, z, w, h, color [, angle]): a w x h quad at (x, y, z) that always faces the screen,
-- sized by the camera's perspective (a sprite in the 3D scene: a spark, a glow). false when nearer than near.
function D.billboard(b, cam, x, y, z, w, h, c, angle, ex, ey)
  local sx, sy, s = project(cam or D.default_camera, x, y, z, ex, ey)
  if not sx then return false end
  local hw, hh = w * .5 * s, h * .5 * s
  if angle and angle ~= 0 then
    local ca, sa = cos(angle), sin(angle)
    return b:quad(sx - hw * ca + hh * sa, sy - hw * sa - hh * ca, 0, 0, c,
                  sx + hw * ca + hh * sa, sy + hw * sa - hh * ca, 1, 0, c,
                  sx + hw * ca - hh * sa, sy + hw * sa + hh * ca, 1, 1, c,
                  sx - hw * ca - hh * sa, sy - hw * sa + hh * ca, 0, 1, c)
  end
  return b:rect(sx - hw, sy - hh, sx + hw, sy + hh, c)
end

return D
