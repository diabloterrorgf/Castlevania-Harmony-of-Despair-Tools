// OpenHoD offline test: the behaviour overlay layer (behaviour/bh_overlay_layer.h, T-recomp-fork-f5-overlay). No game,
// no window: made-up lists, cameras and picture rectangles into rex::ui::LayerFrame, checked quad by quad.
//   - world points through the camera onto the presenter's picture (letterboxed, zoomed), screen points as a 1280x720
//     view of it; the picture fitted from the camera when the SDK doesn't know it;
//   - no camera: world draws left out, screen draws kept; quads wholly outside the window left out;
//   - texts become textured glyph quads from the layer's own atlas (version != 0, sampling inside it);
//   - the debug panel: backing + glyphs top right, moved left of a legend box it would cover;
//   - a full list (16384 quads) is drawn whole;
//   - the snapshot side (ovl_list.h): a published list is taken, a stale one (kStaleMs) is not.
#ifndef _CRT_SECURE_NO_WARNINGS
#define _CRT_SECURE_NO_WARNINGS
#endif
#include <cmath>
#include <cstdio>
#include <cstring>
#include <memory>

#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

#include "../behaviour/bh_overlay_layer.h"

namespace ol = hod::behaviour::overlay;

static int g_fail = 0, g_pass = 0;
#define CHECK(c)                                                         \
  do {                                                                   \
    if (c) g_pass++;                                                     \
    else {                                                               \
      g_fail++;                                                          \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c);           \
    }                                                                    \
  } while (0)
static bool approx(double a, double b, double e = 0.01) { return std::fabs(a - b) <= e; }

static ovl::List g_l;   // (large: static)
static void list_clear() { g_l.nq = g_l.nt = 0, g_l.frame = 0, g_l.tick = 0; }   // (its room stays)
static ovl::LText& new_text() {
  if (!bh::array_room(g_l.t, g_l.tcap, g_l.nt + 1)) std::abort();
  g_l.t[g_l.nt] = {};
  return g_l.t[g_l.nt++];
}
static void add_quad(bool screen, float x0, float y0, float x1, float y1, uint32_t col) {
  if (!bh::array_room(g_l.q, g_l.qcap, g_l.nq + 1)) std::abort();
  ovl::LQuad& q = g_l.q[g_l.nq++];
  q.x[0] = x0, q.x[1] = x1, q.x[2] = x1, q.x[3] = x0;
  q.y[0] = y0, q.y[1] = y0, q.y[2] = y1, q.y[3] = y1;
  q.col = col, q.screen = screen;
}
static rex::ui::LayerFrame frame_of(unsigned w, unsigned h) {
  rex::ui::LayerFrame f;
  f.window_width = w, f.window_height = h;
  return f;
}
static void styles_5x7(ovl::Style* st) {   // (built-in fonts: no Windows font needed)
  ovl::style_defaults(st);
  for (int i = 0; i < ovl::ST_COUNT; i++) std::strcpy(st[i].face, "5x7"), st[i].pct = 100;
}

