# Drawing helpers (2D and 3D)

A library for spell effects and other drawings in behaviour mods, built only on the API's own `hod.draw_quads` and
`hod.draw`. It needs no new proxy feature.

| File | What it is |
| --- | --- |
| `hoddraw.lua` | The Lua library. Copy it into your mod. |
| `hoddraw.h` | The same for C mods compiled to WebAssembly: header only, no C library. Use it for heavy meshes and particles. |
| `selftest/` | The Lua library's offline tests (a flat mod folder with `tests/maths.json`). |
| `selftest_wasm/` | The C header's offline tests, compiled to WASM (`build.cmd`). |
| `crystal_spell/` | The example mod: a spinning textured crystal, a glowing ring and sparks round the caster. |
| `make_textures.py` | Draws the example's own textures (`crystal.png`, `spark.png`). |
| `test_draw_helpers.py` | Runs all of the above offline. |

Run the tests (no game needed):

```powershell
py -3 examples\draw_helpers\test_draw_helpers.py
```

## How to use it (Lua)

1. Copy `hoddraw.lua` into your mod as `files/behaviour/hoddraw.lua`.
2. List it as a script: `{"id": "hoddraw", "lua": "files/behaviour/hoddraw.lua"}`.
3. Load it at the top of your main script with `local D = require("hoddraw")`.
4. At load, make your **meshes** and **batches**. Making them costs instructions: a mesh about 600 a face, and a
   batch's vertex tables about 40 each the first time.
5. In a player's update (`after_update` is the usual one), start with `D.frame{limit = 1800}`. Then add shapes to
   batches and `flush()` each batch once.

```lua
local D = require("hoddraw")
local S, F = hod.texture("crystal")                  -- (or hod.sprite(path), frame 0)
local CRYSTAL = D.crystal(12, 30, 20, 6, 6)
local tex  = D.batch(S, F, {layer = "front", size = 200})
local glow = D.batch(S, F, {blend = "add", layer = "front", size = 64})
local spin = 0

hod.on("after_update", function(p, dt)
  D.frame{limit = 1800}
  spin = spin + (dt or 1 / 60) * 2
  glow:glow(p.x, p.y - 96, 40, 0xA060B0FF)
  D.render(tex, CRYSTAL, {x = p.x, y = p.y - 96, ry = spin, rx = 0.3},
           {subdivide = 3, glow = {batch = glow, color = 0xC080D0FF, rim = 1.5}})
  glow:flush()                                       -- (flushed first: drawn behind)
  tex:flush()
end)
```

### A batch is one draw call

A batch collects quads of **one sprite frame** with one set of draw options. `b:flush()` draws them with a single
`hod.draw_quads` call. Things that need another texture, blend, layer or depth go in another batch. Batches draw in
the order you flush them.

