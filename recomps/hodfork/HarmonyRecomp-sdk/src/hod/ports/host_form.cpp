// openhod: the form behind Host Lobby without Private Slots and Country (host_form.h).
#include "host_form.h"

#include <cstring>

#include "port_common.h"
#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#else
#include "harmonyrecomp_funcs.h"
#endif

extern "C" REX_FUNC(__imp__sub_82403D68);
extern "C" REX_FUNC(__imp__sub_82403FE0);
extern "C" REX_FUNC(__imp__sub_82404110);

namespace hod::hostform {
namespace {

using hod::port::L32;
using hod::port::S32;

constexpr uint32_t kPlaces = 0x828FACB0;   // f32 x, y of each widget, 1920x1080 units
constexpr uint32_t kScale = 0x821DB770;    // f32: 1920x1080 units to the widgets' (2 / 3)
constexpr uint32_t kRecordX = 48, kRecordY = 52;
constexpr uint32_t kHand = 96, kArrows = 100;

float LF(uint8_t* base, uint32_t at) {
  const uint32_t u = L32(base, at);
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}
void SF(uint8_t* base, uint32_t at, float f) {
  uint32_t u;
  std::memcpy(&u, &f, 4);
  S32(base, at, u);
}

// How far widget `i` of a raised row goes up, in the table's units: to the same widget kGone rows before it.
float Rise(uint8_t* base, uint32_t i) {
  return LF(base, kPlaces + 8 * i + 4) - LF(base, kPlaces + 8 * (i - kGone * kWidgetsOfRow) + 4);
}

// From where the page's maker left it, through its vtable's place function (as mainmenu.cpp).
void Raise(PPCContext& ctx, uint8_t* base, uint32_t data, uint32_t i) {
  const uint32_t widget = L32(base, data + 4 * i);
  if (!widget) return;
  const uint32_t record = L32(base, L32(base, L32(base, widget + 16)) + 4);
  ctx.fpscr.DisableFlushMode();
  ctx.f1.f64 = LF(base, record + kRecordX);
  ctx.f2.f64 = static_cast<double>(LF(base, record + kRecordY) - Rise(base, i) * LF(base, kScale));
  ctx.r3.u64 = widget;
  ctx.ctr.u64 = L32(base, L32(base, widget));
  REX_CALL_INDIRECT_FUNC(ctx.ctr.u32);
}

// The picture of arrow `side` (0, 1) of a row: its x at +0, y at +4. 0: none.
uint32_t Arrow(uint8_t* base, uint32_t data, uint32_t row, uint32_t side) {
  const uint32_t pair = L32(base, data + kArrows + 4 * row), arrow = pair ? L32(base, pair + 4 * side) : 0;
  return arrow ? L32(base, arrow) : 0;
}

}  // namespace
}  // namespace hod::hostform

// the page's widgets
PORT_FUNC(sub_82403D68) {
  using namespace hod::hostform;
  const uint32_t data = ctx.r3.u32;
  __imp__sub_82403D68(ctx, base);
  for (const uint32_t row : {kDifficulty, kChapter})
    for (uint32_t k = 0; k < kWidgetsOfRow; ++k) Raise(ctx, base, data, Label(row) + k);
}

// the arrows beside the values
PORT_FUNC(sub_82404110) {
  using namespace hod::hostform;
  const uint32_t data = ctx.r3.u32;
  __imp__sub_82404110(ctx, base);
  for (const uint32_t row : {kDifficulty, kChapter})
    for (uint32_t side = 0; side < 2; ++side)
      if (const uint32_t to = Arrow(base, data, row, side), from = Arrow(base, data, row - kGone, side); to && from) S32(base, to + 4, L32(base, from + 4));
}

// (page data, row): the cursor is on another row, or the page was made
PORT_FUNC(sub_82403FE0) {
  using namespace hod::hostform;
  const uint32_t data = ctx.r3.u32, row = ctx.r4.u32;
  __imp__sub_82403FE0(ctx, base);
  if (!Raised(row)) return;
  const uint32_t hand = L32(base, data + kHand), at = hand ? L32(base, hand) : 0;
  if (at) SF(base, at + 4, LF(base, at + 4) - Rise(base, Label(row)));
}
