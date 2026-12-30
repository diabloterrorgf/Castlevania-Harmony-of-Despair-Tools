// OpenHoD: the shots of mods without a compiled module (scriptenemy/modshots.cpp), beside the two official libraries whose
// behaviour they have, frame by frame: until step 11 a mod's shot was a copy of one of them (HoD Tools hodlib/moduleclone.py).
//
// 1. thousands of random lives: made, set up, moved, stopped by the map, struck, ended by a script's writes. The library's
//    recompiled code (gen/modshots_legion.inc, gen/modshots_zombie.inc) and ours get the same calls; after each one every word of
//    the object, its parts and its lists of sounds and effects is the same.
// 2. what the game's list of shot libraries keeps of one, its picture files, and what is read from openhod_shots.json.
// Their birth through the game's own constructors: test_scriptenemy_shotgame.cpp.
#include "gen_harness.h"

#include <array>
#include <bit>
#include <map>
#include <random>

#include "../items/items_shots.h"
#include "../scriptenemy/modshots.h"
#include "../scriptenemy/shot.h"

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace ms = hod::scriptenemy::modshots;
namespace se = hod::scriptenemy;

namespace {
constexpr u32 kHeap = 0x40000000, kObj = 0x41000000, kLists = 0x41010000, kArgs = 0x7F000000, kStack = 0x70000000, kMounts = 0x44000000;
constexpr u32 kAlloc = 0x8E000000, kFree = 0x8E000004, kRandom = 0x8E000008, kEmpty = 0x8E00000C, kThunk = 0x8C000000;
constexpr u32 kPlace = hod::items::shots::kOwnPlace;
struct World {
  GuestMem m;
  u32 next = kHeap, refuse = 0;
  std::vector<PPCContext> saved;
  World() {
    m.Map(kHeap, 0x40000), m.Map(kObj, 0x20000), m.Map(kArgs, 0x1000), m.Map(kStack, 0x20000), m.Map(kMounts, 0x1000);
    m.Map(0x8291D000, 0x1000), m.Map(0x828F5000, 0x1000);
    m.W32(0x8291D9D4, kMounts);
    std::memcpy(m.At(kMounts + 0x100), "DLC20", 6);
  }
  u32 Give(u32 n) {
    if (refuse && n >= refuse) return 0;
    if (n >= 0x330 && n < 0x500) return std::memset(m.At(kObj), 0, n), kObj;   // (the object: at one place in both worlds)
    const u32 at = next;
    next += (n + 0x1F) & ~0xFu;
    return at;
  }
};
World* g_w = nullptr;
PPCRegister& GR(PPCContext& c, int n) { return n == 3 ? c.r3 : (n < 3 ? (&c.r0)[n] : (&c.r4)[n - 4]); }
}  // namespace
#define SAVE(n)                                                       \
  extern "C" REX_FUNC(__savegprlr_##n) { g_w->saved.push_back(ctx); } \
  extern "C" REX_FUNC(__restgprlr_##n) {                              \
    PPCContext s = g_w->saved.back();                                 \
    g_w->saved.pop_back();                                            \
    for (int i = n; i <= 31; ++i) GR(ctx, i) = GR(s, i);              \
    ctx.lr = s.r12.u64;                                               \
  }
SAVE(22) SAVE(24) SAVE(25) SAVE(26) SAVE(27) SAVE(28) SAVE(29)
namespace {
std::vector<std::array<PPCRegister, 4>> g_floats;
}
extern "C" REX_FUNC(__savefpr_28) { g_floats.push_back({ctx.f28, ctx.f29, ctx.f30, ctx.f31}); }
extern "C" REX_FUNC(__restfpr_28) {
  ctx.f28 = g_floats.back()[0], ctx.f29 = g_floats.back()[1], ctx.f30 = g_floats.back()[2], ctx.f31 = g_floats.back()[3];
  g_floats.pop_back();
}
extern "C" REX_FUNC(sub_82441500) { ctx.r3.u64 = g_w->Give(ctx.r3.u32); }
extern "C" REX_FUNC(sub_8245BE70) {}
extern "C" REX_FUNC(sub_825FC4B0) { ctx.r3.u64 = 0; }
extern "C" REX_FUNC(sub_8248DB90) {}
extern "C" REX_FUNC(sub_822438F0) {}   // (no shot here comes after a player)
extern "C" REX_FUNC(sub_8259B9C0) { ctx.r3.u64 = ctx.r4.u32 == 20 ? kMounts + 0x100 : 0; }
namespace {
std::vector<std::pair<std::string, u32>> g_loaded;
}
extern "C" REX_FUNC(sub_82486F58) { g_loaded.emplace_back(reinterpret_cast<const char*>(g_w->m.At(ctx.r3.u32)), ctx.r4.u32); }
#define NEVER(f)                                                                    \
  extern "C" REX_FUNC(f) {                                                          \
    std::printf("FAIL: the library called " #f ", which this test never gets to\n"); \
    std::abort();                                                                   \
  }
// (lists that grow: the test gives them room)
NEVER(sub_83894370) NEVER(sub_838951F8) NEVER(sub_838968A8) NEVER(sub_83897220) NEVER(sub_83894270)
NEVER(sub_842165F8) NEVER(sub_84213FC0) NEVER(sub_84216F70)
#define COPY(f) \
  extern "C" REX_FUNC(f) { std::memmove(g_w->m.At(ctx.r3.u32), g_w->m.At(ctx.r4.u32), ctx.r5.u32); }
COPY(sub_8389A820) COPY(sub_8421A570)
#include "gen/modshots_legion.inc"
#include "gen/modshots_zombie.inc"

namespace {
u32 Bits(float f) { return std::bit_cast<u32>(f); }

// One library: where its functions and its numbers are
struct Library {
  ms::Base base;
  const char* name;
  u32 table;                       // its own address of the function table
  PPCFunc* make;
  std::map<int, PPCFunc*> slots;   // the entries this test or the library itself calls
  std::map<u32, float> numbers;    // the constants it reads from its image
  u32 fields;                      // the end of its object
};
constexpr u32 At(int hi, int lo) { return (static_cast<u32>(hi & 0xFFFF) << 16) + static_cast<u32>(lo); }
const Library& Legion() {
  static const Library l{ms::Base::kLegionBody, "legion-body", At(-31864, 7560), &gen_sub_838918E8,
                         {{1, &gen_sub_838918E0}, {2, &gen_sub_83891A30}, {4, &gen_sub_83891AB8}, {5, &gen_sub_83891CE8}, {8, &gen_sub_83891D08}, {9, &gen_sub_83891D40},
                          {14, &gen_sub_83892120}, {15, &gen_sub_838922D0}, {24, &gen_sub_838919C0}, {25, &gen_sub_83891A18}, {46, &gen_sub_838900F0},
                          {86, &gen_sub_83890500}, {103, &gen_sub_83890590}, {112, &gen_sub_838905D8}, {179, &gen_sub_83893628}, {180, &gen_sub_83893738},
                          {257, &gen_sub_838937E0}, {296, &gen_sub_83893F30}, {307, &gen_sub_83892EF0}, {308, &gen_sub_83892F60}, {310, &gen_sub_83891660},
                          {351, &gen_sub_83891850}},
                         {{At(-31864, 7384), 0.001f}, {At(-31864, 7400), 300}, {At(-31864, 7404), 30}, {At(-31864, 7408), 0.5f}, {At(-31864, 7412), 3}, {At(-31864, 7416), 10},
                          {At(-31864, 7420), 0.2f}, {At(-31864, 7440), 0}, {At(-31864, 7444), -1}, {At(-31864, 7448), 0.9f}, {At(-31864, 7452), 0.1f}, {At(-31864, 7456), -0.9f},
                          {At(-31864, 7460), 1}, {At(-31864, 7464), 0.7f}, {At(-31864, 7468), 2}, {At(-31864, 7472), 20}, {At(-31864, 7476), -8}, {At(-31864, 7480), 8},
                          {At(-31864, 7484), 16}, {At(-31864, 7488), -0.5f}, {At(-31864, 7492), 255}, {At(-31864, 7496), -255}, {At(-31864, 7500), -12}, {At(-31864, 7504), 12},
                          {At(-31864, 7508), -24}, {At(-31864, 7512), -588.0114135742188f}, {At(-31864, 7516), 4}, {At(-31861, 4212), 65.53600311279297f},
                          {At(-31861, 5160), 10000}, {At(-31861, 5172), 25000}, {At(-31861, 5244), 115000}},
                         0x331};
  return l;
}
const Library& Zombie() {
  static const Library l{ms::Base::kZombieSoul, "zombie-soul", At(-31712, 7568), &gen_sub_842118F0,
                         {{1, &gen_sub_84211A48}, {2, &gen_sub_84211A50}, {4, &gen_sub_84211AD8}, {9, &gen_sub_84211D38}, {16, &gen_sub_84212038}, {24, &gen_sub_842119D0},
                          {25, &gen_sub_84211A18}, {86, &gen_sub_84210508}, {103, &gen_sub_84210598}, {112, &gen_sub_842105E0}, {179, &gen_sub_84213378},
                          {307, &gen_sub_84212C40}, {310, &gen_sub_84211668}, {351, &gen_sub_84211858}},
                         {{At(-31712, 7396), 10}, {At(-31712, 7400), 1}, {At(-31712, 7404), 0}, {At(-31712, 7408), 24}, {At(-31712, 7412), 640}, {At(-31712, 7416), 60},
                          {At(-31712, 7420), 3}, {At(-31712, 7424), 0.25f}, {At(-31712, 7428), 2}, {At(-31712, 7432), -14}, {At(-31712, 7436), 0}, {At(-31712, 7444), 8},
                          {At(-31712, 7472), -2}, {At(-31712, 7476), -1}, {At(-31712, 7560), -16}, {At(-31709, 5160), 10000}, {At(-31709, 5172), 25000}, {At(-31709, 5244), 115000}},
                         0x330};
  return l;
}
const Library* g_library = nullptr;

PPCFunc* Resolve(u32 a) {
  if (a == kAlloc) return &sub_82441500;
  if (a == kFree) return &sub_8245BE70;
  if (a == kEmpty) return [](PPCContext& __restrict, uint8_t*) {};
  if (g_library && a >= kThunk && a < kThunk + 4 * 356)
    if (const auto it = g_library->slots.find(static_cast<int>(a - kThunk) / 4); it != g_library->slots.end()) return it->second;
  return nullptr;   // (kRandom too: a shot that is not sent asks for no random number)
}

ms::Def DefOf(ms::Base base) {
  std::vector<std::string> log;
  const auto d = ms::Read(20, "Mods", std::string(R"({"v": 1, "shots": [{"uuid": "11111111-2222-4333-8444-555555555555", "id": "worm", "file": "dllshotabc123.dll",
    "sprite": "data/enemy/oh1234567/1234567.opd", "type": )") + (base == ms::Base::kZombieSoul ? R"(0, "base": "zombie-soul"}]})" : R"(11, "base": "legion-body"}]})"), &log);
  EXPECT(d.size() == 1 && log.empty(), "the data: %s", log.empty() ? "" : log[0].c_str());
  return d.at(0);
}
void Install() {
  u32 n = 0;
  se::InstallShots([&](PPCFunc*) -> uint32_t { return 0x8D000000 + 4 * n++; });
}

