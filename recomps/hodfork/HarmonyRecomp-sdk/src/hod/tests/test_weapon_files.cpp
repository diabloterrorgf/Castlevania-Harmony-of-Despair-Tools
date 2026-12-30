// OpenHoD: a format 2 weapon's own art (src/hod/items/weapon_files.h; MODS_100_INSTALL_PLAN.md §4.3), offline:
// - the path rules (PathOf): the longest name and path the game's buffers hold, one more refused, "_arc";
// - the art loader's and the path builder's copy-ports together (ports/weapon_art.cpp) on a fake guest whose string
//   functions, row lookup and package lookup do what the game's do, so a test sees the paths that get loaded:
//   with no item table, and for an unlisted weapon, the same paths, calls and bytes as the generated originals;
//   "files": one load per file, from the package that declared them, for characters 2, 6, 10, mod characters with and
//   without a "weapon_sprites", and a character the row has no sprites for;
//   "like": exactly what the original loads for the game weapon (the special forms of 2 and 6, a DLC's prefix);
//   a path that is too long or a package that isn't open: that part is left out, the stack frame is whole;
// - looks (chars/looks_stage.h EffectPath): the file a look has a copy of is loaded from the look, for its player only;
// - Julius's whip art: the start weapon's first file, and which .opd files can be used for it.
#include "gen_harness.h"

#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include "../chars/wsprites.h"
#include "../ids/registry.h"
#include "../items/items.h"
#include "../items/itemtable.h"
#include "../items/weapon_files.h"

extern "C" REX_FUNC(__savegprlr_28);
extern "C" REX_FUNC(__restgprlr_28);
extern "C" REX_FUNC(__savegprlr_25);
extern "C" REX_FUNC(__restgprlr_25);
extern "C" REX_FUNC(sub_8246D8E8);
extern "C" REX_FUNC(sub_8246CA28);
extern "C" REX_FUNC(sub_82483720);
extern "C" REX_FUNC(sub_82371AF8);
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

extern "C" REX_FUNC(sub_8246E108);       // the ports (ports/weapon_art.cpp)
extern "C" REX_FUNC(port_sub_8246CA28);

using namespace hod;
namespace ws = hod::chars::wsprites;
namespace wf = hod::items::weapon_files;
using gen_harness::GuestMem;
using gen_harness::NewContext;
using ids::Uuid;

