// openhod: the page after Co-op or Survival: Join Lobby and Host Lobby (match_page.h).
#include "match_page.h"

#include <cstring>

#include "port_common.h"
#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#else
#include "harmonyrecomp_funcs.h"
#endif

extern "C" REX_FUNC(__imp__sub_8240D3C8);
extern "C" REX_FUNC(__imp__sub_8240D1C8);
extern "C" REX_FUNC(__imp__sub_8240D620);

namespace hod::matchpage {
namespace {

using hod::port::L32;
using hod::port::S8;

constexpr uint32_t kPlaces = 0x828FB688;   // f32 x, y of each widget, 1920x1080 units
constexpr uint32_t kScale = 0x821DB770;    // f32: 1920x1080 units to the widgets' (2 / 3)
constexpr uint32_t kShownAt = 14;          // u8 of a widget: drawn this frame
constexpr uint32_t kRecordX = 48, kRecordY = 52;

float LF(uint8_t* base, uint32_t at) {
  const uint32_t u = L32(base, at);
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}

uint32_t Widget(uint8_t* base, uint32_t data, uint32_t i) { return L32(base, data + 4 * i); }

// Row 2's widget up to row 1's place, from where the page's maker left it, through its vtable's place function (as mainmenu.cpp).
void Raise(PPCContext& ctx, uint8_t* base, uint32_t data, uint32_t row0) {
  const uint32_t widget = Widget(base, data, row0 + kHost);
  if (!widget) return;
  const float by = LF(base, kPlaces + 8 * (row0 + kHost) + 4) - LF(base, kPlaces + 8 * (row0 + kCustom) + 4);
  const uint32_t record = L32(base, L32(base, L32(base, widget + 16)) + 4);
  ctx.fpscr.DisableFlushMode();
  ctx.f1.f64 = LF(base, record + kRecordX);
  ctx.f2.f64 = static_cast<double>(LF(base, record + kRecordY) - by * LF(base, kScale));
  ctx.r3.u64 = widget;
  ctx.ctr.u64 = L32(base, L32(base, widget));
  REX_CALL_INDIRECT_FUNC(ctx.ctr.u32);
}

}  // namespace
}  // namespace hod::matchpage

// the page's widgets
PORT_FUNC(sub_8240D3C8) {
  using namespace hod::matchpage;
  const uint32_t data = ctx.r3.u32;
  __imp__sub_8240D3C8(ctx, base);
  Raise(ctx, base, data, kLabel0);
  Raise(ctx, base, data, kCopy0);
}

// the draw: it marks every widget as shown, then the red copies by the cursor
PORT_FUNC(sub_8240D1C8) {
  using namespace hod::matchpage;
  const uint32_t data = ctx.r3.u32;
  __imp__sub_8240D1C8(ctx, base);
  for (const uint32_t i : {kLabel0 + kCustom, kCopy0 + kCustom})
    if (const uint32_t w = Widget(base, data, i)) S8(base, w + kShownAt, 0);
}

// (page data, row): the cursor is on another row, or the page was made
PORT_FUNC(sub_8240D620) {
  using namespace hod::matchpage;
  if (ctx.r4.u32 == kHost) ctx.r4.u64 = kCustom;
  __imp__sub_8240D620(ctx, base);
}
