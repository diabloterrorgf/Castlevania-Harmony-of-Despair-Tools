// openhod: the online position history, wide (OPENHOD_NETPOS_DESIGN.md §1.6).
//
// Stock keeps two kinds of history in the trail object G = [0x8291D95C] (inv_history.md §0): the local player's
// positions (a std::deque<u32> at G+56, one packed word every >64 ms, cut to 60, sub_82479998 0x8247AB3C-0x8247ABAC)
// and one deque per remote member slot S = G+148+112 i (i < 6, deque at S+80, filled by sub_82441158 from the
// trail of each received record). Each word is two u16 tenths, so a history position past 6553.6 px wraps.
//
// The fork keeps these samples here instead, as NetPos (two s32 tenths), in fixed rings of 60: one local ring and
// one per member slot index. They are the store of record: the ported tail send (sub_82441038), tail receive
// (sub_82441158), history read (sub_82440B70) and reset (sub_82440F78) use only the rings. The guest deques stay
// (the generic deque code is not changed); the local one is still pushed by the guest code after the packer and
// nothing reads it, the remote ones stay empty.
//
// The rings belong to one G object: every call names it, and a different G than the last one starts from empty
// rings (sub_82440F78 clears them on the stage leave anyway, before the game frees G in sub_8247C4E0).
//
// Threads: the local ring is written and read on the game's online update (sub_82479998, sub_8243F738) and read by
// the enemies' target picks (sub_82440B70's 23 callers); the remote rings are written by the receive (sub_82440108
// -> sub_82441158), which stock guards with the slot's critical section. One mutex guards all rings; it is held only
// for the copy in or out, never across a call into game code.
#pragma once

#include <array>
#include <cstdint>
#include <cstring>

#include <rex/ppc/context.h>
#include <rex/ppc/recompiled_code.h>

#include "netpos.h"

namespace hod::net {

// ---- guest memory as the generated code reads it (big-endian; addresses from 0xE0000000 carry the physical host
// offset when the build has one, as REX_RAW_ADDR in harmonyrecomp_pch.h)
namespace guest {
inline uint8_t* At(uint8_t* base, uint32_t a) {
#if defined(REX_PHYSICAL_OFFSET_IN_CODE) && REX_PHYSICAL_OFFSET_IN_CODE
  return base + a + (a >= 0xE0000000u ? 0x1000u : 0u);
#else
  return base + a;
#endif
}
inline uint8_t L8(uint8_t* b, uint32_t a) { return *reinterpret_cast<volatile uint8_t*>(At(b, a)); }
inline uint16_t L16(uint8_t* b, uint32_t a) {
  return __builtin_bswap16(*reinterpret_cast<volatile uint16_t*>(At(b, a)));
}
inline uint32_t L32(uint8_t* b, uint32_t a) {
  return __builtin_bswap32(*reinterpret_cast<volatile uint32_t*>(At(b, a)));
}
inline uint64_t L64(uint8_t* b, uint32_t a) {
  return __builtin_bswap64(*reinterpret_cast<volatile uint64_t*>(At(b, a)));
}
inline float LF(uint8_t* b, uint32_t a) {
  const uint32_t u = L32(b, a);
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}
inline void S8(uint8_t* b, uint32_t a, uint8_t v) { *reinterpret_cast<volatile uint8_t*>(At(b, a)) = v; }
inline void S16(uint8_t* b, uint32_t a, uint16_t v) {
  *reinterpret_cast<volatile uint16_t*>(At(b, a)) = __builtin_bswap16(v);
}
inline void S32(uint8_t* b, uint32_t a, uint32_t v) {
  *reinterpret_cast<volatile uint32_t*>(At(b, a)) = __builtin_bswap32(v);
}
inline void S64(uint8_t* b, uint32_t a, uint64_t v) {
  *reinterpret_cast<volatile uint64_t*>(At(b, a)) = __builtin_bswap64(v);
}
inline void SF(uint8_t* b, uint32_t a, float f) {
  uint32_t u;
  std::memcpy(&u, &f, 4);
  S32(b, a, u);
}
// A NetPos in guest memory (wire form: big-endian s32 x then y).
inline NetPos LoadPos(uint8_t* b, uint32_t a) { return Load(At(b, a)); }
inline void StorePos(uint8_t* b, uint32_t a, NetPos v) { Store(At(b, a), v); }
}  // namespace guest

namespace history {

// The game's trail object pointer (lis -32110 / -9892).
inline constexpr uint32_t kOwnerPtr = 0x8291D95C;
// Samples per ring: the stock deques are cut back to 60 after each push (0x8247AB5C, 0x82441204).
inline constexpr uint32_t kCapacity = 60;
// Member slots in G (8243F528 makes 6; the count at G+820 never passes 6, 82441280).
inline constexpr uint32_t kSlots = 6;

// A ring of the newest kCapacity samples.
class Ring {
 public:
  // Appends v as the newest sample; past kCapacity the oldest goes (the stock push + pop_front).
  void Push(NetPos v) {
    if (size_ < kCapacity) {
      buf_[(head_ + size_) % kCapacity] = v;
      ++size_;
    } else {
      buf_[head_] = v;
      head_ = (head_ + 1) % kCapacity;
    }
  }
  uint32_t Size() const { return size_; }
  // The i-th newest sample (0 = newest); i < Size().
  NetPos FromNewest(uint32_t i) const { return buf_[(head_ + size_ - 1 - i) % kCapacity]; }
  void Clear() {
    head_ = 0;
    size_ = 0;
  }

 private:
  std::array<NetPos, kCapacity> buf_{};
  uint32_t head_ = 0;  // the oldest sample
  uint32_t size_ = 0;
};

// Every function names the owner G; a G other than the last one starts from empty rings.
void Reset(uint32_t g);                                 // sub_82440F78: all rings empty
void PushLocal(uint32_t g, NetPos v);                   // one local sample
void PushRemote(uint32_t g, uint32_t slot, NetPos v);   // one received sample for member slot `slot` (< kSlots)
Ring Local(uint32_t g);                                 // a copy of the local ring
Ring Remote(uint32_t g, uint32_t slot);                 // a copy of a member slot's ring (empty for slot >= kSlots)

}  // namespace history
}  // namespace hod::net

// The local sample, called in place of the packer at 0x8247AB44 in sub_82479998 (`[[call_redirect]] {function =
// 0x82479998, callee = 0x8243F648, target = "HodNetHistory_SampleLocal"}`), with the packer's ABI: r3 = out (one u32),
// r4 = in (two f32, x then y). It pushes the wide sample into the local ring of G = [0x8291D95C] and writes the stock
// packed word to out, exactly as sub_8243F648 would (hod::net::Pack16). The rest of that block stays the game's: it
// pushes the word into the guest deque at G+56 (unread now), cuts it to 60, and keeps G+88 (time of the newest sample)
// and G+96 (samples not yet sent), which the ported tail send reads.
extern "C" void HodNetHistory_SampleLocal(PPCContext& __restrict ctx, uint8_t* base);
