// openhod: damage and heal numbers over 9999 (T-recomp-fork-numbers-over-9999). The addresses are title update 2's.
//
// The number over a character (825A7470, 96 bytes: its value +48, a sprite for each place +28, the frame each shows +52,
// right to left from +68, -1 none) has five places: a sign and four digits. 825A78B8 splits the value into them and makes
// 9999 of anything above, without the sign; 825A76B8 draws them, 7 px a place, the last digit at a fixed point.
//
// Above 9999 the number is drawn in parts of five places by the game's own code, the next part five places further left:
// each draw makes a draw object of its own (823D2648, a sprite's +164 is 1), so the five sprites do for any length. The
// frames are put back after: whoever else reads them sees the game's 9999. Up to 9999 nothing changes.
//
// HOD_PORT_TEST builds the file for src/hod/tests/test_bignumbers.cpp.
#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
#define ORIGINAL(address) gen_sub_##address
extern "C" REX_FUNC(gen_sub_825A78B8);
extern "C" REX_FUNC(gen_sub_825A76B8);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#define ORIGINAL(address) __imp__sub_##address
REX_EXTERN(__imp__sub_825A78B8);
REX_EXTERN(__imp__sub_825A76B8);
#endif

#include <bit>
#include <cstdint>

namespace {

constexpr uint32_t kValue = 48, kFrames = 52, kOffset = 8;   // (kOffset: the x its places are drawn from, before the zoom)
constexpr uint32_t kPlaces = 5, kDigit = 256, kSign = 267, kNone = 0xFFFFFFFF;
constexpr uint32_t kPlaceWidth = 0x821D87BC;   // (7.0: 825A76B8's px a place)
constexpr int32_t kMost = 9999;

}  // namespace

// (r3 the frames, r4 the value, r5 with a sign)
PORT_FUNC(sub_825A78B8) {
  const uint32_t frames = ctx.r3.u32;
  const bool sign = static_cast<int32_t>(ctx.r4.u32) > kMost && (ctx.r5.u32 & 0xFF);
  ORIGINAL(825A78B8)(ctx, base);
  if (sign) REX_STORE_U32(frames, kSign);
}

// (r3 the number)
PORT_FUNC(sub_825A76B8) {
  const uint32_t number = ctx.r3.u32, value = REX_LOAD_U32(number + kValue);
  if (static_cast<int32_t>(value) <= kMost) return ORIGINAL(825A76B8)(ctx, base);
  uint32_t kept[kPlaces];
  for (uint32_t i = 0; i < kPlaces; i++) kept[i] = REX_LOAD_U32(number + kFrames + 4 * i);
  const uint32_t offset = REX_LOAD_U32(number + kOffset);
  const float part = kPlaces * std::bit_cast<float>(REX_LOAD_U32(kPlaceWidth));
  bool sign = kept[0] == kSign;
  uint32_t left = value;
  for (float x = std::bit_cast<float>(offset); left || sign; x -= part) {
    for (uint32_t i = kPlaces; i-- > 0;) {
      const uint32_t frame = left ? kDigit + left % 10 : sign ? kSign : kNone;
      if (!left) sign = false;
      left /= 10;
      REX_STORE_U32(number + kFrames + 4 * i, frame);
    }
    REX_STORE_U32(number + kOffset, std::bit_cast<uint32_t>(x));
    ctx.r3.u64 = number;
    ORIGINAL(825A76B8)(ctx, base);
  }
  for (uint32_t i = 0; i < kPlaces; i++) REX_STORE_U32(number + kFrames + 4 * i, kept[i]);
  REX_STORE_U32(number + kOffset, offset);
}