static void test_world_and_screen() {
  // A 1920x1200 window, the 16:9 picture letterboxed 0,60 1920x1080 (as the presenter reports it)
  ovl::Cam cam{1.0, 100.0, 50.0, 0.0, 0.0, 1280.0, 720.0, true};
  list_clear();
  add_quad(false, 200, 10, 300, 20, 0xFF00FF00u);   // world
  add_quad(true, 0, 0, 1280, 720, 0x80FF0000u);     // screen: the whole picture
  ol::Input in;
  in.list = &g_l, in.cam = &cam;
  auto f = frame_of(1920, 1200);
  f.picture_known = true, f.picture_x = 0, f.picture_y = 60, f.picture_width = 1920, f.picture_height = 1080;
  ol::Output o = ol::Build(in, f);
  CHECK(o.quads == 2 && f.quads.size() == 2);
  CHECK(o.picture_w == 1920 && o.picture_h == 1080);
  // world: x' = (200 - 100) * 1.5 = 150, y' = 60 + (10 + 50) * 1.5 = 150; to (300, 20): 300, 165
  CHECK(approx(f.quads[0].x[0], 150) && approx(f.quads[0].y[0], 150) && approx(f.quads[0].x[2], 300) && approx(f.quads[0].y[2], 165));
  CHECK(!f.quads[0].textured && f.quads[0].color == 0xFF00FF00u);
  // screen: the picture's corners; colour ARGB -> RGBA (red in the low byte)
  CHECK(approx(f.quads[1].x[0], 0) && approx(f.quads[1].y[0], 60) && approx(f.quads[1].x[2], 1920) && approx(f.quads[1].y[2], 1140));
  CHECK(f.quads[1].color == 0x800000FFu);

  // Not known: the camera's picture fitted in the window (the same letterbox)
  auto g = frame_of(1920, 1200);
  o = ol::Build(in, g);
  CHECK(g.quads.size() == 2 && approx(g.quads[0].x[0], 150) && approx(g.quads[0].y[0], 150) && approx(g.quads[1].y[0], 60));

  // Zoomed camera (2x, shake 4,-2): x' = (200*2 - 100 + 4) * 1.5 = 456, y' = 60 + (10*2 + 50 - 2) * 1.5 = 162
  ovl::Cam z{2.0, 100.0, 50.0, 4.0, -2.0, 1280.0, 720.0, true};
  in.cam = &z;
  auto h = frame_of(1920, 1200);
  h.picture_known = true, h.picture_x = 0, h.picture_y = 60, h.picture_width = 1920, h.picture_height = 1080;
  ol::Build(in, h);
  CHECK(h.quads.size() == 2 && approx(h.quads[0].x[0], 456) && approx(h.quads[0].y[0], 162));

  // Integer-scaled picture smaller than the window (1280x720 at 320,240 in 1920x1200): world at 1x
  in.cam = &cam;
  auto k = frame_of(1920, 1200);
  k.picture_known = true, k.picture_x = 320, k.picture_y = 240, k.picture_width = 1280, k.picture_height = 720;
  ol::Build(in, k);
  CHECK(k.quads.size() == 2 && approx(k.quads[0].x[0], 420) && approx(k.quads[0].y[0], 300) && approx(k.quads[1].x[2], 1600));
}

static void test_no_camera_and_offscreen() {
  list_clear();
  add_quad(false, 200, 10, 300, 20, 0xFF00FF00u);    // world: no camera, left out
  add_quad(true, 10, 10, 20, 20, 0xFFFFFFFFu);       // screen: kept
  add_quad(true, 2000, 10, 2100, 20, 0xFFFFFFFFu);   // screen, right of the picture and the window: left out
  add_quad(true, -50, -50, -10, -10, 0xFFFFFFFFu);   // left/above the window: left out
  ol::Input in;
  in.list = &g_l;
  auto f = frame_of(1280, 720);
  ol::Output o = ol::Build(in, f);
  CHECK(o.quads == 1 && f.quads.size() == 1 && approx(f.quads[0].x[0], 10));
  // A camera that isn't ok is no camera
  ovl::Cam bad{1.0, 0, 0, 0, 0, 1280, 720, false};
  in.cam = &bad;
  auto g = frame_of(1280, 720);
  o = ol::Build(in, g);
  CHECK(o.quads == 1);
  // Nothing at all: no quads, no atlas wanted
  ol::Input none;
  auto e = frame_of(1280, 720);
  o = ol::Build(none, e);
  CHECK(o.quads == 0 && o.texts == 0 && !o.panel && e.quads.empty());
  // A window of 0: nothing
  in.cam = nullptr;
  auto z = frame_of(0, 0);
  o = ol::Build(in, z);
  CHECK(z.quads.empty() && o.picture_w == 0);
}

