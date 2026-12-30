// openhod: the object heaps' ports (src/hod/ports/objheap.cpp) against the game's generated originals
// (gen/objheap.inc), and the growth rules (FORK_HEAP_AND_CHAPTERS_DESIGN.md §1.4 / §5).
//
// The inner heap's mspace (dlmalloc, sub_825FA070 / sub_825FB090 / sub_825FB478), the parent allocator
// (sub_825FC4B0 / sub_825FC588) and the inner heap's constructor (sub_825F3FA0) are fakes here: a first-fit allocator
// per mspace and a bump pool. The class's methods and the inner heap's alloc and free are the game's code (copies) or
// the ports.
//
// Equivalence: two memories set up the same way; the same random allocs and frees through the class's alloc and free
// run on one with the game's copies and on the other with the ports; while block 0 has room, both must return the
// same r3 and leave the same bytes. When block 0 is full, the game's code traps (sub_825F62A8): the run stops there.
// Then the growth on the ports: extra blocks, their size, the counters, give-back, a refused grow, the destructor,
// two instances apart.
#include "gen_harness.h"

#include <map>
#include <random>

#include "../ports/guestroom.h"
#include "../ports/objheap.h"

// the game's functions the copies call (fakes, below)
extern "C" REX_FUNC(sub_825F62A8);
extern "C" REX_FUNC(sub_825FA070);
extern "C" REX_FUNC(sub_825FB090);
extern "C" REX_FUNC(sub_825FB478);
extern "C" REX_FUNC(sub_825FC4B0);
extern "C" REX_FUNC(sub_825FC588);
extern "C" REX_FUNC(sub_825FC6D0);
extern "C" REX_FUNC(sub_825F3FA0);

#include "gen/objheap.inc"

// the ports (objheap.cpp built with HOD_PORT_TEST)
extern "C" REX_FUNC(sub_825C3310);
extern "C" REX_FUNC(sub_825C3358);
extern "C" REX_FUNC(sub_825C31B8);
extern "C" REX_FUNC(sub_825F7418);
extern "C" REX_FUNC(sub_825F7380);

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace oh = hod::objheap;

