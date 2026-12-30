// openhod: the sound heap's ports (src/hod/ports/soundheap.cpp) against the game's generated originals
// (gen/soundheap.inc), and the growth rules (FORK_HEAP_AND_CHAPTERS_DESIGN.md §5 test_soundheap).
//
// Equivalence: two fake guest memories set up the same way (the game's own sub_82590990 makes region 0), then the
// same random sequence of allocs and frees (the sizes and alignments the game uses, music from the top) runs on one
// with the generated sub_82590AC8 / sub_82590B58 and on the other with the ports, with the physical pool refusing
// every request: the ports must leave the same bytes and return the same r3 after every call. Then the growth: a
// request block 0 can't serve gets a block of its own, a block left free is given back, a refused grow returns 0,
// four threads at once.
#include "gen_harness.h"

#include <atomic>
#include <map>
#include <mutex>
#include <random>
#include <thread>

#include "../ports/soundheap.h"

#include "gen/soundheap.inc"

extern "C" REX_FUNC(sub_82590AC8);  // the ports (soundheap.cpp built with HOD_PORT_TEST)
extern "C" REX_FUNC(sub_82590B58);

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace sh = hod::soundheap;

namespace {

constexpr u32 kGlobals = 0x8291C000, kGlobalsSize = 0x2000;
constexpr u32 kHeapSize = 16u << 20;
#if REX_PHYSICAL_OFFSET_IN_CODE
// Android's generated code: the blocks where the game's are (from 0xE0000000 up), 0x1000 further on in host memory
constexpr u32 kHeap = 0xE0800000;  // block 0, as sub_82221030 allocates it
constexpr u32 kPool = 0xE2000000, kPoolSize = 0x1D000000;  // the fake physical pool for extra blocks
#else
constexpr u32 kHeap = 0x40800000;
constexpr u32 kPool = 0x50000000, kPoolSize = 0x20000000;
#endif
constexpr u32 kSlack = 1u << 20;  // mapped on both sides of block 0 and compared too
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000;

// ---- the fake physical pool (sub_826559D0 / sub_82655A58)
std::mutex g_pool_mu;
GuestMem* g_pool_mem = nullptr;
u32 g_pool_next = kPool;
bool g_pool_refuse = true;
int g_allocs = 0;
std::vector<u32> g_freed;
std::vector<std::pair<u32, u32>> g_pool_free;
std::map<u32, u32> g_pool_size;

void Setup(GuestMem& m) {
  m.Map(kGlobals, kGlobalsSize);
  m.Map(kHeap - kSlack, kHeapSize + 2 * kSlack);
  m.Map(kStack, kStackSize);
  // sub_82590ED0: base, end, no regions; then sub_82590990(end - base) makes region 0
  m.W32(sh::kRecord + 0, kHeap);
  m.W32(sh::kRecord + 4, kHeap + kHeapSize);
  m.W32(sh::kRecord + 8, 0);
  PPCContext c = NewContext(kStack + kStackSize - 0x100);
  c.r3.u64 = kHeapSize;
  gen_sub_82590990(c, m.base());
}

u32 Call(void (*fn)(PPCContext&, u8*), GuestMem& m, u32 r3, u32 r4 = 0, u32 r5 = 0) {
  PPCContext c = NewContext(kStack + kStackSize - 0x100);
  c.r3.u64 = r3;
  c.r4.u64 = r4;
  c.r5.u64 = r5;
  fn(c, m.base());
  return c.r3.u32;
}

// The record and region table every call; the whole block (32 MiB of compare) every 16th call and at the end.
u32 Diff(const GuestMem& a, const GuestMem& b, bool full) {
  if (u32 d = GuestMem::FirstDiff(a, b, sh::kRecord, 0x5C)) return d;
  return full ? GuestMem::FirstDiff(a, b, kHeap - kSlack, kHeapSize + 2 * kSlack) : 0;
}

// The heap's lists are sound: links both ways, every block inside its region and in address order, a used block's
// data and size inside the block, the block count right. (Free blocks' size fields are hints the game lets drift.)
bool Sound(const GuestMem& m, u32 region, const char** why) {
  const u32 start = m.R32(region + 0), end = m.R32(region + 4);
  u32 prev = 0, n = 0;
  for (u32 blk = m.R32(region + 16); blk != 0; blk = m.R32(blk + 4)) {
    if (++n > 100000) return *why = "loop", false;
    if (blk < start || blk + 0x18 > end) return *why = "block outside its region", false;
    if (m.R32(blk + 0) != prev) return *why = "prev link", false;
    const u32 next = m.R32(blk + 4);
    const u32 bend = next ? next : end;
    if (next && next < blk + 0x18) return *why = "next not above the header", false;
    if (m.R8(blk + 20)) {
      const u64 data = m.R32(blk + 8), size = m.R32(blk + 12);
      if (data < blk + 0x18 || data + size > bend) return *why = "used block's data outside it", false;
    }
    prev = blk;
  }
  if (m.R32(region + 8) != n) return *why = "block count", false;
  // the free finds the first block with the pointer: a free block must not carry a used block's pointer
  std::vector<u32> used, freed;
  for (u32 blk = m.R32(region + 16); blk != 0; blk = m.R32(blk + 4))
    (m.R8(blk + 20) ? used : freed).push_back(m.R32(blk + 8));
  for (u32 d : freed)
    for (u32 u : used)
      if (d == u) return *why = "a free block carries a used block's pointer", false;
  return true;
}

int g_runs_full = 0, g_runs_stopped = 0;
long g_ops_equal = 0;

// One random run: up to `ops` calls on both memories. The port runs first; when it had to avoid one of the game's
// corruptions (FixCount moved), the game's code would corrupt its heap on that call, so the run ends there (the
// port's heap still checked sound). Otherwise both must agree to the byte.
void EquivalenceRun(uint32_t seed, int ops) {
  GuestMem a, b;
  Setup(a);
  Setup(b);
  sh::ResetForTest();
  g_pool_refuse = true;
  std::mt19937 rng(seed);
  std::vector<u32> live;
  const u32 aligns[] = {2048, 2048, 2048, 32, 32, 16, 0, 4096};
  for (int i = 0; i < ops; ++i) {
    const int what = rng() % 10;
    u32 p = 0, size = 0, r4 = 0, align = 0;
    bool alloc = false;
    const char* op;
    if (what < 6 || live.empty()) {
      op = "alloc";
      alloc = true;
      // bank sizes: mostly small, some large (a stage's music is a few MiB), now and then more than is left
      const u32 r = rng() % 100;
      size = r < 60 ? 1 + rng() % 0x40000 : r < 95 ? 0x40000 + rng() % 0x200000 : 0x200000 + rng() % 0x400000;
      r4 = ((rng() % 5) == 0 ? 1 : 0) | (rng() % 2 ? 0x100 : 0);  // (only the low byte counts)
      align = aligns[rng() % 8];
    } else if (what < 9) {
      op = "free";
      const size_t k = rng() % live.size();
      p = live[k];
      live.erase(live.begin() + static_cast<long>(k));
    } else {
      op = "free (bogus or twice)";
      p = (rng() % 2) ? kHeap + (rng() % kHeapSize) : (live.empty() ? 0 : live[rng() % live.size()] + 4);
    }
    if ((i % 16) == 0) {  // the whole block before the call too: a run that stops still had every byte checked
      const u32 d = Diff(a, b, true);
      EXPECT(d == 0, "seed %u before op %d: memory differs at %08X", seed, i, d);
      if (d) return;
    }
    const uint64_t fixes = sh::FixCount();
    const u32 rb = alloc ? Call(sub_82590AC8, b, size, r4, align) : Call(sub_82590B58, b, p);
    const char* why = "";
    EXPECT(Sound(b, sh::kRegions, &why), "seed %u op %d %s: the port's heap is broken: %s", seed, i, op, why);
    if (sh::FixCount() != fixes) {
      ++g_runs_stopped;  // the game's code would corrupt its heap here
      return;
    }
    const u32 ra = alloc ? Call(gen_sub_82590AC8, a, size, r4, align) : Call(gen_sub_82590B58, a, p);
    if (alloc && ra) live.push_back(ra);
    EXPECT(ra == rb, "seed %u op %d %s: r3 game %08X port %08X", seed, i, op, ra, rb);
    const u32 d = Diff(a, b, (i % 16) == 15 || i == ops - 1);
    EXPECT(d == 0, "seed %u op %d %s: memory differs at %08X (game %02X port %02X)", seed, i, op, d, a.R8(d), b.R8(d));
    if (ra != rb || d != 0) return;
    ++g_ops_equal;
  }
  ++g_runs_full;
  EXPECT(g_allocs == 0, "the port grew with the pool refusing");
  EXPECT(sh::ExtraBlocks().empty(), "extra blocks with the pool refusing");
}

u32 FillBlock0(GuestMem& m, std::vector<u32>* keep) {
  // the stock load list: banks of 1 MiB from the bottom until 3 MiB are left
  u32 n = 0;
  while (sh::LargestFree(m.base(), sh::kRegions) > 4u << 20) {
    const u32 p = Call(sub_82590AC8, m, 1u << 20, 0, 2048);
    EXPECT(p >= kHeap && p < kHeap + kHeapSize, "block-0 alloc %08X outside block 0", p);
    keep->push_back(p);
    ++n;
  }
  return n;
}

void GrowthTests() {
  GuestMem m;
  Setup(m);
  m.Map(kPool, kPoolSize);
  g_pool_mem = &m;
  g_pool_next = kPool;
  g_pool_refuse = false;
  g_allocs = 0;
  g_freed.clear();
  g_pool_free.clear();
  sh::ResetForTest();
  std::vector<u32> keep;
  FillBlock0(m, &keep);
  GuestMem snap;
  snap.CopyFrom(m);

  // a 10 MiB bank does not fit block 0: a block of its own (16 MiB: the minimum), block 0 untouched
  const u32 big = Call(sub_82590AC8, m, 10u << 20, 0, 2048);
  EXPECT(big >= kPool && big < kPool + kPoolSize, "10 MiB bank at %08X, not in a new block", big);
  EXPECT(big % 2048 == 0, "alignment lost: %08X", big);
  EXPECT(sh::ExtraBlocks().size() == 1 && g_allocs == 1, "one extra block (have %zu)", sh::ExtraBlocks().size());
  EXPECT(GuestMem::FirstDiff(m, snap, kHeap, kHeapSize) == 0, "block 0 changed by a grow");
  // a small bank still comes from block 0 (region 0 first, as the game)
  const u32 small = Call(sub_82590AC8, m, 0x1000, 0, 32);
  EXPECT(small >= kHeap && small < kHeap + kHeapSize, "small bank at %08X, not in block 0", small);
  // 4 MiB more: block 0 has ~3 MiB left, the extra block 6 MiB: served there, no new block
  const u32 mid = Call(sub_82590AC8, m, 4u << 20, 0, 2048);
  EXPECT(mid >= kPool && sh::ExtraBlocks().size() == 1 && g_allocs == 1, "4 MiB bank %08X: grew again", mid);
  // music from the top: block 0 (3-4 MiB left) still holds 1 MiB, as the game would put it
  const u32 music = Call(sub_82590AC8, m, 1u << 20, 1, 2048);
  EXPECT(music >= kHeap && music < kHeap + kHeapSize, "1 MiB music bank at %08X, not at block 0's top", music);
  // a 6 MiB music bank: neither block 0 nor the extra block holds it: a new block, served from its top
  const u32 music2 = Call(sub_82590AC8, m, 6u << 20, 1, 2048);
  EXPECT(music2 >= kPool && sh::ExtraBlocks().size() == 2, "6 MiB music bank at %08X (%zu extra blocks)", music2,
         sh::ExtraBlocks().size());
  const u32 rec2 = sh::ExtraBlocks().empty() ? 0 : sh::ExtraBlocks().back();
  EXPECT(music2 + (6u << 20) <= rec2 + (16u << 20) && music2 > rec2 + (8u << 20), "music not at its block's top");
  EXPECT(Call(sub_82590B58, m, music2) == 1 && sh::ExtraBlocks().size() == 1, "6 MiB music block not given back");
  // a 40 MiB bank: a block of 41 MiB
  const size_t given = g_freed.size();
  const u32 huge = Call(sub_82590AC8, m, 40u << 20, 0, 2048);
  EXPECT(huge >= kPool && sh::ExtraBlocks().size() == 2, "40 MiB bank %08X", huge);
  EXPECT(sh::GrowSize(40u << 20, 2048) == 41u << 20, "grow size %u", sh::GrowSize(40u << 20, 2048));
  // frees: the 40 MiB block goes back as soon as its one bank is freed
  EXPECT(Call(sub_82590B58, m, huge) == 1, "free 40 MiB");
  EXPECT(sh::ExtraBlocks().size() == 1 && g_freed.size() == given + 1, "40 MiB block not given back");
  EXPECT(Call(sub_82590B58, m, big) == 1, "free 10 MiB");
  EXPECT(sh::ExtraBlocks().size() == 1, "block given back while the 4 MiB bank is in it");
  EXPECT(Call(sub_82590B58, m, mid) == 1, "free 4 MiB");
  EXPECT(sh::ExtraBlocks().empty() && g_freed.size() == given + 2, "first extra block not given back (%zu)",
         sh::ExtraBlocks().size());
  EXPECT(Call(sub_82590B58, m, music) == 1, "free music");
  EXPECT(Call(sub_82590B58, m, music) == 0, "freeing a given-back bank again: not 0");
  EXPECT(Call(sub_82590B58, m, small) == 1, "free small");
  for (u32 p : keep) EXPECT(Call(sub_82590B58, m, p) == 1, "free block-0 bank %08X", p);
  EXPECT(m.R32(sh::kRegions + 8) == 1, "block 0 not back to one free block (%u)", m.R32(sh::kRegions + 8));

  // growth refused: 0, nothing kept
  keep.clear();
  FillBlock0(m, &keep);
  g_pool_refuse = true;
  EXPECT(Call(sub_82590AC8, m, 10u << 20, 0, 2048) == 0, "refused grow did not return 0");
  EXPECT(sh::ExtraBlocks().empty(), "a refused grow left a block");
  g_pool_refuse = false;
  for (u32 p : keep) Call(sub_82590B58, m, p);

  // four threads: each loads and frees banks of 1-6 MiB (the extra blocks come and go)
  std::atomic<int> bad{0};
  std::vector<std::thread> th;
  for (int t = 0; t < 4; ++t) {
    th.emplace_back([&m, &bad, t] {
      std::mt19937 rng(100 + t);
      // each thread its own stack
      const u32 sp = kStack + 0x1000 + static_cast<u32>(t) * 0x3000;
      std::vector<u32> mine;
      for (int i = 0; i < 400; ++i) {
        PPCContext c = NewContext(sp);
        if (mine.size() < 4 && rng() % 2) {
          c.r3.u64 = (1u + rng() % 6) << 20;
          c.r4.u64 = rng() % 4 == 0;
          c.r5.u64 = 2048;
          sub_82590AC8(c, m.base());
          if (c.r3.u32 == 0) ++bad; else mine.push_back(c.r3.u32);
        } else if (!mine.empty()) {
          c.r3.u64 = mine.back();
          mine.pop_back();
          sub_82590B58(c, m.base());
          if (c.r3.u32 != 1) ++bad;
        }
      }
      for (u32 p : mine) {
        PPCContext c = NewContext(sp);
        c.r3.u64 = p;
        sub_82590B58(c, m.base());
        if (c.r3.u32 != 1) ++bad;
      }
    });
  }
  for (auto& t : th) t.join();
  EXPECT(bad == 0, "threads: %d failed calls", bad.load());
  EXPECT(sh::ExtraBlocks().empty(), "threads: %zu extra blocks left", sh::ExtraBlocks().size());
  EXPECT(m.R32(sh::kRegions + 8) == 1, "threads: block 0 not one free block (%u)", m.R32(sh::kRegions + 8));
  g_pool_mem = nullptr;
}

}  // namespace

