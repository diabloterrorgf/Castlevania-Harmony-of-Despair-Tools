// openhod: enemy records past a package's 10 places (enemyrec.h; OPENHOD_LIMITS.md E1): the allocator, and the record
// loader's copy-port (ports/enemyrec_loader.cpp) against the game's generated original (gen/enemyrec.inc).
//
// Equivalence: two fake guest memories set up the same way; the generated original runs on one, the port on the other,
// with the official packages' records (Origins and Legend of Fuma running into the next places, as in the stock game)
// and a mod with 10 records. Every game function they call is a fake that logs its name and arguments (the formatted
// path for sprintf); the two runs must make the same calls, insert the same keys and values in every map and leave the
// same bytes. Then the port's own behaviour: a mod with 25 records loads all of them, and a record whose place is taken
// gets its own index.
#include "gen_harness.h"

#include <algorithm>
#include <cctype>
#include <cstring>
#include <map>
#include <string>
#include <vector>

#include "../enemyrec.h"

// every function the copy calls (defined below as fakes)
#define DECL(n) extern "C" REX_FUNC(n);
DECL(sub_825FC4B0) DECL(sub_8259C750) DECL(sub_82378958) DECL(sub_825BFF28) DECL(sub_8224DFC8) DECL(sub_827551C0)
DECL(sub_8259C830) DECL(sub_825FC588) DECL(sub_82755080) DECL(sub_82596378) DECL(sub_8224D6F0) DECL(sub_823916C0)
#undef DECL

#include "gen/enemyrec.inc"

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace er = hod::enemyrec;

extern "C" REX_FUNC(sub_8224D090);  // the port (built with HOD_PORT_TEST)

