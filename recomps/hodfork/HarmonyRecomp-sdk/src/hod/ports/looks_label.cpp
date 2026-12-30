// OpenHoD: the color picker's texts (looks_label.h). sub_824110F8 is the game's own code (looks_label.inc, written by
// gen_copyport.py) with three edits: the text can be ours, and the place, size and color can differ. Without a DrawLabel around
// the call it does exactly what the game's does.
#include "../../../generated/default/harmonyrecomp_pch.h"

#include "looks_label.h"

#include <algorithm>
#include <atomic>
#include <cstring>

#include "../textkeys.h"
#include "harmonyrecomp_funcs.h"
#include "guest_ui.h"

REX_EXTERN(__imp__XGetLanguage);
extern "C" REX_FUNC(sub_82632298);  // a font by number
extern "C" REX_FUNC(sub_82370B80);  // a font number (in memory) -> the one the text draw takes in the player's language

namespace hod::chars::looks::picker {
namespace {

constexpr uint32_t kTitleFont = 0x821D0B98;   // the title's entry in sub_824110F8's font table
constexpr uint32_t kTitleScale = 0x828FBA70;  // and in its scale table (x, y)
constexpr uint32_t kGlyph = 44;               // the font's vtable: (font, code, 16 bytes) -> whether it has it

struct Label {
  bool on = false;
  const std::string* text = nullptr;
  float dy = 0, scale = 1;
  bool at = false;  // DrawLabelAt: x and y are the place itself
  float x = 0, y = 0;
  uint32_t color = kLabelBlack;
};
Label g_label;  // (game thread)
std::atomic<int> g_lang{-1};

}  // namespace

// The port's edits.
void LabelText(uint8_t* base, uint32_t buffer) {
  if (!g_label.on || !g_label.text) return;
  const size_t n = std::min<size_t>(g_label.text->size(), kLabelBytes);
  std::memcpy(base + buffer, g_label.text->data(), n);
  base[buffer + n] = 0;
}

void LabelPlace(PPCRegister& x, PPCRegister& y, PPCRegister& scale_x, PPCRegister& scale_y) {
  if (!g_label.on) return;
  if (g_label.at) {
    x.f64 = double(g_label.x);
    y.f64 = double(g_label.y);
  } else {
    y.f64 = double(float(y.f64) + g_label.dy);
  }
  scale_x.f64 = double(float(scale_x.f64) * g_label.scale);
  scale_y.f64 = double(float(scale_y.f64) * g_label.scale);
}

void LabelColor(PPCRegister& color) {
  if (g_label.on) color.u64 = g_label.color;
}

void DrawLabel(PPCContext& ctx, uint8_t* base, uint32_t which, float z, float dy, const std::string* text,
               float scale) {
  PPCContext c = ctx;  // (a copy: the caller's registers stay)
  c.r3.u64 = which;
  c.f1.f64 = z;
  g_label = {true, text, dy, scale};
  sub_824110F8(c, base);
  g_label = {};
  ctx.fpscr = c.fpscr;
}

void DrawLabelAt(PPCContext& ctx, uint8_t* base, uint32_t which, float z, float x, float y, const std::string& text,
                 float scale, uint32_t color) {
  PPCContext c = ctx;
  c.r3.u64 = which;
  c.f1.f64 = z;
  g_label = {true, &text, 0, scale, true, x, y, color};
  sub_824110F8(c, base);
  g_label = {};
  ctx.fpscr = c.fpscr;
}

int GlyphWidthIn(PPCContext& ctx, uint8_t* base, uint32_t which, uint32_t code) {
  PPCContext c = ctx;
  // The text draw sub_82370BF0 passes its font number through sub_82370B80: outside Japanese the fonts 0-2 become the
  // Latin ones 3-5. Measuring the number as it is gives the Japanese font's widths and letters.
  uint32_t number = 0;
  {
    gui::StackRoom room(c, base, 16);
    gui::S32(base, room.at(), which);
    gui::Call(c, base, sub_82370B80, room.at());
    number = gui::L32(base, room.at());
  }
  const uint32_t font = gui::Call(c, base, sub_82632298, number);
  PPCFunc* const glyph = font ? gui::Slot(base, font, kGlyph) : nullptr;
  if (!glyph) return -1;
  gui::StackRoom room(c, base, 32);
  std::memset(base + room.at(), 0, 32);
  const bool has = (gui::Call(c, base, glyph, font, code, room.at()) & 0xFF) != 0;
  ctx.fpscr = c.fpscr;
  if (!has) return -1;
  // the pen's move as the text draw sub_82370BF0 adds it: the advance at +8, or +14 when that is 0 or less, and half of +12
  const uint8_t* g = base + room.at();
  int w = int16_t(g[8] << 8 | g[9]);
  if (w <= 0) w = int8_t(g[14]);
  w += int8_t(g[12]) / 2;
  return std::max(w, 0);
}

int GlyphWidth(PPCContext& ctx, uint8_t* base, uint32_t code) {
  const int w = GlyphWidthIn(ctx, base, gui::L32(base, kTitleFont), code);
  return w < 0 ? -1 : int(float(w) * gui::LF(base, kTitleScale) + 0.5f);
}

std::string Language(PPCContext& ctx, uint8_t* base) {
  int l = g_lang.load(std::memory_order_relaxed);
  if (l < 0) {
    PPCContext c = ctx;
    __imp__XGetLanguage(c, base);
    l = textkeys::LangOfXLanguage(c.r3.u32);
    g_lang.store(l, std::memory_order_relaxed);
  }
  return textkeys::LangName(l);
}

}  // namespace hod::chars::looks::picker

REX_HOOK_RAW(sub_824110F8) {
#include "looks_label.inc"
}
