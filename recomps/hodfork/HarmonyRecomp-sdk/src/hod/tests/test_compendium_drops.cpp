// OpenHoD: the drops format 2 mods give an enemy, on its page of the Monster Compendium (src/hod/ports/compendium_drops.*).
//
// 1. The rows (Make) and the chances: against the roll's own numbers (items/loot.h), and the stars against the game's.
// 2. The page in a fake guest memory: the page's port sets the texts (compendium_page.cpp), the game's own code draws it
//    (gen/compendium_draw.inc, compendium_stars.inc) through the hooks of compendium_drops.cpp. What is on the page is read
//    back: the texts of its widgets, the stars and orbs drawn. Without a list for the enemy, and with no list at all, it is
//    the game's, call for call; the registers stay as they are.
#include "gen_harness.h"

#include <algorithm>
#include <cmath>
#include <functional>
#include <map>
#include <memory>
#include <set>
#include <string>
#include <tuple>
#include <vector>

#include "../bestiary.h"
#include "../chars/current.h"
#include "../ids/registry.h"
#include "../items/items.h"
#include "../items/itemtable.h"
#include "../items/loot.h"
#include "../items/soul_drops.h"
#include "../ports/bestiary_ports.h"
#include "../ports/compendium_drops.h"

#define DECL(x) extern "C" REX_FUNC(x);
DECL(sub_82223348) DECL(sub_8224BA18) DECL(sub_823717A0) DECL(sub_82371880) DECL(sub_823C8D50) DECL(sub_823C98B0)
DECL(sub_823CA6D8) DECL(sub_823D2520) DECL(sub_823DA0C8) DECL(sub_823DA2D0) DECL(sub_823DAE00) DECL(sub_823DC188)
DECL(sub_823F8D18) DECL(sub_823F9048) DECL(sub_823F9208) DECL(sub_823F9370) DECL(sub_823FEB30) DECL(sub_823FEC10)
DECL(sub_823FECF0) DECL(sub_8245D9A0) DECL(sub_8246EC70) DECL(sub_82476250) DECL(sub_82755180) DECL(sub_827551C0)
DECL(rexshim_memcpy) DECL(sub_823F82A0) DECL(sub_823F7C40) DECL(sub_823F7548)
#define SAVES(n) DECL(__savegprlr_##n) DECL(__restgprlr_##n)
SAVES(17) SAVES(23) SAVES(25) SAVES(26) SAVES(28) SAVES(29)
DECL(__savefpr_27) DECL(__restfpr_27) DECL(__savefpr_28) DECL(__restfpr_28)
#include "gen/compendium_draw.inc"
#include "gen/compendium_stars.inc"

namespace cd = hod::compendium_drops;
namespace hi = hod::items;
namespace hl = hod::items::loot;
using gen_harness::GuestMem;
using gen_harness::NewContext;

