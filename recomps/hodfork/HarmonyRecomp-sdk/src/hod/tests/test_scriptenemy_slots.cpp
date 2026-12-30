// OpenHoD: what a script enemy's body answers the game (scriptenemy/body_slots.inc, body.cpp), entry by entry beside the
// official library's own function (gen/scriptenemy_lib.inc, from the Zombie's module): the same random object, parts and
// arguments, and afterwards the same result and the same memory. The entries an enemy answers itself (its set-up, think,
// death, ...) are test_scriptenemy_game.cpp's.
#include "gen_harness.h"

#include <cmath>
#include <functional>
#include <map>
#include <random>

#include "../scriptenemy/body.h"

using gen_harness::GuestMem;
using gen_harness::NewContext;

namespace {
constexpr u32 kObj = 0x40000000, kObjBytes = 17600, kParts = 0x40010000, kBufs = 0x40020000, kArgs = 0x40030000;
constexpr u32 kStack = 0x70000000, kPart = 132, kNext = 0x40040000;
constexpr u32 kTable = 0x40048000, kFn = 0x90000000;  // the library's functions call each other through the object's table
struct World {
  GuestMem m;
  u32 next = kNext;
  std::vector<PPCContext> saved;
  World() {
    m.Map(kObj, 0x50000);
    m.Map(kStack, 0x10000);
    m.Map(0x88400000, 0x40000);  // the library's image: its constants (all 0 but the ones below)
    m.W32(0x88401CF4, 0x3F800000);  // 1.0
  }
};
World* g_w = nullptr;
PPCRegister& GR(PPCContext& c, int n) { return n == 3 ? c.r3 : (n < 3 ? (&c.r0)[n] : (&c.r4)[n - 4]); }
}  // namespace

