// hoddraw.h: the drawing helpers for WebAssembly behaviour mods written in C (the C side of hoddraw.lua), for heavy
// meshes and particles. Header only, no C library: #include it in ONE .c file of your module (it defines memset and
// memcpy, which clang calls for struct copies). Build as examples/wasm/README.md says (clang --target=wasm32
// -mcpu=mvp -O2 -nostdlib -fno-builtin ...). Reference and limits: examples/draw_helpers/README.md.
//
// The same rules as the Lua version: hod.draw_quads draws quads of one sprite frame (4 corners each, clockwise on
// screen: top-left, top-right, bottom-right, bottom-left), x/y stage pixels, u/v 0..1 (clamped here), colour
// 0xAARRGGBB; 2048 corners and 512 draws a frame in a player's draw list; draws only from a player's own update; no
// depth buffer (one depth a call: meshes are drawn back to front) and affine textures (faces are split). Budgets:
// 2,000,000 WASM ops a handler call and 4,000,000 a mod a frame (README.md "Cost": a spell-like frame is ~340,000).
//
// Use:
//   static hd_batch tex;                                     // (a batch is 41 KB: make them static)
//   hd_batch_init(&tex, sprite, frame, HD_ADD | HD_LAYER(HD_FRONT));
//   static hd_mesh crystal;  hd_crystal(&crystal, 12, 30, 20, 6, 6);   // (meshes once, in hod_init)
//   in an update handler: hd_frame(1800); hd_render(&tex, &crystal, &t, &opts); hd_flush(&tex);
#ifndef HODDRAW_H
#define HODDRAW_H

#ifndef HD_IMP
#define HD_IMP(n) __attribute__((import_module("hod"), import_name(n)))
#endif
HD_IMP("draw_quads") int hd_imp_draw_quads(int sprite, int frame, const void* verts, int count, int flags);
HD_IMP("draw_quads_layer") int hd_imp_draw_quads_layer(int sprite, int frame, const void* verts, int count, int flags,
                                                       double depth, int layer);

typedef unsigned int hd_u32;

// clang emits calls to these for struct copies and zeroing (no bulk memory in the MVP)
void* memset(void* d, int c, unsigned long n) {
  unsigned char* p = (unsigned char*)d;
  while (n--) *p++ = (unsigned char)c;
  return d;
}
void* memcpy(void* d, const void* s, unsigned long n) {
  unsigned char* p = (unsigned char*)d;
  const unsigned char* q = (const unsigned char*)s;
  while (n--) *p++ = *q++;
  return d;
}

// ============================================================================================== maths

#define HD_PI 3.14159265358979f
#define HD_TAU 6.28318530717959f
static inline float hd_sqrt(float x) { return __builtin_sqrtf(x); }
static inline float hd_abs(float x) { return x < 0 ? -x : x; }
static inline float hd_floor(float x) { return __builtin_floorf(x); }
static inline float hd_min(float a, float b) { return a < b ? a : b; }
static inline float hd_max(float a, float b) { return a > b ? a : b; }
static inline float hd_clamp(float x, float a, float b) { return x < a ? a : (x > b ? b : x); }
static inline float hd_lerp(float a, float b, float t) { return a + (b - a) * t; }
// sin on [-pi, pi] after reduction: an odd polynomial (error under 2e-6)
static float hd_sin(float x) {
  x = x - HD_TAU * hd_floor(x / HD_TAU + 0.5f);
  if (x > HD_PI * 0.5f) x = HD_PI - x;
  else if (x < -HD_PI * 0.5f) x = -HD_PI - x;
  float x2 = x * x;
  return x * (1.0f + x2 * (-1.6666667e-1f + x2 * (8.3333310e-3f + x2 * (-1.9840874e-4f + x2 * 2.7525562e-6f))));
}
static inline float hd_cos(float x) { return hd_sin(x + HD_PI * 0.5f); }

// ============================================================================================== colours

static inline hd_u32 hd_c255(float x) { x = x + 0.5f; return !(x >= 0) ? 0u : (x > 255.0f ? 255u : (hd_u32)x); }
static inline hd_u32 hd_argb(float a, float r, float g, float b) {
  return hd_c255(a) << 24 | hd_c255(r) << 16 | hd_c255(g) << 8 | hd_c255(b);
}
static hd_u32 hd_lerp_color(hd_u32 c1, hd_u32 c2, float t) {
  if (c1 == c2 || t <= 0) return c1;
  if (t >= 1) return c2;
  hd_u32 out = 0;
  for (int s = 0; s < 32; s += 8) {
    float a = (float)(c1 >> s & 255), b = (float)(c2 >> s & 255);
    out |= hd_c255(a + (b - a) * t) << s;
  }
  return out;
}
// red, green and blue times k (alpha kept)
static hd_u32 hd_shade(hd_u32 c, float k) {
  if (k == 1.0f) return c;
  return (c & 0xFF000000u) | hd_c255((float)(c >> 16 & 255) * k) << 16 | hd_c255((float)(c >> 8 & 255) * k) << 8 |
         hd_c255((float)(c & 255) * k);
}
// alpha times k
static hd_u32 hd_fade(hd_u32 c, float k) {
  if (k >= 1.0f) return c;
  return hd_c255((float)(c >> 24) * k) << 24 | (c & 0xFFFFFFu);
}

// ============================================================================================== easing

static float hd_ease_out_quad(float t) { return t * (2 - t); }
static float hd_ease_in_out_quad(float t) { return t < 0.5f ? 2 * t * t : -1 + (4 - 2 * t) * t; }
static float hd_ease_out_cubic(float t) { t -= 1; return t * t * t + 1; }
static float hd_ease_in_out_cubic(float t) { if (t < 0.5f) return 4 * t * t * t; t = 2 * t - 2; return t * t * t / 2 + 1; }
static float hd_ease_out_back(float t) { const float c = 1.70158f; t -= 1; return 1 + (c + 1) * t * t * t + c * t * t; }
static float hd_ease_in_out_sine(float t) { return (1 - hd_cos(HD_PI * t)) / 2; }

// ============================================================================================== random

typedef struct { hd_u32 s; } hd_rng;
static inline void hd_rng_seed(hd_rng* r, hd_u32 seed) { r->s = seed ? seed : 0x9E3779B9u; }
// [0, 1): xorshift32 (the Lua version's D.rng sequence for the same seed, to float precision: 24 bits)
static float hd_rng_next(hd_rng* r) {
  hd_u32 x = r->s;
  x ^= x << 13;
  x ^= x >> 17;
  x ^= x << 5;
  r->s = x;
  return (float)(x >> 8) * (1.0f / 16777216.0f);
}
static inline float hd_rng_range(hd_rng* r, float a, float b) { return a + (b - a) * hd_rng_next(r); }

// ============================================================================================== the frame budget

#define HD_MAX_VERTS 2048
#define HD_MAX_DRAWS 512
typedef struct {
  int limit, used, draws, draw_limit, cut, cut_total, frames;
  float detail;
} hd_budget;
static hd_budget hd_b = {2000, 0, 0, 480, 0, 0, 0, 1.0f};

