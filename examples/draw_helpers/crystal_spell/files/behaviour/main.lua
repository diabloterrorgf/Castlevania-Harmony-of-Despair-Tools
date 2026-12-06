-- Example: a crystal spell drawn with the drawing helpers (hoddraw.lua, copied in beside this file).
-- When a player casts anything (a sub-weapon, a spell, a soul, a glyph...), a textured crystal spins above their head
-- for 3 seconds, a glowing ring turns round their feet (its back half behind the body, its front half in front) and
-- sparks rise from the ring. Visual only: the cast itself is the game's own ("native").
-- The textures are this mod's own pictures (assets.textures: crystal.png, spark.png, drawn by
-- examples/draw_helpers/make_textures.py), which the Mod Loader makes into a sprite; no game art is used.
-- Option "show": "cast" (default) or "always" (the effect stays on: for looking at it, and for the offline tests).
-- How it fits the budgets: one frame costs about 80,000 Lua instructions of the 200,000 a handler may use and about
-- 900 of the 2048 quad corners (README.md "Cost").

local D = require("hoddraw")
local OPT = hod.data("options") or {}
local ALWAYS = OPT.show == "always"
local SECONDS = 3.0

-- the textures (needs a HoD proxy with hod.texture: proxy after 0.8.1)
local CRY_S, CRY_F, SPK_S, SPK_F
if type(hod.texture) == "function" then
  CRY_S, CRY_F = hod.texture("crystal")
  SPK_S, SPK_F = hod.texture("spark")
else
  hod.log("warn", "crystal spell: this HoD proxy has no hod.texture (update the tools): nothing is drawn")
end

-- made once at load (building a mesh costs about 600 instructions a face; a batch's vertex tables 40 each)
local CRYSTAL = D.crystal(12, 30, 20, 6, 6)          -- (6 sides, a short prism belt: 18 faces)
local RING = D.cylinder(44, 8, 24, false)            -- (an open band: the ring round the feet)
local CAM = D.camera{focal = 360, distance = 360}
local LIGHT = D.light{x = -0.4, y = 0.8, z = 0.5, ambient = 0.45}
local tex, glow, ring_back, ring_front, sparks
if CRY_S then
  tex = D.batch(CRY_S, CRY_F, {layer = "front", size = 200})
  -- (the spark's middle is plain white: flat colours take their colour from the vertices)
  local WHITE = {0.4, 0.4, 0.6, 0.6}
  glow = D.batch(SPK_S, SPK_F, {blend = "add", layer = "front", uv = WHITE, size = 64})
  ring_back = D.batch(SPK_S, SPK_F, {blend = "add", relative = "before_body", uv = WHITE, size = 32})
  ring_front = D.batch(SPK_S, SPK_F, {blend = "add", relative = "after_body", uv = WHITE, size = 32})
  sparks = D.batch(SPK_S, SPK_F, {blend = "add", layer = "front", size = 160})
end

local fx = {}   -- player -> {left = seconds, age, spin, ps = particles, rng}

local function start(p)
  local f = fx[p]
  if f then f.left = SECONDS return end
  fx[p] = {left = SECONDS, age = 0, spin = 0, ps = D.particles(120), rng = D.rng(7 + #tostring(p))}
end

hod.on("cast", function(p)
  if p.alive then start(p) end
  return "native"
end)
hod.on("stage_start", function() fx = {} end)

local fade_in = D.ease.out_back
local function draw(p, f, dt)
  local x, y = p.x, p.y
  -- strength: grows in over 0.3 s (overshooting a little), fades over the last 0.5 s
  local k = ALWAYS and 1 or math.min(1, f.left / 0.5)
  local grow = fade_in(math.min(1, f.age / 0.3))
  f.spin = f.spin + dt * 2.4
  D.frame{limit = 1800}

  -- the crystal: above the head, bobbing, spinning, a little tilted toward the viewer
  local cy = y - 96 + math.sin(f.age * 3) * 4
  glow:glow(x, cy, 46 * grow, D.fade(0xA060B0FF, k))
  D.render(tex, CRYSTAL, {x = x, y = cy, ry = f.spin, rx = 0.3, scale = grow},
           {camera = CAM, light = LIGHT, subdivide = 3, color = D.fade(0xFFFFFFFF, k),
            glow = {batch = glow, color = D.fade(0xC080D0FF, k), rim = 1.5}})

  -- the ring round the feet: an open band seen from a little above; its far half behind the body
  local rt = {x = x, y = y - 4, rx = 0.45, ry = -f.spin * 0.5, scale = grow}
  local rc = D.fade(0xB040A0FF, k)
  D.render(ring_back, RING, rt, {camera = CAM, light = false, subdivide = 1, color = rc, faces = "back"})
  D.render(ring_front, RING, rt, {camera = CAM, light = false, subdivide = 1, color = rc, faces = "front"})

  -- sparks rising from the ring
  if f.left > 0.5 or ALWAYS then
    local a = f.rng:range(0, 2 * math.pi)
    f.ps:emit(2, {x = x + math.cos(a) * 44 * grow, y = y - 4 + math.sin(a) * 18 * grow, spread_x = 3, spread_y = 2,
                  speed = 20, speed_var = 10, angle = -math.pi / 2, arc = 0.8, life = 0.9, life_var = 0.3,
                  size = 6, size_end = 2, color = 0xFFA0E0FF, color_end = 0x004080FF, gravity = -60, drag = 0.5,
                  rng = f.rng})
  end
  f.ps:update(dt)
  f.ps:draw(sparks, {rotate = false})

  ring_back:flush()
  ring_front:flush()
  glow:flush()      -- (behind the crystal: drawn first on the same layer)
  tex:flush()
  sparks:flush()
end

hod.on("after_update", function(p, dt)
  if not CRY_S then return end
  dt = dt or 1 / 60
  if ALWAYS and not fx[p] then start(p) end
  local f = fx[p]
  if not f then return end
  if not ALWAYS then f.left = f.left - dt end
  f.age = f.age + dt
  if f.left <= 0 and f.ps.count == 0 then fx[p] = nil return end
  if f.left <= 0 then   -- (the last sparks finish rising)
    f.ps:update(dt)
    D.frame{limit = 1800}
    f.ps:draw(sparks, {rotate = false})
    sparks:flush()
    return
  end
  draw(p, f, dt)
end)
