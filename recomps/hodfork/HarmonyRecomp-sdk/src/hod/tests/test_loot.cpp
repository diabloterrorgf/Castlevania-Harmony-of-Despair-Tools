// OpenHoD: the chests and drops of format 2 mods (src/hod/items/loot.*, loot_game.*; MODS_100_INSTALL_PLAN.md §4.5).
//
// 1. The arithmetic: 10^6 rolls each for one mod item, 50 mod items, capped and unequal lists, drops with Luck and
//    rings; the chest weights against the game's own (the generated sub_823AA6D8 stores them); absurd lists. A drop's
//    shares against the game's dice counted out over every value (GameShare).
// 2. The ports of sub_823A8CD0 (a chest's list), sub_823AA6D8 (its pick) and sub_82242F18 (an enemy's drop roll), cut
//    from items_walks.cpp, against the generated originals on two copies of a fake guest memory: with no list, with a
//    list for another chest or enemy, and whenever the mods' roll loses, the same answer and the same bytes (the
//    generators' states among them); when it wins, only the item differs. "remove" and the Water of Life chest too.
// 3. The port of sub_82243248 (an enemy's soul roll) the same way: a mod's soul is made by the game's own code, once.
//    A mod character with Soma's `souls` group (items/soul_drops.h) rolls as Soma: the port for it against the generated
//    original for Soma (id 1); Soma, a stock character and a mod character without the group (or with no engine) against
//    the original for the same character. The drop roll leaves souls to the soul roll for the same characters.
// 4. The same chance in an enemy's own row (the generated originals: common, rare, soul) and in a mod's list (the ports)
//    gives the item equally often, for low and high Luck, with and without rings.
#include "gen_harness.h"

#include <algorithm>
#include <cmath>
#include <map>
#include <memory>
#include <random>
#include <set>
#include <string>
#include <vector>

#include "../ids/registry.h"
#include "../items/items.h"
#include "../items/items_shots.h"
#include "../items/items_inv.h"
#include "../items/itemtable.h"
#include "../items/loot.h"
#include "../items/loot_game.h"
#include "../items/soul_drops.h"
#include "../items/walk_exit.h"

#define DECL(x) extern "C" REX_FUNC(x);
DECL(sub_823AA600) DECL(sub_825C08C8) DECL(sub_825C09A8) DECL(sub_825C0B48) DECL(sub_823C98B0) DECL(sub_8245CCE8)
DECL(sub_8245CD58) DECL(sub_822300F0) DECL(sub_82452ED0) DECL(sub_823AAC68) DECL(sub_823AAD18) DECL(sub_825FC4B0)
DECL(sub_824B96F8) DECL(sub_823A9CD0) DECL(sub_8243F6D0) DECL(sub_82372980) DECL(sub_825BED60)
DECL(sub_8246EC70) DECL(sub_82239560) DECL(sub_822328E8)
DECL(__savegprlr_25) DECL(__savegprlr_27) DECL(__savegprlr_28) DECL(__restgprlr_25) DECL(__restgprlr_27) DECL(__restgprlr_28)
#include "gen/loot.inc"
#include "loot_ports.inc"  // (made by cut_ports.py, run_tests.cmd)

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace hi = hod::items;
namespace hl = hod::items::loot;

namespace {

constexpr u32 kT[17] = {0, 1, 41, 51, 551, 1551, 1651, 1851, 1861, 2061, 2161, 2211, 2221, 2321, 7321, 8321, 8331};
constexpr u32 kImage = 0x82100000, kImageSize = 0x100000;    // constants, the type table, the vtables
constexpr u32 kGlobals = 0x8291C000, kGlobalsSize = 0x4000;
constexpr u32 kGameData = 0x82933000, kGameDataSize = 0x2000;
constexpr u32 kHeapHolder = 0x828F5000;                      // (0x828F5778: the heaps' holder)
constexpr u32 kData = 0x60000000, kDataSize = 0x40000;
constexpr u32 kHeap = 0x61000000, kHeapSize = 0x20000;       // what the fake allocator gives out
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000;
constexpr u32 kChest = kData + 0x1000, kWords = kData + 0x2000, kVector = kData + 0x4000;
constexpr u32 kEnemy = kData + 0x10000, kRecord = kData + 0x3000, kPlayer = kData + 0x20000, kStatus = kData + 0x21000;
constexpr u32 kGenMap = kData + 0x6000, kHead = kGenMap + 0x20, kNodes = kGenMap + 0x100, kEntities = kData + 0x8000;
constexpr u32 kStageMgr = kData + 0x7000, kStageEntry = kData + 0x7200;
constexpr u32 kChestHandle = 0x00030005, kEnemyHandle = 0x80020007, kPlayerHandle = 0x00010003;
constexpr u32 kMixSouls = 40, kMixPlain = 41;              // (mod characters' run ids: with / without `souls`)
constexpr u32 kChestVt = 0x821E7700, kGenVt = 0x821F68AC, kStatusVt = kData + 0x7400, kEntityMgr = kData + 0x7800,
              kSoulVt = kData + 0x7A00;

// A soul object the game's code made: its constructor's arguments.
struct Made {
  u32 at, x, y, group, id, player;
  auto operator<=>(const Made&) const = default;
};
struct World {
  std::set<u32> usable;
  std::vector<u32> pool;
  u32 thief = 0, soul = 0, next = 0;
  double luck = 0;
  bool online = false, player = true;
  u32 character = 5;
  bool other_form = false, other_form2 = false;  // (status slots 156 and 168)
  bool memory = true, joins = true;              // (the soul object: allocated, taken by the object list)
  std::vector<Made> made;
  u32 started = 0, freed = 0;
};
World* g_w = nullptr;

// the GPR saves (the game's own write the stack; a host stack does the same for the caller)
struct Saved {
  u64 r[7];
};
std::vector<Saved> g_saves;
void Save(PPCContext& ctx) {
  g_saves.push_back({{ctx.r25.u64, ctx.r26.u64, ctx.r27.u64, ctx.r28.u64, ctx.r29.u64, ctx.r30.u64, ctx.r31.u64}});
}
void Rest(PPCContext& ctx, int from) {
  const Saved s = g_saves.back();
  g_saves.pop_back();
  u64* const to[7] = {&ctx.r25.u64, &ctx.r26.u64, &ctx.r27.u64, &ctx.r28.u64, &ctx.r29.u64, &ctx.r30.u64, &ctx.r31.u64};
  for (int i = from - 25; i < 7; ++i) *to[i] = s.r[i];
}

}  // namespace

