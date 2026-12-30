// openhod: packages with any number (ids/pkgname.h, ports/packages.h). The ports against the game's generated originals
// (gen/packages.inc: the functions and the string, vector, list and map code they call, all the game's own) on the same
// fake memory. Packages 1-99: every byte as the original's. Above: the number is read, the texts go to the bank of the
// whole number, a file's name fits its buffer, and a chapter number is in the stage list once.
#include <algorithm>
#include <cctype>
#include <cstdio>
#include <cstring>
#include <functional>
#include <map>
#include <memory>
#include <string>
#include <vector>

#include "../ids/pkgname.h"
#include "../ports/packages.h"
#include "../ports/textbank.h"
#include "gen_harness.h"

#define DECL(n) extern "C" REX_FUNC(n);
// what the copies call and the test answers
#define FAKES(X)                                                                                                       \
  X(sub_825FC4B0) X(sub_825FC588) X(sub_8259C750) X(sub_8259C830) X(sub_827551C0) X(sub_825B3598) X(sub_825B5180)      \
  X(sub_825B5568) X(sub_82655B00) X(sub_82655CB0) X(sub_826561E0) X(sub_826561F8) X(sub_82656290) X(sub_826562F8)      \
  X(sub_82656390) X(sub_82656938) X(sub_82656CF0) X(sub_82656D08) X(sub_82656DF0) X(sub_82755080) X(sub_82754FA8)      \
  X(sub_827562D8) X(sub_825FCF60) X(sub_8259A750)
// what no run of the test reaches: the string and container errors, and a state of the mount that needs a second package
#define NEVER(X)                                                                                                       \
  X(sub_82754C98) X(sub_82754C18) X(sub_82226B70) X(sub_82227048) X(sub_82227110) X(sub_822269F0) X(sub_8259BF48)      \
  X(sub_824B96F8)
// the game's own, called by the ports: the same copies the originals call
#define OWN(X)                                                                                                         \
  X(sub_82249098) X(sub_822490E8) X(sub_822491D0) X(sub_822492F8) X(sub_8224DFC8) X(sub_82371AF8) X(sub_82378958)      \
  X(sub_823916C0) X(sub_824F6238) X(sub_82523DC8) X(sub_82593EB0) X(sub_825947D8) X(sub_82596208) X(sub_82596378)      \
  X(sub_825964A0) X(sub_82599908) X(sub_82599FD8) X(sub_8259B9C0) X(sub_8259BBC0) X(sub_8259C2B0) X(sub_825B65C0)      \
  X(__savegprlr_14) X(__restgprlr_14) X(__savegprlr_23) X(__restgprlr_23) X(__savegprlr_25) X(__restgprlr_25)          \
  X(__savegprlr_29) X(__restgprlr_29)
FAKES(DECL)
NEVER(DECL)
#include "gen/packages.inc"
#define FORWARD(n) extern "C" REX_FUNC(n) { gen_##n(ctx, base); }
OWN(FORWARD)
#define STOP(n) extern "C" REX_FUNC(n) { std::printf("FAIL: " #n " was reached\n"); std::fflush(stdout); std::abort(); }
NEVER(STOP)
#define PORT(n) DECL(n)
PORT(sub_8259AF90) PORT(sub_8259B5E8) PORT(sub_8259A170) PORT(sub_825B36A8) PORT(sub_825B3350) PORT(sub_82594168)
PORT(sub_82599A20)

namespace hod::packages {
extern std::function<bool(uint32_t)> g_test_official_chapter, g_test_official_package;
extern std::function<uint32_t(uint32_t)> g_test_preferred;
}  // namespace hod::packages

namespace pk = hod::packages;
namespace tb = hod::textbank;
using gen_harness::GuestMem;
using gen_harness::NewContext;

