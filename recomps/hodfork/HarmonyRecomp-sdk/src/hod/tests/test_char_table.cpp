// openhod: the character table's builder (sub_8245BFA8; src/hod/ports/char_table.cpp, src/hod/chars/charpack.h; row
// T-recomp-fork-mod-packages-unlimited), offline:
// - the copy-port against the generated original (gen/char_table.inc) on two fake guest memories set up the same way:
//   the base game with the official packages, with packages of one .def, and an official package with several. Every
//   game function they call is a fake that logs its name, arguments and return address; both runs must make the same
//   calls and leave the same bytes everywhere (records, heap, stack);
// - the port's own work: packages with 2 and 100 .def files, shared images, odd orders, a missing image, one this build
//   can't run, names inside other names, several entries in one .def, broken files; no buffer read after its free, none
//   leaked;
// - the DLC check's judgement of a package (Judge).
#include "gen_harness.h"

#include <algorithm>
#include <map>
#include <set>
#include <string>
#include <vector>

#include "../chars/charpack.h"
#include "../chars/declindex.h"

#define DECL(n) extern "C" REX_FUNC(n);
DECL(__savegprlr_14) DECL(__restgprlr_14) DECL(sub_82223348) DECL(sub_82249098) DECL(sub_822492F8) DECL(sub_8224E350)
DECL(sub_82371AF8) DECL(sub_8245D4A8) DECL(sub_8245D8D0) DECL(sub_8245F988) DECL(sub_824602B0) DECL(sub_8259C750)
DECL(sub_8259C830) DECL(sub_825FC4B0) DECL(sub_825FC588) DECL(sub_82656D08) DECL(sub_82656D98) DECL(sub_82656DF0)
DECL(sub_82755C60) DECL(sub_82755CD0) DECL(sub_82755D90)
#undef DECL

#include "gen/char_table.inc"

extern "C" REX_FUNC(openhod_charpack_sub_8245BFA8);  // the port (built with HOD_PORT_TEST)

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace pack = hod::chars::pack;
using hod::ids::Uuid;

namespace {

#define CHECK(c) EXPECT(c, "%s", #c)

constexpr u32 kTableGlobal = 0x8291D968, kPkgGlobal = 0x8291D9D4, kHeapRec = 0x828F5778;
constexpr u32 kTable = 0x41000000, kGameData = 0x41001000, kPkg = 0x41002000, kObjSize = 0x10000;
constexpr u32 kPaths = 0x42000000, kPathsSize = 0x100000;  // the packages' file lists and their path strings
constexpr u32 kHeap = 0x44000000, kHeapSize = 0x4000000;
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000;
constexpr u32 kRec = 808;
constexpr u32 kNoRecordId = 0xDEAD;  // (the fake record maker answers 0 for it)

struct Entry {
  u32 id;
  std::string module;
  u8 items = 0;
};
std::vector<u8> DefFile(const std::vector<Entry>& entries) {
  std::vector<u8> b;
  const auto u32be = [&b](u32 v) {
    for (int s = 24; s >= 0; s -= 8) b.push_back(static_cast<u8>(v >> s));
  };
  u32be(static_cast<u32>(entries.size()));
  for (const Entry& e : entries) {
    const size_t at = b.size();
    u32be(e.id);
    b.resize(at + (e.items + 35u) * 4, static_cast<u8>(e.id * 7 + 1));
    std::memset(&b[at + 104], 0, 16);
    std::memcpy(&b[at + 104], e.module.data(), std::min<size_t>(e.module.size(), 16));
    b[at + 137] = e.items;
  }
  return b;
}

struct Package {
  u32 number;
  std::vector<std::string> files;  // (in listing order, without the drive)
  std::map<std::string, std::vector<u8>> defs;
  u32 flags = 1;
};

struct Call {
  std::string fn, text;
  u32 a, b, c, lr;
  bool operator==(const Call& o) const {
    return fn == o.fn && text == o.text && a == o.a && b == o.b && c == o.c && lr == o.lr;
  }
};

struct World {
  GuestMem m;
  std::vector<Call> log;
  std::map<u32, u32> live;  // heap: address -> size
  u32 next = kHeap, paths = kPaths;
  std::map<std::string, std::vector<u8>> files;
  std::vector<std::string> base_dlls;
  size_t find_at = 0;
  int bad_free = 0;