namespace {

#define CHECK(c) EXPECT(c, "%s", #c)

using Paths = std::vector<std::string>;

constexpr u32 kGlobalTable = 0x8291D9F0, kWeaponTable = 0x8291D970, kPackageTable = 0x8291D9D4;
constexpr u32 kTypes[17] = {0, 1, 41, 51, 551, 1551, 1651, 1851, 1861, 2061, 2161, 2211, 2221, 2321, 7321, 8321, 8331};
constexpr u32 kObjs = 0x40000000, kObjsSize = 0x40000;
constexpr u32 kWeapon = kObjs, kGlobal = kObjs + 0x1000, kHandles = kObjs + 0x2000, kOwner = kObjs + 0x3000;
constexpr u32 kCtrl = kObjs + 0x4000, kVtable = kObjs + 0x5000, kWHolder = kObjs + 0x6000, kWTable = kObjs + 0x7000;
constexpr u32 kPkgs = kObjs + 0x8000, kPkgList = kObjs + 0x8100, kRows = kObjs + 0x10000, kHeap = kObjs + 0x20000;
constexpr u32 kCtrlFn = 0x82001000, kHandle = 0x00030005;
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000;

// Weapon tables: the base game's 0-19 (no package), a DLC's 20-22 (package 3), the shared mod package's 500-509
// (package 130; past the 500 stock ids, so extension ids).
struct TableDef {
  u32 first, count, package;
  const char* drive;
};
constexpr TableDef kTables[] = {{0, 20, 0, ""}, {20, 3, 3, "DLC01"}, {500, 10, 130, "DLC05"}};
// run ids (chars/current.h): one with "weapon_sprites" like 3, one with no declaration (no sprite slot: SpriteId 0)
constexpr u32 kModChar = 0x120, kModCharPlain = 0x121;
constexpr u32 SlotIdOf(u32 c) { return c == kModChar ? 3 : c == kModCharPlain ? 0 : c; }
std::vector<u32> AllIds() {
  std::vector<u32> ids = {kModChar, kModCharPlain};
  for (u32 c = 0; c <= 17; ++c) ids.push_back(c);
  return ids;
}

struct World {
  GuestMem m;
  u32 character = 1;
  bool gen = false;   // the path builder the loader calls: the original or the port
  u32 heap = kHeap;
  Paths loads;
  std::vector<std::string> log;
  World() {
    m.Map(0, 0x10000);
    m.Map(0x82000000, 0x980000);
    m.Map(kObjs, kObjsSize);
    m.Map(kStack, kStackSize);
    std::memset(m.base() + kStack, 0xA5, kStackSize);
    Text(0x821E1922, "");
    Text(0x821E969C, "data/opd/weapon/");
    Text(0x821E9710, "wp/p_wp%.2x.opd");
    Text(0x821E96FC, "wp/p_rap%.2x.opd");
    Text(0x821E96E8, "ar/P_ARSW%.2X.OPD");
    Text(0x821E96D4, "ar/P_ARSH%.2X.OPD");
    for (u32 i = 0; i < 17; ++i) m.W32(items::kTypeTable + 4 * i, kTypes[i]);
    m.W32(kGlobalTable, kGlobal);
    m.W32(kGlobal + 172, kHandles);
    m.W32(kWeapon + 392, kHandle);
    m.W32(kHandles + ((kHandle & 0xFFFF) << 4), kHandle);
    m.W32(kHandles + ((kHandle & 0xFFFF) << 4) + 4, kOwner);
    m.W32(kOwner + 2340, kCtrl);
    m.W32(kCtrl, kVtable);
    m.W32(kVtable + 576, kCtrlFn);
    m.W32(kWeaponTable, kWHolder);
    m.W32(kWHolder + 4, kWTable);
    m.W32(kPackageTable, kPkgs);
    m.W32(kPkgs + 4, kPkgList);
    m.W32(kPkgs + 8, kPkgList + 3 * 36);
    Package(0, "DLC01", 3);
    Package(1, "DLC05", 130);
    Package(2, "DLC06", 131);
    // a weapon's row: character id n has (n % 4) + 1 parts but 9, which has none; mod rows have no sprite at all
    for (const auto& t : kTables)
      for (u32 i = 0; i < t.count; ++i) {
        const u32 row = RowOf(t.first + i);
        m.W32(row + 4, (t.first + i) % 2 ? 14 : 3);  // the category (14: a shield, character 2's other form)
        for (u32 id = 1; id <= 16; ++id) {
          u32 v = 0xFFFFFFFF;
          if (t.package != 130 && id != 9) {
            v = 0;
            for (u32 k = 0; k < 4; ++k) v |= (k < id % 4 + 1 ? (t.first + i) * 8 + k : 0xFF) << (8 * k);
          }
          m.W32(row + 0x50 + 4 * (id - 1), v);
        }
      }
  }
  void Text(u32 at, const char* s) { std::memcpy(m.base() + at, s, std::strlen(s) + 1); }
  void Package(u32 i, const char* drive, u32 number) {
    Text(kPkgList + 36 * i, drive);
    m.W32(kPkgList + 36 * i + 32, number);
  }
  static u32 RowOf(u32 index) {
    u32 n = 0;
    for (const auto& t : kTables) {
      if (index >= t.first && index < t.first + t.count) return kRows + (n + index - t.first) * 152;
      n += t.count;
    }
    return 0;
  }
};

World* g_w = nullptr;

u32 Get32(const u8* base, u32 a) {
  u32 v;
  std::memcpy(&v, base + a, 4);
  return __builtin_bswap32(v);
}
void Put32(u8* base, u32 a, u32 v) {
  v = __builtin_bswap32(v);
  std::memcpy(base + a, &v, 4);
}

// The game's string: +4 its text (up to 15 characters) or a pointer to it, +20 the length, +24 the capacity.
std::string GetStr(const u8* base, u32 s) {
  const u32 at = Get32(base, s + 24) < 16 ? s + 4 : Get32(base, s + 4);
  return std::string(reinterpret_cast<const char*>(base + at), Get32(base, s + 20));
}
void SetStr(u8* base, u32 s, const std::string& t) {
  Put32(base, s + 20, static_cast<u32>(t.size()));
  u32 at = s + 4;
  if (t.size() >= 16) {
    at = g_w->heap;
    g_w->heap += static_cast<u32>((t.size() + 16) & ~15u);
    Put32(base, s + 4, at);
    Put32(base, s + 24, static_cast<u32>(t.size()));
  } else {
    Put32(base, s + 24, 15);
  }
  std::memcpy(base + at, t.c_str(), t.size() + 1);
}

void Log(const char* fn, const PPCContext& ctx) {
  char b[96];
  std::snprintf(b, sizeof b, "%s %X %X %X", fn, ctx.r3.u32, ctx.r4.u32, ctx.r5.u32);
  g_w->log.push_back(b);
}

extern "C" REX_FUNC(FakeCtrlId) {
  (void)base;
  ctx.r3.u64 = g_w->character;
}

}  // namespace

