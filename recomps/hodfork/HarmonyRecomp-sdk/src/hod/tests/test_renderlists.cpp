// openhod: the render list ports (src/hod/ports/renderlists.cpp): the unlock sub_8261ADC8 against the game's generated
// original (gen/renderlists.inc), its capacity check, and the setup sub_82623F78's scaled config (the setup's body is
// the game's; here a fake records the sizes it is called with).
#include "gen_harness.h"

#include <vector>

#include "../ports/renderlists.h"
#include "../ports/filetable.h"
#include "../ports/texpool.h"

extern "C" REX_FUNC(sub_8262C210);
extern "C" REX_FUNC(sub_8261AC18);

#include "gen/renderlists.inc"

// the ports (renderlists.cpp built with HOD_PORT_TEST)
extern "C" REX_FUNC(sub_8261ADC8);
extern "C" REX_FUNC(sub_82623F78);

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace rl = hod::renderlists;

namespace {

constexpr u32 kGlobals = 0x8291C000, kGlobalsSize = 0x2000;  // the handle table's base pointer 0x8291CFCC
constexpr u32 kTable = 0x40000000, kTableSize = 0x100000;    // 32768 entries of 32 bytes
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000;

struct World {
  GuestMem m;
  std::vector<u32> unlocks, releases;  // sub_8262C210(memory object), sub_8261AC18(handle)
  World() {
    m.Map(kGlobals, kGlobalsSize);
    m.Map(kTable, kTableSize);
    m.Map(kStack, kStackSize);
    m.W32(rl::kTableGlobal, kTable);
  }
  u8* base() { return m.base(); }
  u32 R(u32 a) { return m.R32(a); }
  // a list entry as sub_8261A928 makes it: +0 handle, +4 capacity, +8 used, +24 the memory object
  u32 List(u32 handle, u32 cap, u32 used, u32 mem) {
    const u32 e = kTable + (handle & 0x7FFF) * 32;
    m.W32(e + 0, handle);
    m.W32(e + 4, cap);
    m.W32(e + 8, used);
    m.W32(e + 24, mem);
    return e;
  }
};
World* g_w = nullptr;

int g_over = 0;
u32 g_over_h = 0, g_over_used = 0, g_over_cap = 0;
void TestOverflow(u32 h, u32 used, u32 cap) {
  ++g_over;
  g_over_h = h;
  g_over_used = used;
  g_over_cap = cap;
}

u32 g_setup_calls = 0, g_setup_main = 0, g_setup_sub = 0, g_setup_count = 0, g_setup_arena = 0, g_setup_places = 0, g_setup_textures = 0;

}  // namespace

extern "C" REX_FUNC(sub_8262C210) { g_w->unlocks.push_back(ctx.r3.u32); }
extern "C" REX_FUNC(sub_8261AC18) { g_w->releases.push_back(ctx.r3.u32); }

// the game's originals for the ports' __imp__ calls: the unlock's generated body; the setup a fake that records the
// config it reads (+204 main, +208 sub, +216 count) and clobbers r3 as a real call may
extern "C" REX_FUNC(__imp__sub_8261ADC8) { gen_sub_8261ADC8(ctx, base); }
extern "C" REX_FUNC(__imp__sub_82623F78) {
  ++g_setup_calls;
  g_setup_main = g_w->R(ctx.r3.u32 + 204);
  g_setup_sub = g_w->R(ctx.r3.u32 + 208);
  g_setup_count = g_w->R(ctx.r3.u32 + 216);
  g_setup_arena = g_w->R(ctx.r3.u32 + 176);
  g_setup_places = g_w->R(ctx.r3.u32 + 0);
  g_setup_textures = g_w->R(ctx.r3.u32 + 24);
  ctx.r3.u64 = 0xDEAD;
}