// hd_frame(limit): at the start of each drawing handler call (0 keeps the last limit). A frame that cut quads lowers
// hd_b.detail (0.25..1: shapes use that share of their segments); one well under the limit raises it again.
static void hd_frame(int limit) {
  hd_b.frames++;
  if (hd_b.cut > 0) hd_b.detail = hd_max(0.25f, hd_b.detail * 0.7f);
  else if (hd_b.used < hd_b.limit * 6 / 10 && hd_b.detail < 1) hd_b.detail = hd_min(1.0f, hd_b.detail + 0.02f);
  if (limit > 0) hd_b.limit = limit > HD_MAX_VERTS ? HD_MAX_VERTS : (limit < 4 ? 4 : limit);
  hd_b.used = hd_b.draws = hd_b.cut = 0;
}
static inline int hd_remaining(void) { return hd_b.limit - hd_b.used; }
// room for k more quads; the rest are counted as cut
static int hd_reserve(int k) {
  if (k <= 0) return 0;
  int room = (hd_b.limit - hd_b.used) / 4;
  if (room < 0) room = 0;
  if (k <= room) { hd_b.used += 4 * k; return k; }
  hd_b.used += 4 * room;
  hd_b.cut += k - room;
  hd_b.cut_total += k - room;
  return room;
}
static int hd_segments(float r, int max_seg) {
  int n = (int)(hd_sqrt(hd_max(r, 1)) * 4 * hd_b.detail);
  if (n < 6) n = 6;
  if (n > max_seg) n = max_seg;
  return n + (n & 1);
}

// ============================================================================================== batches

typedef struct { float x, y, u, v; hd_u32 c; } hd_vert;   // (the ABI's 20 bytes)
#define HD_ADD 1                   // flags: additive
#define HD_BEFORE_BODY 4           //        drawn before the body (when no layer is set)
#define HD_LAYER(l) ((l + 1) << 8) //        exactly on a layer: HD_FAR 0, HD_BG 2, HD_CHARACTERS 3, HD_FRONT 5, HD_FRONT_PERS 6
#define HD_FAR 0
#define HD_BG 2
#define HD_CHARACTERS 3
#define HD_FRONT 5
#define HD_FRONT_PERS 6
typedef struct {
  int sprite, frame, flags, n;
  double depth;                    // (with a layer: the draw's depth; default 0)
  float u0, v0, us, vs;            // (the part of the frame shapes map onto)
  hd_vert v[HD_MAX_VERTS];
} hd_batch;

static void hd_batch_init(hd_batch* b, int sprite, int frame, int flags) {
  b->sprite = sprite, b->frame = frame, b->flags = flags, b->n = 0, b->depth = 0;
  b->u0 = 0, b->v0 = 0, b->us = 1, b->vs = 1;
}
// the part of the frame the shapes map their texture onto
static inline void hd_batch_uv(hd_batch* b, float u0, float v0, float u1, float v1) {
  b->u0 = u0, b->v0 = v0, b->us = u1 - u0, b->vs = v1 - v0;
}
static inline void hd_push(hd_batch* b, float x, float y, float u, float v, hd_u32 c) {
  if (b->n >= HD_MAX_VERTS) return;   // (a batch left unflushed across frames: whole quads dropped, never overrun)
  hd_vert* p = &b->v[b->n++];
  u = b->u0 + u * b->us;
  v = b->v0 + v * b->vs;
  p->x = x, p->y = y, p->u = u < 0 ? 0 : (u > 1 ? 1 : u), p->v = v < 0 ? 0 : (v > 1 ? 1 : v), p->c = c;
}
// one quad (4 corners, clockwise on screen) -> 1, or 0 when the budget is spent
static int hd_quad(hd_batch* b, float x1, float y1, float u1, float v1, hd_u32 c1, float x2, float y2, float u2,
                   float v2, hd_u32 c2, float x3, float y3, float u3, float v3, hd_u32 c3, float x4, float y4,
                   float u4, float v4, hd_u32 c4) {
  if (!hd_reserve(1)) return 0;
  hd_push(b, x1, y1, u1, v1, c1), hd_push(b, x2, y2, u2, v2, c2);
  hd_push(b, x3, y3, u3, v3, c3), hd_push(b, x4, y4, u4, v4, c4);
  return 1;
}
static inline int hd_count(const hd_batch* b) { return b->n / 4; }
static inline void hd_clear(hd_batch* b) { b->n = 0; }
// draws the batch with one draw_quads call and empties it -> 1 drawn, 0 not (empty, draw list full, draws spent)
static int hd_flush(hd_batch* b) {
  int n = b->n, ok = 0;
  b->n = 0;
  if (!n) return 0;
  if (hd_b.draws >= hd_b.draw_limit) { hd_b.cut++, hd_b.cut_total++; return 0; }
  hd_b.draws++;
  int layer = (b->flags >> 8) - 1;
  if (layer >= 0) ok = hd_imp_draw_quads_layer(b->sprite, b->frame, b->v, n, b->flags & 5, b->depth, layer);
  else ok = hd_imp_draw_quads(b->sprite, b->frame, b->v, n, b->flags & 5);
  return ok;
}

// ============================================================================================== 2D shapes