// ---- fakes of the game's physical alloc and free
extern "C" REX_FUNC(sub_826559D0) {
  std::lock_guard<std::mutex> lock(g_pool_mu);
  const u32 size = ctx.r3.u32, align = ctx.r5.u32;
  if (g_pool_refuse || !g_pool_mem || ctx.r4.s32 != -1 || ctx.r6.u32 != 4) {
    ctx.r3.u64 = 0;
    return;
  }
  ++g_allocs;
  for (size_t k = 0; k < g_pool_free.size(); ++k) {
    if (g_pool_free[k].second == size) {  // a given-back block of the same size (the bump pool would run out)
      ctx.r3.u64 = g_pool_free[k].first;
      g_pool_free.erase(g_pool_free.begin() + static_cast<long>(k));
      g_pool_size[ctx.r3.u32] = size;
      return;
    }
  }
  u32 p = (g_pool_next + align - 1) / align * align;
  if (static_cast<u64>(p) + size > kPool + kPoolSize) {
    ctx.r3.u64 = 0;
    return;
  }
  g_pool_next = p + size;
  g_pool_size[p] = size;
  ctx.r3.u64 = p;
}
extern "C" REX_FUNC(sub_82655A58) {
  std::lock_guard<std::mutex> lock(g_pool_mu);
  g_freed.push_back(ctx.r3.u32);
  g_pool_free.push_back({ctx.r3.u32, g_pool_size[ctx.r3.u32]});
}

int main() {
  std::printf("== sound heap: ports against the generated originals\n");
  for (uint32_t seed = 0; seed < 1500; ++seed) EquivalenceRun(seed, 400);
  std::printf("  %d runs to the end, %d stopped where the game's code would corrupt its heap; %ld calls equal\n",
              g_runs_full, g_runs_stopped, g_ops_equal);
  EXPECT(g_ops_equal > 80000, "too few equal calls (%ld): the runs stop too early to show much", g_ops_equal);
  std::printf("== sound heap: growth\n");
  GrowthTests();
  std::printf(g_fail ? "test_soundheap: %d FAILED\n" : "test_soundheap: all passed\n", g_fail);
  return g_fail ? 1 : 0;
}