// The words that differ by design: the table, ours at the end, and what the effect's record has of the library's stack
bool Same(World& a, World& b, const Library& l, const char* after, int life, int frame) {
  for (u32 o = 4; o < l.fields; o += 4)
    if (const u32 x = a.m.R32(kObj + o), y = b.m.R32(kObj + o); x != y && o != 0x330) {
      EXPECT(false, "%s, life %d, frame %d, after %s: +%X is %X, the library's %X", l.name, life, frame, after, o, x, y);
      return false;
    }
  if (l.base == ms::Base::kLegionBody && a.m.R8(kObj + 0x330) != b.m.R8(kObj + 0x330)) {
    EXPECT(false, "%s, life %d: its side differs", l.name, life);
    return false;
  }
  for (u32 o = 0; o < 0x8000; o += 4) {
    u32 x = a.m.R32(kLists + o), y = b.m.R32(kLists + o);
    if (o >= 0x4000) {   // (the effects: 100 bytes each)
      const u32 in = (o - 0x4000) % 100;
      if (in == 52) x &= 0xFF000000, y &= 0xFF000000;
      if (in == 96) x &= 0xFFFF0000, y &= 0xFFFF0000;
    }
    if (x != y) {
      EXPECT(false, "%s, life %d, frame %d, after %s: list word %X is %X, the library's %X", l.name, life, frame, after, o, x, y);
      return false;
    }
  }
  return true;
}

