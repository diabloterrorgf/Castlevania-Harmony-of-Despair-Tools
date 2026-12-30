// openhod: the mods' copies of the game's skills (src/hod/items/shotcopies.h, shots_game.cpp, items_shots.h), offline:
// items.json's "shot_of"; the factory and the preloads run as the original; the row lookups and the mastery of a hit get
// the copy's index, for the shot and for everything it makes later, and never for another shot; vtable +0xF0's function.
#include "gen_harness.h"

#include <bit>
#include <functional>
#include <string>
#include <thread>
#include <vector>

#include "../ids/uuid.h"
#include "../items/items.h"
#include "../items/shotcopies.h"

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace sh = hod::items::shots;

static constexpr u32 kHeap = 0x60000000, kStackAt = 0x70000000;

// ---- the game behind shots_game.cpp ----
static u32 g_type = 0, g_index = 0, g_own = 0;  // what the game's function got; which own function ran
static std::function<void()> g_inside;                        // what the factory's shot does while it is built
#define GAME_PAIR(name)                                         \
  extern "C" REX_FUNC(__imp__##name) {                          \
    g_type = ctx.r3.u32, g_index = ctx.r4.u32;                  \
  }                                                             \
  extern "C" REX_FUNC(name)
GAME_PAIR(sub_8248A690);
GAME_PAIR(sub_82533088);
GAME_PAIR(sub_82533878);
extern "C" REX_FUNC(__imp__sub_82533C60) {
  g_type = ctx.r3.u32, g_index = ctx.r4.u32;
  ctx.f1.f64 = g_index + 0.5;
}
extern "C" REX_FUNC(sub_82533C60);
extern "C" REX_FUNC(__imp__sub_824D8640) {  // dark magic 2's set-up: the original's factor, whatever runs
  if (base) REX_STORE_U32(ctx.r3.u32 + 276, std::bit_cast<u32>(2.5f));
  ctx.r3.u64 = 0xDEAD;
}
extern "C" REX_FUNC(sub_824D8640);
extern "C" REX_FUNC(__imp__sub_82487EF8) {
  g_type = ctx.r3.u32, g_index = ctx.r4.u32;
  const u32 type = g_type, index = g_index;
  if (auto f = std::move(g_inside)) g_inside = nullptr, f();
  g_type = type, g_index = index;  // (what it made inside called the game too)
}
extern "C" REX_FUNC(openhod_port_sub_82487EF8);
extern "C" REX_FUNC(__imp__sub_8248B3F0) { g_index = ctx.r3.u32; }
extern "C" REX_FUNC(__imp__sub_8248D998) { g_own = 1; }
extern "C" REX_FUNC(openhod_port_sub_8248D998);
namespace hod::scriptenemy::modshots {
void Preload(PPCContext&, uint8_t*, uint32_t place) { g_own = place; }
}  // namespace hod::scriptenemy::modshots
extern "C" REX_FUNC(sub_8248B3F0);
static u32 g_mastery = 0;  // the index a hit's mastery is earned for: the original's, written out
#define GAME_HIT(name) \
  extern "C" REX_FUNC(__imp__##name) { g_mastery = sh::AwardOf(3, 1).index; } \
  extern "C" REX_FUNC(name);
GAME_HIT(sub_8249A050)
GAME_HIT(sub_82490CF0)
GAME_HIT(sub_824D5D30)
GAME_HIT(sub_824DE2B8)
GAME_HIT(sub_82500640)
GAME_HIT(sub_8250DE78)
extern "C" REX_FUNC(sub_82535150) { g_own = 1; }
extern "C" REX_FUNC(sub_82535200) { g_own = 2; }
extern "C" REX_FUNC(sub_82535308) { g_own = 3; }
extern "C" REX_FUNC(sub_82534F40);

namespace {

#define CHECK(c) EXPECT(c, "%s", #c)

u32 Pair(PPCFunc* f, u32 type, u32 index) {
  PPCContext c = NewContext(kStackAt);
  c.r3.u64 = type, c.r4.u64 = index;
  g_type = g_index = 0xDEAD;
  f(c, nullptr);
  CHECK(g_type == type);
  return g_index;
}
// The three row lookups agree on one index.
u32 Row(u32 type, u32 index) {
  const u32 a = Pair(sub_82533088, type, index), b = Pair(sub_82533878, type, index), c = Pair(sub_82533C60, type, index);
  CHECK(a == b && b == c);
  return a;
}

void TestParse() {
  const auto uuid = [](u32 id) { return "\"" + hod::ids::Format(hod::ids::OfficialUuid(hod::ids::Kind::Item, id)) + "\""; };
  const auto item = [](u32 id, const std::string& kind, const std::string& of, const std::string& more = "") {
    return "{\"id\": " + std::to_string(id) + ", \"kind\": \"" + kind + "\", \"shot_of\": " + of + more + "}";
  };
  const auto ext = [](u32 type, u32 n) { return 0x10000 + (type << 20) + n; };  // an id past a kind's stock range
  const auto parse = [](const std::string& items, std::vector<sh::Copy>* out, std::vector<std::string>* log) {
    return sh::ParseCopies("{\"version\": 1, \"items\": [" + items + "]}", out, log);
  };
  std::vector<sh::Copy> c;
  std::vector<std::string> log;
  // one of each kind: subweapon 551.. (stock table), soul, dark magic, spell, glyph, spirit, beast, weapon
  const u32 base[] = {0, 1, 41, 51, 551, 1551, 1651, 1851, 1861, 2061, 2161, 2211, 2221};
  CHECK(parse(item(base[5] + 60, "subweapon", uuid(base[5] + 2)) + "," + item(base[6] + 150, "soul", uuid(base[6] + 5)) + "," +
                  item(base[8] + 90, "spell", uuid(base[8] + 17)) + "," + item(base[9] + 70, "glyph", uuid(base[9] + 1)) + "," +
                  item(base[10] + 40, "spirit", uuid(base[10] + 1)) + "," + item(base[11] + 8, "beast", uuid(base[11] + 2)) + "," +
                  item(base[3] + 151, "weapon", uuid(184)) + "," + item(ext(9, 3), "glyph", uuid(base[9])),
              &c, &log));
  for (const auto& l : log) std::printf("  %s\n", l.c_str());
  CHECK(log.empty() && c.size() == 8);
  const auto is = [&](size_t i, u32 t, u32 index, u32 of) {
    return i < c.size() && c[i].type == t && c[i].index == index && c[i].original == of;
  };
  CHECK(is(0, 1, 60, 2) && is(1, 0, 150, 5) && is(2, 8, 90, 17) && is(3, 3, 70, 1) && is(4, 6, 40, 1) && is(5, 7, 8, 2));
  CHECK(is(6, 10, 151, 133));
  CHECK(c.size() == 8 && c[7].type == 3 && c[7].original == 0 && c[7].index >= 100);
  // left out, each with a line: another kind's item, a number, a name, a plain weapon, armor, martial, no id, twice
  log.clear();
  CHECK(parse(item(base[9] + 70, "glyph", uuid(base[8] + 1)) + "," + item(base[9] + 71, "glyph", "5") + "," +
                  item(base[9] + 72, "glyph", "\"Globus\"") + "," + item(base[3] + 151, "weapon", uuid(66)) + "," +
                  item(base[4] + 900, "armor", uuid(base[4])) + "," + item(base[12] + 50, "martial", uuid(base[12])) + "," +
                  "{\"kind\": \"glyph\", \"shot_of\": " + uuid(base[9]) + "}," + item(base[9] + 73, "glyph", uuid(base[9])) + "," +
                  item(base[9] + 73, "glyph", uuid(base[9] + 1)),
              &c, &log));
  CHECK(c.size() == 1 && log.size() == 8);
  // a shot of its own wins, and the item itself is no copy: no line
  log.clear();
  CHECK(parse(item(base[9] + 70, "glyph", uuid(base[9]), ", \"shot\": {\"file\": \"dllshotx.dll\"}") + "," +
                  item(base[9], "glyph", uuid(base[9])) + ", 7, {\"id\": 5}", &c, &log));
  CHECK(c.empty() && log.empty());
  CHECK(!sh::ParseCopies("no json", &c, &log) && !sh::ParseCopies("{\"version\": 2, \"items\": []}", &c, &log));
}

void TestNoCopies() {
  sh::ResetForTest();
  CHECK(!sh::AnyCopies() && Pair(openhod_port_sub_82487EF8, 3, 100) == 100 && Pair(sub_8248A690, 3, 100) == 100);
  g_inside = [] { sh::OnAlloc(7); };
  Pair(openhod_port_sub_82487EF8, 3, 1);
  CHECK(sh::OwnedObjects() == 0 && Row(3, 1) == 1);
  // a mod's shot without a library: its own pictures are loaded ahead, no library is
  sh::SetOwn({{"dllshota.dll", 0}, {"dllshotb.dll", 3}});
  sh::Set({{3, 200, "dllshotb.dll"}});
  PPCContext c = NewContext(kStackAt);
  c.r3.u64 = 3, c.r4.u64 = 200;
  openhod_port_sub_8248D998(c, nullptr);
  CHECK(g_own == sh::kOwnPlace + 1);
  sh::ResetForTest();
}

void TestBuild() {
  sh::ResetForTest();
  std::vector<sh::Copy> many = {{3, 100, 1}, {3, 101, 1}, {8, 100, 17}, {10, 151, 133}, {0, 70000, 26}};
  for (u32 i = 0; i < 5000; ++i) many.push_back({6, 1000 + i, i % 3});  // any number of them
  sh::SetCopies(many);
  // the preloads and the factory run as the original
  CHECK(Pair(sub_8248A690, 3, 100) == 1 && Pair(sub_8248A690, 8, 100) == 17 && Pair(sub_8248A690, 1, 100) == 100);
  CHECK(Pair(openhod_port_sub_82487EF8, 3, 101) == 1 && Pair(openhod_port_sub_82487EF8, 0, 70000) == 26);
  CHECK(Pair(openhod_port_sub_82487EF8, 6, 5999) == 4999 % 3 && Pair(openhod_port_sub_82487EF8, 3, 2) == 2);
  PPCContext c = NewContext(kStackAt);
  c.r3.u64 = 151;
  sub_8248B3F0(c, nullptr);
  CHECK(g_index == 133);
  // while the copy's shot is built, the original's row is the copy's, every time it is asked; other rows stay
  bool ran = false;
  g_inside = [&] {
    ran = true;
    CHECK(Row(3, 1) == 101 && Row(3, 1) == 101 && Row(3, 2) == 2 && Row(8, 1) == 1 && Row(3, 101) == 101);
    // another copy's shot made inside, and the original's own: each its own row, then back
    g_inside = [] { CHECK(Row(8, 17) == 100 && Row(3, 1) == 1); };
    Pair(openhod_port_sub_82487EF8, 8, 100);
    CHECK(Row(3, 1) == 101 && Row(8, 17) == 17);
  };
  Pair(openhod_port_sub_82487EF8, 3, 101);
  CHECK(ran && Row(3, 1) == 1);
}

// What a copy's shot makes belongs to the copy, for as long as it lives.
void TestObjects() {
  sh::ResetForTest();
  sh::SetCopies({{3, 100, 1}, {3, 101, 1}});
  g_inside = [] { sh::OnAlloc(0x10001); };
  Pair(openhod_port_sub_82487EF8, 3, 100);
  g_inside = [] { sh::OnAlloc(0x10002); };
  Pair(openhod_port_sub_82487EF8, 3, 1);  // the original's own shot
  CHECK(sh::OwnedObjects() == 1 && Row(3, 1) == 1);
  sh::EnterStep(0x10001);
  CHECK(Row(3, 1) == 100);
  sh::OnAlloc(0x10003);  // it makes another shot
  // a hit inside its step: the other object's copy, then its own again
  sh::EnterHit(0x10002);
  CHECK(Row(3, 1) == 1);
  sh::EnterHit(0x10003);
  CHECK(Row(3, 1) == 100);
  sh::LeaveHit();
  CHECK(Row(3, 1) == 1);
  sh::LeaveHit();
  CHECK(Row(3, 1) == 100);
  // another thread runs another object meanwhile
  std::thread([] {
    sh::EnterStep(0x10002);
    CHECK(sh::RowOf(3, 1).index == 1);
    sh::LeaveStep();
  }).join();
  sh::LeaveStep();
  sh::LeaveStep();  // (the loops' join: a skipped object leaves without having entered)
  CHECK(Row(3, 1) == 1 && sh::OwnedObjects() == 2);
  sh::EnterStep(0x10003);
  CHECK(Row(3, 1) == 100);
  sh::LeaveStep();
  sh::OnFree(0x10001);
  sh::EnterStep(0x10001);
  CHECK(Row(3, 1) == 1);
  sh::LeaveStep();
  sh::OnAlloc(0x10003);  // a handle given out again outside any copy's shot
  CHECK(sh::OwnedObjects() == 0);
  sh::LeaveHit();  // (one too many does nothing)
}

void TestHitsAndOwn() {
  GuestMem m;
  m.Map(kHeap, 0x1000);
  sh::ResetForTest();
  sh::SetCopies({{3, 100, 1}, {3, 102, 0}, {8, 100, 18}, {2, 100, 2}, {0, 100, 32}, {0, 101, 18}});
  g_inside = [] { sh::OnAlloc(0x20001); };
  Pair(openhod_port_sub_82487EF8, 3, 100);
  for (PPCFunc* f : {sub_8249A050, sub_82490CF0, sub_824D5D30, sub_824DE2B8, sub_82500640, sub_8250DE78}) {
    for (u32 handle : {0x20001u, 0x20002u}) {
      m.W32(kHeap + 4, handle);
      PPCContext c = NewContext(kStackAt);
      c.r3.u64 = kHeap;
      f(c, m.base());
      CHECK(g_mastery == (handle == 0x20001 ? 100u : 1u));
    }
  }
  CHECK(sh::RowOf(3, 1).index == 1);
  const auto own = [&](u32 type, u32 index) {
    m.W32(kHeap + 360, type), m.W32(kHeap + 356, index);
    PPCContext c = NewContext(kStackAt);
    c.r3.u64 = kHeap;
    g_own = 0;
    sub_82534F40(c, m.base());
    return g_own;
  };
  CHECK(own(8, 18) == 1 && own(2, 2) == 1 && own(3, 0) == 3 && own(0, 32) == 2);          // the game's
  CHECK(own(8, 100) == 1 && own(2, 100) == 1 && own(3, 102) == 3 && own(0, 100) == 2);    // their copies
  CHECK(own(0, 18) == 0 && own(0, 101) == 0 && own(8, 32) == 0 && own(3, 100) == 0 && own(1, 2) == 0);
}

// An item bound to a shot module (items.json "shot"): a hit of its shot earns the item's mastery, by the pair the registry has
// the module under; every other row stays the module's own.
void TestBound() {
  constexpr u32 kReg = kHeap + 0x100, kEntries = kHeap + 0x200;
  GuestMem m;
  m.Map(kHeap, 0x1000);
  m.Map(sh::kRegistryPtr & ~0xFFFu, 0x1000);
  const auto entry = [&](u32 n, u32 type, u32 id, const std::string& path) {
    const u32 e = kEntries + n * sh::kEntryBytes;
    m.W32(e, type), m.W32(e + 4, id);
    m.base()[e + sh::kPathOffset] = static_cast<u8>(path.size());
    for (size_t i = 0; i < path.size(); ++i) m.base()[e + sh::kPathOffset + 1 + i] = static_cast<u8>(path[i]);
  };
  entry(0, 3, 9, "game:\\dllshotother.dll");
  entry(1, 3, 1, "game:\\dllshotone.dll");
  entry(2, 3, sh::kNoId, "game:\\dllshotnew.dll");
  m.W32(sh::kRegistryPtr, kReg), m.W32(kReg + 68, kEntries), m.W32(kReg + 72, kEntries + 3 * sh::kEntryBytes);
  sh::ResetForTest();
  sh::Set({{3, 100, "dllshotone.dll"}, {3, 101, "dllshotone.dll"}, {3, 102, "dllshotnew.dll"}, {3, 103, "dllshotgone.dll"}});
  sh::SetCopies({{3, 110, 1}});
  CHECK(sh::AnyBindings());
  const auto fire = [&](u32 index, std::function<void()> inside) {
    bool ran = false;
    g_inside = [&] { ran = true, inside(); };
    PPCContext c = NewContext(kStackAt);
    c.r3.u64 = 3, c.r4.u64 = index;
    openhod_port_sub_82487EF8(c, m.base());
    CHECK(ran && g_type == 3 && g_index == (index == 110 ? 1 : index));  // (the factory still gets the item's own index)
  };
  const auto hit = [&](u32 handle) {
    m.W32(kHeap + 4, handle);
    PPCContext c = NewContext(kStackAt);
    c.r3.u64 = kHeap;
    sub_82490CF0(c, m.base());
    return g_mastery;
  };
  fire(100, [] {
    CHECK(sh::AwardOf(3, 1).index == 100 && sh::AwardOf(3, 9).index == 9 && Row(3, 1) == 1);
    sh::OnAlloc(0x40001);
  });
  fire(101, [] { sh::OnAlloc(0x40002); });
  fire(1, [] { sh::OnAlloc(0x40003); });  // the game's own skill
  fire(110, [] { CHECK(Row(3, 1) == 110); sh::OnAlloc(0x40004); });  // a copy beside them
  fire(103, [] { CHECK(sh::AwardOf(3, 1).index == 1); sh::OnAlloc(0x40005); });  // a module that isn't there
  fire(102, [] { CHECK(sh::AwardOf(3, sh::kNoId).index == 102); });  // one with no number of its own
  CHECK(hit(0x40001) == 100 && hit(0x40002) == 101 && hit(0x40003) == 1 && hit(0x40004) == 110 && hit(0x40005) == 1);
  CHECK(sh::AwardOf(3, 1).index == 1);
  // what it makes later is the item's too, and its row lookups stay the module's
  sh::EnterStep(0x40001);
  sh::OnAlloc(0x40006);
  CHECK(Row(3, 1) == 1);
  sh::LeaveStep();
  CHECK(hit(0x40006) == 100);
}

// A cast that makes another skill's shot (castas.h): the factory, asked for the copy, makes that one, with the copy's row.
void TestInstead() {
  GuestMem m;
  m.Map(kHeap, 0x1000);
  sh::ResetForTest();
  sh::SetCopies({{2, 100, 2}});
  bool ran = false;
  {
    const sh::Instead instead({0, 3});
    g_inside = [&] {
      ran = g_type == 0 && g_index == 3;
      CHECK((sh::RowOf(0, 3) == sh::Pair{2, 100}) && (sh::RowOf(2, 2) == sh::Pair{2, 2}) && (sh::RowOf(0, 4) == sh::Pair{0, 4}));
      PPCContext c = NewContext(kStackAt);
      c.r3.u64 = 0, c.r4.u64 = 3;
      sub_82533088(c, nullptr);
      CHECK(g_type == 2 && g_index == 100);
      sh::OnAlloc(0x30001);
      g_type = 0, g_index = 3;
    };
    PPCContext c = NewContext(kStackAt);
    c.r3.u64 = 2, c.r4.u64 = 100;
    openhod_port_sub_82487EF8(c, nullptr);
    CHECK(Pair(openhod_port_sub_82487EF8, 2, 1) == 1);
  }
  CHECK(ran && Pair(openhod_port_sub_82487EF8, 2, 100) == 2);
  // later, in the shot's own steps; and its class isn't Hellfire's (vtable +0xF0)
  sh::EnterStep(0x30001);
  CHECK((sh::RowOf(0, 3) == sh::Pair{2, 100}));
  sh::LeaveStep();
  for (const u32 handle : {0x30001u, 0x30002u}) {
    m.W32(kHeap + 4, handle), m.W32(kHeap + 360, 2), m.W32(kHeap + 356, 100);
    PPCContext c = NewContext(kStackAt);
    c.r3.u64 = kHeap;
    g_own = 0;
    sub_82534F40(c, m.base());
    CHECK(g_own == (handle == 0x30001 ? 0u : 1u));
  }
}

// Dark magic 2's set-up reads its row's third factor itself: a copy's shot gets the copy's.
void TestDarkMagicFactor() {
  GuestMem m;
  m.Map(kHeap, 0x1000);
  sh::ResetForTest();
  sh::SetCopies({{2, 100, 2}, {2, 101, 1}});
  const auto factor = [&](u32 index) {
    g_inside = [&] {
      PPCContext c = NewContext(kStackAt);
      c.r3.u64 = kHeap;
      sub_824D8640(c, m.base());
    };
    Pair(openhod_port_sub_82487EF8, 2, index);
    return std::bit_cast<float>(m.R32(kHeap + 276));
  };
  CHECK(factor(2) == 2.5f && factor(100) == 100.5f && factor(101) == 2.5f && factor(2) == 2.5f);
}

}  // namespace

int main() {
  std::setvbuf(stdout, nullptr, _IONBF, 0);
  TestParse();
  TestNoCopies();
  TestBuild();
  TestObjects();
  TestHitsAndOwn();
  TestDarkMagicFactor();
  TestInstead();
  TestBound();
  sh::ResetForTest();
  std::printf(g_fail ? "test_shotcopies: %d FAILED\n" : "test_shotcopies: ok\n", g_fail);
  return g_fail ? 1 : 0;
}