#define FAKE(name) extern "C" REX_FUNC(name)
FAKE(__savegprlr_28) { gen___savegprlr_28(ctx, base); }
FAKE(__restgprlr_28) { gen___restgprlr_28(ctx, base); }
FAKE(__savegprlr_25) { gen___savegprlr_25(ctx, base); }
FAKE(__restgprlr_25) { gen___restgprlr_25(ctx, base); }
FAKE(sub_8246CA28) { (g_w->gen ? gen_sub_8246CA28 : port_sub_8246CA28)(ctx, base); }
FAKE(sub_8246D8E8) {  // a weapon's row
  (void)base;
  Log("row", ctx);
  ctx.r3.u64 = World::RowOf(ctx.r5.u32);
}
FAKE(sub_8246D800) {  // a weapon's package: its number into *r6, "<drive>:" into the string r7 (the base table's: 0)
  Log("package", ctx);
  for (const auto& t : kTables) {
    if (ctx.r5.u32 < t.first || ctx.r5.u32 >= t.first + t.count) continue;
    Put32(base, ctx.r6.u32, t.package);
    if (t.package) SetStr(base, ctx.r7.u32, std::string(t.drive) + ":");
  }
}
FAKE(sub_8246C700) {  // a weapon's category
  Log("category", ctx);
  ctx.r3.u64 = Get32(base, World::RowOf(ctx.r3.u32) + 4);
}
FAKE(sub_82249098) {  // a string from a C string
  Log("string", ctx);
  SetStr(base, ctx.r3.u32, reinterpret_cast<const char*>(base + ctx.r4.u32));
}
FAKE(sub_8225B198) {  // a string from a string
  Log("copy", ctx);
  SetStr(base, ctx.r3.u32, GetStr(base, ctx.r4.u32));
}
FAKE(sub_822492F8) {  // append r5 characters
  Log("append", ctx);
  SetStr(base, ctx.r3.u32,
         GetStr(base, ctx.r3.u32) + std::string(reinterpret_cast<const char*>(base + ctx.r4.u32), ctx.r5.u32));
}
FAKE(sub_822495B8) {  // append a string
  Log("append string", ctx);
  SetStr(base, ctx.r3.u32, GetStr(base, ctx.r3.u32) + GetStr(base, ctx.r4.u32));
}
FAKE(sub_82371AF8) {  // an empty string (r4: let the old one's memory go)
  Log("empty", ctx);
  SetStr(base, ctx.r3.u32, "");
}
FAKE(sub_827552F0) {  // snprintf(r3, r4, -1, format r6, r7)
  Log("print", ctx);
  std::snprintf(reinterpret_cast<char*>(base + ctx.r3.u32), ctx.r4.u32, reinterpret_cast<const char*>(base + ctx.r6.u32),
                ctx.r7.u32);
}
FAKE(sub_82483720) {  // load a part
  Log("load", ctx);
  g_w->loads.push_back(reinterpret_cast<const char*>(base + ctx.r4.u32));
  ctx.r3.u64 = 1;
}