namespace {

constexpr u32 kT[17] = {0, 1, 41, 51, 551, 1551, 1651, 1851, 1861, 2061, 2161, 2211, 2221, 2321, 7321, 8321, 8331};
constexpr u32 kGameData = 0x82933588;
constexpr u32 kPage = 0x60001000, kList = 0x60002000, kArr = 0x60002100, kEnt = 0x60002200, kRec = 0x60003000;
constexpr u32 kWidgets = 0x60010000, kWidget = 0x200, kVt = 0x60005000, kStars = 0x60006000, kOrbs = 0x60007000;
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000;
constexpr u32 kSoulExt = 0x10000 + (6 << 20) + 2, kFoodExt = 0x10000 + (13 << 20) + 3;  // (ids past the game's own)

struct Star {
  u32 x, y, n;
  auto operator<=>(const Star&) const = default;
};
struct World {
  std::set<u32> had;            // items the player has had (ids)
  std::map<u32, u32> level;     // a soul's index -> its level
  std::set<u32> unusable;
  float luck = 0, thief = 0, soul = 0;
  std::map<u32, std::string> text;  // widget offset -> text
  std::map<std::pair<u32, u32>, u32> stars;  // (x of the row, y) -> drawn
  std::map<int, std::vector<u32>> orbs;      // x -> cells
  std::vector<std::tuple<std::string, u32, u32, u32, u32>> log;
};
World* g_w = nullptr;
void Log(const char* fn, PPCContext& c) { g_w->log.emplace_back(fn, c.r3.u32, c.r4.u32, c.r5.u32, c.r6.u32); }

struct Saved {
  u64 r[18];
  double f[18];
};
std::vector<Saved> g_gpr, g_fpr;
void Save(std::vector<Saved>& to, PPCContext& c) {
  Saved s;
  for (int i = 0; i < 18; ++i) s.r[i] = (&c.r14)[i].u64, s.f[i] = (&c.f14)[i].f64;
  to.push_back(s);
}
void RestG(PPCContext& c, int from) {
  for (int i = from - 14; i < 18; ++i) (&c.r14)[i].u64 = g_gpr.back().r[i];
  g_gpr.pop_back();
}
void RestF(PPCContext& c, int from) {
  for (int i = from - 14; i < 18; ++i) (&c.f14)[i].f64 = g_fpr.back().f[i];
  g_fpr.pop_back();
}
void WF(uint8_t* base, u32 a, float v) {
  u32 b;
  std::memcpy(&b, &v, 4);
  REX_STORE_U32(a, b);
}
void Str(uint8_t* base, u32 a, const std::string& s) {
  for (size_t i = 0; i <= s.size(); ++i) REX_STORE_U8(a + static_cast<u32>(i), static_cast<u8>(s.c_str()[i]));
}
std::string Read(uint8_t* base, u32 a) {
  std::string s;
  for (; REX_LOAD_U8(a); ++a) s += static_cast<char>(REX_LOAD_U8(a));
  return s;
}
u32 IdOfPacked(u32 item) {
  u32 id = 0;
  hi::IdOf(kT, item >> 16, item & 0xFFFF, &id);
  return id;
}

}  // namespace

