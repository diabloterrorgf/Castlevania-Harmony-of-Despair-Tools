// openhod: a letter the font in use lacks comes from the game's Japanese font of the same size (mixedtext.h).
#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#else
#include "../../../generated/default/harmonyrecomp_pch.h"
#include "harmonyrecomp_funcs.h"
#endif

#include "mixedtext.h"

#include <algorithm>

#include "port_common.h"

extern "C" REX_FUNC(__imp__sub_82633070);
extern "C" REX_FUNC(__imp__sub_826324A0);
extern "C" REX_FUNC(sub_82633070);  // a font's letter (font, code, 16 bytes) -> whether there is one
extern "C" REX_FUNC(sub_82632FD0);  // whether a font has a letter (font, code)
extern "C" REX_FUNC(sub_82632298);  // a font by number
extern "C" REX_FUNC(sub_826324A0);  // a font's picture (font, page)
extern "C" REX_FUNC(sub_823715C0);  // whether a letter may not begin a line (code)
extern "C" REX_FUNC(sub_823716D8);  // a word's width (font, text)
extern "C" REX_FUNC(sub_825F2498);  // the letter at a place of a text (text, encoding)
extern "C" REX_FUNC(sub_825F2320);  // and how many bytes it has
#if defined(HOD_PORT_TEST)  // (what mixedtext_draw.inc calls; the game build has them in harmonyrecomp_funcs.h)
extern "C" REX_FUNC(sub_82370B80);
extern "C" REX_FUNC(sub_824732E0);
extern "C" REX_FUNC(sub_825F2170);
extern "C" REX_FUNC(sub_82615010);
extern "C" REX_FUNC(sub_82615080);
extern "C" REX_FUNC(sub_826151C0);
extern "C" REX_FUNC(__savegprlr_14);
extern "C" REX_FUNC(__restgprlr_14);
extern "C" REX_FUNC(__savefpr_25);
extern "C" REX_FUNC(__restfpr_25);
#endif

