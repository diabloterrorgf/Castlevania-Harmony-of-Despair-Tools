// openhod: a letter the font in use lacks comes from the game's other font of the same size: a Japanese one for a Latin font
// (T-recomp-fork-japanese-letters), a Latin one for a Japanese font (accented letters, T-recomp-fork-drawn-names). What is said
// of Japanese letters below goes for those too.
//
// The game loads all seven fonts of data/arc/font.arc in every language (sub_823708C0): numbers 0-2 are the Japanese ones
// (7,484 letters each), 3-5 the Latin ones that stand in for them outside Japanese (sub_82370B80, sub_82370628: number + 3).
// So nothing more is loaded here. A letter a Latin font lacks was drawn as whatever its table had next, mostly nothing.
//
// - The choice is made in one place, the font's letter lookup sub_82633070 (its vtable's +44), which every measuring, line
//   breaking and drawing of the game's texts goes through. A letter the font has is answered by the game's code. One that
//   only the Japanese font has gets that font's numbers, moved so that both fonts' capitals stand on one line, and a page
//   number with kOtherFont in it; sub_826324A0 (font, page -> picture) gives the Japanese font's picture for such a page.
//   A letter neither has: as in the game.
// - The text widgets (sub_82636618) take the picture letter by letter: nothing more to do.
// - The text draw sub_82370BF0 makes one picture of a whole text, with one font picture. Its port (mixedtext_draw.inc)
//   sorts the corners of a text with both kinds of letters: the font's own first, the Japanese ones behind them, and keeps the
//   second part's font picture and corner count behind the game's 432 bytes (Second). The record job draws the second part
//   right after the first (RecordSecond, lc_pictures.inc). Lists, order, placing, scaling and release stay the game's.
// - Latin text breaks its lines at spaces only. Beside a Japanese letter it may break too, but not before a closing mark
//   (the game's own list sub_823715C0) or after an opening one.
// A text without such a letter gives the bytes the game's code gives (tests/test_mixedtext.cpp).
#pragma once

#include <cstdint>
#include <cstring>
#include <vector>

#include <rex/ppc/context.h>

#include "../guestaddr.h"

extern "C" REX_FUNC(sub_8261B508);  // records a picture (the job's state, where its address stands)

namespace hod::mixedtext {

// Whether both menu fonts (numbers 0 and 1, each with the one behind it) have a letter; true before the game made its fonts.
// Any thread.
bool MenuFontsHave(uint8_t* base, uint32_t code);

inline constexpr uint32_t kOtherFont = 0x4F480000;  // in a letter's page number: the page is the Japanese font's
inline constexpr uint32_t kPageBits = 0xFFFF;
inline constexpr bool OfOtherFont(uint32_t page) { return (page & ~kPageBits) == kOtherFont; }

// A picture's fields (listchain.h, offscreen.h), and what the port keeps behind it.
inline constexpr uint32_t kPicBytes = 432, kPicTexture = 208, kPicAll = 392, kPicFlags = 408, kPicCorners = 416,
                          kPicVertices = 424, kPicIndexData = 428, kCorner = 40;
inline constexpr uint32_t kSecondTexture = 0, kSecondCorners = 4, kSecondBytes = 16;

inline uint32_t Get(uint8_t* b, uint32_t a) { return __builtin_bswap32(*reinterpret_cast<uint32_t*>(::hod::GuestAt(b, a))); }
inline void Put(uint8_t* b, uint32_t a, uint32_t v) { *reinterpret_cast<uint32_t*>(::hod::GuestAt(b, a)) = __builtin_bswap32(v); }

// Where a picture's second part stands, 0 for every other picture. The mark is the picture's index data field, which only
// pictures with flag 0x200 use: it points right behind the picture itself.
inline uint32_t Second(uint8_t* b, uint32_t pic) {
  return pic != 0 && Get(b, pic + kPicIndexData) == pic + kPicBytes && (Get(b, pic + kPicFlags) & 0x200) == 0 ? pic + kPicBytes
                                                                                                             : 0;
}

// The record job, after sub_8261B508 recorded `pic`: its second part, as a picture of its own on the stack.
inline void RecordSecond(PPCContext& ctx, uint8_t* base, uint32_t state, uint32_t pic) {
  const uint32_t second = Second(base, pic);
  if (second == 0) return;
  PPCContext c = ctx;  // (a copy: the job's registers stay)
  const uint32_t frame = c.r1.u32 - 640, part = frame + 96, cell = part + kPicBytes;
  Put(base, frame, c.r1.u32);
  c.r1.u64 = frame;
  std::memcpy(::hod::GuestAt(base, part), ::hod::GuestAt(base, pic), kPicBytes);
  Put(base, part + kPicTexture, Get(base, second + kSecondTexture));
  Put(base, part + kPicVertices, Get(base, pic + kPicVertices) + Get(base, pic + kPicCorners) * kCorner);
  Put(base, part + kPicCorners, Get(base, second + kSecondCorners));
  Put(base, part + kPicIndexData, 0);
  Put(base, cell, part);
  c.r3.u64 = state;
  c.r4.u64 = cell;
  sub_8261B508(c, base);
  ctx.fpscr = c.fpscr;
  // the recorder leaves out the material when a picture's lies where the last one's did (sub_82618D68, +428): the next
  // text's second part lies here too
  Put(base, Get(base, state + 4) + 428, 0);
}

// The text draw's letters, one by one (mixedtext_draw.inc).
class Letters {
 public:
  // The letter `code` was looked up: `has`, its numbers at `glyph`; it takes the text's quad `quad`.
  void Next(uint8_t* base, bool has, uint32_t glyph, uint32_t code, uint32_t quad);
  // The page of the letter's font picture.
  uint32_t Page() const { return page_; }
  // Whether the letter may begin a line although no space stands before it.
  bool NewWord(PPCContext& ctx, uint8_t* base) const;
  // The text is done: the two parts of picture `pic`, drawn with `font`.
  void Split(PPCContext& ctx, uint8_t* base, uint32_t pic, uint32_t font) const;

 private:
  uint32_t code_ = 0, before_ = 0, page_ = 0;
  bool other_ = false, other_before_ = false;
  std::vector<uint32_t> quads_;  // the Japanese letters' quads, in order
};

// sub_823716D8 (r3 font, r4 text -> r3 the width of the word there), for a word with Japanese letters up to the next place
// where the line may break.
void WordWidth(PPCContext& ctx, uint8_t* base);

}  // namespace hod::mixedtext
