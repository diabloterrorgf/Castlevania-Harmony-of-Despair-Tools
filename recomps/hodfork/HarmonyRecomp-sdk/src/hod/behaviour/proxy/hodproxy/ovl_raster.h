// ovl_raster.h: the proxy's own overlay picture (B-api-screen-text-zoom, 2026-12-12). The script debug panel's text
// drawn on the CPU into a small image at a whole-number scale picked from the back buffer's size, in the back buffer's
// own pixel format, so it can be copied straight into the back buffer at present time (ovl_d3d12.h). Out of the game's
// sprite route: the game's zoomed, non-integer back-buffer scaling dropped rows of the 5x7 letters ("LUA" read "LUN").
// Its font and size are the panel style's (ovl_font.h, HOD_OVERLAY_STYLE; default 5x7 at 100 %: the look above).
// No Windows calls but the heap: the harness tests it as it is (test_ovl_raster.cpp).
//   - scale_for(w, h): 720 high -> 1, 1080 -> 2, 1440 -> 3, 2160 -> 4 (and never wider than the width allows)
//   - layout(t, w, h, &L [, gs]): the panel's place (top right, as the old 1280x720 panel at x 972, y 64), clipped to
//     the buffer; gs the glyph set to draw with (none: the 5x7 font at scale_for); below: its top at least there;
//     right (> 0): its right edge there
//   - raster(t, L, fmt, px, pitch): the backing and the letters, one 32-bit pixel each (the three formats below)
#pragma once
#include <cstdint>
#include <cstring>
#include <cmath>
#include "ovl_font.h"