void Lives(const Library& l, int lives) {
  g_library = &l;
  std::mt19937 rng(20261223);
  const auto pick = [&](u32 n) { return static_cast<u32>(rng() % n); };
  World a, b;   // ours, the library's
  std::vector<std::string> log;
  ms::Set({DefOf(l.base)}, &log);
  for (const auto& [at, v] : l.numbers) b.m.Map(at & ~0xFFFu, 0x1000);
  b.m.Map(At(-31864, 5120) & ~0xFFFu, 0x1000), b.m.Map(At(-31861, 5120) & ~0xFFFu, 0x1000), b.m.Map(At(-31709, 5120) & ~0xFFFu, 0x1000), b.m.Map(l.table & ~0xFFFu, 0x2000);
  for (const auto& [at, v] : l.numbers) b.m.W32(at, Bits(v));
  for (u32 i = 0; i < 356; ++i) b.m.W32(l.table + 4 * i, kThunk + 4 * i);
  for (u32 i = 0; i < 356; ++i) b.m.W32(l.table + 0x5A8 + 4 * i, kEmpty);   // (its base class's: while it is made its lists are emptied)
  size_t calls = 0, ended = 0;
  std::map<u32, size_t> states;
  const u32 state_at = l.base == ms::Base::kZombieSoul ? 0x318 : 0x324;
  for (int life = 0; life < lives && g_fail < 10; ++life) {
    Install();
    a.next = b.next = kHeap;
    for (World* w : {&a, &b}) std::memset(w->m.At(kLists), 0, 0x8000), std::memset(w->m.At(kObj), 0, 0x400);
    {
      PPCContext c = NewContext(kStack + 0x10000);
      g_w = &a;
      EXPECT(ms::Make(c, a.m.base(), kPlace) == kObj && c.r1.u32 == kStack + 0x10000, "%s is made", l.name);
      c = NewContext(kStack + 0x10000);
      c.r3.u64 = kAlloc, c.r4.u64 = kFree;
      g_w = &b, l.make(c, b.m.base());
      EXPECT(c.r3.u32 == kObj, "the library makes one");
    }
    if (!Same(a, b, l, "it was made", life, 0)) break;
    const auto both = [&](u32 at, u32 v) { a.m.W32(at, v), b.m.W32(at, v); };
    const auto byte = [&](u32 at, u8 v) { a.m.W8(at, v), b.m.W8(at, v); };
    // room in the lists, and what the constructor of the game tells it
    for (const auto& [v, at, room] : {std::array<u32, 3>{0x254, 0, 0x800}, {0x264, 0x800, 0x800}, {0x114, 0x1000, 0x3000}, {0x184, 0x4000, 0x4000}})
      both(kObj + v + 4, kLists + at), both(kObj + v + 8, kLists + at), both(kObj + v + 12, kLists + at + room);
    both(kObj + 0x21C, pick(3)), byte(kObj + 0x314, pick(2)), both(kObj + 0x284, pick(3) ? 0 : rng()), byte(kObj + 0x204, static_cast<u8>(pick(12)));
    both(kObj + 0x298, pick(4) ? rng() : 0xFFFFFFFF), both(kObj + 0x290, kRandom), both(kObj + 0x294, kRandom);
    const float x = static_cast<float>(pick(60000)) / 7, y = static_cast<float>(pick(20000)) / 9;
    both(kObj + 0x5C, Bits(x)), both(kObj + 0x60, Bits(y)), both(kObj + 0x64, Bits(static_cast<float>(pick(600)))), both(kObj + 0x68, Bits(0.f - static_cast<float>(pick(600))));
    const auto call = [&](int slot, u32 r4, double f1) {
      const auto it = l.slots.find(slot);
      if (it == l.slots.end()) return true;
      PPCContext c = NewContext(kStack + 0x10000), d = c;
      c.r3.u64 = kObj, c.r4.u64 = r4, c.r5.u64 = kArgs + 0x200, c.f1.f64 = f1;
      d = c;
      g_w = &a, ms::SlotForTest(l.base, slot)(c, a.m.base());
      g_w = &b, it->second(d, b.m.base());
      ++calls;
      return true;
    };
    int frame = 0;
    const auto step = [&](int slot, u32 r4, double f1) { return call(slot, r4, f1) && Same(a, b, l, ("entry " + std::to_string(slot)).c_str(), life, frame); };
    if (!step(4, 0, 0) || !step(5, 0, 0)) break;
    const u32 floor_luck = 2 + pick(12), wall_luck = 3 + pick(40), busy = 5 + pick(60);
    const float dt = life % 3 == 0 ? 1 / 60.f : life % 3 == 1 ? 1 / 120.f : static_cast<float>(1 + pick(400)) / 1000;
    bool same = true;
    for (frame = 1; frame < 500 && same; ++frame) {
      // the game: it moved, asked the map, drew
      for (u32 p = 0; p < 2; ++p) {
        const u32 pos = kObj + 0x5C + 4 * p;
        both(pos, Bits(std::bit_cast<float>(a.m.R32(pos)) + std::bit_cast<float>(a.m.R32(pos + 8)) * dt));
      }
      both(kObj + 0x234, pick(floor_luck) ? static_cast<u32>(-static_cast<int>(pick(pick(9) ? 14 : 40))) : 0);
      both(kObj + 0x23C, pick(wall_luck) ? 0 : 5), both(kObj + 0x240, pick(wall_luck) ? 0 : static_cast<u32>(-4));
      both(kLists + 8, 100 + pick(12)), byte(kLists + 132 + 40, pick(8) == 0);
      if (!pick(4)) both(kObj + 0x114 + 8, kLists + 0x1000), both(kObj + 0x184 + 8, kLists + 0x4000);
      if (a.m.R32(kObj + 0x184 + 8) > kLists + 0x7E00) both(kObj + 0x184 + 8, kLists + 0x4000);
      if (a.m.R32(kObj + 0x114 + 8) > kLists + 0x3F00) both(kObj + 0x114 + 8, kLists + 0x1000);
      if (!pick(busy)) {   // the map, a hit, "end now"
        both(kObj + 0x228, pick(2)), both(kObj + 0x22C, pick(6));
        both(kObj + 0xA4, Bits(static_cast<float>(pick(21)) / 10 - 1)), both(kObj + 0xA8, Bits(static_cast<float>(pick(21)) / 10 - 1));
        same = same && step(14, pick(3) ? 1u << pick(8) : pick(256), 0);
      }
      if (!pick(busy * 6)) {
        for (u32 o = 0; o < 64; o += 4) both(kArgs + 0x100 + o, 1u << pick(32));
        both(kArgs + 0x100 + 52, 1 + pick(2));
        same = same && step(15, kArgs + 0x100, 0);
      }
      if (!pick(busy * 6)) same = same && step(16, 0, 0);
      if (!pick(busy * 8)) both(kObj + state_at, pick(8) - 1);   // (a script)
      if (!pick(busy * 8)) both(kObj + 0x320, Bits(static_cast<float>(pick(50)) / 10));
      if (!pick(busy * 8)) both(kObj + 0x64, 0), both(kObj + 0x68, 0);
      if (l.base == ms::Base::kZombieSoul && !pick(busy * 8)) both(kObj + 0x324, Bits(pick(2) ? 1.f : -1.f));
      same = same && step(8, 0, dt) && step(9, 0, dt);
      ++states[a.m.R32(kObj + state_at)];
      if (a.m.R8(kObj + 0x1F0)) {
        ++ended;
        break;
      }
    }
    if (!same) break;
    // what it says of itself
    for (u32 i = 0; i < 3; ++i) {
      for (World* w : {&a, &b}) w->m.W32(kArgs + 0x200, 77);
      PPCContext c = NewContext(kStack + 0x10000);
      c.r3.u64 = kObj, c.r4.u64 = i, c.r5.u64 = kArgs + 0x200;
      PPCContext d = c, e = c, f = c;
      g_w = &a, ms::SlotForTest(l.base, 2)(c, a.m.base()), ms::SlotForTest(l.base, 25)(e, a.m.base());
      g_w = &b, l.slots.at(2)(d, b.m.base()), l.slots.at(25)(f, b.m.base());
      EXPECT(!c.r3.u32 == !d.r3.u32 && a.m.R32(kArgs + 0x200) == b.m.R32(kArgs + 0x200) && !e.r3.u32 == !f.r3.u32 && c.r3.u32 == e.r3.u32, "%s: picture file %u", l.name, i);
    }
    for (World* w : {&a, &b}) std::memset(w->m.At(kArgs + 0x300), 0, 32);
    PPCContext c = NewContext(kStack + 0x10000), d = c;
    c.r3.u64 = kObj, c.r4.u64 = kArgs + 0x300, d = c;
    g_w = &a, ms::SlotForTest(l.base, 24)(c, a.m.base());
    g_w = &b, l.slots.at(24)(d, b.m.base());
    for (u32 o = 0; o < 24; o += 4)
      EXPECT(o == 4 ? a.m.R32(kArgs + 0x304) == 0xFFFFFFFF : a.m.R32(kArgs + 0x300 + o) == b.m.R32(kArgs + 0x300 + o), "%s: what it is, word %u: %X, the library's %X", l.name, o,
             a.m.R32(kArgs + 0x300 + o), b.m.R32(kArgs + 0x300 + o));
  }
  std::string seen;
  for (const auto& [s, n] : states) seen += " " + std::to_string(static_cast<i32>(s)) + ":" + std::to_string(n);
  EXPECT(ended > static_cast<size_t>(lives) / 3 && states.size() >= 5, "%s: the lives reach every state, and most end (%zu)", l.name, ended);
  std::printf("%s: %d lives, %zu calls the same as the official library's; %zu ended; states%s\n", l.name, lives, calls, ended, seen.c_str());
  g_library = nullptr;
}

