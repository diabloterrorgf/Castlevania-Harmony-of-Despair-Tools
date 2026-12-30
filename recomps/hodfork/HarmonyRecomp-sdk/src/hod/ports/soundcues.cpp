// openhod: any number of sounds at once (soundcues.h). Hooks around the sound engine's functions, read from the generated
// code of title update 2; each runs the game's own, inside the game's mutex (which its owner may take again).
//
// HOD_PORT_TEST builds the file for the test: the hooks are port_sub_X, and the test routes sub_X to them or to the
// game's originals.
#include "soundcues.h"

#include <array>
#include <cstdio>
#include <cstring>
#include <deque>
#include <string>

#include <rex/memory/mapped_ptr.h>
#include <rex/ppc/context.h>
#include <rex/ppc/recompiled_code.h>

#if defined(HOD_PORT_TEST)
#define PORT_FUNC(name) extern "C" REX_FUNC(port_##name)
#define PORT_LOG(...) (std::printf("log: "), std::printf(__VA_ARGS__), std::printf("\n"))
#else
#include <rex/logging/log_category.h>
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#define PORT_LOG(...) REXLOG_INFO("{}", Fmt(__VA_ARGS__))
#endif

extern "C" REX_FUNC(sub_82657AA8);  // wait for a handle (r3, r4 = -1: no time limit)
extern "C" REX_FUNC(sub_82657AB0);  // release a mutex (r3)
extern "C" REX_FUNC(sub_826559D0);  // XPhysicalAlloc's wrapper (as soundheap.cpp calls it)
extern "C" REX_FUNC(sub_825CD040);  // sets slot r3 up as free
extern "C" REX_FUNC(__imp__sub_825CE970);
extern "C" REX_FUNC(__imp__sub_825CCDE0);
extern "C" REX_FUNC(__imp__sub_825CD368);
extern "C" REX_FUNC(__imp__sub_825921F0);

namespace hod::soundcues {

namespace {

#if !defined(HOD_PORT_TEST)
template <typename... A>
std::string Fmt(const char* f, A... a) {
  char buf[256];
  std::snprintf(buf, sizeof buf, f, a...);
  return buf;
}
#endif

inline uint8_t* P(uint8_t* b, uint32_t a) { return rex::memory::GuestPtr<uint8_t*>(b, a); }
inline uint32_t L(uint8_t* b, uint32_t a) {
  return __builtin_bswap32(*reinterpret_cast<volatile uint32_t*>(P(b, a)));
}
inline void S(uint8_t* b, uint32_t a, uint32_t v) {
  *reinterpret_cast<volatile uint32_t*>(P(b, a)) = __builtin_bswap32(v);
}

// Both only under the ring's mutex.
using Order = std::array<uint8_t, kOrderBytes>;
std::deque<Order> g_waiting;  // the orders the ring has no place for, oldest first
uint32_t g_in_ring = 0;       // written since the engine last emptied it

// Holds one of the game's mutexes; r3 is as it was before each of the two calls.
class Locked {
 public:
  Locked(PPCContext& ctx, uint8_t* base, uint32_t mutex) : ctx_(ctx), base_(base), mutex_(mutex) {
    const uint64_t r3 = ctx.r3.u64, r4 = ctx.r4.u64;
    ctx.r3.u64 = L(base, mutex);
    ctx.r4.s64 = -1;
    sub_82657AA8(ctx, base);
    ctx.r3.u64 = r3;
    ctx.r4.u64 = r4;
  }
  ~Locked() {
    const uint64_t r3 = ctx_.r3.u64;
    ctx_.r3.u64 = L(base_, mutex_);
    sub_82657AB0(ctx_, base_);
    ctx_.r3.u64 = r3;
  }
  Locked(const Locked&) = delete;
  Locked& operator=(const Locked&) = delete;