namespace ovl {

static const int kLines = 24, kCols = 50;
static const int kPad = 4, kMargin = 8;
static const uint32_t kBacking = 0xFF101010u;   // (opaque: a copy can't blend)

// The text (the debug panel's lines; colour 0xAARRGGBB per line, alpha ignored)
struct Text {
  int n;
  char line[kLines][kCols + 1];
  uint32_t color[kLines];
};

// The pixel formats the copy can write (DXGI_FORMAT values; others: nothing drawn)
enum Fmt : int {
  FMT_NONE = 0,
  FMT_RGBA8 = 1,     // R8G8B8A8_UNORM (28) / _SRGB (29)
  FMT_BGRA8 = 2,     // B8G8R8A8_UNORM (87) / _SRGB (91), B8G8R8X8_UNORM (88) / _SRGB (93)
  FMT_RGB10A2 = 3,   // R10G10B10A2_UNORM (24)
};
static Fmt fmt_of_dxgi(uint32_t f) {
  switch (f) {
    case 28: case 29: return FMT_RGBA8;
    case 87: case 88: case 91: case 93: return FMT_BGRA8;
    case 24: return FMT_RGB10A2;
    default: return FMT_NONE;
  }
}
// One 0xAARRGGBB colour as a pixel of fmt (opaque)
static uint32_t pixel(uint32_t argb, Fmt fmt) {
  uint32_t r = (argb >> 16) & 0xFF, g = (argb >> 8) & 0xFF, b = argb & 0xFF;
  switch (fmt) {
    case FMT_RGBA8: return 0xFF000000u | (b << 16) | (g << 8) | r;
    case FMT_BGRA8: return 0xFF000000u | (r << 16) | (g << 8) | b;
    case FMT_RGB10A2: {
      auto x = [](uint32_t c) { return (c * 1023u + 127u) / 255u; };
      return 0xC0000000u | (x(b) << 20) | (x(g) << 10) | x(r);
    }
    default: return 0;
  }
}
// a over b by k / 255 (0xRRGGBB parts; the result opaque)
static uint32_t mix(uint32_t b, uint32_t a, uint32_t k) {
  if (k >= 255) return a | 0xFF000000u;
  if (!k) return b | 0xFF000000u;
  uint32_t out = 0xFF000000u;
  for (int sh = 0; sh <= 16; sh += 8) {
    uint32_t cb = (b >> sh) & 0xFF, ca = (a >> sh) & 0xFF;
    out |= ((cb * (255 - k) + ca * k + 127) / 255) << sh;
  }
  return out;
}

// The whole-number scale for a back buffer of w x h (1280x720 space: 1 px there is s px here)
static int scale_for(int w, int h) {
  if (w <= 0 || h <= 0) return 0;
  int sh = (int)std::lround(h / 540.0), sw = (int)std::lround(w / 960.0);
  int s = sh < sw ? sh : sw;
  return s < 1 ? 1 : s;
}

// The 5x7 set at whole-number scale s (the default panel font), kept between calls (one caller at a time: the
// present hook's compose, or a test)
static const GlyphSet* panel_5x7(int s) {
  static GlyphSet gs;
  if (!gs.cells || gs.px != s) {
    free_set(gs);
    if (!build_5x7(gs, false, s)) return nullptr;
  }
  return &gs;
}

// The panel's place in the back buffer: the image is w x h at (x, y) (clipped: the image's own pixel (sx, sy) lands
// at (x, y)); s the padding's scale, gs the glyph set. w or h 0: nothing to draw.
struct Layout {
  int s, x, y, w, h, sx, sy;
  const GlyphSet* gs;
};
static int line_len(const Text& t, int i) {
  int k = 0;
  while (k < kCols && t.line[i][k]) k++;
  return k;
}
static bool layout(const Text& t, int bw, int bh, Layout* L, const GlyphSet* gs = nullptr, int below = 0, int right = 0) {
  memset(L, 0, sizeof *L);
  int n = t.n < kLines ? t.n : kLines;
  int s0 = scale_for(bw, bh);
  if (n <= 0 || s0 <= 0) return false;
  if (!gs) gs = panel_5x7(s0);
  if (!gs) return false;
  int s = gs->kind == FK_GDI ? (int)std::lround(gs->px / 10.0) : gs->px;   // (the padding's scale)
  if (s < 1) s = 1;
  int widest = 0;
  for (int i = 0; i < n; i++) {
    int w = set_width(*gs, t.line[i], (size_t)line_len(t, i));
    if (w > widest) widest = w;
  }
  if (widest <= 0) return false;
  int fw = widest + 2 * kPad * s, fh = (n - 1) * gs->line_h + gs->cap_h + 2 * kPad * s;
  int x = right > 0 ? right - fw : bw - kMargin * s - fw;   // (right: moved left, its right edge there, ovl_d3d12.h panel_left)
  int y = (int)std::lround(bh * 64.0 / 720.0) - kPad * s;
  if (below > y) y = below;   // (moved down: clear of what the layer draws there, ovl_d3d12.h panel_below)
  int sx = 0, sy = 0;
  if (x < 0) sx = -x, x = 0;   // (wider than the buffer: its left part cut)
  if (y < 0) sy = -y, y = 0;
  int w = fw - sx, h = fh - sy;
  if (x + w > bw) w = bw - x;
  if (y + h > bh) h = bh - y;
  if (w <= 0 || h <= 0) return false;
  L->s = s, L->x = x, L->y = y, L->w = w, L->h = h, L->sx = sx, L->sy = sy, L->gs = gs;
  return true;
}

// The image of L.w x L.h pixels (pitch in bytes): the backing, then each line's letters in its colour (a font with
// its own ring, the outlined one, draws it black under the letters)
static void raster(const Text& t, const Layout& L, Fmt fmt, uint8_t* px, uint32_t pitch) {
  if (!L.w || !L.h || fmt == FMT_NONE || !L.gs) return;
  const GlyphSet& gs = *L.gs;
  uint32_t back = pixel(kBacking, fmt);
  for (int y = 0; y < L.h; y++) {
    uint32_t* row = (uint32_t*)(px + (size_t)y * pitch);
    for (int x = 0; x < L.w; x++) row[x] = back;
  }
  const bool ring = gs.kind == FK_OUTLINED;
  const int pad = kPad * L.s, n = t.n < kLines ? t.n : kLines;
  for (int i = 0; i < n; i++) {
    uint32_t col = t.color[i] & 0xFFFFFFu;
    int top = pad + i * gs.line_h - L.sy;
    int pen = pad - L.sx;
    for (int k = 0; k < kCols && t.line[i][k]; k++) {
      unsigned ch = (unsigned char)t.line[i][k];
      if (ch < 32 || ch > 126) continue;
      const Glyph& g = gs.g[ch - 32];
      const uint8_t* cell = gs.cells + (size_t)g.at * 2;
      for (int r = 0; r < g.h; r++) {
        int yy = top + g.oy + r;
        if (yy < 0 || yy >= L.h) continue;
        uint32_t* row = (uint32_t*)(px + (size_t)yy * pitch);
        for (int c = 0; c < g.w; c++) {
          int xx = pen + g.ox + c;
          if (xx < 0 || xx >= L.w) continue;
          uint32_t a = cell[((size_t)r * g.w + c) * 2], rg = ring ? cell[((size_t)r * g.w + c) * 2 + 1] : 0;
          if (!a && !rg) continue;
          uint32_t base = kBacking & 0xFFFFFFu;
          if (rg) base = mix(base, 0, rg) & 0xFFFFFFu;
          row[xx] = pixel(mix(base, col, a), fmt);
        }
      }
      pen += g.adv;
    }
  }
}

}  // namespace ovl