void InTheGame() {
  std::vector<std::string> log;
  ms::Def soul = DefOf(ms::Base::kZombieSoul), body = DefOf(ms::Base::kLegionBody), away = soul, twice = soul;
  soul.type = 8, soul.attack = 0x402;
  body.file = "dllshotbody.dll", body.attack = 0x4000404A;
  away.file = "dllshotaway.dll", away.package = 33;   // (its package is not mounted)
  ms::Set({soul, body, away, twice}, &log);
  EXPECT(log.size() == 1 && log[0].find("another shot's already") != std::string::npos && ms::Files().size() == 3 && ms::Files()[1].file == "dllshotbody.dll" && ms::Files()[1].type == 11,
         "two of one file: the first is kept");
  Install();
  World w;
  g_w = &w;
  PPCContext c = NewContext(kStack + 0x10000);
  EXPECT(!ms::Entry(kPlace), "no entry before the first shot");
  ms::Make(c, w.m.base(), kPlace), ms::Make(c, w.m.base(), kPlace + 1);
  const u32 e = ms::Entry(kPlace), f = ms::Entry(kPlace + 1);
  const auto text = [&](u32 at) { return std::string(reinterpret_cast<const char*>(w.m.At(at + 1)), w.m.R8(at)); };
  EXPECT(e && f && e != f && ms::Make(c, w.m.base(), kPlace) && ms::Entry(kPlace) == e, "each has one entry");
  EXPECT(w.m.R32(e) == 8 && w.m.R32(e + 4) == 0xFFFFFFFF && w.m.R32(e + 8) == 0x402 && w.m.R8(e + 412) && w.m.R32(e + 416) == 0xFFFFFFFF, "a spell's: Charlotte can learn it");
  EXPECT(w.m.R32(f) == 11 && w.m.R32(f + 8) == 0x4000404A && !w.m.R8(f + 412), "an enemy's: not");
  EXPECT(text(e + 340) == "DLC20:" && text(e + 84) == "DLC20:\\dll\\shot\\dllshotabc123.dll" && text(e + 20) == "worm", "its package, file and name");
  EXPECT(!ms::Make(c, w.m.base(), kPlace + 2) && !ms::Entry(kPlace + 2), "a package the game has not mounted: no shot");
  EXPECT(!ms::Make(c, w.m.base(), kPlace + 3) && !ms::Make(c, w.m.base(), 0) && !ms::Make(c, w.m.base(), 0xFFFFFFFF), "no other place is ours");
  std::string file;
  const char* name = nullptr;
  EXPECT(ms::Make(c, w.m.base(), kPlace + 1) == kObj && ms::Is(w.m.base(), kObj, &file, &name) && file == "dllshotbody.dll" && !std::strcmp(name, "legion_body"), "the script engine finds its line");
  EXPECT(ms::Make(c, w.m.base(), kPlace) == kObj && ms::Is(w.m.base(), kObj, &file, &name) && file == "dllshotabc123.dll" && !std::strcmp(name, "zombie_soul"), "... and a soul's");
  EXPECT(w.m.R32(w.m.R32(kObj) + 4 * 356) == 0, "nothing follows its table");
  // the map's answer: the walk's speed takes the place of the shot's, but not of a script's ("instead")
  for (const bool script : {false, true}) {
    ms::g_by_script = script ? +[](uint8_t*, uint32_t obj) { return obj == kObj; } : nullptr;
    ms::Make(c, w.m.base(), kPlace + 1);
    for (const auto& [v, at, room] : {std::array<u32, 3>{0x254, 0, 0x800}, {0x264, 0x800, 0x800}, {0x114, 0x1000, 0x3000}, {0x184, 0x4000, 0x4000}})
      w.m.W32(kObj + v + 4, kLists + at), w.m.W32(kObj + v + 8, kLists + at), w.m.W32(kObj + v + 12, kLists + at + room);
    PPCContext s = NewContext(kStack + 0x10000);
    s.r3.u64 = kObj;
    ms::SlotForTest(ms::Base::kLegionBody, 4)(s, w.m.base());
    w.m.W32(kObj + 0x324, 0), w.m.W32(kObj + 0x32C, Bits(30)), w.m.W32(kObj + 0x64, Bits(440)), w.m.W32(kObj + 0x68, Bits(-7)), w.m.W32(kObj + 0x228, 1);
    PPCContext d = NewContext(kStack + 0x10000);
    d.r3.u64 = kObj, d.r4.u64 = 2;
    ms::SlotForTest(ms::Base::kLegionBody, 14)(d, w.m.base());
    EXPECT(std::bit_cast<float>(w.m.R32(kObj + 0x64)) == (script ? 440 : 30) && w.m.R32(kObj + 0x68) == Bits(-7) && w.m.R32(kObj + 0x324) == 1,
           "in the floor, %s: its speed %g", script ? "moved by a script" : "by itself", std::bit_cast<float>(w.m.R32(kObj + 0x64)));
  }
  ms::g_by_script = nullptr;
  w.m.W32(kObj, 0x12345678);
  EXPECT(!ms::Is(w.m.base(), kObj, &file, &name), "another object is not ours");
  g_loaded.clear();
  ms::Preload(c, w.m.base(), kPlace), ms::Preload(c, w.m.base(), kPlace + 1), ms::Preload(c, w.m.base(), kPlace + 2);
  EXPECT(g_loaded.size() == 3 && g_loaded[0].first == "DLC20:data/enemy/oh1234567/1234567.opd" && g_loaded[0].second == 1 && g_loaded[1].first == "DLC20:data/enemy/oh1234567/p_n.opd" &&
             g_loaded[2] == g_loaded[0] && c.r1.u32 == kStack + 0x10000,
         "the pictures the game loads ahead, as for a library (%zu)", g_loaded.size());
  std::memcpy(w.m.At(kMounts + 0x100), "DLC31", 6);
  EXPECT(ms::Make(c, w.m.base(), kPlace) && ms::Entry(kPlace) != e && text(ms::Entry(kPlace) + 340) == "DLC31:" && text(e + 340) == "DLC20:", "its package has another name now: another entry");
  w.refuse = 0x330;
  EXPECT(!ms::Make(c, w.m.base(), kPlace), "no memory: none");
}

