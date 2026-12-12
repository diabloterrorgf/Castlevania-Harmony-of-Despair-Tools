// The owner draw's fitted sprite (space "screen" v0.66, snap v0.67; fix 2026-12-12, B-api-screen-text-zoom): a frame
// drawn at a rounded world point whose 4 packet vertices are then moved so it lands at an exact point and size.
//
// The game's sprite draw 823D2648 builds the packet's matrix from the sprite's position and scale (+0x28 / +0x2C,
// 823D69E0) and writes the 4 vertices unscaled (frame pixels from the draw point, y up). For a frame without the
// resource's rectangle tables it also moves the frame's u / v by c / (frame size * scale * camera zoom +664): half a
// back buffer pixel for the size it expects the frame to land at. The route drew at scale 1 and scaled the vertices
// itself, so the game expected scale 1 * zoom while the frame landed at k back buffer pixels a texel: at zoom 0.68 the
// move was about 0.74 texel instead of 0.5 and the point-sampled 5x7 letters lost a row and a column (game run
// 2026-12-12, dp1_lua_a / b: the debug panel's text garbled while the view was zoomed out, clean at zoom 1).
// So the draw now asks for the scale the frame lands at (draw_sx / draw_sy below), and the vertices are written in
// the matrix's units: the world offset the route wants, divided by that scale. At scale 1 (zoom 1, k 1) both are the
// old ones exactly.
#pragma once
#include <cmath>

namespace bh {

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
// One vertex (vx, vy: the packet's, frame pixels from the draw point, y up) -> the value written back: its world
// offset (vx - pivot_x) * sx + dx, (vy + pivot_y) * sy + dy (dx / dy: what the point's rounding left, y up), in the
// matrix's units; false (nothing to write): a value not finite
static inline bool screen_fit_vertex(const ScreenFit& f, double vx, double vy, double pivot_x, double pivot_y, double sx,
                                     double sy, double dx, double dy, float* ox, float* oy) {
  *ox = (float)(((vx - pivot_x) * sx + dx) / f.draw_sx);
  *oy = (float)(((vy + pivot_y) * sy + dy) / f.draw_sy);
  return std::isfinite(*ox) && std::isfinite(*oy);
}

}  // namespace bh
