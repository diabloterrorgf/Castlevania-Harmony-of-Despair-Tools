// Tests of the owner draw's fitted sprites (bh_screenfit.h; B-api-screen-text-zoom, 2026-12-12): a space "screen" or
// snap frame drawn at a rounded world point, its vertices moved after. Modelled on the game's sprite draw 823D2648:
// the packet's matrix puts a vertex v at point + scale * v (823D69E0, scale = sprite +0x28 / +0x2C); the frame's u / v
// move by c / (frame size * scale * zoom), i.e. c / (scale * zoom) texels; a world point x lands at back buffer pixel
// x * zoom - trunc([+736] + [+744]): the flat layers' views are made from the scroll plus the shake cut to a whole pixel
// (sub_82472740, fctiwz; B-api-screen-quads-zoom-transition, 2026-12-22: the route used to take the float scroll and
// minus the shake, so a fractional scroll put every draw off its pixel, changing each frame while a zoom moves). The letters stay whole when that move is c back buffer pixels of the size the
// frame lands at (the game's own half-pixel), which needs the draw's scale to be the landed one.
// Build: build_screenfit.cmd; run from tools\hodproxy\tests\harness.
#include <cmath>
#include <cstdint>
#include <cstring>
#include <utility>
#include <vector>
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
// the scroll the views are made with (sub_82472740: single float sums, fctiwz), as features.h behaviour_screen_cam vx / vy
static double view_x(const Cam& c) { return std::trunc((double)((float)c.sx + (float)c.shx)); }
static double view_y(const Cam& c) { return std::trunc((double)((float)c.sy + (float)c.shy)); }
// features.h's behaviour_screen_x / _y (screen pixels -> the world point on a whole back buffer pixel)
static double screen_x(const Cam& c, double x) { return (std::round(x * c.k) + view_x(c)) / c.zoom; }
static double screen_y(const Cam& c, double y) { return (std::round(y * c.k) - view_y(c)) / c.zoom; }
// the game: a world point -> back buffer pixel (the views of layers 2, 3, 5)
static double bb_x(const Cam& c, double wx) { return wx * c.zoom - view_x(c); }
static double bb_y(const Cam& c, double wy) { return wy * c.zoom + view_y(c); }

static const double kMove = 0.5;   // (the game's u / v move constant: half a back buffer pixel)
// the game's u / v move in back buffer pixels of the frame as it lands (texel size land_s * zoom)
static double move_px(double draw_s, double land_s, double zoom) { return kMove / (draw_s * zoom) * (land_s * zoom); }