void Data() {
  const auto read = [](const std::string& shots, std::vector<std::string>* log) { return ms::Read(20, "Mods", R"({"v": 1, "shots": [)" + shots + "]}", log); };
  const std::string good = R"("uuid": "11111111-2222-4333-8444-555555555555", "id": "a", "file": "dllshota.dll", "base": "zombie-soul", "type": 3, "sprite": "data/enemy/x/y.opd")";
  std::vector<std::string> log;
  auto d = read("{" + good + R"(, "attack": 1026}, {)" + good + "}", &log);
  EXPECT(d.size() == 2 && log.empty() && d[0].attack == 1026 && d[1].attack == 0x42 && d[0].type == 3 && d[0].empty_sprite == "data/enemy/x/p_n.opd" && d[0].package == 20, "read");
  for (const auto& [from, to] : std::vector<std::pair<std::string, std::string>>{{"11111111-2222-4333-8444-555555555555", "x"}, {"\"a\"", "\"a b\""}, {"dllshota.dll", "dllshot.dll"},
           {"dllshota.dll", "../dllshota.dll"}, {"dllshota.dll", "DllshotA.dll"}, {"zombie-soul", "bat"}, {"\"type\": 3", "\"type\": 12"}, {"\"type\": 3", "\"type\": 1.5"},
           {"data/enemy/x/y.opd", "data/enemy/y.opd"}, {"data/enemy/x/y.opd", "data/enemy/x/../y.opd"}, {"data/enemy/x/y.opd", "data/enemy//y.opd"}, {"data/enemy/x/y.opd", "DLC1:data/enemy/x/y.opd"}}) {
    std::string bad = good;
    bad.replace(bad.find(from), from.size(), to);
    log.clear();
    d = read("{" + bad + "}, {" + good + "}, 7", &log);
    EXPECT(d.size() == 1 && log.size() == 2, "%s is refused, the next one stays (%zu)", to.c_str(), d.size());
  }
  log.clear();
  EXPECT(read("{" + good + R"(, "attack": 32768})", &log).empty() && log.size() == 1, "flags the library could not have");
  for (const char* t : {"", "[]", "{}", R"({"v": 2, "shots": []})", R"({"v": 1})", R"({"v": 1, "shots": {}})"}) {
    log.clear();
    EXPECT(ms::Read(20, "Mods", t, &log).empty() && log.size() == 1, "not used: %s", t);
  }
}
}  // namespace

int main() {
  gen_harness::g_resolve = &Resolve;
  Lives(Legion(), 1500);
  Lives(Zombie(), 1500);
  InTheGame();
  Data();
  std::printf("test_modshots: %d failed\n", g_fail);
  return g_fail ? 1 : 0;
}
