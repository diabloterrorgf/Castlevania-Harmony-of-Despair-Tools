// openhod: the scene layer ports (src/hod/ports/drawlayers.cpp) against the game's generated originals
// (gen/drawlayers.inc): the add sub_82472478, the push sub_8261BE98 and the frame's clear sub_82472688
// (the game's code up to 4096 pictures, one pass past that). Below 4096 pictures a layer both give the same bytes and
// the same calls; past it the add and the push go on while there is memory, and the clear leaves the draw vector, the entries and the
// calls as the game's clear does on the same (bigger) layer.
#include "gen_harness.h"

#include <cstring>
#include <mutex>
#include <random>
#include <thread>
#include <vector>

#include "../ports/drawlayers.h"
#include "../ports/leftout.h"
#include "../ports/offscreen.h"

extern "C" REX_FUNC(sub_825FC4B0);
extern "C" REX_FUNC(sub_823916C0);
extern "C" REX_FUNC(sub_8222BCC8);
extern "C" REX_FUNC(sub_825FC588);
extern "C" REX_FUNC(sub_82755080);
extern "C" REX_FUNC(sub_826151C0);
extern "C" REX_FUNC(sub_82615228);
extern "C" REX_FUNC(sub_8261BFF8);
extern "C" REX_FUNC(__savegprlr_29);
extern "C" REX_FUNC(__restgprlr_29);

#include "gen/drawlayers.inc"

// the ports (drawlayers.cpp built with HOD_PORT_TEST)
extern "C" REX_FUNC(sub_82472478);
extern "C" REX_FUNC(sub_82472688);
extern "C" REX_FUNC(sub_8261BE98);

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace dl = hod::drawlayers;

namespace {

constexpr u32 kGlobals = 0x8291C000, kGlobalsSize = 0x2000;  // the renderer pointer 0x8291D9B8
constexpr u32 kHeapGlobals = 0x828F5000;                      // [0x828F5778 + 44]: the heap the add allocates from
constexpr u32 kRenderer = 0x40000000, kRendererSize = 0x2000;
constexpr u32 kVecObjs = 0x40001000;  // the draw vector objects, 32 bytes apart
constexpr u32 kHeap = 0x50000000, kHeapSize = 0x4000000;
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000;

struct World {
  GuestMem m;
  u32 next = kHeap;
  std::vector<u32> allocs, frees, releases;
  int fail_alloc_at = -1;  // the allocation (0-based) that returns 0
  std::vector<u32> vallocs, vfrees;  // the draw vectors' blocks
  int fail_valloc_at = -1;
  World() {
    m.Map(kGlobals, kGlobalsSize);
    m.Map(kHeapGlobals, 0x1000);
    m.Map(kRenderer, kRendererSize);
    m.Map(kHeap, kHeapSize);
    m.Map(kStack, kStackSize);
    m.W32(dl::kRendererGlobal, kRenderer);
    m.W32(0x828F5778 + 44, 0x12345678);
    for (u32 l = 0; l < dl::kLayers; l++) m.W32(kRenderer + dl::kDrawVecFirst + 4 * l, kVecObjs + 32 * l);
  }
  u8* base() { return m.base(); }
  u32 R(u32 a) { return m.R32(a); }
  u32 Alloc(u32 size) {
    const u32 a = next;
    next += (size + 15) & ~15u;
    return a;
  }
  u32 List(u32 layer) { return kRenderer + dl::kLayerFirst + dl::kLayerSize * layer; }
  u32 Count(u32 layer) { return (R(List(layer) + 8) - R(List(layer) + 4)) / 4; }
  u32 Vec(u32 layer) { return kVecObjs + 32 * layer; }
  // the draw vector: `pics` in a block of `cap` slots
  void SetVec(u32 layer, const std::vector<u32>& pics, u32 cap) {
    const u32 v = Vec(layer), b = Alloc(cap * 4);
    for (u32 i = 0; i < pics.size(); i++) m.W32(b + 4 * i, pics[i]);
    m.W32(v + 4, b);
    m.W32(v + 8, b + 4 * (u32)pics.size());
    m.W32(v + 12, b + 4 * cap);
  }
  std::vector<u32> VecPics(u32 layer) {
    std::vector<u32> out;
    for (u32 a = R(Vec(layer) + 4); a < R(Vec(layer) + 8); a += 4) out.push_back(R(a));
    return out;
  }
};
World* g_w = nullptr;
std::mutex g_heap_mu;  // (the heap's own lock)

}  // namespace