// One letter of the debug panel at screen point (X, Y) with frame vertices (the 5x7 cell, y up); checks the corners
// land on whole back buffer pixels, k pixels a texel apart, and the u / v move is half a pixel
static void letter(const Cam& c, double X, double Y, const char* what) {
  double scale = 1, ws = c.k / c.zoom, sx = scale * ws, sy = scale * ws;
  double x = screen_x(c, X), y = screen_y(c, Y);
  bh::ScreenFit f = bh::screen_fit(sx, sy);
  const double vx[4] = {0, 0, 5, 5}, vy[4] = {0, -7, -7, 0};   // (TL, BL, BR, TR; y up)
  bool whole = true, apart = true;
  double bx0 = 0, by0 = 0;
  for (int i = 0; i < 4; i++) {
    double wx, wy;
    if (!bh::screen_fit_corner(vx[i], vy[i], 0, 0, x, y, sx, sy, &wx, &wy)) whole = apart = false;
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

// B-fork-list6-quads-lose-pixels: the game's own way of a corner, single precision step by step (checked against the run
// in bh_screenfit_run.inc: it names the lost boxes exactly): 82472548 scales the vertex on a depth list, 8261B130 packs it, the
// packet's matrix (823D69E0) and the views carry it, and Direct3D puts it on 1/256 pixel
#include "bh_screenfit_run.inc"
static int kW = 1920, kH = 1080;
static double grid(float v) {   // (nearest 1/256, a tie to the even step; back buffer pixels, a pixel's centre whole)
  return std::nearbyint((double)v * 256) / 256 - 0.5;
}
// the views of a flat list: an orthographic picture of the cut scroll (made up as the game's: 2 / w, 2 / h a pixel)
static RunCam flat_cam(double zoom, double fx, double fy) {
  RunCam c = {(float)zoom, (float)std::trunc(fx), (float)std::trunc(fy), {}};
  float a = 2.0f / kW, b = 2.0f / kH;
  float q[9] = {c.zoom * a, 0, 0, 0, c.zoom * b, 0, -c.fx * a, c.fy * b, 1};
  memcpy(c.vp, q, sizeof q);
  return c;
}
// the views of a depth list for any size: as the game's by their form (the run's rows: zoom * h / w, zoom, the eye at 2)
static RunCam depth_cam(double zoom, double fx, double fy) {
  RunCam c = {(float)zoom, (float)fx, (float)fy, {}};
  float f = 1.0f / ((float)kH * 0.5f);
  float q[9] = {c.zoom * 2 * kH / kW, 0, 0, 0, c.zoom * 2, 0, -(c.fx * f) * 2 * kH / kW, c.fy * f * 2, 2};
  memcpy(c.vp, q, sizeof q);
  return c;
}
struct Packet {
  float sx, sy, tx, ty;   // (the matrix: scale and translation, +48 / +52)
};
static Packet packet_at(const RunCam& c, uint32_t list, double rx, double ry, float sx, float sy) {   // (823D69E0)
  float inv = 1.0f / c.zoom, w = (float)kW * inv, h = (float)kH * inv;
  float x = (float)-((double)w * 0.5 - (double)(float)rx), y = (float)((double)h * 0.5 - (double)(float)ry);
  float f = bh::depth_list(list) ? 1.0f / ((float)kH * 0.5f) : 1.0f;
  return {sx, sy, x * f, y * f};
}
static void corner(const RunCam& c, uint32_t list, const Packet& p, float vx, float vy, double* bx, double* by) {
  float f = bh::depth_list(list) ? 1.0f / ((float)kH * 0.5f) : 1.0f;
  float x = bh::pack16(vx * f), y = bh::pack16(vy * f), o[3];
  for (int k = 0; k < 3; k++) {
    float a = p.sx * c.vp[k], b = p.sy * c.vp[3 + k], t0 = p.tx * c.vp[k], t1 = p.ty * c.vp[3 + k];
    float t = t0 + t1;
    t = t + c.vp[6 + k];
    float s0 = x * a, s1 = y * b, s = s0 + s1;
    o[k] = s + t;
  }
  float hx = 1.0f / kW * o[2], hy = -1.0f / kH * o[2], px = (o[0] + hx) / o[2], py = (o[1] + hy) / o[2];
  float mx = px * (kW / 2.0f), my = py * (-kH / 2.0f);
  *bx = grid(mx + kW / 2.0f), *by = grid(my + kH / 2.0f);
}
struct Edges {
  double x0, y0, x1, y1;
  bool near_ok(int X, int Y) const { return std::ceil(x0) == X && std::ceil(y0) == Y; }   // (the first pixel drawn)
  bool far_ok(int X, int Y) const { return std::ceil(x1) == X && std::ceil(y1) == Y; }     // (the first one not drawn)
};
static float world(double px, float scroll, float zoom) { return (float)((px + scroll) / zoom); }
static float w32(double v) { return (float)v; }
// features.h's `place`: the packet p of a draw at rx, ry with the scale s, its corners' world points put by fit_axis;
// i0 / i1: the corners seen (upper left, lower right). left: fit_left (0: a screen draw's). old: as before both fixes, offsets from the draw's point
static Edges placed(const RunCam& c, uint32_t list, const double wx[4], const double wy[4], double rx, double ry, double s, bool old,
                    int i0, int i1, double left = 0) {
  Packet p = packet_at(c, list, rx, ry, w32(s), w32(s));
  float unit = old ? 0 : bh::fit_matrix_unit(list, kH);
  if (!left) left = bh::fit_left(1, true, c.zoom);
  bh::FitAxis ax = bh::fit_axis(wx, 4, rx, s, unit, left), ay = bh::fit_axis(wy, 4, ry, s, unit, left);
  if (ax.fitted) p.sx = w32(ax.scale), p.tx = w32(p.tx + ax.moved(rx));
  if (ay.fitted) p.sy = w32(ay.scale), p.ty = w32(p.ty - ay.moved(ry));
  Edges e;
  corner(c, list, p, ax.vertex(wx[i0]), -ay.vertex(wy[i0]), &e.x0, &e.y0);
  corner(c, list, p, ax.vertex(wx[i1]), -ay.vertex(wy[i1]), &e.x1, &e.y1);
  return e;
}
// features.h's quads of space "screen", back buffer pixels X0, Y0 .. X1, Y1; far_first: the mod's first corner is the
// lower right one (a mirrored quad)
static Edges quad(const RunCam& c, uint32_t list, int X0, int Y0, int X1, int Y1, bool far_first, bool old) {
  double x0 = world(X0, c.fx, c.zoom), y0 = world(Y0, c.fy, c.zoom), x1 = world(X1, c.fx, c.zoom), y1 = world(Y1, c.fy, c.zoom);
  const double wx[4] = {x0, x0, x1, x1}, wy[4] = {y0, y1, y1, y0};
  return placed(c, list, wx, wy, std::round(far_first ? x1 : x0), std::round(far_first ? y1 : y0), 1, old, 0, 2);
}
// features.h's fitted frame: texels lo .. lo + nw / nh from the draw point X, Y (back buffer pixels), k pixels a texel;
// pivot: the same place by a pivot; mirror: a negative scale (lo + n .. lo to the left / up)
static Edges fitted(const RunCam& c, uint32_t list, int X, int Y, double k, int lo, int nw, int nh, bool old, int pivot = 0,
                    bool mirror = false) {
  float x = world(X, c.fx, c.zoom), y = world(Y, c.fy, c.zoom), s = (float)((mirror ? -k : k) / (double)c.zoom);
  bh::ScreenFit f = bh::screen_fit(s, s);
  float l = (float)(lo + pivot), v[4][2] = {{l, -l}, {l, -l - nh}, {l + nw, -l - nh}, {l + nw, -l}};
  double wx[4], wy[4];
  for (int i = 0; i < 4; i++) bh::screen_fit_corner(v[i][0], v[i][1], pivot, pivot, x, y, s, s, &wx[i], &wy[i]);
  return placed(c, list, wx, wy, std::round((double)x), std::round((double)y), f.draw_sx, old, mirror ? 2 : 0, mirror ? 0 : 2);
}
// how far an edge is from where fit_axis promises it: kFitLeft up and left of its pixel
static double off_by(const Edges& e, double x0, double y0, double x1, double y1) {
  double d[4] = {e.x0 - x0, e.y0 - y0, e.x1 - x1, e.y1 - y1}, m = 0;
  for (double v : d) m = std::fmax(m, std::fabs(v + bh::kFitLeft));
  return m;
}
static void lost_pixels() {
  // the run: every white box of every picture
  int lost[2] = {}, far_bad[2] = {}, same = 0, pics = 0;
  double moved = 0;
  for (const RunPic& q : kRunPics) {
    int here = 0;
    for (int k = 0; k < 88; k++) {
      if (!((k < 44 ? q.row0 >> k : q.row1 >> (k - 44)) & 1)) continue;
      int X = 630 + 15 * (k % 44), Y = 840 + 15 * (k / 44);
      Edges a = quad(kRunCams[q.cam], 6, X, Y, X + 15, Y + 15, false, true), b = quad(kRunCams[q.cam], 6, X, Y, X + 15, Y + 15, false, false);
      here += !a.near_ok(X, Y), lost[1] += !b.near_ok(X, Y);
      far_bad[0] += !a.far_ok(X + 15, Y + 15), far_bad[1] += !b.far_ok(X + 15, Y + 15);
      moved = std::fmax(moved, std::fmax(std::fmax(std::fabs(a.x0 - b.x0), std::fabs(a.y0 - b.y0)), std::fmax(std::fabs(a.x1 - b.x1), std::fabs(a.y1 - b.y1))));
    }
    lost[0] += here, pics++, same += here == q.lost;
  }
  printf("(the run: %d boxes lost before, as seen in %d of %d pictures; %d now; an edge moved by %.3f px at most)\n", lost[0], same, pics, lost[1], moved);
  CHECK(lost[0] == 142 && same == pics && far_bad[0] == 0, "lost pixels: the old way loses the run's 142 boxes, picture by picture");
  CHECK(lost[1] == 0 && far_bad[1] == 0, "lost pixels: none of them is lost now");
  CHECK(moved < 0.15, "lost pixels: no edge moves by a visible part of a pixel");
  // both kinds of list, quads both ways round and fitted frames with their origin at a corner, inside and outside
  for (uint32_t list : {3u, 6u}) {
    int qn = 0, qo[2] = {}, qm[2] = {}, fn = 0, fo = 0, bad = 0;
    double off = 0;
    for (const RunCam& rc : kRunCams) {
      RunCam c = list == 6 ? rc : flat_cam(rc.zoom, rc.fx, rc.fy);
      const int qs[][4] = {{1380, 390, 1440, 450}, {100, 60, 1000, 900}, {7, 1, 13, 9}, {630, 840, 645, 855}};
      for (auto& r : qs)
        for (bool m : {false, true}) {
          Edges a = quad(c, list, r[0], r[1], r[2], r[3], m, true), b = quad(c, list, r[0], r[1], r[2], r[3], m, false);
          qn++, (m ? qm : qo)[0] += !(a.near_ok(r[0], r[1]) && a.far_ok(r[2], r[3]));
          bad += !(b.near_ok(r[0], r[1]) && b.far_ok(r[2], r[3]));
          off = std::fmax(off, off_by(b, r[0], r[1], r[2], r[3]));
        }
      for (int k : {1, 2, 8, 30, 60})
        for (auto [lo, n] : {std::pair{0, 8}, {-4, 8}, {-8, 8}, {3, 8}, {-10, 20}})
          for (int X : {700, 1013}) {
            int Y = X / 2 + 190, x0 = X + lo * k, y0 = Y + lo * k, x1 = x0 + n * k, y1 = y0 + n * k;
            if (n * k > 900 || y0 < 0 || x1 > kW || y1 > kH) continue;   // (off the picture: no pixel to lose)
            Edges a = fitted(c, list, X, Y, k, lo, n, n, true, lo), b = fitted(c, list, X, Y, k, lo, n, n, false, lo);
            fn++, fo += !(a.near_ok(x0, y0) && a.far_ok(x1, y1)), bad += !(b.near_ok(x0, y0) && b.far_ok(x1, y1));
            off = std::fmax(off, off_by(b, x0, y0, x1, y1));
            Edges t = fitted(c, list, X + (2 * lo + n) * k, Y + (2 * lo + n) * k, k, lo, n, n, false, lo, true);   // (mirrored onto the same place)
            bad += !(t.near_ok(x0, y0) && t.far_ok(x1, y1)), off = std::fmax(off, off_by(t, x0, y0, x1, y1));
          }
    }
    printf("(list %u: %d quads: wrong before %d, mirrored %d; %d frames: wrong before %d; wrong now %d, an edge %.4f px off at most)\n", list, qn, qo[0], qm[0], fn, fo, bad, off);
    CHECK(qm[0] > 0 && fo > 0 && (list == 6 ? qo[0] > 0 : qo[0] == 0), "lost pixels: the old way loses pixels");
    CHECK(bad == 0, "lost pixels: quads and frames land on their pixels");
    CHECK(off < 1.0 / 128, "lost pixels: every edge within 1/128 pixel of its place");
  }
  // draws over the whole picture (B-fork-wide-quads-far-edge) at every picture shape and size, near the level's corner
  // and far into a level: none lacks an edge
  for (auto [W, H] : {std::pair{1920, 1080}, {1280, 720}, {3840, 2160}, {7680, 4320}, {2560, 1080}, {3440, 1440}, {5120, 1440},
                      {3840, 1080}, {1920, 1200}, {2560, 1600}, {1280, 800}, {1440, 1080}, {720, 1280}, {2400, 1080}, {1366, 768}})
    for (uint32_t list : {3u, 4u, 6u}) {
      kW = W, kH = H;
      int n = 0, was = 0, is = 0;
      double off = 0;
      for (double z : {1.0, 0.7, 1.31, 1.5, 2.0, 3.0})
        for (int i = 0; i < 90; i++) {
          double far_ = i < 60 ? 1 : 16;   // (the last ones up to 63,900 world pixels, 4,000 tiles, into the level)
          double fx = (700 + 37 * i) * far_ + (i % 3 == 0 ? 0 : i * 0.0171), fy = (400 + 23 * i) * far_ + (i % 3 == 0 ? 0 : i * 0.0133);
          RunCam c = bh::depth_list(list) ? depth_cam(z, fx, fy) : flat_cam(z, fx, fy);
          auto see = [&](const Edges& a, const Edges& b, int x0, int y0, int x1, int y1) {
            n++, was += !(a.near_ok(x0, y0) && a.far_ok(x1, y1)), is += !(b.near_ok(x0, y0) && b.far_ok(x1, y1));
            off = std::fmax(off, off_by(b, x0, y0, x1, y1));
          };
          for (bool m : {false, true}) see(quad(c, list, 0, 0, W, H, m, true), quad(c, list, 0, 0, W, H, m, false), 0, 0, W, H);
          bh::ScreenArea ar = bh::screen_area(W, H);   // (a 1280x720 picture over the screen area)
          int X = (int)std::lround(ar.ox), Y = (int)std::lround(ar.oy), w1 = (int)std::lround(1280 * ar.k), h1 = (int)std::lround(720 * ar.k);
          if (std::fabs(1280 * ar.k - w1) < 1e-9 && std::fabs(720 * ar.k - h1) < 1e-9)
            see(fitted(c, list, X, Y, ar.k, 0, 1280, 720, true), fitted(c, list, X, Y, ar.k, 0, 1280, 720, false), X, Y, X + w1, Y + h1);
          if (W % 32 == 0) see(fitted(c, list, 0, 0, W / 32, 0, 32, 8, true), fitted(c, list, 0, 0, W / 32, 0, 32, 8, false), 0, 0, W, W / 4);
        }
      printf("(%dx%d list %u: %d whole-screen draws: wrong before %d, now %d; an edge %.4f px off at most)\n", W, H, list, n, was, is, off);
      CHECK(was > 0 && is == 0, "lost pixels: no whole-screen draw lacks an edge");
    }
  kW = 1920, kH = 1080;
  {   // (a mirrored quad from far off the left side: the edge that shows stays exact)
    RunCam c = flat_cam(1, 720, 420);
    Edges e = quad(c, 3, -4401, 10, 700, 60, true, false);
    CHECK(std::ceil(e.x1) == 700, "lost pixels: an edge far off the picture never costs the one that shows");
  }
  // (B-fork-screen-draws-border-rounding) the texel each back buffer pixel shows while the camera pans: the same in every
  // frame. The card's u at pixel j: the game's half pixel move, then linear between the edges (single precision: noise)
  for (uint32_t list : {3u, 6u}) {
    int was[2] = {}, is = 0, n = 0, deep = 0, deep_n = 0;
    for (double k : {1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5, 3.0, 4.5, 4 / 3.0, 5 / 3.0, 1.0625 * 2})
      for (int N : {16, 64, 128, 256, 512})
        for (int lo : {0, -N / 2}) {
          int W = (int)std::floor(N * k);
          if (W > 1000) continue;
          std::vector<int> first[2];
          for (int i = 0; i < 80; i++) {   // (the second half far into a level)
            bool far_ = i >= 40;
            double z = i % 40 < 20 ? 3 : 1.7, fx = (1500 + 7.13 * (i % 40)) * (far_ ? 16 : 1), fy = 900 + 3.37 * (i % 40);
            RunCam c = bh::depth_list(list) ? depth_cam(z, fx, fy) : flat_cam(z, fx, fy);
            for (bool old : {true, false}) {
              Edges e = fitted(c, list, 900, 500, k, lo, N, 8, old);
              double x0 = 900 + lo * k;
              std::vector<int> t;
              for (int j = (int)std::ceil(x0); j < (int)std::ceil(x0 + N * k); j++) {
                double u0 = bh::pack16((float)(0.5 / k / N)), u1 = bh::pack16((float)(1 + 0.5 / k / N));   // (u is packed too)
                double u = (u0 + (j - e.x0) / (e.x1 - e.x0) * (u1 - u0)) * N;
                t.push_back((int)std::floor(u));
              }
              std::vector<int>& f = first[old];
              if (f.empty()) f = t;
              for (size_t j = 0; j < t.size(); j++)
                if (!old) (far_ ? deep : is) += t[j] != f[j];
                else if (!far_) was[lo != 0] += t[j] != f[j];
              if (!old) (far_ ? deep_n : n) += (int)t.size();
            }
          }
        }
    printf("(list %u: %d columns of panned pictures: changed before %d (origin in the middle %d), now %d; far into a level now %d of %d)\n",
           list, n, was[0], was[1], is, deep, deep_n);
    CHECK(was[0] > 0 && is == 0, "shimmer: no column of a panned picture changes");
    CHECK(deep * 1000.0 < deep_n, "shimmer: far into a level fewer than 1 column in 1,000 (u and v are packed: kFitLeft's limit)");
  }
  // world quads on whole world pixels at whole zooms: their edges lie exactly on pixels' centres; they and their neighbour
  // (which shares the edge) keep to it
  for (uint32_t list : {3u, 4u, 6u}) {
    int n = 0, was = 0, is = 0;
    for (double z : {1.0, 2.0, 3.0})
      for (int i = 0; i < 200; i++) {
        double fx = 700 + 41 * i, fy = 400 + 29 * i;
        RunCam c = bh::depth_list(list) ? depth_cam(z, fx, fy) : flat_cam(z, fx, fy);
        double x0 = std::ceil(fx / z) + 40 + i % 7, y0 = std::ceil(fy / z) + 30 + i % 5, w = 16 + i % 90, h = 8 + i % 50;
        for (int part : {0, 1}) {
          double a = x0 + part * w, wx[4] = {a, a, a + w, a + w}, wy[4] = {y0, y0 + h, y0 + h, y0};
          for (bool old : {true, false}) {
            Edges e = placed(c, list, wx, wy, std::round(a), std::round(y0), 1, old, 0, 2, bh::fit_left(1, false, z));
            bool ok = e.near_ok((int)(a * z - fx), (int)(y0 * z - fy)) && e.far_ok((int)((a + w) * z - fx), (int)((y0 + h) * z - fy));
            n += !old, (old ? was : is) += !ok;
          }
        }
      }
    printf("(list %u: %d world quads on whole pixels: wrong before %d, now %d)\n", list, n, was, is);
    CHECK(is == 0, "world quads: every edge on its pixel, no gap to the neighbour");
  }
  // two world quads that share an edge, from two calls with a screen draw between them (the pass has read the camera by
  // the second): no column of background between them, none drawn twice because of it (B-fork-world-quads-lean-after-screen-draw)
  for (uint32_t list : {3u, 4u, 6u}) {
    int n = 0, was = 0, is = 0, plain = 0;
    for (int i = 0; i < 400; i++) {
      double z = 0.5 + 0.00731 * i, fx = 700 + 41 * i, fy = 400 + 29 * i;
      RunCam c = bh::depth_list(list) ? depth_cam(z, fx, fy) : flat_cam(z, fx, fy);
      for (int part = 0; part < 20; part++) {
        double a = std::ceil(fx / z) + 40 + 13 * part, y0 = std::ceil(fy / z) + 30, w = 16 + i % 90;
        double ay[4] = {y0, y0 + 20, y0 + 20, y0}, ax[4] = {a, a, a + w, a + w}, bx[4] = {a + w, a + w, a + 2 * w, a + 2 * w};
        Edges l = placed(c, list, ax, ay, std::round(a), std::round(y0), 1, false, 0, 2, bh::fit_left(1, false, 1));
        // (before: the second leant by the zoom; plain: no draw between them)
        auto apart = [&](double left) {
          return std::ceil(l.x1) != std::ceil(placed(c, list, bx, ay, std::round(a + w), std::round(y0), 1, false, 0, 2, left).x0);
        };
        n++, was += apart(bh::kFitLeft / z), is += apart(bh::fit_left(1, false, z)), plain += apart(bh::fit_left(1, false, 1));
      }
    }
    printf("(list %u: %d pairs of world quads with a screen draw between: a gap or overlap before %d, now %d, without the draw %d)\n", list, n, was, is, plain);
    // (a few are left with and without it: the shared edge falls on the border of two steps of Direct3D's 1/256 pixel)
    CHECK(was * 100 > n && is == plain && is * 1000 < n, "world quads: two that share an edge keep sharing it after a screen draw");
  }
  CHECK(bh::fit_left(1, false, 4) == bh::kFitLeft && bh::fit_left(1, true, 4) == bh::kFitLeft / 4 && bh::fit_left(0, false, 4) == bh::kFitLeft / 4,
        "fit_left: a world quad's is the same at every zoom, a screen or snapped draw's one of the screen");
  {   // (a slanted quad: its corners in between are cut by less than a pack's step)
    double w[4] = {100, 400.3, 900, 611.7}, worst = 0;
    bh::FitAxis a = bh::fit_axis(w, 4, 100, 1, 1.0f / 540, 0);
    for (double v : w) worst = std::fmax(worst, std::fabs(a.at + a.scale * bh::pack16(a.vertex(v) * a.unit) / a.unit - v));
    CHECK(a.fitted && worst <= 800 / 2048.0, "fit_axis: a slanted quad's corners");
  }
  // the pieces
  double at[4] = {70.98, 10.98, 10.98, 70.98}, bad[4] = {NAN, 1, 2, 3}, far_[4] = {INFINITY, 1, 2, 3}, flat[4] = {5, 5, 5, 5};
  bh::FitAxis a = bh::fit_axis(at, 4, 71, 1, 1.0f / 540, 0.25);
  CHECK(a.fitted && a.at == 10.73 && a.vertex(10.98) == 0 && bh::pack16(a.vertex(70.98) * a.unit) == 1, "fit_axis: 0 and 1");
  CHECK(std::fabs(a.scale - 60.0 / 540) < 1e-6 && std::fabs(a.moved(71) + 60.27 / 540) < 1e-6, "fit_axis: the matrix");
  for (bh::FitAxis o : {bh::fit_axis(at, 4, 71, 2, 0, 0.25), bh::fit_axis(bad, 4, 71, 2, 1, 0.25), bh::fit_axis(far_, 4, 71, 2, 1, 0.25), bh::fit_axis(flat, 4, 71, 2, 1, 0.25)})
    CHECK(!o.fitted && o.vertex(75) == 2 && o.moved(71) == 0, "fit_axis: another list, not finite, no size: as the game has it");
  CHECK(bh::fit_matrix_unit(3, 1080) == 1 && bh::fit_matrix_unit(4, 1080) == 1.0f / 540 && bh::fit_matrix_unit(6, 1080) == 1.0f / 540 && bh::fit_matrix_unit(7, 1080) == 0 && bh::fit_matrix_unit(6, 0) == 0, "fit_matrix_unit");
}

static double& mu_dummy() {
  static double d;
  return d;
}

int main() {
  // the bug: the old route (draw at scale 1) at zoom 0.68 moved u / v by 0.735 px, past the texel the letter needs
  CHECK(std::fabs(move_px(1, 1 / 0.68, 0.68) - 0.735) < 1e-3, "old route at zoom 0.68: 0.735 px move (the garble)");
  CHECK(std::fabs(move_px(1, 1, 1) - kMove) < 1e-12, "old route at zoom 1: half a pixel (why it read fine)");

  // B-api-screen-quads-zoom-transition: the old route's point, (px + scroll - shake) / zoom, lands off the pixel the
  // views put px at by the scroll's fraction (and twice the shake on x); the drawn scroll puts it on px exactly
  {
    Cam c = {0.8237, 1234.37, -567.81, 1, 3, -2};
    double px = 640, py = 360, old_x = (px + c.sx - c.shx) / c.zoom, old_y = (py - c.sy - c.shy) / c.zoom;
    CHECK(std::fabs(bb_x(c, old_x) - px) > 0.3 && std::fabs(bb_y(c, old_y) - py) > 0.3, "old route: off the pixel (the bug)");
    CHECK(std::fabs(bb_x(c, screen_x(c, px)) - px) < 1e-9 && std::fabs(bb_y(c, screen_y(c, py)) - py) < 1e-9,
          "route: on the pixel with the views' scroll");
    CHECK(view_x(c) == 1237 && view_y(c) == -569, "views' scroll: scroll plus shake cut toward zero");
    Cam n = {1, -10.6, 10.6, 1, 0, 0};
    CHECK(view_x(n) == -10 && view_y(n) == 10, "views' scroll: cut toward zero, not down (fctiwz)");
  }

  const double zooms[] = {1.0, 0.68, 0.5, 0.4618, 0.75, 1.25, 2.0};
  const double ks[] = {1.0, 2.0, 1.5};
  const double pts[][2] = {{972, 64}, {978, 74}, {1272.4, 715.6}, {0, 0}, {13.5, 7.25}};
  // (scrolls with a fraction, as during a zoom change, and with and without a shake)
  const double cams[][4] = {{1234.25, -567.75, 3, -2}, {1234.37, -567.81, 0, 0}, {-50.9, 12.49, -1.5, 2.25}, {800, -400, 0, 0}};
  for (double z : zooms)
    for (double k : ks)
      for (auto& pt : pts)
        for (auto& cs : cams) {
          Cam c = {z, cs[0], cs[1], k, cs[2], cs[3]};
          char what[128];
          snprintf(what, sizeof what, "zoom %.4f k %.1f scroll (%.2f, %.2f) at (%.2f, %.2f)", z, k, cs[0], cs[1], pt[0], pt[1]);
          letter(c, pt[0], pt[1], what);
        }

  // zoom 1, k 1 (the game's default): the draw at scale 1 and the old vertex values, unchanged
  {
    bh::ScreenFit f = bh::screen_fit(1, 1);
    double wx, wy;
    CHECK(bh::screen_fit_corner(5, -7, 2, 3, 10.25, 20.5, 1, 1, &wx, &wy), "scale 1: a corner");
    CHECK(f.draw_sx == 1 && f.draw_sy == 1, "scale 1: the draw at 1");
    CHECK(wx == 10.25 + 3 && wy == 20.5 + 4, "scale 1: the corner's world point");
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
    double wx, wy;
    CHECK(f.draw_sx == 1.5 && f.draw_sy == 2.25, "negative scale: the draw takes its size (u / v move never flipped)");
    CHECK(bh::screen_fit_corner(4, -6, 1, 2, 0.3, 0.2, sx, sy, &wx, &wy), "negative scale: a corner");
    CHECK(std::fabs(wx - ((4 - 1) * sx + 0.3)) < 1e-9 && std::fabs(wy - (0.2 - (-6 + 2) * sy)) < 1e-9, "pivot / negative scale: the corner's world point");
  }
  // a scale of 0, too small or not finite: the draw at 1 (no division by it), the offsets as before
  {
    const double bad[] = {0, 1e-6, -1e-5, NAN, INFINITY};
    for (double b : bad) {
      bh::ScreenFit f = bh::screen_fit(b, 1);
      CHECK(f.draw_sx == 1 && f.draw_sy == 1, "bad scale: the draw at 1");
    }
    double wx, wy;
    CHECK(bh::screen_fit_corner(5, -7, 0, 0, 0.25, 0.5, 0, 0, &wx, &wy) && wx == 0.25 && wy == 0.5, "scale 0: the point only, finite");
    CHECK(!bh::screen_fit_corner(5, -7, 0, 0, 0, 0, INFINITY, 1, &wx, &wy), "scale not finite: refused");
    CHECK(!bh::screen_fit_corner(5, -7, 0, 0, 0, 0, NAN, 0, &wx, &wy), "NaN: refused");
  }
  // the quads' route (B-api-screen-quads-uv-zoom): the frame at scale 1, the packet spans [m, 1 + m] with the game's
  // m = c / (frame * zoom) in float (823D2648; c = 0.5 at 0x82103838, read from the image 2026-12-13); the quad of edge
  // E world pixels must get the move a sprite landing at E gets: c / (E * zoom). Point sampling, the back buffer pixel
  // j's sample at u = move + j / L (L = E * zoom back buffer pixels; centres at whole offsets, as the half-pixel move
  // implies), must hit texel floor(j * frame / L) in every column at a whole magnification
  {
    const double frames[] = {1, 5, 7, 16, 32, 64};
    const double qz[] = {1.0, 0.68, 0.5, 0.4618, 0.75, 1.25, 2.0};
    const int mags[] = {1, 2, 3, 4};
    int old_bad = 0, new_bad = 0, cases = 0;
    for (double w : frames)
      for (double z : qz)
        for (int n : mags) {
          float gm = (float)kMove / (float)(w * 1 * z);   // (the game's float arithmetic)
          float pu0 = 0 + gm, pu1 = 1 + gm;
          double mu = -1, mv = -1;
          char m[128];
          snprintf(m, sizeof m, "quads w %.0f zoom %.4f x%d: the packet's span is the game's move", w, z, n);
          CHECK(bh::quad_uv_game_move(pu0, pu1, pu0, pu1, &mu, &mv) && std::fabs(mu - gm) < 1e-7, m);
          double L = w * n, E = L / z;   // (landed: n back buffer pixels a texel)
          double mq = bh::quad_uv_move(mu, w, E, 1);
          snprintf(m, sizeof m, "quads w %.0f zoom %.4f x%d: the move a sprite landing there gets", w, z, n);
          CHECK(std::fabs(mq - kMove / (E * z)) < 1e-6 / w, m);
          bool okn = true, oko = true;
          for (int j = 0; j < (int)L; j++) {
            int want = (int)std::floor((j + 0.0) / n);
            if ((int)std::floor((mq + j / L) * w + 1e-9) != want) okn = false;
            if ((int)std::floor(((double)pu0 + j / L) * w + 1e-9) != want) oko = false;
          }
          snprintf(m, sizeof m, "quads w %.0f zoom %.4f x%d: every column samples its own texel", w, z, n);
          CHECK(okn, m);
          cases++, old_bad += !oko, new_bad += !okn;
        }
    char m[128];
    snprintf(m, sizeof m, "quads: the old route (packet u / v as is) loses texels in %d of %d cases", old_bad, cases);
    CHECK(old_bad > 0 && new_bad == 0, m);
    printf("(quads: old route wrong in %d of %d cases)\n", old_bad, cases);
    // a part of the frame (u 0.25..0.75 over the top edge) gets the move scaled by that span
    CHECK(std::fabs(bh::quad_uv_move(0.1, 10, 40, 0.5) - 0.1 * 10 / 40 * 0.5) < 1e-12, "quads: a sub-span scales the move");
    CHECK(bh::quad_uv_move(0.1, 10, 40, -0.5) > 0, "quads: a mirrored span still moves forward (the game's + for flips)");
    // frames from the rectangle tables (the game does not move them by the zoom): span not 1, the packet kept
    CHECK(!bh::quad_uv_game_move(0.125, 0.375, 0.5, 0.75, &mu_dummy(), &mu_dummy()), "quads: a rectangle-table frame is kept");
    double a, c;
    CHECK(!bh::quad_uv_game_move(-0.1, 0.9, 0, 1, &a, &c), "quads: a negative start is not the game's move");
    CHECK(bh::quad_uv_game_move(0, 1, 0, 1, &a, &c) && a == 0 && c == 0, "quads: a full-texture rectangle (no move) stays");
    CHECK(bh::quad_uv_move(0.1, 10, 0, 1) == 0 && bh::quad_uv_move(0.1, 0, 10, 1) == 0, "quads: a degenerate edge or frame: no move");
  }
  // space "screen" on other picture shapes (B-fork-script-screen-draw-ultrawide): all of 1280x720 on the picture, square
  // pixels, in the middle; at 16:9 the whole picture, as before
  for (auto [w, h] : {std::pair{1280, 720}, {1920, 1080}, {3840, 2160}}) {
    bh::ScreenArea a = bh::screen_area(w, h);
    CHECK(a.k == w / 1280.0 && a.ox == 0 && a.oy == 0, "screen area: 16:9 is the whole picture");
  }
  for (auto [w, h] : {std::pair{2560, 1080}, {3840, 1080}, {1920, 1200}, {1440, 1080}, {720, 1280}}) {
    bh::ScreenArea a = bh::screen_area(w, h);
    char m[96];
    snprintf(m, sizeof m, "screen area %dx%d: 1280x720 whole, in the middle, as large as it fits", w, h);
    CHECK(a.ox >= -1e-9 && a.oy >= -1e-9 && std::fabs(2 * a.ox + 1280 * a.k - w) < 1e-9 && std::fabs(2 * a.oy + 720 * a.k - h) < 1e-9 &&
              (a.ox < 1e-9 || a.oy < 1e-9), m);
  }
  {
    bh::ScreenArea a = bh::screen_area(2560, 1080);
    CHECK(a.k == 1.5 && a.ox == 320 && a.oy == 0, "screen area 64:27: the game's HUD part (1920x1080 from x 320)");
    CHECK(bh::screen_area(0, 720).k == 0 && bh::screen_area(1280, -1).k == 0, "screen area: no picture, no area");
  }
  lost_pixels();
  printf("%d passed, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
