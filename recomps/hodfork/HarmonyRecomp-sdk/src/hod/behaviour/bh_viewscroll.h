// OpenHoD only: the scroll the flat layers' views were made with this frame, when heldview (src/hod/ports/heldview.cpp)
// made them again from its own scroll (B-api-screen-quads-zoom-transition). Not part of the vendored proxy copy
// (sync_behaviour.py never writes it).
//
// The engine's screen route (features.h behaviour_screen_cam) puts a screen-space or snapped draw on the pixel the
// layers' views put it on, from the game's scroll and shake as sub_82472740 cuts them. In a long fall heldview makes
// the views again between the updates (channel 40) and the draws (channel 44) from another scroll and puts the game's
// own back: the route then asks here, axis by axis, for the scroll the picture really has. heldview sets this at each
// of its frames (no axis held: nothing replaced), before that frame's draws.
#pragma once
#define HOD_BH_VIEWSCROLL 1   // (features.h asks for heldview's scroll only where this header is in)
#include <atomic>
#include <cstdint>

namespace bhfork {

struct ViewScroll {
  std::atomic<uint32_t> held{0};       // bit 0: x, bit 1: y: the axes heldview made this frame's views with
  std::atomic<int32_t> x{0}, y{0};     // +736 / +740 as it set them (whole pixels; y as the game keeps it, negated)
};
inline ViewScroll g_view_scroll;

// heldview, at each of its frames
inline void view_scroll_frame(bool hx, int32_t x, bool hy, int32_t y) {
  ViewScroll& v = g_view_scroll;
  v.x.store(x, std::memory_order_relaxed), v.y.store(y, std::memory_order_relaxed);
  v.held.store((hx ? 1u : 0u) | (hy ? 2u : 0u), std::memory_order_release);
}
// the route: vx / vy replaced on an axis heldview drew this frame with (its shake is 0 then); the axes replaced (bit 0
// x, bit 1 y): every list's views had that scroll, the layers with depth (4, 6) too
inline uint32_t view_scroll(double& vx, double& vy) {
  const ViewScroll& v = g_view_scroll;
  const uint32_t h = v.held.load(std::memory_order_acquire);
  if (h & 1) vx = v.x.load(std::memory_order_relaxed);
  if (h & 2) vy = v.y.load(std::memory_order_relaxed);
  return h & 3;
}

}  // namespace bhfork
