// openhod: the main menu without "Leaderboards", "Storage Device" and "Download Content" (mainmenu.h).
#include "mainmenu.h"

#include <cstring>

#include "port_common.h"
#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#else
#include "harmonyrecomp_funcs.h"
#endif

extern "C" REX_FUNC(__imp__sub_8243EAD0);
extern "C" REX_FUNC(__imp__sub_8243E8F8);
extern "C" REX_FUNC(__imp__sub_8243EE30);

namespace hod::mainmenu {
namespace {

using hod::port::L32;
using hod::port::S32;
using hod::port::S8;

constexpr uint32_t kPlaces = 0x828FDD58;   // f32 x, y of each widget, 1920x1080 units
constexpr uint32_t kScale = 0x821DB770;    // f32: 1920x1080 units to the widgets' (2 / 3)
constexpr uint32_t kShownAt = 14;          // u8 of a widget: drawn this frame
constexpr uint32_t kRecordX = 48, kRecordY = 52;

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

uint32_t Widget(uint8_t* base, uint32_t obj, uint32_t i) { return L32(base, obj + kWidgets + 4 * i); }

// How far a row goes up: to its slot.
float Rise(uint8_t* base, uint32_t row) {
  return LF(base, kPlaces + 8 * (kLabel0 + row) + 4) - LF(base, kPlaces + 8 * (kLabel0 + Slot(row)) + 4);
}

// A widget up by `by` (its own units), through its vtable's place function as sub_823DC628 does.
void Raise(PPCContext& ctx, uint8_t* base, uint32_t widget, float by) {
  if (!widget) return;
  const uint32_t record = L32(base, L32(base, L32(base, widget + 16)) + 4);
  ctx.fpscr.DisableFlushMode();
  ctx.f1.f64 = LF(base, record + kRecordX);
  ctx.f2.f64 = static_cast<double>(LF(base, record + kRecordY) - by);
  ctx.r3.u64 = widget;
  ctx.ctr.u64 = L32(base, L32(base, widget));
  REX_CALL_INDIRECT_FUNC(ctx.ctr.u32);
}

// The row last shown: where a step onto a hidden row came from.
uint32_t g_obj = 0, g_row = 0;

}  // namespace
}  // namespace hod::mainmenu

// the page's widgets
PORT_FUNC(sub_8243EAD0) {
  using namespace hod::mainmenu;
  const uint32_t obj = ctx.r3.u32;
  __imp__sub_8243EAD0(ctx, base);
  for (uint32_t row = 0; row < kRows; ++row) {
    if (Hidden(row) || Slot(row) == row) continue;
    const float by = Rise(base, row) * LF(base, kScale);
    Raise(ctx, base, Widget(base, obj, kLabel0 + row), by);
    Raise(ctx, base, Widget(base, obj, kCopy0 + row), by);
  }
}

// the draw: it marks every widget as shown, then the red copies by the cursor
PORT_FUNC(sub_8243E8F8) {
  using namespace hod::mainmenu;
  const uint32_t obj = ctx.r3.u32;
  __imp__sub_8243E8F8(ctx, base);
  for (uint32_t row = 0; row < kRows; ++row) {
    if (!Hidden(row)) continue;
    for (const uint32_t i : {kLabel0 + row, kCopy0 + row})
      if (const uint32_t w = Widget(base, obj, i)) S8(base, w + kShownAt, 0);
  }
}

// (page data, row): the cursor is on another row, or the page was made
PORT_FUNC(sub_8243EE30) {
  using namespace hod::mainmenu;
  const uint32_t obj = ctx.r3.u32;
  uint32_t row = ctx.r4.u32;
  if (Hidden(row)) {
    row = PastHidden(row, g_obj == obj ? g_row : row);
    S32(base, obj + kCursorAt, row);
    ctx.r4.u64 = row;
  }
  g_obj = obj;
  g_row = row;
  __imp__sub_8243EE30(ctx, base);
  if (Slot(row) == row) return;
  const uint32_t place = L32(base, L32(base, obj + kHandAt));   // f32 x, y
  SF(base, place + 4, LF(base, place + 4) - Rise(base, row));
}