static int hd_rect(hd_batch* b, float x0, float y0, float x1, float y1, hd_u32 c) {
  return hd_quad(b, x0, y0, 0, 0, c, x1, y0, 1, 0, c, x1, y1, 1, 1, c, x0, y1, 0, 1, c);
}
static int hd_line(hd_batch* b, float x1, float y1, float x2, float y2, float w, hd_u32 c1, hd_u32 c2) {
  float dx = x2 - x1, dy = y2 - y1, len = hd_sqrt(dx * dx + dy * dy);
  if (!(len > 1e-6f)) return 1;   // (a zero or NaN length)
  float nx = -dy / len * w * 0.5f, ny = dx / len * w * 0.5f;
  return hd_quad(b, x1 - nx, y1 - ny, 0, 0, c1, x2 - nx, y2 - ny, 1, 0, c2, x2 + nx, y2 + ny, 1, 1, c2, x1 + nx,
                 y1 + ny, 0, 1, c1);
}
// a filled disc (center colour cc in the middle: a radial gradient), segments 0 = automatic; 2 segments a quad
static int hd_circle(hd_batch* b, float cx, float cy, float r, hd_u32 c, hd_u32 cc, int segments) {
  int n = segments > 0 ? segments + (segments & 1) : hd_segments(r, 64);
  float step = HD_TAU / n;
  int k = hd_reserve(n / 2);
  for (int q = 0; q < k; q++) {
    float a = q * 2 * step;
    float c0 = hd_cos(a), s0 = hd_sin(a), c1 = hd_cos(a + step), s1 = hd_sin(a + step);
    float c2 = hd_cos(a + 2 * step), s2 = hd_sin(a + 2 * step);
    hd_push(b, cx, cy, 0.5f, 0.5f, cc);
    hd_push(b, cx + c0 * r, cy + s0 * r, 0.5f + c0 * 0.5f, 0.5f + s0 * 0.5f, c);
    hd_push(b, cx + c1 * r, cy + s1 * r, 0.5f + c1 * 0.5f, 0.5f + s1 * 0.5f, c);
    hd_push(b, cx + c2 * r, cy + s2 * r, 0.5f + c2 * 0.5f, 0.5f + s2 * 0.5f, c);
  }
  return k == n / 2;
}
// a soft glow: c in the middle, alpha 0 at the edge (best in an additive batch)
static inline int hd_glow(hd_batch* b, float cx, float cy, float r, hd_u32 c) {
  return hd_circle(b, cx, cy, r, c & 0xFFFFFFu, c, 0);
}
// a ring (a0 < a1 for an arc; a1 - a0 >= 2 pi for a whole one): u along it, v outer (0) to inner (1)
static int hd_ring(hd_batch* b, float cx, float cy, float r0, float r1, hd_u32 ci, hd_u32 co, float a0, float a1,
                   int segments) {
  float span = a1 - a0;
  if (!(span > 0)) return 1;   // (also NaN)
  int n = segments > 0 ? segments : (int)(hd_segments(r1, 64) * span / HD_TAU + 0.5f);
  if (n < 2) n = 2;
  float step = span / n;
  int k = hd_reserve(n);
  for (int i = 0; i < k; i++) {
    float aa = a0 + i * step, ab = aa + step;
    float ca = hd_cos(aa), sa = hd_sin(aa), cb = hd_cos(ab), sb = hd_sin(ab);
    float ua = (float)i / n, ub = (float)(i + 1) / n;
    hd_push(b, cx + ca * r1, cy + sa * r1, ua, 0, co), hd_push(b, cx + cb * r1, cy + sb * r1, ub, 0, co);
    hd_push(b, cx + cb * r0, cy + sb * r0, ub, 1, ci), hd_push(b, cx + ca * r0, cy + sa * r0, ua, 1, ci);
  }
  return k == n;
}
// a filled star: one quad a point
static int hd_star(hd_batch* b, float cx, float cy, float ro, float ri, int points, float angle, hd_u32 c, hd_u32 cc) {
  float half = HD_PI / points, inv = ro > 0 ? 0.5f / ro : 0;
  int k = hd_reserve(points);
  for (int i = 0; i < k; i++) {
    float a = angle + i * 2 * half;
    float xa = hd_cos(a - half) * ri, ya = hd_sin(a - half) * ri, xt = hd_cos(a) * ro, yt = hd_sin(a) * ro;
    float xb = hd_cos(a + half) * ri, yb = hd_sin(a + half) * ri;
    hd_push(b, cx, cy, 0.5f, 0.5f, cc);
    hd_push(b, cx + xa, cy + ya, 0.5f + xa * inv, 0.5f + ya * inv, c);
    hd_push(b, cx + xt, cy + yt, 0.5f + xt * inv, 0.5f + yt * inv, c);
    hd_push(b, cx + xb, cy + yb, 0.5f + xb * inv, 0.5f + yb * inv, c);
  }
  return k == points;
}
// a band along a path of m points (xy = x1, y1, x2, y2, ...): width w0 -> w1 and colour c0 -> c1 along it, the
// texture's u u0 -> u1 (stretched); mitred joins (at most 2 x the width)
static int hd_strip(hd_batch* b, const float* xy, int m, float w0, float w1, hd_u32 c0, hd_u32 c1, float u0, float u1) {
  if (m < 2) return 1;
  float total = 0;
  for (int i = 1; i < m; i++) {
    float dx = xy[2 * i] - xy[2 * i - 2], dy = xy[2 * i + 1] - xy[2 * i - 1];
    total += hd_sqrt(dx * dx + dy * dy);
  }
  if (!(total > 1e-6f)) return 1;   // (also NaN)
  float s = 0, prx = 0, pry = 0, plx = 0, ply = 0, pu = u0;
  hd_u32 pc = c0;
  for (int i = 0; i < m; i++) {
    float x = xy[2 * i], y = xy[2 * i + 1], tx = 0, ty = 0, n1x = 0, n1y = 0;
    int has1 = 0;
    if (i > 0) {
      float dx = x - xy[2 * i - 2], dy = y - xy[2 * i - 1], l = hd_sqrt(dx * dx + dy * dy);
      s += l;
      if (l > 1e-6f) tx += dx / l, ty += dy / l, n1x = -dy / l, n1y = dx / l, has1 = 1;
    }
    if (i < m - 1) {
      float dx = xy[2 * i + 2] - x, dy = xy[2 * i + 3] - y, l = hd_sqrt(dx * dx + dy * dy);
      if (l > 1e-6f) {
        tx += dx / l, ty += dy / l;
        if (!has1) n1x = -dy / l, n1y = dx / l;
      }
    }
    float l = hd_sqrt(tx * tx + ty * ty), nx = n1x, ny = n1y;
    if (l > 1e-6f) {
      nx = -ty / l, ny = tx / l;
      float ref = nx * n1x + ny * n1y, sc = 1 / hd_max(ref, 0.5f);
      nx *= sc, ny *= sc;
    }
    float t = s / total, hw = hd_lerp(w0, w1, t) * 0.5f;
    hd_u32 c = hd_lerp_color(c0, c1, t);
    float u = hd_lerp(u0, u1, t);
    float rx = x - nx * hw, ry = y - ny * hw, lx = x + nx * hw, ly = y + ny * hw;
    if (i > 0) {
      if (!hd_reserve(1)) return 0;
      hd_push(b, prx, pry, pu, 0, pc), hd_push(b, rx, ry, u, 0, c), hd_push(b, lx, ly, u, 1, c);
      hd_push(b, plx, ply, pu, 1, pc);
    }
    prx = rx, pry = ry, plx = lx, ply = ly, pu = u, pc = c;
  }
  return 1;
}

// ============================================================================================== particles