// the game's functions the copies call: fakes on the world's guest memory
extern "C" REX_FUNC(sub_825FC4B0) {  // alloc(heap, size, 0)
  EXPECT(ctx.r3.u32 == 0x12345678, "alloc from the game's heap (%08X)", ctx.r3.u32);
  const std::lock_guard<std::mutex> lock(g_heap_mu);
  const int at = (int)g_w->allocs.size();
  const u32 a = at == g_w->fail_alloc_at ? 0 : g_w->Alloc(ctx.r4.u32);
  g_w->allocs.push_back(a);
  ctx.r3.u64 = a;
}
extern "C" REX_FUNC(sub_823916C0) {  // the MSVC vector's insert(vec, where, &value) of one value, growing x1.5
  World& w = *g_w;
  const u32 v = ctx.r3.u32, where = ctx.r4.u32, value = w.R(ctx.r5.u32);
  const u32 b = w.R(v + 4), e = w.R(v + 8), c = w.R(v + 12);
  const u32 size = b ? (e - b) / 4 : 0, cap = b ? (c - b) / 4 : 0, at = b ? (where - b) / 4 : 0;
  std::vector<u32> old;
  for (u32 i = 0; i < size; i++) old.push_back(w.R(b + 4 * i));
  old.insert(old.begin() + at, value);
  if (size + 1 > cap) {
    const u32 ncap = std::max(cap + cap / 2, size + 1);
    const u32 nb = w.Alloc(ncap * 4);  // (the game's takes and frees its blocks on the same heap as the entries)
    w.allocs.push_back(nb);
    if (b) w.frees.push_back(b);
    w.m.W32(v + 4, nb);
    w.m.W32(v + 12, nb + 4 * ncap);
  }
  const u32 nb = w.R(v + 4);
  for (u32 i = 0; i < old.size(); i++) w.m.W32(nb + 4 * i, old[i]);
  w.m.W32(v + 8, nb + 4 * (u32)old.size());
}
extern "C" REX_FUNC(sub_8261BFF8) { EXPECT(false, "the game's push reached its growth"); }
// the renderer's allocator(size, alignment) and its free
extern "C" REX_FUNC(sub_826151C0) {
  EXPECT(ctx.r4.u32 == 4, "826151C0: alignment %u", ctx.r4.u32);
  const u32 a = (int)g_w->vallocs.size() == g_w->fail_valloc_at ? 0 : g_w->Alloc(ctx.r3.u32);
  g_w->vallocs.push_back(a);
  ctx.r3.u64 = a;
}
extern "C" REX_FUNC(sub_82615228) { g_w->vfrees.push_back(ctx.r3.u32); }
extern "C" REX_FUNC(sub_8222BCC8) { g_w->releases.push_back(ctx.r3.u32); }
extern "C" REX_FUNC(sub_825FC588) {
  const std::lock_guard<std::mutex> lock(g_heap_mu);
  g_w->frees.push_back(ctx.r3.u32); }
extern "C" REX_FUNC(sub_82755080) {  // memmove_s(dst, dst size, src, count)
  EXPECT(ctx.r6.u32 <= ctx.r4.u32, "memmove_s within the destination (%u of %u)", ctx.r6.u32, ctx.r4.u32);
  std::memmove(base + ctx.r3.u32, base + ctx.r5.u32, ctx.r6.u32);
}
extern "C" REX_FUNC(__savegprlr_29) { gen___savegprlr_29(ctx, base); }
extern "C" REX_FUNC(__restgprlr_29) { gen___restgprlr_29(ctx, base); }
// the game's clear for the port's __imp__ call
extern "C" REX_FUNC(__imp__sub_82472688) { gen_sub_82472688(ctx, base); }

