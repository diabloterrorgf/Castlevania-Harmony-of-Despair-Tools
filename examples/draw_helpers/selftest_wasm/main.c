// The offline tests of hoddraw.h (the drawing helpers' C side), compiled to WebAssembly and run with hodtools test.
// One group per update; each logs "PASS <group> (<n> checks)" or "FAIL <group>: <check>", and the heavy groups log
// "cost <group>" followed by the handler's gas from debug_stats (read it with hodtools test -v).
// Build: build.cmd here (clang --target=wasm32 -mcpu=mvp -O2 -nostdlib -fno-builtin ...; the statics need 1 MB of
// memory to start with: -Wl,--initial-memory=1048576).
#define EXP(n) __attribute__((export_name(n)))
#include "../hoddraw.h"

HD_IMP("on") int hod_on(const char* name, int len, int fn, int order);
HD_IMP("log") void hod_log(int level, const char* p, int len);
HD_IMP("sprite") int hod_sprite(const char* path, int len);
HD_IMP("debug_stats") int hod_debug_stats(char* dst, int cap);

static int slen(const char* s) { int n = 0; while (s[n]) n++; return n; }
static char* put_str(char* o, const char* s) { while (*s) *o++ = *s++; return o; }
static char* put_int(char* o, int v) {
  char t[12];
  int n = 0;
  if (v < 0) *o++ = '-', v = -v;
  do t[n++] = (char)('0' + v % 10), v /= 10; while (v);
  while (n) *o++ = t[--n];
  return o;
}

static const char* g_name;
static int g_checks, g_failed;
static void check(int ok, const char* what) {
  g_checks++;
  if (!ok && !g_failed) {
    char buf[200], *o = buf;
    o = put_str(o, "FAIL "), o = put_str(o, g_name), o = put_str(o, ": "), o = put_str(o, what);
    hod_log(3, buf, (int)(o - buf));
    g_failed = 1;
  }
}
static int near_(float a, float b, float eps) { return hd_abs(a - b) <= eps; }

static int g_sprite;
static hd_batch B, G;
static hd_mesh CUBE, ORB, TORUS, CRYSTAL;
static hd_particles PS;
static hd_rng R;

// every quad in the batch clockwise on screen (positive shoelace area in y-down), degenerate ones allowed
static int all_clockwise(const hd_batch* b) {
  for (int q = 0; q + 3 < b->n; q += 4) {
    const hd_vert* v = &b->v[q];
    float a = 0;
    for (int k = 0; k < 4; k++) a += v[k].x * v[(k + 1) & 3].y - v[(k + 1) & 3].x * v[k].y;
    if (a < -1e-3f) return 0;
  }
  return 1;
}
static int uv_ok(const hd_batch* b) {
  for (int i = 0; i < b->n; i++)
    if (b->v[i].u < 0 || b->v[i].u > 1 || b->v[i].v < 0 || b->v[i].v > 1) return 0;
  return 1;
}
static hd_transform T(float x, float y, float rx, float ry) {
  hd_transform t = {x, y, 0, rx, ry, 0, 1};
  return t;
}

static void g_maths(void) {
  check(near_(hd_sin(0.5f), 0.4794255f, 1e-5f), "sin(0.5)");
  check(near_(hd_sin(3.0f), 0.1411200f, 1e-5f), "sin(3)");
  check(near_(hd_cos(-2.0f), -0.4161468f, 1e-5f), "cos(-2)");
  check(near_(hd_sin(100.0f), -0.5063656f, 1e-4f), "sin(100)");
  check(hd_lerp_color(0xFF000000u, 0xFFFFFFFFu, 0.5f) == 0xFF808080u, "lerp_color");
  check(hd_shade(0x80FF8040u, 0.5f) == 0x80804020u, "shade");
  check(hd_fade(0xFF123456u, 0.5f) == 0x80123456u, "fade");
  hd_rng r;
  hd_rng_seed(&r, 7);
  float a = hd_rng_next(&r), b = hd_rng_next(&r);
  check(a >= 0 && a < 1 && b >= 0 && b < 1 && a != b, "rng range");
  check(near_(hd_ease_out_cubic(1), 1, 1e-6f) && near_(hd_ease_in_out_sine(0.5f), 0.5f, 1e-5f), "easing");
}

