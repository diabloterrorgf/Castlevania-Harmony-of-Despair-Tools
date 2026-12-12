// Tests of the owner draw's fitted sprites (bh_screenfit.h; B-api-screen-text-zoom, 2026-12-12): a space "screen" or
// snap frame drawn at a rounded world point, its vertices moved after. Modelled on the game's sprite draw 823D2648:
// the packet's matrix puts a vertex v at point + scale * v (823D69E0, scale = sprite +0x28 / +0x2C); the frame's u / v
// move by c / (frame size * scale * zoom), i.e. c / (scale * zoom) texels; a world point x lands at back buffer pixel
// x * zoom - [+736] + shake (824731F0). The letters stay whole when that move is c back buffer pixels of the size the
// frame lands at (the game's own half-pixel), which needs the draw's scale to be the landed one.
// Build: build_screenfit.cmd; run from tools\hodproxy\tests\harness.
#include <cmath>
#include <cstdio>
#include "../../../../tools/hodproxy/behaviour/bh_screenfit.h"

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

struct Cam {
  double zoom, sx, sy, k, shx, shy;
};
// features.h's behaviour_screen_x / _y (screen pixels -> the world point on a whole back buffer pixel)
static double screen_x(const Cam& c, double x) { return (std::round(x * c.k) + c.sx - c.shx) / c.zoom; }
static double screen_y(const Cam& c, double y) { return (std::round(y * c.k) - c.sy - c.shy) / c.zoom; }
// the game: a world point -> back buffer pixel (with the shake)
static double bb_x(const Cam& c, double wx) { return wx * c.zoom - c.sx + c.shx; }
static double bb_y(const Cam& c, double wy) { return wy * c.zoom + c.sy + c.shy; }

static const double kMove = 0.5;   // (the game's u / v move constant: half a back buffer pixel)
// the game's u / v move in back buffer pixels of the frame as it lands (texel size land_s * zoom)
static double move_px(double draw_s, double land_s, double zoom) { return kMove / (draw_s * zoom) * (land_s * zoom); }

// One letter of the debug panel at screen point (X, Y) with frame vertices (the 5x7 cell, y up); checks the corners
// land on whole back buffer pixels, k pixels a texel apart, and the u / v move is half a pixel
static void letter(const Cam& c, double X, double Y, const char* what) {
  double scale = 1, ws = c.k / c.zoom, sx = scale * ws, sy = scale * ws;
  double x = screen_x(c, X), y = screen_y(c, Y);
  double rx = std::round(x), ry = std::round(y), dx = x - rx, dy = -(y - ry);
  bh::ScreenFit f = bh::screen_fit(sx, sy);
  const double vx[4] = {0, 0, 5, 5}, vy[4] = {0, -7, -7, 0};   // (TL, BL, BR, TR; y up)
  bool whole = true, apart = true;
  double bx0 = 0, by0 = 0;
  for (int i = 0; i < 4; i++) {
    float ox, oy;
    if (!bh::screen_fit_vertex(f, vx[i], vy[i], 0, 0, sx, sy, dx, dy, &ox, &oy)) whole = apart = false;
    double wx = rx + f.draw_sx * ox, wy = ry - f.draw_sy * oy;   // (the matrix; the packet's y is up)
    double bx = bb_x(c, wx), by = bb_y(c, wy);
    if (std::fabs(bx - std::round(bx)) > 2e-3 || std::fabs(by - std::round(by)) > 2e-3) whole = false;
    if (i == 0) bx0 = bx, by0 = by;
    if (std::fabs((bx - bx0) - vx[i] * c.k) > 2e-3 || std::fabs((by - by0) + vy[i] * c.k) > 2e-3) apart = false;
  }
  char m[160];
  snprintf(m, sizeof m, "%s: corners on whole back buffer pixels", what);
  if (std::fabs(c.k - std::round(c.k)) < 1e-9) CHECK(whole, m);
  snprintf(m, sizeof m, "%s: k back buffer pixels a texel", what);
  CHECK(apart, m);
  snprintf(m, sizeof m, "%s: the game's u / v move is half a pixel (%.3f)", what, move_px(f.draw_sx, sx, c.zoom));
  CHECK(std::fabs(move_px(f.draw_sx, sx, c.zoom) - kMove) < 1e-9, m);
  snprintf(m, sizeof m, "%s: TL at the screen point", what);
  CHECK(std::fabs(bx0 - std::round(X * c.k)) < 2e-3 && std::fabs(by0 - std::round(Y * c.k)) < 2e-3, m);
}