#define SAVED(n)                                       \
  REX_FUNC(__savegprlr_##n) { Save(g_gpr, ctx); }      \
  REX_FUNC(__restgprlr_##n) { RestG(ctx, n); }
extern "C" {
SAVED(17) SAVED(23) SAVED(25) SAVED(26) SAVED(28) SAVED(29)
REX_FUNC(__savefpr_27) { Save(g_fpr, ctx); }
REX_FUNC(__restfpr_27) { RestF(ctx, 27); }
REX_FUNC(__savefpr_28) { Save(g_fpr, ctx); }
REX_FUNC(__restfpr_28) { RestF(ctx, 28); }
// the game's own functions behind the hooks
REX_FUNC(__imp__sub_823F7548) { gen_sub_823F7548(ctx, base); }
REX_FUNC(__imp__sub_823F7C40) { gen_sub_823F7C40(ctx, base); }
REX_FUNC(__imp__sub_823F8D18) {
  if (ctx.r6.u32) g_w->stars[{ctx.r4.u32, ctx.r5.u32}] += ctx.r6.u32;
  gen_sub_823F8D18(ctx, base);
}
REX_FUNC(sub_823F9208) { gen_sub_823F9208(ctx, base); }
REX_FUNC(sub_82223348) { ctx.r3.u64 = kGameData; }
REX_FUNC(sub_8224BA18) { ctx.r3.u64 = 0; }
REX_FUNC(sub_823717A0) { ctx.r3.u64 = 0; }
REX_FUNC(sub_82371880) { ctx.r3.u64 = 0; }
REX_FUNC(sub_82755180) {}
REX_FUNC(sub_827551C0) { Str(base, ctx.r3.u32, "#" + std::to_string(ctx.r5.u32)); }
REX_FUNC(rexshim_memcpy) { std::memmove(base + ctx.r3.u32, base + ctx.r4.u32, ctx.r5.u32); }
REX_FUNC(sub_823C8D50) { ctx.r3.u64 = ctx.r3.u32; }  // (an item's text id: its id)
REX_FUNC(sub_823DC188) {
  EXPECT(ctx.r4.u32 == 256, "a text of %u bytes", ctx.r4.u32);
  Str(base, ctx.r3.u32, "T" + std::to_string(ctx.r5.u32));
}
REX_FUNC(sub_823C98B0) {
  EXPECT(ctx.r4.u32 == hod::chars::CurrentId(base), "the item test is asked for character %u", ctx.r4.u32);
  ctx.r3.u64 = !g_w->unusable.count(ctx.r3.u32);
}
REX_FUNC(sub_823F9370) { ctx.r3.u64 = g_w->had.count(IdOfPacked(ctx.r3.u32)); }
REX_FUNC(sub_823CA6D8) {
  EXPECT(ctx.r3.u32 == 1 && ctx.r4.u32 == 6, "a level of character %u, type %u", ctx.r3.u32, ctx.r4.u32);
  ctx.r3.u64 = g_w->level.count(ctx.r5.u32) ? g_w->level[ctx.r5.u32] : 0;
}
REX_FUNC(sub_823FECF0) {
  char b[32];
  std::snprintf(b, sizeof b, "%.2f%%", ctx.r4.s32 * 0.01);
  Str(base, ctx.r3.u32, ctx.r4.s32 ? b : "");
}
// the record's chances for this player (the game's rule: loot.h DropChance)
REX_FUNC(sub_823FEB30) { ctx.r3.u64 = hl::DropChance(ctx.r3.u32 * 10, static_cast<i32>(g_w->luck), static_cast<u32>(g_w->thief)); }
REX_FUNC(sub_823FEC10) { ctx.r3.u64 = hl::DropChance(ctx.r3.u32 * 10, static_cast<i32>(g_w->luck), static_cast<u32>(g_w->soul)); }
REX_FUNC(sub_8245D9A0) {
  for (u32 i = 0; i < 0x140; i += 4) REX_STORE_U32(ctx.r4.u32 + i, 0);
  WF(base, ctx.r4.u32 + 44, g_w->luck);
  WF(base, ctx.r4.u32 + 180, g_w->soul);
  WF(base, ctx.r4.u32 + 196, g_w->thief);
}
REX_FUNC(sub_8246EC70) { ctx.r3.u64 = 2; }
REX_FUNC(sub_82476250) { ctx.r3.u64 = 0; }
REX_FUNC(sub_823D2520) { Log("load", ctx); }
REX_FUNC(sub_823DA0C8) { Log("picture", ctx); }
REX_FUNC(sub_823DA2D0) { Log("back", ctx); }
REX_FUNC(sub_823F9048) { Log("resist", ctx); }
REX_FUNC(sub_823DAE00) {
  Log("cell", ctx);
  if (ctx.r3.u32 == kOrbs) g_w->orbs[static_cast<int>(ctx.f2.f64) < 1376 ? 0 : 1].push_back(ctx.r4.u32);
}
}

namespace {

REX_FUNC(FakeMove) {}
REX_FUNC(FakeSet) {  // a widget's text
  EXPECT(ctx.r5.u32 == 1, "the text call's third argument is %u", ctx.r5.u32);
  g_w->text[(ctx.r3.u32 - 0x80 - kWidgets) / kWidget * 4] = Read(base, ctx.r4.u32);
}
PPCFunc* ResolveFn(u32 a) { return a == 0x82000010 ? FakeMove : a == 0x82000020 ? FakeSet : nullptr; }

struct Enemy {
  const char* name = "";
  u32 common = 0, rare = 0, soul = 0;  // type << 16 | index
  u32 common_chance = 0, rare_chance = 0, soul_chance = 0;
  bool defeated = true;
};

uint64_t g_time = 0;
uint64_t TestNow() { return g_time; }

struct Game {
  GuestMem m;
  World w;
  Game() {
    m.Map(0, 0x10000);  // (null pointers read zeros, as in the game)
    m.Map(0x82000000, 0x980000);
    m.Map(0x60000000, 0x20000);
    m.Map(kStack, kStackSize);
    uint8_t* base = m.base();
    for (u32 i = 0; i < 17; ++i) m.W32(hi::kTypeTable + 4 * i, kT[i]);
    Str(base, 0x821E8500, "???");
    Str(base, 0x821E8504, "???.??%");
    Str(base, 0x821E850C, "--------");
    WF(base, 0x821DF6F0, 640.0f);
    WF(base, 0x821E00E4, 1376.0f);
    m.W32(0x8291D954, 0x60008000);  // (the sheet of the page's background: none)
    m.W32(0x60008000, 0x60008100);
    m.W8(kGameData + 4033, 1);
    for (u32 k = 0; k < 30; ++k) {
      const u32 o = kWidgets + k * kWidget;
      m.W32(kPage + 4 * k, o);
      m.W32(o, kVt);
      m.W32(o + 16, o + 0x40);
      m.W32(o + 0x40, o + 0x80);
      m.W32(o + 0x80, kVt);
      m.W32(o + 0x84, o + 0xC0);
    }
    m.W32(kPage + 116, kWidgets + 29 * kWidget);
    m.W32(kVt, 0x82000010);
    m.W32(kVt + 8, 0x82000020);
    m.W32(kPage + 156, kOrbs);
    m.W32(kPage + 160, kStars);
    m.W32(kPage + 180, 0x01000000);  // (active)
    m.W32(kPage + 196, kList);
    m.W32(kPage + 200, 0x60009000);  // (sub_823F7548 reads the book's page through it)
    m.W32(0x60009000 + 8, 0x60009200);
    m.W32(0x60009000 + 64, 0x60009200);
    for (u32 k = 152; k <= 168; k += 4)
      if (!m.R32(kPage + k)) m.W32(kPage + k, 0x60009400);
    m.W32(kList + 16, kArr);
    m.W32(0x6000A000 + 156, kPage);  // (the update's task)
    g_w = &w;
  }
  void Put(u32 side, const Enemy& e) {
    const u32 ent = kEnt + side * 16, rec = kRec + side * 0x100;
    m.W32(kArr + 4 * side, ent);
    m.W32(ent, rec);
    m.W8(ent + 5, e.defeated ? 0 : 1);
    m.W32(rec + 28, e.common);
    m.W32(rec + 32, e.rare);
    m.W32(rec + 36, e.soul);
    m.W32(rec + 44, e.soul_chance << 16);
    m.W32(rec + 68, e.common_chance);
    m.W32(rec + 72, e.rare_chance << 16);
    Str(m.base(), rec + 0x50, e.name);
    if (side) m.W8(kPage + 192, 1);
  }
  void Mode(bool stars) { m.W8(kPage + 193, stars ? 1 : 0); }
  void Run(PPCFunc* fn, u32 arg, const char* what) {
    g_w = &w;
    PPCContext c = NewContext(kStack + kStackSize - 0x100);
    for (int i = 0; i < 18; ++i) (&c.r14)[i].u64 = 0x1000 + i, (&c.f14)[i].f64 = i + 0.5;
    c.r3.u64 = arg;
    fn(c, m.base());
    bool same = c.r1.u32 == kStack + kStackSize - 0x100 && g_gpr.empty() && g_fpr.empty();
    for (int i = 0; i < 18; ++i) same &= (&c.r14)[i].u64 == 0x1000u + i && (&c.f14)[i].f64 == i + 0.5;
    EXPECT(same, "%s: the kept registers changed", what);
  }
  void Open() { Run(sub_823F82A0, kPage, "open"); }
  void Update() { Run(sub_823F7548, 0x6000A000, "update"); }
  void Draw() {
    m.W8(kPage + 180, 1);  // (the update's stand-in book is closed: the page is drawn all the same)
    w.stars.clear(), w.orbs.clear(), w.log.clear();
    Run(sub_823F7C40, kPage, "draw");
  }
  std::string At(u32 widget) const { return w.text.count(widget) ? w.text.at(widget) : "(not set)"; }
};

// ---- the item table (as test_loot.cpp) ----
const hod::ids::Table& Ids() {
  static const std::shared_ptr<const hod::ids::Table> ids = [] {
    const auto stock = hod::ids::Build(hod::ids::Inputs{});
    std::string j = "{\"version\":1,\"items\":[";
    hod::ids::Uuid u;
    u32 n = 0;
    const auto add = [&](u32 id) {
      if (stock->UuidOf(hod::ids::Kind::Item, id, &u)) return;
      char b[96];
      std::snprintf(b, sizeof b, "%s{\"id\":%u,\"uuid\":\"%08x-1111-4111-8111-111111111111\"}", n++ ? "," : "", id, id);
      j += b;
    };
    for (u32 id = 1; id < 3000; ++id) add(id);
    add(kSoulExt), add(kFoodExt);
    j += "]}";
    hod::ids::Inputs in;
    in.packages.push_back(hod::ids::ReadPackage(77, "HoDGameMod_77", nullptr, &j));
    return hod::ids::Build(in);
  }();
  return *ids;
}
using Adds = std::vector<std::pair<u32, u32>>;
std::string DropJson(const char* record, const Adds& adds) {
  std::string j = std::string("{\"enemy\":\"0000abcd-1111-4111-8111-111111111111\",\"record\":\"") + record + "\",\"add\":[";
  for (size_t i = 0; i < adds.size(); ++i) {
    hod::ids::Uuid u;
    EXPECT(Ids().UuidOf(hod::ids::Kind::Item, adds[i].first, &u), "item %u has no UUID", adds[i].first);
    j += std::string(i ? "," : "") + "{\"uuid\":\"" + hod::ids::Format(u) + "\",\"chance\":" + std::to_string(adds[i].second) + "}";
  }
  return j + "]}";
}
void Publish(const std::vector<std::string>& drops, bool off = false) {
  std::string text = "{\"version\":1,\"drops\":[";
  for (size_t i = 0; i < drops.size(); ++i) text += (i ? "," : "") + drops[i];
  text += "]}";
  if (off) hi::Publish(hi::Build({hi::ReadItems(77, "HoDGameMod_77", &text)}, *hod::ids::Build(hod::ids::Inputs{})));
  else hi::Publish(hi::Build({hi::ReadItems(77, "HoDGameMod_77", &text)}, Ids()));
}
std::string T(u32 id) { return "T" + std::to_string(id); }
std::string P(u32 chance) {
  char b[32];
  std::snprintf(b, sizeof b, "%.2f%%", chance * 0.01);
  return b;
}

// ---- 1. the rows ----
void TestMake() {
  const auto soul = [](u32 id) { return hi::Decode(kT, id).type == 6; };
  const auto all = [](u32) { return true; };
  const cd::Player soma{0, 0, 0, true}, other{0, 0, 0, false};
  using R = cd::Row;
  EXPECT(cd::Make(true, true, true, {}, soma, soul, all).rows.empty(), "no list, no plan");
  // the empty rows are filled first, then two a step; the last step's second row may be empty
  auto p = cd::Make(true, false, true, {{60, 100}, {61, 200}, {62, 300}}, soma, soul, all);
  EXPECT((p.rows == std::vector<R>{{0, 1, 0}, {60, 0, 100}, {61, 0, 200}, {62, 0, 300}}) && !p.soul.id, "one own drop, three added");
  p = cd::Make(false, false, true, {{60, 100}}, soma, soul, all);
  EXPECT((p.rows == std::vector<R>{{60, 0, 100}, {}}) && p.Steps() == 1, "one added alone");
  p = cd::Make(true, true, true, {{60, 100}}, soma, soul, all);
  EXPECT((p.rows == std::vector<R>{{0, 1, 0}, {0, 2, 0}, {60, 0, 100}, {}}) && p.Steps() == 2, "both own drops, one added");
  p = cd::Make(false, true, false, {{60, 100}}, soma, soul, all);
  EXPECT((p.rows == std::vector<R>{{60, 0, 100}, {0, 2, 0}}), "the rare drop keeps its row");
  // souls: the first in the soul's row when the enemy has none; else, and every further one, by name
  p = cd::Make(true, true, false, {{1700, 50}, {1701, 70}}, soma, soul, all);
  EXPECT(p.soul.id == 1700 && p.rows.size() == 4 && p.rows[2].id == 1701, "an enemy without a soul");
  p = cd::Make(true, true, true, {{1700, 50}}, soma, soul, all);
  EXPECT(!p.soul.id && p.rows[2].id == 1700, "an enemy with a soul of its own");
  // the chances are the roll's: the shares of DropChance, items and souls apart for one who earns souls
  const std::vector<hl::Weighted> list = {{60, 300}, {61, 100}, {1700, 200}};
  for (const bool earns : {true, false})
    for (const int luck : {0, 37})
      for (const u32 rings : {0u, 1u, 3u}) {
        const cd::Player who{luck, rings, rings + 1, earns};
        p = cd::Make(false, false, false, list, who, soul, all);
        const u64 items = earns ? 400 : 600, whole = hl::DropChance(items, luck, rings);
        const u64 souls = earns ? 200 : 600, whole_s = hl::DropChance(souls, luck, earns ? rings + 1 : rings);
        EXPECT(p.rows[0].chance == whole * 300 / items && p.rows[1].chance == whole * 100 / items &&
                   p.soul.chance == whole_s * 200 / souls,
               "the shares (earns %d, luck %d, %u rings): %u %u %u", earns, luck, rings, p.rows[0].chance, p.rows[1].chance,
               p.soul.chance);
      }
  // one the character can't use takes no share from the others, and shows what one who can would get
  p = cd::Make(false, false, true, {{60, 300}, {61, 100}}, other, soul, [](u32 id) { return id != 61; });
  EXPECT(p.rows[0].chance == 300 && p.rows[1].chance == 100, "an unusable item: %u %u", p.rows[0].chance, p.rows[1].chance);
  // a tiny share is still a chance; a long list is not cut
  std::vector<hl::Weighted> many;
  for (u32 i = 0; i < 1000; ++i) many.push_back({2321 + i, i ? 10000u : 1u});
  p = cd::Make(true, true, true, many, soma, soul, all);
  EXPECT(p.rows.size() == 1002 && p.rows[2].chance == 1 && p.rows[1001].id == 3320, "a thousand drops: %zu rows", p.rows.size());
}

// The stars: the game's own function for the common drop, on every chance.
void TestStars() {
  Publish({});
  Game g;
  g.Put(0, {"plain", 13 << 16 | 5, 0, 0});
  g.Mode(true);
  g.w.had = {2326};
  for (u32 rate = 0; rate <= 1000; rate += rate < 320 ? 1 : 20) {
    g.m.W32(kRec + 68, rate);
    g.Draw();
    const auto it = g.w.stars.find({1062, 755});
    const u32 game = it == g.w.stars.end() ? 0 : it->second;
    EXPECT(cd::Stars(rate * 10) == game, "%u of 10,000: %u stars, the game's %u", rate * 10, cd::Stars(rate * 10), game);
  }
}

// ---- 2. the page ----
void TestStock() {
  const Enemy a{"plain", 13 << 16 | 5, 13 << 16 | 6, 6 << 16 | 9, 30, 5, 12}, b{"Other", 0, 3 << 16 | 2, 0, 0, 7, 0};
  std::vector<std::map<u32, std::string>> texts;
  std::vector<std::vector<std::tuple<std::string, u32, u32, u32, u32>>> logs;
  for (int i = 0; i < 4; ++i) {  // no table, a list for another enemy, a mod that is off, the game's own draw
    if (i == 1) Publish({DropJson("elsewhere", {{60, 100}})});
    else if (i == 2) Publish({DropJson("plain", {{60, 100}})}, true);
    else Publish({});
    Game g;
    g.w.had = {2326, 53};
    g.w.level[9] = 4;
    g.Put(0, a), g.Put(1, b);
    g.Mode(true);
    g_time = 1000;
    g.Open();
    g_time += 10 * cd::kStepMs;
    if (i == 3) g.Run(gen_sub_823F7548, 0x6000A000, "the game's update"), g.m.W8(kPage + 180, 1), g.w.log.clear(), g.Run(gen_sub_823F7C40, kPage, "the game's draw");
    else g.Update(), g.Draw();
    texts.push_back(g.w.text), logs.push_back(g.w.log);
  }
  for (int i = 0; i < 3; ++i) EXPECT(texts[i] == texts[3] && logs[i] == logs[3], "page %d differs from the game's", i);
  EXPECT(texts[0][40] == T(2326) && texts[0][44] == "???" && texts[0][96] == "--------", "the game's texts: %s %s %s",
         texts[0][40].c_str(), texts[0][44].c_str(), texts[0][96].c_str());
}

void TestPage() {
  Publish({DropJson("plain", {{60, 300}, {kFoodExt, 100}, {61, 200}, {1700, 80}}),
           DropJson("modenemy", {{kSoulExt, 150}, {1701, 50}})});
  Game g;
  g.Put(0, {"plain", 13 << 16 | 5, 13 << 16 | 6, 6 << 16 | 9, 30, 5, 12});
  g.Put(1, {"modenemy"});
  g.w.had = {2326, 60, kFoodExt};
  g.w.level[9] = 4;
  g.w.luck = 10;
  g.w.thief = 1;
  g.Mode(false);
  g_time = 5000;
  g.Open();
  const auto first = g.w.text;
  EXPECT(g.At(40) == T(2326) && g.At(48) == P(400) && g.At(44) == "???" && g.At(52) == "???.??%", "step 1: the record's drops");
  EXPECT(g.At(32) == P(hl::DropChance(120, 10, 0)), "the enemy's own soul: %s", g.At(32).c_str());
  // the mod enemy: its first soul in the soul's row, unknown; the second by name
  EXPECT(g.At(88) == "???.??%" && g.At(96) == "???" && g.At(104) == "???.??%", "a mod enemy's souls: %s %s", g.At(88).c_str(),
         g.At(96).c_str());
  EXPECT(g.At(100) == "--------" && g.At(108).empty(), "its empty row");
  // the steps: ids in order (60, 61, the soul, the extension id)
  const u32 whole = hl::DropChance(600, 10, 1);
  g_time += cd::kStepMs - 1;
  g.Update();
  EXPECT(g.w.text == first, "nothing changes before its time");
  g_time += 1;
  g.Update();
  EXPECT(g.At(40) == T(60) && g.At(48) == P(whole * 300 / 600), "step 2: %s %s", g.At(40).c_str(), g.At(48).c_str());
  EXPECT(g.At(44) == "???" && g.At(52) == "???.??%", "step 2: one not found yet");
  g_time += cd::kStepMs;
  g.Update();
  EXPECT(g.At(40) == "???" && g.At(44) == T(kFoodExt) && g.At(52) == P(whole * 100 / 600), "step 3: %s %s %s", g.At(40).c_str(),
         g.At(44).c_str(), g.At(52).c_str());
  EXPECT(g.At(96) == "???" && g.At(100) == "--------", "the other side stays");
  // a soul counts as had when the player has a level of it
  g.w.level[1700 - 1651] = 1;
  g_time += 2 * cd::kStepMs;
  g.Update();
  g_time += cd::kStepMs;
  g.Update();
  EXPECT(g.At(40) == T(1700) && g.At(48) == P(hl::DropChance(80, 10, 0)), "a soul by name: %s %s", g.At(40).c_str(), g.At(48).c_str());
  // and back at the record's own: every text as the game set it
  g_time += cd::kStepMs;
  g.Update();
  EXPECT(g.w.text == first, "back at the first step");
}

void TestDrawn() {
  Publish({DropJson("plain", {{60, 300}, {61, 100}}), DropJson("modenemy", {{kSoulExt, 150}})});
  Game g;
  const Enemy plain{"plain", 13 << 16 | 5, 13 << 16 | 6, 6 << 16 | 9, 30, 5, 12}, mod{"modenemy"};
  g.Put(0, plain), g.Put(1, mod);
  g.w.had = {2326, 2327, 60, 61};
  g.w.level[9] = 4;
  g.Mode(true);
  g_time = 9000;
  g.Open();
  const auto first = g.w.text;
  EXPECT(g.At(44) == T(2327) && g.At(52) == P(50), "the record's rare drop: %s %s", g.At(44).c_str(), g.At(52).c_str());
  g.Draw();
  using Stars = std::map<std::pair<u32, u32>, u32>;
  EXPECT((g.w.stars == Stars{{{1062, 664}, 4}, {{1062, 755}, 4}, {{1062, 794}, 5}}), "step 1: the game's stars");
  EXPECT(g.w.orbs[0].size() == 9 && std::count(g.w.orbs[0].begin(), g.w.orbs[0].end(), 38u) == 4, "the enemy's own orbs");
  EXPECT(g.w.orbs[1].size() == 9 && std::count(g.w.orbs[1].begin(), g.w.orbs[1].end(), 35u) == 9, "a mod's soul not found: %zu empty orbs",
         g.w.orbs[1].size());
  g_time += cd::kStepMs;
  g.w.level[202] = 2;  // (the soul's index: past the kind's 200)
  g.Update();
  g.Draw();
  EXPECT((g.w.stars == Stars{{{1062, 664}, 4}, {{1062, 755}, cd::Stars(300)}, {{1062, 794}, cd::Stars(100)}, {{1798, 664}, cd::Stars(150)}}),
         "step 2: the mods' stars in place of the record's (%zu rows)", g.w.stars.size());
  EXPECT(g.w.orbs[1].size() == 9 && std::count(g.w.orbs[1].begin(), g.w.orbs[1].end(), 38u) == 2, "a mod's soul at level 2");
  g_time += cd::kStepMs;
  g.Update();
  EXPECT(g.w.text == first, "both of the record's drops are back as the game set them");
  g_time += cd::kStepMs;
  g.Update();
  // numbers instead of stars, a page that isn't shown, an enemy never defeated: no stars
  g.Mode(false);
  g.Draw();
  EXPECT(g.w.stars.empty() && g.w.orbs[1].size() == 9, "numbers: no stars, the orbs stay");
  g.m.W8(kPage + 180, 0);
  g.w.stars.clear(), g.w.orbs.clear();
  g.Run(sub_823F7C40, kPage, "draw");
  EXPECT(g.w.stars.empty() && g.w.orbs.empty(), "a page not shown draws nothing");
  Enemy unknown = plain;
  unknown.defeated = false;
  g.Put(0, unknown);
  g.Mode(true);
  g.Open();
  const auto before = g.w.text;
  g_time += cd::kStepMs;
  g.Update();
  g.Draw();
  EXPECT(g.At(40) == "???" && g.At(44) == "???" && g.w.stars.count({1062, 755}) == 0 && g.w.orbs[0].empty() && g.w.text == before,
         "an enemy never defeated tells nothing");
  // the page closed, a new one made at its address for enemies without a list: the game's again
  g.Put(0, {"other", 13 << 16 | 5, 0, 0, 30}), g.Put(1, {"other2"});
  g.Open();
  g_time += cd::kStepMs;
  g.Update();
  g.Draw();
  EXPECT(g.At(40) == T(2326) && g.At(44) == "--------" && (g.w.stars == Stars{{{1062, 755}, 4}}), "the older page is forgotten");
}

}  // namespace

int main() {
  gen_harness::g_resolve = ResolveFn;
  cd::SetClock(TestNow);
  static const hod::bestiary::Resolver none{[](u32, hod::ids::Uuid*) { return false; }, [](const hod::ids::Uuid&, u32*) { return false; },
                                            [](u32) { return false; }};
  hod::bestiary::SetResolver(&none);  // (the kills are not this test's)
  TestMake();
  TestStars();
  TestStock();
  TestPage();
  TestDrawn();
  std::printf("compendium drops: %d failed\n", g_fail);
  return g_fail ? 1 : 0;
}
