// openhod: a non-official character's weapon art by its "weapon_sprites" declaration (src/hod/chars/wsprites.h;
// row T-recomp-fork-uuid-weapon-sprites), offline:
// - openhod_ids.json's "weapon_sprites" read into the declaration (explicit only: "equips" "like" gives none; bad
//   parts logged and left out), and the declaration -> official id (a "like" must be an official character);
// - the running game's question SpriteId: an id that is no run id is the game's own; a run id is its declared official
//   character's id, else its def id's seat, else its "equips" "like", else 0; LikeOf / LikeIdOf by character UUID;
// - the art loader's copy-port (ports/weapon_art.cpp, sub_8246E108) and the path builder's (sub_8246CA28) against the
//   generated originals (gen/weapon_art.inc, gen/weapon_path.inc) on the same fake memory: every id that is no run id,
//   a missing ctrl and a missing row make the same calls and leave the same bytes; for a run id the port reads the
//   slot, part count and path id of SpriteId's character (the original's run for that id), where the original finds none.
//   No item table is published here: the two ports' item-table edits (items/weapon_files.h) must change nothing.
#include "gen_harness.h"

#include <cstring>
#include <map>
#include <string>
#include <vector>

#include "../chars/current.h"
#include "../chars/wsprites.h"
#include "../ids/registry.h"

extern "C" REX_FUNC(__savegprlr_28);
extern "C" REX_FUNC(__restgprlr_28);
extern "C" REX_FUNC(sub_8246D8E8);
extern "C" REX_FUNC(sub_8246CA28);
extern "C" REX_FUNC(sub_82483720);
extern "C" REX_FUNC(sub_82371AF8);

extern "C" REX_FUNC(__savegprlr_25);
extern "C" REX_FUNC(__restgprlr_25);
extern "C" REX_FUNC(sub_8225B198);
extern "C" REX_FUNC(sub_82249098);
extern "C" REX_FUNC(sub_822492F8);
extern "C" REX_FUNC(sub_822495B8);
extern "C" REX_FUNC(sub_8246C700);
extern "C" REX_FUNC(sub_8246D800);
extern "C" REX_FUNC(sub_827552F0);

#include "looks_fakes.h"
#include "gen/weapon_art.inc"
#include "gen/weapon_path.inc"

extern "C" REX_FUNC(sub_8246E108);  // the port (ports/weapon_art.cpp, built with HOD_PORT_TEST)
extern "C" REX_FUNC(port_sub_8246CA28);  // the path builder's port (the loader's port calls the fake below)

using namespace hod;
namespace ws = hod::chars::wsprites;
using gen_harness::GuestMem;
using gen_harness::NewContext;
using ids::Uuid;