namespace {

// A stand-in of depth `depth` added by the thread whose stack is at `sp`
bool StandIn(World& w, u32 layer, u32 depth, u32 sp = kStack + kStackSize - 0x100) {
  PPCContext c = NewContext(sp);
  return dl::AddStandIn(c, w.base(), layer, depth, 1, 2, 3, 4);
}
bool IsStandIn(World& w, u32 entry) { return w.R(entry) == entry + 8 - hod::offscreen::kPicFlags; }

void Call(World& w, void (*f)(PPCContext&, u8*), u32 r3, u32 r4, u32 r5) {
  g_w = &w;
  PPCContext c = NewContext(kStack + kStackSize - 0x100);
  c.r3.u64 = r3;
  c.r4.u64 = r4;
  c.r5.u64 = r5;
  c.r26.u64 = 0x2626;
  c.r31.u64 = 0x3131;
  c.lr = 0x82FFFF00;
  const u32 sp = c.r1.u32;
  f(c, w.base());
  EXPECT(c.r1.u32 == sp, "the stack pointer moved (%08X, was %08X)", c.r1.u32, sp);
  EXPECT(c.r26.u64 == 0x2626 && c.r31.u64 == 0x3131, "r26 / r31 not kept");
}

u32 Pic(u32 i) { return 0x60000000 + i * 0x10; }

// the layer's entries {picture, flag}
std::vector<std::pair<u32, u32>> Entries(World& w, u32 layer) {
  std::vector<std::pair<u32, u32>> out;
  for (u32 a = w.R(w.List(layer) + 4); a < w.R(w.List(layer) + 8); a += 4) {
    const u32 e = w.R(a);
    out.push_back({e ? w.R(e) : 0, e ? w.m.base()[e + 4] : 0xFF});
  }
  return out;
}

// the add: n pictures into a layer on the port and the original
void Adds(World& a, World& b, u32 layer, u32 n) {
  for (u32 i = 0; i < n; i++) {
    Call(a, sub_82472478, Pic(i), layer, i % 3 == 0);
    Call(b, gen_sub_82472478, Pic(i), layer, i % 3 == 0);
  }
}

// a layer of n pictures (by the port's add), and its draw vector holding them (as the push leaves it) with `extra`
// pictures of no entry between them
void MakeLayer(World& w, u32 layer, u32 n, u32 extra, u32 flag_every) {
  for (u32 i = 0; i < n; i++) Call(w, sub_82472478, Pic(i), layer, flag_every && i % flag_every == 0);
  std::vector<u32> v;
  for (u32 i = 0; i < n; i++) {
    v.push_back(Pic(i));
    if (extra && i % (n / extra + 1) == 0) v.push_back(0x68000000 + i);
  }
  w.SetVec(layer, v, (u32)v.size() + 16);
}

// the clear on the port and the original: same draw vector, same entries freed and released in the same order
void SameClear(World& a, World& b, u32 layer, const char* what) {
  const u32 list = a.List(layer);
  Call(a, sub_82472688, kRenderer, list, layer);
  Call(b, gen_sub_82472688, kRenderer, list, layer);
  EXPECT(a.VecPics(layer) == b.VecPics(layer), "%s: the draw vector (%zu pictures, the game's %zu)", what,
         a.VecPics(layer).size(), b.VecPics(layer).size());
  EXPECT(a.R(list + 8) == b.R(list + 8) && a.R(list + 8) == a.R(list + 4), "%s: the list emptied", what);
  EXPECT(a.frees == b.frees, "%s: the same entries freed in order (%zu, the game's %zu)", what, a.frees.size(),
         b.frees.size());
  EXPECT(a.releases == b.releases, "%s: the same pictures released in order (%zu, the game's %zu)", what,
         a.releases.size(), b.releases.size());
  bool zero = true;
  for (u32 at = a.R(list + 4); at < a.R(list + 4) + 4 * (u32)a.frees.size(); at += 4) zero &= a.R(at) == 0;
  EXPECT(zero, "%s: the entry slots zeroed", what);
}

}  // namespace