static void g_projection(void) {
  hd_camera c = hd_camera_persp(400, 400);
  float x, y, s;
  check(hd_project(&c, 110, 50, 0, 100, 50, &x, &y, &s) && near_(x, 110, 1e-4f) && near_(s, 1, 1e-6f), "z 0: scale 1");
  check(hd_project(&c, 110, 60, 200, 100, 50, &x, &y, &s) && near_(x, 120, 1e-3f) && near_(y, 70, 1e-3f), "z 200: x2");
  check(hd_project(&c, 110, 60, -400, 100, 50, &x, &y, &s) && near_(x, 105, 1e-3f), "z -400: half");
  check(!hd_project(&c, 0, 0, 395, 0, 0, &x, &y, &s), "behind near: refused");
  hd_camera o = hd_camera_ortho(400, 200);
  check(hd_project(&o, 110, 50, 300, 100, 50, &x, &y, &s) && near_(x, 120, 1e-3f), "ortho: constant 2");
  c.has_xy = 1, c.x = 0, c.y = 0;
  check(hd_project(&c, 10, 10, 200, 100, 50, &x, &y, &s) && near_(x, 20, 1e-3f), "camera point: vanishing there");
}

static void g_culling(void) {
  hd_frame(2000);
  hd_render_opts o = {0};
  o.subdivide = 1;
  hd_transform t = T(100, 100, 0, 0);
  hd_render_result r = hd_render(&B, &CUBE, &t, &o);
  check(r.drawn == 1, "cube head on: 1 face");
  hd_clear(&B);
  t = T(100, 100, 0.5f, 0.6f);
  r = hd_render(&B, &CUBE, &t, &o);
  check(r.drawn == 3, "cube turned: 3 faces");
  check(all_clockwise(&B), "front faces clockwise");
  hd_clear(&B);
  o.faces = HD_FACES_BACK;
  r = hd_render(&B, &CUBE, &t, &o);
  check(r.drawn == 3, "back faces: 3");
  check(all_clockwise(&B), "back faces clockwise");
  hd_clear(&B);
  o.faces = HD_FACES_BOTH;
  r = hd_render(&B, &CUBE, &t, &o);
  check(r.drawn == 6, "both: 6");
  hd_clear(&B);
  o.faces = HD_FACES_FRONT;
  r = hd_render(&B, &TORUS, &t, &o);
  check(r.drawn > 0 && all_clockwise(&B) && uv_ok(&B), "torus clockwise, uv in range");
  hd_clear(&B);
}

static void g_normals(void) {
  const hd_mesh* ms[4] = {&CUBE, &ORB, &CRYSTAL, &TORUS};
  for (int k = 0; k < 4; k++) {
    const hd_mesh* m = ms[k];
    int bad = 0;
    for (int f = 0; f < m->nf; f++) {
      float cx, cy, cz;
      hd_face_centre(m, f, &cx, &cy, &cz);
      if (k == 3) {   // (from the tube's centre ring)
        float l = hd_sqrt(cx * cx + cz * cz);
        cx -= cx / l * 40, cz -= cz / l * 40;
      }
      float nl = m->fnx[f] * m->fnx[f] + m->fny[f] * m->fny[f] + m->fnz[f] * m->fnz[f];
      if (m->fnx[f] * cx + m->fny[f] * cy + m->fnz[f] * cz <= 0 || !near_(nl, 1, 1e-3f)) bad++;
    }
    check(bad == 0, k == 0 ? "cube normals out" : k == 1 ? "sphere normals out" : k == 2 ? "crystal normals out"
                                                                                         : "torus normals out");
  }
}

static void g_sort(void) {
  hd_frame(2000);
  hd_render_opts o = {0};
  o.subdivide = 1, o.faces = HD_FACES_BOTH;
  hd_transform t = T(0, 0, 0.4f, 0.7f);
  hd_render_result r = hd_render(&B, &ORB, &t, &o);
  int ok = r.drawn > 0;
  for (int i = 1; i < r.drawn; i++)
    if (hd_key[hd_vis[i]] > hd_key[hd_vis[i - 1]]) ok = 0;   // (far first: -z falls)
  check(ok, "far first");
  check(r.drawn == ORB.nf, "both sides: every face");
  hd_clear(&B);
}