static void test_texts() {
  ol::ResetCache();
  ovl::Style st[ovl::ST_COUNT];
  styles_5x7(st);
  list_clear();
  ovl::LText& t = new_text();
  std::memset(&t, 0, sizeof t);
  std::strcpy(t.s, "Hi 1");
  t.n = 4, t.x = 100, t.y = 100, t.size = 2, t.col = 0xFFFF8000u, t.style = ovl::ST_AI, t.ring = 1, t.screen = 1;
  ol::Input in;
  in.list = &g_l, in.styles = st;
  auto f = frame_of(1280, 720);
  ol::Output o = ol::Build(in, f);
  CHECK(o.texts == 1 && !o.atlas_full);
  CHECK(f.atlas && f.atlas->version != 0 && f.atlas->width > 0 && f.atlas->height > 0 &&
        f.atlas->rgba.size() == (size_t)f.atlas->width * f.atlas->height * 4);
  CHECK(f.quads.size() == 3);   // H, i, 1 (the space has no bitmap)
  bool ok = true;
  for (const auto& q : f.quads) {
    ok = ok && q.textured && q.color == 0xFF0080FFu;
    for (int k = 0; k < 4; k++) ok = ok && q.u[k] >= 0 && q.u[k] <= 1 && q.v[k] >= 0 && q.v[k] <= 1;
  }
  CHECK(ok);
  // the letters run left to right from the text's place, at 2 px per 5x7 pixel (100% style, 720 high)
  CHECK(f.quads[0].x[0] >= 100 - 4 && f.quads[0].x[0] < 104 && f.quads[1].x[0] > f.quads[0].x[0] &&
        f.quads[2].x[0] > f.quads[1].x[0]);
  CHECK(approx(f.quads[0].x[1] - f.quads[0].x[0], 5 * 2 + 2 * 2, 0.5));   // 5 px wide letter + the ring on both sides
  // The same frame again: the atlas is kept (same version: the renderer uploads nothing)
  const uint64_t v = f.atlas->version;
  auto g = frame_of(1280, 720);
  ol::Build(in, g);
  CHECK(g.atlas && g.atlas->version == v && g.quads.size() == 3);
  // A bigger size wants another set: a new atlas version
  t.size = 4;
  auto h = frame_of(1280, 720);
  ol::Build(in, h);
  CHECK(h.atlas && h.atlas->version != v && h.quads.size() == 3);
  // A world text with no camera: not drawn
  t.screen = 0;
  auto w = frame_of(1280, 720);
  o = ol::Build(in, w);
  CHECK(o.texts == 0 && w.quads.empty());
}

static const uint32_t kBackingRgba = 0xFF101010u;
static int find_backing(const rex::ui::LayerFrame& f) {
  for (size_t i = 0; i < f.quads.size(); i++)
    if (!f.quads[i].textured && f.quads[i].color == kBackingRgba) return (int)i;
  return -1;
}
static void test_panel() {
  ol::ResetCache();
  ovl::Style st[ovl::ST_COUNT];
  styles_5x7(st);
  ovl::Text p;
  std::memset(&p, 0, sizeof p);
  p.n = 2;
  std::strcpy(p.line[0], "script: test");
  std::strcpy(p.line[1], "hp 10");
  p.color[0] = 0xFFFFFF, p.color[1] = 0x00FF00;
  ol::Input in;
  in.panel = &p, in.styles = st;
  auto f = frame_of(1920, 1080);   // scale 2
  ol::Output o = ol::Build(in, f);
  CHECK(o.panel);
  int b = find_backing(f);
  CHECK(b == 0);
  const int s = ovl::scale_for(1920, 1080);
  CHECK(s == 2);
  const double right0 = b >= 0 ? f.quads[b].x[1] : 0;
  CHECK(approx(right0, 1920 - ovl::kMargin * s));
  CHECK(b >= 0 && f.quads[b].y[0] >= 0 && f.quads[b].y[0] < 200);
  size_t glyphs = 0;
  for (const auto& q : f.quads) glyphs += q.textured;
  CHECK(glyphs == std::strlen("script:test") + std::strlen("hp10"));   // (spaces have no bitmap)
  CHECK(f.quads.back().color == 0xFF00FF00u);                        // line 2 green, opaque

  // A legend box (screen space) where the panel is: the panel moves left of it
  list_clear();
  add_quad(true, 1000, 0, 1280, 300, 0xC0000000u);   // (screen 1000..1280 -> window 1500..1920)
  in.list = &g_l;
  auto g = frame_of(1920, 1080);
  o = ol::Build(in, g);
  CHECK(o.panel && o.quads == 1);
  b = find_backing(g);
  CHECK(b > 0);   // (after the list's quad: the panel draws over the layer)
  CHECK(b > 0 && g.quads[b].x[1] <= 1500 - 2 * s + 0.5 && g.quads[b].x[1] >= 1400);
  CHECK(!g.quads[0].textured && approx(g.quads[0].x[0], 1500));

  // Panel closed: none
  in.panel = nullptr;
  auto h = frame_of(1920, 1080);
  o = ol::Build(in, h);
  CHECK(!o.panel && find_backing(h) < 0);
}

static void test_full_list() {
  list_clear();
  const int many = 40000;   // (16,384 was the most)
  for (int i = 0; i < many; i++) add_quad(true, (float)(i % 1200), (float)(i / 1200 * 20), (float)(i % 1200 + 4), (float)(i / 1200 * 20 + 4), 0xFFFFFFFFu);
  CHECK(g_l.nq == many);
  ol::Input in;
  in.list = &g_l;
  auto f = frame_of(1280, 720);
  ol::Output o = ol::Build(in, f);
  CHECK(o.quads == many && f.quads.size() == (size_t)many);
}

