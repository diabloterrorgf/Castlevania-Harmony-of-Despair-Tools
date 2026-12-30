// openhod: the entity handle table's ports (src/hod/ports/entitytable.cpp) against the game's generated originals
// (gen/entitytable.inc: the reset sub_825BE978, the take sub_825BEAE8, the vector insert sub_825BF988), and the growth.
//
// The parent allocator (sub_825FC4B0 / sub_825FC588) is a bump pool; the critical section calls count their depth. The
// give-back is a copy of sub_825BE380's last part (the row freed, its generation bumped, appended at the tail), written
// out here: its first part (the manager's map cleanup) needs objects this test doesn't make.
#include "gen_harness.h"

#include <set>
#include <vector>

#include "../ports/entitytable.h"

void HodHook_entity_alloc(PPCRegister& r31);
extern "C" REX_FUNC(__imp__RtlEnterCriticalSection);
extern "C" REX_FUNC(__imp__RtlLeaveCriticalSection);
extern "C" REX_FUNC(sub_82226B70);
extern "C" REX_FUNC(sub_822269F0);
extern "C" REX_FUNC(sub_82227110);
extern "C" REX_FUNC(sub_82227048);
extern "C" REX_FUNC(sub_82371AF8);
extern "C" REX_FUNC(sub_825FC4B0);
extern "C" REX_FUNC(sub_825FC588);

#include "gen/entitytable.inc"

// the ports (entitytable.cpp built with HOD_PORT_TEST)
extern "C" REX_FUNC(sub_825BE978);
extern "C" REX_FUNC(sub_825BEAE8);

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace et = hod::entitytable;

namespace {

constexpr u32 kGlobals = 0x828F0000, kGlobalsSize = 0x10000;  // the heap table 0x828F5778 (+32: heap A, a token)
constexpr u32 kMgr = 0x828F8000;
constexpr u32 kHeapA = 0x12345678;
constexpr u32 kPool = 0x50000000, kPoolSize = 0x02000000;
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000;

struct World {
  GuestMem m;
  u32 pool_next = kPool;
  std::vector<u32> allocs, frees;
  int cs_depth = 0, cs_max = 0, cs_enters = 0;
  u32 hook_calls = 0;
  World() {
    m.Map(kGlobals, kGlobalsSize);
    m.Map(kPool, kPoolSize);
    m.Map(kStack, kStackSize);
    m.W32(0x828F5778 + 32, kHeapA);
  }
  u8* base() { return m.base(); }
  u32 R(u32 a) { return m.R32(a); }
};
World* g_w = nullptr;
int g_full_calls = 0;
u32 g_full_rows = 0;
void TestFull(u32 rows) {
  ++g_full_calls;
  g_full_rows = rows;
}

}  // namespace