namespace {

constexpr u32 kStrA = 0x821E0000, kStrB = 0x821F0000, kTables = 0x82100000;  // the game's texts and tables
constexpr u32 kHeapObj = 0x828F5778, kGlob = 0x8291D000, kLang = 0x82931000;
constexpr u32 kTextMgrGlobal = 0x8291D9DC;
constexpr u32 kList = 0x40000000, kMgr = 0x41000000, kText = 0x42000000, kTask = 0x43000000, kScratch = 0x44000000;
constexpr u32 kHeap = 0x50000000, kHeapSize = 0x800000, kSlot = 0x400;
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000;

struct Package {
  u32 number, flags;
  std::string drive;
};

struct World {
  GuestMem m;
  u32 heap = kHeap;
  std::map<u32, u32> size;             // allocation -> what was asked for
  std::map<std::string, u32> files;    // a loaded file's path -> its data's address
  std::map<std::string, u32> bytes;    // ... and its size
  std::vector<std::string> loads, overruns, texts;
  std::string found;                   // the file name a search finds ("": none)
  u32 number = 0;                      // what the mounted package's files say

  World() {
    for (auto [a, n] : {std::pair{kStrA, 0x10000u}, {kStrB, 0x10000u}, {kTables, 0x10000u}, {kHeapObj & ~0xFFFu, 0x1000u},
                        {kGlob, 0x1000u}, {kLang, 0x1000u}, {kList, 0x20000u}, {kMgr, 0x1000u}, {kText, 0x1000u},
                        {kTask, 0x10000u}, {kScratch, 0x100000u}, {kHeap, kHeapSize}, {kStack, kStackSize}})
      m.Map(a, n);
    Put(kStrB + 15596, "%s:data/stage/stage%02d_def.dat");
    Put(kStrB + 15904, "%s:data/sound/bgm%02d_def.dat");
    Put(kStrB + 16072, ":000info/package");
    Put(kStrB + 16092, ".dat");
    Put(kStrB + 16100, "\?\?");
    Put(kStrB + 15584, ":data/stage");
    Put(kStrB + 15948, ":data/text/");
    Put(kStrB + 18320, "textres");
    Put(kStrB + 18328, ".dat");
    for (u32 i : {18356u, 18360u, 18364u, 18368u, 18372u, 18376u}) Put(kStrB + i, "_en");
    Put(kStrB - 29208, "%02d");
    Put(kStrB - 28124, "D:");
    Put(kStrB + 15944, "DLC");
    Put(kStrB + 15960, "%s%02d");
    // the game's own stages (six) and tracks (17)
    for (u32 i = 0; i < 6; ++i) StageRecord(kTables + 16632 + 152 * i, i + 1);
    for (u32 i = 0; i < 17; ++i) {
      m.W32(kTables + 16008 + 8 * i, kStrA + 0x100 + 16 * i);
      m.W32(kTables + 16008 + 8 * i + 4, i);
      Put(kStrA + 0x100 + 16 * i, "bgm" + std::to_string(i));
    }
    // the stage and music managers: an empty map each (a head node, its +21 set), empty vectors
    for (u32 map : {kMgr + 188, kMgr + 24}) EmptyMap(map);
    m.W32(kTextMgrGlobal, kText);
  }
  void Put(u32 a, const std::string& s) { std::memcpy(m.base() + a, s.c_str(), s.size() + 1); }
  std::string Str(u32 a) const { return reinterpret_cast<const char*>(m.base() + a); }
  u32 Alloc(u32 n) {
    const u32 p = heap;
    // (as much for both runs: the ports ask for kNameExtra more)
    heap += std::max(kSlot, (n + 2 * pk::kNameExtra + kSlot - 1) / kSlot * kSlot);
    if (heap > kHeap + kHeapSize) std::abort();
    size[p] = n;
    return p;
  }
  void EmptyMap(u32 map) {
    const u32 head = Alloc(24);
    for (u32 o : {0u, 4u, 8u}) m.W32(head + o, head);
    m.W8(head + 20, 1);
    m.W8(head + 21, 1);
    m.W32(map + 4, head);
    m.W32(map + 8, 0);
  }
  void StageRecord(u32 a, u32 number) {
    Put(a, "stage" + std::to_string(number));
    Put(a + 16, "pv" + std::to_string(number));
    m.W32(a + 32, number);
    m.W32(a + 36, 0x1000 + number);
    m.W32(a + 40, 7);
    m.W32(a + 44, 8);
    m.W32(a + 48, number * 3);
    m.W32(a + 52, number * 5);
    Put(a + 56, "a" + std::to_string(number));
    Put(a + 88, "b" + std::to_string(number));
    Put(a + 120, "c" + std::to_string(number));
  }
  // The package list: { +4 begin, +8 end, +12 room } of 36-byte records, and its map number -> place (+16).
  void Packages(const std::vector<Package>& ps, u32 room = 64) {
    m.W32(pk::kListGlobal, kList);
    EmptyMap(kList + 16);
    const u32 at = kList + 0x1000;
    for (u32 i = 0; i < ps.size(); ++i) {
      const u32 e = at + 36 * i;
      Put(e, ps[i].drive);
      m.W32(e + 8, ps[i].flags);
      m.W32(e + 32, ps[i].number);
      m.W32(kScratch, ps[i].number);
      m.W32(kScratch + 4, i);
      Call(gen_sub_8224DFC8, kScratch + 16, kList + 16, kScratch);
    }
    m.W32(kList + 4, at);
    m.W32(kList + 8, at + 36 * static_cast<u32>(ps.size()));
    m.W32(kList + 12, at + 36 * room);
  }
  u32 File(const std::string& path, u32 n) {
    const u32 a = Alloc(n);
    files[path] = a;
    bytes[path] = n;
    return a;
  }
  PPCContext Call(PPCFunc* fn, u32 r3, u32 r4 = 0, u32 r5 = 0);
};
World* g_w = nullptr;

PPCContext World::Call(PPCFunc* fn, u32 r3, u32 r4, u32 r5) {
  g_w = this;
  PPCContext c = NewContext(kStack + kStackSize - 0x200);
  for (int i = 14; i < 32; ++i) (&c.r14)[i - 14].u64 = 0x1000 + i;
  c.r3.u64 = r3;
  c.r4.u64 = r4;
  c.r5.u64 = r5;
  const PPCContext before = c;
  fn(c, m.base());
  bool kept = c.r1.u64 == before.r1.u64;
  for (int i = 14; i < 32; ++i) kept &= (&c.r14)[i - 14].u64 == (&before.r14)[i - 14].u64;
  EXPECT(kept, "a kept register changed");
  return c;
}

bool Same(World& a, World& b, const char* what) {
  bool ok = a.loads == b.loads && a.texts == b.texts;
  if (!ok) std::printf("  %s: other files or texts\n", what);
  for (auto [s, n] : {std::pair{kList, 0x20000u}, {kMgr, 0x1000u}, {kText, 0x1000u}, {kTask, 0x10000u}, {kHeap, kHeapSize}})
    if (const u32 d = GuestMem::FirstDiff(a.m, b.m, s, n)) {
      std::printf("  %s: first difference at %08X (%02X, the port %02X)\n", what, d, a.m.R8(d), b.m.R8(d));
      ok = false;
    }
  return ok;
}

}  // namespace