  World() {
    m.Map(0, 0x10000);  // (the stock code reads a null def list: a package with a .dll and no .def)
    m.Map(0x82000000, 0x980000);
    m.Map(kTable, kObjSize);
    m.Map(kPaths, kPathsSize);
    m.Map(kHeap, kHeapSize);
    m.Map(kStack, kStackSize);
    Text(0x821E9280, "game:\\data\\player\\player.def");
    Text(0x821E92A8, "game:\\data\\player\\*.dll");
    Text(0x821E92C4, "\\");
    Text(0x821E92C8, "data/player/");
    Text(0x821E92D8, ".def");
    Text(0x821E17EC, ".dll");
    m.W32(kTableGlobal, kTable);
    m.W32(kPkgGlobal, kPkg);
    m.W32(kHeapRec + 44, 0x828F7000);
    files["game:\\data\\player\\player.def"] =
        DefFile({{1, "Alucard", 3}, {2, "Jonathan"}, {3, "Soma", 1}, {4, "Shanoa"}, {5, "Charlotte"}, {16, "AxeArmor"}});
    base_dlls = {"dllAlucard.dll", "dllAxeArmor.dll", "dllCharlotte.dll", "dllJonathan.dll", "dllShanoa.dll", "dllSoma.dll"};
  }
  void Text(u32 a, const std::string& s) { std::memcpy(m.base() + a, s.c_str(), s.size() + 1); }
  std::string Str(u32 a) const { return reinterpret_cast<const char*>(m.base() + a); }
  std::string GuestString(u32 s) const { return Str(m.R32(s + 24) < 16 ? s + 4 : m.R32(s + 4)); }
  u32 Alloc(u32 size) {
    const u32 a = next;
    next += (size + 31u) & ~15u;
    if (next > kHeap + kHeapSize) std::abort();
    live[a] = size;
    std::memset(m.base() + a, 0xCD, size);
    return a;
  }
  void Free(u32 a) {
    const auto it = live.find(a);
    if (it == live.end()) {
      ++bad_free;
      return;
    }
    std::memset(m.base() + a, 0xDD, it->second);  // (a read after the free finds no valid entry)
    live.erase(it);
  }
  void Packages(const std::vector<Package>& ps) {
    const u32 entries = kPkg + 0x100;
    m.W32(kPkg + 4, entries);
    m.W32(kPkg + 8, entries + 36 * static_cast<u32>(ps.size()));
    for (size_t i = 0; i < ps.size(); ++i) {
      const Package& p = ps[i];
      const u32 e = entries + 36 * static_cast<u32>(i);
      char drive[16];
      std::snprintf(drive, sizeof drive, "DLC%02zu", i);
      m.W32(e + 8, p.flags);
      m.W32(e + 32, p.number);
      const u32 list = paths;
      paths += 28 * static_cast<u32>(p.files.size());
      m.W32(e + 20, list);
      m.W32(e + 24, paths);
      for (size_t f = 0; f < p.files.size(); ++f) {
        const std::string path = std::string(drive) + ":" + p.files[f];
        const u32 s = list + 28 * static_cast<u32>(f);
        m.W32(s + 20, static_cast<u32>(path.size()));
        if (path.size() < 16) {
          m.W32(s + 24, 15);
          Text(s + 4, path);
        } else {
          m.W32(s + 24, static_cast<u32>(path.size()));
          m.W32(s + 4, paths);
          Text(paths, path);
          paths += (static_cast<u32>(path.size()) + 4) & ~3u;
        }
        if (const auto d = p.defs.find(p.files[f]); d != p.defs.end()) files[path] = d->second;
      }
    }
  }
};
World* g_w = nullptr;

void Log(const char* fn, PPCContext& c, std::string text = {}) {
  g_w->log.push_back({fn, std::move(text), c.r3.u32, c.r4.u32, c.r5.u32, static_cast<u32>(c.lr)});
}
// (what a real callee may leave in the volatile registers)
void Return(PPCContext& c, u32 r3) {
  c.r3.u64 = r3;
  c.r0.u64 = c.r4.u64 = c.r5.u64 = c.r6.u64 = c.r7.u64 = c.r8.u64 = c.r9.u64 = c.r10.u64 = c.r11.u64 = c.r12.u64 =
      0xBADBAD00u;
}

struct Rec {
  u32 id, position, package;
  std::string path;
  std::string module;
};
std::vector<Rec> Records(const World& w) {
  std::vector<Rec> out;
  for (u32 a = w.m.R32(kTable + 4); a != w.m.R32(kTable + 8); a += kRec)
    out.push_back({w.m.R32(a), w.m.R32(a + 648), w.m.R32(a + 664), w.Str(a + 5), w.Str(a + 728)});
  return out;
}

void Run(World& w, PPCFunc* fn) {
  g_w = &w;
  PPCContext c = NewContext(kStack + kStackSize - 0x1000);
  fn(c, w.m.base());
  EXPECT(w.bad_free == 0, "%d bad frees", w.bad_free);
  // (left on the heap: the records' vector and each record's model object)
  EXPECT(w.live.size() == 1 + Records(w).size(), "heap: %zu blocks for %zu records", w.live.size(), Records(w).size());
  EXPECT(w.m.R32(kGameData + 60) == Records(w).size() - 1, "the list count");
}

std::vector<std::string> g_lines;
void TakeLine(const std::string& l) { g_lines.push_back(l); }
bool Said(const std::string& part) {
  for (const auto& l : g_lines)
    if (l.find(part) != std::string::npos) return true;
  return false;
}

// ---- the port against the original ----

void Same(const char* what, const std::vector<Package>& ps) {
  World a, b;
  a.Packages(ps);
  b.Packages(ps);
  Run(a, &gen_sub_8245BFA8);
  Run(b, &openhod_charpack_sub_8245BFA8);
  EXPECT(a.log == b.log, "%s: the calls differ (%zu, %zu)", what, a.log.size(), b.log.size());
  for (auto [at, size] : {std::pair{0x82000000u, 0x980000u}, {kTable, kObjSize}, {kPaths, kPathsSize},
                          {kHeap, kHeapSize}, {kStack, kStackSize}}) {
    const u32 d = GuestMem::FirstDiff(a.m, b.m, at, size);
    EXPECT(d == 0, "%s: memory differs at %08X", what, d);
  }
  std::printf("%s: %zu calls and all bytes as the original's, %zu records\n", what, a.log.size(), Records(a).size());
}

Package One(u32 number, const std::string& dll, const std::string& def, const std::vector<Entry>& e) {
  return {number, {"data/menu/x.dds", "data/player/" + dll, "data/player/" + def}, {{"data/player/" + def, DefFile(e)}}};
}

// The 13 official packages in the order of a real content folder, with their own player files.
std::vector<Package> Official() {
  return {One(15, "dllSimon.dll", "player_simon.def", {{10, "Simon", 2}}),
          {1, {"data/stage/a.dat"}, {}},
          One(16, "dllFuma.dll", "player_fuma.def", {{11, "Fuma"}}),
          One(11, "dllJulius.dll", "player_julius.def", {{6, "Julius", 5}}),
          One(13, "dllRichter.dll", "player_richter.def", {{8, "Richter"}}),
          One(12, "dllMaria.dll", "player_maria.def", {{9, "Maria"}}),
          {3, {"data/sound/b.xwb"}, {}},
          One(14, "dllYoko.dll", "player_yoko.def", {{7, "Yoko", 1}}),
          {2, {"data/enemy/EnemyParam02.dat", "dll/enemy/dll_x.dll"}, {}},
          {4, {"data/stage/c.dat"}, {}},
          {7, {"data/stage/d.dat"}, {}},
          {29, {}, {}},
          {28, {"data/sound/e.xwb"}, {}}};
}

void TestSame() {
  Same("no package", {});
  Same("official packages", Official());
  auto ps = Official();
  ps.push_back(One(40, "dllHsimon.dll", "player_cA.def", {{14, "Hsimon", 4}}));
  ps.push_back(One(41, "dllHsimon.dll", "player_cB.def", {{14, "Hsimon"}}));
  Same("official and one-def mod packages", ps);
  // one .def, everything else unusual: several entries (one record, as in the game), several images, an image no entry
  // names, an entry the record maker refuses, an empty .def, a .def that can't be read
  auto p = One(50, "dllHyoko.dll", "x.def", {{12, "Hmaria"}, {13, "Hyoko"}, {14, "Hsimon"}});
  p.files.insert(p.files.begin(), {"data/player/dllOther.dll", "data/player/dllHmaria.dll"});
  Same("one .def, three entries, three images", {p, One(51, "dllA.dll", "a.def", {{12, "A"}})});
  Same("one .def, no image", {One(52, "dllB.dll", "a.def", {{12, "A"}}), One(51, "dllA.dll", "a.def", {{12, "A"}})});
  Same("a name inside another", {One(53, "dllHsimon2.dll", "a.def", {{12, "Hsimon"}})});
  Same("a refused record", {One(54, "dllA.dll", "a.def", {{kNoRecordId, "A"}}), One(51, "dllB.dll", "b.def", {{12, "B"}})});
  Same("an empty .def", {One(55, "dllA.dll", "a.def", {})});
  auto gone = One(56, "dllA.dll", "a.def", {});
  gone.defs.clear();
  Same("an unreadable .def", {gone, One(51, "dllB.dll", "b.def", {{12, "B"}})});
  Same("no directory flag", {{57, {"data/player/dllA.dll", "data/player/a.def"}, {}, 2}});
  // an official package keeps the game's rule whatever it holds
  Package off{15,
              {"data/player/dllA.dll", "data/player/dllB.dll", "data/player/a.def", "data/player/b.def"},
              {{"data/player/a.def", DefFile({{12, "A"}})}, {"data/player/b.def", DefFile({{13, "B"}})}}};
  Same("an official package with two .def files", {off});
}

// ---- several characters in one package ----

std::vector<Rec> Table(const std::vector<Package>& ps, PPCFunc* fn = &openhod_charpack_sub_8245BFA8) {
  World w;
  w.Packages(ps);
  Run(w, fn);
  std::vector<Rec> out;
  for (const Rec& r : Records(w))
    if (r.package) out.push_back(r);  // (the base game's have package 0)
  EXPECT(Records(w).size() - out.size() == 6, "the base game's characters");
  return out;
}

void TestTwo() {
  const Package p{60,
                  {"data/player/dllHsimon.dll", "data/player/dllHyoko.dll", "data/player/a.def", "data/player/b.def"},
                  {{"data/player/a.def", DefFile({{20, "Hyoko", 3}})}, {"data/player/b.def", DefFile({{21, "Hsimon"}})}}};
  const auto before = Table({p}, &gen_sub_8245BFA8);
  CHECK(before.size() == 1);  // (what the game's own code makes of it)
  const auto r = Table({One(61, "dllQ.dll", "q.def", {{19, "Q"}}), p, One(62, "dllZ.dll", "z.def", {{22, "Z"}})});
  CHECK(r.size() == 4);
  if (r.size() != 4) return;
  CHECK(r[0].id == 19 && r[0].package == 61 && r[0].position == 0);
  CHECK(r[1].id == 20 && r[1].package == 60 && r[1].position == 1 && r[1].path == "DLC01:data/player/dllHyoko.dll");
  CHECK(r[2].id == 21 && r[2].package == 60 && r[2].position == 1 && r[2].path == "DLC01:data/player/dllHsimon.dll");
  CHECK(r[3].id == 22 && r[3].package == 62 && r[3].position == 2);
  std::printf("2 defs in one package: ok\n");
}

void TestHundred() {
  static const char* const kImages[] = {"Halucard", "Haxearmor", "Hcharlotte", "Hfuma",   "Hjonathan", "Hjulius",
                                        "Hmaria",   "Hrichter",  "Hshanoa",    "Hsimon",  "Hsoma",     "Hyoko"};
  Package p{60, {}, {}};
  // the .def files in an order of their own, the images between them
  for (u32 i = 0; i < 100; ++i) {
    const u32 k = i * 37 % 100;
    const std::string def = "data/player/player_c" + std::to_string(k) + ".def";
    p.files.push_back(def);
    p.files.push_back("data/opd/player/c/p_c" + std::to_string(k) + ".opd");
    p.defs[def] = DefFile({{32 + k, kImages[k % 12], static_cast<u8>(k % 9)}});
    if (i % 8 == 7 && i / 8 < 12) p.files.push_back(std::string("data/player/dll") + kImages[11 - i / 8] + ".dll");
  }
  auto ps = Official();
  ps.insert(ps.begin() + 4, p);
  ps.push_back({63, {"data/player/dllLone.dll"}, {}});  // (a package with an image and no .def, after it)
  const auto r = Table(ps);
  CHECK(r.size() == 106);  // (100 and the 6 official DLC characters)
  std::set<u32> ids;
  for (const Rec& x : r) {
    if (x.package != 60) continue;
    ids.insert(x.id);
    const std::string want = kImages[(x.id - 32) % 12];
    EXPECT(x.module == want && x.path == "DLC04:data/player/dll" + want + ".dll" && x.position == 4, "character %u: %s on %s",
           x.id, x.module.c_str(), x.path.c_str());
  }
  CHECK(ids.size() == 100 && *ids.begin() == 32 && *ids.rbegin() == 131);
  for (const Package& o : Official()) {
    const bool has = !o.defs.empty();
    CHECK(std::count_if(r.begin(), r.end(), [&](const Rec& x) { return x.package == o.number; }) == (has ? 1 : 0));
  }
  std::printf("100 defs on 12 images in one package, with the official ones: ok\n");
}

void TestOdd() {
  g_lines.clear();
  // names inside other names, the longer one listed first; a name with no file of its own takes the game's rule
  Package names{60,
                {"data/player/dllHsimon2.dll", "data/player/dllHsimon.dll", "data/player/dllCAB12.dll", "data/player/a.def",
                 "data/player/b.def", "data/player/c.def"},
                {{"data/player/a.def", DefFile({{20, "Hsimon"}})},
                 {"data/player/b.def", DefFile({{21, "Hsimon2"}})},
                 {"data/player/c.def", DefFile({{22, "AB1"}})}}};
  auto r = Table({names});
  CHECK(r.size() == 3 && r[0].path == "DLC00:data/player/dllHsimon.dll" && r[1].path == "DLC00:data/player/dllHsimon2.dll" &&
        r[2].path == "DLC00:data/player/dllCAB12.dll");
  CHECK(g_lines.size() == 1 && Said("no dllAB1.dll"));
  // a missing image (its character alone), an empty name, several entries in one .def, a refused record, a .def that
  // can't be read, one cut short, one with a count that isn't true
  Package odd{60,
              {"data/player/a.def", "data/player/b.def", "data/player/c.def", "data/player/d.def", "data/player/e.def",
               "data/player/f.def", "data/player/g.def", "data/player/dllA.dll", "data/player/dllB.dll"},
              {{"data/player/a.def", DefFile({{20, "Gone"}})},
               {"data/player/b.def", DefFile({{21, ""}, {22, "b"}})},
               {"data/player/c.def", DefFile({{23, "B", 7}, {24, "Gone"}, {25, "A", 2}, {26, "B"}})},
               {"data/player/d.def", DefFile({{kNoRecordId, "A"}, {27, "A"}})},
               {"data/player/f.def", DefFile({{28, "A", 1}, {29, "B"}})},
               {"data/player/g.def", {0xFF, 0xFF, 0xFF, 0xFF}}}};
  odd.defs["data/player/f.def"].resize(4 + 144 + 100);
  g_lines.clear();
  r = Table({odd, One(61, "dllZ.dll", "z.def", {{30, "Z"}})});
  std::vector<u32> ids;
  for (const Rec& x : r) ids.push_back(x.id);
  CHECK((ids == std::vector<u32>{23, 25, 26, 27, 28, 30}));
  CHECK(Said("a.def: no player module for \"Gone\"") && Said("b.def: no player module for \"\"") &&
        Said("b.def: no player module for \"b\"") && Said("c.def: no player module for \"Gone\"") &&
        Said("d.def: the game made no record") && Said("e.def can't be read") && Said("f.def ends inside entry 2") &&
        Said("g.def ends inside entry 1"));
  const size_t lines = g_lines.size();
  Table({odd});
  CHECK(g_lines.size() == lines);  // (each line once per run of the game)
  std::printf("odd packages: ok\n");
}

// A single .def with several entries: the game's one record, and a line that says so.
void TestSeveralInOne() {
  static std::vector<std::string> asked;
  asked.clear();
  pack::SetDefCount([](u32 package, const std::string& path) {
    asked.push_back(std::to_string(package) + " " + path);
    return package == 70 ? 3u : package == 71 ? 1u : 0u;
  });
  g_lines.clear();
  const std::vector<Package> ps = {One(70, "dllA.dll", "x.def", {{12, "A"}, {13, "A"}, {14, "A"}}),
                                   One(71, "dllA.dll", "y.def", {{15, "A"}}), One(72, "dllA.dll", "z.def", {{16, "A"}}),
                                   One(15, "dllA.dll", "o.def", {{17, "A"}, {18, "A"}})};
  const auto r = Table(ps), stock = Table(ps, &gen_sub_8245BFA8);
  CHECK(r.size() == stock.size() && r.size() == 4 && r[0].id == stock[0].id);
  CHECK(Said("x.def holds 3 characters: one is used") && g_lines.size() == 1);
  CHECK(asked == (std::vector<std::string>{"70 data/player/x.def", "71 data/player/y.def", "72 data/player/z.def"}));
  pack::SetDefCount(nullptr);
  std::printf("several characters in one .def: ok\n");
}

void TestDeclIndex() {
  using hod::chars::DeclIndex;
  using Found = DeclIndex::Found;
  const auto id = [](int n) {
    Uuid u{};
    u.b[0] = static_cast<uint8_t>(n), u.b[1] = static_cast<uint8_t>(n >> 8), u.b[15] = 1;
    return u;
  };
  DeclIndex x;
  Uuid u{};
  CHECK(x.Match("DLC00:data/player/a.def", &u) == Found::kNone);
  for (int i = 0; i < 5000; ++i) x.Add("data/player/c" + std::to_string(i) + ".def", "Pack", id(i));
  bool all = true;
  for (int i = 0; i < 5000; ++i)
    all = all && x.Match("E:\\Content\\DATA\\Player\\C" + std::to_string(i) + ".DEF", &u) == Found::kOne && u == id(i);
  CHECK(all);
  // a path part must match whole; a key with '/' in front; a key that is the whole path
  x.Clear();
  x.Add("/player/a.def", "One", id(1));
  CHECK(x.Match("data/player/a.def", &u) == Found::kOne && u == id(1));
  CHECK(x.Match("player/a.def", &u) == Found::kOne && x.Match("data/xplayer/a.def", &u) == Found::kNone);
  CHECK(x.Match("a.def", &u) == Found::kNone && x.Match("data/player/ba.def", &u) == Found::kNone);
  x.Add("", "One", id(9));
  CHECK(x.Match("", &u) == Found::kNone);
  // declared twice: the folder in the path decides
  x.Add("player/a.def", "Two", id(2));
  CHECK(x.Match("content/two/player/a.def", &u) == Found::kOne && u == id(2));
  CHECK(x.Match("content/three/player/a.def", &u) == Found::kSeveral);
  x.Add("a.def", "Two", id(3));
  CHECK(x.Match("content/two/player/a.def", &u) == Found::kSeveral);
  // the package's number decides (the game's own paths, "DLC60:data/...", name no folder): two mods with the same def path
  // are each their own, one mod in two packages is the same character in both, and a package with no declaration has none,
  // not another package's
  x.Clear();
  x.Add("data/player/player_cAAAA.def", "ModA", id(1), 60);
  x.Add("data/player/player_cAAAA.def", "ModB", id(2), 61);
  x.Add("data/player/player_cAAAA.def", "ModA again", id(1), 62);
  CHECK(x.Match("DLC01:data/player/player_cAAAA.def", &u, 60) == Found::kOne && u == id(1));
  const char* def = "DLC01:\\data\\player\\player_cAAAA.def";
  CHECK(x.Match(def, &u, 60) == Found::kOne && u == id(1));
  CHECK(x.Match(def, &u, 61) == Found::kOne && u == id(2));
  CHECK(x.Match(def, &u, 62) == Found::kOne && u == id(1));
  u = id(7);
  CHECK(x.Match(def, &u, 63) == Found::kNone && u == id(7));
  CHECK(x.Match(def, &u) == Found::kSeveral && u == id(7));
  // the same character twice, no number: still that character (its second record is refused later)
  x.Clear();
  x.Add("data/player/player_cAAAA.def", "ModA", id(1));
  x.Add("data/player/player_cAAAA.def", "ModA again", id(1));
  CHECK(x.Match(def, &u) == Found::kOne && u == id(1));
  std::printf("declarations by def path: ok\n");
}

void TestLeftOut() {
  Package p{60,
            {"data/player/dllHsimon.dll", "data/player/dllHsimon2.dll", "data/player/a.def", "data/player/b.def",
             "data/player/c.def"},
            {{"data/player/a.def", DefFile({{20, "Hsimon"}})},
             {"data/player/b.def", DefFile({{21, "Hsimon2"}})},
             {"data/player/c.def", DefFile({{22, "Hsimon"}})}}};
  pack::AddLeftOut(60, "data/player/dllhSIMON.dll");
  CHECK(pack::AnyLeftOut(60) && !pack::AnyLeftOut(61) && pack::LeftOut(60, "DLC09:data/player/dllHsimon.dll") &&
        !pack::LeftOut(60, "data/player/dllHsimon2.dll") && !pack::LeftOut(61, "data/player/dllHsimon.dll"));
  // the same file name in another folder of the package is another image
  CHECK(!pack::LeftOut(60, "DLC09:data/player/sub/dllHsimon.dll") && pack::LeftOut(60, "DLC09:data\\player\\dllHsimon.dll"));
  g_lines.clear();
  auto r = Table({p});
  CHECK(r.size() == 1 && r[0].id == 21);  // (never on the image whose name holds theirs)
  CHECK(Said("a.def: this build can't run DLC00:data/player/dllHsimon.dll") && Said("c.def: this build can't run"));
  // one .def in a package with an image left out: never the game's own code, which would take that image
  auto one = One(60, "dllHsimon.dll", "a.def", {{20, "Hsimon"}});
  one.files.push_back("data/player/dllOwn.dll");
  CHECK(Table({one}).empty());
  pack::ClearLeftOut();
  CHECK(!pack::AnyLeftOut(60) && Table({p}).size() == 3 && Table({one}).size() == 1);
  std::printf("images left out: ok\n");
}

// ---- the DLC check ----

void TestJudge() {
  using F = std::vector<pack::CodeFile>;
  auto v = pack::Judge(60, {});
  CHECK(v.enabled && v.left_out.empty());
  const F mixed = {{"data/player/dllHsimon.dll", true}, {"Data/Player/dllHyoko.dll", false}};
  v = pack::Judge(60, mixed);
  CHECK(v.enabled && v.missing.empty() && v.left_out == std::vector<std::string>{"Data/Player/dllHyoko.dll"});
  v = pack::Judge(15, mixed);  // official: the whole package, as before
  CHECK(!v.enabled && v.missing == "Data/Player/dllHyoko.dll" && v.left_out.empty());
  v = pack::Judge(0, mixed);  // no package number: the builder couldn't be told
  CHECK(!v.enabled && v.left_out.empty());
  v = pack::Judge(60, {{"data/player/dllA.dll", false}});  // its only image: off, as before
  CHECK(!v.enabled && v.missing == "data/player/dllA.dll");
  v = pack::Judge(60, {{"data/player/dllA.dll", true}, {"data/player/dllB.dll", false}, {"dll/enemy/dll_x.dll", false}});
  CHECK(!v.enabled && v.missing == "data/player/dllB.dll" && v.left_out.empty());
  v = pack::Judge(60, {{"data/player/dllA.dll", true}, {"data/player/sub/dllB.dll", false}});
  CHECK(!v.enabled);
  v = pack::Judge(60, {{"dll/enemy/dll_x.dll", true}, {"data/player/dllB.dll", false}});
  CHECK(!v.enabled);
  std::printf("the DLC check: ok\n");
}

}  // namespace