namespace {

constexpr u32 kGlobals = 0x828F0000, kGlobalsSize = 0x10000;  // the parent table 0x828F5778 and the instances
constexpr u32 kObj = 0x828F0100, kObj2 = 0x828F0200;
constexpr u32 kParent = 0x828F6000;
constexpr u32 kVtbls = 0x821E0000, kVtblsSize = 0x20000;
constexpr u32 kOuterVtbl = 0x821E0470, kInnerVtbl = 0x821F6428;
constexpr u32 kFakeInnerDtor = 0x82FF0000, kFakeLock = 0x82FF0010, kFakeUnlock = 0x82FF0020;
constexpr u32 kBlock0 = 0x40000000, kBlock0b = 0x40800000, kOwn = 4u << 20;
constexpr u32 kPool = 0x50000000, kPoolSize = 0x10000000;
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000;

// ---- one fake world (memory, mspaces, pool)
struct Space {
  u32 lo, hi;
  std::map<u32, u32> used;  // start -> size
};
struct World {
  GuestMem m;
  std::map<u32, Space> spaces;  // by mspace pointer
  u32 pool_next = kPool;
  bool refuse = false;
  int traps = 0;
  std::vector<u32> parent_allocs, parent_frees, inner_dtors;
};
World* g_w = nullptr;
bool g_ports = false;  // which inner alloc the inner heap's vtable reaches

u32 Align(u32 v, u32 a) { return a ? (v + a - 1) / a * a : v; }

u32 SpaceAlloc(Space& s, u32 align, u32 bytes) {
  if (align < 8) align = 8;
  u32 at = Align(s.lo, align);
  for (const auto& [start, size] : s.used) {
    if (static_cast<u64>(at) + bytes <= start) break;
    if (start + size > at) at = Align(start + size, align);
  }
  if (static_cast<u64>(at) + bytes > s.hi) return 0;
  s.used[at] = bytes;
  return at;
}

void Setup(World& w, u32 obj, u32 block0) {
  w.m.Map(0, 0x1000);  // the game's code writes its header at 0 after the trap report
  w.m.Map(kGlobals, kGlobalsSize);
  w.m.Map(kVtbls, kVtblsSize);
  w.m.Map(kStack, kStackSize);
  w.m.Map(kPool, kPoolSize);
  w.m.Map(block0, kOwn);
  w.m.W32(0x828F5778 + 4, kParent);
  w.m.W32(kOuterVtbl + 16, kFakeLock);
  w.m.W32(kOuterVtbl + 20, kFakeUnlock);
  w.m.W32(kInnerVtbl + 0, kFakeInnerDtor);
  w.m.W32(kInnerVtbl + 8, 0x825F7418);
  w.m.W32(kInnerVtbl + 20, 0x825F7540);
  // as sub_825C30F0 builds the instance (block 0 at a fixed place instead of the parent's)
  w.m.W32(obj + 0, kOuterVtbl);
  w.m.W32(obj + 12, kOwn);
  w.m.W32(obj + 36, block0);
  PPCContext c = NewContext(kStack + kStackSize - 0x100);
  c.r3.u64 = block0;
  c.r4.u64 = kOwn;
  World* keep = g_w;
  g_w = &w;
  sub_825F3FA0(c, w.m.base());
  g_w = keep;
  w.m.W32(obj + 40, c.r3.u32);
  w.m.W8(obj + 72, 1);
}

u32 Call(void (*fn)(PPCContext&, u8*), World& w, u32 r3, u32 r4 = 0, u32 r5 = 0, u32 r6 = 0) {
  g_w = &w;
  PPCContext c = NewContext(kStack + kStackSize - 0x100);
  c.r3.u64 = r3;
  c.r4.u64 = r4;
  c.r5.u64 = r5;
  c.r6.u64 = r6;
  fn(c, w.m.base());
  return c.r3.u32;
}

void FakeInnerDtor(PPCContext& ctx, u8*) {
  EXPECT(ctx.r4.u32 == 0, "the inner heap's destructor got r4 %08X (a delete)", ctx.r4.u32);
  g_w->inner_dtors.push_back(ctx.r3.u32);
}

int g_locked = 0;
void FakeLock(PPCContext& ctx, u8*) { ++g_locked, ctx.r3.u64 = 0xDEAD; }
void FakeUnlock(PPCContext& ctx, u8*) { --g_locked, ctx.r3.u64 = 0xDEAD; }

}  // namespace

