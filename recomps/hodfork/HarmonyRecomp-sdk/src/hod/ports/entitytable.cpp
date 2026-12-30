// openhod: the game's entity handle table grows in place (entitytable.h).
#include "entitytable.h"

#include <algorithm>
#include <atomic>

#include "port_common.h"

using hod::port::L32;
using hod::port::L8;
using hod::port::S32;

namespace hod::entitytable {

namespace {
std::atomic<uint32_t> g_high{kStockRows}, g_live{0};
std::atomic<bool> g_grew_logged{false};

void DefaultFull(uint32_t rows) {
#if defined(HOD_PORT_TEST)
  PORT_LOG("openhod: entity table full: %u rows in use", rows);
  std::abort();
#else
  REX_CAT_FATAL(::rex::log::core,
                "openhod: entity table full: all {} rows in use (more live game objects than the table holds)", rows);
#endif
}
std::atomic<FullHandler> g_full{&DefaultFull};
}  // namespace

uint32_t Rows(uint8_t* base, uint32_t mgr) { return (L32(base, mgr + kEnd) - L32(base, mgr + kBegin)) / kRow; }
uint32_t CapacityRows(uint8_t* base, uint32_t mgr) { return (L32(base, mgr + kCap) - L32(base, mgr + kBegin)) / kRow; }
uint32_t LiveRows() { return g_live.load(std::memory_order_relaxed); }
uint32_t FreeRows() {
  const uint32_t live = LiveRows();
  return live < kMaxRows - 1 ? kMaxRows - 1 - live : 0;
}
uint32_t HighWater() { return g_high.load(std::memory_order_relaxed); }
void SetFullHandler(FullHandler h) { g_full.store(h ? h : &DefaultFull); }
void Full(uint32_t rows) { g_full.load()(rows); }

bool Grow(uint8_t* base, uint32_t mgr) {
  const uint32_t head = L32(base, mgr + kHead);
  if (head != 0 && L32(base, head + kRowNext) != 0) return true;  // (more than one free row: nothing to do)
  const uint32_t end = L32(base, mgr + kEnd);
  const uint32_t rows = Rows(base, mgr);
  const uint32_t limit = std::min(CapacityRows(base, mgr), kMaxRows);
  if (rows >= limit) return false;
  const uint32_t n = std::min(kChunkRows, limit - rows);
  for (uint32_t j = 0; j < n; j++) {
    const uint32_t row = end + j * kRow;
    S32(base, row + 0, rows + j);  // handle: generation 0, the row's index
    S32(base, row + 4, 0);
    S32(base, row + 8, 0);
    S32(base, row + kRowNext, j + 1 < n ? row + kRow : 0);
  }
  const uint32_t last = end + (n - 1) * kRow;
  if (head == 0)
    S32(base, mgr + kHead, end);  // (an empty list: its tail names a row already taken)
  else
    S32(base, L32(base, mgr + kTail) + kRowNext, end);  // (the head is the tail: the last free row)
  S32(base, mgr + kTail, last);
  std::atomic_thread_fence(std::memory_order_release);  // (rows written before `end` names them)
  S32(base, mgr + kEnd, end + n * kRow);
  const uint32_t now = rows + n;
  uint32_t hw = g_high.load(std::memory_order_relaxed);
  while (now > hw && !g_high.compare_exchange_weak(hw, now, std::memory_order_relaxed)) {
  }
  if (!g_grew_logged.exchange(true))
    PORT_LOG("openhod: entity table: grew past %u rows (reserve %u)", rows, CapacityRows(base, mgr));
  return true;
}

}  // namespace hod::entitytable

namespace et = hod::entitytable;

extern "C" REX_FUNC(__imp__sub_825BE978);
extern "C" REX_FUNC(__imp__sub_825BEAE8);
extern "C" REX_FUNC(__imp__sub_825BE380);
extern "C" REX_FUNC(sub_825BF988);
extern "C" REX_FUNC(__imp__RtlEnterCriticalSection);
extern "C" REX_FUNC(__imp__RtlLeaveCriticalSection);

// sub_825BE978(mgr): the handle table's reset (the manager's constructor at boot, each stage's start). The capacity
// reserved first (once: the vector's own insert of zero rows, which the game's reset then cuts back to 4096 keeping
// the capacity), then the game's reset.
PORT_FUNC(sub_825BE978) {
  const uint64_t lr = ctx.lr;
  const uint32_t mgr = ctx.r3.u32;
  if (et::CapacityRows(base, mgr) < et::kMaxRows) {
    const uint32_t rows = et::Rows(base, mgr);
    const uint32_t frame = ctx.r1.u32 - 128;  // stwu r1,-128(r1), as the game's reset; the zero row at +80
    S32(base, frame, ctx.r1.u32);
    ctx.r1.u64 = frame;
    for (uint32_t k = 0; k < 16; k += 4) S32(base, frame + 80 + k, 0);
    ctx.r3.u64 = mgr + et::kVec;
    ctx.r4.u64 = L32(base, mgr + et::kEnd);
    ctx.r5.u64 = et::kMaxRows - rows;
    ctx.r6.u64 = frame + 80;
    ctx.lr = 0x825BE9E8;
    sub_825BF988(ctx, base);
    ctx.r1.u64 = frame + 128;
    PORT_LOG("openhod: entity table: %u rows reserved (the game's %u), %u live at the reset", et::CapacityRows(base, mgr),
             et::kStockRows, rows);
  }
  et::g_live.store(0, std::memory_order_relaxed);  // (every object is gone before a reset)
  ctx.r3.u64 = mgr;
  ctx.lr = lr;
  __imp__sub_825BE978(ctx, base);
}

// sub_825BEAE8(mgr) -> handle: takes a free row. Under the manager's lock (taken when +164 is set; critical sections are
// recursive, so the game's take inside takes it again): rows appended first when the head is the last free row, then
// the game's take.
PORT_FUNC(sub_825BEAE8) {
  const uint64_t lr = ctx.lr;
  const uint32_t mgr = ctx.r3.u32;
  const bool locked = L8(base, mgr + et::kLocked) != 0;
  const uint32_t frame = ctx.r1.u32 - 112;
  S32(base, frame, ctx.r1.u32);
  ctx.r1.u64 = frame;
  if (locked) {
    ctx.r3.u64 = mgr + et::kCs;
    ctx.lr = 0x825BEB18;
    __imp__RtlEnterCriticalSection(ctx, base);
  }
  if (!et::Grow(base, mgr)) et::Full(et::Rows(base, mgr));
  ctx.r3.u64 = mgr;
  ctx.lr = lr;
  __imp__sub_825BEAE8(ctx, base);
  et::g_live.fetch_add(1, std::memory_order_relaxed);
  if (locked) {
    const uint64_t handle = ctx.r3.u64;
    ctx.r3.u64 = mgr + et::kCs;
    ctx.lr = 0x825BEB44;
    __imp__RtlLeaveCriticalSection(ctx, base);
    ctx.r3.u64 = handle;
  }
  ctx.r1.u64 = frame + 112;
  ctx.lr = lr;
}

// sub_825BE380(mgr, handle): gives a row back (the game's code); counted.
PORT_FUNC(sub_825BE380) {
  uint32_t live = et::g_live.load(std::memory_order_relaxed);
  while (live != 0 && !et::g_live.compare_exchange_weak(live, live - 1, std::memory_order_relaxed)) {
  }
  __imp__sub_825BE380(ctx, base);
}