// ---- the fakes ----

extern "C" REX_FUNC(__savegprlr_14) {}
extern "C" REX_FUNC(__restgprlr_14) {}
extern "C" REX_FUNC(sub_82223348) { Return(ctx, kGameData); }
// std::string: from a C string, append (r4, r5 bytes), free
extern "C" REX_FUNC(sub_82249098) {
  const std::string s = g_w->Str(ctx.r4.u32);
  Log("string", ctx, s);
  const u32 at = ctx.r3.u32, buf = g_w->Alloc(256);
  g_w->m.W32(at + 4, buf);
  g_w->m.W32(at + 20, static_cast<u32>(s.size()));
  g_w->m.W32(at + 24, 255);
  g_w->Text(buf, s);
  Return(ctx, at);
}
extern "C" REX_FUNC(sub_822492F8) {
  Log("append", ctx);
  const u32 at = ctx.r3.u32, n = ctx.r5.u32, len = g_w->m.R32(at + 20), buf = g_w->m.R32(at + 4);
  std::memcpy(base + buf + len, base + ctx.r4.u32, n);
  base[buf + len + n] = 0;
  g_w->m.W32(at + 20, len + n);
  Return(ctx, at);
}
extern "C" REX_FUNC(sub_82371AF8) {
  Log("tidy", ctx);
  g_w->Free(g_w->m.R32(ctx.r3.u32 + 4));
  Return(ctx, 0);
}
extern "C" REX_FUNC(sub_8224E350) {  // find(r4, from r5, r6 bytes)
  const std::string s = g_w->GuestString(ctx.r3.u32);
  const std::string what(reinterpret_cast<char*>(base + ctx.r4.u32), ctx.r6.u32);
  Log("find", ctx, s + "|" + what);
  const size_t at = s.find(what, ctx.r5.u32);
  Return(ctx, at == std::string::npos ? 0xFFFFFFFFu : static_cast<u32>(at));
}
extern "C" REX_FUNC(sub_8245D4A8) {  // the record maker
  const u32 rec = ctx.r3.u32, def = ctx.r5.u32, id = g_w->m.R32(def);
  const std::string path = g_w->GuestString(ctx.r4.u32);
  Log("record", ctx, path + "|" + std::to_string(ctx.r6.u32) + "|" + std::to_string(ctx.r7.u32));
  if (id == kNoRecordId) return Return(ctx, 0);
  g_w->m.W32(rec, id);
  base[rec + 4] = static_cast<u8>(path.size());
  g_w->Text(rec + 5, path);
  std::memcpy(base + rec + 668, base + def + 4, 12);
  base[rec + 644] = static_cast<u8>(ctx.r6.u32);
  std::memcpy(base + rec + 728, base + def + 104, 16);
  base[rec + 744] = 0;
  g_w->m.W32(rec + 664, 0);
  g_w->m.W32(rec + 680, g_w->Alloc(188));
  g_w->m.W32(kTable + 16, g_w->m.R32(kTable + 16) | (id < 32 ? 1u << id : 0));
  Return(ctx, 1);
}
extern "C" REX_FUNC(sub_8245D8D0) {
  Log("clear", ctx);
  g_w->m.W32(kTable + 8, g_w->m.R32(kTable + 4));
  Return(ctx, 0);
}
extern "C" REX_FUNC(sub_8245F988) {  // push_back (it grows by half and moves)
  Log("push", ctx);
  GuestMem& m = g_w->m;
  const u32 b = m.R32(kTable + 4), e = m.R32(kTable + 8), cap = m.R32(kTable + 12);
  if (e == cap) {
    const u32 n = (e - b) / kRec, want = std::max(n + 1, n + n / 2), to = g_w->Alloc(want * kRec);
    std::memcpy(base + to, base + b, e - b);
    if (b) g_w->Free(b);
    m.W32(kTable + 4, to);
    m.W32(kTable + 8, to + n * kRec);
    m.W32(kTable + 12, to + want * kRec);
  }
  const u32 at = m.R32(kTable + 8);
  std::memcpy(base + at, base + ctx.r3.u32, kRec);
  m.W32(kTable + 8, at + kRec);
  Return(ctx, 0);
}
extern "C" REX_FUNC(sub_824602B0) {  // sort by id
  Log("sort", ctx);
  std::vector<std::vector<u8>> v;
  for (u32 a = ctx.r3.u32; a != ctx.r4.u32; a += kRec) v.emplace_back(base + a, base + a + kRec);
  std::stable_sort(v.begin(), v.end(), [](const auto& x, const auto& y) { return std::memcmp(x.data(), y.data(), 4) < 0; });
  u32 a = ctx.r3.u32;
  for (const auto& r : v) std::memcpy(base + a, r.data(), kRec), a += kRec;
  Return(ctx, 0);
}
static void FreeFile(u32 loader) {
  GuestMem& m = g_w->m;
  if (m.R32(loader + 16)) g_w->Free(m.R32(loader + 16));
  m.W32(loader + 16, 0);
}
extern "C" REX_FUNC(sub_8259C750) {  // the file loader (it frees the file it held)
  const std::string path = g_w->Str(ctx.r4.u32);
  Log("load", ctx, path);
  const u32 loader = ctx.r3.u32;
  FreeFile(loader);
  const auto it = g_w->files.find(path);
  if (it == g_w->files.end()) return Return(ctx, 0);
  const u32 buf = g_w->Alloc(static_cast<u32>(it->second.size()));
  std::memcpy(base + buf, it->second.data(), it->second.size());
  g_w->m.W32(loader + 4, static_cast<u32>(it->second.size()));
  g_w->m.W32(loader + 16, buf);
  Return(ctx, buf);
}
extern "C" REX_FUNC(sub_8259C830) {
  Log("unload", ctx);
  FreeFile(ctx.r3.u32);
  Return(ctx, 0);
}
extern "C" REX_FUNC(sub_825FC4B0) {
  Log("alloc", ctx);
  Return(ctx, g_w->Alloc(ctx.r4.u32));
}
extern "C" REX_FUNC(sub_825FC588) {
  Log("free", ctx);
  g_w->Free(ctx.r3.u32);
  Return(ctx, 0);
}
// the base game's data\player\*.dll (the file name at +44 of the find data)
static u32 NextFile(u32 data) {
  if (g_w->find_at >= g_w->base_dlls.size()) return 0;
  g_w->Text(data + 44, g_w->base_dlls[g_w->find_at++]);
  return 1;
}
extern "C" REX_FUNC(sub_82656D08) {
  Log("find first", ctx, g_w->Str(ctx.r3.u32));
  Return(ctx, NextFile(ctx.r4.u32) ? 0x55 : 0xFFFFFFFFu);
}
extern "C" REX_FUNC(sub_82656D98) {
  Log("find next", ctx);
  Return(ctx, NextFile(ctx.r4.u32));
}
extern "C" REX_FUNC(sub_82656DF0) {
  Log("find close", ctx);
  Return(ctx, 1);
}
extern "C" REX_FUNC(sub_82755C60) {  // strrchr
  const std::string s = g_w->Str(ctx.r3.u32);
  const size_t at = s.rfind(static_cast<char>(ctx.r4.u32));
  Return(ctx, at == std::string::npos ? 0 : ctx.r3.u32 + static_cast<u32>(at));
}
extern "C" REX_FUNC(sub_82755CD0) {  // strstr
  const std::string s = g_w->Str(ctx.r3.u32), what = g_w->Str(ctx.r4.u32);
  Log("search", ctx, s + "|" + what);
  const size_t at = s.find(what);
  Return(ctx, at == std::string::npos ? 0 : ctx.r3.u32 + static_cast<u32>(at));
}
extern "C" REX_FUNC(sub_82755D90) {  // strncpy
  for (u32 i = 0, end = 0; i < ctx.r5.u32; ++i) {
    end |= base[ctx.r4.u32 + i] == 0;
    base[ctx.r3.u32 + i] = end ? 0 : base[ctx.r4.u32 + i];
  }
  Return(ctx, ctx.r3.u32);
}

int main() {
  pack::SetLog(&TakeLine);
  TestSame();
  CHECK(g_lines.empty());
  TestTwo();
  TestHundred();
  TestOdd();
  TestLeftOut();
  TestSeveralInOne();
  TestDeclIndex();
  TestJudge();
  if (g_fail) std::printf("test_char_table: %d FAILED\n", g_fail);
  else std::printf("test_char_table: OK\n");
  return g_fail ? 1 : 0;
}