#define FAKE(n) extern "C" REX_FUNC(n)
FAKE(sub_825FC4B0) { ctx.r3.u64 = g_w->Alloc(ctx.r4.u32); }
FAKE(sub_825FC588) {}
FAKE(sub_8259C750) {  // a file object (r3) loads a path (r4): +4 the size, +16 the data
  const std::string path = g_w->Str(ctx.r4.u32);
  g_w->loads.push_back(path);
  const auto it = g_w->files.find(path);
  g_w->m.W32(ctx.r3.u32 + 4, it == g_w->files.end() ? 0 : g_w->bytes[path]);
  g_w->m.W32(ctx.r3.u32 + 16, it == g_w->files.end() ? 0 : it->second);
}
FAKE(sub_8259C830) {
  g_w->m.W32(ctx.r3.u32 + 4, 0);
  g_w->m.W32(ctx.r3.u32 + 16, 0);
}
FAKE(sub_827551C0) {  // sprintf: %s and %02d
  const std::string f = g_w->Str(ctx.r4.u32);
  const u32 args[] = {ctx.r5.u32, ctx.r6.u32};
  std::string out;
  int k = 0;
  for (size_t i = 0; i < f.size(); ++i) {
    if (f[i] != '%') {
      out += f[i];
    } else if (f[i + 1] == 's') {
      out += g_w->Str(args[k++]);
      ++i;
    } else {
      char b[16];
      std::snprintf(b, sizeof b, "%02d", static_cast<int>(args[k++]));
      out += b;
      i += 3;
    }
  }
  const auto it = g_w->size.find(ctx.r3.u32);
  if (it != g_w->size.end() && out.size() + 1 > it->second) g_w->overruns.push_back(out);
  g_w->Put(ctx.r3.u32, out);
}
FAKE(sub_825B3598) {  // a text id's string
  g_w->Put(kScratch + 0x8000, "text " + std::to_string(ctx.r3.u32));
  ctx.r3.u64 = kScratch + 0x8000;
}
FAKE(sub_825B5180) {}
FAKE(sub_825B5568) {  // the file table takes a path
  g_w->texts.push_back(g_w->Str(ctx.r3.u32));
  ctx.r3.u64 = 500 + g_w->texts.size();
}
FAKE(sub_82655B00) { std::memset(base + ctx.r3.u32, static_cast<int>(ctx.r4.u32), ctx.r5.u32); }
FAKE(sub_82655CB0) {}
FAKE(sub_826561E0) { ctx.r3.u64 = 0; }
FAKE(sub_826561F8) { ctx.r3.u64 = 0; }
FAKE(sub_82656290) { ctx.r3.u64 = 997; }
FAKE(sub_826562F8) { ctx.r3.u64 = 0; }  // (the wait is over, no error)
FAKE(sub_82656390) { ctx.r3.u64 = 0; }
FAKE(sub_82656938) { std::memcpy(base + ctx.r3.u32, base + ctx.r4.u32, ctx.r5.u32); }
FAKE(sub_82656CF0) { ctx.r3.u64 = 997; }
FAKE(sub_82656D08) {  // the first file of a pattern: its name at +44 of the result
  if (g_w->found.empty()) {
    ctx.r3.u64 = 0xFFFFFFFFu;
    return;
  }
  g_w->Put(ctx.r4.u32 + 44, g_w->found);
  ctx.r3.u64 = 0x77;
}
FAKE(sub_82656DF0) {}
FAKE(sub_82755080) { std::memmove(base + ctx.r3.u32, base + ctx.r5.u32, ctx.r6.u32); }
FAKE(sub_82754FA8) { std::memmove(base + ctx.r3.u32, base + ctx.r5.u32, ctx.r6.u32); }
FAKE(sub_827562D8) { ctx.r3.s64 = std::atoi(reinterpret_cast<const char*>(base + ctx.r3.u32)); }
FAKE(sub_825FCF60) { ctx.r3.u64 = 1234; }
FAKE(sub_8259A750) {  // the mounted package's files are read: what its record then says
  g_w->m.W32(ctx.r4.u32 + 8, 0x100 | 0x80 | 0x2);
  g_w->m.W32(ctx.r4.u32 + 32, g_w->number);
}