#define HD_MAX_PARTICLES 512
typedef struct {
  int max, count, dropped;
  float x[HD_MAX_PARTICLES], y[HD_MAX_PARTICLES], vx[HD_MAX_PARTICLES], vy[HD_MAX_PARTICLES];
  float age[HD_MAX_PARTICLES], life[HD_MAX_PARTICLES], s0[HD_MAX_PARTICLES], s1[HD_MAX_PARTICLES];
  float g[HD_MAX_PARTICLES], drag[HD_MAX_PARTICLES];
  hd_u32 c0[HD_MAX_PARTICLES], c1[HD_MAX_PARTICLES];
} hd_particles;
typedef struct {
  float x, y, spread_x, spread_y, speed, speed_var, angle, arc, vx, vy, life, life_var, size, size_end, gravity, drag;
  hd_u32 color, color_end;   // (color_end 0 with color_end_set 0: the start colour with alpha 0)
  int color_end_set;
} hd_emit_opts;
static void hd_particles_init(hd_particles* ps, int max) {
  ps->max = max > HD_MAX_PARTICLES ? HD_MAX_PARTICLES : (max < 0 ? 0 : max);
  ps->count = ps->dropped = 0;
}
// adds up to n particles -> how many (the rest counted in ps->dropped)
static int hd_emit(hd_particles* ps, hd_rng* r, int n, const hd_emit_opts* o) {
  int k = ps->max - ps->count;
  if (k > n) k = n;
  if (k < n) ps->dropped += n - k;
  hd_u32 ce = o->color_end_set ? o->color_end : (o->color & 0xFFFFFFu);
  for (int j = 0; j < k; j++) {
    int i = ps->count++;
    float a = o->angle + (hd_rng_next(r) - 0.5f) * o->arc;
    float s = o->speed + (hd_rng_next(r) * 2 - 1) * o->speed_var;
    ps->x[i] = o->x + (hd_rng_next(r) * 2 - 1) * o->spread_x;
    ps->y[i] = o->y + (hd_rng_next(r) * 2 - 1) * o->spread_y;
    ps->vx[i] = hd_cos(a) * s + o->vx, ps->vy[i] = hd_sin(a) * s + o->vy;
    ps->age[i] = 0, ps->life[i] = hd_max(1e-3f, o->life + (hd_rng_next(r) * 2 - 1) * o->life_var);
    ps->s0[i] = o->size, ps->s1[i] = o->size_end;
    ps->c0[i] = o->color, ps->c1[i] = ce, ps->g[i] = o->gravity, ps->drag[i] = o->drag;
  }
  return k;
}
static void hd_particles_update(hd_particles* ps, float dt) {
  int i = 0;
  while (i < ps->count) {
    float a = ps->age[i] + dt;
    if (a >= ps->life[i]) {
      int j = --ps->count;
      ps->x[i] = ps->x[j], ps->y[i] = ps->y[j], ps->vx[i] = ps->vx[j], ps->vy[i] = ps->vy[j];
      ps->age[i] = ps->age[j], ps->life[i] = ps->life[j], ps->s0[i] = ps->s0[j], ps->s1[i] = ps->s1[j];
      ps->c0[i] = ps->c0[j], ps->c1[i] = ps->c1[j], ps->g[i] = ps->g[j], ps->drag[i] = ps->drag[j];
      continue;
    }
    ps->age[i] = a;
    if (ps->drag[i] > 0) {
      float k = hd_max(0, 1 - ps->drag[i] * dt);
      ps->vx[i] *= k, ps->vy[i] *= k;
    }
    ps->vy[i] += ps->g[i] * dt;
    ps->x[i] += ps->vx[i] * dt, ps->y[i] += ps->vy[i] * dt;
    i++;
  }
}
// one upright quad a particle -> quads drawn (cut at the budget)
static int hd_particles_draw(hd_particles* ps, hd_batch* b) {
  int k = hd_reserve(ps->count);
  for (int i = 0; i < k; i++) {
    float t = ps->age[i] / ps->life[i], h = hd_lerp(ps->s0[i], ps->s1[i], t) * 0.5f;
    hd_u32 c = hd_lerp_color(ps->c0[i], ps->c1[i], t);
    float x = ps->x[i], y = ps->y[i];
    hd_push(b, x - h, y - h, 0, 0, c), hd_push(b, x + h, y - h, 1, 0, c);
    hd_push(b, x + h, y + h, 1, 1, c), hd_push(b, x - h, y + h, 0, 1, c);
  }
  return k;
}

// ============================================================================================== 3D meshes

#ifndef HD_MESH_VERTS
#define HD_MESH_VERTS 512
#endif
#ifndef HD_MESH_FACES
#define HD_MESH_FACES 512
#endif
// x right, y UP, z toward the viewer; faces counter-clockwise seen from outside; d = -1 for a triangle
typedef struct {
  int nv, nf, smooth;
  float vx[HD_MESH_VERTS], vy[HD_MESH_VERTS], vz[HD_MESH_VERTS];
  float vnx[HD_MESH_VERTS], vny[HD_MESH_VERTS], vnz[HD_MESH_VERTS];   // (vertex normals, with smooth)
  short fa[HD_MESH_FACES], fb[HD_MESH_FACES], fc[HD_MESH_FACES], fd[HD_MESH_FACES];
  float fuv[HD_MESH_FACES][8];
  float fnx[HD_MESH_FACES], fny[HD_MESH_FACES], fnz[HD_MESH_FACES];
  hd_u32 fcol[HD_MESH_FACES];   // (0: the render's colour)
} hd_mesh;

static void hd_mesh_clear(hd_mesh* m) { m->nv = m->nf = m->smooth = 0; }
// adds a vertex -> its index (-1 when full)
static int hd_vertex(hd_mesh* m, float x, float y, float z) {
  if (m->nv >= HD_MESH_VERTS) return -1;
  m->vx[m->nv] = x, m->vy[m->nv] = y, m->vz[m->nv] = z;
  m->vnx[m->nv] = m->vny[m->nv] = m->vnz[m->nv] = 0;
  return m->nv++;
}
// adds a face (d < 0: a triangle) with its corners' uv (u1, v1, ...: 8 floats for a quad, 6 for a triangle; 0: the
// default) -> its index (-1 when full or an index is out of range)
static int hd_face(hd_mesh* m, int a, int b, int c, int d, const float* uv) {
  static const float quv[8] = {0, 1, 1, 1, 1, 0, 0, 0}, tuv[8] = {0, 1, 1, 1, 0.5f, 0, 0, 0};
  if (m->nf >= HD_MESH_FACES || a < 0 || b < 0 || c < 0 || a >= m->nv || b >= m->nv || c >= m->nv || d >= m->nv)
    return -1;
  int f = m->nf++;
  m->fa[f] = (short)a, m->fb[f] = (short)b, m->fc[f] = (short)c, m->fd[f] = (short)(d < 0 ? -1 : d);
  const float* src = uv ? uv : (d < 0 ? tuv : quv);
  for (int k = 0; k < 8; k++) m->fuv[f][k] = k < (d < 0 ? 6 : 8) ? src[k] : 0;
  m->fcol[f] = 0;
  return f;
}
static void hd_face_normal_raw(const hd_mesh* m, int f, float* nx, float* ny, float* nz) {
  int a = m->fa[f], b = m->fb[f], c = m->fc[f], d = m->fd[f];
  float ux, uy, uz, wx, wy, wz;
  if (d >= 0) {
    ux = m->vx[c] - m->vx[a], uy = m->vy[c] - m->vy[a], uz = m->vz[c] - m->vz[a];
    wx = m->vx[d] - m->vx[b], wy = m->vy[d] - m->vy[b], wz = m->vz[d] - m->vz[b];
  } else {
    ux = m->vx[b] - m->vx[a], uy = m->vy[b] - m->vy[a], uz = m->vz[b] - m->vz[a];
    wx = m->vx[c] - m->vx[a], wy = m->vy[c] - m->vy[a], wz = m->vz[c] - m->vz[a];
  }
  *nx = uy * wz - uz * wy, *ny = uz * wx - ux * wz, *nz = ux * wy - uy * wx;
}
static void hd_flip_face(hd_mesh* m, int f) {
  float* uv = m->fuv[f];
  float t;
  if (m->fd[f] >= 0) {
    short s = m->fb[f]; m->fb[f] = m->fd[f]; m->fd[f] = s;
    t = uv[2], uv[2] = uv[6], uv[6] = t, t = uv[3], uv[3] = uv[7], uv[7] = t;
  } else {
    short s = m->fb[f]; m->fb[f] = m->fc[f]; m->fc[f] = s;
    t = uv[2], uv[2] = uv[4], uv[4] = t, t = uv[3], uv[3] = uv[5], uv[5] = t;
  }
}
static void hd_face_centre(const hd_mesh* m, int f, float* cx, float* cy, float* cz) {
  int a = m->fa[f], b = m->fb[f], c = m->fc[f], d = m->fd[f];
  float k = d >= 0 ? 0.25f : 1.0f / 3;
  float x = m->vx[a] + m->vx[b] + m->vx[c], y = m->vy[a] + m->vy[b] + m->vy[c], z = m->vz[a] + m->vz[b] + m->vz[c];
  if (d >= 0) x += m->vx[d], y += m->vy[d], z += m->vz[d];
  *cx = x * k, *cy = y * k, *cz = z * k;
}
// turns every face outward from (ox, oy, oz) when tube_r < 0; else from the nearest point of the ring of radius
// tube_r round the y axis (a torus)
static void hd_orient(hd_mesh* m, float ox, float oy, float oz, float tube_r) {
  for (int f = 0; f < m->nf; f++) {
    float nx, ny, nz, cx, cy, cz;
    hd_face_normal_raw(m, f, &nx, &ny, &nz);
    hd_face_centre(m, f, &cx, &cy, &cz);
    float px = ox, py = oy, pz = oz;
    if (tube_r >= 0) {
      float l = hd_sqrt(cx * cx + cz * cz);
      px = l > 1e-6f ? cx / l * tube_r : 0, py = 0, pz = l > 1e-6f ? cz / l * tube_r : 0;
    }
    if (nx * (cx - px) + ny * (cy - py) + nz * (cz - pz) < 0) hd_flip_face(m, f);
  }
}
// the face normals (after building or changing a mesh by hand)
static void hd_mesh_finish(hd_mesh* m) {
  for (int f = 0; f < m->nf; f++) {
    float nx, ny, nz;
    hd_face_normal_raw(m, f, &nx, &ny, &nz);
    float l = hd_sqrt(nx * nx + ny * ny + nz * nz);
    if (l > 1e-12f) nx /= l, ny /= l, nz /= l;
    m->fnx[f] = nx, m->fny[f] = ny, m->fnz[f] = nz;
  }
}
static void hd_orient_convex(hd_mesh* m) {
  float cx = 0, cy = 0, cz = 0;
  for (int i = 0; i < m->nv; i++) cx += m->vx[i], cy += m->vy[i], cz += m->vz[i];
  if (m->nv) cx /= m->nv, cy /= m->nv, cz /= m->nv;
  hd_orient(m, cx, cy, cz, -1);
  hd_mesh_finish(m);
}