namespace {

void Call(World& w, void (*f)(PPCContext&, u8*), u32 r3, u32 r4) {
  PPCContext c = NewContext(kStack + kStackSize - 0x100);
  c.r3.u64 = r3;
  c.r4.u64 = r4;
  c.r31.u64 = 0x3131;
  c.lr = 0x82FFFF00;
  const u32 sp = c.r1.u32;
  f(c, w.base());
  EXPECT(c.r1.u32 == sp, "the stack pointer moved (%08X, was %08X)", c.r1.u32, sp);
  EXPECT(c.r31.u64 == 0x3131, "r31 not kept");
}

// the port and the original on the same list: same entry, same calls
void Same(u32 handle, u32 cap, u32 used0, u32 r4, const char* what) {
  World a, b;
  a.List(handle, cap, used0, 0x5000);
  b.List(handle, cap, used0, 0x5000);
  g_w = &a;
  Call(a, sub_8261ADC8, handle, r4);
  g_w = &b;
  Call(b, gen_sub_8261ADC8, handle, r4);
  const u32 e = kTable + (handle & 0x7FFF) * 32;
  EXPECT(a.R(e + 8) == b.R(e + 8), "%s: used %u, the game's %u", what, a.R(e + 8), b.R(e + 8));
  EXPECT(a.unlocks == b.unlocks && a.releases == b.releases, "%s: the same unlock and release calls", what);
}

}  // namespace

