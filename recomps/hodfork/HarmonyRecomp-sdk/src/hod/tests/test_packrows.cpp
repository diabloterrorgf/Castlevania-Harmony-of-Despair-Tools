// openhod: the packages' dark magic, spirits and beasts (src/hod/items/packrows.h, packrows_game.cpp) on the game's own
// table code (gen/pack_rows.inc): the loader's port loads, checks and drops their tables; Row, Count and Package answer as
// the game's lookups for the other kinds (sub_8246D8E8, sub_8246D6A8, sub_8246D740) do on the same managers; an index of the
// base table answers as the game's own getters.
#include "gen_harness.h"

#include <cstring>
#include <map>
#include <set>
#include <string>
#include <vector>

#include "../items/items.h"
#include "../items/packrows.h"
// what the copies call
#define CALLED(name) extern "C" REX_FUNC(name);
CALLED(__restgprlr_24) CALLED(__restgprlr_25) CALLED(__restgprlr_27) CALLED(__restgprlr_28) CALLED(__restgprlr_29)
CALLED(__savegprlr_24) CALLED(__savegprlr_25) CALLED(__savegprlr_27) CALLED(__savegprlr_28) CALLED(__savegprlr_29)
CALLED(sub_82249098) CALLED(sub_822490E8) CALLED(sub_822492F8) CALLED(sub_822495B8) CALLED(sub_8225B198)
CALLED(sub_82371AF8) CALLED(sub_8246CFB8) CALLED(sub_8246D9C8) CALLED(sub_8259C750) CALLED(sub_8259C830)
CALLED(sub_825FC4B0) CALLED(sub_825FC588) CALLED(sub_827552F0) CALLED(sub_82755E50)
#include "gen/pack_rows.inc"

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace pr = hod::items::packrows;