static void hd_cube(hd_mesh* m, float size) {
  float h = size * 0.5f;
  static const signed char p[8][3] = {{-1, -1, 1}, {1, -1, 1}, {1, 1, 1}, {-1, 1, 1},
                                      {-1, -1, -1}, {1, -1, -1}, {1, 1, -1}, {-1, 1, -1}};
  static const signed char f[6][4] = {{0, 1, 2, 3}, {5, 4, 7, 6}, {1, 5, 6, 2}, {4, 0, 3, 7}, {3, 2, 6, 7}, {4, 5, 1, 0}};
  hd_mesh_clear(m);
  for (int i = 0; i < 8; i++) hd_vertex(m, p[i][0] * h, p[i][1] * h, p[i][2] * h);
  for (int i = 0; i < 6; i++) hd_face(m, f[i][0], f[i][1], f[i][2], f[i][3], 0);
  hd_mesh_finish(m);
}
// tips at +top and -bottom, a ring of `sides` corners of radius r, a prism belt of height belt (0: none)
static void hd_crystal(hd_mesh* m, float r, float top, float bottom, int sides, float belt) {
  static const float up[6] = {0, 1, 1, 1, 0.5f, 0}, dn[6] = {0, 0, 1, 0, 0.5f, 1};
  hd_mesh_clear(m);
  int t = hd_vertex(m, 0, top + belt * 0.5f, 0), bt = hd_vertex(m, 0, -bottom - belt * 0.5f, 0);
  int hi = m->nv;
  for (int i = 0; i < sides; i++) hd_vertex(m, hd_cos(i * HD_TAU / sides) * r, belt * 0.5f, hd_sin(i * HD_TAU / sides) * r);
  int lo = hi;
  if (belt > 0) {
    lo = m->nv;
    for (int i = 0; i < sides; i++)
      hd_vertex(m, hd_cos(i * HD_TAU / sides) * r, -belt * 0.5f, hd_sin(i * HD_TAU / sides) * r);
  }
  for (int i = 0; i < sides; i++) {
    int a = hi + i, b = hi + (i + 1) % sides, la = lo + i, lb = lo + (i + 1) % sides;
    hd_face(m, a, b, t, -1, up);
    hd_face(m, lb, la, bt, -1, dn);
    if (belt > 0) hd_face(m, la, lb, b, a, 0);
  }
  hd_orient_convex(m);
}
static void hd_sphere(hd_mesh* m, float r, int lon, int lat) {
  hd_mesh_clear(m);
  m->smooth = 1;
  for (int i = 0; i <= lat; i++) {
    float t = (float)i / lat * HD_PI, y = hd_cos(t), rr = hd_sin(t);
    for (int j = 0; j <= lon; j++) {
      float a = (float)j / lon * HD_TAU, nx = hd_cos(a) * rr, nz = hd_sin(a) * rr;
      int v = hd_vertex(m, nx * r, y * r, nz * r);
      if (v >= 0) m->vnx[v] = nx, m->vny[v] = y, m->vnz[v] = nz;
    }
  }
  int row = lon + 1;
  for (int i = 0; i < lat; i++)
    for (int j = 0; j < lon; j++) {
      int a = i * row + j, b = a + 1, c = (i + 1) * row + j + 1, d = c - 1;
      float u0 = (float)j / lon, u1 = (float)(j + 1) / lon, v0 = (float)i / lat, v1 = (float)(i + 1) / lat;
      if (i == 0) { float uv[8] = {(u0 + u1) * 0.5f, v0, u1, v1, u0, v1, 0, 0}; hd_face(m, a, c, d, -1, uv); }
      else if (i == lat - 1) { float uv[8] = {u0, v0, u1, v0, (u0 + u1) * 0.5f, v1, 0, 0}; hd_face(m, a, b, d, -1, uv); }
      else { float uv[8] = {u0, v0, u1, v0, u1, v1, u0, v1}; hd_face(m, a, b, c, d, uv); }
    }
  hd_orient_convex(m);
}
static void hd_torus(hd_mesh* m, float R, float r, int seg, int tseg) {
  hd_mesh_clear(m);
  m->smooth = 1;
  for (int i = 0; i <= seg; i++) {
    float a = (float)i / seg * HD_TAU, ca = hd_cos(a), sa = hd_sin(a);
    for (int j = 0; j <= tseg; j++) {
      float bb = (float)j / tseg * HD_TAU, cb = hd_cos(bb), sb = hd_sin(bb);
      int v = hd_vertex(m, (R + r * cb) * ca, r * sb, (R + r * cb) * sa);
      if (v >= 0) m->vnx[v] = cb * ca, m->vny[v] = sb, m->vnz[v] = cb * sa;
    }
  }
  int row = tseg + 1;
  for (int i = 0; i < seg; i++)
    for (int j = 0; j < tseg; j++) {
      float uv[8] = {(float)i / seg, (float)j / tseg, (float)(i + 1) / seg, (float)j / tseg,
                     (float)(i + 1) / seg, (float)(j + 1) / tseg, (float)i / seg, (float)(j + 1) / tseg};
      hd_face(m, i * row + j, (i + 1) * row + j, (i + 1) * row + j + 1, i * row + j + 1, uv);
    }
  hd_orient(m, 0, 0, 0, R);
  hd_mesh_finish(m);
}
static void hd_cylinder(hd_mesh* m, float r, float h, int seg, int caps) {
  hd_mesh_clear(m);
  for (int j = 0; j <= seg; j++) {
    float a = (float)j / seg * HD_TAU;
    hd_vertex(m, hd_cos(a) * r, h * 0.5f, hd_sin(a) * r);
    hd_vertex(m, hd_cos(a) * r, -h * 0.5f, hd_sin(a) * r);
  }
  for (int j = 0; j < seg; j++) {
    float uv[8] = {(float)j / seg, 1, (float)(j + 1) / seg, 1, (float)(j + 1) / seg, 0, (float)j / seg, 0};
    hd_face(m, 2 * j + 1, 2 * j + 3, 2 * j + 2, 2 * j, uv);
  }
  if (caps) {
    int ct = hd_vertex(m, 0, h * 0.5f, 0), cb = hd_vertex(m, 0, -h * 0.5f, 0);
    for (int j = 0; j < seg; j++) {
      float a0 = (float)j / seg * HD_TAU, a1 = (float)(j + 1) / seg * HD_TAU;
      float u0 = 0.5f + hd_cos(a0) * 0.5f, v0 = 0.5f + hd_sin(a0) * 0.5f, u1 = 0.5f + hd_cos(a1) * 0.5f,
            v1 = 0.5f + hd_sin(a1) * 0.5f;
      float t[8] = {u0, v0, u1, v1, 0.5f, 0.5f, 0, 0}, b2[8] = {u1, v1, u0, v0, 0.5f, 0.5f, 0, 0};
      hd_face(m, 2 * j, 2 * j + 2, ct, -1, t);
      hd_face(m, 2 * j + 3, 2 * j + 1, cb, -1, b2);
    }
  }
  hd_orient_convex(m);
}
static void hd_plane(hd_mesh* m, float w, float h) {
  hd_mesh_clear(m);
  w *= 0.5f, h *= 0.5f;
  hd_vertex(m, -w, -h, 0), hd_vertex(m, w, -h, 0), hd_vertex(m, w, h, 0), hd_vertex(m, -w, h, 0);
  hd_face(m, 0, 1, 2, 3, 0);
  hd_mesh_finish(m);
}