namespace {

constexpr u32 kHeapRec = 0x828F5778;                    // r26: the heap record (+44: the parent heap)
constexpr u32 kPkgGlobal = 0x8291D9D4;                  // the package table's manager
constexpr u32 kMgr = 0x43000000, kMgrSize = 0x1000;     // the enemy manager (r3)
constexpr u32 kTable = 0x44000000, kTableSize = 0x10000;  // the package table: its object and its 36-byte entries
constexpr u32 kFiles = 0x45000000, kFilesSize = 0x400000;  // file data (records at +12, 96 bytes each)
constexpr u32 kHeap = 0x46000000, kHeapSize = 0x100000;    // the fake allocator (fixed 128-byte slots)
constexpr u32 kSlot = 128;
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000;
constexpr u32 kBaseRecords = 53;

// the strings the loader formats (TU2 image, FROM_SCRATCH_ENEMY_DESIGN.md)
const std::pair<u32, const char*> kStrings[] = {
    {0x821E17B4, "game:\\data\\enemy\\EnemyParam.dat"},
    {0x821E17F4, "data/opd/enemy/dictionary/enemy_%03d.dds"},
    {0x821E1820, "%s:\\data\\enemy\\EnemyParam%02d.dat"},
    {0x821E1844, "%s:data/enemy/dictionary/enemy_%03d.dds"},
};

struct Call {
  std::string fn, text;
  u32 a, b, c;
  bool operator==(const Call& o) const { return fn == o.fn && text == o.text && a == o.a && b == o.b && c == o.c; }
};

struct Package {
  u32 number;
  bool enemy_folder;
  u32 records;
  std::string drive;
};

struct World {
  GuestMem m;
  std::vector<Call> log;
  u32 heap_next = kHeap, files_next = kFiles;
  std::map<u32, u32> alloc_size;                      // buffer -> requested size
  std::map<u32, std::map<u32, u32>> maps;             // map address -> key -> value (first insert wins)
  std::map<std::string, std::vector<std::string>> files;  // path -> record names
  std::vector<std::string> overruns;                  // sprintf results longer than their buffer
  World() {
    m.Map(0, 0x10000);  // (null reads)
    m.Map(0x82000000, 0x980000);
    for (auto [a, s] : {std::pair{kMgr, kMgrSize}, {kTable, kTableSize}, {kFiles, kFilesSize}, {kHeap, kHeapSize},
                        {kStack, kStackSize}})
      m.Map(a, s);
    for (auto [a, s] : kStrings) std::memcpy(m.base() + a, s, std::strlen(s) + 1);
    m.W32(kHeapRec + 44, 0x828F7000);
    m.W32(kPkgGlobal, kTable);
    std::vector<std::string> base;
    for (u32 i = 0; i < kBaseRecords; ++i) base.push_back("Base" + std::to_string(i));
    files["game:\\data\\enemy\\EnemyParam.dat"] = base;
  }
  void Packages(const std::vector<Package>& ps) {
    const u32 entries = kTable + 0x100;
    m.W32(kTable + 4, entries);
    m.W32(kTable + 8, entries + 36 * static_cast<u32>(ps.size()));
    for (size_t i = 0; i < ps.size(); ++i) {
      const u32 e = entries + 36 * static_cast<u32>(i);
      std::memcpy(m.base() + e, ps[i].drive.c_str(), ps[i].drive.size() + 1);  // (+0: the drive, at most 7 bytes)
      m.W32(e + 8, ps[i].enemy_folder ? 0x4 : 0x1);
      m.W32(e + 32, ps[i].number);
      char path[64];
      std::snprintf(path, sizeof path, "%s:\\data\\enemy\\EnemyParam%02u.dat", ps[i].drive.c_str(), ps[i].number);
      std::vector<std::string> names;
      for (u32 r = 0; r < ps[i].records; ++r) names.push_back("P" + std::to_string(ps[i].number) + "_" + std::to_string(r));
      if (ps[i].records) files[path] = names;
    }
  }
  std::string Str(u32 a) const { return reinterpret_cast<const char*>(m.base() + a); }
};
World* g_w = nullptr;

void Log(const char* fn, u32 a, u32 b = 0, u32 c = 0, std::string text = {}) {
  g_w->log.push_back({fn, std::move(text), a, b, c});
}

u32 Fnv1(const char* s) {
  u32 h = 0x811C9DC5u;
  for (; *s; ++s) h = (h * 0x01000193u) ^ static_cast<u8>(*s);
  return h;
}

// sprintf with the loader's formats: %s (a guest string), %02d, %03d
std::string Format(PPCContext& c) {
  const std::string f = g_w->Str(c.r4.u32);
  const u32 args[] = {c.r5.u32, c.r6.u32, c.r7.u32};
  std::string out;
  int k = 0;
  for (size_t i = 0; i < f.size(); ++i) {
    if (f[i] != '%') {
      out += f[i];
      continue;
    }
    std::string spec = "%";
    while (++i < f.size() && !std::isalpha(static_cast<unsigned char>(f[i]))) spec += f[i];
    spec += f[i];
    if (f[i] == 's') {
      out += g_w->Str(args[k++]);
    } else {
      char b[32];
      std::snprintf(b, sizeof b, spec.c_str(), static_cast<int>(args[k++]));
      out += b;
    }
  }
  return out;
}

void MapInsert(PPCContext& c, const char* fn) {
  const u32 map = c.r4.u32, key = g_w->m.R32(c.r5.u32), val = g_w->m.R32(c.r5.u32 + 4);
  Log(fn, map, key, val);
  g_w->maps[map].emplace(key, val);
}

}  // namespace