extern "C" {
REX_FUNC(__savegprlr_25) { Save(ctx); }
REX_FUNC(__savegprlr_27) { Save(ctx); }
REX_FUNC(__savegprlr_28) { Save(ctx); }
REX_FUNC(__restgprlr_25) { Rest(ctx, 25); }
REX_FUNC(__restgprlr_27) { Rest(ctx, 27); }
REX_FUNC(__restgprlr_28) { Rest(ctx, 28); }
// the ports' calls of functions that stay the game's
REX_FUNC(sub_823AA600) { gen_sub_823AA600(ctx, base); }
REX_FUNC(sub_825C08C8) { gen_sub_825C08C8(ctx, base); }
REX_FUNC(sub_825C09A8) { gen_sub_825C09A8(ctx, base); }
REX_FUNC(sub_825C0B48) {  // (makes a missing generator: every object here has one)
  std::printf("FAIL: a generator was missing\n");
  std::abort();
}
REX_FUNC(sub_8245CCE8) { ctx.r3.u64 = g_w->player ? kPlayerHandle : 0; }
REX_FUNC(sub_8245CD58) { ctx.r3.u64 = ctx.r3.u32 == kPlayerHandle ? kPlayer : 0; }
REX_FUNC(sub_822300F0) { ctx.f1.f64 = g_w->luck; }
REX_FUNC(sub_82452ED0) { ctx.f1.f64 = ctx.r4.u32 == 14 ? g_w->thief : ctx.r4.u32 == 10 ? g_w->soul : 1000; }
REX_FUNC(sub_823AAC68) { ctx.r3.u64 = g_w->thief; }
REX_FUNC(sub_823AAD18) { ctx.r3.u64 = g_w->soul; }
REX_FUNC(sub_8243F6D0) { ctx.r3.u64 = g_w->online; }
REX_FUNC(sub_82372980) { ctx.r3.u64 = 0; }
REX_FUNC(sub_825BED60) {}
REX_FUNC(sub_823C98B0) {
  EXPECT(ctx.r4.u32 == g_w->character || !g_w->player, "the item test is asked for character %u", ctx.r4.u32);
  ctx.r3.u64 = g_w->usable.count(ctx.r3.u32);
}
REX_FUNC(sub_8246EC70) { ctx.r3.u64 = ctx.r3.u32 % 3; }  // (a soul's index -> its group)
REX_FUNC(sub_82239560) {
  g_w->made.push_back({ctx.r3.u32, REX_LOAD_U32(ctx.r4.u32), REX_LOAD_U32(ctx.r4.u32 + 4), ctx.r5.u32, ctx.r6.u32, ctx.r7.u32});
  REX_STORE_U32(ctx.r3.u32, kSoulVt);
}
REX_FUNC(sub_822328E8) { REX_STORE_U32(ctx.r3.u32, g_w->joins ? 7 : 0xFFFFFFFFu); }
REX_FUNC(sub_825FC4B0) {
  if (!g_w->memory) {
    ctx.r3.u64 = 0;
    return;
  }
  ctx.r3.u64 = kHeap + g_w->next;
  g_w->next += 16;
}
REX_FUNC(sub_824B96F8) {  // (the list's push)
  const u32 end = REX_LOAD_U32(ctx.r3.u32 + 8);
  REX_STORE_U32(end, REX_LOAD_U32(ctx.r4.u32));
  REX_STORE_U32(ctx.r3.u32 + 8, end + 4);
}
REX_FUNC(sub_823A9CD0) {  // (the pools: their items after the chest's own, no weight)
  for (u32 id : g_w->pool) {
    const u32 p = kHeap + g_w->next, end = REX_LOAD_U32(ctx.r3.u32 + 272);
    g_w->next += 16;
    REX_STORE_U32(p, id);
    REX_STORE_U32(p + 4, 0);
    REX_STORE_U32(end, p);
    REX_STORE_U32(ctx.r3.u32 + 272, end + 4);
  }
}
}

