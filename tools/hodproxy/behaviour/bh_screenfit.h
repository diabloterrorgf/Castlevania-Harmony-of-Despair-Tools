// The owner draw's fitted sprite (space "screen" v0.66, snap v0.67; fix 2026-12-12, B-api-screen-text-zoom): a frame
// drawn at a rounded world point whose 4 corners are then moved so it lands at an exact point and size.
//
// The game's sprite draw 823D2648 builds the packet's matrix from the sprite's position and scale (+0x28 / +0x2C,
// 823D69E0) and writes the 4 vertices unscaled (frame pixels from the draw point, y up). For a frame without the
// resource's rectangle tables it also moves the frame's u / v by c / (frame size * scale * camera zoom +664): half a
// back buffer pixel for the size it expects the frame to land at. The route drew at scale 1 and scaled the vertices
// itself, so the game expected scale 1 * zoom while the frame landed at k back buffer pixels a texel: at zoom 0.68 the
// move was about 0.74 texel instead of 0.5 and the point-sampled 5x7 letters lost a row and a column (game run
// 2026-12-12, dp1_lua_a / b: the debug panel's text garbled while the view was zoomed out, clean at zoom 1).
// So the draw now asks for the scale the frame lands at (draw_sx / draw_sy below); the corners are put after (fit_axis).
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>

