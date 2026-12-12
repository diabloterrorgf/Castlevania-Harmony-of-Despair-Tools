// Tests of the overlay layer's picture (ovl_raster.h; B-api-screen-text-zoom, 2026-12-12): the whole-number scale per
// back buffer size, the panel's place, exact glyph pixels at each scale, the line colours, the clip and the three
// pixel formats. Build: build_ovl.cmd; run from tools\hodproxy\tests\harness.
#include <cstdio>
#include <vector>
#include "../../ovl_raster.h"

static int g_fail = 0, g_ok = 0;
#define CHECK(c, what)                                \
  do {                                                \
    if (c) {                                          \
      g_ok++;                                         \
    } else {                                          \
      g_fail++;                                       \
      printf("FAIL %s (line %d)\n", what, __LINE__); \
    }                                                 \
  } while (0)

using namespace ovl;

static void set_text(Text& t, std::initializer_list<const char*> lines, uint32_t col = 0xFFFFFFFFu) {
  memset(&t, 0, sizeof t);
  for (const char* l : lines) {
    snprintf(t.line[t.n], sizeof t.line[0], "%s", l);
    t.color[t.n++] = col;
  }
}

struct Img {
  int w, h;
  uint32_t pitch;
  std::vector<uint8_t> px;
  uint32_t at(int x, int y) const { return *(const uint32_t*)&px[(size_t)y * pitch + (size_t)x * 4]; }
};
static Img draw(const Text& t, int bw, int bh, Fmt f, Layout* L) {
  Img m = {};
  if (!layout(t, bw, bh, L)) return m;
  m.w = L->w, m.h = L->h, m.pitch = ((uint32_t)L->w * 4 + 255) & ~255u;
  m.px.assign((size_t)m.pitch * m.h, 0xCD);
  raster(t, *L, f, m.px.data(), m.pitch);
  return m;
}

static void test_scale() {
  CHECK(scale_for(1280, 720) == 1, "scale: 720 -> 1");
  CHECK(scale_for(1920, 1080) == 2, "scale: 1080 -> 2");
  CHECK(scale_for(2560, 1440) == 3, "scale: 1440 -> 3");
  CHECK(scale_for(3840, 2160) == 4, "scale: 2160 -> 4");
  CHECK(scale_for(1366, 768) == 1, "scale: 768 -> 1");
  CHECK(scale_for(640, 360) == 1, "scale: never below 1");
  CHECK(scale_for(1280, 2160) == 1, "scale: a narrow buffer keeps it to the width");
  CHECK(scale_for(0, 720) == 0, "scale: no buffer");
}

// Each glyph pixel of T at scale s: a block of s x s, exactly
static void test_glyph(int bw, int bh) {
  Text t;
  set_text(t, {"T"});
  Layout L;
  Img m = draw(t, bw, bh, FMT_BGRA8, &L);
  int s = scale_for(bw, bh);
  char what[96];
  snprintf(what, sizeof what, "glyph %dx%d: layout at scale %d", bw, bh, s);
  CHECK(L.s == s && m.w == (5 + 2 * kPad) * s && m.h == (7 + 2 * kPad) * s, what);
  const uint32_t white = 0xFFFFFFFFu, back = pixel(kBacking, FMT_BGRA8);
  bool ok = true;
  for (int y = 0; y < m.h; y++)
    for (int x = 0; x < m.w; x++) {
      int gx = x / s - kPad, gy = y / s - kPad;
      bool on = gx >= 0 && gx < 5 && gy >= 0 && gy < 7 && (kFont['T' - 32][gy] & (16 >> gx));
      if (m.at(x, y) != (on ? white : back)) ok = false;
    }
  snprintf(what, sizeof what, "glyph %dx%d: T's pixels exact (top row %d px wide)", bw, bh, 5 * s);
  CHECK(ok, what);
  snprintf(what, sizeof what, "glyph %dx%d: top right, 8 px (scaled) from the right edge", bw, bh);
  CHECK(L.x + L.w == bw - kMargin * s && L.y == (int)std::lround(bh * 64.0 / 720.0) - kPad * s, what);
}