namespace {

REX_FUNC(FakeZero) { ctx.r3.u64 = 0; }
REX_FUNC(FakeCharacter) { ctx.r3.u64 = ctx.r3.u32 == kStatus ? g_w->character : 99; }
REX_FUNC(FakeForm) { ctx.r3.u64 = g_w->other_form; }
REX_FUNC(FakeForm2) { ctx.r3.u64 = g_w->other_form2; }
REX_FUNC(FakeStart) { ++g_w->started; }
REX_FUNC(FakeFree) { ++g_w->freed; }
PPCFunc* ResolveFn(u32 a) {
  if (a == 0x826064A0) return gen_sub_826064A0;
  if (a == 0x82000010) return FakeZero;
  if (a == 0x82000020) return FakeCharacter;
  if (a == 0x82000030) return FakeForm;
  if (a == 0x82000040) return FakeForm2;
  if (a == 0x82000050) return FakeStart;
  if (a == 0x82000060) return FakeFree;
  return nullptr;
}

void WF(GuestMem& m, u32 a, float v) {
  u32 b;
  std::memcpy(&b, &v, 4);
  m.W32(a, b);
}
void WS(GuestMem& m, u32 a, const char* s) {
  for (u32 i = 0;; ++i) {
    m.W8(a + i, static_cast<u8>(s[i]));
    if (!s[i]) return;
  }
}

void Setup(GuestMem& m) {
  m.Map(kImage, kImageSize);
  for (u32 i = 0; i < 17; ++i) m.W32(hi::kTypeTable + 4 * i, kT[i]);
  WF(m, 0x821D8700, 5.0f);
  WF(m, 0x821C67C8, 1.5f);
  m.W32(kChestVt + 80, 0x82000010);
  m.W32(kGenVt + 16, 0x826064A0);
  m.Map(kHeapHolder, 0x1000);
  m.Map(kGlobals, kGlobalsSize);
  m.Map(kGameData, kGameDataSize);
  m.Map(kData, kDataSize);
  m.Map(kHeap, kHeapSize);
  m.Map(kStack, kStackSize);
  // handles: {handle, object}
  m.W32(0x8291D9F0, kEntityMgr);
  m.W32(kEntityMgr + 172, kEntities);
  m.W32(kEntities + 16 * (kPlayerHandle & 0xFFFF), kPlayerHandle);
  m.W32(kEntities + 16 * (kPlayerHandle & 0xFFFF) + 4, kPlayer);
  m.W32(kPlayer + 2340, kStatus);
  m.W32(kStatus, kStatusVt);
  m.W32(kStatusVt + 576, 0x82000020);
  m.W32(kStatusVt + 156, 0x82000030);
  m.W32(kStatusVt + 168, 0x82000040);
  m.W32(kSoulVt, 0x82000060);
  m.W32(kSoulVt + 56, 0x82000050);
  // the generators' map: a tree of seven handles, signed order (the enemy's handle is below 0)
  std::vector<u32> keys = {kEnemyHandle, 0xF0000001u, 0x00010003u, kChestHandle, 0x00030006u, 0x00070001u, 0x7FFF0001u};
  std::sort(keys.begin(), keys.end(), [](u32 a, u32 b) { return static_cast<i32>(a) < static_cast<i32>(b); });
  m.W32(0x8291DA08, kGenMap);
  m.W32(kGenMap + 4, kHead);
  m.W8(kHead + 21, 1);
  const auto node = [](size_t i) { return kNodes + static_cast<u32>(i) * 0x40; };
  const std::function<u32(size_t, size_t, u32)> build = [&](size_t lo, size_t hi, u32 parent) -> u32 {
    if (lo >= hi) return kHead;
    const size_t mid = (lo + hi) / 2;
    const u32 n = node(mid);
    m.W32(n + 4, parent);
    m.W32(n + 12, keys[mid]);
    m.W32(n + 16, n + 0x20);
    m.W32(n + 0x20, kGenVt);
    m.W32(n, build(lo, mid, n));
    m.W32(n + 8, build(mid + 1, hi, n));
    return n;
  };
  m.W32(kHead + 4, build(0, keys.size(), kHead));
  m.W32(kHead, node(0));
  m.W32(kHead + 8, node(keys.size() - 1));
  // the running stage
  m.W32(0x8291D9C8, kStageMgr);
  m.W32(kStageMgr + 0xCC, kStageMgr + 0x100);
  m.W32(kStageMgr + 0xD0, kStageMgr + 0x104);
  m.W32(kStageMgr + 0x100, kStageEntry);
  m.W32(kStageEntry + 0x10, kStageEntry + 0x40);
  WS(m, kStageEntry + 0x40, "stage00_03");
}

u32 GenOf(GuestMem& m, u32 handle) {
  for (u32 i = 0; i < 7; ++i)
    if (m.R32(kNodes + i * 0x40 + 12) == handle) return kNodes + i * 0x40 + 0x24;
  std::abort();
}

// ---- item tables ----
// Every id below 3000 with a UUID: the official one, or one a package gives a number the game doesn't use.
const hod::ids::Table& Ids() {
  static const std::shared_ptr<const hod::ids::Table> ids = [] {
    const auto stock = hod::ids::Build(hod::ids::Inputs{});
    std::string j = "{\"version\":1,\"items\":[";
    hod::ids::Uuid u;
    for (u32 id = 1, n = 0; id < 3000; ++id) {
      if (stock->UuidOf(hod::ids::Kind::Item, id, &u)) continue;
      char b[96];
      std::snprintf(b, sizeof b, "%s{\"id\":%u,\"uuid\":\"%08x-1111-4111-8111-111111111111\"}", n++ ? "," : "", id, id);
      j += b;
    }
    j += "]}";
    hod::ids::Inputs in;
    in.packages.push_back(hod::ids::ReadPackage(77, "HoDGameMod_77", nullptr, &j));
    return hod::ids::Build(in);
  }();
  return *ids;
}
std::string UuidOf(u32 id) {
  hod::ids::Uuid u;
  EXPECT(Ids().UuidOf(hod::ids::Kind::Item, id, &u), "item %u has no UUID", id);
  return hod::ids::Format(u);
}
using Adds = std::vector<std::pair<u32, u32>>;
std::string AddsJson(const Adds& adds) {
  std::string j = "[";
  for (const auto& [id, chance] : adds)
    j += std::string(j.size() > 1 ? "," : "") + "{\"uuid\":\"" + UuidOf(id) + "\",\"chance\":" + std::to_string(chance) + "}";
  return j + "]";
}
std::string ChestJson(const char* stage, bool hard, u32 style, u32 x, u32 y, const Adds& adds, const std::vector<u32>& rm) {
  std::string j = std::string("{\"stage\":\"") + stage + "\",\"hard\":" + (hard ? "true" : "false") + ",\"style\":" +
                  std::to_string(style) + ",\"x\":" + std::to_string(x) + ",\"y\":" + std::to_string(y) + ",\"add\":" +
                  AddsJson(adds) + ",\"remove\":[";
  for (size_t i = 0; i < rm.size(); ++i) j += std::string(i ? "," : "") + "\"" + UuidOf(rm[i]) + "\"";
  return j + "]}";
}
void PublishTable(const std::string& chests, const std::string& drops) {
  const std::string text = "{\"version\":1,\"chests\":[" + chests + "],\"drops\":[" + drops + "]}";
  hi::Publish(hi::Build({hi::ReadItems(77, "HoDGameMod_77", &text)}, Ids()));
  EXPECT(hi::Current()->Log().empty(), "the test's table has a log line: %s", hi::Current()->Log()[0].c_str());
}

bool Near(double got, double want, double n) {  // within 5 standard deviations
  return std::fabs(got / n - want) <= 5 * std::sqrt(std::max(want * (1 - want), 1e-9) / n) + 1e-9;
}

constexpr int kMillion = 1000000;
u32 TypeOf(u32 id) { return hi::Decode(kT, id).type; }

// How often the game's dice are below t thousandths ((byte + byte) * byte mod 1000), over every value; t may have a
// decimal: the last thousandth then counts by its part.
double GameShare(double t) {
  static const std::vector<double> below = [] {
    std::vector<double> n(1001, 0);
    for (u32 two = 0; two <= 510; ++two)
      for (u32 third = 0; third < 256; ++third) n[two * third % 1000 + 1] += two < 256 ? two + 1 : 511 - two;
    for (u32 i = 1; i <= 1000; ++i) n[i] += n[i - 1];
    for (double& v : n) v /= 16777216.0;
    return n;
  }();
  if (t >= 1000) return 1;
  const u32 whole = static_cast<u32>(t);
  return below[whole] + (below[whole + 1] - below[whole]) * (t - whole);
}

// ---- 1. the arithmetic ----
void TestRates() {
  // states as the game has them: a run of neighbours (seed + handle + 1)
  const auto run = [](const std::vector<hl::Weighted>& items, const hl::Opener& o) {
    std::map<u32, int> n;
    for (int i = 0; i < kMillion; ++i) ++n[hl::PickChest(items, TypeOf, o, hl::RollsFrom(0x12345678u + i, hl::Roll::kChest))];
    return n;
  };
  auto one = run({{60, 300}}, {});
  EXPECT(Near(one[60], 0.03, kMillion), "one mod at 3%%: %d", one[60]);
  std::printf("one mod item at 3%%: %.3f%%\n", one[60] / 1e4);
  std::vector<hl::Weighted> fifty;
  for (u32 i = 0; i < 50; ++i) fifty.push_back({60 + i, 300});
  auto many = run(fifty, {});
  const int won = kMillion - many[0];
  EXPECT(Near(won, 0.5, kMillion), "50 mods at 3%% take half: %d", won);
  int lo = kMillion, hi_ = 0;
  for (u32 i = 0; i < 50; ++i) {
    EXPECT(Near(many[60 + i], 0.01, kMillion), "item %u of 50: %d", i, many[60 + i]);
    lo = std::min(lo, many[60 + i]), hi_ = std::max(hi_, many[60 + i]);
  }
  std::printf("50 mod items at 3%%: together %.3f%%, each %.3f%% to %.3f%%\n", won / 1e4, lo / 1e4, hi_ / 1e4);
  auto big = run({{60, 9000}}, {});
  EXPECT(Near(big[60], 0.5, kMillion), "one mod at 90%% is cut to half: %d", big[60]);
  auto uneven = run({{60, 1000}, {61, 3000}}, {});
  EXPECT(Near(uneven[60], 0.1, kMillion) && Near(uneven[61], 0.3, kMillion), "10%% and 30%%: %d %d", uneven[60], uneven[61]);
  // Luck 300 and a Thief Ring: (300 + 300 + 20) * 12 / 10 = 744
  auto lucky = run({{60, 300}}, {300, 1, 0});
  EXPECT(Near(lucky[60], 0.0744, kMillion), "3%% with Luck 300 and a Thief Ring: %d", lucky[60]);

  const auto drops = [](const std::vector<hl::Weighted>& items, i32 luck, u32 rings) {
    std::map<u32, int> n;
    for (int i = 0; i < kMillion; ++i) ++n[hl::PickDrop(items, luck, rings, hl::RollsFrom(0x9ABCDEF0u + i, hl::Roll::kDrop))];
    return n;
  };
  auto d1 = drops({{60, 250}}, 0, 0);
  EXPECT(Near(d1[60], GameShare(25), kMillion), "one drop at 2.5%%: %d", d1[60]);
  std::printf("one drop at 2.5%%: %.3f%%\n", d1[60] / 1e4);
  auto d50 = drops(fifty, 30, 0);  // the list's sum is 150%: always one of them, never two
  EXPECT(d50[0] == 0, "50 drops at 3%% each always give one: %d misses", d50[0]);
  auto d10 = drops(std::vector<hl::Weighted>(fifty.begin(), fifty.begin() + 10), 30, 1);  // ((300 + 30) + 5) * 1.5
  EXPECT(Near(kMillion - d10[0], GameShare(502.5), kMillion), "ten drops, Luck 30 once, a ring once: %d", kMillion - d10[0]);
  for (u32 i = 0; i < 10; ++i) EXPECT(Near(d10[60 + i], GameShare(502.5) / 10, kMillion), "drop %u of ten: %d", i, d10[60 + i]);
}

void TestDropDice() {
  EXPECT(std::fabs(GameShare(5) - 0.0133) < 1e-4 && std::fabs(GameShare(50) - 0.0566) < 1e-4, "the game's shares: %f %f",
         GameShare(5), GameShare(50));  // (LUCK.md 3.2)
  // every chance a mod can name, from 0.01%, with low and high Luck
  for (u32 chance : {1u, 5u, 50u, 55u, 250u, 1000u, 3000u, 9990u})
    for (i32 luck : {0, 4, 60, 300}) {
      int n = 0;
      for (int i = 0; i < kMillion; ++i)
        n += hl::PickDrop({{60, chance}}, luck, 0, hl::RollsFrom(0x31415926u + i, hl::Roll::kDrop)) != 0;
      const double want = GameShare(std::min(chance / 10.0 + luck, 1000.0));
      EXPECT(Near(n, want, kMillion), "chance %u, Luck %d: %d, the game's dice %.0f", chance, luck, n, want * kMillion);
    }
  for (int i = 0; i < kMillion; ++i) {
    const u64 win = hl::RollsFrom(i, hl::Roll::kSoul).win;
    const u32 x = static_cast<u32>(win), roll = hl::DropRoll(win);
    EXPECT(roll < hl::kWhole && roll / 10 == ((x & 0xFF) + (x >> 24)) * ((x >> 16) & 0xFF) % 1000, "roll %u of %08X", roll, x);
    if (g_fail > 20) return;
  }
}

void TestDropChance() {
  // one entry is the game's rule: per mille, truncated at each ring; here in 1/10,000, so never more than 0.2% apart
  for (u32 pm = 1; pm <= 1000; pm += 3)
    for (i32 luck : {0, 1, 30, 255, 999})
      for (u32 rings = 0; rings <= 2; ++rings) {
        u32 game = pm + luck;
        for (u32 i = 0; i < rings; ++i) game = static_cast<u32>((game + 5.0f) * 1.5f);
        const double got = hl::DropChance(pm * 10, luck, rings) / 10.0;
        EXPECT(std::fabs(got - std::min<double>(game, 1000)) <= 2, "drop %u Luck %d rings %u: %f, the game %u", pm, luck,
               rings, got, game);
      }
  EXPECT(hl::DropChance(0, 999, 2) == 0, "an empty list never drops");
  EXPECT(hl::DropChance(100, -50, 0) == 0, "Luck below 0 can take a chance to 0, not below");
}

void TestAbsurd() {
  std::vector<hi::Pick> add;
  for (u32 i = 0; i < 200000; ++i) add.push_back({60 + i % 100, 10000});
  add.push_back({0, 10000});
  add.push_back({500, 0});
  const auto use = hl::Usable(add, [](u32 id) { return id != 61; });
  EXPECT(use.size() == 99 && use[0].id == 60 && use[0].weight == 2000u * 10000u, "the same item's chances add up");
  std::map<u32, int> n;
  for (int i = 0; i < 100000; ++i) {
    ++n[hl::PickChest(use, TypeOf, {300, 0xFFFFFFFFu, 0xFFFFFFFFu}, hl::RollsFrom(i, hl::Roll::kChest)) ? 1 : 0];
    EXPECT(hl::PickDrop(use, 2000000000, 0xFFFFFFFFu, hl::RollsFrom(i, hl::Roll::kDrop)) != 0, "a full list drops");
  }
  EXPECT(Near(n[1], 0.5, 100000), "an absurd list still gets half: %d", n[1]);
  EXPECT(hl::ChestWeight(3, ~0ull, {300, 99, 99}) > 0 && hl::ChestWeight(3, ~0ull, {300, 99, 99}) <= (1ull << 48), "capped");
}

void TestPlaces() {
  hl::Places p;
  hl::Place got;
  p.Note(0x1000, {7, 0x2000, "a", false, 4, 1, 2});
  EXPECT(p.Find(0x1000, 7, 0x2000, &got) && got.stage == "a" && got.y == 2, "noted");
  EXPECT(!p.Find(0x1000, 8, 0x2000, &got) && !p.Find(0x1000, 7, 0x2001, &got) && !p.Find(0x1001, 7, 0x2000, &got),
         "another handle, other words or another object: no note");
  p.Note(0x1000, {9, 0x3000, "b", true, 5, 3, 4});
  EXPECT(!p.Find(0x1000, 7, 0x2000, &got) && p.Find(0x1000, 9, 0x3000, &got) && got.stage == "b", "the address made again");
  for (u32 i = 0; i < 100000; ++i) p.Note(0x100000 + i, {i, 0, "c"});
  EXPECT(p.Size() <= hl::Places::kMax && p.Size() > hl::Places::kMax / 3 && p.Find(0x100000 + 99999, 99999, 0, &got) && !p.Find(0x1000, 9, 0x3000, &got),
         "the oldest notes go");
}

// ---- 2. the ports ----
using Fn = void (*)(PPCContext&, u8*);
struct Ran {
  u32 r3;
  std::vector<u64> keep;
};
Ran Run(GuestMem& m, Fn f, u32 r3) {
  PPCContext c = NewContext(kStack + kStackSize - 0x400);
  c.r25.u64 = 0x1111, c.r26.u64 = 0x2222, c.r27.u64 = 0x3333, c.r28.u64 = 0x4444;
  c.r29.u64 = 0x5555, c.r30.u64 = 0x6666, c.r31.u64 = 0x7777;
  c.r3.u64 = r3;
  f(c, m.base());
  EXPECT(g_saves.empty(), "the saves balance");
  return {c.r3.u32, {c.r1.u64, c.r25.u64, c.r26.u64, c.r27.u64, c.r28.u64, c.r29.u64, c.r30.u64, c.r31.u64}};
}
u32 Diff(const GuestMem& a, const GuestMem& b) {
  const std::pair<u32, u32> all[] = {{kData, kDataSize}, {kHeap, 0x2000}, {kGlobals, kGlobalsSize},
                                     {kGameData, kGameDataSize}, {kStack, kStackSize}};
  for (const auto& [at, size] : all)
    if (const u32 d = GuestMem::FirstDiff(a, b, at, size)) return d;
  return 0;
}
void Clear(GuestMem& m, u32 a, u32 size) { std::memset(m.base() + a, 0, size); }

struct ChestCase {
  World w;
  u32 style = 0, state = 0;
  bool hard = false;
  std::vector<std::pair<u32, u32>> own;  // (item, chance 0-1000)
};
constexpr u32 kX = 0xFFF0, kY = 560;  // (x past 0x7FFF: the maker's caller reads it signed)
void PutChest(GuestMem& m, const ChestCase& c) {
  Clear(m, kChest, 0x200);
  Clear(m, kHeap, 0x2000);
  Clear(m, kVector, 0x1000);
  Clear(m, kStack, kStackSize);
  m.W8(kGameData + 0x588 + 4036, c.hard);
  m.W32(kChest, kChestVt);
  m.W32(kChest + 4, kChestHandle);
  m.W32(kChest + 228, 1);
  m.W32(kChest + 240, c.style);
  m.W32(kChest + 268, kVector);
  m.W32(kChest + 272, kVector);
  m.W8(kChest + 296, 1);
  m.W32(kChest + 404, 16 + 8 * static_cast<u32>(c.own.size()));
  m.W32(kChest + 408, kWords);
  for (u32 i = 0; i < c.own.size(); ++i) {
    const auto d = hi::Decode(kT, c.own[i].first);
    m.W32(kWords + 16 + 8 * i, d.type << 16 | d.index);
    m.W32(kWords + 20 + 8 * i, c.own[i].second);
  }
  m.W32(GenOf(m, kChestHandle), c.state);
}
u32 MakeItem(std::mt19937& r) { return 1 + r() % 2400; }
ChestCase RandomChest(std::mt19937& r) {
  ChestCase c;
  c.style = r() % 3 == 0 ? 4 : r() % 6;
  c.state = r();
  c.hard = r() & 1;
  for (u32 i = r() % 7; i; --i) {
    const u32 id = MakeItem(r);
    c.own.push_back({id, r() % 5 ? r() % 400 : 0});
  }
  for (u32 i = r() % 4 ? r() % 8 : 0; i; --i) c.w.pool.push_back(MakeItem(r));
  for (const auto& e : c.own)
    if (r() % 4) c.w.usable.insert(e.first);
  c.w.luck = r() % 5 ? r() % 60 : static_cast<double>(r() % 500) - 50;
  c.w.thief = r() % 3, c.w.soul = r() % 3;
  c.w.online = r() % 4 == 0;
  return c;
}
// The list and the pick, through the originals or the ports. Returns what the pick gave.
Ran Open(GuestMem& m, const ChestCase& c, bool port) {
  World w = c.w;
  g_w = &w;
  PutChest(m, c);
  if (port) hl::GimmickMade(m.base(), kChest, static_cast<int16_t>(kX), kY, kWords);
  Run(m, port ? port_sub_823A8CD0 : gen_sub_823A8CD0, kChest);
  Ran out = Run(m, port ? port_sub_823AA6D8 : gen_sub_823AA6D8, kChest);
  g_w = nullptr;
  return out;
}

void TestChests(GuestMem& a, GuestMem& b) {
  std::mt19937 r(11);
  const Adds adds = {{60, 900}, {1700, 600}, {60, 300}, {2300, 500}, {700, 800}};
  int same = 0, won = 0, waters = 0;
  for (int i = 0; i < 60000; ++i) {
    ChestCase c = RandomChest(r);
    const int how = i % 6;
    if (how == 0) PublishTable("", "");
    if (how == 1) PublishTable(ChestJson("stage00_04", c.hard, c.style, kX, kY, adds, {1, 60}), "");
    if (how == 2)
      PublishTable(ChestJson("stage00_03", !c.hard, c.style, kX, kY, adds, {}) + "," +
                       ChestJson("stage00_03", c.hard, c.style + 1, kX, kY, adds, {}) + "," +
                       ChestJson("stage00_03", c.hard, c.style, kX, kY + 1, adds, {}),
                   "");
    if (how >= 3) PublishTable(ChestJson("stage00_03", c.hard, c.style, kX, kY, adds, {}), "");
    for (u32 id : {60u, 1700u, 2300u}) c.w.usable.insert(id);  // (700 stays unusable unless the chest has it)
    const Ran o = Open(a, c, false), p = Open(b, c, true);
    const u32 d = Diff(a, b);
    EXPECT(d == 0, "chest %d (%d): the bytes differ at %08X", i, how, d);
    EXPECT(o.keep == p.keep, "chest %d (%d): a kept register differs", i, how);
    if (how < 3) EXPECT(o.r3 == p.r3, "chest %d (%d): no list for it, yet %u for %u", i, how, p.r3, o.r3);
    const bool water = c.style == 3 && c.w.online;
    // what the arithmetic says the roll gives
    u32 want = 0;
    if (how >= 3 && !water) {
      const auto u = hl::Usable(hi::Current()->Chests()[0].add, [&](u32 id) { return c.w.usable.count(id) != 0; });
      want = hl::PickChest(u, TypeOf, {b.R32(kChest + 308), b.R32(kChest + 300), b.R32(kChest + 304)},
                           hl::RollsFrom(b.R32(GenOf(b, kChestHandle)), hl::Roll::kChest));
    }
    if (water) {
      ++waters;
      EXPECT(p.r3 == 2343, "Water of Life stays: %u", p.r3);
    }
    EXPECT(p.r3 == (want ? want : o.r3), "chest %d (%d): %u, want %u (the game's %u)", i, how, p.r3, want, o.r3);
    if (how >= 3) ++(want ? won : same);
    if (g_fail > 20) return;
  }
  std::printf("chests: 60000 compared; with a list: the mods' roll won %d, lost %d (the game's pick kept)\n", won, same);
  EXPECT(won > 1000 && same > 1000 && waters > 100, "every case was seen");

  // the weights: an added entry counts as the game counts its own (what sub_823AA6D8 stores in its list)
  PublishTable("", "");
  for (int i = 0; i < 3000; ++i) {
    ChestCase c = RandomChest(r);
    const u32 id = MakeItem(r), chance = 1 + r() % 999;
    c.own = {{id, chance}};
    c.w.pool.clear(), c.w.usable = {id}, c.style = 1;
    Open(a, c, false);
    const u64 want = hl::ChestWeight(TypeOf(id), chance * 10, {a.R32(kChest + 308), a.R32(kChest + 300), a.R32(kChest + 304)});
    EXPECT(a.R32(kHeap + 4) == want, "item %u type %u: the game's weight %u, ours %llu", id, TypeOf(id), a.R32(kHeap + 4),
           static_cast<unsigned long long>(want));
  }

  // remove: as a chest whose record never had the item
  for (int i = 0; i < 20000; ++i) {
    ChestCase c = RandomChest(r);
    if (c.own.empty()) continue;
    const u32 gone = c.own[r() % c.own.size()].first;
    PublishTable(ChestJson("stage00_03", c.hard, c.style, kX, kY, {}, {gone}), "");
    ChestCase less = c;
    less.own.clear();
    for (const auto& e : c.own)
      if (e.first != gone) less.own.push_back(e);
    const Ran o = Open(a, less, false), p = Open(b, c, true);
    EXPECT(o.r3 == p.r3 && a.R32(kChest + 260) == b.R32(kChest + 260) &&
               a.R32(GenOf(a, kChestHandle)) == b.R32(GenOf(b, kChestHandle)),
           "remove %d: %u, want %u", i, p.r3, o.r3);
    if (g_fail > 20) return;
  }
  // in both lists: the game's entry goes, the mod's stays
  {
    ChestCase c;
    c.style = 4, c.own = {{60, 1000}}, c.w.usable = {60};
    PublishTable(ChestJson("stage00_03", false, 4, kX, kY, {{60, 5000}}, {60}), "");
    int mod = 0, treasure = 0;
    for (u32 i = 0; i < 20000; ++i) {
      c.state = 1000 + i;
      const u32 got = Open(b, c, true).r3;
      mod += got == 60, treasure += got == 7;
    }
    EXPECT(mod + treasure == 20000 && Near(mod, 0.5, 20000), "removed and added: the mod's %d, Treasure %d", mod, treasure);
  }
  // no player here, or a chest whose note is another record's: the game's pick
  {
    ChestCase c;
    c.style = 4, c.own = {{61, 1000}}, c.w.usable = {60, 61};
    PublishTable(ChestJson("stage00_03", false, 4, kX, kY, {{60, 5000}}, {}), "");
    for (u32 i = 0; i < 100; ++i) {
      c.state = i;
      World w = c.w;
      g_w = &w;
      PutChest(b, c);
      hl::GimmickMade(b.base(), kChest, static_cast<int16_t>(kX), kY, kWords);
      Run(b, port_sub_823A8CD0, kChest);
      w.player = i % 2 == 0;
      if (i % 2 == 0) b.W32(kChest + 408, kWords + 4);
      EXPECT(Run(b, port_sub_823AA6D8, kChest).r3 == 61, "no player or no note: the game's pick");
      g_w = nullptr;
    }
    // Survival has sets of its own: nothing is noted
    b.W32(kChest + 4, 0x00090009);
    b.W32(kChest + 408, kWords);
    b.W32(0x82933588 + 0xFB8, 2);
    hl::GimmickMade(b.base(), kChest, static_cast<int16_t>(kX), kY, kWords);
    b.W32(0x82933588 + 0xFB8, 0);
    PPCContext x = NewContext(kStack + 0x8000);
    x.r30.u64 = kChest, x.r3.u64 = 123;
    hl::OnChestPicked(x, b.base());
    EXPECT(x.r3.u32 == 123, "no note in Survival");
  }
}

void TestDrops(GuestMem& a, GuestMem& b) {
  std::mt19937 r(23);
  const std::string list = AddsJson({{60, 700}, {1700, 500}, {60, 100}, {700, 900}});
  const std::string entry = std::string("{\"enemy\":\"") + UuidOf(1) + "\",\"record\":\"";
  int game = 0, mods = 0, none = 0, soul_item = 0, soul_wrong = 0;
  for (int i = 0; i < 60000; ++i) {
    World w;
    w.luck = r() % 5 ? r() % 60 : r() % 500;
    w.thief = r() % 3;
    w.player = r() % 20 != 0;
    const u32 who = r() % 4;
    w.character = who == 0 ? 1 : who == 1 ? 5 : who == 2 ? kMixSouls : kMixPlain;
    const bool engine = r() % 4 != 0;
    hod::items::souldrop::g_souls = engine ? +[](u32 id) { return id == kMixSouls; } : nullptr;
    const bool earns = w.character == 1 || (engine && w.character == kMixSouls);
    const u32 common = r() % 4 ? MakeItem(r) : 0, rare = r() % 4 ? MakeItem(r) : 0, state = r();
    const u32 cc = r() % 3 ? r() % 300 : 0, rc = r() % 3 ? r() % 100 : 0;
    const bool record = r() % 30 != 0, named = i % 3 == 2;
    for (u32 id : {0u, 60u, 1700u}) w.usable.insert(id);
    if (r() % 2) w.usable.insert(common);
    if (r() % 2) w.usable.insert(rare);
    const auto word = [](u32 id) {
      const auto d = hi::Decode(kT, id);
      return id ? d.type << 16 | d.index : 0;
    };
    for (GuestMem* m : {&a, &b}) {
      Clear(*m, kEnemy, 0xF400);
      Clear(*m, kStack, kStackSize);
      m->W32(kEnemy + 4, kEnemyHandle);
      m->W32(kEnemy + 192, record ? kRecord : 0);
      m->W32(kRecord + 28, word(common));
      m->W32(kRecord + 32, word(rare));
      m->W32(kRecord + 68, cc);             // (+70 the common chance, +72 the rare one)
      m->W32(kRecord + 72, rc << 16);
      WS(*m, kRecord + 0x50, "Zombi_0123456789x");  // (16 bytes with no end: the next field follows)
      m->W32(GenOf(*m, kEnemyHandle), state);
    }
    // no list; a list for a record that differs by case only (a DLC variant's name); a list for this one
    if (i % 3 == 0) PublishTable("", "");
    if (i % 3 == 1) PublishTable("", entry + "zombi_0123456789\",\"add\":" + list + "}");
    if (named) PublishTable("", entry + "Zombi_0123456789\",\"add\":" + list + "}");
    g_w = &w;
    const Ran o = Run(a, gen_sub_82242F18, kEnemy), p = Run(b, port_sub_82242F18, kEnemy);
    g_w = nullptr;
    const u32 was = a.R32(kEnemy + 62360), got = b.R32(kEnemy + 62360);
    EXPECT(o.keep == p.keep, "drop %d: a kept register differs", i);
    u32 want = was;
    if (named && !was && record && w.player) {
      // (the souls, here 1700, of Soma and of a character with his `souls` group are the soul roll's)
      const auto use = hl::Usable(hi::Current()->Drops()[0].add, [&](u32 id) {
        return w.usable.count(id) != 0 && !(earns && hi::Decode(kT, id).type == 6);
      });
      want = hl::PickDrop(use, static_cast<i32>(w.luck), w.thief,
                          hl::RollsFrom(a.R32(GenOf(a, kEnemyHandle)), hl::Roll::kDrop));
    }
    EXPECT(got == want, "drop %d: %u, want %u (the game's %u)", i, got, want, was);
    b.W32(kEnemy + 62360, was);
    const u32 d = Diff(a, b);  // (the generators' states too)
    EXPECT(d == 0, "drop %d: the bytes differ at %08X", i, d);
    if (named) ++(was ? game : got ? mods : none);
    if (named && !was && got && hi::Decode(kT, got).type == 6) ++(earns ? soul_wrong : soul_item);
    if (g_fail > 20) return;
  }
  hod::items::souldrop::g_souls = nullptr;
  EXPECT(soul_wrong == 0 && soul_item > 100, "a soul as an item: %d for the soul roll's characters, %d for others",
         soul_wrong, soul_item);
  std::printf("drops: 60000 compared; with a list: the game's item %d, a mod's %d, nothing %d\n", game, mods, none);
  EXPECT(game > 500 && mods > 500 && none > 500, "every case was seen");
}

// 4. One chance, once in the enemy's own row for the generated originals and once in a mod's list for the ports.
void TestSameShares(GuestMem& a, GuestMem& b) {
  constexpr int kRolls = 100000;
  const std::string entry = std::string("{\"enemy\":\"") + UuidOf(1) + "\",\"record\":\"Zombi_0123456789\",\"add\":";
  std::mt19937 r(59);
  const auto word = [](u32 id) {
    const auto d = hi::Decode(kT, id);
    return d.type << 16 | d.index;
  };
  double least = 1, most = 0;
  for (u32 chance : {5u, 25u, 100u})
    for (u32 luck : {0u, 4u, 60u, 300u})
      for (u32 rings : {0u, 1u})
        for (int kind = 0; kind < 3; ++kind) {  // the common item, the rare one, the soul
          const bool soul = kind == 2;
          const u32 item = soul ? 1700 : 60, at = kEnemy + (soul ? 62364 : 62360);
          PublishTable("", entry + AddsJson({{item, chance * 10}}) + "}");
          World w;
          w.character = soul ? 1 : 5;
          w.luck = luck, w.thief = rings, w.soul = rings, w.player = true, w.memory = w.joins = true;
          w.usable = {0, item};
          for (GuestMem* m : {&a, &b}) {
            Clear(*m, kEnemy, 0xF400);
            Clear(*m, kHeap, 0x2000);
            Clear(*m, kStack, kStackSize);
            m->W32(kEnemy + 4, kEnemyHandle);
            m->W32(kEnemy + 192, kRecord);
            for (u32 off : {28u, 32u, 36u, 44u, 68u, 72u}) m->W32(kRecord + off, 0);
            WS(*m, kRecord + 0x50, "Zombi_0123456789x");
          }
          if (kind == 0) a.W32(kRecord + 28, word(item)), a.W32(kRecord + 68, chance);
          if (kind == 1) a.W32(kRecord + 32, word(item)), a.W32(kRecord + 72, chance << 16);
          if (kind == 2) a.W32(kRecord + 36, word(item)), a.W32(kRecord + 44, chance << 16);
          int game = 0, mods = 0;
          g_w = &w;
          for (int i = 0; i < kRolls; ++i) {
            for (GuestMem* m : {&a, &b}) {
              w.next = 0;
              w.made.clear();
              m->W32(at, 0);
              m->W32(GenOf(*m, kEnemyHandle), r());
              const bool port = m == &b;
              Run(*m, soul ? port ? port_sub_82243248 : gen_sub_82243248 : port ? port_sub_82242F18 : gen_sub_82242F18, kEnemy);
              (port ? mods : game) += m->R32(at) == item;
            }
          }
          g_w = nullptr;
          double t = chance + luck;
          if (rings) t = std::floor((t + 5) * 1.5);
          const double want = GameShare(t);
          EXPECT(Near(game, want, kRolls), "kind %d, chance %u, Luck %u, rings %u: the game %d, counted out %.0f", kind, chance,
                 luck, rings, game, want * kRolls);
          // (a mod's chance keeps the half thousandth the game cuts at a ring)
          const double own = GameShare(rings ? (chance + luck + 5) * 1.5 : t);
          EXPECT(Near(mods, own, kRolls), "kind %d, chance %u, Luck %u, rings %u: a mod's %d, the game's dice %.0f", kind, chance,
                 luck, rings, mods, own * kRolls);
          if (luck == 4 && !rings && chance == 5) least = std::min(least, 1.0 * mods / game), most = std::max(most, 1.0 * mods / game);
          if (g_fail > 20) return;
        }
  std::printf("same shares: 72 cases of %d rolls; 0.5%% at Luck 4: a mod's is %.2f to %.2f of the game's\n", kRolls, least, most);
}

// Any number of Thief or Soul Eater Rings: a certain drop stays one (HoldChance), and a million rings take no time.
void TestManyRings(GuestMem& a, GuestMem& b) {
  std::mt19937 r(47);
  PublishTable("", "");
  int certain = 0, wrapped = 0;
  for (int i = 0; i < 6000; ++i) {
    const u32 counts[] = {3, 6, 9, 14, 20, 22, 24, 30, 128, 1000, 30000, 1000000000};
    const u32 rings = counts[r() % 12], chance = r() % 40, state = r();
    double c = chance;
    for (u32 k = 0; k < rings && c < 1000; ++k) c = std::floor((c + 5) * 1.5);
    for (int kind = 0; kind < 3; ++kind) {  // the rare item, the common one, the soul
      World w;
      w.character = 1, w.thief = rings, w.soul = rings, w.player = true, w.memory = w.joins = true;
      w.usable = {60};
      for (GuestMem* m : {&a, &b}) {
        Clear(*m, kEnemy, 0xF400);
        Clear(*m, kHeap, 0x2000);
        Clear(*m, kStack, kStackSize);
        m->W32(kEnemy + 4, kEnemyHandle);
        m->W32(kEnemy + 192, kRecord);
        const auto d = hi::Decode(kT, 60);
        m->W32(kRecord + 28, kind == 1 ? d.type << 16 | d.index : 0);
        m->W32(kRecord + 32, kind == 0 ? d.type << 16 | d.index : 0);
        m->W32(kRecord + 36, 6 << 16 | 9);
        m->W32(kRecord + 44, chance << 16);
        m->W32(kRecord + 68, kind == 1 ? chance : 0);
        m->W32(kRecord + 72, kind == 0 ? chance << 16 : 0);
        m->W32(GenOf(*m, kEnemyHandle), state);
      }
      const u32 at = kEnemy + (kind == 2 ? 62364 : 62360);
      World wa = w;
      g_w = &w;
      Run(b, kind == 2 ? port_sub_82243248 : port_sub_82242F18, kEnemy);
      g_w = nullptr;
      if (chance == 0) continue;  // (the game rolls nothing of chance 0)
      if (c >= 1000) {
        ++certain;
        EXPECT(b.R32(at) != 0, "kind %d, %u rings, chance %u: nothing", kind, rings, chance);
      }
      if (rings > 30000) continue;  // (the original takes them one by one)
      g_w = &wa;
      Run(a, kind == 2 ? gen_sub_82243248 : gen_sub_82242F18, kEnemy);
      g_w = nullptr;
      if (rings <= 9) EXPECT(a.R32(at) == b.R32(at), "kind %d, %u rings: not the game's answer", kind, rings);
      wrapped += c >= 1000 && a.R32(at) == 0;
    }
    if (g_fail > 20) return;
  }
  std::printf("many rings: %d certain drops, %d of them lost by the original\n", certain, wrapped);
  EXPECT(certain > 5000 && wrapped > 5, "every case was seen");
}

void TestSouls(GuestMem& a, GuestMem& b) {
  std::mt19937 r(31);
  // 1700 and 1660: souls; 60: no soul; 1800: a soul the player can't use
  const std::string list = AddsJson({{60, 2000}, {1700, 700}, {1660, 400}, {1800, 900}});
  const std::string entry = std::string("{\"enemy\":\"") + UuidOf(1) + "\",\"record\":\"";
  int game = 0, mods = 0, none = 0, lost = 0, mix_game = 0, mix_mods = 0, mix_none = 0, mix_off = 0;
  for (int i = 0; i < 60000; ++i) {
    World w;
    w.luck = r() % 5 ? r() % 60 : r() % 500;
    w.soul = r() % 3, w.thief = r() % 3;
    w.player = r() % 20 != 0;
    const u32 who = r() % 16;   // (Soma half the time)
    w.character = who < 8 ? 1 : who < 11 ? kMixSouls : who < 13 ? kMixPlain : 5;
    const bool engine = r() % 6 != 0;   // (none: a mod character's group is not known, Soma alone)
    hod::items::souldrop::g_souls = engine ? +[](u32 id) { return id == kMixSouls; } : nullptr;
    const bool earns = w.character == 1 || (engine && w.character == kMixSouls);
    w.other_form = r() % 12 == 0, w.other_form2 = r() % 12 == 0;
    w.memory = r() % 20 != 0, w.joins = r() % 20 != 0;
    w.usable = {60, 1700, 1660};
    const u32 index = r() % 200, chance = r() % 3 ? r() % 300 : 0, has = r() % 4 ? 1 : 0, state = r();
    const bool record = r() % 30 != 0, named = i % 3 == 2;
    for (GuestMem* m : {&a, &b}) {
      Clear(*m, kEnemy, 0xF400);
      Clear(*m, kHeap, 0x2000);
      Clear(*m, kStack, kStackSize);
      m->W32(kEnemy + 4, kEnemyHandle);
      m->W32(kEnemy + 192, record ? kRecord : 0);
      WF(*m, kEnemy + 88, 320.5f);
      WF(*m, kEnemy + 92, 64.25f);
      m->W32(kRecord + 36, has ? 6 << 16 | index : 0);
      m->W32(kRecord + 44, chance << 16);
      WS(*m, kRecord + 0x50, "Zombi_0123456789x");
      m->W32(GenOf(*m, kEnemyHandle), state);
    }
    if (i % 3 == 0) PublishTable("", "");
    if (i % 3 == 1) PublishTable("", entry + "zombi_0123456789\",\"add\":" + list + "}");
    if (named) PublishTable("", entry + "Zombi_0123456789\",\"add\":" + list + "}");
    World wa = w, wb = w;
    if (earns) wa.character = 1;   // (the original for Soma: what the port gives this character)
    g_w = &wa;
    const Ran o = Run(a, gen_sub_82243248, kEnemy);
    g_w = &wb;
    const Ran p = Run(b, port_sub_82243248, kEnemy);
    g_w = nullptr;
    const u32 was = a.R32(kEnemy + 62364), got = b.R32(kEnemy + 62364);
    EXPECT(o.keep == p.keep, "soul %d: a kept register differs", i);
    u32 pick = 0;
    if (named && !was && record && w.player && earns && !w.other_form && !w.other_form2) {
      const auto use = hl::Usable(hi::Current()->Drops()[0].add, [](u32 id) { return id == 1700 || id == 1660; });
      pick = hl::PickDrop(use, static_cast<i32>(w.luck), w.soul, hl::RollsFrom(a.R32(GenOf(a, kEnemyHandle)), hl::Roll::kSoul));
    }
    const bool made = pick && w.memory, kept = made && w.joins;
    EXPECT(got == (kept ? pick : was), "soul %d: %u, want %u (the game's %u)", i, got, kept ? pick : was, was);
    EXPECT(wb.made.size() == wa.made.size() + made && wb.started == wa.started + made &&
               wb.freed == wa.freed + (made && !w.joins),
           "soul %d: %zu made, %u started, %u freed", i, wb.made.size(), wb.started, wb.freed);
    if (made && !wb.made.empty()) {
      const Made m = wb.made.back(), want = {m.at, b.R32(kEnemy + 88), b.R32(kEnemy + 92), (pick - 1651) % 3, pick,
                                             kPlayerHandle};
      EXPECT(m == want, "soul %d: made id %u group %u for %08X", i, m.id, m.group, m.player);
    } else {
      EXPECT(wa.made == wb.made, "soul %d: another object", i);
    }
    if (pick) {  // (else every byte is the game's: no soul, so no object and no id)
      b.W32(kEnemy + 62364, was);
      for (GuestMem* m : {&a, &b}) Clear(*m, kHeap, 0x2000), Clear(*m, kStack, kStackSize);
    }
    const u32 d = Diff(a, b);  // (the generators' states too)
    EXPECT(d == 0, "soul %d: the bytes differ at %08X", i, d);
    if (named) ++(was ? game : kept ? mods : pick ? lost : none);
    if (w.character == kMixSouls) ++(!engine ? mix_off : was ? mix_game : got ? mix_mods : mix_none);
    if (g_fail > 20) return;
  }
  hod::items::souldrop::g_souls = nullptr;
  std::printf("souls: a character with `souls`: the game's soul %d, a mod's %d, nothing %d; with no engine %d\n", mix_game,
              mix_mods, mix_none, mix_off);
  EXPECT(mix_game > 200 && mix_mods > 50 && mix_off > 200, "every case of a character with `souls` was seen");
  std::printf("souls: 60000 compared; with a list: the game's soul %d, a mod's %d, one that found no place %d, nothing %d\n",
              game, mods, lost, none);
  EXPECT(game > 500 && mods > 500 && none > 500 && lost > 50, "every case was seen");
}

}  // namespace

int main() {
  gen_harness::g_resolve = ResolveFn;
  TestRates();
  TestDropDice();
  TestDropChance();
  TestAbsurd();
  TestPlaces();
  for (auto* test : {TestChests, TestDrops, TestSameShares, TestManyRings, TestSouls}) {
    GuestMem a, b;
    Setup(a);
    Setup(b);
    test(a, b);
  }
  std::printf("test_loot: %s\n", g_fail ? "FAILED" : "ok");
  return g_fail ? 1 : 0;
}