static void test_snapshot_stale() {
  static ovl::List out;
  ovl::LQuad q{};
  q.screen = 1, q.col = 0xFFFFFFFFu;
  CHECK(ovl::add_quads(7, &q, 1));
  ovl::publish(7);
  CHECK(ovl::snapshot(&out) && out.nq == 1 && out.frame == 7);
  ovl::g_pub.tick = GetTickCount64() - ovl::kStaleMs - 10;   // (published long ago: the game stopped publishing)
  CHECK(!ovl::snapshot(&out));
  // No list this frame: an older one is dropped once 2 frames old
  ovl::publish(10);
  CHECK(ovl::g_pub.nq == 0 && !ovl::g_list_have.load());
}

// A boss room's HP bar (T-recomp-fork-bossroom-bar): frame, empty part, fill, the label centred above; no list needed
static void test_bar() {
  ol::ResetCache();
  ovl::Style st[ovl::ST_COUNT];
  styles_5x7(st);
  ol::Bar bar;
  bar.frac = 0.5f, bar.label = "Boss";
  ol::Input in;
  in.bar = &bar, in.styles = st;
  auto f = frame_of(1280, 720);
  ol::Output o = ol::Build(in, f);
  CHECK(o.bar && o.quads == 0 && o.texts == 0 && !o.atlas_full);
  CHECK(f.quads.size() == 3 + 4);   // frame, empty, fill, then B o s s
  CHECK(!f.quads[0].textured && f.quads[0].color == 0xFF101010u && approx(f.quads[0].x[0], 438) &&
        approx(f.quads[0].y[0], 38) && approx(f.quads[0].x[2], 842) && approx(f.quads[0].y[2], 54));
  CHECK(!f.quads[1].textured && f.quads[1].color == 0xFF101040u && approx(f.quads[1].x[0], 440) && approx(f.quads[1].x[2], 840));
  CHECK(!f.quads[2].textured && f.quads[2].color == 0xFF3030D0u && approx(f.quads[2].x[0], 440) && approx(f.quads[2].x[2], 640));
  bool text_ok = true;
  for (size_t i = 3; i < f.quads.size(); i++)
    text_ok = text_ok && f.quads[i].textured && f.quads[i].y[2] <= 38 && f.quads[i].x[0] > 600 && f.quads[i].x[2] < 680;
  CHECK(text_ok);   // (above the frame, around the centre)
  // empty: no fill; over full: as full; no label: no letters; a 2x picture: the box x 2
  bar.frac = 0, bar.label = "";
  auto g = frame_of(1280, 720);
  o = ol::Build(in, g);
  CHECK(o.bar && g.quads.size() == 2);
  bar.frac = 7.0f;
  auto h = frame_of(2560, 1440);
  o = ol::Build(in, h);
  CHECK(h.quads.size() == 3 && approx(h.quads[2].x[0], 880) && approx(h.quads[2].x[2], 1680) && approx(h.quads[2].y[0], 80));
  // none: nothing drawn
  in.bar = nullptr;
  auto k = frame_of(1280, 720);
  o = ol::Build(in, k);
  CHECK(!o.bar && k.quads.empty());
}

