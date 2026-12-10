-- The drawing helpers' offline tests (hoddraw.lua): the maths, run in the real behaviour engine by
--   python tools/hodtools.py test examples/draw_helpers/selftest
-- Each player update runs the next group and logs "PASS <group> (<n> checks)" or "FAIL <group>: <what>"; the
-- group after a costly one logs its instruction count ("cost <group> <n>", hod.debug.stats). tests/maths.json
-- expects every PASS and no FAIL. hoddraw.lua here must be the same bytes as ../hoddraw.lua
-- (examples/draw_helpers/test_draw_helpers.py checks it).
local D = require("hoddraw")
local ART = hod.sprite("data/opd/skill/dbg/p_dbg00.opd")   -- (only for the engine group: the draw calls are accepted)

local fails, checks, group = {}, 0, "?"
local function ok(cond, what)
  checks = checks + 1
  if not cond then fails[#fails + 1] = what end
end
local function near(a, b, eps, what) ok(a ~= nil and b ~= nil and math.abs(a - b) <= (eps or 1e-6),
  string.format("%s: %s vs %s", what, tostring(a), tostring(b))) end

-- a batch that is never drawn: its vertex list is read back
local function sink(o) return D.batch(ART, 0, o) end
local function quads(b)   -- {{x1, y1, u1, v1, c1, ... x4 ...}, ...}
  local out = {}
  for q = 0, b.n // 4 - 1 do
    local t = {}
    for k = 1, 4 do local v = b.V[q * 4 + k] for i = 1, 5 do t[#t + 1] = v[i] end end
    out[#out + 1] = t
  end
  return out
end
local function area(q)   -- the shoelace area of a quad (y down: clockwise on screen is positive)
  local s = 0
  for k = 0, 3 do
    local j = (k + 1) % 4
    s = s + q[k * 5 + 1] * q[j * 5 + 2] - q[j * 5 + 1] * q[k * 5 + 2]
  end
  return s / 2
end
local function all_clockwise(b, what)
  for i, q in ipairs(quads(b)) do
    if area(q) < -1e-6 then ok(false, what .. ": quad " .. i .. " is counter-clockwise") return end
  end
  ok(true, what)
end
local function uv_in_range(b, what)
  for i = 1, b.n do
    local v = b.V[i]
    if v[3] < 0 or v[3] > 1 or v[4] < 0 or v[4] > 1 then ok(false, what .. ": uv out of 0..1 at " .. i) return end
    if math.type(v[5]) ~= "integer" or v[5] < 0 or v[5] > 0xFFFFFFFF then ok(false, what .. ": colour at " .. i) return end
  end
  ok(true, what)
end
-- every mesh's faces point outward (from the centre; the torus from its tube's centre line)
local function outward(m, name, centre)
  local bad = 0
  for f = 1, m.nf do
    local cx, cy, cz, k = 0, 0, 0, 0
    for _, v in ipairs({m.fa[f], m.fb[f], m.fc[f], m.fd[f]}) do
      if v > 0 then cx, cy, cz, k = cx + m.vx[v], cy + m.vy[v], cz + m.vz[v], k + 1 end
    end
    cx, cy, cz = cx / k, cy / k, cz / k
    local ox, oy, oz = 0, 0, 0
    if centre then ox, oy, oz = centre(cx, cy, cz) end
    if m.fnx[f] * (cx - ox) + m.fny[f] * (cy - oy) + m.fnz[f] * (cz - oz) <= 0 then bad = bad + 1 end
  end
  ok(bad == 0, name .. ": " .. bad .. " faces point inward")
end

local FREE = {limit = 2048}
local ORB, BAND = D.sphere(80, 24, 16), D.cylinder(40, 8, 16, false)   -- (meshes are made at load: building one costs ~600 instructions a face)

local G = {}

-- -------------------------------------------------------------------------------------------- projection
G[#G + 1] = {"projection", function()
  local cam = D.camera{focal = 400, distance = 400}
  local x, y, s = D.project(cam, 100, 50, 0, 0, 0)
  near(x, 100, 1e-9, "z 0 x") near(y, 50, 1e-9, "z 0 y") near(s, 1, 1e-9, "z 0 scale")
  x, y, s = D.project(cam, 100, 50, 200, 0, 0)
  near(x, 200, 1e-9, "z 200 x") near(y, 100, 1e-9, "z 200 y") near(s, 2, 1e-9, "z 200 scale")
  x, y, s = D.project(cam, 100, 50, -400, 0, 0)
  near(s, 0.5, 1e-9, "z -400 scale") near(x, 50, 1e-9, "z -400 x")
  ok(D.project(cam, 0, 0, 395, 0, 0) == nil, "nearer than near is not drawn")
  x = D.project(cam, 110, 10, 200, 10, 10)
  near(x, 210, 1e-9, "the vanishing point")
  local camv = D.camera{focal = 400, distance = 400, x = 0, y = 0}
  x = D.project(camv, 110, 10, 200, 10, 10)
  near(x, 220, 1e-9, "the camera's own vanishing point wins")
  local ortho = D.camera{mode = "ortho", focal = 200, distance = 400}
  x, y, s = D.project(ortho, 100, 40, 300, 0, 0)
  near(s, 0.5, 1e-9, "ortho scale ignores z") near(x, 50, 1e-9, "ortho x")
  -- the transform: +90 degrees about y turns +x into -z; about z turns +x into +y (y up)
  local m = D.transform{ry = math.pi / 2}
  near(m[1], 0, 1e-9, "ry x->x") near(m[4], 0, 1e-9, "ry x->y") near(m[7], -1, 1e-9, "ry x->z")
  m = D.transform{rz = math.pi / 2}
  near(m[4], 1, 1e-9, "rz x->y")
  m = D.transform{rx = math.pi / 2}
  near(m[8], 1, 1e-9, "rx y->z")
  m = D.transform{scale = 2, ry = 0.3}
  near(m[1], 2 * math.cos(0.3), 1e-9, "scale in the matrix") near(m[10], math.cos(0.3), 1e-9, "rotation kept apart")
  -- a mesh vertex lands where the matrix says: y up in the mesh, y down on the stage
  D.frame(FREE)
  local b = sink()
  local pm = D.mesh{verts = {{-10, -10, 0}, {10, -10, 0}, {10, 10, 0}, {-10, 10, 0}}, faces = {{1, 2, 3, 4}}}
  D.render(b, pm, {x = 500, y = 300}, {camera = cam, light = false, subdivide = 1})
  local q = quads(b)[1]
  ok(q ~= nil, "a plane facing the viewer is drawn")
  if q then
    -- emitted reversed (a, d, c, b): a = (-10, -10) mesh -> stage (490, 310)
    near(q[1], 490, 1e-9, "corner a x") near(q[2], 310, 1e-9, "corner a y (y flipped)")
    near(q[6], 490, 1e-9, "corner d x") near(q[7], 290, 1e-9, "corner d y")
    near(q[3], 0, 1e-9, "corner a u") near(q[4], 1, 1e-9, "corner a v")
  end
end}

-- -------------------------------------------------------------------------------------------- culling and winding
G[#G + 1] = {"culling", function()
  D.frame(FREE)
  local cube = D.cube(40)
  local function drawn(t, o)
    local b = sink()
    local n = D.render(b, cube, t, o or {light = false, subdivide = 1})
    all_clockwise(b, "cube quads reach draw_quads clockwise")
    b:clear()
    return n
  end
  ok(drawn{x = 0, y = 0} == 1, "an unturned cube shows its front face only: " .. drawn{x = 0, y = 0})
  ok(drawn{x = 0, y = 0, ry = 0.5} == 2, "turned about y: two faces")
  ok(drawn{x = 0, y = 0, ry = 0.5, rx = 0.5} == 3, "turned about x and y: three faces")
  for i = 0, 15 do
    local n = drawn{x = 0, y = 0, rx = i * 0.37, ry = i * 0.91, rz = i * 0.13}
    ok(n >= 1 and n <= 3, "a cube never shows more than 3 faces (" .. n .. ")")
  end
  -- a plane seen from behind: culled, unless two-sided
  local pl = D.plane(32, 32)
  local b = sink()
  ok(D.render(b, pl, {x = 0, y = 0, ry = math.pi}, {light = false}) == 0, "a plane's back is culled")
  ok(D.render(b, pl, {x = 0, y = 0, ry = math.pi}, {light = false, two_sided = true, subdivide = 1}) == 1,
     "two_sided draws the back")
  all_clockwise(b, "the back face of a two-sided plane is turned clockwise too")
  b:clear()
  -- an open band seen from a little above: front + back = both, and both halves come out clockwise
  local band, bt = BAND, {x = 0, y = 0, rx = 0.45}
  local nf = D.render(b, band, bt, {light = false, subdivide = 1, faces = "front"})
  local nb = D.render(b, band, bt, {light = false, subdivide = 1, faces = "back"})
  all_clockwise(b, "front and back halves clockwise")
  b:clear()
  local nboth = D.render(b, band, bt, {light = false, subdivide = 1, faces = "both"})
  ok(nf > 0 and nb > 0 and nf + nb == nboth and nboth == 16, "faces front " .. nf .. " + back " .. nb .. " = both " .. nboth)
  b:clear()
end}

G[#G + 1] = {"mesh normals", function()
  local c1 = D.cube(10) outward(c1, "cube")
  local o1 = D.octahedron(10) outward(o1, "octahedron")
  local k1 = D.crystal(10, 30, 20, 6, 8) outward(k1, "crystal with a belt")
  ok(c1.nf == 6 and o1.nf == 8 and k1.nf == 18, "face counts")
end}
G[#G + 1] = {"sphere normals", function()
  local s1 = D.sphere(10, 10, 6) outward(s1, "sphere")
  ok(s1.nf == 60, "sphere face count")
end}
G[#G + 1] = {"cylinder normals", function()
  local y1 = D.cylinder(10, 30, 8) outward(y1, "cylinder")
  ok(y1.nf == 24, "cylinder face count")
end}
G[#G + 1] = {"torus normals", function()
  local t1 = D.torus(30, 8, 12, 6)
  outward(t1, "torus", function(x, _, z) local l = math.sqrt(x * x + z * z) return x / l * 30, 0, z / l * 30 end)
  ok(t1.nf == 72, "torus face count")
end}
G[#G + 1] = {"convex orientation", function()
  -- convex auto-orientation fixes a face given the wrong way round
  local m = D.mesh{verts = {{-5, -5, 5}, {5, -5, 5}, {5, 5, 5}, {-5, 5, 5}, {0, 0, -5}},
                   faces = {{4, 3, 2, 1}, {1, 2, 5}, {2, 3, 5}, {3, 4, 5}, {4, 1, 5}}, convex = true}
  outward(m, "convex = true turns faces outward")
end}

G[#G + 1] = {"2D winding", function()
  D.frame(FREE)
  -- the 2D shapes reach draw_quads clockwise
  local b = sink()
  b:rect(0, 0, 10, 10, -1 & 0xFFFFFFFF) b:line(0, 0, 50, 20, 4, 0xFFFFFFFF) b:beam(0, 0, -30, 40, 8, 0xFFFFFFFF, 0)
  b:circle(0, 0, 20, 0xFFFFFFFF) b:ring(0, 0, 10, 20, 0xFFFFFFFF) b:pie(0, 0, 20, 0.2, 2.5, 0xFFFFFFFF)
  b:arc(0, 0, 30, -1, 1, 4, 0xFFFFFFFF) b:star(0, 0, 30, 12, 5, 0, 0xFFFFFFFF)
  b:polyline({0, 0, 40, 10, 60, 50, 20, 70}, 6, 0xFFFFFFFF) b:ngon(0, 0, 20, 7, 0.1, 0xFFFFFFFF)
  b:polygon({0, 0, 40, 0, 40, 30, 0, 30}, 0xFFFFFFFF)
  b:polygon({0, 0, 0, 30, 40, 30, 40, 0}, 0xFFFFFFFF)   -- (counter-clockwise on screen: turned round)
  all_clockwise(b, "2D shapes are clockwise")
  uv_in_range(b, "2D shapes keep u/v in 0..1 and colours whole")
  b:clear()
end}

G[#G + 1] = {"beam budget and NaN", function()
  -- a beam needs room for both its quads: with room for one it draws nothing and spends nothing
  D.frame{limit = 8}
  local b = sink()
  ok(b:quad(0, 0, 0, 0, -1, 1, 0, 1, 0, -1, 1, 1, 1, 1, -1, 0, 1, 0, 1, -1), "one quad fits")
  local used = D.budget.used
  ok(b:beam(0, 0, 30, 0, 4, 0xFFFFFFFF, 0) == false, "a beam with room for one quad is cut")
  ok(D.budget.used == used and b:count() == 1, "the cut beam spent and drew nothing")
  -- NaN inputs draw nothing and leave the budget numbers whole
  D.frame{limit = 2000}
  local nan = 0 / 0
  b:clear()
  b:line(0, 0, nan, 5, 4, -1) b:beam(nan, 0, 3, 3, 4, -1, 0) b:ring(0, 0, 5, 9, -1, -1, {a0 = nan, a1 = 3})
  b:pie(0, 0, 5, nan, 3, -1) b:polyline({0, 0, nan, 4, 8, 8}, 4, -1)
  ok(b:count() == 0, "NaN shapes draw nothing")
  ok(D.reserve(nan) == 0 and D.budget.used == D.budget.used and D.budget.cut == D.budget.cut, "reserve(NaN) is nothing")
  D.frame{limit = nan}
  ok(D.budget.limit == 2000, "a NaN limit is ignored")
  b:clear()
  D.frame(FREE) D.budget.detail, D.budget.cut = 1, 0   -- (leave the budget as the other groups expect it)
end}

-- -------------------------------------------------------------------------------------------- sort order
G[#G + 1] = {"sort", function()
  D.frame(FREE)
  -- 24 overlapping quads facing the viewer at shuffled depths, each with its own colour: drawn far to near
  local r = D.rng(7)
  local verts, faces, zs = {}, {}, {}
  for i = 1, 24 do
    local z = r:range(-150, 150)
    zs[i] = z
    local x, y = r:range(-20, 20), r:range(-20, 20)
    local k = #verts
    verts[k + 1], verts[k + 2], verts[k + 3], verts[k + 4] =
      {x - 10, y - 10, z}, {x + 10, y - 10, z}, {x + 10, y + 10, z}, {x - 10, y + 10, z}
    faces[i] = {k + 1, k + 2, k + 3, k + 4, color = 0xFF000000 | i}
  end
  local m = D.mesh{verts = verts, faces = faces}
  local b = sink()
  local n = D.render(b, m, {x = 0, y = 0}, {light = false, subdivide = 1})
  ok(n == 24, "all 24 drawn (" .. n .. ")")
  local last = -math.huge
  local order_ok = true
  for _, q in ipairs(quads(b)) do
    local z = zs[q[5] & 0xFF]
    if z < last then order_ok = false end
    last = z
  end
  ok(order_ok, "faces come out far to near")
  b:clear()
  -- the same with the mesh turned half a turn about y: the order turns round (z becomes -z)
  n = D.render(b, m, {x = 0, y = 0, ry = math.pi}, {light = false, subdivide = 1, two_sided = true})
  last = math.huge
  order_ok = true
  for _, q in ipairs(quads(b)) do
    local z = zs[q[5] & 0xFF]
    if z > last then order_ok = false end
    last = z
  end
  ok(n == 24 and order_ok, "turned round: near (now far) first")
  b:clear()
  -- a subdivided face's pieces stay together, after the faces behind it
  local two = D.mesh{verts = {{-20, -20, 50}, {20, -20, 50}, {20, 20, 50}, {-20, 20, 50},
                              {-20, -20, -50}, {20, -20, -50}, {20, 20, -50}, {-20, 20, -50}},
                     faces = {{1, 2, 3, 4, color = 0xFF000001}, {5, 6, 7, 8, color = 0xFF000002}}}
  D.render(b, two, {x = 0, y = 0}, {light = false, subdivide = 3})
  local seq = {}
  for _, q in ipairs(quads(b)) do seq[#seq + 1] = q[5] & 0xFF end
  ok(#seq == 18 and seq[1] == 2 and seq[9] == 2 and seq[10] == 1 and seq[18] == 1,
     "the far face's 9 pieces, then the near face's 9: " .. table.concat(seq, ","))
  b:clear()
end}

-- -------------------------------------------------------------------------------------------- subdivision
G[#G + 1] = {"subdivision", function()
  D.frame(FREE)
  local ortho = D.camera{mode = "ortho"}
  local pl = D.plane(60, 60)
  local b = sink()
  local n, sub = D.render(b, pl, {x = 100, y = 100}, {camera = ortho, light = false, subdivide = 3})
  ok(n == 1 and sub == 3 and b:count() == 9, "a quad at subdivide 3 is 9 quads (" .. b:count() .. ")")
  all_clockwise(b, "the pieces are clockwise")
  -- the pieces tile the face exactly: their areas add up to 60 x 60
  local total = 0
  for _, q in ipairs(quads(b)) do total = total + area(q) end
  near(total, 3600, 1e-6, "the pieces cover the face")
  -- the middle piece's corners are on the thirds, with the matching u/v
  local q = quads(b)[5]
  near(q[1], 90, 1e-9, "middle piece x") near(q[2], 110, 1e-9, "middle piece y")
  near(q[3], 1 / 3, 1e-9, "middle piece u") near(q[4], 2 / 3, 1e-9, "middle piece v")
  b:clear()
  -- a triangle at subdivide 3: 6 quads (3 parallelograms + 3 single triangles), covering it
  local tri = D.mesh{verts = {{-30, -30, 0}, {30, -30, 0}, {0, 30, 0}}, faces = {{1, 2, 3}}}
  n, sub = D.render(b, tri, {x = 0, y = 0}, {camera = ortho, light = false, subdivide = 3})
  ok(b:count() == 6, "a triangle at subdivide 3 is 6 quads (" .. b:count() .. ")")
  total = 0
  for _, qq in ipairs(quads(b)) do total = total + area(qq) end
  near(total, 0.5 * 60 * 60, 1e-6, "the pieces cover the triangle")
  ok(D.face_cost(false, 4) == 10 and D.face_cost(true, 4) == 16, "face costs")
  b:clear()
  -- perspective: the middle grid point is the projected middle of the tilted face, not the middle of the corners
  local cam = D.camera{focal = 300, distance = 300}
  n = D.render(b, pl, {x = 0, y = 0, ry = 0.9}, {camera = cam, light = false, subdivide = 2})
  local mx, my = D.project(cam, 0, 0, 0, 0, 0)
  local found = false
  for i = 1, b.n do
    local v = b.V[i]
    if math.abs(v[1] - mx) < 1e-6 and math.abs(v[2] - my) < 1e-6 then found = true end
  end
  ok(n == 1 and found, "the subdivided grid is projected point by point")
  -- the 2D middle of the corners is not on the grid (affine would put it there)
  local q4 = quads(b)
  local ax = (q4[1][1] + q4[2][6] + q4[4][11] + q4[3][16]) / 4
  ok(math.abs(ax - mx) > 0.5, "the corners' 2D middle differs from the projected middle (" .. ax .. ")")
  b:clear()
end}

-- -------------------------------------------------------------------------------------------- the budget
G[#G + 1] = {"budget", function()
  D.frame{limit = 40, quiet = true}   -- (10 quads)
  local b = sink()
  ok(b:circle(0, 0, 50, 0xFFFFFFFF, {segments = 64}) == false, "a 32-quad circle in a 10-quad budget says so")
  ok(b:count() == 10, "it draws the 10 that fit (" .. b:count() .. ")")
  ok(D.budget.used == 40 and D.budget.cut == 22, "used 40, cut 22: " .. D.budget.used .. ", " .. D.budget.cut)
  ok(b:rect(0, 0, 1, 1, 0xFFFFFFFF) == false, "nothing more fits")
  b:clear()
  D.frame{limit = 2048}
  near(D.budget.detail, 0.7, 1e-9, "a cut frame lowers the detail")
  local s1 = D.segments(100)
  D.budget.detail = 1
  local s2 = D.segments(100)
  ok(s1 < s2 and s1 % 2 == 0 and s2 % 2 == 0, "lower detail, fewer (even) segments: " .. s1 .. " < " .. s2)
  for _ = 1, 30 do D.frame() end
  near(D.budget.detail, 1, 1e-9, "a quiet frame raises it back (capped at 1)")
end}
G[#G + 1] = {"budget: big mesh", function()
  local b = sink()
  -- a big mesh: subdivision is lowered to fit, never past the limit
  D.frame{limit = 2048}
  local orb = ORB
  local n, sub, cut = D.render(b, orb, {x = 0, y = 0, ry = 0.3}, {light = false, subdivide = 4})
  ok(sub < 4 and cut == 0, "subdivision lowered: " .. sub .. ", cut " .. cut)
  ok(D.budget.used <= 2048 and b.n <= 2048, "inside the limit: " .. D.budget.used)
  ok(b:count() * 4 == D.budget.used, "every reserved corner was emitted")
  b:clear()
end}
G[#G + 1] = {"budget: tiny", function()
  local b, orb = sink(), ORB
  local n, sub, cut
  -- a tiny budget: subdivision 1 and the farthest faces cut, the nearest kept
  D.frame{limit = 80, quiet = true}   -- (20 quads)
  n, sub, cut = D.render(b, orb, {x = 0, y = 0, ry = 0.3}, {light = false, subdivide = 3})
  ok(sub == 1 and n == 20 and cut > 0, "20 faces drawn, the rest cut: " .. n .. ", " .. cut)
  ok(D.budget.cut == cut, "the cut faces are counted")
  b:clear()
end}
G[#G + 1] = {"budget: glow and draws", function()
  local b, n, sub = sink(), nil, nil
  -- the glow faces are counted in the same budget
  D.frame{limit = 2048}
  D.budget.detail = 1   -- (the frame before cut on purpose: detail was lowered)
  local gb = sink{blend = "add"}
  n, sub = D.render(b, D.cube(40), {x = 0, y = 0, ry = 0.5, rx = 0.4},
                    {subdivide = 3, glow = {batch = gb, color = 0xFFFFFFFF, rim = 0}})
  ok(n == 3 and b:count() == 27 and gb:count() == 3, "glow: one unsplit face each: " .. gb:count())
  ok(D.budget.used == 4 * 30, "glow faces in the budget: " .. D.budget.used)
  b:clear() gb:clear()
  -- the draw count
  D.frame{draws = 2, quiet = true}
  local function one() local bb = sink() bb.args = {source = {ART, 0}, verts = bb.V} bb:rect(0, 0, 1, 1, -1 & 0xFFFFFFFF) return bb end
  local b1, b2, b3 = one(), one(), one()
  b1:flush() b2:flush()
  ok(b3:flush() == false and D.budget.draws == 2, "a third draw over draws = 2 is refused")
  D.frame{limit = 2000, draws = 480, quiet = false}
end}

-- -------------------------------------------------------------------------------------------- particles
G[#G + 1] = {"particles", function()
  D.frame(FREE)
  local ps = D.particles(50)
  ok(ps:emit(80, {x = 0, y = 0, life = 1}) == 50, "only 50 fit")
  ok(ps.count == 50 and ps.dropped == 30, "count 50, dropped 30")
  ok(ps:emit(5, {}) == 0 and ps.dropped == 35, "a full pool takes none")
  ok(D.particles(10000).max == 512, "the pool is capped at 512")
  for _ = 1, 61 do ps:update(1 / 60) end
  ok(ps.count == 0, "all gone after their life: " .. ps.count)
end}
G[#G + 1] = {"particle motion", function()
  -- gravity: semi-implicit Euler, 60 steps of 1/60 s at 100 px/s² -> 100 * (1/3600) * (60 * 61 / 2)
  local ps = D.particles(4)
  ps:emit(1, {x = 0, y = 0, speed = 0, life = 5, gravity = 100})
  for _ = 1, 60 do ps:update(1 / 60) end
  near(ps.y[1], 100 / 3600 * 1830, 1e-6, "gravity") near(ps.vy[1], 100, 1e-6, "speed after 1 s")
  -- drag slows it
  ps:clear()
  ps:emit(1, {x = 0, y = 0, speed = 100, angle = 0, arc = 0, life = 5, drag = 0.5})
  for _ = 1, 60 do ps:update(1 / 60) end
  ok(ps.vx[1] < 70 and ps.vx[1] > 50, "drag: " .. ps.vx[1])
end}
G[#G + 1] = {"particle drawing", function()
  -- the same seed, the same particles
  local a, c = D.particles(8), D.particles(8)
  a:emit(8, {rng = D.rng(99), speed = 50, speed_var = 20, life = 1, life_var = .5})
  c:emit(8, {rng = D.rng(99), speed = 50, speed_var = 20, life = 1, life_var = .5})
  local same = true
  for i = 1, 8 do if a.vx[i] ~= c.vx[i] or a.life[i] ~= c.life[i] then same = false end end
  ok(same, "particles are repeatable from a seed")
end}
G[#G + 1] = {"particle quads", function()
  -- draw: one quad each, cut at the budget; colours fade to alpha 0
  local p = D.particles(100)
  p:emit(100, {life = 2, size = 6, color = 0xFFFF8000})
  for _ = 1, 10 do p:update(1 / 20) end
  D.frame{limit = 200, quiet = true}   -- (50 quads)
  local b = sink()
  ok(p:draw(b) == 50 and b:count() == 50 and D.budget.cut == 50, "50 drawn, 50 cut")
  local al = b.V[1][5] >> 24
  ok(al < 255 and al > 0, "the colour is fading: alpha " .. al)
  all_clockwise(b, "particle quads clockwise")
  b:clear()
  D.frame(FREE)
  p:draw(b, {stretch = 0.05})
  all_clockwise(b, "stretched particle quads clockwise")
  b:clear()
  -- the rng
  local r = D.rng(1)
  local lo, hi = 1, 0
  for _ = 1, 500 do local v = r:next() if v < lo then lo = v end if v > hi then hi = v end end
  ok(lo >= 0 and hi < 1 and lo < 0.05 and hi > 0.95, "rng in [0, 1)")
end}

-- -------------------------------------------------------------------------------------------- strips, colours, easing
G[#G + 1] = {"strips and easing", function()
  D.frame(FREE)
  local b = sink()
  -- a 100 px line with the texture repeating every 30 px: split at 30, 60, 90
  b:strip({0, 0, 100, 0}, {width = 10, color = 0xFFFFFFFF, tile = 30})
  ok(b:count() == 4, "tile 30 over 100 px: 4 quads (" .. b:count() .. ")")
  local q = quads(b)
  near(q[1][3], 0, 1e-9, "first u0") near(q[1][8], 1, 1e-9, "first u1")
  near(q[4][3], 0, 1e-9, "last u0") near(q[4][8], 10 / 30, 1e-9, "last u1")
  near(q[2][1], 30, 1e-9, "split at 30")
  uv_in_range(b, "strip u/v in range")
  b:clear()
  -- a scrolled tile ends exactly on a repeat: u 1, not 0
  b:strip({0, 0, 60, 0}, {width = 4, color = 0xFFFFFFFF, tile = 30})
  ok(b:count() == 2, "an exact 2 repeats: 2 quads (" .. b:count() .. ")")
  near(quads(b)[2][8], 1, 1e-9, "ends on u 1")
  b:clear()
  -- a bend keeps its width (the miter)
  b:strip({0, 0, 50, 0, 50, 50}, {width = 10, color = 0xFFFFFFFF})
  local v = b.V
  local jx, jy = v[2][1], v[2][2]   -- (the first quad's right side at the bend)
  near(math.sqrt((jx - 50) ^ 2 + jy ^ 2), 5 * math.sqrt(2), 1e-6, "the corner's join is a miter")
  b:clear()
  b:polygon_outline({0, 0, 40, 0, 40, 40, 0, 40}, 4, 0xFFFFFFFF)
  ok(b:count() == 4, "a closed square outline is 4 quads")
  b:clear()
  -- the stretched-vs-tiled u of a gradient strip with a width function
  b:strip({0, 0, 10, 0, 20, 0}, {width = function(t) return 10 * (1 - t) end, color = 0xFF0000FF, color2 = 0x00FF0000})
  ok(b.V[1][5] == 0xFF0000FF and b.V[6][5] == 0x00FF0000, "the gradient's ends")
  near(math.abs(b.V[6][2] - b.V[7][2]), 0, 1e-9, "width 0 at the end")
  b:clear()
  -- colours
  ok(D.argb(255, 255, 128, 0) == 0xFFFF8000, "argb")
  ok(D.rgb(0x112233, 0.5) == 0x80112233, "rgb with alpha")
  ok(D.lerp_color(0xFF000000, 0xFFFFFFFF, 0.5) == 0xFF808080, "lerp_color")
  ok(D.shade(0xFF808080, 0.5) == 0xFF404040 and D.shade(0xFF808080, 3) == 0xFFFFFFFF, "shade")
  ok(D.fade(0xFF123456, 0.5) == 0x80123456, "fade")
  -- easing: every curve starts at 0 and ends at 1
  for name, f in pairs(D.ease) do
    near(f(0), 0, 1e-9, name .. "(0)") near(f(1), 1, 1e-9, name .. "(1)")
  end
  near(D.ease.in_out_cubic(0.5), 0.5, 1e-9, "in_out_cubic(0.5)")
  local tw = D.tween{from = 10, to = 20, time = 0.5, ease = "out_quad"}
  for _ = 1, 15 do tw:update(1 / 60) end
  ok(not tw.done and tw.value > 15 and tw.value < 20, "half way, past the middle (out_quad): " .. tw.value)
  for _ = 1, 20 do tw:update(1 / 60) end
  ok(tw.done and tw.value == 20, "a tween ends on its target")
  local yo = D.tween{from = 0, to = 1, time = 1, loop = true, yoyo = true}
  yo:update(1.5)
  near(yo.value, 0.5, 1e-9, "yoyo comes back")
  local dl = D.tween{from = 0, to = 1, time = 1, delay = 0.5}
  dl:update(0.25)
  ok(dl.value == 0, "a delay holds the start")
end}

-- -------------------------------------------------------------------------------------------- the engine takes the draws
G[#G + 1] = {"engine", function(p)
  D.frame(FREE)
  local b = D.batch(ART, 0, {blend = "add", layer = "front"})
  b:circle(p.x or 0, p.y or 0, 20, 0xFFFFFFFF)
  local ok1 = b:flush()
  ok(type(ok1) == "boolean", "hod.draw_quads took the batch")
  D.render(b, D.crystal(), {x = 0, y = 0, ry = 1}, {subdivide = 2})
  ok(type(b:flush()) == "boolean", "a rendered mesh draws")
  ok(D.text(ART, "HP 99", 10, 10, {scale = 2, color = 0xFFFF00}) >= 0, "text draws")
  if hod.body_history then
    local pts = D.history_points(p, 6, 2)
    ok(type(pts) == "table", "history points")
    ok(D.afterimages(p, {count = 3}) >= 0, "afterimages")
  end
  -- 0xAARRGGBB colours reach hod.draw as tint 0xRRGGBB (the engine refuses more: an error that turns the mod off),
  -- the alpha as opacity; a plain 0xRRGGBB (alpha 0) stays opaque. hod.draw is wrapped to read the args the real
  -- one gets; hod.body_history is stood in for so the afterimages are drawn offline.
  local real_draw, real_hist, seen = hod.draw, hod.body_history, {}
  hod.draw = function(s, f, x, y, a) seen[#seen + 1] = {tint = a and a.tint, opacity = a and a.opacity} return real_draw(s, f, x, y, a) end
  hod.body_history = function() return 0, 0, 0, 1 end
  local okt, err = pcall(function()
    seen = {}
    ok(D.text(ART, "A", 10, 10, {color = 0x80FFFF00}) == 1, "ARGB text draws a glyph")
    ok(seen[1] and seen[1].tint == 0xFFFF00, "ARGB text: tint 0xFFFF00")
    near(seen[1] and seen[1].opacity, 0x80 / 255, 1e-9, "ARGB text: the alpha as opacity")
    seen = {}
    D.text(ART, "A", 10, 10, {color = 0xFF0000})
    ok(seen[1] and seen[1].tint == 0xFF0000 and seen[1].opacity == nil, "plain RGB text: opaque (no opacity)")
    seen = {}
    D.text(ART, "A", 10, 10, {color = D.rgb(0x00FF00, 0.5), opacity = 0.5})
    near(seen[1] and seen[1].opacity, 0.5 * 0x80 / 255, 1e-9, "ARGB text: alpha times opacity")
    seen = {}
    ok(D.afterimages(p, {count = 2, sprite = ART, tint = 0x80FF0000}) == 2, "ARGB afterimages draw")
    ok(#seen == 2 and seen[1].tint == 0xFF0000 and seen[2].tint == 0xFF0000, "ARGB afterimages: tint 0xFF0000")
    near(seen[2] and seen[2].opacity, 0.6 * 0x80 / 255, 1e-9, "ARGB afterimages: the newest's opacity")
    near(seen[1] and seen[1].opacity, 0.15 * 0x80 / 255, 1e-9, "ARGB afterimages: the oldest's fade")
  end)
  hod.draw, hod.body_history = real_draw, real_hist
  ok(okt, "ARGB colours: " .. tostring(err))
end}

-- -------------------------------------------------------------------------------------------- the cost of a spell's frame
local spin, ps, crystal, ringt = 0, D.particles(160), D.crystal(14, 34, 22, 6, 6), D.tween{from = 0.6, to = 1.4, time = 1.2,
                                                                                        loop = true, yoyo = true}
local function spell_frame(p, sub)
  D.frame{limit = 2000}
  local x, y = (p.x or 0), (p.y or 0) - 60
  spin = spin + 0.05
  local tex = D.batch(ART, 0, {layer = "front"})
  local add = D.batch(ART, 0, {blend = "add", layer = "front"})
  ringt:update(1 / 60)
  add:glow(x, y, 48, 0x60A0E0FF)
  add:ring(x, y + 40, 30 * ringt.value, 38 * ringt.value, 0x0060C0FF, 0xC060C0FF)
  D.render(tex, crystal, {x = x, y = y, ry = spin, rx = 0.25}, {subdivide = sub, color = 0xFFC0E0FF,
           glow = {batch = add, color = 0xA080C0FF}})
  ps:emit(4, {x = x, y = y + 40, spread_x = 24, speed = 40, angle = -math.pi / 2, arc = 1, life = 0.8, life_var = .3,
              size = 5, size_end = 1, color = 0xFFA0E0FF, gravity = -30})
  ps:update(1 / 60)
  ps:draw(add)
  tex:flush()
  add:flush()
end
G[#G + 1] = {"spell frame 1", function(p) spell_frame(p, 3) end}
for i = 2, 45 do   -- (one frame an update: each handler call has its own budget)
  G[#G + 1] = {"spell frame " .. i, function(p) spell_frame(p, 3) if i == 45 then ok(ps.count > 100, "particles: " .. ps.count) end end}
end

-- mesh-heavy frames: an orb and a torus (made at load), subdivided as far as the budget and max_quads let them
local ORB2, TORUS = D.sphere(60, 16, 10), D.torus(80, 14, 20, 8)
local HB = D.batch(ART, 0, {layer = "front", size = 300})
for _, c in ipairs({{"heavy orb", ORB2, {x = 0, y = 0, ry = 0.4}, 3}, {"heavy torus", TORUS, {x = 0, y = 0, rx = 1.1}, 2}}) do
  G[#G + 1] = {c[1], function()
    D.frame{limit = 2048}
    local n, s = D.render(HB, c[2], c[3], {subdivide = c[4], smooth = true})
    ok(D.budget.used <= 2048 and HB:count() <= 300, "inside the limit and max_quads")
    hod.log("info", string.format("%s: %d faces at subdivide %d, %d quads", c[1], n, s, HB:count()))
    HB:flush()
  end}
end

local next_group, prev_name = 1, nil
local function cost_of_last()
  local st = hod.debug and hod.debug.stats and hod.debug.stats()
  if not st or not st.handlers then return nil end
  for _, h in ipairs(st.handlers) do if h.name == "after_update" then return h.last, h.max end end
end
hod.on("after_update", function(p)
  if prev_name then
    local last = cost_of_last()
    if last then hod.log("info", string.format("cost %s %d", prev_name, last)) end
    prev_name = nil
  end
  local g = G[next_group]
  if not g then return end
  next_group = next_group + 1
  group, fails, checks = g[1], {}, 0
  g[2](p)
  if #fails == 0 then hod.log("info", string.format("PASS %s (%d checks)", group, checks))
  else hod.log("warn", string.format("FAIL %s: %s", group, table.concat(fails, "; "):sub(1, 900))) end
  prev_name = group
end)