Each batch flushes as **one depth**: the game has no depth buffer. Draw the far things first, or split a shape over
two batches (the example's ring has a back half before the body and a front half after it).

## The limits it works inside

- **2048 quad corners and 512 draws a frame** in a player's draw list. Every helper counts against one shared
  budget: `D.frame{limit = 2000}` by default, which leaves a little room for other draws.
  - When something would go over, it is **cut** (not drawn) and counted.
  - The next `D.frame()` lowers `D.budget.detail` (0.25 to 1), so round shapes and subdivisions use fewer pieces. A
    frame well under the limit raises it again.
  - A cut is logged as a warning at most every 600 frames. `quiet = true` turns this off.
- **u/v must be 0 to 1.** `draw_quads` refuses others, so the helpers clamp them. A texture that repeats along a
  strip (`tile`) is split where it wraps.
- **No depth buffer.** A 3D mesh is drawn **back to front** (painter's order): its faces are sorted by depth.
  Back faces are culled (`faces = "front"`).
  - Faces that cross each other can still sort wrong. Keep meshes convex, or split them into parts drawn in order.
  - A negative scale mirrors the mesh, which turns its faces inside out: the culling then drops the wrong side.
    Mirror with a rotation instead.
- **Affine textures.** The game interpolates u/v in screen space with no perspective correction, so a big face in
  perspective looks bent. `D.render` splits each face into n x n pieces (`subdivide`, default 2) to hide this.
- **Corners clockwise on screen:** top-left, top-right, bottom-right, bottom-left. Every helper does this for you,
  including 3D faces turned toward or away from the viewer. Use `b:quad` with your own corners in that order.
- **Draws only from a player's own update** (`after_update`, `frame`, `tick` ...), as `hod.draw_quads` itself.
- **Script time:**
  - Lua: 200,000 instructions a handler call and 1,000,000 a mod a frame.
  - WASM: 2,000,000 ops a call and 4,000,000 a mod a frame.
  - See "Cost" below.

## Reference (Lua: `local D = require("hoddraw")`)

All colours are `0xAARRGGBB` integers. Angles are radians: 0 points right and angles grow clockwise on screen. Points
are stage pixels (as `p.x`, `p.y`; y down). The two helpers drawn with `hod.draw` (`D.text`'s `color`,
`D.afterimages`' `tint`) pass the red, green and blue as `hod.draw`'s tint and multiply the alpha into the opacity;
there an alpha of 0 (a plain `0xRRGGBB`) counts as opaque.

### Numbers, colours, easing, random

| Call | What it does |
| --- | --- |
| `D.clamp(x, a, b)`, `D.lerp(a, b, t)`, `D.smoothstep(a, b, x)` | The usual. |
| `D.argb(a, r, g, b)` | Makes a colour from 0-255 channels. |
| `D.rgb(0xRRGGBB, alpha 0..1)` | Makes a colour with that alpha. |
| `D.channels(c)` | Returns a, r, g, b. |
| `D.lerp_color(c1, c2, t)` | Blends two colours. |
| `D.shade(c, k)` | Multiplies the RGB by k. |
| `D.fade(c, k)` | Multiplies the alpha by k. |
| `D.ease.<name>(t)` | `linear`; `in_` / `out_` / `in_out_` `quad`, `cubic`, `sine`; `in_expo`, `out_expo`, `in_back`, `out_back`, `out_elastic`, `out_bounce`. |
| `D.tween{from, to, time, ease = "out_cubic", delay, loop, yoyo}` | Returns a tween. `tw:update(dt)` returns the value (also `tw.value`); `tw.done` is set at the end; `tw:reset()` starts it again. |
| `D.rng(seed)` | Returns a random source with `r:next()` in [0, 1), `r:range(a, b)` and `r:int(a, b)`. It is xorshift32, because the sandbox has no `math.random`: the same seed gives the same numbers on every machine. |

### Budget

| Call | What it does |
| --- | --- |
| `D.frame{limit = 2000, draws = 480, quiet = false}` | Starts a frame's budget. Call it at the start of each drawing handler call. |
| `D.remaining()` | Corners left this frame. |
| `D.stats()` | Returns `{used, limit, draws, cut, cut_total, detail}`. |
| `D.budget` | The budget table itself. |
| `D.segments(r, max)` | Segments for a round shape of radius r at the current detail. |
| `D.reserve(k)` | Room for k more quads of your own. |

### Batches

| Call | What it does |
| --- | --- |
| `D.batch(sprite, frame, opts)` | Makes a batch. opts: `blend` (`"alpha"` or `"add"`), `layer`, `list`, `depth`, `palette`, `palette_of`, `relative` (all as in `hod.draw_quads`); `uv = {u0, v0, u1, v1}`, the part of the frame the shapes use (e.g. a plain white middle for flat colours); `size`, the quads to make room for now. |
| `b:quad(x1, y1, u1, v1, c1, ... x4, y4, u4, v4, c4)` | One quad, corners in drawing order. |
| `b:tri(...)` | Three corners (a quad with its last corner repeated). |
| `b:count()` | Quads collected so far. |
| `b:clear()` | Drops them; their budget stays spent. |
| `b:flush()` | Draws with one call. Returns true when drawn. |

### 2D shapes (batch methods)

| Call | What it draws |
| --- | --- |
| `rect(x0, y0, x1, y1, c)` | A rectangle. |
| `rect_gradient(x0, y0, x1, y1, tl, tr, br, bl)` | A rectangle with one colour a corner. |
| `line(x1, y1, x2, y2, w, c [, c2])` | A band of width w, coloured c to c2 along it. |
| `beam(x1, y1, x2, y2, w, core, edge [, u0, u1])` | A band with core in the middle and edge on both sides (edge alpha 0 gives a soft beam). |
| `circle(cx, cy, r, c [, {center, segments, angle}])` | A filled disc; `center` gives a radial gradient. |
| `glow(cx, cy, r, c)` | A soft glow (alpha 0 at the edge): use it in an `"add"` batch. |
| `ring(cx, cy, r_in, r_out, c_in [, c_out [, {a0, a1, segments, uv = "around" \| "radial"}]])` | A ring, or an arc of one from a0 to a1. |
| `circle_outline(cx, cy, r, w, c)` | A circle's outline. |
| `arc(cx, cy, r, a0, a1, w, c [, c_out])` | Part of a circle's outline. |
| `pie(cx, cy, r, a0, a1, c [, {center}])` | A pie slice. |
| `polygon({x1, y1, ...}, c [, {center}])` | A filled **convex** polygon. |
| `ngon(cx, cy, r, sides, angle, c)` | A regular polygon. `D.ngon_points(...)` gives its corners. |
| `polygon_outline(points, w, c)` | The outline of any polygon. |
| `star(cx, cy, r_out, r_in, points, angle, c [, center])` | A filled star. |
| `strip(points, {width, color, color2, closed, u0, u1, tile, scroll, miter})` | A band along a path with the texture laid along it. `width` and `color` may be functions of t (0 to 1 along the path). `tile` repeats the texture every so many pixels; animate `scroll` to make it flow. |
| `polyline(points, w, c)` | A strip with one width and colour. |

### Trails and particles

| Call | What it does |
| --- | --- |
| `D.history_points(p, count, step [, dx, dy])` | Returns p's past positions from `hod.body_history`, newest first. `count * step` must stay under 48. |
| `b:trail(p, {count = 8, step = 2, dx, dy, width = 16, color, color2, tile, scroll})` | A ribbon behind p that narrows to its tail. |
| `D.afterimages(p, {count = 4, step = 4, sprite, tint, blend = "add", opacity = 0.6, fade = 0.15, relative, flip_left})` | Copies of p's body as it was, one `hod.draw` each. Returns the draws made. `flip_left` is not checked in the game yet. |
| `D.particles(max)` | A pool of up to 512 particles. |
| `ps:emit(n, opts)` | Adds up to n; the ones that don't fit are counted in `ps.dropped`. opts: `x, y, spread_x, spread_y, speed, speed_var, angle, arc, vx, vy, life, life_var, size, size_end, color, color_end, gravity, drag, spin, spin_var, rng`. |
| `ps:update(dt)` | Moves the particles (gravity in px/s², down; drag is the share of the speed lost a second). |
| `ps:draw(b [, {rotate, stretch}])` | One quad each. `stretch = k` stretches each along its velocity. |
| `ps:clear()` | Removes them all. |

### Text and screen space

| Call | What it does |
| --- | --- |
| `D.text(font, s, x, y [, {scale, color, opacity, space = "world" \| "screen", align, layer, list, depth, blend}])` | Text in the debug font: the `debug-font-art` recipe's sprite (frames 32-126 are ASCII), one `hod.draw` a glyph. `"\n"` starts a new line. |
| `D.to_world(sx, sy)`, `D.to_screen(x, y)` | Convert between the 1280x720 screen and stage pixels through `hod.camera()`. |

### 3D

A mesh lives in its own space: x right, **y up**, z toward the viewer. Faces have 3 or 4 corners, counter-clockwise
seen from the side that is drawn.

| Call | What it does |
| --- | --- |
| `D.mesh{verts, faces = {{a, b, c [, d], uv = {...}, color}}, normals, convex}` | A custom mesh. `convex = true` turns every face outward. |
| `D.cube(size)` | A cube. |
| `D.crystal(r, top, bottom, sides [, belt])` | A crystal: two tips, a ring of corners and an optional prism belt. |
| `D.octahedron(r)` | An octahedron. |
| `D.sphere(r, lon, lat)` | A sphere with smooth normals. |
| `D.torus(R, r, seg, tseg)` | A torus with smooth normals. |
| `D.plane(w, h)` | A flat card. |
| `D.cylinder(r, h, seg [, caps])` | A cylinder. Without caps it is an open band. |
| `D.camera{mode = "perspective" \| "ortho", focal = 400, distance = 400, near = 8, x, y}` | A camera. A point at depth z is scaled by `focal / (distance - z)` toward the vanishing point (x, y). If x and y are left out, each object uses its own position; give `hod.camera()`'s centre for one shared point. With focal equal to distance, z = 0 is drawn 1:1. |
| `D.project(cam, x, y, z [, ex, ey])` | Returns sx, sy, scale, or nil when the point is nearer than `near`. |
| `D.light{x, y, z, ambient = 0.35, strength = 1}` | A light. x, y, z point **toward** the light. |
| `D.render(b, mesh, t, opts)` | Draws the mesh. Returns faces drawn, the subdivision used, and faces cut. `t = {x, y, z, rx, ry, rz, scale}`. opts: see below. |
| `D.billboard(b, cam, x, y, z, w, h, c [, angle])` | A card that always faces the viewer, scaled by its depth. |

`D.render` opts:

- `camera`; `color`; `light` (false for none);
- `smooth`: shades per vertex;
- `subdivide`: 1-8, default 2;
- `max_quads`: default 300;
- `faces`: `"front"`, `"back"` or `"both"`;
- `glow = {batch, color, rim}`: each face again in an additive batch, strongest edge-on.

## C (WebAssembly): `hoddraw.h`

The same design, for heavy meshes and particles. The same frame takes a much smaller share of a WASM call's budget
than of a Lua call's, and under half as much of the engine-wide frame budget (see "Cost").

To use it:

- `#include "hoddraw.h"` in **one** .c file. It defines `memset` and `memcpy` itself.
- Build with the flags in `examples/wasm/README.md`, but start with more memory: `-Wl,--initial-memory=1048576`.
  A batch is 41 KB and a mesh about 40 KB, so make them `static`.

| C | Lua equivalent |
| --- | --- |
| `hd_frame(limit)` | `D.frame` |
| `hd_reserve(k)`, `hd_remaining()`, `hd_b` | `D.reserve`, `D.remaining`, `D.budget` |
| `hd_batch_init(&b, sprite, frame, HD_ADD \| HD_LAYER(HD_FRONT))`, `hd_batch_uv`, `hd_quad`, `hd_count`, `hd_clear`, `hd_flush` | `D.batch` (flags: `HD_ADD`, `HD_BEFORE_BODY`, `HD_LAYER(l)`; `b.depth`) and its methods |
| `hd_rect`, `hd_line`, `hd_circle`, `hd_glow`, `hd_ring`, `hd_star`, `hd_strip` | The 2D shapes (`hd_strip` takes a float array and widths/colours from start to end) |
| `hd_particles_init`, `hd_emit(&ps, &rng, n, &opts)`, `hd_particles_update`, `hd_particles_draw` | `D.particles` (opts: `hd_emit_opts`; `color_end_set = 1` to use `color_end`) |
| `hd_cube`, `hd_crystal`, `hd_sphere`, `hd_torus`, `hd_cylinder`, `hd_plane`; `hd_vertex`, `hd_face`, `hd_orient_convex` | The meshes (512 vertices and 512 faces at most; set `HD_MESH_VERTS` / `HD_MESH_FACES` before the include) |
| `hd_camera_persp(focal, distance)`, `hd_camera_ortho`, `hd_project`, `hd_light_make(x, y, z, ambient)` | `D.camera`, `D.project`, `D.light` |
| `hd_render(&b, &mesh, &transform, &opts)` | `D.render` (opts: `hd_render_opts`; a zeroed field takes the default named in the header) |
| `hd_sin`, `hd_cos`, `hd_sqrt`, `hd_lerp_color`, `hd_shade`, `hd_fade`, `hd_ease_*`, `hd_rng_*` | The maths |

Text, trails and afterimages are Lua only: they are a few draws each and cost little.

Where a zeroed C field differs from the Lua default:

- `hd_render_opts.light = 0` is **no shading** (Lua: `D.default_light`); pass `hd_light_make(...)` to shade.
  `glow_rim` takes whole and half powers only (1, 1.5, 2 ...).
- `hd_transform.scale = 0` means 1 (Lua: scale 0 draws nothing). Use a tiny scale such as 0.001 to grow from nothing.
- `hd_emit_opts` has no Lua defaults: set `speed`, `arc` (`HD_TAU` for every direction), `life`, `size` and
  `size_end` yourself. C particles don't spin or stretch.
- A mesh builder that needs more than `HD_MESH_VERTS` vertices or `HD_MESH_FACES` faces leaves the faces past the
  limit out (a sphere of 32 x 16 needs 561 vertices: raise `HD_MESH_VERTS`, or use fewer segments).
- `hd_rng_next` gives the Lua `D.rng` sequence for the same seed to 24 bits (float precision).

## Cost

Measured with `hodtools test` (the real engine against a mock). Lua numbers are instructions; WASM numbers are ops.

| Frame | Lua | WASM (C) |
| --- | --- | --- |
| The example spell: crystal (subdivide 3) + glow, ring halves, 120-160 sparks | ~81,000 (40% of a call) | ~340,000 (17% of a call) |
| A sphere 16 x 12, smooth shading, subdivide 2 (236 quads) | ~136,000 | ~370,000 |
| A torus, 80 faces, smooth | ~71,000-82,000 | - |
| 400 particles, update and draw | - | ~490,000 |
| 250 rectangles | ~31,000 | - |
| One subdivided piece of a face | ~210-290 | - |

- **Lua:** keep one handler's drawing under about 150,000 instructions. `max_quads = 300` keeps a `D.render` call
  near 100,000.
- **WASM:** the same frames take under a fifth of a call's 2,000,000 ops. The engine-wide frame budget counts a WASM
  op as a tenth of a Lua instruction.

## The example: `crystal_spell/`

When a player casts anything, the effect runs for 3 seconds:

- a textured crystal spins above their head with an additive rim glow;
- a ring turns round their feet, its back half behind the body and its front half in front;
- sparks rise from the ring.

The option `show = "always"` keeps the effect on.

The textures are the mod's own PNGs (`files/behaviour/crystal.png`, `spark.png`, drawn by `make_textures.py`). The
Mod Loader makes them into a sprite through `behaviour.assets.textures`, and the script reads them with
`hod.texture(id)`. No game art is used.

`hod.texture` arrived with the textures change (proxy after 0.8.1). Without it, the example logs one warning and draws
nothing.

## What isn't checked in the game yet

All of this is checked offline only: the maths, the budgets, and that the engine accepts the calls. Not yet seen in
the game:

- how it looks;
- that the clockwise corner order matches what the game draws;
- the ring's before/after-body split;
- that `flip_left` afterimages face the right way.

See `docs/research/TEST_STATUS_INDEX.md`.