static void test_letters_and_colours() {
  Text t;
  set_text(t, {"LUA B1", "lua"});
  t.color[1] = 0xFFFF5050u;
  Layout L;
  Img m = draw(t, 1920, 1080, FMT_RGBA8, &L);
  CHECK(L.s == 2 && m.w == (6 * 6 - 1 + 2 * kPad) * 2 && m.h == (2 * kLineH - 3 + 2 * kPad) * 2, "text: size of 2 lines, 6 cols");
  // A's top row (01110): pixels 1-3 on, at scale 2 (the row the game's sampling dropped: "LUA" read "LUN")
  int ax = (kPad + 2 * kAdv) * 2, ay = kPad * 2;
  uint32_t w = pixel(0xFFFFFFFFu, FMT_RGBA8), back = pixel(kBacking, FMT_RGBA8);
  bool top = m.at(ax, ay) == back && m.at(ax + 1, ay + 1) == back;
  for (int k = 2; k < 8; k++) top = top && m.at(ax + k, ay) == w && m.at(ax + k, ay + 1) == w;
  top = top && m.at(ax + 8, ay) == back;
  CHECK(top, "text: A's top row is there, 3 texels x 2 px");
  // lower case drawn as upper case, in the line's colour
  int ly = (kPad + kLineH) * 2;
  uint32_t red = pixel(0xFFFF5050u, FMT_RGBA8);
  CHECK(m.at(kPad * 2, ly) == red && red == 0xFF5050FFu, "text: line 2 in its colour (RGBA8 byte order)");
  bool same = true;
  for (int y = 0; y < 14; y++)
    for (int x = 0; x < 3 * 12; x++) {
      uint32_t a = m.at(kPad * 2 + x, kPad * 2 + y), b = m.at(kPad * 2 + x, ly + y);
      if ((a == back) != (b == back)) same = false;
    }
  CHECK(same, "text: lua drawn as LUA");
  // a space and the gap between letters stay backing
  bool gap = true;
  for (int y = 0; y < 14; y++) gap = gap && m.at((kPad + 3 * kAdv) * 2 + 2, kPad * 2 + y) == back;
  CHECK(gap, "text: the space is backing");
}

static void test_formats() {
  CHECK(fmt_of_dxgi(28) == FMT_RGBA8 && fmt_of_dxgi(29) == FMT_RGBA8, "fmt: R8G8B8A8 (+ sRGB)");
  CHECK(fmt_of_dxgi(87) == FMT_BGRA8 && fmt_of_dxgi(91) == FMT_BGRA8 && fmt_of_dxgi(88) == FMT_BGRA8, "fmt: B8G8R8A8/X8");
  CHECK(fmt_of_dxgi(24) == FMT_RGB10A2, "fmt: R10G10B10A2");
  CHECK(fmt_of_dxgi(10) == FMT_NONE && fmt_of_dxgi(0) == FMT_NONE, "fmt: FP16 / unknown: none");
  CHECK(pixel(0xFF112233u, FMT_BGRA8) == 0xFF112233u, "pixel: BGRA8");
  CHECK(pixel(0xFF112233u, FMT_RGBA8) == 0xFF332211u, "pixel: RGBA8");
  CHECK(pixel(0xFFFFFFFFu, FMT_RGB10A2) == 0xFFFFFFFFu, "pixel: RGB10A2 white");
  CHECK(pixel(0xFFFF0000u, FMT_RGB10A2) == (0xC0000000u | 1023u), "pixel: RGB10A2 red in the low bits");
  Text t;
  set_text(t, {"A"});
  Layout L;
  Img m = draw(t, 1280, 720, FMT_NONE, &L);
  bool untouched = true;
  for (uint8_t b : m.px) untouched = untouched && b == 0xCD;
  CHECK(untouched, "fmt none: nothing written");
}

static void test_clip() {
  Text t;
  char full[kCols + 1];
  memset(full, 'X', kCols), full[kCols] = 0;
  set_text(t, {full});
  Layout L;
  CHECK(layout(t, 1280, 720, &L) && L.sx == 0 && L.x == 1280 - 8 - (50 * 6 - 1 + 8), "clip: 50 columns fit at 1280");
  CHECK(layout(t, 200, 720, &L) && L.x == 0 && L.sx > 0 && L.w == 200 - 8, "clip: a narrow buffer cuts the left part");
  Img m = draw(t, 200, 720, FMT_BGRA8, &L);
  CHECK(m.w == L.w && m.px.size() == (size_t)m.pitch * m.h, "clip: the cut image");
  Text many;
  memset(&many, 0, sizeof many);
  for (int i = 0; i < kLines; i++) snprintf(many.line[i], sizeof many.line[0], "LINE %d", i), many.color[i] = ~0u;
  many.n = kLines;
  CHECK(layout(many, 1280, 200, &L) && L.y + L.h == 200, "clip: a short buffer cuts the bottom");
  Text none;
  memset(&none, 0, sizeof none);
  CHECK(!layout(none, 1280, 720, &L), "clip: no lines: nothing");
  set_text(t, {""});
  CHECK(!layout(t, 1280, 720, &L), "clip: empty lines: nothing");
  CHECK(!layout(many, 0, 0, &L), "clip: no buffer: nothing");
}