void HodHook_entity_alloc(PPCRegister&) { ++g_w->hook_calls; }
extern "C" REX_FUNC(__imp__RtlEnterCriticalSection) {
  EXPECT(ctx.r3.u32 == kMgr + 136, "enter on %08X", ctx.r3.u32);
  ++g_w->cs_enters;
  g_w->cs_max = std::max(g_w->cs_max, ++g_w->cs_depth);
}
extern "C" REX_FUNC(__imp__RtlLeaveCriticalSection) {
  EXPECT(ctx.r3.u32 == kMgr + 136, "leave on %08X", ctx.r3.u32);
  EXPECT(g_w->cs_depth > 0, "leave without enter");
  --g_w->cs_depth;
}
#define TRAP_FAKE(n)                                    \
  extern "C" REX_FUNC(n) {                              \
    std::printf("FAIL: %s (a length error)\n", #n);     \
    std::fflush(stdout);                                \
    std::abort();                                       \
  }
TRAP_FAKE(sub_82226B70)
TRAP_FAKE(sub_822269F0)
TRAP_FAKE(sub_82227110)
TRAP_FAKE(sub_82227048)
TRAP_FAKE(sub_82371AF8)
extern "C" REX_FUNC(sub_825FC4B0) {  // alloc(heap, size, align)
  EXPECT(ctx.r3.u32 == kHeapA, "a block from heap %08X", ctx.r3.u32);
  const u32 p = (g_w->pool_next + 15) & ~15u;
  EXPECT(static_cast<u64>(p) + ctx.r4.u32 <= kPool + kPoolSize, "the fake pool is used up");
  g_w->pool_next = p + ctx.r4.u32;
  g_w->allocs.push_back(p);
  ctx.r3.u64 = p;
}
extern "C" REX_FUNC(sub_825FC588) { g_w->frees.push_back(ctx.r3.u32); }

// the game's own originals, for the port's __imp__ calls
extern "C" REX_FUNC(__imp__sub_825BE978) { gen_sub_825BE978(ctx, base); }
extern "C" REX_FUNC(__imp__sub_825BEAE8) { gen_sub_825BEAE8(ctx, base); }
extern "C" REX_FUNC(__imp__sub_825BE380) {}
extern "C" REX_FUNC(sub_825BE380);
extern "C" REX_FUNC(sub_825BF988) { gen_sub_825BF988(ctx, base); }

namespace {

void Call(World& w, void (*f)(PPCContext&, u8*), u32 r3, u32* out = nullptr) {
  PPCContext c = NewContext(kStack + kStackSize - 0x100);
  c.r3.u64 = r3;
  c.r30.u64 = 0x3030;
  c.r31.u64 = 0x3131;
  c.lr = 0x82FFFF00;
  const u32 sp = c.r1.u32;
  f(c, w.base());
  EXPECT(c.r1.u32 == sp, "the stack pointer moved (%08X, was %08X)", c.r1.u32, sp);
  EXPECT(c.r30.u64 == 0x3030 && c.r31.u64 == 0x3131, "r30/r31 not kept");
  if (out) *out = c.r3.u32;
}
u32 Take(World& w, bool port) {
  u32 h = 0;
  Call(w, port ? sub_825BEAE8 : gen_sub_825BEAE8, kMgr, &h);
  return h;
}
void Reset(World& w, bool port) { Call(w, port ? sub_825BE978 : gen_sub_825BE978, kMgr); }

// sub_825BE380's last part: row h & 0xFFFF freed (generation + 1), appended at the tail
void GiveBack(World& w, u32 h) {
  const u32 row = w.R(kMgr + et::kBegin) + (h & 0xFFFF) * 16;
  w.m.W32(row + 4, 0);
  w.m.W32(row + 12, 0);
  w.m.W32(row + 0, (((h & 0xFFFF0000u) + 0x10000u) & 0xFFFF0000u) | (h & 0xFFFF));
  w.m.W32(w.R(kMgr + et::kTail) + 12, row);
  w.m.W32(kMgr + et::kTail, row);
}
u32 FreeCount(World& w) {
  u32 n = 0;
  for (u32 r = w.R(kMgr + et::kHead); r && n < 0x20000; r = w.R(r + 12)) n++;
  return n;
}

}  // namespace

int main() {
  et::SetFullHandler(&TestFull);
  // ---- the stock order: the game's reset and 4095 takes
  std::vector<u32> stock;
  {
    World w;
    g_w = &w;
    w.m.W8(kMgr + et::kLocked, 1);
    Reset(w, false);
    EXPECT(et::Rows(w.base(), kMgr) == 4096, "stock reset: %u rows", et::Rows(w.base(), kMgr));
    for (int i = 0; i < 4095; i++) stock.push_back(Take(w, false));
    EXPECT(w.R(kMgr + et::kHead) == 0, "stock: the list is empty after 4095 takes");
  }
  // ---- the ports: reserve at the constructor's reset, 5000 takes
  {
    World w;
    g_w = &w;
    w.m.W8(kMgr + et::kLocked, 1);
    Reset(w, true);
    EXPECT(w.allocs.size() == 1, "one block at the first reset (%zu)", w.allocs.size());
    EXPECT(et::CapacityRows(w.base(), kMgr) == et::kMaxRows, "capacity %u rows",
           et::CapacityRows(w.base(), kMgr));
    EXPECT(et::Rows(w.base(), kMgr) == 4096, "port reset: %u rows", et::Rows(w.base(), kMgr));
    EXPECT(FreeCount(w) == 4095, "port reset: %u free rows", FreeCount(w));
    const u32 begin = w.R(kMgr + et::kBegin);
    std::vector<u32> got;
    std::set<u32> distinct;
    bool order = true, moved = false;
    for (int i = 0; i < 5000; i++) {
      const u32 h = Take(w, true);
      got.push_back(h);
      distinct.insert(h);
      if (i < 4095 && h != stock[i]) order = false;
      if (w.R(kMgr + et::kBegin) != begin) moved = true;
      EXPECT(w.R(kMgr + et::kHead) != 0, "take %d emptied the list", i);
    }
    EXPECT(order, "rows 1..4095 come out in the stock order");
    EXPECT(!moved, "the table never moved");
    EXPECT(distinct.size() == 5000, "5000 distinct handles (%zu)", distinct.size());
    bool idx = true;
    for (int i = 4095; i < 5000; i++) idx = idx && got[i] == u32(i + 1);
    EXPECT(idx, "rows 4096+ get handle = index (generation 0)");
    EXPECT(et::Rows(w.base(), kMgr) == 4096 + 4 * et::kChunkRows, "rows grew in chunks: %u", et::Rows(w.base(), kMgr));
    EXPECT(w.cs_depth == 0 && w.cs_max == 2, "the lock taken and left (depth %d, max %d)", w.cs_depth, w.cs_max);
    EXPECT(w.hook_calls == 5000, "the entity_alloc hook ran on every take (%u)", w.hook_calls);
    EXPECT(w.allocs.size() == 1 && w.frees.empty(), "no allocation after the reserve");
    // every handle's row names it (the 16-bit decode of the game's readers)
    bool rows_ok = true;
    for (u32 h : got) rows_ok = rows_ok && w.R(begin + (h & 0xFFFF) * 16) == h;
    EXPECT(rows_ok, "each handle's row holds it");
    EXPECT(et::LiveRows() == 5000 && et::FreeRows() == et::kMaxRows - 1 - 5000, "live %u, free %u", et::LiveRows(),
           et::FreeRows());
    Call(w, sub_825BE380, kMgr);
    EXPECT(et::LiveRows() == 4999, "a give-back is counted (%u)", et::LiveRows());
    // free + retake across a chunk boundary
    GiveBack(w, got[4200]);
    GiveBack(w, got[10]);
    const u32 free_before = FreeCount(w);
    for (u32 k = 0; k < free_before - 1; k++) Take(w, true);
    const u32 again = Take(w, true);  // (head was the last free row: a chunk appended first)
    EXPECT(w.R(kMgr + et::kHead) != 0, "the list never empties");
    EXPECT(again != 0 && w.R(begin + (again & 0xFFFF) * 16) == again, "a retaken row names its handle");
    bool regen = false;
    for (u32 r = 0; r < et::Rows(w.base(), kMgr); r++) regen = regen || w.R(begin + r * 16) == (0x10000u | (got[4200] & 0xFFFF));
    EXPECT(regen, "the freed row 4201 came back with generation 1");
    // the stage's reset: back to 4096 rows, capacity kept, the stock free list
    const u32 cap = et::CapacityRows(w.base(), kMgr);
    Reset(w, true);
    EXPECT(et::Rows(w.base(), kMgr) == 4096 && et::CapacityRows(w.base(), kMgr) == cap, "reset: 4096 rows, capacity kept");
    EXPECT(w.R(kMgr + et::kBegin) == begin && w.allocs.size() == 1, "reset: same block, no allocation");
    bool order2 = true;
    for (int i = 0; i < 4095; i++) order2 = order2 && Take(w, true) == stock[i];
    EXPECT(order2, "after the reset: the stock handles again");
    // the reserve used up: the full handler, never an empty list
    g_full_calls = 0;
    int taken = 0;
    while (g_full_calls == 0 && taken < 70000) {
      Take(w, true);
      taken++;
    }
    EXPECT(et::FreeRows() == 0, "no row left (%u)", et::FreeRows());
    EXPECT(g_full_calls == 1 && g_full_rows == et::kMaxRows, "full at the reserve (%d calls, %u rows)", g_full_calls,
           g_full_rows);
    EXPECT(et::Rows(w.base(), kMgr) == et::kMaxRows && w.R(kMgr + et::kBegin) == begin,
           "rows stop at the reserve, the block never moved");
    EXPECT(et::HighWater() == et::kMaxRows, "high water %u", et::HighWater());
  }
  // ---- unlocked manager (+164 clear): no critical section
  {
    World w;
    g_w = &w;
    Reset(w, true);
    for (int i = 0; i < 4200; i++) Take(w, true);
    EXPECT(w.cs_enters == 0, "no lock when +164 is clear (%d)", w.cs_enters);
    EXPECT(et::Rows(w.base(), kMgr) == 4096 + et::kChunkRows, "unlocked: grew too");
  }
  std::printf("%s: entity table (%d failures)\n", g_fail ? "FAIL" : "PASS", g_fail);
  return g_fail ? 1 : 0;
}