// ============================================================================================== 3D: camera, render

typedef struct { int ortho; float focal, distance, near_, x, y; int has_xy; } hd_camera;
static inline hd_camera hd_camera_persp(float focal, float distance) {
  hd_camera c = {0, focal, distance, 8, 0, 0, 0};
  return c;
}
static inline hd_camera hd_camera_ortho(float focal, float distance) {
  hd_camera c = {1, focal, distance, 8, 0, 0, 0};
  return c;
}
// -> 1 and the screen point and scale, or 0 when nearer than near
static int hd_project(const hd_camera* cam, float x, float y, float z, float ex, float ey, float* sx, float* sy,
                      float* sc) {
  if (cam->has_xy) ex = cam->x, ey = cam->y;
  float s;
  if (cam->ortho) s = cam->focal / cam->distance;
  else {
    float d = cam->distance - z;
    if (d < cam->near_) return 0;
    s = cam->focal / d;
  }
  *sx = ex + (x - ex) * s, *sy = ey + (y - ey) * s;
  if (sc) *sc = s;
  return 1;
}
typedef struct { float x, y, z, rx, ry, rz, scale; } hd_transform;   // (scale 0 = 1)
typedef struct { float x, y, z, ambient, strength; } hd_light;       // (x, y, z toward the light, y up; normalised)
static hd_light hd_light_make(float x, float y, float z, float ambient) {
  float l = hd_sqrt(x * x + y * y + z * z);
  if (!(l > 1e-6f)) x = 0, y = 1, z = 0, l = 1;   // (no direction: from above)
  hd_light L = {x / l, y / l, z / l, ambient, 1};
  return L;
}
#define HD_FACES_FRONT 0
#define HD_FACES_BACK 1
#define HD_FACES_BOTH 2
typedef struct {
  const hd_camera* camera;   // (0: perspective 400 / 400)
  const hd_light* light;     // (0: no shading)
  hd_u32 color;              // (0: white)
  int subdivide;             // (0: 2)
  int max_quads;             // (0: 300)
  int faces;                 // HD_FACES_*
  int smooth;                // (shade per vertex: the mesh's vertex normals)
  hd_batch* glow;            // (an additive batch: each drawn face again, unsplit)
  hd_u32 glow_color;
  float glow_rim;            // (power; 0 = even)
} hd_render_opts;

static float hd_wx[HD_MESH_VERTS], hd_wy[HD_MESH_VERTS], hd_wz[HD_MESH_VERTS], hd_px[HD_MESH_VERTS],
    hd_py[HD_MESH_VERTS], hd_vi[HD_MESH_VERTS];
static unsigned char hd_pv[HD_MESH_VERTS];
static short hd_vis[HD_MESH_FACES];
static float hd_key[HD_MESH_FACES];
static unsigned char hd_front[HD_MESH_FACES];
static float hd_gx[81], hd_gy[81], hd_gu[81], hd_gv[81];
static hd_u32 hd_gc[81];

static inline float hd_lit(const hd_light* L, float nx, float ny, float nz) {
  if (!L) return 1;
  float d = nx * L->x + ny * L->y + nz * L->z;
  if (d < 0) d = 0;
  return L->ambient + (1 - L->ambient) * d * L->strength;
}
static inline int hd_face_cost(int quad, int n) { return quad ? n * n : n * (n + 1) / 2; }