// ---- the game's functions the copies and the ports call (fakes)
extern "C" REX_FUNC(sub_825F62A8) { ++g_w->traps; }  // the game: report, then twi 31 (the test notes it)
extern "C" REX_FUNC(sub_825FA070) {                  // mspace_memalign(msp, align, bytes)
  auto it = g_w->spaces.find(ctx.r3.u32);
  EXPECT(it != g_w->spaces.end(), "memalign on an unknown mspace %08X", ctx.r3.u32);
  ctx.r3.u64 = it == g_w->spaces.end() ? 0 : SpaceAlloc(it->second, ctx.r4.u32, ctx.r5.u32);
}
extern "C" REX_FUNC(sub_825FB090) {  // mspace_malloc(msp, bytes)
  auto it = g_w->spaces.find(ctx.r3.u32);
  ctx.r3.u64 = it == g_w->spaces.end() ? 0 : SpaceAlloc(it->second, 8, ctx.r4.u32);
}
extern "C" REX_FUNC(sub_825FB478) {  // mspace_free(msp, p)
  auto it = g_w->spaces.find(ctx.r3.u32);
  EXPECT(it != g_w->spaces.end(), "free on an unknown mspace %08X", ctx.r3.u32);
  if (it == g_w->spaces.end()) return;
  const size_t n = it->second.used.erase(ctx.r4.u32);
  EXPECT(n == 1, "mspace %08X frees %08X, which it never gave out", ctx.r3.u32, ctx.r4.u32);
}
extern "C" REX_FUNC(sub_825FC4B0) {  // the generic alloc(parent, size, align)
  EXPECT(ctx.r3.u32 == kParent, "a block from parent %08X", ctx.r3.u32);
  if (g_w->refuse) {
    ctx.r3.u64 = 0;
    return;
  }
  const u32 p = Align(g_w->pool_next + 16, ctx.r5.u32 < 16 ? 16 : ctx.r5.u32);
  EXPECT(static_cast<u64>(p) + ctx.r4.u32 <= kPool + kPoolSize, "the fake pool is used up");
  g_w->pool_next = p + ctx.r4.u32;
  g_w->parent_allocs.push_back(p);
  ctx.r3.u64 = p;
}
extern "C" REX_FUNC(sub_825FC588) { g_w->parent_frees.push_back(ctx.r3.u32); }
extern "C" REX_FUNC(sub_825FC6D0) {}  // RtlDeleteCriticalSection
extern "C" REX_FUNC(sub_825F3FA0) {   // the inner heap: its object at the block's start, the mspace after it
  const u32 blk = ctx.r3.u32, n = ctx.r4.u32;
  if (blk == 0 || n <= 0x400) {
    ctx.r3.u64 = 0;
    return;
  }
  auto& m = g_w->m;
  m.W32(blk + 0, kInnerVtbl);
  m.W32(blk + 40, blk + 52);
  m.W8(blk + 48, 0x12);  // a tag (the game sets it to 0; any value shows it is copied)
  m.W8(blk + 49, 0x34);
  g_w->spaces[blk + 52] = Space{blk + 0x400, blk + n, {}};
  ctx.r3.u64 = blk;
}
// the class's methods as the game has them (the ports call these as their originals)
extern "C" REX_FUNC(__imp__sub_825C3310) { gen_sub_825C3310(ctx, base); }
extern "C" REX_FUNC(__imp__sub_825C3358) { gen_sub_825C3358(ctx, base); }
extern "C" REX_FUNC(__imp__sub_825C31B8) { gen_sub_825C31B8(ctx, base); }

PPCFunc* TestResolve(uint32_t guest) {
  switch (guest) {
    case 0x825F7418:
      return g_ports ? &sub_825F7418 : &gen_sub_825F7418;
    case 0x825F7540:
      return &gen_sub_825F7540;
    case kFakeInnerDtor:
      return &FakeInnerDtor;
    case kFakeLock:
      return &FakeLock;
    case kFakeUnlock:
      return &FakeUnlock;
    default:
      return nullptr;
  }
}