// The panel with another glyph set: 5x7 at scale 2 on a 720 buffer (the padding follows the set's scale), and outlined
static void test_glyph_sets() {
  Text t;
  set_text(t, {"T"});
  GlyphSet gs;
  CHECK(build_5x7(gs, false, 2), "gs: 5x7 at 2 built");
  Layout L;
  CHECK(layout(t, 1280, 720, &L, &gs) && L.gs == &gs && L.s == 2, "gs: layout with a 5x7@2 set at 1280x720 (padding scale 2)");
  CHECK(L.w == 10 + 2 * kPad * 2 && L.h == 14 + 2 * kPad * 2, "gs: image size = set width + padding, cap height + padding");
  CHECK(L.x + L.w == 1280 - kMargin * 2 && L.y == 64 - kPad * 2, "gs: top right at the set's scale");
  Img m = {};
  m.w = L.w, m.h = L.h, m.pitch = ((uint32_t)L.w * 4 + 255) & ~255u;
  m.px.assign((size_t)m.pitch * m.h, 0xCD);
  raster(t, L, FMT_BGRA8, m.px.data(), m.pitch);
  const uint32_t white = 0xFFFFFFFFu, back = pixel(kBacking, FMT_BGRA8);
  bool ok = true;
  for (int y = 0; y < m.h; y++)
    for (int x = 0; x < m.w; x++) {
      int gx = (x - kPad * 2) >= 0 ? (x - kPad * 2) / 2 : -1, gy = (y - kPad * 2) >= 0 ? (y - kPad * 2) / 2 : -1;
      bool on = gx >= 0 && gx < 5 && gy >= 0 && gy < 7 && (kFont['T' - 32][gy] & (16 >> gx));
      if (m.at(x, y) != (on ? white : back)) ok = false;
    }
  CHECK(ok, "gs: T's pixels at 5x7@2 exact (2 x 2 blocks, no ring)");
  CHECK(m.at(kPad * 2, kPad * 2) == white && m.at(kPad * 2 + 9, kPad * 2 + 1) == white && m.at(kPad * 2 + 9, kPad * 2 + 2) == back &&
            m.at(kPad * 2 + 4, kPad * 2 + 13) == white,
        "gs: T's bar and stem at the expected places");
  free_set(gs);

  CHECK(build_outlined(gs, 1), "gs: outlined at 1 built");
  set_text(t, {"Hit"});
  CHECK(layout(t, 1280, 720, &L, &gs) && L.s == 1 && L.w == set_width(gs, "Hit", 3) + 2 * kPad, "gs: outlined layout");
  m = {};
  m.w = L.w, m.h = L.h, m.pitch = ((uint32_t)L.w * 4 + 255) & ~255u;
  m.px.assign((size_t)m.pitch * m.h, 0xCD);
  raster(t, L, FMT_BGRA8, m.px.data(), m.pitch);
  int nonback = 0, black = 0, letter = 0;
  for (int y = 0; y < m.h; y++)
    for (int x = 0; x < m.w; x++) {
      uint32_t p = m.at(x, y);
      if (p != back) nonback++;
      if (p == 0xFF000000u) black++;
      if (p == white) letter++;
    }
  CHECK(nonback > 20 && black > 0 && letter > 0, "gs: outlined draws letters and a black ring over the backing");
  bool edge = true;   // (the corner stays backing)
  edge = m.at(0, 0) == back && m.at(m.w - 1, m.h - 1) == back;
  CHECK(edge, "gs: outlined: the panel's corners are backing");
  free_set(gs);
}

int main() {
  test_scale();
  test_glyph(1280, 720);
  test_glyph(1920, 1080);
  test_glyph(2560, 1440);
  test_glyph(3840, 2160);
  test_letters_and_colours();
  test_formats();
  test_clip();
  test_glyph_sets();
  printf("ovl_raster: %d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