// Space "screen" off 16:9 (B-fork-overlay-screen-ultrawide): the 1280x720 view is the picture's largest 16:9 part in
// the middle (bh::screen_area, as hod.draw), k picture pixels a screen pixel both ways; text sizes and
// hod.overlay.text_width follow the same k
static void test_screen_off_16_9() {
  list_clear();
  add_quad(true, 0, 0, 1280, 720, 0x80FF0000u);
  ol::Input in;
  in.list = &g_l;
  // 64:27 (2560x1080): pillars of 320 on both sides, the full height
  auto f = frame_of(2560, 1080);
  f.picture_known = true, f.picture_x = 0, f.picture_y = 0, f.picture_width = 2560, f.picture_height = 1080;
  ol::Output o = ol::Build(in, f);
  CHECK(o.quads == 1 && f.quads.size() == 1);
  CHECK(approx(f.quads[0].x[0], 320) && approx(f.quads[0].y[0], 0) && approx(f.quads[0].x[2], 2240) && approx(f.quads[0].y[2], 1080));
  // 16:10 (1920x1200): the full width, 60 above and below
  auto g = frame_of(1920, 1200);
  g.picture_known = true, g.picture_x = 0, g.picture_y = 0, g.picture_width = 1920, g.picture_height = 1200;
  o = ol::Build(in, g);
  CHECK(g.quads.size() == 1 && approx(g.quads[0].x[0], 0) && approx(g.quads[0].y[0], 60) && approx(g.quads[0].x[2], 1920) &&
        approx(g.quads[0].y[2], 1140));
  // a picture placed inside the window: its area moves with it
  auto h = frame_of(3000, 1200);
  h.picture_known = true, h.picture_x = 220, h.picture_y = 60, h.picture_width = 2560, h.picture_height = 1080;
  o = ol::Build(in, h);
  CHECK(h.quads.size() == 1 && approx(h.quads[0].x[0], 540) && approx(h.quads[0].y[0], 60) && approx(h.quads[0].x[2], 2460));
  // the snapshot side's to_bb: the same place (no camera: the whole buffer is the picture)
  double x, y;
  CHECK(ovl::to_bb(true, 640, 360, nullptr, 2560, 1080, &x, &y) && approx(x, 1280) && approx(y, 540));
  CHECK(ovl::to_bb(true, 0, 0, nullptr, 1920, 1200, &x, &y) && approx(x, 0) && approx(y, 60));
  // a text's place and size: at 2560x1080 as at 1280x720 scaled by 1.5 from x 320
  ol::ResetCache();
  ovl::Style st[ovl::ST_COUNT];
  styles_5x7(st);
  list_clear();
  ovl::LText& t = new_text();
  std::strcpy(t.s, "H"), t.n = 1, t.x = 0, t.y = 0, t.size = 2, t.style = ovl::ST_COLLISION, t.col = 0xFFFFFFFFu, t.screen = 1;
  in.styles = st;
  auto k = frame_of(2560, 1080);
  k.picture_known = true, k.picture_x = 0, k.picture_y = 0, k.picture_width = 2560, k.picture_height = 1080;
  o = ol::Build(in, k);
  CHECK(o.texts == 1 && k.quads.size() == 1 && k.quads[0].x[0] >= 320 - 8 && k.quads[0].x[0] < 330);
  // a picture taller than 16:9 (1920x1200): the text as tall as on 1920x1080 (3 px a 5x7 pixel), not 1200 / 720
  auto m = frame_of(1920, 1200);
  m.picture_known = true, m.picture_x = 0, m.picture_y = 0, m.picture_width = 1920, m.picture_height = 1200;
  o = ol::Build(in, m);
  auto n = frame_of(1920, 1080);
  n.picture_known = true, n.picture_x = 0, n.picture_y = 0, n.picture_width = 1920, n.picture_height = 1080;
  o = ol::Build(in, n);
  CHECK(m.quads.size() == 1 && n.quads.size() == 1 &&
        approx(m.quads[0].x[1] - m.quads[0].x[0], n.quads[0].x[1] - n.quads[0].x[0]) &&
        approx(m.quads[0].y[2] - m.quads[0].y[0], n.quads[0].y[2] - n.quads[0].y[0]) && approx(m.quads[0].y[0] - n.quads[0].y[0], 60));
  // hod.overlay.text_width: the same screen width and line on 1280x720, 5120x2160 (64:27 at k 3) and 3840x2400 (16:10, k 3)
  double l0 = 0, l1 = 0, l2 = 0;
  const double w0 = ovl::text_width_screen(st[ovl::ST_COLLISION], 1, "Hi", 2, 1280, 720, &l0);
  const double w1 = ovl::text_width_screen(st[ovl::ST_COLLISION], 1, "Hi", 2, 5120, 2160, &l1);
  const double w2 = ovl::text_width_screen(st[ovl::ST_COLLISION], 1, "Hi", 2, 3840, 2400, &l2);
  CHECK(approx(w0, 12) && approx(w1, w0) && approx(w2, w0) && l0 > 0 && approx(l1, l0) && approx(l2, l0));
  ol::ResetCache();
}

int main() {
  test_world_and_screen();
  test_screen_off_16_9();
  test_bar();
  test_no_camera_and_offscreen();
  test_texts();
  test_panel();
  test_full_list();
  test_snapshot_stale();
  ol::ResetCache();
  std::printf("test_overlay_layer: %d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