// ---- the fakes
#define FAKE(name) extern "C" REX_FUNC(name)
FAKE(sub_825FC4B0) {  // alloc(parent, size, align): fixed slots, so both runs get the same addresses
  Log("alloc", ctx.r3.u32);
  const u32 p = g_w->heap_next;
  g_w->heap_next += kSlot;
  g_w->alloc_size[p] = ctx.r4.u32;
  ctx.r3.u64 = p;
}
FAKE(sub_825FC588) { Log("free", ctx.r3.u32); }
FAKE(sub_8259C750) {  // load a file into a file object (r3) from a path (r4): +16 the data
  const std::string path = g_w->Str(ctx.r4.u32);
  Log("load", ctx.r3.u32, 0, 0, path);
  auto it = g_w->files.find(path);
  if (it == g_w->files.end()) {
    g_w->m.W32(ctx.r3.u32 + 16, 0);
    return;
  }
  const u32 d = g_w->files_next;
  const u32 n = static_cast<u32>(it->second.size());
  g_w->files_next += 12 + 96 * n + 64;
  g_w->m.W32(d + 8, n);
  for (u32 r = 0; r < n; ++r) {
    const u32 rec = d + 12 + 96 * r;
    g_w->m.W32(rec, r);                              // +0: the dense id
    g_w->m.base()[rec + 77] = (r % 3) != 2 ? 1 : 0;  // +76: listed (u16): two in three
    std::memcpy(g_w->m.base() + rec + 80, it->second[r].c_str(), std::min<size_t>(it->second[r].size(), 15));
  }
  g_w->m.W32(ctx.r3.u32 + 16, d);
}
FAKE(sub_8259C830) { Log("unload", ctx.r3.u32); }
FAKE(sub_82378958) { MapInsert(ctx, "insert"); }
FAKE(sub_8224DFC8) { MapInsert(ctx, "insert_hash"); }
FAKE(sub_825BFF28) {  // FNV-1 of a name into *r3
  const std::string s = g_w->Str(ctx.r4.u32);
  Log("hash", 0, 0, 0, s);
  g_w->m.W32(ctx.r3.u32, Fnv1(s.c_str()));
}
FAKE(sub_827551C0) {  // sprintf(buf, fmt, ...)
  const std::string s = Format(ctx);
  Log("sprintf", ctx.r3.u32, 0, 0, s);
  auto it = g_w->alloc_size.find(ctx.r3.u32);
  if (it != g_w->alloc_size.end() && s.size() + 1 > it->second) g_w->overruns.push_back(s);
  std::memcpy(g_w->m.base() + ctx.r3.u32, s.c_str(), std::min<size_t>(s.size() + 1, kSlot));
}
FAKE(sub_82596378) {  // clear the name -> package map
  Log("clear", ctx.r3.u32);
  g_w->maps.erase(ctx.r3.u32);
}
FAKE(sub_8224D6F0) { Log("8224D6F0", ctx.r3.u32); }
FAKE(sub_82755080) { Log("82755080", ctx.r3.u32, ctx.r4.u32); }
FAKE(sub_823916C0) {  // vector insert at the end, growing (r3 the vector, r5 &value)
  Log("push", ctx.r3.u32);
  const u32 v = ctx.r3.u32, val = g_w->m.R32(ctx.r5.u32);
  u32 b = g_w->m.R32(v + 4), e = g_w->m.R32(v + 8);
  if (!b) {
    b = e = g_w->heap_next;
    g_w->heap_next += 0x2000;
    g_w->m.W32(v + 4, b);
  }
  g_w->m.W32(e, val);
  g_w->m.W32(v + 8, e + 4);
  g_w->m.W32(v + 12, b + 0x2000);
}
FAKE(__savegprlr_14) { gen___savegprlr_14(ctx, base); }
FAKE(__restgprlr_14) { gen___restgprlr_14(ctx, base); }