namespace hod::mixedtext {
namespace {

constexpr uint32_t kFontNumber = 12, kAscii = 20;          // a font's number; its records of the codes below 128
constexpr uint32_t kPairs = 3;                             // (the game's own pairs: a Latin font is its Japanese one + 3)
constexpr uint32_t kFontList = 0x8291DF24;                 // [it] + 4: the fonts' list (next, previous, font)
constexpr uint32_t kRecHeight = 7, kRecTop = 9;            // in a letter's record (.kbf)
constexpr uint32_t kPage = 0, kWidth = 8, kLeft = 12, kTop = 13, kAdvance = 14, kGlyphBytes = 16;  // in the lookup's answer
constexpr uint32_t kUtf8 = 1;

int8_t Signed(uint8_t* b, uint32_t a) { return int8_t(*reinterpret_cast<uint8_t*>(::hod::GuestAt(b, a))); }

uint32_t Ask(PPCContext& c, uint8_t* base, PPCFunc* f, uint64_t r3, uint64_t r4 = 0, uint64_t r5 = 0) {
  c.r3.u64 = r3;
  c.r4.u64 = r4;
  c.r5.u64 = r5;
  f(c, base);
  return c.r3.u32;
}

// The font that stands behind `font`: a Latin one's Japanese one and the other way round, 0 without one.
uint32_t Behind(PPCContext& c, uint8_t* base, uint32_t font) {
  const uint32_t number = Get(base, font + kFontNumber);
  if (number >= 2 * kPairs) return 0;
  const uint32_t other = Ask(c, base, sub_82632298, number < kPairs ? number + kPairs : number - kPairs);
  return other != 0 && other != font && Get(base, other) == Get(base, font) ? other : 0;
}

// The font behind `font` for a letter that `font` lacks and it has, else 0.
uint32_t FontFor(PPCContext& c, uint8_t* base, uint32_t font, uint32_t code) {
  if (code <= 0x20 || (Ask(c, base, sub_82632FD0, font, code) & 0xFF) != 0) return 0;
  const uint32_t other = Behind(c, base, font);
  return other != 0 && (Ask(c, base, sub_82632FD0, other, code) & 0xFF) != 0 ? other : 0;
}

// A font by number and whether a font has a letter, from the game's memory alone (sub_82632298, sub_82632FD0): on any thread.
uint32_t FontNumber(uint8_t* base, uint32_t number) {
  const uint32_t list = Get(base, kFontList);
  if (list == 0) return 0;
  const uint32_t end = Get(base, list + 4);
  if (end == 0) return 0;
  for (uint32_t node = Get(base, end); node != end && node != 0; node = Get(base, node)) {
    const uint32_t font = Get(base, node + 8);
    if (font != 0 && Get(base, font + kFontNumber) == number) return font;
  }
  return 0;
}
bool HasLetter(uint8_t* base, uint32_t font, uint32_t code) {
  if (font == 0) return false;
  if (code < 128) return Get(base, font + kAscii + 4 * code) != 0;
  const uint32_t codes = Get(base, font + 16), all = Get(base, Get(base, font + 8) + 20);
  uint32_t low = 0;  // (step by step as the game searches: the space stands last, out of order)
  for (uint32_t n = all; n > 0;) {
    const uint32_t half = n / 2;
    if (Get(base, codes + 4 * (low + half)) < code) low += half + 1, n -= half + 1;
    else n = half;
  }
  return low != all && code >= Get(base, codes + 4 * low);
}

// How far below the line's top a font's capitals stand (H), -1 without one.
int BaseLine(uint8_t* base, uint32_t font) {
  const uint32_t record = Get(base, font + kAscii + 4 * 'H');
  return record ? Signed(base, record + kRecTop) + Signed(base, record + kRecHeight) : -1;
}

bool Opens(uint32_t c) {
  switch (c) {
    case '(': case '[': case '{': case 0x2018: case 0x201C: case 0x3008: case 0x300A: case 0x300C: case 0x300E: case 0x3010:
    case 0x3014: case 0xFF08: case 0xFF3B: case 0xFF5B: return true;
    default: return false;
  }
}

bool Closes(PPCContext& c, uint8_t* base, uint32_t code) {
  if (code < 0x80) return code != 0 && std::strchr(")]},.!?:;'\"%", int(code)) != nullptr;
  switch (code) {  // (closing brackets and marks the game's list lacks)
    case 0x2019: case 0x201D: case 0x3009: case 0x300B: case 0x300D: case 0x300F: case 0x3011: case 0x3015: case 0xFF0C:
    case 0xFF0E: case 0xFF1A: case 0xFF1B: case 0xFF3D: case 0xFF5D: return true;
    default: return (Ask(c, base, sub_823715C0, code) & 0xFF) != 0;
  }
}

// Whether a line may break between two letters without a space, one of them at least Japanese.
bool Breaks(PPCContext& c, uint8_t* base, uint32_t left, bool left_other, uint32_t right, bool right_other) {
  return (left_other || right_other) && !Opens(left) && !Closes(c, base, right);
}

}  // namespace

bool MenuFontsHave(uint8_t* base, uint32_t code) {
  for (const uint32_t number : {0u, 1u}) {
    const uint32_t japanese = FontNumber(base, number), latin = FontNumber(base, number + kPairs);
    if (japanese == 0 && latin == 0) return true;  // (no fonts yet)
    if (!HasLetter(base, japanese, code) && !HasLetter(base, latin, code)) return false;
  }
  return true;
}

void Letters::Next(uint8_t* base, bool has, uint32_t glyph, uint32_t code, uint32_t quad) {
  before_ = code_;
  other_before_ = other_;
  code_ = code;
  page_ = has && OfOtherFont(Get(base, glyph + kPage)) ? Get(base, glyph + kPage) : 0;
  other_ = page_ != 0;
  if (other_) quads_.push_back(quad);
}

bool Letters::NewWord(PPCContext& ctx, uint8_t* base) const {
  if (!other_ && !other_before_) return false;
  PPCContext c = ctx;
  return Breaks(c, base, before_, other_before_, code_, other_);
}

void Letters::Split(PPCContext& ctx, uint8_t* base, uint32_t pic, uint32_t font) const {
  if (quads_.empty() || pic == 0) return;
  PPCContext c = ctx;
  const uint32_t texture = Ask(c, base, sub_826324A0, font, kOtherFont);
  ctx.fpscr = c.fpscr;
  const uint32_t all = Get(base, pic + kPicAll) / 4, second = uint32_t(quads_.size()), first = all - second;
  if (first == 0) {  // Japanese letters only: an ordinary picture
    Put(base, pic + kPicTexture, texture);
    return;
  }
  constexpr uint32_t kQuad = 4 * kCorner;
  const auto quad = [&](uint32_t i) { return reinterpret_cast<uint8_t*>(::hod::GuestAt(base, Get(base, pic + kPicVertices) + i * kQuad)); };
  std::vector<uint8_t> moved(size_t(second) * kQuad);
  uint32_t kept = 0, taken = 0;
  for (uint32_t i = 0; i < all; i++) {
    if (taken < second && quads_[taken] == i)
      std::memcpy(&moved[size_t(taken++) * kQuad], quad(i), kQuad);
    else if (kept++ != i)
      std::memcpy(quad(kept - 1), quad(i), kQuad);
  }
  std::memcpy(quad(first), moved.data(), moved.size());
  Put(base, pic + kPicCorners, first * 4);
  Put(base, pic + kPicBytes + kSecondTexture, texture);
  Put(base, pic + kPicBytes + kSecondCorners, second * 4);
  Put(base, pic + kPicIndexData, pic + kPicBytes);
}

void WordWidth(PPCContext& ctx, uint8_t* base) {
  const uint32_t font = ctx.r3.u32, text = ctx.r4.u32;
  PPCContext c = ctx;
  const uint32_t frame = c.r1.u32 - 128, glyph = frame + 96;
  Put(base, frame, c.r1.u32);
  c.r1.u64 = frame;
  int width = 0;
  bool mixed = false, other = false;
  uint32_t before = 0;
  for (uint32_t at = text; *reinterpret_cast<uint8_t*>(::hod::GuestAt(base, at)) != 0;) {
    const uint32_t code = Ask(c, base, sub_825F2498, at, kUtf8);
    if (code == 10 || code == 32) break;
    std::memset(::hod::GuestAt(base, glyph), 0, kGlyphBytes);
    Ask(c, base, sub_82633070, font, code, glyph);
    const bool other_before = other;
    other = OfOtherFont(Get(base, glyph + kPage));
    mixed = mixed || other;
    if (at != text && Breaks(c, base, before, other_before, code, other)) break;
    const uint32_t w = Get(base, glyph + kWidth) >> 16;
    // the pen's move, as the text draw has it
    width += (int16_t(w) > 0 ? int16_t(w) : Signed(base, glyph + kAdvance)) + Signed(base, glyph + kLeft) / 2;
    before = code;
    const uint32_t bytes = Ask(c, base, sub_825F2320, at, kUtf8);
    if (bytes == 0) break;
    at += bytes;
  }
  ctx.fpscr = c.fpscr;
  if (mixed)
    ctx.r3.s64 = width;
  else
    sub_823716D8(ctx, base);  // the game's words by the game's code
}

}  // namespace hod::mixedtext