namespace {

#define CHECK(c) EXPECT(c, "%s", #c)

std::string S(const Uuid& u) { return ids::Format(u); }

Uuid U(uint8_t n) {
  Uuid u{};
  u.b[0] = 0xD2;
  u.b[15] = n;
  return u;
}

Uuid Official(uint32_t n) { return ids::OfficialUuid(ids::Kind::Character, n); }

bool HasLog(const std::vector<std::string>& log, const std::string& part) {
  for (const auto& l : log)
    if (l.find(part) != std::string::npos) return true;
  return false;
}

// ---- the declaration ----

void TestRead() {
  const std::string like8 = S(Official(8)), like5 = S(Official(5));
  const std::string json =
      std::string("{\"version\": 1, \"characters\": [") +
      "{\"def\": \"a.def\", \"uuid\": \"" + S(U(1)) + "\", \"weapon_sprites\": {\"like\": \"" + like8 +
      "\", \"colour\": 1}}," +
      "{\"def\": \"b.def\", \"uuid\": \"" + S(U(2)) + "\"}," +
      "{\"def\": \"c.def\", \"uuid\": \"" + S(U(3)) + "\", \"weapon_sprites\": []}," +
      "{\"def\": \"d.def\", \"uuid\": \"" + S(U(4)) + "\", \"weapon_sprites\": {\"like\": \"x\"}}," +
      "{\"def\": \"e.def\", \"uuid\": \"" + S(U(5)) + "\", \"weapon_sprites\": {}}," +
      "{\"def\": \"f.def\", \"uuid\": \"" + S(U(6)) + "\", \"equips\": {\"like\": \"" + like5 + "\"}}," +
      "{\"def\": \"g.def\", \"uuid\": \"" + S(U(7)) + "\", \"weapon_sprites\": {\"like\": \"" + S(U(99)) + "\"}}" +
      "], \"enemies\": [{\"record\": \"R\", \"uuid\": \"" + S(U(9)) + "\", \"weapon_sprites\": {\"like\": \"" + like8 +
      "\"}}]}";
  const ids::PackageDecl p = ids::ReadPackage(30, "pkg", nullptr, &json);
  if (p.characters.size() != 7)
    for (const auto& l : p.log) std::printf("log: %s\n", l.c_str());
  CHECK(p.characters.size() == 7);
  if (p.characters.size() != 7) return;
  const auto& c = p.characters;
  CHECK(c[0].has_weapon_sprites && c[0].weapon_sprites.has_like && c[0].weapon_sprites.like == Official(8));
  CHECK(HasLog(p.log, "\"a.def\" weapon_sprites: unknown field \"colour\" ignored"));
  CHECK(!c[1].has_weapon_sprites && !c[1].weapon_sprites.has_like);
  CHECK(!c[2].has_weapon_sprites && HasLog(p.log, "\"c.def\" weapon_sprites is not an object"));
  CHECK(c[3].has_weapon_sprites && !c[3].weapon_sprites.has_like && HasLog(p.log, "\"d.def\" weapon_sprites: \"like\" is not a UUID"));
  CHECK(c[4].has_weapon_sprites && !c[4].weapon_sprites.has_like && HasLog(p.log, "\"e.def\" weapon_sprites: no \"like\""));
  // explicit only: an "equips" "like" gives no weapon sprites
  CHECK(c[5].has_equips && c[5].equips.has_like && !c[5].has_weapon_sprites);
  CHECK(c[6].has_weapon_sprites && c[6].weapon_sprites.has_like && c[6].weapon_sprites.like == U(99));
  CHECK(p.enemies.size() == 1 && !p.enemies[0].has_weapon_sprites);  // (a characters field only)

  // the declaration -> the official id
  std::string why;
  CHECK(ws::LikeIdFrom(c[0].weapon_sprites, &why) == 8 && why.empty());
  why.clear();
  CHECK(ws::LikeIdFrom(c[3].weapon_sprites, &why) == 0 && why.find("no \"like\"") != std::string::npos);
  why.clear();
  CHECK(ws::LikeIdFrom(c[6].weapon_sprites, &why) == 0 && why.find("not an official character") != std::string::npos);
  for (uint32_t n = 1; n <= 16; ++n) {
    const bool official = n <= 11 || n == 16;
    if (official) EXPECT(ws::OfficialIdOf(Official(n)) == n, "OfficialIdOf(official %u)", n);
  }
  CHECK(ws::OfficialIdOf(Uuid{}) == 0);
  CHECK(ws::OfficialIdOf(U(42)) == 0);
  std::printf("weapon_sprites read: ok\n");
}

// ---- the running game's question ----

// run ids: kA "weapon_sprites" like 3 (and a seat, and "equips" like 5: the first wins), kB seat 13 (and "equips" like
// 5), kC "equips" like 5, kD nothing, kE no character
constexpr uint32_t kA = hod::chars::kRunFirst, kB = kA + 1, kC = kA + 2, kD = kA + 3, kE = kA + 4;

bool FakeRunUuid(uint32_t run, Uuid* out) {
  if (run < kA || run > kD) return false;
  *out = U(static_cast<uint8_t>(run - kA));
  return true;
}
uint32_t FakeSeat(uint32_t run) { return run == kA ? 12 : run == kB ? 13 : 0; }
uint32_t FakeEquipsLike(const Uuid& u) { return u == U(3) ? 0 : 5; }

void TestSpriteId() {
  ws::SetMap({});
  // any id that is no run id: the game's own, whatever is set
  auto plain = [] {
    for (uint32_t id = 0; id <= 16; ++id) EXPECT(ws::SpriteId(id) == id, "SpriteId(%u)", id);
    // (no character has these: no column, as an id of the game's own with none)
    for (uint32_t id : {17u, 20u, 0x20u, 0xFFu, 0x100u, 0x11Fu, 0x205u, 0xFFFFFFFFu})
      EXPECT(ws::SpriteId(id) == 0, "SpriteId(0x%X)", id);
  };
  plain();
  CHECK(ws::SpriteId(kA) == 0);  // (no resolver yet: no slot)
  ws::SetMap({{U(0), 3}, {U(12), 16}});
  CHECK(ws::Count() == 2);
  ws::SetResolver(&FakeRunUuid);
  plain();
  CHECK(ws::SpriteId(kA) == 3 && ws::SpriteId(kB) == 0 && ws::SpriteId(kC) == 0);
  ws::SetResolver(&FakeRunUuid, &FakeSeat);
  CHECK(ws::SpriteId(kA) == 3 && ws::SpriteId(kB) == 13 && ws::SpriteId(kC) == 0);
  ws::SetResolver(&FakeRunUuid, &FakeSeat, &FakeEquipsLike);
  plain();
  CHECK(ws::SpriteId(kA) == 3);   // "weapon_sprites" first
  CHECK(ws::SpriteId(kB) == 13);  // then the seat
  CHECK(ws::SpriteId(kC) == 5);   // then "equips" "like"
  CHECK(ws::SpriteId(kD) == 0);   // then none
  CHECK(ws::SpriteId(kE) == 0);   // no character at that run id
  // by UUID
  Uuid like;
  CHECK(ws::LikeOf(U(0), &like) && like == Official(3));
  CHECK(ws::LikeOf(U(12), &like) && like == Official(16));
  CHECK(!ws::LikeOf(U(2), &like) && ws::LikeIdOf(U(2)) == 0);
  // only official ids are kept
  ws::SetMap({{U(0), 14}, {U(1), 0}, {U(2), 2}});
  CHECK(ws::Count() == 1 && ws::SpriteId(kA) == 12 && ws::SpriteId(kB) == 13 && ws::SpriteId(kC) == 2);
  ws::SetResolver(nullptr);
  CHECK(ws::SpriteId(kC) == 0);
  ws::SetMap({});
  CHECK(ws::Count() == 0 && !ws::LikeOf(U(2), &like));
  std::printf("SpriteId: ok\n");
}

// ---- the art loader: port against the generated original ----

constexpr u32 kGlobalTable = 0x8291D9F0;  // lis -32110, -9744: an object whose +172 is the handle table
constexpr u32 kWeaponTable = 0x8291D970;  // lis -32110, -9872: the weapon table's holder (+4 the table, +12 r4)
constexpr u32 kObjs = 0x40000000, kObjsSize = 0x10000;
constexpr u32 kPlayer = kObjs + 0x0000;   // r3: the weapon object (+388 the item, +392 the owner's handle)
constexpr u32 kGlobal = kObjs + 0x1000;   // +172: the handle table
constexpr u32 kHandles = kObjs + 0x2000;  // 16-byte entries: [handle, object]
constexpr u32 kOwner = kObjs + 0x3000;    // +2340: the ctrl
constexpr u32 kCtrl = kObjs + 0x4000;     // +0: its vtable
constexpr u32 kVtable = kObjs + 0x5000;   // +576: entry 144
constexpr u32 kWHolder = kObjs + 0x6000;
constexpr u32 kWTable = kObjs + 0x7000;
constexpr u32 kRow = kObjs + 0x8000;      // the weapon row (150 bytes): slot of id at +0x50 + 4 * (id - 1)
constexpr u32 kCtrlFn = 0x82001000;       // entry 144's function (a fake through g_resolve)
constexpr u32 kHandle = 0x00030005, kItem = 0x77;
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000;

struct Call {
  std::string fn;
  u32 a, b, c, d;
  bool operator==(const Call& o) const { return fn == o.fn && a == o.a && b == o.b && c == o.c && d == o.d; }
};

struct Setup {
  u32 id = 1;              // what entry 144 answers
  bool ctrl = true;        // the owner has a ctrl (else r28 0)
  bool handle_ok = true;   // the handle table's entry matches (else no owner)
  bool row = true;         // sub_8246D8E8 finds a row
  u32 load_ok_until = 99;  // sub_82483720 answers 1 for parts below this, 0 at it
};

struct World {
  GuestMem m;
  std::vector<Call> log;
  Setup s;
  explicit World(const Setup& setup) : s(setup) {
    m.Map(0, 0x10000);  // (null reads: a missing owner reads +2340 of 0)
    m.Map(0x82000000, 0x980000);
    m.Map(kObjs, kObjsSize);
    m.Map(kStack, kStackSize);
    m.W32(kGlobalTable, kGlobal);
    m.W32(kGlobal + 172, kHandles);
    m.W32(kPlayer + 388, kItem);
    m.W32(kPlayer + 392, kHandle);
    const u32 entry = kHandles + ((kHandle & 0xFFFF) << 4);
    m.W32(entry, s.handle_ok ? kHandle : kHandle + 1);
    m.W32(entry + 4, kOwner);
    m.W32(kOwner + 2340, s.ctrl ? kCtrl : 0);
    m.W32(kCtrl, kVtable);
    m.W32(kVtable + 576, kCtrlFn);
    m.W32(kWeaponTable, kWHolder);
    m.W32(kWHolder + 4, kWTable);
    // every id's slot: a distinct part count (1-4) and distinct part bytes, 0xFF for "no part"
    for (u32 id = 1; id <= 16; ++id) {
      const u32 parts = (id % 4) + 1;
      u32 v = 0;
      for (u32 k = 0; k < 4; ++k) v |= (k < parts ? ((id * 8 + k) & 0xFF) : 0xFFu) << (8 * k);
      m.W32(kRow + 0x50 + 4 * (id - 1), v);
    }
  }
};

World* g_w = nullptr;

void Put32(u8* base, u32 a, u32 v) { *reinterpret_cast<u32*>(base + a) = __builtin_bswap32(v); }

extern "C" REX_FUNC(FakeCtrlId) {
  (void)base;
  g_w->log.push_back({"ctrl144", ctx.r3.u32, 0, 0, 0});
  ctx.r3.u64 = g_w->s.id;
}

}  // namespace