static void g_subdivision(void) {
  hd_frame(2000);
  hd_render_opts o = {0};
  hd_transform t = T(0, 0, 0, 0);
  o.subdivide = 3;
  hd_render_result r = hd_render(&B, &CUBE, &t, &o);
  check(r.drawn == 1 && r.subdivide == 3 && hd_count(&B) == 9, "quad 3x3: 9 pieces");
  // the pieces tile the face: their areas sum to the whole one's
  float sum = 0;
  for (int q = 0; q < B.n; q += 4) {
    float a = 0;
    for (int k = 0; k < 4; k++) a += B.v[q + k].x * B.v[q + ((k + 1) & 3)].y - B.v[q + ((k + 1) & 3)].x * B.v[q + k].y;
    sum += a * 0.5f;
  }
  hd_clear(&B);
  o.subdivide = 1;
  hd_render(&B, &CUBE, &t, &o);
  float whole = 0;
  for (int k = 0; k < 4; k++) whole += B.v[k].x * B.v[(k + 1) & 3].y - B.v[(k + 1) & 3].x * B.v[k].y;
  check(near_(sum, whole * 0.5f, whole * 0.002f), "pieces cover the face");
  hd_clear(&B);
  // a triangle split 3 ways: 6 quads (n (n + 1) / 2)
  hd_mesh* m = &CRYSTAL;
  t = T(0, 0, 0.3f, 0.2f);
  r = hd_render(&B, m, &t, &o);
  int base = hd_count(&B);
  hd_clear(&B);
  o.subdivide = 3;
  hd_render_result r3 = hd_render(&B, m, &t, &o);
  int tri = 0, quad = 0;
  for (int i = 0; i < r3.drawn; i++) if (m->fd[hd_vis[i]] >= 0) quad++; else tri++;
  check(hd_count(&B) == tri * 6 + quad * 9 && base == r.drawn, "triangles 6, quads 9");
  check(all_clockwise(&B) && uv_ok(&B), "pieces clockwise, uv in range");
  hd_clear(&B);
}

static void g_budget(void) {
  hd_b.detail = 1;
  hd_frame(40);   // (10 quads)
  int k = 0;
  for (int i = 0; i < 15; i++) k += hd_rect(&B, 0, 0, 10, 10, 0xFFFFFFFFu);
  check(k == 10 && hd_count(&B) == 10 && hd_b.cut == 5, "10 of 15 rects, 5 cut");
  hd_clear(&B);
  hd_frame(2000);
  check(hd_b.detail < 1, "a cut frame lowers the detail");
  hd_b.detail = 1;
  hd_render_opts o = {0};
  o.subdivide = 8;
  o.max_quads = 300;
  hd_transform t = T(0, 0, 0.4f, 0.5f);
  hd_render_result r = hd_render(&B, &ORB, &t, &o);
  check(hd_count(&B) <= 300 && r.subdivide < 8 && r.cut == 0, "max_quads lowers the subdivision");
  hd_clear(&B);
  hd_frame(60);   // (15 quads: fewer than the faces, so the farthest are cut)
  o.subdivide = 2;
  r = hd_render(&B, &ORB, &t, &o);
  check(r.subdivide == 1 && hd_count(&B) <= 15 && r.cut > 0 && hd_b.used <= 60, "over: farthest faces cut");
  hd_clear(&B);
  hd_frame(4000);
  check(hd_b.limit == HD_MAX_VERTS, "limit capped at 2048");
  for (int i = 0; i < 600; i++) hd_rect(&B, 0, 0, 1, 1, 0xFFFFFFFFu);
  check(B.n == 2048 && hd_b.cut == 88, "2048 corners at most");
  hd_clear(&B);
  hd_b.detail = 1;
}