// the ports, and the game's functions behind them
extern "C" REX_FUNC(sub_8246E3B0);
extern "C" REX_FUNC(sub_8246EDE0);
extern "C" REX_FUNC(sub_8246E328);
extern "C" REX_FUNC(sub_823C85A0);
extern "C" REX_FUNC(sub_823C8AD0);
extern "C" REX_FUNC(sub_823C7FC8);
#define TO_GEN(name) \
  extern "C" REX_FUNC(name) { gen_##name(ctx, base); }
TO_GEN(sub_8246D160)
TO_GEN(sub_8246D3D0)
TO_GEN(sub_8246D530)
extern "C" REX_FUNC(__imp__sub_823C85A0) { gen_sub_823C85A0(ctx, base); }

namespace {

#define CHECK(c) EXPECT(c, "%s", #c)

constexpr u32 kImage = 0x821C0000, kGlobals = 0x8291C000, kHeap = 0x60000000, kHeapSize = 0x400000, kStack = 0x70000000;
constexpr u32 kPath = kHeap + 0x100;  // a package's path text
u32 g_heap = 0;                       // the next free byte
std::map<std::string, std::vector<u8>> g_files;
std::vector<std::string> g_opened;
std::set<u32> g_open;  // the file objects with data, freed ones taken out

u32 Alloc(u32 size) {
  const u32 at = g_heap;
  g_heap += (size + 15) & ~15u;
  EXPECT(g_heap < kHeap + kHeapSize, "the test's heap is full");
  return at;
}
u32 R32(u8* base, u32 a) { return REX_LOAD_U32(a); }
void W32(u8* base, u32 a, u32 v) { REX_STORE_U32(a, v); }
std::string CStr(u8* base, u32 a) { return reinterpret_cast<const char*>(base + a); }

// the game's std::string: +4 the text or its pointer, +20 length, +24 capacity (15: in place)
std::string Get(u8* base, u32 s) {
  const u32 at = R32(base, s + 24) >= 16 ? R32(base, s + 4) : s + 4;
  return std::string(reinterpret_cast<const char*>(base + at), R32(base, s + 20));
}
void Put(u8* base, u32 s, const std::string& t) {
  const bool in_place = t.size() < 16;
  const u32 at = in_place ? s + 4 : Alloc(static_cast<u32>(t.size()) + 1);
  if (!in_place) W32(base, s + 4, at);
  std::memcpy(base + at, t.c_str(), t.size() + 1);
  W32(base, s + 20, static_cast<u32>(t.size()));
  W32(base, s + 24, in_place ? 15 : static_cast<u32>(t.size()) | 16);
}

}  // namespace

extern "C" REX_FUNC(sub_82249098) { Put(base, ctx.r3.u32, CStr(base, ctx.r4.u32)); }
extern "C" REX_FUNC(sub_822492F8) {
  Put(base, ctx.r3.u32, Get(base, ctx.r3.u32) + CStr(base, ctx.r4.u32).substr(0, ctx.r5.u32));
}
extern "C" REX_FUNC(sub_822495B8) { Put(base, ctx.r3.u32, Get(base, ctx.r3.u32) + Get(base, ctx.r4.u32)); }
extern "C" REX_FUNC(sub_8225B198) { Put(base, ctx.r3.u32, Get(base, ctx.r4.u32)); }
extern "C" REX_FUNC(sub_822490E8) { Put(base, ctx.r3.u32, Get(base, ctx.r4.u32)); }
extern "C" REX_FUNC(sub_82371AF8) { Put(base, ctx.r3.u32, ""); }
extern "C" REX_FUNC(sub_827552F0) {
  std::snprintf(reinterpret_cast<char*>(base + ctx.r3.u32), ctx.r4.u32, CStr(base, ctx.r6.u32).c_str(), ctx.r7.s32);
}
extern "C" REX_FUNC(sub_82755E50) {
  ctx.r3.s64 = std::strncmp(reinterpret_cast<char*>(base + ctx.r3.u32), reinterpret_cast<char*>(base + ctx.r4.u32), ctx.r5.u32);
}
extern "C" REX_FUNC(sub_825FC4B0) { ctx.r3.u64 = Alloc(ctx.r4.u32); }
extern "C" REX_FUNC(sub_825FC588) {}
extern "C" REX_FUNC(sub_8259C750) {  // opens a file object's file
  const std::string path = CStr(base, ctx.r4.u32);
  g_opened.push_back(path);
  const auto it = g_files.find(path);
  if (it == g_files.end()) return;
  const u32 at = Alloc(static_cast<u32>(it->second.size()));
  std::memcpy(base + at, it->second.data(), it->second.size());
  W32(base, ctx.r3.u32 + 16, at);
  g_open.insert(ctx.r3.u32);
}
extern "C" REX_FUNC(sub_8259C830) { EXPECT(g_open.erase(ctx.r3.u32) == 1, "a file freed twice"); }
extern "C" REX_FUNC(sub_8246CFB8) {}  // (a newer base table, which no package has)
// The vector's insert at its end, growing: a new block of twice the size.
extern "C" REX_FUNC(sub_8246D9C8) {
  const u32 v = ctx.r3.u32, from = ctx.r5.u32;
  const u32 begin = R32(base, v + 4), end = R32(base, v + 8), n = begin ? (end - begin) / 60 : 0;
  EXPECT(!begin || ctx.r4.u32 == end, "an insert in the middle");
  const u32 cap = n ? 2 * n : 1, to = Alloc(cap * 60);
  std::memcpy(base + to, base + begin, n * 60);
  W32(base, v + 4, to), W32(base, v + 8, to + (n + 1) * 60), W32(base, v + 12, to + cap * 60);
  ctx.r3.u64 = to + n * 60, ctx.r4.u64 = from;
  gen_sub_8246D4A8(ctx, base);
}
// (the register saves: the copies' callee-saved registers, kept by the fakes below)
static std::vector<PPCContext> g_saved;
#define SAVE(n)                                                  \
  extern "C" REX_FUNC(__savegprlr_##n) { g_saved.push_back(ctx); } \
  extern "C" REX_FUNC(__restgprlr_##n) {                         \
    const PPCContext& s = g_saved.back();                        \
    ctx.r24 = s.r24, ctx.r25 = s.r25, ctx.r26 = s.r26, ctx.r27 = s.r27, ctx.r28 = s.r28; \
    ctx.r29 = s.r29, ctx.r30 = s.r30, ctx.r31 = s.r31;           \
    g_saved.pop_back();                                          \
  }
SAVE(24)
SAVE(25)
SAVE(27)
SAVE(28)
SAVE(29)

// ---- a list by kind out of items_walks.cpp (walks_extract.py): "is any item listable", asked of every id of the kinds
namespace hod::items::walks {
static inline void Table(uint8_t* base, uint32_t t[17]) {
  for (uint32_t k = 0; k < 17; ++k) t[k] = REX_LOAD_U32(hod::items::kTypeTable + 4 * k);
}
static inline uint64_t BuildId(uint8_t* base, uint64_t word, uint64_t index) {
  uint32_t t[17];
  Table(base, t);
  return hod::items::BuildId(t, word, index);
}
static inline uint64_t LitNext(uint8_t* base, uint64_t id) {
  uint32_t t[17];
  Table(base, t);
  return hod::items::NextInKind(t, id);
}
}  // namespace hod::items::walks
static std::set<u32> g_listed;
extern "C" REX_FUNC(sub_82223348) { ctx.r3.u64 = kStack; }  // (the game's data: one byte of it is read, 0)
extern "C" REX_FUNC(sub_8246D6A8) { gen_sub_8246D6A8(ctx, base); }
extern "C" REX_FUNC(sub_823C8C40) { g_listed.insert(ctx.r3.u32), ctx.r3.u64 = 0; }
extern "C" REX_FUNC(sub_823CA840) { ctx.r3.u64 = 0; }  // not for sale: the list goes on to the next id
extern "C" REX_FUNC(sub_823C8D50) {}
extern "C" REX_FUNC(sub_823DC188) {}
#define REX_HOOK_RAW(name) extern "C" REX_FUNC(name)
#include "packrows_ports.inc"

// the loader's own frame: its packages, one after the other (the spirits' list emptied before, as sub_8246EE38 does)
static std::vector<u32> g_packages;
extern "C" REX_FUNC(__imp__sub_823C8AD0) {
  ctx.r3.u64 = R32(base, pr::kSpirit) + 12;
  sub_8246D3D0(ctx, base);
  for (const u32 n : g_packages) {
    std::snprintf(reinterpret_cast<char*>(base + kPath), 16, "dlc%02u", n);
    ctx.r3.u64 = kPath, ctx.r4.u64 = n;
    sub_823C85A0(ctx, base);
  }
}
static u32 g_ended = 0;
extern "C" REX_FUNC(__imp__sub_823C7FC8) { ++g_ended; }

namespace {

struct Kind {
  const char* set;
  const char* magic;
  u32 manager, base_rows;
  PPCFunc *port, *gen;
};
const Kind kKinds[] = {{"darkmagicset", "DKMG", pr::kDarkMagic, 5, sub_8246E3B0, gen_sub_8246E3B0},
                       {"spiritset", "SPRT", pr::kSpirit, 3, sub_8246EDE0, gen_sub_8246EDE0},
                       {"beast4set", "BST4", pr::kBeast, 5, sub_8246E328, gen_sub_8246E328}};

std::vector<u8> Table(const char* magic, u32 first, u32 rows, u32 version = 1) {
  std::vector<u8> t(20 + rows * 62);
  std::memcpy(t.data(), magic, 4);
  const u32 head[] = {version, rows, first};
  for (int i = 0; i < 3; ++i)
    for (int b = 0; b < 4; ++b) t[4 + 4 * i + b] = u8(head[i] >> (24 - 8 * b));
  return t;
}
std::string File(u32 package, const char* set) {
  char buf[96];
  std::snprintf(buf, sizeof buf, "dlc%02u:\\data\\item\\%s_dlc%02u.dat", package, set, package);
  return buf;
}

struct World {
  GuestMem m;
  World() {
    g_heap = kHeap + 0x1000;
    g_files.clear(), g_opened.clear(), g_open.clear(), g_packages.clear(), g_saved.clear();
    m.Map(kImage, 0x40000), m.Map(kGlobals, 0x4000), m.Map(kHeap, kHeapSize), m.Map(kStack, 0x20000);
    m.Map(0x828F5000, 0x1000);  // the game's heap object (lis -32113, +22392)
    u8* base = m.base();
    const auto text = [&](u32 at, const char* t) { std::memcpy(base + at, t, std::strlen(t) + 1); };
    text(0x821E9728, ":\\data\\item\\"), text(0x821E974C, "_dlc%.2d.dat");  // the exe's
    text(0x821E99E0, "spiritset"), text(0x821CA10C, "SPRT");
    W32(base, pr::kReady, 1);
    for (const Kind& k : kKinds) {
      const u32 manager = Alloc(92), file = Alloc(20);
      W32(base, k.manager, manager), W32(base, manager + 4, file);
      g_files["base"] = Table(k.magic, 0, k.base_rows);
      const u32 name = Alloc(16);
      text(name, "base");
      PPCContext c = Ctx();
      c.r3.u64 = file, c.r4.u64 = name;
      sub_8259C750(c, base);
    }
    g_opened.clear();
  }
  PPCContext Ctx() { return NewContext(kStack + 0x10000); }
  void Run(PPCFunc* f) {
    PPCContext c = Ctx();
    c.r31.u64 = 0x1234, c.r24.u64 = 0x5678;
    const u32 sp = c.r1.u32;
    f(c, m.base());
    CHECK(c.r1.u32 == sp && c.r31.u32 == 0x1234 && c.r24.u32 == 0x5678);
  }
  u32 Get(PPCFunc* f, u32 index) {
    PPCContext c = Ctx();
    c.r3.u64 = index;
    f(c, m.base());
    return c.r3.u32;
  }
  // the game's lookup for the other kinds, on this kind's manager
  u32 Game(PPCFunc* f, const Kind& k, u32 index) {
    PPCContext c = Ctx();
    const u32 manager = m.R32(k.manager);
    c.r3.u64 = m.R32(manager + 4), c.r4.u64 = manager + 12, c.r5.u64 = index, c.r6.u64 = 62;
    f(c, m.base());
    return c.r3.u32;
  }
  void Compare(u32 upto) {
    for (const Kind& k : kKinds) {
      for (u32 i = 0; i < upto; ++i) {
        const u32 row = Get(k.port, i);
        EXPECT(row == Game(gen_sub_8246D8E8, k, i), "%s: the row of %u", k.set, i);
        EXPECT(u32(pr::Package(m.base(), k.manager, i)) == Game(gen_sub_8246D740, k, i), "%s: the package of %u", k.set, i);
        if (i < k.base_rows) EXPECT(row && row == Get(k.gen, i), "%s: the game's own %u", k.set, i);
      }
      EXPECT(pr::Count(m.base(), k.manager) == Game(gen_sub_8246D6A8, k, 0), "%s: the count", k.set);
    }
  }
};

// No package has one of the three tables: every index as the game's own getters answer.
void TestGameOnly() {
  World w;
  g_packages = {1, 2, 17};
  w.Run(sub_823C8AD0);
  CHECK(g_opened.size() == 9);  // each package was asked for each table
  for (const Kind& k : kKinds) {
    for (u32 i = 0; i < 300; ++i) CHECK(w.Get(k.port, i) == w.Get(k.gen, i));
    CHECK(w.Get(k.port, 0xFFFFFFFF) == 0 && pr::Count(w.m.base(), k.manager) == k.base_rows);
    CHECK(pr::Package(w.m.base(), k.manager, 0) == 0 && pr::Package(w.m.base(), k.manager, k.base_rows) == -1);
  }
  w.Compare(300);
}

void TestPackages() {
  World w;
  for (const Kind& k : kKinds) {
    g_files[File(40, k.set)] = Table(k.magic, k.base_rows, 1);
    g_files[File(41, k.set)] = Table(k.magic, 20, 180);       // a gap below it, and past the kinds' stock ranges
    g_files[File(42, k.set)] = Table("XXXX", 250, 4);         // not a table
    g_files[File(130, k.set)] = Table(k.magic, 70000, 2);     // any number
  }
  g_packages = {40, 41, 42, 130};
  w.Run(sub_823C8AD0);
  u8* base = w.m.base();
  for (const Kind& k : kKinds) {
    const u32 n = k.base_rows;
    CHECK(w.Get(k.port, n) && pr::Package(base, k.manager, n) == 40);
    CHECK(!w.Get(k.port, n + 1) && pr::Package(base, k.manager, n + 1) == -1);
    CHECK(w.Get(k.port, 199) == w.Get(k.port, 20) + 179 * 62 && pr::Package(base, k.manager, 199) == 41);
    CHECK(!w.Get(k.port, 250) && !w.Get(k.port, 69999) && w.Get(k.port, 70001) && pr::Package(base, k.manager, 70001) == 130);
    CHECK(pr::Count(base, k.manager) == 70002);
    CHECK(!w.Get(k.gen, n));  // (what the game says without the port)
  }
  w.Compare(300);
  CHECK(g_open.size() == 3 + 9);
  // loaded again: the old tables are dropped once, and only this time's packages are there
  g_packages = {41};
  w.Run(sub_823C8AD0);
  CHECK(g_open.size() == 3 + 3);
  for (const Kind& k : kKinds) CHECK(!w.Get(k.port, k.base_rows) && w.Get(k.port, 20) && pr::Count(base, k.manager) == 200);
  w.Compare(300);
  // the end: the two kinds' files are given back (the spirits' by the game's own end)
  w.Run(sub_823C7FC8);
  CHECK(g_ended == 1 && g_open.size() == 3 + 1);
}

// The lists by kind go over the packages' items too, under their extension ids past the kind's stock range.
void TestList() {
  World w;
  constexpr u32 kT[17] = {0, 1, 41, 51, 551, 1551, 1651, 1851, 1861, 2061, 2161, 2211, 2221, 2321, 7321, 8321, 8331};
  for (u32 i = 0; i < 17; ++i) w.m.W32(hod::items::kTypeTable + 4 * i, kT[i]);
  const auto ids = [&] {
    g_listed.clear();
    w.Run(sub_82437DC8);
    return g_listed;
  };
  std::set<u32> want;
  const u32 types[] = {7, 10, 11};
  for (int k = 0; k < 3; ++k)
    for (u32 i = 0; i < kKinds[k].base_rows; ++i) want.insert(kT[types[k]] + i);
  CHECK(ids() == want);
  for (int k = 0; k < 3; ++k) {
    g_files[File(40, kKinds[k].set)] = Table(kKinds[k].magic, kKinds[k].base_rows, 60);
    for (u32 i = 0; i < kKinds[k].base_rows + 60; ++i) {
      u32 id = 0;
      CHECK(hod::items::IdOf(kT, types[k], i, &id));
      want.insert(id);
    }
  }
  g_packages = {40};
  w.Run(sub_823C8AD0);
  CHECK(ids() == want);
}

// Before the managers, the base tables or the file system are there.
void TestNotThere() {
  World w;
  g_packages = {40};
  for (const Kind& k : kKinds) g_files[File(40, k.set)] = Table(k.magic, 60, 1);
  for (const Kind& k : kKinds) {
    const u32 manager = w.m.R32(k.manager), file = w.m.R32(manager + 4);
    w.m.W32(manager + 4, 0);
    CHECK(!w.Get(k.port, 0) && pr::Count(w.m.base(), k.manager) == 0 && pr::Package(w.m.base(), k.manager, 0) == 0);
    w.m.W32(manager + 4, file), w.m.W32(pr::kReady, 0);
    CHECK(!w.Get(k.port, 0) && pr::Count(w.m.base(), k.manager) == 0 && pr::Package(w.m.base(), k.manager, 0) == 0);
    w.m.W32(pr::kReady, 1), w.m.W32(k.manager, 0);
    CHECK(!w.Get(k.port, 0) && pr::Count(w.m.base(), k.manager) == 0 && pr::Package(w.m.base(), k.manager, 0) == 0);
  }
  CHECK(pr::ManagerOf(7) == pr::kDarkMagic && pr::ManagerOf(10) == pr::kSpirit && pr::ManagerOf(11) == pr::kBeast);
  for (u32 t : {0u, 3u, 5u, 8u, 9u, 12u, 13u, 15u, 16u}) CHECK(pr::ManagerOf(t) == 0);
}

}  // namespace

int main() {
  std::setvbuf(stdout, nullptr, _IONBF, 0);
  TestGameOnly();
  TestPackages();
  TestList();
  TestNotThere();
  std::printf(g_fail ? "test_packrows: %d FAILED\n" : "test_packrows: ok\n", g_fail);
  return g_fail ? 1 : 0;
}