int main() {
  std::setvbuf(stdout, nullptr, _IONBF, 0);  // (a crash keeps the lines before it)
  // ---- stand-ins among the pictures: the list has the order of the calls, the clear frees the pictures' entries only,
  // the next frame takes the same slots again
  for (const u32 n : {1u, 40u, 3000u, 4096u, 9000u, 30000u}) {
    dl::NewLaunch();
    World a, b;  // (b: the same pictures without the stand-ins, cleared by the game)
    g_w = &a;
    std::mt19937 rng(n);
    for (int frame = 0; frame < 3; frame++) {
      std::vector<u32> want;  // a picture, or a stand-in's depth
      const size_t allocs = a.allocs.size();
      a.frees.clear(), a.releases.clear(), b.frees.clear(), b.releases.clear();
      std::vector<u32> reals;
      for (u32 i = 0; i < n; i++) {
        if (rng() % 4) {
          g_w = &a;
          EXPECT(StandIn(a, 3, i + 1), "a stand-in added");
          want.push_back(i + 1);
        } else {
          Call(a, sub_82472478, Pic(i), 3, i % 3 == 0);
          Call(b, sub_82472478, Pic(i), 3, i % 3 == 0);
          want.push_back(Pic(i)), reals.push_back(Pic(i));
        }
      }
      EXPECT(a.Count(3) == n, "%u entries (%u)", n, a.Count(3));
      std::vector<u32> got, vec, real_entries;
      for (u32 i = 0; i < a.Count(3); i++) {
        const u32 e = a.R(a.R(a.List(3) + 4) + 4 * i), p = a.R(e);
        const bool s = IsStandIn(a, e);
        EXPECT(!s || (hod::offscreen::IsStandIn(a.base(), p) && a.R(p + 416) == 1 && a.R(p + 420) == 0 && a.R(p + 392) == 0 &&
                      a.m.base()[e + 4] == 0 && a.R(p + 436) == 0x40800000), "a stand-in's fields");
        got.push_back(s ? a.R(p + 412) : p), vec.push_back(p);
        if (!s) real_entries.push_back(e);
      }
      EXPECT(got == want, "%u, frame %d: the list in the order of the calls", n, frame);
      if (frame) EXPECT(a.allocs.size() - allocs <= reals.size() + 4, "  no memory for a stand-in after the first frame");
      vec.insert(vec.begin() + vec.size() / 2, 0x68000000), reals.insert(reals.begin() + reals.size() / 2, 0x68000000);
      a.SetVec(3, vec, (u32)vec.size() + 4), b.SetVec(3, reals, (u32)reals.size() + 4);
      a.frees.clear();
      Call(a, sub_82472688, kRenderer, a.List(3), 3);
      Call(b, gen_sub_82472688, kRenderer, b.List(3), 3);
      EXPECT(a.frees == real_entries, "  the pictures' entries freed in order (%zu of %zu)", a.frees.size(), real_entries.size());
      EXPECT(a.releases == b.releases, "  the same pictures released as without stand-ins");
      EXPECT(a.VecPics(3) == std::vector<u32>{0x68000000} && b.VecPics(3) == a.VecPics(3), "  the draw vector: what was not the layer's");
      EXPECT(a.Count(3) == 0, "  the list emptied");
    }
  }
  // ---- four threads into one layer: every entry in, each thread's own order kept, no slot given twice
  for (int round = 0; round < 20; round++) {
    dl::NewLaunch();
    World a;
    g_w = &a;
    constexpr u32 kEach = 6000;
    std::mutex layer_lock;  // (sub_82472DC8's, around the pictures' add)
    std::vector<std::thread> ts;
    for (u32 t = 0; t < 4; t++)
      ts.emplace_back([&, t] {
        const u32 sp = kStack + 0x2000 * (t + 1);
        for (u32 i = 0; i < kEach; i++) {
          const u32 id = t << 20 | i;
          if (i % 5) {
            (void)StandIn(a, 5, id, sp);
          } else {
            PPCContext c = NewContext(sp);
            c.r3.u64 = 0x60000000 + id, c.r4.u64 = 5, c.r5.u64 = 0;
            const std::lock_guard<std::mutex> lock(layer_lock);
            sub_82472478(c, a.base());
          }
        }
      });
    for (auto& t : ts) t.join();
    EXPECT(a.Count(5) == 4 * kEach, "four threads: every entry is in (%u)", a.Count(5));
    u32 next[4] = {};
    bool ordered = true;
    for (u32 i = 0; i < a.Count(5); i++) {
      const u32 e = a.R(a.R(a.List(5) + 4) + 4 * i), p = a.R(e);
      const u32 id = IsStandIn(a, e) ? a.R(p + 412) : p - 0x60000000;
      const u32 t = id >> 20;
      ordered &= t < 4 && next[t & 3]++ == (id & 0xFFFFF) && IsStandIn(a, e) == (id % (1 << 20) % 5 != 0);
    }
    EXPECT(ordered, "  each thread's own in order");
    a.SetVec(5, {}, 4), a.frees.clear();
    Call(a, sub_82472688, kRenderer, a.List(5), 5);
    EXPECT(a.frees.size() == 4 * kEach / 5 && a.Count(5) == 0, "  cleared (%zu freed)", a.frees.size());
  }
  {  // no memory: nothing added, the next one goes in; a layer without a draw vector is cleared too
    dl::NewLaunch();
    World a;
    g_w = &a;
    a.fail_alloc_at = 0;
    EXPECT(!StandIn(a, 2, 7) && a.Count(2) == 0, "no memory for a block: no stand-in");
    a.fail_alloc_at = 2;  // (the block is had, the list not)
    EXPECT(!StandIn(a, 2, 7) && a.Count(2) == 0, "no memory for the list: no stand-in");
    EXPECT(StandIn(a, 2, 8) && a.Count(2) == 1, "  with memory again");
    Call(a, sub_82472478, Pic(1), 2, 1);
    a.m.W32(kRenderer + dl::kDrawVecFirst + 4 * 2, 0), a.frees.clear();
    Call(a, sub_82472688, kRenderer, a.List(2), 2);
    EXPECT(a.Count(2) == 0 && a.frees.size() == 1 && a.releases == std::vector<u32>{Pic(1)}, "no draw vector: cleared");
    dl::NewLaunch();
  }
  // ---- the add: the game's bytes and calls below 4096
  {
    World a, b;
    Adds(a, b, 3, 4096);
    EXPECT(a.Count(3) == 4096 && b.Count(3) == 4096, "4096 added (%u, the game's %u)", a.Count(3), b.Count(3));
    EXPECT(Entries(a, 3) == Entries(b, 3), "the same entries");
    EXPECT(a.allocs == b.allocs && a.frees == b.frees, "the same allocations and frees");
    EXPECT(a.R(a.List(3) + 4) == b.R(b.List(3) + 4) && a.R(a.List(3) + 12) == b.R(b.List(3) + 12),
           "the same list block and capacity");
    // past 4096: the game drops, the port adds
    Adds(a, b, 3, 10);
    EXPECT(b.Count(3) == 4096, "the game drops the 4097th (%u)", b.Count(3));
    EXPECT(a.Count(3) == 4106, "the port adds past 4096 (%u)", a.Count(3));
    const auto e = Entries(a, 3);
    EXPECT(e[4096].first == Pic(0) && e[4096].second == 1 && e[4105].first == Pic(9) && e[4105].second == 1,
           "  its entries {picture, flag}");
  }
  {  // a layer of 40,000: added, pushed and cleared
    World a;
    constexpr u32 n = 40000;
    for (u32 i = 0; i < n; i++) Call(a, sub_82472478, Pic(i), 0, i % 5 == 0);
    EXPECT(a.Count(0) == n, "40000 pictures in a layer (%u)", a.Count(0));
    for (const auto& e : Entries(a, 0)) Call(a, sub_8261BE98, a.Vec(0), e.first, 0);
    const auto v = a.VecPics(0);
    bool same = v.size() == n;
    for (u32 i = 0; same && i < n; i++) same = v[i] == Pic(i);
    EXPECT(same, "  all of them in the draw vector, in order (%zu)", v.size());
    a.frees.clear();
    Call(a, sub_82472688, kRenderer, a.List(0), 0);
    EXPECT(a.Count(0) == 0 && a.VecPics(0).empty() && a.frees.size() == n && a.releases.size() == n / 5,
           "  cleared: %zu entries freed, %zu pictures released", a.frees.size(), a.releases.size());
    EXPECT(hod::leftout::FrameEnd() == 0, "  none left out");
  }
  {  // no memory for an entry: no entry, the picture counted (the game adds a 0 entry)
    World a;
    for (u32 i = 0; i < 2; i++) Call(a, sub_82472478, Pic(i), 1, 0);
    a.fail_alloc_at = (int)a.allocs.size();
    Call(a, sub_82472478, Pic(2), 1, 0);
    Call(a, sub_82472478, Pic(3), 1, 1);
    const auto e = Entries(a, 1);
    EXPECT(hod::leftout::FrameEnd() == 1, "no memory for an entry: counted");
    EXPECT(!e.empty() && e.back() == std::make_pair(Pic(3), 1u), "  the next picture goes in");
    for (const auto& x : e) EXPECT(x.first != 0 && x.first != Pic(2), "  no 0 entry, not the one left out");
    Call(a, sub_82472688, kRenderer, a.List(1), 1);
    EXPECT(a.releases == std::vector<u32>{Pic(3)}, "  without its flag it is never released");
  }
  {  // no memory for the list's growth: the list as it was, the entry freed again
    World a;
    Call(a, sub_82472478, Pic(0), 1, 0);  // entry, list of 1
    const u32 l = a.List(1), b0 = a.R(l + 4), e0 = a.R(l + 8), c0 = a.R(l + 12);
    a.frees.clear();
    a.fail_alloc_at = (int)a.allocs.size() + 1;  // the entry is made, the bigger list is not
    const u32 at = (u32)a.allocs.size();
    Call(a, sub_82472478, Pic(1), 1, 1);
    EXPECT(a.R(l + 4) == b0 && a.R(l + 8) == e0 && a.R(l + 12) == c0, "no memory to grow the list: untouched");
    EXPECT(a.frees == std::vector<u32>{a.allocs[at]}, "  its entry freed");
    EXPECT(hod::leftout::FrameEnd() == 1, "  the picture counted");
    EXPECT(a.releases.empty(), "  not released yet: its caller may still use it");
    Call(a, sub_82472688, kRenderer, a.List(0), 0);
    EXPECT(a.releases.empty(), "  nor at another layer's clear");
    Call(a, sub_82472688, kRenderer, a.List(1), 1);
    EXPECT(a.releases == std::vector<u32>{Pic(1)}, "  its flag: released at its layer's clear");
    Call(a, sub_82472688, kRenderer, a.List(1), 1);
    EXPECT(a.releases.size() == 1, "  once");
  }
  // ---- the push: the game's up to the vector's capacity, then it grows (the game drops)
  {
    World a, b;
    for (World* w : {&a, &b}) w->SetVec(3, {}, 4096);
    const u32 block = a.R(a.Vec(3) + 4);
    for (u32 i = 0; i < 4100; i++) {
      Call(a, sub_8261BE98, a.Vec(3), i == 50 ? 0 : Pic(i), 0);
      Call(b, gen_sub_8261BE98, b.Vec(3), i == 50 ? 0 : Pic(i), 0);
      if (i == 4096) {  // (one 0 picture skipped: 4096 in)
        EXPECT(a.VecPics(3) == b.VecPics(3) && b.VecPics(3).size() == 4096, "push: the game's bytes up to 4096");
        EXPECT(a.R(a.Vec(3) + 4) == block && a.vallocs.empty(), "  in the game's own block");
      }
    }
    EXPECT(b.VecPics(3).size() == 4096, "push: the game drops past the capacity");
    EXPECT(a.VecPics(3).size() == 4099 && a.VecPics(3).back() == Pic(4099), "push: the port grows (%zu)",
           a.VecPics(3).size());
    EXPECT(a.vfrees == std::vector<u32>{block} && a.vallocs.size() == 1, "  one new block, the old one freed");
    EXPECT(a.R(a.Vec(3) + 12) - a.R(a.Vec(3) + 4) == 4 * 6144, "  half as much again");
  }
  {  // 40,000 pictures in one layer's vector, from an empty vector object too
    World a;
    bool same = true;
    for (u32 i = 0; i < 40000; i++) Call(a, sub_8261BE98, a.Vec(0), Pic(i), 0);
    const auto v = a.VecPics(0);
    for (u32 i = 0; i < v.size(); i++) same &= v[i] == Pic(i);
    EXPECT(v.size() == 40000 && same, "push: 40000 pictures in order (%zu)", v.size());
    EXPECT(a.vfrees.size() + 1 == a.vallocs.size(), "  every old block freed once");
  }
  {  // no memory: the vector stays as it was, the picture counted; with memory again it goes on
    World a;
    a.SetVec(2, {Pic(1), Pic(2)}, 2);
    a.fail_valloc_at = 0;
    const u32 b0 = a.R(a.Vec(2) + 4), e0 = a.R(a.Vec(2) + 8), c0 = a.R(a.Vec(2) + 12);
    Call(a, sub_8261BE98, a.Vec(2), Pic(3), 0);
    EXPECT(a.R(a.Vec(2) + 4) == b0 && a.R(a.Vec(2) + 8) == e0 && a.R(a.Vec(2) + 12) == c0 && a.vfrees.empty(),
           "push without memory: the vector untouched");
    EXPECT(hod::leftout::FrameEnd() == 1 && hod::leftout::FrameEnd() == 0, "  the picture counted once");
    Call(a, sub_8261BE98, a.Vec(2), Pic(4), 0);
    EXPECT((a.VecPics(2) == std::vector<u32>{Pic(1), Pic(2), Pic(4)}), "  the next one goes in");
  }
  // ---- the clear: the game's code up to 4096 pictures
  {
    World a, b;
    MakeLayer(a, 2, 3000, 40, 5);
    MakeLayer(b, 2, 3000, 40, 5);
    SameClear(a, b, 2, "3000 pictures");
  }
  {
    World a, b;
    MakeLayer(a, 4, 4096, 0, 2);
    MakeLayer(b, 4, 4096, 0, 2);
    SameClear(a, b, 4, "4096 pictures");
  }
  // ---- past 4096: the one-pass clear leaves what the game's clear leaves
  {
    World a, b;
    MakeLayer(a, 5, 6000, 0, 0);
    MakeLayer(b, 5, 6000, 0, 0);
    SameClear(a, b, 5, "6000 pictures, no flags");
    EXPECT(a.VecPics(5).empty(), "  the draw vector empty");
    EXPECT(dl::HighWater() >= 6000, "  the high-water mark (%u)", dl::HighWater());
  }
  {
    World a, b;
    MakeLayer(a, 6, 12018, 300, 7);
    MakeLayer(b, 6, 12018, 300, 7);
    SameClear(a, b, 6, "12018 pictures, released ones, 300 others in the draw vector");
    bool others = !a.VecPics(6).empty();
    for (u32 p : a.VecPics(6)) others &= p >= 0x68000000;
    EXPECT(others, "  only the others kept (%zu)", a.VecPics(6).size());
  }
  {  // a picture in the layer twice, in the draw vector twice: every copy out (the game leaves stale entries), the
     // same frees and releases
    World a, b;
    for (World* w : {&a, &b}) {
      MakeLayer(*w, 7, 5000, 3, 9);
      Call(*w, sub_82472478, Pic(10), 7, 1);
      auto v = w->VecPics(7);
      v.push_back(Pic(10));
      w->SetVec(7, v, (u32)v.size() + 4);
      w->frees.clear();
    }
    Call(a, sub_82472688, kRenderer, a.List(7), 7);
    Call(b, gen_sub_82472688, kRenderer, b.List(7), 7);
    EXPECT(a.VecPics(7).size() == 3, "a picture twice: only the 3 others stay (%zu; the game's %zu)",
           a.VecPics(7).size(), b.VecPics(7).size());
    EXPECT(a.frees == b.frees && a.releases == b.releases, "  the same frees and releases");
  }
  {  // a picture in the layer twice but in the draw vector once
    World a, b;
    for (World* w : {&a, &b}) {
      MakeLayer(*w, 8, 5000, 20, 3);
      Call(*w, sub_82472478, Pic(11), 8, 1);
    }
    SameClear(a, b, 8, "a picture added twice, drawn once");
  }
  {  // a 0 picture and a picture missing from the draw vector
    World a, b;
    for (World* w : {&a, &b}) {
      MakeLayer(*w, 9, 4500, 0, 4);
      Call(*w, sub_82472478, 0, 9, 1);
      Call(*w, sub_82472478, Pic(99999), 9, 1);
    }
    SameClear(a, b, 9, "a 0 picture, a picture not drawn");
  }
  {  // a 0 entry (the port makes none): passed over, as the game does
    World a, b;
    for (World* w : {&a, &b}) {
      MakeLayer(*w, 10, 4500, 0, 0);
      w->m.W32(w->R(w->List(10) + 4) + 4 * 4200, 0);
    }
    a.frees.clear();
    b.frees.clear();
    // (the game's clear reads through the 0 entry: guest page 0 is mapped here so both read the same zeros)
    a.m.Map(0, 0x1000);
    b.m.Map(0, 0x1000);
    SameClear(a, b, 10, "a 0 entry");
  }
  {  // an empty draw vector
    World a, b;
    for (World* w : {&a, &b}) {
      MakeLayer(*w, 1, 5000, 0, 2);
      w->SetVec(1, {}, 4);
    }
    SameClear(a, b, 1, "an empty draw vector");
  }
  // ---- RemoveAll
  {
    World w;
    g_w = &w;
    w.SetVec(0, {5, 1, 2, 5, 3}, 8);
    const u32 pics[] = {1, 3, 0};
    const u32 v0 = w.R(w.Vec(0) + 4);
    u32 ne = dl::RemoveAll(w.base(), v0, w.R(w.Vec(0) + 8), pics, 3);
    EXPECT(ne == v0 + 12 && w.R(v0) == 5 && w.R(v0 + 4) == 2 && w.R(v0 + 8) == 5, "RemoveAll: 5 2 5 kept in order");
    const u32 dup[] = {5};
    ne = dl::RemoveAll(w.base(), v0, ne, dup, 1);
    EXPECT(ne == v0 + 4 && w.R(v0) == 2, "RemoveAll: every copy out");
  }
  std::printf("%s: draw layers (%d failures)\n", g_fail ? "FAIL" : "PASS", g_fail);
  return g_fail ? 1 : 0;
}