 private:
  PPCContext& ctx_;
  uint8_t* base_;
  uint32_t mutex_;
};

bool SlotFree(uint8_t* b) {
  const uint32_t at = L(b, kSlots), n = L(b, kSlotCount);
  for (uint32_t i = 0; i < n; ++i)
    if (L(b, at + i * kSlotBytes) == 0) return true;
  return false;
}

// Every slot is taken: an array twice as big. The old one stays as it was, for a reader that holds its address.
void Grow(PPCContext& ctx, uint8_t* base) {
  const uint32_t old = L(base, kSlots), n = L(base, kSlotCount);
  if (old == 0 || n == 0 || n >= kMostSlots) return;
  const uint32_t more = n * 2 < kMostSlots ? n * 2 : kMostSlots;
  ctx.r3.u64 = more * kSlotBytes;
  ctx.r4.s64 = -1;
  ctx.r5.u64 = 2048;  // (the alignment the game passes for its sound heap)
  ctx.r6.u64 = 4;     // (read and write)
  sub_826559D0(ctx, base);
  const uint32_t at = ctx.r3.u32;
  if (at == 0) {
    PORT_LOG("openhod: sounds: no memory for more than %u at once: one isn't played", n);
    return;
  }
  std::memcpy(P(base, at), P(base, old), n * kSlotBytes);
  std::memset(P(base, at + n * kSlotBytes), 0, (more - n) * kSlotBytes);
  __atomic_thread_fence(__ATOMIC_SEQ_CST);
  S(base, kSlots, at);
  for (uint32_t i = n; i < more; ++i) {
    ctx.r3.u64 = i;
    sub_825CD040(ctx, base);
  }
  __atomic_thread_fence(__ATOMIC_SEQ_CST);
  S(base, kSlotCount, more);
  PORT_LOG("openhod: sounds: room for %u at once", more);
}

// The ring is empty (nothing under the engine's step gives an order): the next orders go in from its first place on, the
// ones that waited first. The engine always starts at the first place, so it takes them in their order. In the game the
// writing went on where it was: of a play over the ring's end the start came last, and its distance was lost.
void Refill(uint8_t* b) {
  const uint32_t ring = L(b, kRing);
  while (g_in_ring < kRingOrders && !g_waiting.empty()) {
    std::memcpy(P(b, ring + g_in_ring++ * kOrderBytes), g_waiting.front().data(), kOrderBytes);
    g_waiting.pop_front();
  }
  S(b, kWrite, g_in_ring % kRingOrders);
}

}  // namespace

uint32_t WaitingOutsideRing() { return static_cast<uint32_t>(g_waiting.size()); }

void NewLaunch() {
  g_waiting.clear();
  g_in_ring = 0;
}

}  // namespace hod::soundcues

using namespace hod::soundcues;

// sub_825CE970(name): takes a slot for a play. Its handle, or -1.
PORT_FUNC(sub_825CE970) {
  Locked lock(ctx, base, kSlotMutex);
  if (!SlotFree(base)) {
    const uint64_t name = ctx.r3.u64;
    Grow(ctx, base);
    ctx.r3.u64 = name;
  }
  __imp__sub_825CE970(ctx, base);
}

// sub_825CCDE0(order): copies an order into the ring. Always 0.
PORT_FUNC(sub_825CCDE0) {
  Locked lock(ctx, base, kRingMutex);
  if (g_waiting.empty() && g_in_ring < kRingOrders) {
    ++g_in_ring;
    __imp__sub_825CCDE0(ctx, base);
    return;
  }
  if (g_waiting.empty()) PORT_LOG("openhod: sounds: more than %u orders in one step: the rest wait", kRingOrders);
  std::memcpy(g_waiting.emplace_back().data(), P(base, ctx.r3.u32), kOrderBytes);
  ctx.r3.u64 = 0;
}

// sub_825CD368(): the engine's step, every 16 ms on its own thread: every order in the ring, then every playing sound.
PORT_FUNC(sub_825CD368) {
  Locked lock(ctx, base, kRingMutex);
  __imp__sub_825CD368(ctx, base);
  g_in_ring = 0;
  Refill(base);
}

// sub_825921F0(): forgets every sound and order (the bank loader, with a bank going).
PORT_FUNC(sub_825921F0) {
  Locked lock(ctx, base, kRingMutex);
  __imp__sub_825921F0(ctx, base);
  g_waiting.clear();
  g_in_ring = 0;
  Refill(base);
}