#define FAKE(name) extern "C" REX_FUNC(name)
FAKE(__savegprlr_28) { gen___savegprlr_28(ctx, base); }
FAKE(__restgprlr_28) { gen___restgprlr_28(ctx, base); }
FAKE(sub_8246D8E8) {  // the weapon row of an item
  (void)base;
  g_w->log.push_back({"row", ctx.r3.u32, ctx.r4.u32, ctx.r5.u32, ctx.r6.u32});
  ctx.r3.u64 = g_w->s.row ? kRow : 0;
}
FAKE(sub_8246CA28) {  // a part's path (into the string object at r3)
  g_w->log.push_back({"path", ctx.r3.u32, ctx.r4.u32, ctx.r5.u32, ctx.r6.u32});
  Put32(base, ctx.r3.u32 + 4, 0x50000000 | (ctx.r5.u32 << 8) | ctx.r6.u32);
  Put32(base, ctx.r3.u32 + 20, 1 + ctx.r6.u32);  // the length
  Put32(base, ctx.r3.u32 + 24, ctx.r6.u32 & 1 ? 32 : 15);  // the capacity (16 and up: the text is at +4's pointer)
}
// ---- the path builder's callees
FAKE(__savegprlr_25) { gen___savegprlr_25(ctx, base); }
FAKE(__restgprlr_25) { gen___restgprlr_25(ctx, base); }
#define LOG4(name)                                                                        \
  FAKE(name) {                                                                            \
    (void)base;                                                                           \
    g_w->log.push_back({#name, ctx.r3.u32, ctx.r4.u32, ctx.r5.u32, ctx.r6.u32});          \
  }
LOG4(sub_8225B198) LOG4(sub_82249098) LOG4(sub_822492F8) LOG4(sub_822495B8)
FAKE(sub_8246C700) {  // the item's category (14: a special form for character 2)
  (void)base;
  g_w->log.push_back({"category", ctx.r3.u32, 0, 0, 0});
  ctx.r3.u64 = ctx.r3.u32 % 2 ? 14 : 3;
}
FAKE(sub_8246D800) {  // the item's package index (into *r6)
  g_w->log.push_back({"package", ctx.r3.u32, ctx.r4.u32, ctx.r5.u32, 0});
  Put32(base, ctx.r6.u32, ctx.r5.u32 == 200 ? 0 : 3);
}
FAKE(sub_827552F0) {  // snprintf(buffer, 128, -1, format, value)
  g_w->log.push_back({"sprintf", ctx.r3.u32, ctx.r4.u32, ctx.r6.u32, ctx.r7.u32});
  char t[32];
  std::snprintf(t, sizeof t, "P%02x", ctx.r7.u32);
  std::memcpy(base + ctx.r3.u32, t, std::strlen(t) + 1);
}
FAKE(sub_82483720) {  // load a part
  (void)base;
  g_w->log.push_back({"load", ctx.r3.u32, ctx.r4.u32, ctx.r5.u32, 0});
  // (a part number at or past load_ok_until fails: counted from the path calls)
  u32 paths = 0;
  for (const auto& c : g_w->log) paths += c.fn == "path";
  ctx.r3.u64 = paths - 1 < g_w->s.load_ok_until ? 1 : 0;
}
FAKE(sub_82371AF8) {  // the string's release
  (void)base;
  g_w->log.push_back({"free", ctx.r3.u32, ctx.r4.u32, ctx.r5.u32, 0});
}

namespace {

PPCFunc* Resolve(u32 guest) { return guest == kCtrlFn ? &FakeCtrlId : nullptr; }

u32 Run(World& w, PPCFunc* fn, const char* what) {
  g_w = &w;
  PPCContext c = NewContext(kStack + kStackSize - 0x100);
  for (int i = 14; i < 32; ++i) (&c.r14)[i - 14].u64 = 0x1000 + i;
  c.r3.u64 = kPlayer;
  const PPCContext before = c;
  fn(c, w.m.base());
  bool regs = c.r1.u64 == before.r1.u64;
  for (int i = 14; i < 32; ++i) regs &= (&c.r14)[i - 14].u64 == (&before.r14)[i - 14].u64;
  EXPECT(regs, "%s: non-volatile registers changed", what);
  return c.r3.u32;
}

bool SameLog(const std::vector<Call>& a, const std::vector<Call>& b) { return a == b; }

bool SameBytes(World& a, World& b, const char* what) {
  bool ok = true;
  for (auto [s, n] : {std::pair{kObjs, kObjsSize}, {kStack, kStackSize}}) {
    const u32 d = GuestMem::FirstDiff(a.m, b.m, s, n);
    if (d) {
      std::printf("  %s: first difference at %08X (gen %02X, port %02X)\n", what, d, a.m.R8(d), b.m.R8(d));
      ok = false;
    }
  }
  return ok;
}

u32 PathCalls(const World& w, u32* id) {
  u32 n = 0;
  for (const auto& c : w.log)
    if (c.fn == "path") {
      ++n;
      *id = c.c;
    }
  return n;
}

void Equal(const Setup& s, const char* what) {
  World gen(s), port(s);
  const u32 r_gen = Run(gen, &gen_sub_8246E108, what);
  const u32 r_port = Run(port, &sub_8246E108, what);
  EXPECT(r_gen == r_port, "%s: r3 gen %u port %u", what, r_gen, r_port);
  EXPECT(SameLog(gen.log, port.log), "%s: the calls differ (gen %zu, port %zu)", what, gen.log.size(), port.log.size());
  EXPECT(SameBytes(gen, port, what), "%s: the bytes differ", what);
}

// ---- the path builder: port against the generated original ----

u32 RunPath(World& w, PPCFunc* fn, u32 item, u32 id, u32 part, const char* what) {
  g_w = &w;
  PPCContext c = NewContext(kStack + kStackSize - 0x100);
  for (int i = 14; i < 32; ++i) (&c.r14)[i - 14].u64 = 0x1000 + i;
  c.r3.u64 = kObjs + 0x9000;  // (the string object it fills)
  c.r4.u64 = item;
  c.r5.u64 = id;
  c.r6.u64 = part;
  const PPCContext before = c;
  fn(c, w.m.base());
  bool regs = c.r1.u64 == before.r1.u64;
  for (int i = 14; i < 32; ++i) regs &= (&c.r14)[i - 14].u64 == (&before.r14)[i - 14].u64;
  EXPECT(regs, "%s: non-volatile registers changed", what);
  return c.r3.u32;
}

int PathParts(const World& w) {
  int n = 0;
  for (const auto& c : w.log) n += c.fn == "sprintf";
  return n;
}

// The port for `id` against the original for `as`.
void EqualPath(const Setup& s, u32 item, u32 id, u32 as, u32 part, const char* what, int* drawn = nullptr) {
  World gen(s), port(s);
  const u32 a = RunPath(gen, &gen_sub_8246CA28, item, as, part, what);
  const u32 b = RunPath(port, &port_sub_8246CA28, item, id, part, what);
  EXPECT(a == b, "%s: r3 gen %08X port %08X", what, a, b);
  EXPECT(SameLog(gen.log, port.log), "%s: the calls differ (gen %zu, port %zu)", what, gen.log.size(), port.log.size());
  EXPECT(SameBytes(gen, port, what), "%s: the bytes differ", what);
  if (drawn) *drawn += PathParts(port);
}

void TestPath() {
  ws::SetMap({{U(0), 3}});
  ws::SetResolver(&FakeRunUuid, &FakeSeat, &FakeEquipsLike);
  char what[64];
  int stock = 0, runs = 0;
  for (u32 item : {7u, 135u, 137u, 140u, 200u})
    for (u32 part = 0; part <= 4; ++part) {
      for (u32 id = 0; id <= 18; ++id) {
        Setup s;
        std::snprintf(what, sizeof what, "path item %u id %u part %u", item, id, part);
        EqualPath(s, item, id, id, part, what, &stock);
      }
      for (auto [run, as] : {std::pair{kA, 3u}, {kB, 13u}, {kC, 5u}, {kD, 0u}, {kE, 0u}}) {
        Setup s;
        std::snprintf(what, sizeof what, "path item %u run %X part %u", item, run, part);
        EqualPath(s, item, run, as, part, what, &runs);
      }
    }
  EXPECT(stock > 100 && runs > 30, "paths built: %d, %d for run ids", stock, runs);
  Setup s;
  s.row = false;
  EqualPath(s, 7, 4, 4, 0, "path no row");
  World gen(s);
  RunPath(gen, &gen_sub_8246CA28, 7, kA, 0, "path gen run");
  CHECK(PathParts(gen) == 0);  // (the original has no column for a run id)
  ws::SetResolver(nullptr);
  ws::SetMap({});
  std::printf("path builder: port == original, run ids as their sprite character\n");
}

void TestEquivalence() {
  gen_harness::g_resolve = &Resolve;
  ws::SetMap({});
  ws::SetResolver(&FakeRunUuid);
  char what[64];
  for (u32 id = 0; id <= 17; ++id) {
    Setup s;
    s.id = id;
    std::snprintf(what, sizeof what, "identity id %u", id);
    Equal(s, what);
  }
  {
    Setup s;
    s.id = 5;
    s.ctrl = false;
    Equal(s, "no ctrl");
    s.ctrl = true;
    s.handle_ok = false;
    Equal(s, "no owner");
    s.handle_ok = true;
    s.row = false;
    Equal(s, "no row");
    s.row = true;
    s.id = 7;  // 4 parts
    s.load_ok_until = 2;
    Equal(s, "a part fails to load");
  }
  // the stock code reads the id's slot: id 7 (4 parts) calls the path builder 4 times with id 7
  {
    Setup s;
    s.id = 7;
    World gen(s);
    CHECK(Run(gen, &gen_sub_8246E108, "stock 7") == 1);
    u32 pid = 0;
    CHECK(PathCalls(gen, &pid) == 4 && pid == 7);
  }
  std::printf("art loader, no declaration: port == original\n");

  // a run id: kA draws as official 3 (4 parts), kB as seat 13 (2 parts), kC as official 5; kD has no slot (no part)
  ws::SetMap({{U(0), 3}});
  ws::SetResolver(&FakeRunUuid, &FakeSeat, &FakeEquipsLike);
  for (auto [run, like] : {std::pair{kA, 3u}, {kB, 13u}, {kC, 5u}, {kD, 0u}}) {
    Setup s_run, s_like;
    s_run.id = run;
    s_like.id = like;
    World port(s_run), gen_like(s_like), gen_run(s_run);
    const u32 r_port = Run(port, &sub_8246E108, "declared port");
    const u32 r_like = Run(gen_like, &gen_sub_8246E108, "declared gen like");
    Run(gen_run, &gen_sub_8246E108, "declared gen run");
    EXPECT(r_port == r_like, "run %X: r3 %u vs %u", run, r_port, r_like);
    EXPECT(SameLog(port.log, gen_like.log), "run %X: the port's calls are not the original's for id %u", run, like);
    EXPECT(SameBytes(port, gen_like, "declared"), "run %X: bytes differ from the original's for id %u", run, like);
    u32 pid = 0, pid_run = 0;
    const u32 n = PathCalls(port, &pid), n_run = PathCalls(gen_run, &pid_run);
    EXPECT(n == (like ? (like % 4) + 1 : 0) && pid == like, "run %X: the port built %u paths with id %u", run, n, pid);
    EXPECT(n_run == 0, "run %X: the original found a slot", run);
  }
  for (u32 id : {0u, 3u, 12u, 14u, 15u, 16u, 17u}) {
    Setup s;
    s.id = id;
    std::snprintf(what, sizeof what, "declared map, id %u", id);
    Equal(s, what);
  }
  ws::SetResolver(nullptr);
  ws::SetMap({});
  std::printf("art loader, declared: the slot, part count and path id follow the declaration\n");
}

}  // namespace

int main() {
  TestRead();
  TestSpriteId();
  TestEquivalence();
  TestPath();
  std::printf(g_fail ? "test_wsprites: %d FAILED\n" : "test_wsprites: ok\n", g_fail);
  return g_fail ? 1 : 0;
}