#define SAVE(n)                                                     \
  extern "C" REX_FUNC(__savegprlr_##n) { g_w->saved.push_back(ctx); } \
  extern "C" REX_FUNC(__restgprlr_##n) {                            \
    PPCContext s = g_w->saved.back();                               \
    g_w->saved.pop_back();                                          \
    for (int i = n; i <= 31; ++i) GR(ctx, i) = GR(s, i);            \
    ctx.lr = s.r12.u64;                                             \
  }
SAVE(23) SAVE(26) SAVE(28) SAVE(29)
#define NEVER(f)                                                                    \
  extern "C" REX_FUNC(f) {                                                          \
    std::printf("FAIL: the library called " #f ", which this test never gets to\n"); \
    std::abort();                                                                   \
  }
NEVER(sub_884121B8) NEVER(sub_88412788) NEVER(sub_88412820) NEVER(sub_88412900) NEVER(sub_88412958) NEVER(sub_88414B28)
NEVER(sub_88416E68) NEVER(sub_8841A338)
NEVER(sub_82441500) NEVER(sub_8245BE70)   // (the lists have room: nothing is allocated)
// (what a script's calls ask of the game: test_scriptenemy_game.cpp, test_enemyhost.cpp)
NEVER(sub_8225B080) NEVER(sub_8225B0C8) NEVER(sub_8225B150) NEVER(sub_823C2178) NEVER(sub_823C2340) NEVER(sub_8224E890) NEVER(sub_822438F0)
NEVER(sub_825C0818) NEVER(sub_82250AD8) NEVER(sub_82239218) NEVER(sub_825FC4B0) NEVER(sub_8222DD18) NEVER(sub_8223F8C8)
NEVER(sub_822328E8) NEVER(sub_82543130) NEVER(sub_825912B8) NEVER(sub_8248DB90) NEVER(sub_8259B9C0) NEVER(sub_82486F58)

#include "gen/scriptenemy_lib.inc"

namespace {
struct Ref {
  int slot;
  PPCFunc* fn;
};
#define X(n, f) {n, &gen_##f},
const Ref kLib[] = {
#include "scriptenemy_lib_slots.inc"
};
#undef X

std::mt19937_64 g_rng(20261223);
u32 R() { return static_cast<u32>(g_rng()); }
u32 Below(u32 n) { return R() % n; }

// size of the elements each vector holds (the rest: 12)
const std::map<u32, u32> kElement = {{396, 36}, {416, 32}, {436, 52}, {268, 4}, {456, 60}};
constexpr u32 kVectors[] = {220, 236, 252, 268, 284, 300, 316, 332, 348, 364, 380, 396, 416, 436, 456, 724, 17436, 17544};

void Fill(World& w) {
  // (no float anywhere is a signalling NaN: the two copy those differently and the game has none)
  const auto word = [] {
    u32 v = R();
    if ((v & 0x7F800000) == 0x7F800000) v ^= 0x40000000;
    return v;
  };
  for (u32 a = kObj; a < kArgs + 0x1000; a += 4)
    if (a < kObj + kObjBytes || a >= kParts) w.m.W32(a, word());
  u32 at = kBufs;
  for (u32 v : kVectors) {
    const auto it = kElement.find(v);
    const u32 size = it == kElement.end() ? 12 : it->second, n = Below(4);
    w.m.W32(kObj + v + 4, at), w.m.W32(kObj + v + 8, at + n * size), w.m.W32(kObj + v + 12, at + 4 * size);
    at += 4 * size + 16;
  }
  for (u32 l : {692u, 708u}) {
    const u32 first = kParts + (l == 692 ? 0 : 0x1000), n = 2 + Below(3);
    w.m.W32(kObj + l + 4, first), w.m.W32(kObj + l + 8, first + n * kPart), w.m.W32(kObj + l + 12, first + 8 * kPart);
  }
  w.m.W32(kObj, kTable);
  for (u32 i = 0; i < 309; ++i) w.m.W32(kTable + 4 * i, kFn + 4 * i);
  for (u32 c : {412u, 432u, 452u}) w.m.W32(kObj + c, Below(4));
  if (Below(2))
    for (u32 s : {72u, 76u, 80u, 84u, 88u, 92u, 17392u, 17396u, 17400u, 17524u, 17528u, 17564u}) w.m.W32(kObj + s, 0);
  if (Below(2)) w.m.W32(kObj + 17404, 0xFFFFFFFF);
  w.m.W8(kObj + 61, 0);   // (a boss answers three of them its own way: test_scriptenemy_game.cpp)
}

// Entries whose r3 is no answer (the library leaves an address or a loaded word there)
bool Answers(int slot, const World& before, const PPCContext& ours, const PPCContext& lib) {
  (void)before;
  return ours.r3.u32 == lib.r3.u32 || slot < 0;
}
}  // namespace

int main() {
  // what each entry gives back: 'r' a word, 'b' a byte, 'f' a float, 'v' nothing
  const auto kind = [](int s) -> char {
    static const std::map<char, std::vector<std::pair<int, int>>> k = {
        {'f', {{26, 26}, {127, 127}, {149, 157}, {171, 171}, {241, 244}, {254, 254}, {258, 258}, {272, 275}}},
        {'v', {{1, 1}, {4, 6}, {9, 9}, {15, 15}, {17, 17}, {19, 19}, {25, 25}, {27, 31}, {34, 34}, {37, 37}, {39, 39}, {41, 44},
               {46, 50}, {55, 63}, {75, 75}, {82, 83}, {86, 86}, {88, 90}, {98, 102}, {107, 113}, {121, 126}, {128, 147},
               {160, 163}, {166, 167}, {169, 169}, {172, 173}, {175, 175}, {177, 178}, {180, 201}, {203, 203}, {205, 206},
               {208, 227}, {291, 293}, {296, 296}, {299, 301}, {304, 305}, {308, 308}}},
    };
    for (const auto& [c, rs] : k)
      for (auto [a, b] : rs)
        if (s >= a && s <= b) return c;
    return 'r';
  };
  gen_harness::g_resolve = [](u32 fn) -> PPCFunc* {
    for (const Ref& r : kLib)
      if (kFn + 4 * r.slot == fn) return r.fn;
    return nullptr;
  };
  World a, b;
  int compared = 0, slots = 0;
  for (const Ref& r : kLib) {
    PPCFunc* ours = hod::scriptenemy::SlotForTest(r.slot);
    EXPECT(ours, "entry %d is missing", r.slot);
    if (!ours || r.slot == 31) continue;   // (31: an enemy's own here)
    ++slots;
    for (int round = 0; round < 200; ++round) {
      Fill(a);
      b.m.CopyFrom(a.m);
      PPCContext c = NewContext(kStack + 0x8000);
      const bool out_first = r.slot == 18 || r.slot == 158 || (r.slot >= 238 && r.slot <= 240) || (r.slot >= 269 && r.slot <= 271);
      c.r3.u64 = out_first ? kArgs + 0x100 : kObj;
      if (out_first) {
        c.r4.u64 = kObj, c.r5.u64 = Below(2);
      } else {
        c.r4.u64 = r.slot >= 172 && r.slot <= 290 && r.slot != 226 && r.slot != 227 ? Below(2) : R();
        c.r5.u64 = R();
      }
      // (the entries that take addresses)
      const auto in = [&](int s) { return r.slot == s; };
      if (in(17) || in(46) || (r.slot >= 47 && r.slot <= 50) || in(56) || in(58) || in(60) || in(62) || in(63) || in(82) ||
          (r.slot >= 104 && r.slot <= 106) || (r.slot >= 121 && r.slot <= 126) || (r.slot >= 128 && r.slot <= 135) || in(55) ||
          in(57) || in(59) || in(61) || in(166) || in(308))
        c.r4.u64 = kArgs, c.r5.u64 = kArgs + 0x40;
      if (in(257) || in(287)) c.r5.u64 = kArgs;
      c.r6.u64 = in(257) || in(287) ? kArgs + 0x40 : R();
      if (in(302)) c.r4.u64 = Below(11), c.r5.u64 = 1u << Below(32);
      if (in(146)) c.r4.u64 = g_rng(), c.r5.u64 = g_rng(), c.r6.u64 = g_rng();
      if (in(190) || in(191) || in(215) || in(216)) c.r5.u64 = g_rng();
      c.r7.u64 = R(), c.r8.u64 = R(), c.r9.u64 = R(), c.r10.u64 = R();
      c.f1.f64 = static_cast<float>(static_cast<i64>(R()) / 1024.0 - 1e6);
      PPCContext x = c, y = c;
      g_w = &a;
      ours(x, a.m.base());
      g_w = &b;
      r.fn(y, b.m.base());
      ++compared;
      const char k = kind(r.slot);
      if (k == 'r') EXPECT(Answers(r.slot, a, x, y), "entry %d answers %08X, the library %08X", r.slot, x.r3.u32, y.r3.u32);
      if (k == 'f') EXPECT(x.f1.f64 == y.f1.f64, "entry %d answers %g, the library %g", r.slot, x.f1.f64, y.f1.f64);
      EXPECT(x.r1.u32 == c.r1.u32 && y.r1.u32 == c.r1.u32, "entry %d leaves the stack elsewhere", r.slot);
      if (r.slot == 226 || r.slot == 227) {   // (bytes of a new part that nobody reads: gaps, and its empty list's first word)
        const u32 p = a.m.R32(kObj + (r.slot == 226 ? 692 : 708) + 8) - kPart;
        for (u32 o : {45u, 46u, 47u, 103u, 106u, 107u, 108u, 109u, 110u, 111u}) a.m.W8(p + o, 0), b.m.W8(p + o, 0);
      }
      const u32 d = GuestMem::FirstDiff(a.m, b.m, kObj, 0x40000);
      EXPECT(!d, "entry %d leaves other memory at +%d (%08X, the library %08X)", r.slot, static_cast<int>(d - kObj),
             d ? a.m.R32(d & ~3u) : 0, d ? b.m.R32(d & ~3u) : 0);
      if (g_fail > 20) break;
    }
    if (g_fail > 20) break;
  }
  std::printf("test_scriptenemy_slots: %d entries, %d calls compared, %d failed\n", slots, compared, g_fail);
  return g_fail ? 1 : 0;
}