int main() {
  // the bug: the old route (draw at scale 1) at zoom 0.68 moved u / v by 0.735 px, past the texel the letter needs
  CHECK(std::fabs(move_px(1, 1 / 0.68, 0.68) - 0.735) < 1e-3, "old route at zoom 0.68: 0.735 px move (the garble)");
  CHECK(std::fabs(move_px(1, 1, 1) - kMove) < 1e-12, "old route at zoom 1: half a pixel (why it read fine)");

  const double zooms[] = {1.0, 0.68, 0.5, 0.4618, 0.75, 1.25, 2.0};
  const double ks[] = {1.0, 2.0, 1.5};
  const double pts[][2] = {{972, 64}, {978, 74}, {1272.4, 715.6}, {0, 0}, {13.5, 7.25}};
  for (double z : zooms)
    for (double k : ks)
      for (auto& pt : pts) {
        Cam c = {z, 1234.25, -567.75, k, 3, -2};
        char what[96];
        snprintf(what, sizeof what, "zoom %.4f k %.1f at (%.2f, %.2f)", z, k, pt[0], pt[1]);
        letter(c, pt[0], pt[1], what);
      }

  // zoom 1, k 1 (the game's default): the draw at scale 1 and the old vertex values, unchanged
  {
    bh::ScreenFit f = bh::screen_fit(1, 1);
    float ox, oy;
    CHECK(bh::screen_fit_vertex(f, 5, -7, 2, 3, 1, 1, 0.25, -0.5, &ox, &oy), "scale 1: written");
    CHECK(f.draw_sx == 1 && f.draw_sy == 1, "scale 1: the draw at 1");
    CHECK(ox == (float)((5 - 2) * 1 + 0.25) && oy == (float)((-7 + 3) * 1 - 0.5), "scale 1: the old vertex values");
  }
  // a snapped world draw (v0.67): scale round(s * zoom) / zoom lands whole pixels; the move follows it too
  for (double z : zooms) {
    double s = 2, n = std::round(s * z), ss = (n < 1 ? 1 : n) / z;
    bh::ScreenFit f = bh::screen_fit(ss, ss);
    char m[96];
    snprintf(m, sizeof m, "snap at zoom %.4f: half a pixel", z);
    CHECK(std::fabs(move_px(f.draw_sx, ss, z) - kMove) < 1e-9, m);
  }
  // a pivot and a mirrored (negative) scale keep the world offset
  {
    double sx = -1.5, sy = 2.25;
    bh::ScreenFit f = bh::screen_fit(sx, sy);
    float ox, oy;
    CHECK(f.draw_sx == 1.5 && f.draw_sy == 2.25, "negative scale: the draw takes its size (u / v move never flipped)");
    CHECK(bh::screen_fit_vertex(f, 4, -6, 1, 2, sx, sy, 0.3, -0.2, &ox, &oy), "negative scale: written");
    CHECK(std::fabs(f.draw_sx * ox - ((4 - 1) * sx + 0.3)) < 1e-5, "pivot / negative scale: x offset kept");
    CHECK(std::fabs(f.draw_sy * oy - ((-6 + 2) * sy - 0.2)) < 1e-5, "pivot / negative scale: y offset kept");
  }
  // a scale of 0, too small or not finite: the draw at 1 (no division by it), the offsets as before
  {
    const double bad[] = {0, 1e-6, -1e-5, NAN, INFINITY};
    for (double b : bad) {
      bh::ScreenFit f = bh::screen_fit(b, 1);
      CHECK(f.draw_sx == 1 && f.draw_sy == 1, "bad scale: the draw at 1");
    }
    bh::ScreenFit f = bh::screen_fit(0, 0);
    float ox, oy;
    bh::screen_fit_vertex(f, 5, -7, 0, 0, 0, 0, 0.25, 0.5, &ox, &oy);
    CHECK(ox == 0.25f && oy == 0.5f && std::isfinite(ox), "scale 0: the point only, finite");
    bh::ScreenFit g = bh::screen_fit(INFINITY, 1);
    CHECK(!bh::screen_fit_vertex(g, 5, -7, 0, 0, INFINITY, 1, 0, 0, &ox, &oy), "scale not finite: nothing written");
    CHECK(!bh::screen_fit_vertex(f, 5, -7, 0, 0, NAN, 0, 0, 0, &ox, &oy), "NaN offset: nothing written");
  }
  printf("%d passed, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