int main() {
  rl::SetOverflowHandler(&TestOverflow);
  const u32 kMain = rl::kStockMain * rl::kScale, kSub = rl::kStockSub * rl::kSubScale;
  // ---- Scaled
  EXPECT(rl::Scaled(rl::kStockMain) == 0x200000 && rl::ScaledSub(rl::kStockSub) == 0x800000,
         "main x4: 2 MiB; sub x8: 8 MiB");
  EXPECT(rl::Scaled(0) == 0 && rl::Scaled(rl::kMaxBytes) == rl::kMaxBytes, "0 and huge sizes unchanged");
  EXPECT(rl::ScaledSub(0) == 0 && rl::ScaledSub(rl::kMaxBytes) == rl::kMaxBytes, "  (sub too)");
  EXPECT(rl::ScaledArena(rl::kStockArena) == 0x200000 && rl::ScaledArena(0) == 0, "frame scratch x2: 2 MiB");
  EXPECT(rl::Scaled(rl::kStockSub) != kSub, "  a sub-list size is not a main list size");
  // ---- the unlock: the game's behaviour on every list within its capacity
  Same(0x10000005, kSub, 0, 1234, "a frame sub-list");
  Same(0x10000006, kMain, 7, kMain, "a frame main list, exactly full");
  Same(0x10000007, 4096, 0, 100, "another list");
  Same(0x10000008, kSub, 55, 0, "used 0: not stored");
  Same(0, kSub, 0, 10, "handle 0");
  {  // a stale handle (the entry names another)
    World a, b;
    a.List(0x20000009, kSub, 0, 0x5000);
    b.List(0x20000009, kSub, 0, 0x5000);
    g_w = &a;
    Call(a, sub_8261ADC8, 0x10000009, 99);
    g_w = &b;
    Call(b, gen_sub_8261ADC8, 0x10000009, 99);
    EXPECT(a.R(kTable + 9 * 32 + 8) == 0 && b.R(kTable + 9 * 32 + 8) == 0, "stale: nothing stored");
    EXPECT(a.unlocks.empty() && b.unlocks.empty() && a.releases.empty(), "stale: no calls");
  }
  EXPECT(g_over == 0, "no overflow within capacity (%d)", g_over);
  // ---- overflow: a frame list stops the game (the handler), then the game's unlock as before
  {
    World w;
    g_w = &w;
    w.List(0x1000000A, kSub, 0, 0x5000);
    Call(w, sub_8261ADC8, 0x1000000A, kSub + 20);
    EXPECT(g_over == 1 && g_over_h == 0x1000000A && g_over_used == kSub + 20 && g_over_cap == kSub,
           "frame sub-list overflow: handler (%d, %08X, %u of %u)", g_over, g_over_h, g_over_used, g_over_cap);
    w.List(0x1000000B, kMain, 0, 0x5000);
    Call(w, sub_8261ADC8, 0x1000000B, kMain + 4);
    EXPECT(g_over == 2 && g_over_cap == kMain, "frame main list overflow: handler");
    w.List(0x1000000C, 4096, 0, 0x5000);
    Call(w, sub_8261ADC8, 0x1000000C, 5000);
    EXPECT(g_over == 2, "another list past its capacity: logged, no stop");
    EXPECT(w.R(kTable + 0xC * 32 + 8) == 5000, "  and still stored as the game does");
  }
  // ---- high-water marks: frame lists only
  {
    World w;
    g_w = &w;
    w.List(0x1000000D, kSub, 0, 0x5000);
    Call(w, sub_8261ADC8, 0x1000000D, rl::kStockSub + 64);
    Call(w, sub_8261ADC8, 0x1000000D, 300);
    w.List(0x1000000E, kMain, 0, 0x5000);
    Call(w, sub_8261ADC8, 0x1000000E, 777);
    w.List(0x1000000F, 4096, 0, 0x5000);
    Call(w, sub_8261ADC8, 0x1000000F, 4000);
    EXPECT(rl::HighWaterSub() == rl::kStockSub + 64, "sub high water %u", rl::HighWaterSub());
    EXPECT(rl::HighWaterMain() == kMain, "main high water %u (the exactly-full close above)", rl::HighWaterMain());
    EXPECT(rl::HighWaterSub() != 4000, "another list leaves the marks alone");
  }
  // ---- the setup: the game's setup sees the scaled sizes; the caller's config is put back
  {
    World w;
    g_w = &w;
    const u32 cfg = kStack + 0x100;  // the caller's frame (sub_825C6378: r1+80)
    w.m.W32(cfg + 0, 64);
    w.m.W32(cfg + 8, 1024);
    w.m.W32(cfg + 12, 1024);
    w.m.W32(cfg + 20, 1408);
    w.m.W32(cfg + 24, 2048);
    w.m.W32(cfg + 204, rl::kStockMain);
    w.m.W32(cfg + 208, rl::kStockSub);
    w.m.W32(cfg + 216, 4);
    w.m.W32(cfg + 176, rl::kStockArena);
    w.m.W32(cfg + 200, 0x200000);
    Call(w, sub_82623F78, cfg, 0);
    EXPECT(g_setup_calls == 1, "the game's setup once (%u)", g_setup_calls);
    EXPECT(g_setup_places == 64 + rl::kMoreLists && w.R(cfg) == 64, "more list handles (%u), put back", g_setup_places);
    EXPECT(g_setup_textures > 2048 + hod::filetable::kRecords && w.R(cfg + 24) == 2048,
           "more textures than the file table's files and the game's own (%u), put back", g_setup_textures);
    // the game sizes the memory objects' pool from these: the index of a handle has 15 bits
    EXPECT(g_setup_places + 1024 + 1024 + 4 * 1408 + g_setup_textures == 0x8000, "the memory objects use all of a handle's indexes");
    EXPECT(g_setup_main == 0x200000 && g_setup_sub == 0x800000 && g_setup_count == 4 && g_setup_arena == 0x200000,
           "the setup saw main %u, sub %u, count %u, scratch %u", g_setup_main, g_setup_sub, g_setup_count,
           g_setup_arena);
    EXPECT(w.R(cfg + 204) == rl::kStockMain && w.R(cfg + 208) == rl::kStockSub && w.R(cfg + 216) == 4 &&
               w.R(cfg + 176) == rl::kStockArena &&
               w.R(cfg + 200) == 0x200000,
           "the config put back, its other fields untouched");
  }
  std::printf("%s: render lists (%d failures)\n", g_fail ? "FAIL" : "PASS", g_fail);
  return g_fail ? 1 : 0;
}