namespace mt = hod::mixedtext;

// sub_82633070(font, code, answer): a letter's place in the font's picture and its measures (mixedtext.h)
PORT_FUNC(sub_82633070) {
  const uint32_t font = ctx.r3.u32, code = ctx.r4.u32, answer = ctx.r5.u32;
  if (answer != 0) {
    PPCContext c = ctx;
    const uint32_t other = mt::FontFor(c, base, font, code);
    if (other != 0 && (mt::Ask(c, base, __imp__sub_82633070, other, code, answer) & 0xFF) != 0) {
      mt::Put(base, answer + mt::kPage, mt::Get(base, answer + mt::kPage) | mt::kOtherFont);
      const int own = mt::BaseLine(base, font), his = mt::BaseLine(base, other);
      if (own >= 0 && his >= 0) {
        uint8_t* top = reinterpret_cast<uint8_t*>(::hod::GuestAt(base, answer + mt::kTop));
        *top = uint8_t(int8_t(std::clamp(int8_t(*top) + own - his, -128, 127)));
      }
      ctx.r3.u64 = 1;
      return;
    }
  }
  __imp__sub_82633070(ctx, base);
}

// sub_826324A0(font, page): a font's picture; for a letter of the font behind it, that font's
PORT_FUNC(sub_826324A0) {
  if (mt::OfOtherFont(ctx.r4.u32)) {
    PPCContext c = ctx;
    if (const uint32_t other = mt::Behind(c, base, ctx.r3.u32)) ctx.r3.u64 = other;
    ctx.r4.u64 = ctx.r4.u32 & mt::kPageBits;
  }
  __imp__sub_826324A0(ctx, base);
}

// sub_82370BF0(size out, text, font, z, scale, room, line height, color): a text as one picture; the game's, with letters of two fonts
PORT_FUNC(sub_82370BF0) {
  mt::Letters letters;
#include "mixedtext_draw.inc"
}
