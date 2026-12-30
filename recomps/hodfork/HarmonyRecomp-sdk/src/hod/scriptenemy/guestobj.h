// OpenHoD: what the objects of script enemies and of their shots (body.cpp, shot.cpp) have in common: guest memory, the game's
// allocator, and the lists of picture parts (132 bytes each, the same in both kinds of object). Included inside a .cpp.
#pragma once

#include <algorithm>
#include <bit>
#include <cstdint>
#include <cstring>

#include <rex/ppc/context.h>

#include "../guestaddr.h"

extern "C" REX_FUNC(sub_82441500);  // the game's allocate, as it gives it to a module (r3 = bytes)
extern "C" REX_FUNC(sub_8245BE70);  // ... and its free (r3 = block)

namespace hod::scriptenemy::guest {

// ---- guest memory
template <class T>
inline T Load(const uint8_t* b, uint32_t a) {
  T v;
  std::memcpy(&v, GuestAt(b, a), sizeof v);
  if constexpr (sizeof(T) > 1) v = std::byteswap(v);
  return v;
}
template <class T>
inline void Store(uint8_t* b, uint32_t a, T v) {
  if constexpr (sizeof(T) > 1) v = std::byteswap(v);
  std::memcpy(GuestAt(b, a), &v, sizeof v);
}
inline uint8_t L8(const uint8_t* b, uint32_t a) { return *GuestAt(b, a); }
inline uint16_t L16(const uint8_t* b, uint32_t a) { return Load<uint16_t>(b, a); }
inline uint32_t L32(const uint8_t* b, uint32_t a) { return Load<uint32_t>(b, a); }
inline float LF(const uint8_t* b, uint32_t a) { return std::bit_cast<float>(L32(b, a)); }
inline void S8(uint8_t* b, uint32_t a, uint8_t v) { *GuestAt(b, a) = v; }
inline void S16(uint8_t* b, uint32_t a, uint16_t v) { Store(b, a, v); }
inline void S32(uint8_t* b, uint32_t a, uint32_t v) { Store(b, a, v); }
inline void S64(uint8_t* b, uint32_t a, uint64_t v) { Store(b, a, v); }
inline void SF(uint8_t* b, uint32_t a, double v) { S32(b, a, std::bit_cast<uint32_t>(static_cast<float>(v))); }

// a part
constexpr uint32_t kPartBytes = 132, kPartAnim = 0, kPartRestart = 28, kPartDone = 40, kPartVisible = 41, kPartPackage = 42, kPartColour = 12,
                   kPartMode = 43, kPartFlip = 48, kPartScale = 56, kPartOffset = 64, kPartTurn = 80, kPartWantsBoxes = 102, kPartHitboxes = 108, kPartFlags = 124;

inline uint32_t PartAt(const uint8_t* b, uint32_t obj, uint32_t list, uint32_t i) { return L32(b, obj + list + 4) + i * kPartBytes; }
inline uint32_t PartCount(const uint8_t* b, uint32_t obj, uint32_t list) {
  return (L32(b, obj + list + 8) - L32(b, obj + list + 4)) / kPartBytes;
}
inline void SetOnce(uint8_t* b, uint32_t at, uint32_t unset, uint32_t v) {
  if (L32(b, at) == unset) S32(b, at, v);
}

inline uint32_t Allocate(PPCContext& ctx, uint8_t* base, uint32_t bytes) {
  ctx.r3.u64 = bytes;
  sub_82441500(ctx, base);
  return ctx.r3.u32;
}
inline void Free(PPCContext& ctx, uint8_t* base, uint32_t block) {
  if (!block) return;
  ctx.r3.u64 = block;
  sub_8245BE70(ctx, base);
}

// A part at the end of a list, as every DLC enemy's library makes one. The list grows by the game's allocator; without
// memory nothing is added.
inline void AddPart(PPCContext& ctx, uint8_t* b, uint32_t obj, uint32_t list, uint32_t anim, uint8_t mode, uint32_t resource) {
  const uint32_t v = obj + list;
  uint32_t first = L32(b, v + 4), last = L32(b, v + 8);
  if (last + kPartBytes > L32(b, v + 12) || !first) {
    const uint32_t used = last - first, room = std::max(used * 2, 4 * kPartBytes);
    const uint32_t block = Allocate(ctx, b, room);
    if (!block) return;
    if (used) std::memmove(GuestAt(b, block), GuestAt(b, first), used);
    Free(ctx, b, first);
    first = block, last = block + used;
    S32(b, v + 4, first);
    S32(b, v + 12, block + room);
  }
  std::memset(GuestAt(b, last), 0, kPartBytes);
  S32(b, last + kPartAnim, anim);
  S32(b, last + kPartColour, 0xFFFFFFFFu);
  SF(b, last + 16, 1);
  S32(b, last + 24, 3);
  S8(b, last + kPartVisible, 1);
  S8(b, last + kPartPackage, 1);    // its file is in the record's package
  S8(b, last + kPartMode, mode);
  S8(b, last + 44, 1);
  SF(b, last + kPartScale, 1);
  SF(b, last + kPartScale + 4, 1);
  S32(b, last + 88, resource);
  S16(b, last + 104, 0xFFFF);       // no hitbox frame
  S32(b, v + 8, last + kPartBytes);
}

// Room on the game's stack for what a call takes by address
struct Frame {
  PPCContext& ctx;
  const PPCRegister r1;
  uint32_t at;
  Frame(PPCContext& c, uint8_t* b) : ctx(c), r1(c.r1) {
    const uint32_t sp = (r1.u32 - 0x100) & ~15u;
    S32(b, sp, r1.u32);
    ctx.r1.u64 = sp;
    at = sp + 0x80;
  }
  ~Frame() { ctx.r1 = r1; }
  Frame(const Frame&) = delete;
  Frame& operator=(const Frame&) = delete;
};

// A record at the end of a list the game empties, grown by the game's allocator; false: no memory
inline bool Push(PPCContext& ctx, uint8_t* b, uint32_t v, const uint32_t* words, uint32_t count) {
  const uint32_t bytes = 4 * count;
  uint32_t first = L32(b, v + 4), last = L32(b, v + 8);
  if (!first || last + bytes > L32(b, v + 12)) {
    const uint32_t used = first ? last - first : 0, room = std::max(used * 2, 4 * bytes), block = Allocate(ctx, b, room);
    if (!block) return false;
    if (used) std::memmove(GuestAt(b, block), GuestAt(b, first), used);
    Free(ctx, b, first);
    last = block + used;
    S32(b, v + 4, block);
    S32(b, v + 12, block + room);
  }
  for (uint32_t i = 0; i < count; ++i) S32(b, last + 4 * i, words[i]);
  S32(b, v + 8, last + bytes);
  return true;
}

inline void FreeVector(PPCContext& ctx, uint8_t* b, uint32_t v) {
  const uint32_t first = L32(b, v + 4);
  for (uint32_t o = 4; o <= 12; o += 4) S32(b, v + o, 0);
  Free(ctx, b, first);
}
inline void FreeParts(PPCContext& ctx, uint8_t* b, uint32_t v) {
  const uint32_t first = L32(b, v + 4), last = L32(b, v + 8);
  for (uint32_t p = first; p != last; p += kPartBytes) FreeVector(ctx, b, p + kPartHitboxes);
  FreeVector(ctx, b, v);
}

}  // namespace hod::scriptenemy::guest
