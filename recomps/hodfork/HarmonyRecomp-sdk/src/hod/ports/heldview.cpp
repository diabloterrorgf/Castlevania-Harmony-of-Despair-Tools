// openhod: the view of a player the camera holds (heldview.h)
#include "heldview.h"

#include <cstring>

#include "../behaviour/bh_viewscroll.h"   // (the scroll the views were made with, for the mod draws' screen route)
#include "framestep.h"
#include "harmonyrecomp_funcs.h"
#include "port_common.h"

using hod::port::L32;
using hod::port::S32;

namespace hod::heldview {
namespace {

constexpr uint32_t kRenderer = 0x8291D9B8;                             // its views' owner
constexpr uint32_t kZoom = 664, kScrollX = 736, kScrollY = 740;        // the scroll's y is kept negated
constexpr uint32_t kShakeX = 744, kShakeY = 748;
constexpr uint32_t kFrameTime = 0x8291CC50;                            // seconds, at most two frames

Axis g_x, g_y;  // (one job a frame: the handler below)

float LF(uint8_t* b, uint32_t a) {
  const uint32_t v = L32(b, a);
  float f;
  std::memcpy(&f, &v, 4);
  return f;
}
void SF(uint8_t* b, uint32_t a, float f) {
  uint32_t v;
  std::memcpy(&v, &f, 4);
  S32(b, a, v);
}

// the local player's place (sub_825929C8: r3 -> {x, y}; false: no player)
bool Player(PPCContext& ctx, uint8_t* base, float& x, float& y) {
  const uint64_t sp = ctx.r1.u64;
  ctx.r1.u64 = sp - 128;
  const uint32_t at = ctx.r1.u32 + 96;
  ctx.r3.u64 = at;
  sub_825929C8(ctx, base);
  ctx.r1.u64 = sp;
  if (!ctx.r3.u8) return false;
  x = LF(base, at), y = LF(base, at + 4);
  return std::isfinite(x) && std::isfinite(y);
}

void Frame(PPCContext& ctx, uint8_t* base) {
  const uint32_t r = L32(base, kRenderer);
  float x = 0, y = 0;
  if (!r || LF(base, r + kShakeX) != 0 || LF(base, r + kShakeY) != 0 || !Player(ctx, base, x, y)) {
    g_x.Forget(), g_y.Forget();
    ::bhfork::view_scroll_frame(false, 0, false, 0);
    return;
  }
  const double zoom = LF(base, r + kZoom), dt = LF(base, kFrameTime), frames = framestep::Frames(float(dt));
  const uint32_t sx = L32(base, r + kScrollX), sy = L32(base, r + kScrollY);
  double vx = 0, vy = 0;
  const bool hx = g_x.Frame(x, LF(base, r + kScrollX), zoom, dt, frames, vx);
  const bool hy = g_y.Frame(y, -double(LF(base, r + kScrollY)), zoom, dt, frames, vy);
  ::bhfork::view_scroll_frame(false, 0, false, 0);
  if (!hx && !hy) return;
  // the views from the scroll for this picture; the camera's own update makes them again from the kept one each frame
  if (hx) SF(base, r + kScrollX, float(vx));
  if (hy) SF(base, r + kScrollY, float(-vy));
  sub_82472740(ctx, base);
  // (vx, vy are whole numbers: the views have exactly these; +740 holds y negated)
  ::bhfork::view_scroll_frame(hx, int32_t(std::trunc(float(vx))), hy, int32_t(std::trunc(float(-vy))));
  S32(base, r + kScrollX, sx);
  S32(base, r + kScrollY, sy);
}

}  // namespace
}  // namespace hod::heldview

// sub_825BF818: the object manager's handler on channel 40, after the updates (32, 36) and before the draws (44). The
// stock one only counts a counter down and up again.
REX_EXTERN(__imp__sub_825BF818);
PORT_FUNC(sub_825BF818) {
  ::hod::heldview::Frame(ctx, base);
  __imp__sub_825BF818(ctx, base);
}