namespace {

void TestNames() {
  using hod::ids::PackageOfFileName;
  struct {
    const char* name;
    u32 number;
  } const kNames[] = {{"package01.dat", 1},      {"package99.dat", 99},     {"package100.dat", 100},
                      {"PACKAGE255.DAT", 255},   {"package256.dat", 256},   {"package1000.dat", 1000},
                      {"package2147483647.dat", 2147483647u},
                      {"package2147483648.dat", 0}, {"package99999999999.dat", 0}, {"package00.dat", 0},
                      {"package000.dat", 0},     {"package7.dat", 0},       {"package012.dat", 0},
                      {"package.dat", 0},        {"package1a.dat", 0},      {"package12.dat.bak", 0},
                      {"xpackage12.dat", 0},     {"package12", 0},          {"", 0},
                      {"package-1.dat", 0},      {"package 7.dat", 0}};
  for (const auto& n : kNames)
    EXPECT(PackageOfFileName(n.name) == n.number, "%s: %u, not %u", n.name, PackageOfFileName(n.name), n.number);
}

// 8259AF90 on one path: the record's number after it.
u32 NumberFrom(World& w, PPCFunc* fn, const std::string& path, u32 flags = 0x100, u32 had = 0) {
  const u32 rec = kTask, s = kTask + 0x100, text = kTask + 0x200;
  w.heap = kHeap;
  w.Put(rec, "DLC05");
  w.m.W32(rec + 8, flags);
  w.m.W32(rec + 32, had);
  w.Put(text, path);
  w.m.W32(s + 20, static_cast<u32>(path.size()));
  if (path.size() < 16) {
    w.Put(s + 4, path);
    w.m.W32(s + 24, 15);
  } else {
    w.m.W32(s + 4, text);
    w.m.W32(s + 24, 0x7F);
  }
  w.Call(fn, rec, s);
  return w.m.R32(rec + 32);
}

void TestNumberOfPackage() {
  World w;
  for (u32 n = 1; n <= 99; ++n) {
    char path[64];
    std::snprintf(path, sizeof path, "DLC05:000info/package%02u.dat", n);
    const u32 a = NumberFrom(w, &gen_sub_8259AF90, path), b = NumberFrom(w, &sub_8259AF90, path);
    EXPECT(a == n && b == n, "%s: the original %u, the port %u", path, a, b);
  }
  for (u32 n : {100u, 255u, 256u, 1000u, 123456u}) {
    const std::string path = "DLC05:000info/package" + std::to_string(n) + ".dat";
    EXPECT(NumberFrom(w, &gen_sub_8259AF90, path) == 0, "%s: the original has a number", path.c_str());
    EXPECT(NumberFrom(w, &sub_8259AF90, path) == n, "%s: not read", path.c_str());
    EXPECT(NumberFrom(w, &sub_8259AF90, "DLC05:000info\\package" + std::to_string(n) + ".dat") == n, "with a backslash");
    EXPECT(NumberFrom(w, &sub_8259AF90, path, 0) == 0, "before the 000info folder was seen");
    EXPECT(NumberFrom(w, &sub_8259AF90, path, 0x100, 12) == 12, "a second number does not replace the first");
  }
  for (const char* path : {"DLC05:000info/package.dat", "DLC05:data/package100.dat", "DLC06:000info/package100.dat",
                           "DLC05:000info/package100.txt", "DLC05:000info", "x", "", "DLC05:000info/package1000"})
    EXPECT(NumberFrom(w, &sub_8259AF90, path) == 0, "'%s' has no number", path);
}

void TestScan() {
  World w;
  for (const char* name : {"package01.dat", "package40.dat", "package99.dat", ""}) {
    w.found = name;
    const u32 a = w.Call(&gen_sub_8259B5E8, 0).r3.u32, b = w.Call(&sub_8259B5E8, 0).r3.u32;
    EXPECT(a == b, "'%s': the original %u, the port %u", name, a, b);
  }
  w.found = "package100.dat";
  EXPECT(w.Call(&gen_sub_8259B5E8, 0).r3.u32 == 10, "the original takes package 100 for 10");
  EXPECT(w.Call(&sub_8259B5E8, 0).r3.u32 == 100, "package 100");
  w.found = "package1000.dat";
  EXPECT(w.Call(&sub_8259B5E8, 0).r3.u32 == 1000, "package 1000");
}

// The mount's step that has read a package's files: the record joins the list, its text file goes to its bank.
void Mount(World& w, PPCFunc* fn, u32 number) {
  w.number = number;
  w.Packages({{1, 0x102, "DLC00"}, {2, 0x102, "DLC01"}});
  const u32 content = w.Alloc(308 * 4);
  w.m.W32(content + 308 * 2, 0x00000002);
  w.m.W32(kList + 64, content);
  w.m.W32(kTask + 16, 3);
  w.m.W32(kTask + 52, 2);
  w.m.W32(kTask + 56, 2);
  w.m.W32(kTask + 60, 3);
  w.Put(kTask + 64, "DLC02");
  w.Call(fn, kTask, kList);
}
u32 Banks(World& w) { return (w.m.R32(kText + 8) - w.m.R32(kText + 4)) / 4; }
u32 Bank(World& w, u32 n) { return n < Banks(w) ? w.m.R32(w.m.R32(kText + 4) + 4 * n) : 0; }

void TestMount() {
  for (u32 n : {3u, 40u, 77u, 99u, 255u}) {
    World a, b;
    Mount(a, &gen_sub_8259A170, n);
    Mount(b, &sub_8259A170, n);
    const std::string what = "mount " + std::to_string(n);
    EXPECT(Same(a, b, what.c_str()), "%s: the port differs", what.c_str());
    EXPECT(a.texts.size() == 1 && Bank(b, n), "%s: its text file was not loaded", what.c_str());
  }
  for (u32 n : {256u, 300u, 1000u}) {
    World a, b;
    Mount(a, &gen_sub_8259A170, n);
    Mount(b, &sub_8259A170, n);
    EXPECT(!Bank(a, n) && Bank(a, n & 255), "the original: package %u's texts in bank %u", n, n & 255);
    EXPECT(Bank(b, n) && !Bank(b, n & 255), "package %u: bank %u", n, n);
    EXPECT(b.texts.size() == 1 && b.texts[0] == "DLC02:data/text/textres" + std::to_string(n) + "_en.dat", "'%s'",
           b.texts.empty() ? "" : b.texts[0].c_str());
    EXPECT(b.m.R32(kList + 8) == a.m.R32(kList + 8), "package %u is in the list", n);
  }
  World w;  // too high for a table of banks: the package is there, without texts
  Mount(w, &sub_8259A170, tb::kLastBank + 1);
  EXPECT(w.texts.empty() && Banks(w) == 0 && w.m.R32(kList + 8) == kList + 0x1000 + 36 * 3, "a number above the last bank");
}

const std::vector<Package> kFew = {{3, 0x2, "DLC00"}, {20, 0x1, "DLC01"}, {40, 0x22, "DLC02"}, {99, 0x22, "DLC03"}};

void StageFile(World& w, const std::string& drive, u32 package, const std::vector<u32>& numbers) {
  char path[64];
  std::snprintf(path, sizeof path, "%s:data/stage/stage%02u_def.dat", drive.c_str(), package);
  const u32 a = w.File(path, 152 * static_cast<u32>(numbers.size()));
  for (size_t i = 0; i < numbers.size(); ++i) w.StageRecord(a + 152 * static_cast<u32>(i), numbers[i]);
}
std::vector<std::pair<u32, u32>> Stages(World& w) {  // {number, place of its package}
  std::vector<std::pair<u32, u32>> out;
  for (u32 p = w.m.R32(kMgr + 204); p < w.m.R32(kMgr + 208); p += 4)
    out.push_back({w.m.R32(w.m.R32(p)), w.m.R32(w.m.R32(p) + 4)});
  return out;
}

void TestStageList() {
  {
    World a, b;
    for (World* w : {&a, &b}) {
      w->Packages(kFew);
      StageFile(*w, "DLC00", 3, {8});
      StageFile(*w, "DLC02", 40, {40, 41});
      StageFile(*w, "DLC03", 99, {99});
    }
    for (int run = 0; run < 2; ++run) {  // (the list is built again when a package comes)
      a.Call(&gen_sub_82594168, kMgr, 1);
      b.Call(&sub_82594168, kMgr, 1);
      EXPECT(Same(a, b, "stage list"), "run %d: the port differs", run);
      EXPECT(Stages(b).size() == 10, "run %d: %zu stages", run, Stages(b).size());
    }
    EXPECT(a.overruns.empty() && b.overruns.empty(), "two digits fit");
  }
  {
    World w;
    w.Packages({{100, 2, "DLC00"}, {255, 2, "DLC01"}, {256, 2, "DLC02"}, {2147483647, 2, "DLC03"}});
    StageFile(w, "DLC00", 100, {100});
    StageFile(w, "DLC01", 255, {255});
    StageFile(w, "DLC02", 256, {256, 1000});
    StageFile(w, "DLC03", 2147483647, {300});
    w.Call(&sub_82594168, kMgr, 1);
    const auto s = Stages(w);
    EXPECT(s.size() == 11 && s[6].first == 100 && s[7].first == 255 && s[8].first == 256 && s[9].first == 1000 &&
               s[10].first == 300,
           "packages above 99: %zu stages", s.size());
    EXPECT(w.overruns.empty(), "a path past its buffer: '%s'", w.overruns.empty() ? "" : w.overruns[0].c_str());
  }
  {  // one number in several packages
    World w;
    w.Packages({{8, 2, "DLC00"}, {11, 2, "DLC01"}, {50, 2, "DLC02"}, {60, 2, "DLC03"}, {70, 2, "DLC04"}});
    StageFile(w, "DLC00", 8, {8, 2});     // a mod with an official DLC chapter's number and one of the game's own
    StageFile(w, "DLC01", 11, {8});       // the official one
    StageFile(w, "DLC02", 50, {50, 51});
    StageFile(w, "DLC03", 60, {50, 60});  // the registry has this one for 50
    StageFile(w, "DLC04", 70, {60, 51});
    pk::g_test_official_chapter = [](u32 n) { return n <= 11; };
    pk::g_test_official_package = [](u32 n) { return n == 11; };
    pk::g_test_preferred = [](u32 n) { return n == 50 ? 60u : 0u; };
    w.Call(&sub_82594168, kMgr, 1);
    const std::vector<std::pair<u32, u32>> want = {{1, ~0u}, {2, ~0u}, {3, ~0u}, {4, ~0u}, {5, ~0u}, {6, ~0u},
                                                   {8, 1},   {51, 2},  {50, 3},  {60, 3}};
    const auto got = Stages(w);
    EXPECT(got == want, "one chapter for each number: %zu in the list", got.size());
    for (const auto& [n, p] : got) std::printf("  chapter %u, package place %d\n", n, static_cast<int>(p));
    pk::g_test_official_chapter = pk::g_test_official_package = nullptr;
    pk::g_test_preferred = nullptr;
  }
}

void TestMusicList() {
  {
    World a, b;
    for (World* w : {&a, &b}) {
      w->Packages(kFew);
      for (const auto& [drive, n] : {std::pair{"DLC02", 40u}, {"DLC03", 99u}}) {
        const u32 f = w->File(std::string(drive) + ":data/sound/bgm" + std::to_string(n) + "_def.dat", 72);
        for (u32 i = 0; i < 2; ++i) {
          w->m.W32(f + 36 * i, 0x2000 + n + i);
          w->Put(f + 36 * i + 4, "track" + std::to_string(n + i));
        }
      }
    }
    a.Call(&gen_sub_82599A20, kMgr, 1);
    b.Call(&sub_82599A20, kMgr, 1);
    EXPECT(Same(a, b, "music list"), "the port differs");
    EXPECT((b.m.R32(kMgr + 16) - b.m.R32(kMgr + 12)) / 4 == 21, "%u tracks",
           (b.m.R32(kMgr + 16) - b.m.R32(kMgr + 12)) / 4);
  }
  World w;
  w.Packages({{1000, 0x20, "DLC00"}, {2147483647, 0x20, "DLC01"}});
  w.Call(&sub_82599A20, kMgr, 1);
  EXPECT(w.loads.size() == 2 && w.overruns.empty(), "a path past its buffer: '%s'",
         w.overruns.empty() ? "" : w.overruns[0].c_str());
}

void TestWords() {
  // the words of ids made while the game runs: a package above 255 keeps its own while 767 have one
  for (u32 p = 256; p < 256 + 767; ++p) tb::WordOfPackage(p);
  u32 bad = 0;
  for (u32 p = 256; p < 256 + 767; ++p) {
    const u32 w = tb::WordOfPackage(p);
    bad += !(w < 0x3FF && (w & 3) && tb::BankOfWord(w) == p && tb::GroupOfWord(w) == 0);
  }
  EXPECT(bad == 0, "%u of 767 packages have no word of their own", bad);
  const u32 w = tb::WordOfPackage(5000);
  EXPECT(tb::BankOfWord(w) == 5000 && tb::BankOfWord(tb::WordOfPackage(256)) == 256, "one more, and the oldest again");
  EXPECT(tb::BankOfWord(0x3FF) == 255 && tb::GroupOfWord(0x3FF) == 3, "the texts by name keep their word");
  for (u32 p = 0; p < 256; ++p) EXPECT(tb::BankOfWord(tb::WordOfPackage(p)) == p, "package %u", p);
}

}  // namespace

int main() {
  TestNames();
  TestNumberOfPackage();
  TestScan();
  TestMount();
  TestStageList();
  TestMusicList();
  TestWords();
  if (g_fail) {
    std::printf("test_packages: %d FAILED\n", g_fail);
    return 1;
  }
  std::printf("test_packages: all passed\n");
  return 0;
}