namespace {

int g_runs_full = 0, g_runs_stopped = 0;
long g_ops_equal = 0;

u32 Diff(const World& a, const World& b) {
  if (u32 d = GuestMem::FirstDiff(a.m, b.m, kGlobals, kGlobalsSize)) return d;
  if (u32 d = GuestMem::FirstDiff(a.m, b.m, kBlock0, kOwn)) return d;
  return GuestMem::FirstDiff(a.m, b.m, 0, 0x1000);
}

void EquivalenceRun(uint32_t seed, int ops) {
  World a, b;
  oh::NewLaunch();
  Setup(a, kObj, kBlock0);
  Setup(b, kObj, kBlock0);
  std::mt19937 rng(seed);
  std::vector<u32> live;
  const u32 aligns[] = {16, 16, 32, 128, 2048};
  for (int i = 0; i < ops; ++i) {
    if (rng() % 10 < 6 || live.empty()) {
      const u32 r = rng() % 100;
      const u32 size = r < 80 ? 1 + rng() % 0x4000 : r < 98 ? 0x4000 + rng() % 0x40000 : 0x40000 + rng() % 0x100000;
      const u32 align = aligns[rng() % 5];
      g_ports = false;
      const u32 ra = Call(gen_sub_825C3310, a, kObj, size, align, 0);
      if (a.traps != 0) {  // block 0 is full: the game stops here
        ++g_runs_stopped;
        g_ports = true;
        const u32 rb = Call(sub_825C3310, b, kObj, size, align, 0);
        EXPECT(rb != 0 && b.traps == 0, "seed %u op %d: the port did not grow (r3 %08X, traps %d)", seed, i, rb,
               b.traps);
        return;
      }
      g_ports = true;
      const u32 rb = Call(sub_825C3310, b, kObj, size, align, 0);
      EXPECT(ra == rb, "seed %u op %d alloc %u: r3 game %08X port %08X", seed, i, size, ra, rb);
      if (ra != rb) return;
      live.push_back(ra);
    } else {
      const size_t k = rng() % live.size();
      const u32 p = live[k];
      live.erase(live.begin() + static_cast<long>(k));
      g_ports = false;
      const u32 ra = Call(gen_sub_825C3358, a, kObj, p);
      g_ports = true;
      const u32 rb = Call(sub_825C3358, b, kObj, p);
      EXPECT(ra == rb, "seed %u op %d free: r3 game %08X port %08X", seed, i, ra, rb);
    }
    const u32 d = Diff(a, b);
    EXPECT(d == 0, "seed %u op %d: memory differs at %08X", seed, i, d);
    if (d) return;
    ++g_ops_equal;
  }
  EXPECT(oh::Extras().empty(), "seed %u: extra blocks while block 0 had room", seed);
  ++g_runs_full;
}

u32 R(World& w, u32 a) { return w.m.R32(a); }

void GrowthTests() {
  g_ports = true;
  {
    World w;
    oh::NewLaunch();
    Setup(w, kObj, kBlock0);
    const u32 inner0 = R(w, kObj + 40);
    std::vector<u32> p0, p1;
    // fill block 0 with 256 KiB objects; the one that doesn't fit makes the first extra block
    for (int i = 0; i < 64 && oh::Extras().empty(); ++i) {
      const u32 p = Call(sub_825C3310, w, kObj, 0x40000, 16);
      EXPECT(p != 0, "alloc %d returned 0", i);
      (oh::Extras().empty() ? p0 : p1).push_back(p);
    }
    EXPECT(w.traps == 0, "the port trapped");
    EXPECT(oh::NoRoomCount() >= 1, "no-room count %llu", static_cast<unsigned long long>(oh::NoRoomCount()));
    auto ex = oh::Extras();
    EXPECT(ex.size() == 1, "%zu extra blocks after block 0 filled", ex.size());
    if (ex.size() != 1) return;
    const oh::Extra e = ex[0];
    EXPECT(e.owner == kObj && e.bytes == kOwn, "extra block owner %08X size %08X", e.owner, e.bytes);
    EXPECT(p1.size() == 1 && p1[0] >= e.block && p1[0] < e.block + e.bytes, "the grown alloc is not in the block");
    EXPECT(w.m.R8(e.inner + 48) == w.m.R8(inner0 + 48) && w.m.R8(e.inner + 49) == w.m.R8(inner0 + 49),
           "the extra inner heap's tag is not block 0's");
    // the header the inner alloc writes carries the tag and the magic
    EXPECT(w.m.R32(p1[0] - 4) == 0xABCD, "the extra block's header magic %08X", w.m.R32(p1[0] - 4));
    const u32 n = static_cast<u32>(p0.size() + p1.size());
    EXPECT(R(w, kObj + 24) == n && R(w, kObj + 28) == n, "counters live %u allocs %u, want %u", R(w, kObj + 24),
           R(w, kObj + 28), n);
    // more: the extra block fills too, a second one comes
    for (int i = 0; i < 40 && oh::Extras().size() < 2; ++i) p1.push_back(Call(sub_825C3310, w, kObj, 0x40000, 16));
    EXPECT(oh::Extras().size() == 2, "%zu extra blocks, want 2", oh::Extras().size());
    // a request larger than the instance's block gets a block of its own size
    const u32 big = Call(sub_825C3310, w, kObj, 10u << 20, 2048);
    EXPECT(big != 0, "a 10 MiB object failed");
    ex = oh::Extras();
    EXPECT(ex.size() == 3 && ex.back().bytes == oh::GrowSize(kOwn, 10u << 20, 2048) && ex.back().bytes >= (10u << 20),
           "the big block: %zu blocks, last %08X", ex.size(), ex.empty() ? 0 : ex.back().bytes);
    // freeing everything in the extra blocks gives each back (inner destructor, then the parent's free)
    const size_t frees0 = w.parent_frees.size();
    Call(sub_825C3358, w, kObj, big);
    for (u32 p : p1) Call(sub_825C3358, w, kObj, p);
    EXPECT(oh::Extras().empty(), "%zu extra blocks left after their objects were freed", oh::Extras().size());
    EXPECT(w.parent_frees.size() == frees0 + 3 && w.inner_dtors.size() == 3, "given back: %zu frees, %zu dtors",
           w.parent_frees.size() - frees0, w.inner_dtors.size());
    EXPECT(R(w, kObj + 24) == p0.size(), "live counter %u, want %zu", R(w, kObj + 24), p0.size());
    EXPECT(R(w, kObj + 32) == p1.size() + 1, "free counter %u, want %zu", R(w, kObj + 32), p1.size() + 1);
    // block 0's objects still free through the game's code
    for (u32 p : p0) Call(sub_825C3358, w, kObj, p);
    EXPECT(R(w, kObj + 24) == 0, "live counter %u after everything was freed", R(w, kObj + 24));
    for (const auto& [msp, s] : w.spaces)
      if (msp == R(w, kObj + 40) + 52) EXPECT(s.used.empty(), "block 0 still holds %zu objects", s.used.size());
  }
  {
    // the title launched again in this process with a grown heap: new memory, the old block is neither used nor freed
    World old;
    oh::NewLaunch();
    Setup(old, kObj, kBlock0);
    for (int i = 0; i < 40 && oh::Extras().empty(); ++i) Call(sub_825C3310, old, kObj, 0x40000, 16);
    EXPECT(oh::Extras().size() == 1, "no extra block before the new launch");
    oh::NewLaunch();
    World w;
    Setup(w, kObj, kBlock0);
    const u32 p = Call(sub_825C3310, w, kObj, 0x40000, 16);
    EXPECT(p > kBlock0 && p < kBlock0 + kOwn && oh::Extras().empty(), "a new launch starts in block 0 (%08X)", p);
    Call(sub_825C31B8, w, kObj, 0);
    EXPECT(w.parent_frees.size() == 1 && w.parent_frees[0] == kBlock0, "%zu blocks given back", w.parent_frees.size());
  }
  {
    // the parent refuses: 0, no trap, no block
    World w;
    oh::NewLaunch();
    Setup(w, kObj, kBlock0);
    w.refuse = true;
    u32 p = 1;
    for (int i = 0; i < 40 && p != 0; ++i) p = Call(sub_825C3310, w, kObj, 0x40000, 16);
    EXPECT(p == 0 && w.traps == 0 && oh::Extras().empty(), "refused grow: r3 %08X traps %d blocks %zu", p, w.traps,
           oh::Extras().size());
  }
  {
    // the destructor gives the extra blocks back, then the game's code gives block 0 back
    World w;
    oh::NewLaunch();
    Setup(w, kObj, kBlock0);
    for (int i = 0; i < 40 && oh::Extras().empty(); ++i) Call(sub_825C3310, w, kObj, 0x40000, 16);
    const auto ex = oh::Extras();
    EXPECT(ex.size() == 1, "no extra block before the destructor");
    Call(sub_825C31B8, w, kObj, 0);
    EXPECT(oh::Extras().empty(), "extra blocks after the destructor");
    bool extra_freed = false, block0_freed = false;
    for (u32 f : w.parent_frees) {
      extra_freed |= !ex.empty() && f == ex[0].block;
      block0_freed |= f == kBlock0;
    }
    EXPECT(extra_freed && block0_freed, "destructor: extra freed %d, block 0 freed %d", extra_freed, block0_freed);
  }
  {
    // two instances: each grows on its own; a pointer of one never routes to the other
    World w;
    oh::NewLaunch();
    w.m.Map(kBlock0b, kOwn);
    Setup(w, kObj, kBlock0);
    Setup(w, kObj2, kBlock0b);
    std::vector<u32> a, b;
    for (int i = 0; i < 40 && oh::Extras().size() < 2; ++i) {
      a.push_back(Call(sub_825C3310, w, kObj, 0x40000, 16));
      b.push_back(Call(sub_825C3310, w, kObj2, 0x40000, 16));
    }
    const auto ex = oh::Extras();
    EXPECT(ex.size() == 2 && ex[0].owner != ex[1].owner, "two instances: %zu blocks", ex.size());
    for (u32 p : a) Call(sub_825C3358, w, kObj, p);
    EXPECT(oh::Extras().size() == 1 && oh::Extras()[0].owner == kObj2, "instance 1's block gone, 2's kept");
    EXPECT(R(w, kObj + 24) == 0 && R(w, kObj2 + 24) == b.size(), "counters %u / %u", R(w, kObj + 24),
           R(w, kObj2 + 24));
    for (u32 p : b) Call(sub_825C3358, w, kObj2, p);
    EXPECT(oh::Extras().empty(), "blocks left after both instances were emptied");
  }
}

// ---- guestroom's policy and the growth of a mod chapter's heaps, on a fake guest address space
namespace gr = hod::guestroom;
std::map<u32, u32> g_taken;  // start -> size, over the whole fake space
u32 g_budget = 0xFFFFFFFF;

bool FakeTake(u32 lo, u32 hi, u32 bytes, u32* out) {  // top-down first fit at 64 KiB
  for (int64_t at = static_cast<int64_t>(hi) - bytes; at >= lo; at -= gr::kUnit) {
    bool clash = false;
    for (const auto& [s, n] : g_taken)
      if (s < at + bytes && at < static_cast<int64_t>(s) + n) {
        clash = true;
        at = static_cast<int64_t>(s) - bytes + gr::kUnit;
        break;
      }
    if (clash) continue;
    g_taken[static_cast<u32>(at)] = bytes;
    *out = static_cast<u32>(at);
    return true;
  }
  return false;
}
void FakeGive(u32 a) { EXPECT(g_taken.erase(a) == 1, "guestroom gives %08X back, never taken", a); }
bool FakeRegion(u32 a, u32* bytes, bool* free) {
  *free = true;
  *bytes = 0xFFFF0000u - a;
  for (const auto& [s, n] : g_taken) {
    if (a >= s && a < s + n) {
      *free = false;
      *bytes = s + n - a;
      return true;
    }
    if (s > a) {
      *bytes = s - a;
      return true;
    }
  }
  return true;
}
u32 FakeBudget() { return g_budget; }
bool In(u32 a, const gr::Range& r) { return a >= r.lo && a < r.hi; }
const gr::Range& GameRange() {
  for (const gr::Range& r : gr::kRanges)
    if (r.game) return r;
  return gr::kRanges[0];
}

void RoomTests() {
  gr::SetHost({&FakeTake, &FakeGive, &FakeRegion, &FakeBudget});
  g_taken.clear();
  g_taken[0x40000000] = 200u << 20;  // the game's own heap
  const u64 all = ((752ull + 128 + 768 - 200 - 128 + 192) << 20) - gr::kUnit;
  EXPECT(gr::Left(true) == all, "room %llu, want %llu", static_cast<unsigned long long>(gr::Left()),
         static_cast<unsigned long long>(all));
  std::vector<u32> got;
  for (u32 p; (p = gr::Take(16u << 20)) != 0;) got.push_back(p);
  // whole blocks a range by range: the low range 752 MiB, the stack slice 128 MiB less 64 KiB, the game's 440 MiB over
  // its floor, the high 192 MiB
  const u64 want = 47 + 7 + 27 + 12;
  EXPECT(got.size() == want, "%zu blocks of 16 MiB, want %llu", got.size(), static_cast<unsigned long long>(want));
  size_t k = 0;  // the ranges in their order
  for (const gr::Range& r : gr::kRanges)
    while (k < got.size() && In(got[k], r)) ++k;
  EXPECT(k == got.size(), "block %zu at %08X is out of the ranges' order", k, k < got.size() ? got[k] : 0);
  EXPECT(gr::Left() == all - (want << 24), "room left after the last block: the ranges' rests");
  u64 high = 0;
  for (const auto& [s, n] : g_taken)
    if (In(s, GameRange())) high += n;
  high = (768ull << 20) - high;
  EXPECT(high >= gr::kGameFloor && high < gr::kGameFloor + (16u << 20), "the game's heap keeps its floor (%llu)",
         static_cast<unsigned long long>(high));
  for (u32 p : got) gr::Give(p);
  EXPECT(gr::Left() == all, "all given back");
  g_budget = 10u << 20;  // a game that may only commit 10 MiB more needs no more than that kept
  EXPECT(gr::Left(true) == all + (118ull << 20), "the floor follows the budget");
  g_budget = 0xFFFFFFFF;
  EXPECT(gr::Take(0) == 0 && gr::Take(0xFFFFFFFF) == 0, "no block of 0 or 4 GiB");
  // the guest stack range 0x70000000-0x7EFFFFFF (the SDK's kernel_thread.h): stacks are taken bottom-up from its start,
  // so a range of ours in it starts at least 112 MiB above it, and no module is placed there
  int in_stacks = 0;
  for (const gr::Range& r : gr::kRanges) {
    if (r.hi <= 0x70000000 || r.lo >= 0x7F000000) continue;
    ++in_stacks;
    EXPECT(r.lo >= 0x77000000 && r.hi < 0x7F000000 && !r.game && !r.modules,
           "range %08X-%08X: stacks keep 112 MiB, no game heap, no modules", r.lo, r.hi);
  }
  EXPECT(in_stacks == 1, "one range in the stack range (%d)", in_stacks);
  g_taken.clear();  // with only the stack slice free, blocks come from its top down and never below 0x77000000
  g_taken[0x01000000] = 0x30000000 - 0x01000000;
  g_taken[0x40000000] = 0x30000000;
  g_taken[0x34000000] = 0x0C000000;
  g_taken[0x70000000] = 7u << 20;  // stacks
  const u32 top = gr::Take(16u << 20);
  EXPECT(top == 0x7EFF0000 - (16u << 20), "the first block is 64 KiB below the stack range's top (%08X)", top);
  u32 n = 1, low = top;
  for (u32 p; (p = gr::Take(16u << 20)) != 0; ++n) low = p < low ? p : low;
  EXPECT(n == 7 && low == 0x77FF0000, "7 blocks of 16 MiB, the lowest at 0x77FF0000 (%u, %08X)", n, low);
  EXPECT(gr::Take((16u << 20) - gr::kUnit) == 0x77000000 && gr::Take(gr::kUnit) == 0,
         "then 16 MiB less 64 KiB at 0x77000000, then nothing");
  g_taken.clear();
}

void ModStageTests() {
  g_ports = true;
  g_taken.clear();
  // room for 40 MiB only: the low range but its top 40 MiB, and the other two, are taken
  g_taken[0x01000000] = 0x30000000 - 0x01000000 - (40u << 20);
  g_taken[0x40000000] = 0x30000000;
  g_taken[0x34000000] = 0x0C000000;
  g_taken[0x77000000] = 0x08000000;
  World w;
  oh::NewLaunch();
  Setup(w, kObj, kBlock0);
  w.m.Map(0x2D800000, 40u << 20);
  w.m.W32(0x828F5778 + oh::kHeapObjects, kObj);
  PPCContext c = NewContext(kStack + kStackSize - 0x100);
  c.r3.u64 = 0x1234;
  c.r31.u64 = 0x5678;
  g_w = &w;
  EXPECT(oh::HasRoom(c, w.m.base(), oh::kHeapObjects, 1u << 20, 4ull << 30), "outside a mod stage nothing is refused");
  EXPECT(oh::Extras().empty(), "  and nothing grows");
  oh::BeginStage(true);
  EXPECT(oh::HasRoom(c, w.m.base(), oh::kHeapObjects, 1u << 20, 40u << 20), "40 MiB of room");
  EXPECT(!oh::HasRoom(c, w.m.base(), oh::kHeapObjects, 1u << 20, 60u << 20), "60 MiB is refused");
  EXPECT(c.r3.u64 == 0x1234 && c.r31.u64 == 0x5678 && g_locked == 0, "the registers and the lock are as before");
  EXPECT(R(w, kObj + 24) == 0 && R(w, kObj + 28) == 0, "the probes do not count");
  std::vector<u32> live;
  u32 admitted = 0;
  while (oh::HasRoom(c, w.m.base(), oh::kHeapObjects, 0x20000, 8u << 20)) {
    const u32 p = Call(sub_825C3310, w, kObj, 62464, 16);
    EXPECT(p != 0, "an admitted object %u failed", admitted);
    if (p == 0) break;
    live.push_back(p);
    ++admitted;
  }
  EXPECT(admitted > 500 && admitted < 720, "%u objects of 62,464 bytes admitted in 44 MiB less 8", admitted);
  EXPECT(w.parent_allocs.empty(), "a mod stage takes no block from the parent");
  bool host = true;
  for (const oh::Extra& e : oh::Extras()) host &= e.host && e.bytes % gr::kUnit == 0;
  EXPECT(host && !oh::Extras().empty(), "every extra block is guestroom's");
  EXPECT(Call(sub_825C3310, w, kObj, 62464, 16) != 0, "the 8 MiB kept are there for shots and effects");
  const size_t blocks = oh::Extras().size();
  const u32 last = live.back();
  live.pop_back();
  for (u32 p : live) Call(sub_825C3358, w, kObj, p);
  EXPECT(oh::Extras().size() == blocks, "emptied blocks stay during the stage (%zu, %zu)", oh::Extras().size(), blocks);
  oh::EndStage(c, w.m.base());
  EXPECT(c.r3.u64 == 0x1234 && g_locked == 0 && !oh::ModStage(), "the stage's end puts the registers back");
  EXPECT(oh::Extras().size() < blocks || blocks == 1, "the stage's end gives the empty blocks back");
  Call(sub_825C3358, w, kObj, last);
  EXPECT(w.parent_frees.empty(), "no guestroom block goes to the parent");
  // after it: the parent again
  const size_t before = w.parent_allocs.size();
  for (int i = 0; i < 200 && w.parent_allocs.size() == before; ++i) Call(sub_825C3310, w, kObj, 0x40000, 16);
  EXPECT(w.parent_allocs.size() == before + 1, "outside a mod stage a block comes from the parent");
  EXPECT(oh::GrowSizeMod(0, 24u << 20, 100, 16) == 24u << 20 && oh::GrowSizeMod(400ull << 20, 24u << 20, 100, 16) == 100u << 20 &&
             oh::GrowSizeMod(4000ull << 20, 24u << 20, 100, 16) == 128u << 20 &&
             oh::GrowSizeMod(0, 4u << 20, 200u << 20, 16) >= 200u << 20,
         "the block sizes grow with the heap");
  oh::NewLaunch();
}

}  // namespace

int main() {
  gen_harness::g_resolve = &TestResolve;
  for (uint32_t seed = 1; seed <= 300; ++seed) EquivalenceRun(seed, 600);
  std::printf("objheap equivalence: %d runs to the end, %d stopped where the game traps (block 0 full), %ld calls "
              "equal\n",
              g_runs_full, g_runs_stopped, g_ops_equal);
  EXPECT(g_runs_full > 0 && g_runs_stopped > 0, "the runs must reach both outcomes");
  GrowthTests();
  RoomTests();
  ModStageTests();
  if (g_fail) {
    std::printf("test_objheap: %d FAILED\n", g_fail);
    return 1;
  }
  std::printf("test_objheap: ok\n");
  return 0;
}