namespace {

PPCFunc* Resolve(u32 guest) { return guest == kCtrlFn ? &FakeCtrlId : nullptr; }

u32 Run(World& w, bool gen, u32 index, u32 character) {
  g_w = &w;
  w.gen = gen;
  w.character = character;
  w.m.W32(kWeapon + 388, index);
  PPCContext c = NewContext(kStack + kStackSize - 0x100);
  for (int i = 14; i < 32; ++i) (&c.r14)[i - 14].u64 = 0x1000 + i;
  c.r3.u64 = kWeapon;
  const PPCContext before = c;
  (gen ? gen_sub_8246E108 : sub_8246E108)(c, w.m.base());
  bool regs = c.r1.u64 == before.r1.u64;  // (a write past a frame's buffer would change a saved register)
  for (int i = 14; i < 32; ++i) regs &= (&c.r14)[i - 14].u64 == (&before.r14)[i - 14].u64;
  EXPECT(regs, "weapon %u character %u: a register changed", index, character);
  EXPECT(c.r3.u32 == 1, "weapon %u character %u: the loader answered %u", index, character, c.r3.u32);
  return c.r3.u32;
}

Paths Load(bool gen, u32 index, u32 character) {
  World w;
  Run(w, gen, index, character);
  return w.loads;
}

std::string Joined(const Paths& p) {
  std::string s;
  for (const auto& x : p) s += (s.empty() ? "" : " | ") + x;
  return s;
}
void Same(const Paths& got, const Paths& want, const char* what, u32 index, u32 character) {
  EXPECT(got == want, "%s, weapon %u, character %u: \"%s\", not \"%s\"", what, index, character, Joined(got).c_str(),
         Joined(want).c_str());
}

// ---- the item table ----

Uuid U(u32 n) {
  Uuid u{};
  u.b[0] = 0xE3;
  u.b[14] = static_cast<uint8_t>(n >> 8);
  u.b[15] = static_cast<uint8_t>(n);
  return u;
}
u32 IdOfWeapon(u32 index) {
  u32 id = 0;
  CHECK(items::IdOf(kTypes, 3, index, &id));
  return id;
}

struct Entry {
  u32 index;
  std::string art;  // the "weapon_art" object
};
std::string Files(const Paths& f) {
  std::string s = "{\"files\":[";
  for (size_t i = 0; i < f.size(); ++i) s += std::string(i ? "," : "") + "\"" + f[i] + "\"";
  return s + "]}";
}
std::string Like(u32 index) { return "{\"like\":\"" + ids::Format(U(index)) + "\"}"; }

struct Pack {
  u32 number;
  std::vector<Entry> items;
};

// Every weapon of the fake game (and the soul 1651) has the UUID U(index); the packages' files give the art.
std::shared_ptr<const items::Table> Publish(const std::vector<Pack>& packs) {
  std::string j = "{\"version\":1,\"items\":[";
  bool first = true;
  const auto add = [&](u32 id, u32 n) {
    j += std::string(first ? "" : ",") + "{\"id\":" + std::to_string(id) + ",\"uuid\":\"" + ids::Format(U(n)) + "\"}";
    first = false;
  };
  // (ids below the official ones' end stay the official items': a "like" of those names the official UUID)
  for (const auto& t : kTables)
    for (u32 i = 0; i < t.count; ++i) add(IdOfWeapon(t.first + i), t.first + i);
  add(1651 + 150, 900);
  j += "]}";
  ids::Inputs in;
  in.packages.push_back(ids::ReadPackage(130, "Mods", nullptr, &j));
  const auto table = ids::Build(in);
  std::vector<items::PackageItems> files;
  for (const auto& p : packs) {
    std::string t = "{\"version\":1,\"items\":[";
    for (size_t i = 0; i < p.items.size(); ++i)
      t += std::string(i ? "," : "") + "{\"uuid\":\"" + ids::Format(U(p.items[i].index)) +
           "\",\"weapon_art\":" + p.items[i].art + "}";
    t += "]}";
    files.push_back(items::ReadItems(p.number, "p" + std::to_string(p.number), &t));
  }
  auto out = items::Build(files, *table);
  items::Publish(out);
  return out;
}

std::string LikeOfficial(u32 index) {
  return "{\"like\":\"" + ids::Format(ids::OfficialUuid(ids::Kind::Item, IdOfWeapon(index))) + "\"}";
}

bool FakeRunUuid(uint32_t run, Uuid* out) {
  if (run != kModChar && run != kModCharPlain) return false;
  *out = U(1000 + run);
  return true;
}

std::vector<std::string> g_said;

constexpr u32 kCharacters[] = {2, 6, 10, kModChar, kModCharPlain, 9, 1, 16};

// ---- tests ----

void TestPathOf() {
  std::string p, why;
  CHECK(wf::PathOf("DLC05", "wp/p_1a2b3c4d.opd", &p, &why) && p == "DLC05:data/opd/weapon/wp/p_1a2b3c4d.opd");
  CHECK(wf::PathOf("DLC05", std::string(31, 'a') + ".opd", &p, &why));
  CHECK(!wf::PathOf("DLC05", std::string(32, 'a') + ".opd", &p, &why));
  CHECK(!wf::PathOf("DLC05", ".opd", &p, &why));
  // "DLC05:data/opd/weapon/" is 22 characters, "/a.opd" 6: the folder may have 96
  CHECK(wf::PathOf("DLC05", std::string(96, 'd') + "/a.opd", &p, &why) && p.size() == wf::kMaxPath);
  CHECK(!wf::PathOf("DLC05", std::string(97, 'd') + "/a.opd", &p, &why));
  CHECK(wf::PathOf("DLC05", "wp/p_x_arc.opd", &p, &why));
  CHECK(!wf::PathOf("DLC05", "my_arcs/p_x.opd", &p, &why));
  CHECK(!wf::PathOf("DLC05", "wp/_arc.opd", &p, &why));
  std::printf("paths: ok\n");
}

// The ports against the originals: the same loads, calls and bytes.
void EqualOriginal(const char* what, u32 index, u32 character, u32 as) {
  World gen, port;
  Run(gen, true, index, as);
  Run(port, false, index, character);
  Same(port.loads, gen.loads, what, index, character);
  EXPECT(port.log == gen.log, "%s, weapon %u, character %u: the calls differ", what, index, character);
  const u32 d = GuestMem::FirstDiff(gen.m, port.m, kStack, kStackSize);
  EXPECT(!d, "%s, weapon %u, character %u: the stack differs at %08X", what, index, character, d);
}

void TestNoEntry(const char* what) {
  for (u32 index : {0u, 1u, 7u, 19u, 20u, 21u, 509u, 600u})
    for (u32 c : AllIds()) EqualOriginal(what, index, c, SlotIdOf(c));
}

void TestFiles() {
  const Paths three = {"wp/p_1a2b3c4d.opd", "wp/p_1a2b3c4e.opd", "x/y/z.opd"};
  const std::string longest = std::string(96, 'd') + "/a.opd", name31 = std::string(31, 'n') + ".opd";
  auto t = Publish({{130,
                     {{500, Files(three)},
                      {501, Files({longest, name31})},
                      {502, Files({"d" + longest, "wp/ok.opd", "n" + name31})},
                      {503, Files({"wp/a.opd", "wp/b.opd", "wp/c.opd", "wp/d.opd"})}}},
                    {131, {{504, Files({"wp/other.opd"})}, {505, "{\"like\":\"" + ids::Format(U(500)) + "\"}"}}},
                    {140, {{506, Files({"wp/closed.opd"})}}}});
  CHECK(t->ItemCount() == 7);
  const std::string d = "DLC05:data/opd/weapon/";
  for (u32 c : kCharacters) {
    Same(Load(false, 500, c), {d + three[0], d + three[1], d + three[2]}, "files", 500, c);
    Same(Load(false, 501, c), {d + longest, d + name31}, "longest", 501, c);
    Same(Load(false, 502, c), {d + "wp/ok.opd"}, "too long", 502, c);
    Same(Load(false, 503, c), {d + "wp/a.opd", d + "wp/b.opd", d + "wp/c.opd", d + "wp/d.opd"}, "four", 503, c);
    // the row is in package 130 (DLC05), the files are in the package that declared them
    Same(Load(false, 504, c), {"DLC06:data/opd/weapon/wp/other.opd"}, "another package", 504, c);
    // a "like" of a weapon with files of its own: its files, from its package
    Same(Load(false, 505, c), {d + three[0], d + three[1], d + three[2]}, "like files", 505, c);
    Same(Load(false, 506, c), {}, "package not open", 506, c);
  }
  size_t lines = 0;
  for (const auto& l : g_said) lines += l.find("is not drawn") != std::string::npos;
  EXPECT(lines == 3, "%zu log lines for the 3 files left out (once each)", lines);
  TestNoEntry("unlisted");

  // Julius's whip art
  World w;
  u32 package = 0;
  std::string file, path;
  CHECK(wf::FirstFile(w.m.base(), IdOfWeapon(500), &package, &file, &path) && package == 130 &&
        file == "data/opd/weapon/wp/p_1a2b3c4d.opd" && path == d + three[0]);
  CHECK(wf::FirstFile(w.m.base(), IdOfWeapon(504), &package, &file, &path) && package == 131 &&
        path == "DLC06:data/opd/weapon/wp/other.opd");
  CHECK(!wf::FirstFile(w.m.base(), IdOfWeapon(506), &package, &file, &path));
  CHECK(!wf::FirstFile(w.m.base(), IdOfWeapon(7), &package, &file, &path));
  CHECK(!wf::FirstFile(w.m.base(), 0, &package, &file, &path));

  // a player's row of the package table (its +2344)
  for (const auto& [row, number] : {std::pair<u32, u32>{0, 3}, {1, 130}, {2, 131}})
    CHECK(wf::PackageAt(w.m.base(), row, &package) && package == number);
  package = 7;
  CHECK(!wf::PackageAt(w.m.base(), 3, &package) && !wf::PackageAt(w.m.base(), 0xFFFFFFFF, &package) && package == 7);
  w.m.W32(kPackageTable, 0);
  CHECK(!wf::PackageAt(w.m.base(), 0, &package));
  std::printf("files: ok\n");
}

void TestLike() {
  // 500 like a base weapon with category 14, 501 one with another, 502 a DLC's, 503 a soul, 504 itself a "like"'s like
  auto t = Publish({{130,
                     {{500, LikeOfficial(7)},
                      {501, LikeOfficial(8)},
                      {502, LikeOfficial(21)},
                      {503, "{\"like\":\"" + ids::Format(U(900)) + "\"}"},
                      {504, Like(500)}}}});
  CHECK(t->ItemCount() == 4);  // (504: one step only, dropped)
  const u32 like[] = {7, 8, 21};
  for (u32 i = 0; i < 3; ++i)
    for (u32 c : AllIds()) {
      const u32 as = SlotIdOf(c);
      World gen, port;
      Run(gen, true, like[i], as);
      Run(port, false, 500 + i, c);
      Same(port.loads, gen.loads, "like", 500 + i, c);
      EXPECT(port.log == gen.log, "like, weapon %u, character %u: the calls differ", 500 + i, c);
    }
  // what those paths are, by hand
  const std::string w = "data/opd/weapon/";
  Same(Load(false, 500, 2), {w + "ar/P_ARSH38.OPD", w + "ar/P_ARSH39.OPD", w + "ar/P_ARSH3A.OPD"}, "by hand", 500, 2);
  Same(Load(false, 501, 2), {w + "ar/P_ARSW40.OPD", w + "ar/P_ARSW41.OPD", w + "ar/P_ARSW42.OPD"}, "by hand", 501, 2);
  Same(Load(false, 500, 6), {w + "wp/p_rap38.opd", w + "wp/p_rap39.opd", w + "wp/p_rap3a.opd"}, "by hand", 500, 6);
  Same(Load(false, 500, 10), {w + "wp/p_wp38.opd", w + "wp/p_wp39.opd", w + "wp/p_wp3a.opd"}, "by hand", 500, 10);
  Same(Load(false, 502, 5), {"DLC01:" + w + "wp/p_wpa8.opd", "DLC01:" + w + "wp/p_wpa9.opd"}, "by hand", 502, 5);
  Same(Load(false, 500, kModChar), Load(true, 7, 3), "by hand", 500, kModChar);
  std::printf("like: ok\n");
}

// ---- looks ----

void TestLooks() {
  namespace lf = looks_fakes;
  namespace lk = hod::chars::looks;
  constexpr u32 kCharTable = kObjs + 0x9000, kList = kObjs + 0x9100, kOther = 0x00040006, kPaths = kObjs + 0xA000;
  const std::string w = "data/opd/weapon/wp/", own = "data/opd/player/l/";
  auto load = [&](u32 index, u32 character, u32 owner, std::vector<std::string>* log = nullptr) {
    World x;
    x.m.W32(0x8291D968, kCharTable);
    x.m.W32(kCharTable + 20, kList);
    x.m.W32(kList + 4, kHandle);  // slot 1, and slot 2 another player
    x.m.W32(kList + 8, kOther);
    x.m.W32(kWeapon + 392, owner);
    x.m.W32(kHandles + ((owner & 0xFFFF) << 4), owner);
    x.m.W32(kHandles + ((owner & 0xFFFF) << 4) + 4, kOwner);
    if (lf::g_path_at) lf::PathsAt(kPaths);
    Run(x, false, index, character);
    if (log) *log = x.log;
    return x.loads;
  };
  lf::PathsAt(kPaths);
  std::vector<std::string> stock_log, log;
  const Paths stock = load(7, 10, kHandle, &stock_log);
  Same(stock, {w + "p_wp38.opd", w + "p_wp39.opd", w + "p_wp3a.opd"}, "no look", 7, 10);
  lk::Look l = lf::Make(1, 10, 3);
  l.effects = {{w + "p_wp39.opd", own + "w39.opd"}, {w + "p_wpa8.opd", own + "wa8.opd"},
               {"data/opd/weapon/ar/p_arsh38.opd", own + "s38.opd"}};
  lk::SetPlayer(1, std::make_shared<const lk::Look>(l));
  Same(load(7, 10, kHandle), {stock[0], "package03:" + own + "w39.opd", stock[2]}, "look", 7, 10);
  Same(load(6, 10, kHandle), Load(false, 6, 10), "look, a weapon it has no copy of", 6, 10);
  CHECK(Load(false, 7, 2)[0] == "data/opd/weapon/ar/P_ARSW38.OPD" || Load(false, 7, 2)[0] == "data/opd/weapon/ar/P_ARSH38.OPD");
  if (Load(false, 7, 2)[0] == "data/opd/weapon/ar/P_ARSH38.OPD")  // the game's name in capitals
    CHECK(load(7, 2, kHandle)[0] == "package03:" + own + "s38.opd");
  Same(load(21, 10, kHandle), Load(false, 21, 10), "a package's own file of that name", 21, 10);
  CHECK(Load(false, 21, 10)[0] == "DLC01:" + w + "p_wpa8.opd");
  Same(load(7, 10, kOther, &log), stock, "another player", 7, 10);
  // a custom palette: the weapon file that follows the costume, and no package's own file of that name
  lk::Look custom = lf::Make(2, 10, 3);
  custom.uuid = lf::CustomN(5), custom.runtime = true;
  lk::SetPlayer(1, std::make_shared<const lk::Look>(custom));
  Same(load(7, 10, kHandle), {stock[0], "package01:weapons/p_wp39.opd", stock[2]}, "a palette", 7, 10);
  lf::g_follows = "p_wpa8.opd";
  Same(load(7, 10, kHandle), stock, "a palette, a weapon with colors of its own", 7, 10);
  Same(load(21, 10, kHandle), Load(false, 21, 10), "a palette, a package's own file", 21, 10);
  lk::SetPlayer(1, std::make_shared<const lk::Look>(l));
  lf::g_path_at = 0;  // no guest path can be made: the game's own file
  Same(load(7, 10, kHandle, &log), stock, "look, no path", 7, 10);
  CHECK(log == stock_log);
  lf::Reset();
  Same(load(7, 10, kHandle, &log), stock, "the look is gone", 7, 10);
  CHECK(log == stock_log);
  std::printf("looks: ok\n");
}

std::string Opd(u32 frames, u32 anims) {
  std::string d(0x24 + 5 * 8 + 4, '\0');
  const auto put16 = [&d](size_t at, u32 v) {
    d[at] = static_cast<char>(v >> 8);
    d[at + 1] = static_cast<char>(v);
  };
  put16(0x18, 5);
  put16(0x24 + 8 * 3 + 2, 0x4C);
  put16(0x24 + 8 * 4 + 2, 0x4E);
  put16(0x4C, frames);
  put16(0x4E, anims);
  return d;
}

void TestWhip() {
  CHECK(wf::DrawsAsWhip(Opd(2, 9)) && wf::DrawsAsWhip(Opd(300, 40)));
  CHECK(!wf::DrawsAsWhip(Opd(1, 9)) && !wf::DrawsAsWhip(Opd(2, 8)) && !wf::DrawsAsWhip(""));
  const std::string cut = Opd(2, 9);
  for (size_t n = 0; n < cut.size(); ++n) CHECK(!wf::DrawsAsWhip(cut.substr(0, n)));
  std::printf("whip: ok\n");
}

}  // namespace

int main() {
  gen_harness::g_resolve = &Resolve;
  wf::SetLog([](const std::string& l) { g_said.push_back(l); });
  ws::SetMap({{U(1000 + kModChar), 3}});
  ws::SetResolver(&FakeRunUuid);
  TestPathOf();
  TestNoEntry("no table");
  TestFiles();
  TestLike();
  TestLooks();
  TestWhip();
  std::printf(g_fail ? "test_weapon_files: %d FAILED\n" : "test_weapon_files: ok\n", g_fail);
  return g_fail ? 1 : 0;
}