// the faces in hd_vis[0..n) sorted far first (heap sort on hd_key, largest key first)
static void hd_sort_far_first(int n) {
  for (int start = n / 2 - 1; start >= 0; start--)
    for (int root = start;;) {
      int child = 2 * root + 1;
      if (child >= n) break;
      if (child + 1 < n && hd_key[hd_vis[child + 1]] < hd_key[hd_vis[child]]) child++;
      if (hd_key[hd_vis[root]] <= hd_key[hd_vis[child]]) break;
      short t = hd_vis[root]; hd_vis[root] = hd_vis[child]; hd_vis[child] = t;
      root = child;
    }
  for (int end = n - 1; end > 0; end--) {   // (a min-heap: the smallest goes to the end, so the largest come first)
    short t = hd_vis[0]; hd_vis[0] = hd_vis[end]; hd_vis[end] = t;
    for (int root = 0;;) {
      int child = 2 * root + 1;
      if (child >= end) break;
      if (child + 1 < end && hd_key[hd_vis[child + 1]] < hd_key[hd_vis[child]]) child++;
      if (hd_key[hd_vis[root]] <= hd_key[hd_vis[child]]) break;
      t = hd_vis[root]; hd_vis[root] = hd_vis[child]; hd_vis[child] = t;
      root = child;
    }
  }
}

// emits one face (corner ids in emit order, their uv pairs and colours) split n ways
static void hd_emit_face(hd_batch* b, const hd_camera* cam, float ex, float ey, int n, const int* id, int quad,
                         const float* const* uv, const hd_u32* col) {
  if (n <= 1) {
    int i4 = quad ? id[3] : id[2];
    const float* u4 = quad ? uv[3] : uv[2];
    hd_push(b, hd_px[id[0]], hd_py[id[0]], uv[0][0], uv[0][1], col[0]);
    hd_push(b, hd_px[id[1]], hd_py[id[1]], uv[1][0], uv[1][1], col[1]);
    hd_push(b, hd_px[id[2]], hd_py[id[2]], uv[2][0], uv[2][1], col[2]);
    hd_push(b, hd_px[i4], hd_py[i4], u4[0], u4[1], quad ? col[3] : col[2]);
    return;
  }
  float persp = !cam->ortho, F = cam->focal, Dd = cam->distance, os = F / Dd, inv = 1.0f / n;
  float ax = hd_wx[id[0]], ay = hd_wy[id[0]], az = hd_wz[id[0]], bx = hd_wx[id[1]], by = hd_wy[id[1]], bz = hd_wz[id[1]];
  float cx = hd_wx[id[2]], cy = hd_wy[id[2]], cz = hd_wz[id[2]];
  if (quad) {
    float dx = hd_wx[id[3]], dy = hd_wy[id[3]], dz = hd_wz[id[3]];
    int row = n + 1, k = 0;
    for (int i = 0; i <= n; i++) {
      float t = i * inv;
      float lx = ax + (dx - ax) * t, ly = ay + (dy - ay) * t, lz = az + (dz - az) * t;
      float rx = bx + (cx - bx) * t, ry = by + (cy - by) * t, rz = bz + (cz - bz) * t;
      float lu = uv[0][0] + (uv[3][0] - uv[0][0]) * t, lv = uv[0][1] + (uv[3][1] - uv[0][1]) * t;
      float ru = uv[1][0] + (uv[2][0] - uv[1][0]) * t, rv = uv[1][1] + (uv[2][1] - uv[1][1]) * t;
      hd_u32 cl = hd_lerp_color(col[0], col[3], t), cr = hd_lerp_color(col[1], col[2], t);
      for (int j = 0; j <= n; j++, k++) {
        float s = j * inv, x = lx + (rx - lx) * s, y = ly + (ry - ly) * s, z = lz + (rz - lz) * s;
        float sc = persp ? F / (Dd - z) : os;
        hd_gx[k] = ex + (x - ex) * sc, hd_gy[k] = ey + (y - ey) * sc;
        hd_gu[k] = lu + (ru - lu) * s, hd_gv[k] = lv + (rv - lv) * s;
        hd_gc[k] = hd_lerp_color(cl, cr, s);
      }
    }
    for (int i = 0; i < n; i++)
      for (int j = 0; j < n; j++) {
        int k1 = i * row + j, k2 = k1 + 1, k3 = k2 + row, k4 = k1 + row;
        hd_push(b, hd_gx[k1], hd_gy[k1], hd_gu[k1], hd_gv[k1], hd_gc[k1]);
        hd_push(b, hd_gx[k2], hd_gy[k2], hd_gu[k2], hd_gv[k2], hd_gc[k2]);
        hd_push(b, hd_gx[k3], hd_gy[k3], hd_gu[k3], hd_gv[k3], hd_gc[k3]);
        hd_push(b, hd_gx[k4], hd_gy[k4], hd_gu[k4], hd_gv[k4], hd_gc[k4]);
      }
    return;
  }
  int idx[9], k = 0;
  for (int i = 0; i <= n; i++) {
    idx[i] = k;
    float t = i * inv;
    for (int j = 0; j <= n - i; j++, k++) {
      float s = j * inv, wa = 1 - s - t;
      float x = ax * wa + bx * s + cx * t, y = ay * wa + by * s + cy * t, z = az * wa + bz * s + cz * t;
      float sc = persp ? F / (Dd - z) : os;
      hd_gx[k] = ex + (x - ex) * sc, hd_gy[k] = ey + (y - ey) * sc;
      hd_gu[k] = uv[0][0] * wa + uv[1][0] * s + uv[2][0] * t, hd_gv[k] = uv[0][1] * wa + uv[1][1] * s + uv[2][1] * t;
      hd_gc[k] = (wa >= 1) ? col[0] : hd_lerp_color(col[0], hd_lerp_color(col[1], col[2], t / (s + t)), s + t);
    }
  }
  for (int i = 0; i < n; i++)
    for (int j = 0; j < n - i; j++) {
      int p1 = idx[i] + j, p2 = p1 + 1, p4 = idx[i + 1] + j, p3 = j < n - i - 1 ? p4 + 1 : p4;
      hd_push(b, hd_gx[p1], hd_gy[p1], hd_gu[p1], hd_gv[p1], hd_gc[p1]);
      hd_push(b, hd_gx[p2], hd_gy[p2], hd_gu[p2], hd_gv[p2], hd_gc[p2]);
      hd_push(b, hd_gx[p3], hd_gy[p3], hd_gu[p3], hd_gv[p3], hd_gc[p3]);
      hd_push(b, hd_gx[p4], hd_gy[p4], hd_gu[p4], hd_gv[p4], hd_gc[p4]);
    }
}