static void g_particles(void) {
  hd_particles_init(&PS, 9999);
  check(PS.max == HD_MAX_PARTICLES, "cap 512");
  hd_emit_opts e = {0};
  e.life = 1, e.size = 4, e.size_end = 2, e.color = 0xFFFFFFFFu, e.speed = 10, e.arc = HD_TAU, e.gravity = 100;
  int k = hd_emit(&PS, &R, 1000, &e);
  check(k == 512 && PS.count == 512 && PS.dropped == 488, "1000 asked: 512, 488 dropped");
  hd_particles_update(&PS, 0.5f);
  check(PS.count == 512, "alive at half life");
  float y0 = PS.y[0];
  hd_particles_update(&PS, 0.25f);
  check(PS.y[0] > y0 - 20, "gravity pulls down");
  hd_frame(2000);
  int d = hd_particles_draw(&PS, &B);
  check(d == 500 && hd_count(&B) == 500 && hd_b.cut == 12, "drawn to the budget: 500");
  check(all_clockwise(&B) && (B.v[0].c >> 24) < 255, "clockwise, fading");
  hd_clear(&B);
  hd_particles_update(&PS, 0.3f);
  check(PS.count == 0, "all gone after their life");
  hd_particles_init(&PS, 64);
  e.life = 1, e.life_var = 0;
  hd_emit(&PS, &R, 10, &e);
  check(PS.count == 10 && PS.dropped == 0, "small system");
}

static void g_shapes(void) {
  hd_frame(2000);
  hd_circle(&B, 50, 50, 20, 0xFFFFFFFFu, 0xFFFFFFFFu, 16);
  check(hd_count(&B) == 8, "circle 16 segments: 8 quads");
  hd_ring(&B, 50, 50, 10, 20, 0xFFFFFFFFu, 0xFFFFFFFFu, 0, HD_TAU, 12);
  hd_star(&B, 50, 50, 20, 8, 5, 0, 0xFFFFFFFFu, 0xFFFFFFFFu);
  hd_line(&B, 0, 0, 30, 10, 4, 0xFFFFFFFFu, 0xFFFFFFFFu);
  float path[8] = {0, 0, 20, 5, 40, 0, 60, 10};
  hd_strip(&B, path, 4, 6, 2, 0xFFFFFFFFu, 0x00FFFFFFu, 0, 1);
  check(hd_count(&B) == 8 + 12 + 5 + 1 + 3, "counts");
  check(all_clockwise(&B) && uv_ok(&B), "2D shapes clockwise, uv in range");
  hd_clear(&B);
}

static void g_engine(void) {
  hd_frame(2000);
  hd_rect(&B, 0, 0, 16, 16, 0xFFFFFFFFu);
  int ok = hd_flush(&B);
  check(ok == 1 && B.n == 0, "draw_quads accepted");
  hd_batch_init(&G, g_sprite, 0, HD_ADD | HD_LAYER(HD_FRONT));
  hd_rect(&G, 0, 0, 16, 16, 0xFFFFFFFFu);
  check(hd_flush(&G) == 1, "draw_quads_layer accepted");
}

// the heavy frames: the costs for README.md
static void g_heavy_orb(void) {
  hd_frame(2000);
  hd_light L = hd_light_make(-0.4f, 0.8f, 0.5f, 0.4f);
  hd_render_opts o = {0};
  o.light = &L, o.smooth = 1, o.subdivide = 2;
  hd_transform t = T(200, 100, 0.3f, 0.8f);
  hd_render_result r = hd_render(&B, &ORB, &t, &o);
  check(r.drawn > 0, "drawn");
  hd_flush(&B);
}
static void g_heavy_particles(void) {
  hd_frame(2000);
  hd_particles_init(&PS, 400);
  hd_emit_opts e = {0};
  e.life = 2, e.size = 4, e.color = 0xFFFFFFFFu, e.speed = 30, e.arc = HD_TAU, e.gravity = 50, e.drag = 0.5f;
  hd_emit(&PS, &R, 400, &e);
  hd_particles_update(&PS, 1.0f / 60);
  check(hd_particles_draw(&PS, &B) == 400, "400 drawn");
  hd_flush(&B);
}
static void g_heavy_spell(void) {   // (like the crystal spell: crystal x3 + glow, ring halves, 120 sparks)
  hd_frame(1800);
  static hd_mesh ring;
  static int made;
  if (!made) hd_cylinder(&ring, 44, 8, 24, 0), made = 1;
  hd_light L = hd_light_make(-0.4f, 0.8f, 0.5f, 0.45f);
  hd_render_opts o = {0};
  o.light = &L, o.subdivide = 3, o.glow = &G, o.glow_color = 0xC080D0FFu, o.glow_rim = 1.5f;
  hd_batch_init(&G, g_sprite, 0, HD_ADD | HD_LAYER(HD_FRONT));
  hd_transform t = T(200, 100, 0.3f, 1.1f);
  hd_render(&B, &CRYSTAL, &t, &o);
  hd_render_opts ro = {0};
  ro.subdivide = 1, ro.faces = HD_FACES_BACK;
  hd_transform rt = T(200, 196, 0.45f, -0.5f);
  hd_render(&B, &ring, &rt, &ro);
  ro.faces = HD_FACES_FRONT;
  hd_render(&B, &ring, &rt, &ro);
  hd_particles_init(&PS, 120);
  hd_emit_opts e = {0};
  e.life = 1, e.size = 6, e.size_end = 2, e.color = 0xFFA0E0FFu, e.color_end = 0x004080FFu, e.color_end_set = 1;
  e.speed = 20, e.arc = 0.8f, e.angle = -HD_PI / 2, e.gravity = -60, e.drag = 0.5f;
  hd_emit(&PS, &R, 120, &e);
  hd_particles_update(&PS, 1.0f / 60);
  hd_particles_draw(&PS, &B);
  check(hd_b.used <= 1800 && hd_b.cut == 0, "fits 1800 corners");
  hd_flush(&G);
  hd_flush(&B);
}