namespace {

void Run(World& w, PPCFunc* fn, const char* what) {
  g_w = &w;
  PPCContext c = NewContext(kStack + kStackSize - 0x100);
  for (int i = 14; i < 32; ++i) (&c.r14)[i - 14].u64 = 0x1000 + i;
  c.r3.u64 = kMgr;
  const PPCContext before = c;
  fn(c, w.m.base());
  bool regs = c.r1.u64 == before.r1.u64;
  for (int i = 14; i < 32; ++i) regs &= (&c.r14)[i - 14].u64 == (&before.r14)[i - 14].u64;
  EXPECT(regs, "%s: non-volatile registers changed", what);
}

bool Same(World& a, World& b, const char* what) {
  bool ok = true;
  for (auto [s, n] : {std::pair{kMgr, kMgrSize}, {kTable, kTableSize}, {kFiles, kFilesSize}, {kHeap, kHeapSize}}) {
    const u32 d = GuestMem::FirstDiff(a.m, b.m, s, n);
    if (d) {
      std::printf("  %s: first difference at %08X (gen %02X, port %02X)\n", what, d, a.m.R8(d), b.m.R8(d));
      ok = false;
    }
  }
  if (!(a.log == b.log)) {
    ok = false;
    std::printf("  %s: calls differ (gen %zu, port %zu)\n", what, a.log.size(), b.log.size());
    for (size_t i = 0; i < std::max(a.log.size(), b.log.size()); ++i) {
      const Call* x = i < a.log.size() ? &a.log[i] : nullptr;
      const Call* y = i < b.log.size() ? &b.log[i] : nullptr;
      if (x && y && *x == *y) continue;
      std::printf("    #%zu gen %s %08X %08X %08X '%s' | port %s %08X %08X %08X '%s'\n", i, x ? x->fn.c_str() : "-",
                  x ? x->a : 0, x ? x->b : 0, x ? x->c : 0, x ? x->text.c_str() : "", y ? y->fn.c_str() : "-",
                  y ? y->a : 0, y ? y->b : 0, y ? y->c : 0, y ? y->text.c_str() : "");
      break;
    }
  }
  ok = ok && a.maps == b.maps;
  return ok;
}

// The official packages as installed (ids/official.inc: records 56-57, 66-69, 76-79, 86-108, 116-126; packages 11-16,
// 28 and 29 have no data\enemy), plus a mod at 20 with 10 records.
std::vector<Package> Official(bool with_mod) {
  std::vector<Package> p = {{1, true, 2, "dlc01"},  {2, true, 4, "dlc02"},   {3, true, 4, "dlc03"},
                            {4, true, 23, "dlc04"}, {7, true, 11, "dlc07"},  {11, false, 0, "dlc11"},
                            {12, false, 0, "dlc12"}, {13, false, 0, "dlc13"}, {14, false, 0, "dlc14"},
                            {15, false, 0, "dlc15"}, {16, false, 0, "dlc16"}, {28, false, 0, "dlc28"},
                            {29, false, 0, "dlc29"}};
  if (with_mod) p.push_back({20, true, 10, "mod20"});
  return p;
}

constexpr u32 kRecordMap = kMgr + 44, kNameMap = kMgr + 56, kPackageMap = kMgr + 92, kPortraitMap = kMgr + 104;

void TestEquivalence() {
  for (bool with_mod : {false, true}) {
    World a, b;
    a.Packages(Official(with_mod));
    b.Packages(Official(with_mod));
    const std::string what = with_mod ? "official packages and a 10-record mod" : "official packages";
    Run(a, &gen_sub_8224D090, what.c_str());
    Run(b, &sub_8224D090, what.c_str());
    EXPECT(Same(a, b, what.c_str()), "%s: the port differs from the generated loader", what.c_str());
    // stock indexes: Fuma (package 7) at 116-126, package 4 at 86-108
    EXPECT(b.maps[kRecordMap].count(126) && b.maps[kRecordMap].count(108) && b.maps[kRecordMap].count(56),
           "%s: an official index is missing", what.c_str());
    EXPECT(b.m.R32(kMgr + 656) == (with_mod ? 255u : 126u), "%s: +656 is %u", what.c_str(), b.m.R32(kMgr + 656));
    EXPECT(er::OverflowCount() == 0, "%s: %zu overflow records", what.c_str(), er::OverflowCount());
    EXPECT(b.overruns.empty(), "%s: the port wrote %zu path(s) past their buffer", what.c_str(), b.overruns.size());
    EXPECT(!a.overruns.empty(), "%s: the stock portrait buffer was long enough (kPortraitPathExtra's reason)",
           what.c_str());
    // a second run (the base file already loaded at +72): still the same
    a.log.clear();
    b.log.clear();
    Run(a, &gen_sub_8224D090, what.c_str());
    Run(b, &sub_8224D090, what.c_str());
    EXPECT(Same(a, b, (what + ", again").c_str()), "%s, again: the port differs", what.c_str());
  }
}

// The loader tells the sink once per run, when the record map is whole (the registry reads it there).
World* g_sink_world = nullptr;
u32 g_sink_calls = 0;
bool g_sink_whole = false;
void TestLoadedSink() {
  World w;
  w.Packages(Official(true));
  g_sink_world = &w;
  g_sink_calls = 0;
  er::SetLoadedSink([] {
    ++g_sink_calls;
    g_sink_whole = g_sink_world->maps[kRecordMap].count(255) != 0 && g_sink_world->m.R32(kMgr + 656) == 255;
  });
  Run(w, &sub_8224D090, "loaded sink");
  EXPECT(g_sink_calls == 1 && g_sink_whole, "the sink: %u call(s), map whole %d", g_sink_calls, g_sink_whole);
  Run(w, &sub_8224D090, "loaded sink, again");
  EXPECT(g_sink_calls == 2, "the sink, again: %u call(s)", g_sink_calls);
  er::SetLoadedSink(nullptr);
}

std::string PortraitOf(World& w, u32 index) {
  auto it = w.maps[kPortraitMap].find(index);
  return it == w.maps[kPortraitMap].end() ? std::string() : w.Str(it->second);
}

void TestTwentyFive() {
  World w;
  auto p = Official(false);
  p.push_back({30, true, 25, "mod30"});
  w.Packages(p);
  Run(w, &sub_8224D090, "a 25-record mod");
  u32 found = 0;
  for (u32 r = 0; r < 25; ++r) {
    const std::string name = "P30_" + std::to_string(r);
    const u32 want = r < 10 ? er::StockIndex(30, r) : er::kOverflowFirst + (r - 10);
    const u32 h = Fnv1(name.c_str());
    auto n = w.maps[kNameMap].find(h);
    const bool named = n != w.maps[kNameMap].end() && n->second == want;
    auto rec = w.maps[kRecordMap].find(want);
    const bool recd = rec != w.maps[kRecordMap].end() && w.Str(rec->second + 80) == name;
    auto pk = w.maps[kPackageMap].find(h);
    const bool pkg = pk != w.maps[kPackageMap].end() && pk->second == 30;
    er::Owner o;
    const bool own = er::OwnerOf(want, &o) && o.package == 30 && o.pos == r && o.overflow == (r >= 10);
    EXPECT(named && recd && pkg && own, "record %u: index %u name %d record %d package %d owner %d", r, want, named,
           recd, pkg, own);
    found += named && recd && pkg && own;
    if (r % 3 != 2) {
      char want_path[96];
      std::snprintf(want_path, sizeof want_path, "mod30:data/enemy/dictionary/enemy_%03u.dds",
                    r < 10 ? want : er::kPortraitOverflow + r);
      EXPECT(PortraitOf(w, want) == want_path, "record %u: portrait '%s', not '%s'", r, PortraitOf(w, want).c_str(),
             want_path);
    }
  }
  EXPECT(found == 25, "a 25-record mod: %u of 25 records loaded", found);
  EXPECT(w.m.R32(kMgr + 656) == er::kOverflowFirst + 14, "a 25-record mod: +656 is %u", w.m.R32(kMgr + 656));
  EXPECT(er::OverflowCount() == 15, "a 25-record mod: %zu overflow records", er::OverflowCount());
  EXPECT(w.overruns.empty(), "a 25-record mod: %zu path(s) past their buffer (first '%s')", w.overruns.size(),
         w.overruns.empty() ? "" : w.overruns[0].c_str());
  // the official records are where they were
  for (u32 i : {56u, 57u, 66u, 86u, 108u, 116u, 126u}) EXPECT(w.maps[kRecordMap].count(i), "official %u missing", i);
}

// Three mods with 13 records each (the 11th and 13th with a picture): every late record asks for its package's own picture, a name the other package has
// not; one installed by older tools (package 31) has the 10000 names only.
void TestOwnPortraits() {
  static std::vector<std::string> asked;
  asked.clear();
  er::SetHasFile([](const std::string& path) {
    asked.push_back(path);
    // (the runtime's own rule: a drive counts only when a backslash follows it, SDK file_system.cpp StartsWithComponents)
    const size_t drive = path.find(':');
    if (drive == std::string::npos || path[drive + 1] != '\\') return false;
    return path.rfind("mod31:", 0) != 0;
  });
  World w;
  w.Packages({{30, true, 13, "mod30"}, {31, true, 13, "mod31"}, {99, true, 13, "mod99"}});
  Run(w, &sub_8224D090, "own portraits");
  er::SetHasFile(nullptr);
  const std::string f = ":data/enemy/dictionary/enemy_";
  const u32 first = er::kOverflowFirst;
  EXPECT(PortraitOf(w, first) == "mod30" + f + "1030010.dds" && PortraitOf(w, first + 2) == "mod30" + f + "1030012.dds",
         "package 30: '%s', '%s'", PortraitOf(w, first).c_str(), PortraitOf(w, first + 2).c_str());
  EXPECT(PortraitOf(w, first + 3) == "mod31" + f + "10010.dds", "package 31, without the file: '%s'",
         PortraitOf(w, first + 3).c_str());
  EXPECT(PortraitOf(w, first + 6) == "mod99" + f + "1099010.dds", "package 99: '%s'", PortraitOf(w, first + 6).c_str());
  EXPECT(asked.size() == 6 && asked[0] == "mod30:\\data\\enemy\\dictionary\\enemy_1030010.dds",
         "only the late records' files are looked for: %zu, first '%s'", asked.size(),
         asked.empty() ? "" : asked[0].c_str());
  EXPECT(w.overruns.empty(), "own portraits: a path past its buffer ('%s')",
         w.overruns.empty() ? "" : w.overruns[0].c_str());
}

// Packages above 99: every record gets an index, every path fits its buffer.
void TestHighPackages() {
  World w;
  w.Packages({{99, true, 2, "mod99"}, {100, true, 2, "DLC1000"}, {256, true, 2, "mod256"}, {2147483647, true, 2, "modmax"}});
  Run(w, &sub_8224D090, "high packages");
  for (u32 i = 0; i < 6; ++i) EXPECT(w.maps[kRecordMap].count(er::kOverflowFirst + i), "record %u is missing", er::kOverflowFirst + i);
  EXPECT(w.maps[kRecordMap].count(er::StockIndex(99, 1)), "package 99 keeps its places");
  er::Owner o;
  EXPECT(er::OwnerOf(er::kOverflowFirst + 2, &o) && o.package == 256 && o.pos == 0, "package 256's first record");
  EXPECT(w.overruns.empty(), "high packages: a path past its buffer ('%s')", w.overruns.empty() ? "" : w.overruns[0].c_str());
}

void TestTakenPlace() {
  // Legend of Fuma (7) has 11 records: its 11th is on package 8's first place. A mod at 8 then loses that record in the
  // stock game; the port gives it its own index and keeps its portrait name.
  World a, b;
  auto p = Official(false);
  p.push_back({8, true, 3, "mod08"});
  a.Packages(p);
  b.Packages(p);
  Run(a, &gen_sub_8224D090, "stock: a taken place");
  Run(b, &sub_8224D090, "port: a taken place");
  const u32 h = Fnv1("P8_0");
  EXPECT(a.maps[kNameMap][h] == 126 && a.Str(a.maps[kRecordMap][126] + 80) == "P7_10",
         "stock: package 8's first record's name points at Fuma's record (the stock loss)");
  EXPECT(b.maps[kNameMap][h] == er::kOverflowFirst && b.Str(b.maps[kRecordMap][er::kOverflowFirst] + 80) == "P8_0",
         "port: package 8's first record has its own index");
  EXPECT(b.Str(b.maps[kRecordMap][126] + 80) == "P7_10", "port: Fuma's 11th record keeps 126");
  EXPECT(PortraitOf(b, er::kOverflowFirst) == "mod08:data/enemy/dictionary/enemy_126.dds",
         "port: the moved record keeps its portrait name ('%s')", PortraitOf(b, er::kOverflowFirst).c_str());
  EXPECT(b.maps[kRecordMap].count(127) && b.Str(b.maps[kRecordMap][127] + 80) == "P8_1", "port: P8_1 at 127");
}

void TestAllocator() {
  er::Begin(53);
  EXPECT(er::Assign(1, 0) == 56 && er::Assign(1, 1) == 57, "stock places");
  EXPECT(er::Assign(7, 10) == 126, "an official package runs on into the next place");
  EXPECT(er::Assign(20, 10) == er::kOverflowFirst, "a mod's 11th record: overflow");
  EXPECT(er::Assign(8, 0) == er::kOverflowFirst + 1, "a taken place: overflow");
  EXPECT(er::Assign(99, 9) == 1045, "the last stock place");
  EXPECT(er::Assign(100, 0) == er::kOverflowFirst + 2, "a package number past 99: overflow");
  EXPECT(er::Assign(0, 0) == er::kOverflowFirst + 3, "package 0: overflow");
  EXPECT(er::PortraitNumber(126, "d") == 126 &&
             er::PortraitNumber(er::kOverflowFirst, "d") == er::kPortraitOverflow + 10,
         "portrait numbers");
  EXPECT(er::PortraitNumber(er::kOverflowFirst + 1, "d") == 126, "a moved record keeps its stock portrait number");
  er::Owner o;
  EXPECT(!er::OwnerOf(10, &o), "a base record has no owner");
  EXPECT(er::OwnerOf(er::kOverflowFirst, &o) && o.package == 20 && o.pos == 10 && o.overflow, "owner of an overflow");
  EXPECT(er::OverflowCount() == 4, "four overflow records");
  er::Begin(53);
  EXPECT(!er::OwnerOf(56, &o) && er::OverflowCount() == 0, "Begin clears the pass");
}

}  // namespace

int main() {
  er::SetLog([](const std::string& l) { std::printf("log: %s\n", l.c_str()); });
  TestAllocator();
  TestEquivalence();
  TestLoadedSink();
  TestTwentyFive();
  TestOwnPortraits();
  TestHighPackages();
  TestTakenPlace();
  if (g_fail) {
    std::printf("test_enemyrec: %d FAILED\n", g_fail);
    return 1;
  }
  std::printf("test_enemyrec: ok\n");
  return 0;
}