typedef struct { int drawn, subdivide, cut; } hd_render_result;
// draws the mesh into b: back faces culled, the rest sorted back to front, split n x n (lowered to fit the budget
// and max_quads; then the farthest faces cut). As hoddraw.lua's D.render.
static hd_render_result hd_render(hd_batch* b, const hd_mesh* m, const hd_transform* t, const hd_render_opts* o) {
  static const hd_camera def_cam = {0, 400, 400, 8, 0, 0, 0};
  hd_render_result res = {0, 0, 0};
  const hd_camera* cam = o && o->camera ? o->camera : &def_cam;
  const hd_light* L = o ? o->light : 0;
  hd_u32 base = o && o->color ? o->color : 0xFFFFFFFFu;
  int faces = o ? o->faces : HD_FACES_FRONT, smooth = o && o->smooth && m->smooth && L;
  float s = t->scale ? t->scale : 1;
  float cX = hd_cos(t->rx), sX = hd_sin(t->rx), cY = hd_cos(t->ry), sY = hd_sin(t->ry), cZ = hd_cos(t->rz),
        sZ = hd_sin(t->rz);
  float r[9] = {cZ * cY, cZ * sY * sX - sZ * cX, cZ * sY * cX + sZ * sX,
                sZ * cY, sZ * sY * sX + cZ * cX, sZ * sY * cX - cZ * sX,
                -sY, cY * sX, cY * cX};
  float ex = cam->has_xy ? cam->x : t->x, ey = cam->has_xy ? cam->y : t->y;
  for (int i = 0; i < m->nv; i++) {
    float x = m->vx[i] * s, y = m->vy[i] * s, z = m->vz[i] * s;
    float wx = t->x + r[0] * x + r[1] * y + r[2] * z, wy = t->y - (r[3] * x + r[4] * y + r[5] * z),
          wz = t->z + r[6] * x + r[7] * y + r[8] * z;
    hd_wx[i] = wx, hd_wy[i] = wy, hd_wz[i] = wz;
    hd_pv[i] = (unsigned char)hd_project(cam, wx, wy, wz, ex, ey, &hd_px[i], &hd_py[i], 0);
    if (smooth) {
      float nx = m->vnx[i], ny = m->vny[i], nz = m->vnz[i];
      hd_vi[i] = hd_lit(L, r[0] * nx + r[1] * ny + r[2] * nz, r[3] * nx + r[4] * ny + r[5] * nz,
                        r[6] * nx + r[7] * ny + r[8] * nz);
    }
  }
  int nvis = 0, nq = 0, ntri = 0;
  for (int f = 0; f < m->nf; f++) {
    int a = m->fa[f], bb = m->fb[f], c = m->fc[f], d = m->fd[f];
    if (!hd_pv[a] || !hd_pv[bb] || !hd_pv[c] || (d >= 0 && !hd_pv[d])) continue;
    float area = (hd_px[a] * hd_py[bb] - hd_px[bb] * hd_py[a]) + (hd_px[bb] * hd_py[c] - hd_px[c] * hd_py[bb]), z;
    if (d >= 0) {
      area += (hd_px[c] * hd_py[d] - hd_px[d] * hd_py[c]) + (hd_px[d] * hd_py[a] - hd_px[a] * hd_py[d]);
      z = (hd_wz[a] + hd_wz[bb] + hd_wz[c] + hd_wz[d]) * 0.25f;
    } else {
      area += hd_px[c] * hd_py[a] - hd_px[a] * hd_py[c];
      z = (hd_wz[a] + hd_wz[bb] + hd_wz[c]) / 3;
    }
    int front = area < 0;   // (counter-clockwise on the y-down screen: emitted reversed, below)
    if ((front && faces != HD_FACES_BACK) || (!front && area > 0 && faces != HD_FACES_FRONT)) {
      hd_vis[nvis++] = (short)f;
      hd_key[f] = -z;
      hd_front[f] = (unsigned char)front;
      if (d >= 0) nq++; else ntri++;
    }
  }
  if (!nvis) return res;
  hd_sort_far_first(nvis);
  int n = o && o->subdivide ? o->subdivide : 2;
  if (n > 8) n = 8;
  if (n < 1) n = 1;
  if (n > 1 && hd_b.detail < 1) { n = (int)(n * hd_b.detail + 0.5f); if (n < 1) n = 1; }
  int pg = o && o->glow ? 1 : 0, room = (hd_b.limit - hd_b.used) / 4, mq = o && o->max_quads ? o->max_quads : 300;
  if (room > mq) room = mq;
  while (n > 1 && nq * (hd_face_cost(1, n) + pg) + ntri * (hd_face_cost(0, n) + pg) > room) n--;
  int first = 0, need = (nq + ntri) * (1 + pg);
  if (n == 1) while (first < nvis && need > room) need -= 1 + pg, first++;
  if (first) hd_b.cut += first * (1 + pg), hd_b.cut_total += first * (1 + pg);
  res.subdivide = n, res.cut = first;
  for (int i = first; i < nvis; i++) {
    int f = hd_vis[i], quad = m->fd[f] >= 0, front = hd_front[f];
    hd_u32 col = m->fcol[f] ? m->fcol[f] : base;
    int id[4];
    const float* uv[4];
    id[0] = m->fa[f], uv[0] = &m->fuv[f][0];
    if (quad) {
      if (front) id[1] = m->fd[f], id[2] = m->fc[f], id[3] = m->fb[f], uv[1] = &m->fuv[f][6], uv[2] = &m->fuv[f][4],
                 uv[3] = &m->fuv[f][2];
      else id[1] = m->fb[f], id[2] = m->fc[f], id[3] = m->fd[f], uv[1] = &m->fuv[f][2], uv[2] = &m->fuv[f][4],
           uv[3] = &m->fuv[f][6];
    } else {
      if (front) id[1] = m->fc[f], id[2] = m->fb[f], uv[1] = &m->fuv[f][4], uv[2] = &m->fuv[f][2];
      else id[1] = m->fb[f], id[2] = m->fc[f], uv[1] = &m->fuv[f][2], uv[2] = &m->fuv[f][4];
      id[3] = id[2], uv[3] = uv[2];
    }
    float nx = m->fnx[f], ny = m->fny[f], nz = m->fnz[f];
    float rnx = r[0] * nx + r[1] * ny + r[2] * nz, rny = r[3] * nx + r[4] * ny + r[5] * nz,
          rnz = r[6] * nx + r[7] * ny + r[8] * nz;
    if (!front) rnx = -rnx, rny = -rny, rnz = -rnz;
    hd_u32 cols[4];
    if (smooth) {
      for (int k = 0; k < 4; k++) {
        float li = hd_vi[id[k]];
        if (!front) {
          float ax = -m->vnx[id[k]], ay = -m->vny[id[k]], az = -m->vnz[id[k]];
          li = hd_lit(L, r[0] * ax + r[1] * ay + r[2] * az, r[3] * ax + r[4] * ay + r[5] * az,
                      r[6] * ax + r[7] * ay + r[8] * az);
        }
        cols[k] = hd_shade(col, li);
      }
    } else {
      hd_u32 c1 = hd_shade(col, hd_lit(L, rnx, rny, rnz));
      cols[0] = cols[1] = cols[2] = cols[3] = c1;
    }
    hd_reserve(hd_face_cost(quad, n));
    hd_emit_face(b, cam, ex, ey, n, id, quad, uv, cols);
    if (pg) {
      float rim = 1 - hd_abs(rnz), k = 1;
      if (o->glow_rim > 0) {   // (rim ^ power: whole powers by multiplying, the rest through sqrt for halves)
        float p = o->glow_rim;
        k = 1;
        while (p >= 1) k *= rim, p -= 1;
        if (p >= 0.5f) k *= hd_sqrt(rim);
      }
      hd_u32 g = hd_fade(o->glow_color ? o->glow_color : 0x80FFFFFFu, k);
      if (g >> 24) {
        hd_u32 gc[4] = {g, g, g, g};
        hd_reserve(1);
        hd_emit_face(o->glow, cam, ex, ey, 1, id, quad, uv, gc);
      }
    }
    res.drawn++;
  }
  return res;
}

#endif