typedef void (*group_fn)(void);
static const char* const NAMES[] = {"maths", "projection", "culling", "normals", "sort", "subdivision", "budget",
                                    "particles", "2D shapes", "engine", "heavy orb", "heavy particles",
                                    "heavy spell", "costs"};
static const group_fn FNS[] = {g_maths, g_projection, g_culling, g_normals, g_sort, g_subdivision, g_budget,
                               g_particles, g_shapes, g_engine, g_heavy_orb, g_heavy_particles, g_heavy_spell, 0};
#define NGROUPS (int)(sizeof(FNS) / sizeof(FNS[0]))
static int g_step;
static char g_stats[16384];
static const char* find(const char* s, const char* w) {
  for (; *s; s++) {
    int k = 0;
    while (w[k] && s[k] == w[k]) k++;
    if (!w[k]) return s;
  }
  return 0;
}

static void on_update(int p, double dt) {
  (void)p, (void)dt;
  if (g_step >= NGROUPS) return;
  int i = g_step++;
  // the previous call's gas ("last" of after_update, in budget units: gas / 50): "cost <group> <n>"
  if (i > 0) {
    int n = hod_debug_stats(g_stats, (int)sizeof(g_stats) - 1);
    if (n > (int)sizeof(g_stats) - 1) n = (int)sizeof(g_stats) - 1;
    g_stats[n] = 0;
    const char* h = find(g_stats, "\"name\":\"after_update\"");
    const char* l = h ? find(h, "\"last\":") : 0;
    if (l) {
      char buf[120], *o = buf;
      o = put_str(o, "cost "), o = put_str(o, NAMES[i - 1]), *o++ = ' ';
      for (l += 7; *l >= '0' && *l <= '9'; l++) *o++ = *l;
      hod_log(1, buf, (int)(o - buf));
    }
  }
  g_name = NAMES[i];
  if (!FNS[i]) return;   // (the last step only logs the cost of the one before)
  g_checks = g_failed = 0;
  hd_clear(&B);
  FNS[i]();
  if (!g_failed) {
    char buf[120], *o = buf;
    o = put_str(o, "PASS "), o = put_str(o, g_name), o = put_str(o, " ("), o = put_int(o, g_checks);
    o = put_str(o, " checks)");
    hod_log(1, buf, (int)(o - buf));
  }
}

EXP("hod_init") void hod_init(void) {
  const char* art = "data/opd/skill/dbg/p_dbg00.opd";
  g_sprite = hod_sprite(art, slen(art));
  hd_batch_init(&B, g_sprite, 0, 0);
  hd_rng_seed(&R, 12345);
  hd_cube(&CUBE, 40);
  hd_sphere(&ORB, 30, 16, 12);
  hd_torus(&TORUS, 40, 12, 16, 8);
  hd_crystal(&CRYSTAL, 12, 30, 20, 6, 6);
  hod_on("after_update", 12, (int)(unsigned long)on_update, 0);
}