namespace bh {

// Space "screen" (1280x720 of hod.draw and hod.debug) on a picture of w x h: k picture pixels a screen pixel, both
// ways, and where the area starts. It is the largest 16:9 part, in the middle, as the game's own menus and HUD lie on
// other picture shapes (the fork's widescreen_math.h HudFrame); at 16:9 the whole picture, start 0, 0. Before
// (B-fork-script-screen-draw-ultrawide) k was w / 1280 from the top left: at 64:27 the part below y 540 was off it.
struct ScreenArea {
  double k, ox, oy;
};
static inline ScreenArea screen_area(double w, double h) {
  if (!(w > 0 && h > 0)) return {0, 0, 0};
  double k = w * 9 > h * 16 ? h / 720.0 : w / 1280.0;
  return {k, (w - 1280 * k) / 2, (h - 720 * k) / 2};
}

struct ScreenFit {
  double draw_sx, draw_sy;   // the scale the game's draw is given (its matrix scale; its u / v move follows it)
};
// sx / sy: world units a frame pixel (the scale the frame lands at); the draw takes its size (a negative scale mirrors
// through the vertices' sign, never through the game's u / v move); a scale too small or not finite: the draw at 1
static inline ScreenFit screen_fit(double sx, double sy) {
  ScreenFit f = {std::fabs(sx), std::fabs(sy)};
  if (!std::isfinite(sx) || !std::isfinite(sy) || std::fabs(sx) < 1e-4 || std::fabs(sy) < 1e-4) f.draw_sx = f.draw_sy = 1;
  return f;
}
// One corner (vx, vy: the packet's, frame pixels from the draw point, y up) -> its world point (y down), the frame's
// origin at x, y and the pivot taken off; false: not finite
static inline bool screen_fit_corner(double vx, double vy, double pivot_x, double pivot_y, double x, double y, double sx,
                                     double sy, double* wx, double* wy) {
  *wx = x + (vx - pivot_x) * sx, *wy = y - (vy + pivot_y) * sy;
  return std::isfinite(*wx) && std::isfinite(*wy);
}

// How a draw's corners reach the card (B-fork-list6-quads-lose-pixels, B-fork-wide-quads-far-edge,
// B-fork-screen-draws-border-rounding; 2026-12-24): the game packs each vertex as a 16-bit float (8261B130), on lists 1,
// 4 and 6 times 2 / back buffer height first (82472548). The pack cuts toward 0 (11 bits stay) and makes 0 of anything
// below 2^-14, so an offset in world pixels lands up to a pixel off, more on a draw wider than 1,024 pixels, and a draw
// loses its first or last column or row. The packet's matrix keeps 32-bit floats. So the draw's size goes into the
// matrix: per axis its first edge is vertex 0 and its last one packs to exactly 1, and both land where they should.
static inline bool depth_list(uint32_t list) { return list == 1 || list == 4 || list == 6; }
// One world pixel in the packet matrix's translation (+48 x, +52 y, y up; 823D69E0) and in the packed offsets of a draw
// on that render list, h the back buffer's height. 0: a list drawn another way (7 up)
static inline float fit_matrix_unit(uint32_t list, int32_t h) {
  if (list > 6 || h <= 0) return 0;
  return depth_list(list) ? 1.0f / ((float)h * 0.5f) : 1.0f;
}
static inline float pack16(float v) {   // (the SDK's PackHalf, rex/ppc/vmx.h, and back)
  uint32_t u;
  memcpy(&u, &v, 4);
  uint32_t m = u & 0x7FFFFFFFu;
  m = m < 0x38800000u ? 0 : m > 0x477FE000u ? 0x47FFE000u : m & ~0x1FFFu;
  u = (u & 0x80000000u) | m;
  memcpy(&v, &u, 4);
  return v;
}
// How far up and left of its place a draw is put, back buffer pixels (a world quad: world pixels). It covers the
// same pixels (an edge on a pixel's centre covers it), but neither an edge nor a texel's border lies on a centre any
// more, where the last bit of a float decided and changed while the camera moved. Texel borders lie at multiples of
// 1 / (2 q) pixel from the centres for a size of p / q pixels a texel: 1/32 is the middle between two for q = 8.
// Limit: the game packs u and v to 11 bits too, so the far corner's 1 + move is cut by up to 1/1024 of the texture and some
// borders do come near a centre. In the model nothing changes 1,000 world pixels into a level; at 8,000 to 17,000, 1 column in 2,000
static const double kFitLeft = 1.0 / 32;
// The same in world pixels, for a draw of that kind (DrawCmd: 0 a frame, 1 quads) and space. Only a draw put on back
// buffer pixels (space "screen", or a snapped frame: the only frames that are placed) goes by the zoom. A quad of the
// world never does, whatever was drawn before it: two that share an edge, from two calls, must keep sharing it
// (B-fork-world-quads-lean-after-screen-draw)
static double fit_left(int kind, bool screen, double zoom) { return screen || kind == 0 ? kFitLeft / zoom : kFitLeft; }
// One axis of a draw, right / down positive: world point w is drawn at at + scale * v, v the vertex the game is given
// (its unit cut in, see above). fitted false: an axis that can't be fitted, as the game had it (at the draw's point)
struct FitAxis {
  double at, scale, lo, size;
  float unit;
  bool fitted;
  float vertex(double w) const {
    // (half a step of the pack at 1 is added: the last edge packs to 1 whatever the float product's last bit is, and a
    //  slanted quad's corners in between are cut by less)
    return (float)(fitted ? (w - lo) / size * (1 + 1.0 / 4096) / unit : (w - at) / scale);
  }
  double moved(double point) const { return fitted ? (at - point) * unit : 0; }   // (the matrix's translation: + this)
};
// w[0..n): the corners' world points; point, s: the draw's own point and scale; unit: fit_matrix_unit; left: world
// pixels up / left
static inline FitAxis fit_axis(const double* w, int n, double point, double s, float unit, double left) {
  FitAxis a = {point, s, 0, 0, unit, false};
  if (!(unit > 0)) return a;
  double lo = w[0], hi = w[0];
  for (int i = 0; i < n; i++) {
    if (!std::isfinite(w[i]) || std::fabs(w[i]) > 1e6) return a;
    lo = (std::min)(lo, w[i]), hi = (std::max)(hi, w[i]);
  }
  if (!(hi - lo > 1e-6)) return a;
  return {lo - left, (hi - lo) * unit, lo, hi - lo, unit, true};
}

// The quads' route (hod.draw_quads, world and space "screen"; B-api-screen-quads-uv-zoom, 2026-12-13) draws the frame
// at scale 1 and spans each quad over the packet's u / v. For a frame without the resource's rectangle tables
// 823D2648 writes u / v as the flip table's 0 / 1 (0x821D4808) plus the move m = c / (frame size * 1 * zoom) (c the
// float at 0x82103838 = 0.5; zoom 1 on render lists 7-10), so the packet spans [m, 1 + m]: half a back buffer pixel of
// the frame at scale 1, not of the quad as it lands. quad_uv_game_move reads that move back (false: not that span, a
// frame from the rectangle tables, whose u / v the game does not move by the zoom: keep the packet's)
static inline bool quad_uv_game_move(double u0, double u1, double v0, double v1, double* mu, double* mv) {
  if (!(std::fabs((u1 - u0) - 1) < 1e-5 && std::fabs((v1 - v0) - 1) < 1e-5 && u0 >= 0 && v0 >= 0 && u0 < 4 && v0 < 4))
    return false;
  *mu = u0, *mv = v0;
  return true;
}
// The move for one quad edge, the game's own rule at the size the quad lands: half a back buffer pixel of it.
// game_move: the packet's move (c / (frame_px * zoom)); frame_px: the frame's size at scale 1 (the packet vertices'
// span, the world pixels it would land at); edge: the quad's edge in the same world pixels; span: the u (or v) the
// edge covers. c / (edge * zoom) * span = game_move * frame_px / edge * span. A degenerate edge or frame: no move
static inline double quad_uv_move(double game_move, double frame_px, double edge, double span) {
  double m = game_move * frame_px / edge * std::fabs(span);
  return (edge > 1e-6 && frame_px > 0 && std::isfinite(m)) ? m : 0;
}

}  // namespace bh
