// test_dlcreuse.cpp: dlcreuse.h (one official DLC enemy module across drives, B-em-dlc-stock-beside-variant): the
// path filter, the slot table (stock first, variant first, two variants, a failed first load, a load claiming a slot
// still in flight, unloads, a full table), the rewrite and restore around the call with a fake runtime; and by source:
// features.h's three rows (order 5, feature dlc-module-reuse), hodproxy.cpp implies it, hubmasks.h has 82656530.
// Build: build_dlcreuse.cmd; run from tools\hodproxy\tests\harness (it reads ..\..\features.h and others).
#include "../../dlcreuse.h"

#include <cstdio>
#include <fstream>
#include <map>
#include <sstream>
#include <string>
#include <thread>
#include <vector>

static int g_fail, g_n;
static void check(const char* what, bool ok) {
  g_n++;
  if (!ok) g_fail++;
  printf("%s %s\n", ok ? "ok  " : "FAIL", what);
}
static std::vector<std::string> g_logs;
static void log_line(const char* fmt, ...) {
  char m[512];
  va_list a;
  va_start(a, fmt);
  vsnprintf(m, sizeof m, fmt, a);
  va_end(a);
  g_logs.push_back(m);
}
static bool host_all(const char*) { return true; }
static bool host_none(const char*) { return false; }
static int g_host_calls;
static bool host_counted(const char* n) {
  g_host_calls++;
  return strcmp(n, "dll_clone") != 0;
}

static void fresh(dlcreuse::Table& t, dlcreuse::HasHostLibFn h = &host_all) {
  memset(&t, 0, sizeof t);
  t.log = &log_line;
  t.has_host_lib = h;
}

// A fake runtime: one module per lower-cased guest path, as the runtime keys module_libraries_ (drive dropped) only
// after GetModule's full-path match; a load of a known full path reuses (refs++), a load of the same name from another
// drive is the crash ("overwrite"), a load of a path in `fail` returns 0.
struct Runtime {
  struct Mod {
    std::string path;
    uint32_t handle;
    int refs;
  };
  std::vector<Mod> mods;
  std::vector<std::string> fail, seen;
  uint32_t next = 0x40000000;
  int overwrites = 0;
  static std::string name_of(const std::string& p) {
    std::string n = p.substr(p.find_last_of('\\') + 1);
    for (char& c : n) c = (char)tolower((unsigned char)c);
    return n;
  }
  static bool same_ci(const std::string& a, const std::string& b) {
    return a.size() == b.size() && !_stricmp(a.c_str(), b.c_str());
  }
  uint32_t load(const char* guest) {
    std::string p(guest);
    seen.push_back(p);
    for (auto& f : fail)
      if (same_ci(f, p)) return 0;
    for (auto& m : mods)
      if (same_ci(m.path, p)) return m.refs++, m.handle;
    for (auto& m : mods)
      if (name_of(m.path) == name_of(p)) overwrites++;   // (another drive: the image written over the live one)
    mods.push_back({p, next += 0x1000, 1});
    return mods.back().handle;
  }
  void unload(uint32_t h) {
    for (size_t i = 0; i < mods.size(); i++)
      if (mods[i].handle == h && --mods[i].refs == 0) mods.erase(mods.begin() + i);
  }
};

static uint32_t load(dlcreuse::Table& t, Runtime& rt, const char* path, int* rewrites = nullptr) {
  char guest[dlcreuse::kMaxPath + 1];
  strcpy_s(guest, path);
  char copy[dlcreuse::kMaxPath + 1];
  strcpy_s(copy, path);
  bool restored_ok = true;
  uint32_t h = dlcreuse::around_load(
      t, (uint8_t*)guest, copy, [&] { return rt.load(guest); },
      [&](const char*, int, const char*) {
        if (rewrites) ++*rewrites;
      });
  restored_ok = !strcmp(guest, path);
  if (!restored_ok) printf("     guest path left as %s\n", guest);
  check("the guest path is put back after the call", restored_ok);
  return h;
}

static std::string read_file(const char* p) {
  std::ifstream f(p, std::ios::binary);
  std::stringstream s;
  s << f.rdbuf();
  return s.str();
}

int main() {
  // ---- the filter
  char n[dlcreuse::kMaxName + 1];
  auto m = [&](const char* p) { return dlcreuse::match(p, (int)strlen(p), n); };
  check("DLC11:\\dll\\enemy\\DLL_FCskl.dll passes, name dll_fcskl", m("DLC11:\\dll\\enemy\\DLL_FCskl.dll") && !strcmp(n, "dll_fcskl"));
  check("DLC17 variant passes with the same name", m("DLC17:\\dll\\enemy\\DLL_fCskl.dll") && !strcmp(n, "dll_fcskl"));
  const char* refused[] = {
      "game:\\dll\\player\\dllAlucard.dll", "game:\\dll\\enemy\\DLL_FCskl.dll", "DLC5:\\dll\\enemy\\DLL_FCskl.dll",
      "DLC100:\\dll\\enemy\\DLL_FCskl.dll", "DLC11:\\dll\\enemy\\DLL_FCskl", "DLC11:\\dll\\enemy\\DLL_FCskl.DLL",
      "DLC11:\\dll\\enemy\\DLL_FCsklAAAAAAAAAAAAAAAA.dll",   // (25 characters)
      "DLC11:\\dll\\shot\\DLL_FCskl.dll", "DLC11:\\dll\\enemy\\sub\\DLL_FCskl.dll", "DLC11:\\dll\\enemy\\.dll",
      "DLC11:\\dll\\enemy\\DLL FCskl.dll", "DLCab:\\dll\\enemy\\DLL_FCskl.dll", "",
  };
  for (const char* r : refused) {
    char w[160];
    snprintf(w, sizeof w, "refused: '%s'", r);
    check(w, !m(r));
  }
  check("a 24-character name passes", m("DLC11:\\dll\\enemy\\DLL_FCsklAAAAAAAAAAAAAAA.dll"));

  static dlcreuse::Table t;   // (static: ~10 KB)
  // ---- no host library (a clone, or a player module's name): passed through, nothing counted
  {
    fresh(t, &host_none);
    Runtime rt;
    load(t, rt, "DLC11:\\dll\\enemy\\DLL_FCskl.dll");
    load(t, rt, "DLC17:\\dll\\enemy\\DLL_fCskl.dll");
    check("no host library: no slot, the second drive goes through as is (the old overwrite)",
          dlcreuse::used(t) == 0 && rt.overwrites == 1);
  }
  // ---- the host library test runs once per name
  {
    fresh(t, &host_counted);
    g_host_calls = 0;
    Runtime rt;
    for (int i = 0; i < 3; i++) load(t, rt, "DLC11:\\dll\\enemy\\DLL_FCskl.dll");
    load(t, rt, "DLC11:\\dll\\enemy\\DLL_clone.dll");
    load(t, rt, "DLC11:\\dll\\enemy\\DLL_clone.dll");
    check("host library asked once per name (2 names)", g_host_calls == 2);
  }
  // ---- stock first, then the variant
  {
    fresh(t);
    g_logs.clear();
    Runtime rt;
    int rw = 0;
    uint32_t a = load(t, rt, "DLC11:\\dll\\enemy\\DLL_FCskl.dll", &rw);
    uint32_t b = load(t, rt, "DLC17:\\dll\\enemy\\DLL_fCskl.dll", &rw);
    check("stock then variant: the variant's load went to DLC11 (same handle, no overwrite, one rewrite)",
          a && a == b && rt.overwrites == 0 && rw == 1 && rt.seen.size() == 2 && rt.seen[1] == "DLC11:\\dll\\enemy\\DLL_FCskl.dll");
    check("one slot, two references", dlcreuse::used(t) == 1 && t.slots[0].refs == 2 && t.slots[0].handle == a);
    dlcreuse::unloaded(t, b);
    rt.unload(b);
    check("one unload: the slot stays", dlcreuse::used(t) == 1 && t.slots[0].refs == 1);
    dlcreuse::unloaded(t, a);
    rt.unload(a);
    check("the last unload frees the slot", dlcreuse::used(t) == 0 && rt.mods.empty());
    check("a reused slot's freeing is logged once",
          g_logs.size() == 1 && g_logs[0] == "dlc modules: dll_fcskl: the last reference is gone, its slot freed");
    uint32_t c = load(t, rt, "DLC17:\\dll\\enemy\\DLL_fCskl.dll", &rw);
    check("after that the variant's own drive loads fresh (no rewrite)", c && rw == 1 && rt.seen.back() == "DLC17:\\dll\\enemy\\DLL_fCskl.dll");
    dlcreuse::unloaded(t, c);
  }
  // ---- a slot never reused is freed without a log line
  {
    fresh(t);
    g_logs.clear();
    Runtime rt;
    uint32_t a = load(t, rt, "DLC11:\\dll\\enemy\\DLL_FCskl.dll");
    uint32_t b = load(t, rt, "DLC11:\\dll\\enemy\\DLL_FCskl.dll");
    dlcreuse::unloaded(t, a);
    dlcreuse::unloaded(t, b);
    check("one drive only: freed, nothing logged", dlcreuse::used(t) == 0 && g_logs.empty());
  }
  // ---- the variant first, then the stock load
  {
    fresh(t);
    Runtime rt;
    uint32_t a = load(t, rt, "DLC17:\\dll\\enemy\\DLL_fCskl.dll");
    uint32_t b = load(t, rt, "DLC11:\\dll\\enemy\\DLL_FCskl.dll");
    check("variant then stock: the stock load went to DLC17", a == b && rt.overwrites == 0 && rt.seen[1] == "DLC17:\\dll\\enemy\\DLL_fCskl.dll");
  }
  // ---- two variants of one base from one package (same drive, other case: the runtime's own reuse; no rewrite)
  {
    fresh(t);
    Runtime rt;
    int rw = 0;
    uint32_t a = load(t, rt, "DLC17:\\dll\\enemy\\DLL_fCskl.dll", &rw);
    uint32_t b = load(t, rt, "DLC17:\\dll\\enemy\\DLL_FcSkl.dll", &rw);
    uint32_t c = load(t, rt, "DLC11:\\dll\\enemy\\DLL_FCskl.dll", &rw);
    check("two variants and the stock: one module, every load counted", a == b && b == c && t.slots[0].refs == 3 && rt.overwrites == 0);
    check("the same drive in another case is rewritten to the slot's bytes too (harmless) or left: 2 rewrites at most", rw <= 2);
  }
  // ---- the first load fails: the slot is freed, the next is a fresh one
  {
    fresh(t);
    Runtime rt;
    rt.fail.push_back("DLC11:\\dll\\enemy\\DLL_FCskl.dll");
    uint32_t a = load(t, rt, "DLC11:\\dll\\enemy\\DLL_FCskl.dll");
    check("a failed first load frees its slot", a == 0 && dlcreuse::used(t) == 0);
    uint32_t b = load(t, rt, "DLC17:\\dll\\enemy\\DLL_fCskl.dll");
    check("the next load is fresh on its own drive", b && rt.seen.back() == "DLC17:\\dll\\enemy\\DLL_fCskl.dll");
  }
  // ---- a load claims a slot still in flight (two threads: the second waits on the first's path)
  {
    fresh(t);
    dlcreuse::Plan p1 = dlcreuse::begin_load(t, "DLC11:\\dll\\enemy\\DLL_FCskl.dll");
    dlcreuse::Plan p2 = dlcreuse::begin_load(t, "DLC17:\\dll\\enemy\\DLL_fCskl.dll");
    check("in flight: the second load is pointed at the first's path",
          p1.slot == p2.slot && !p1.rewrite && p2.rewrite && !memcmp(p2.path, "DLC11:", 6) && t.slots[p1.slot].inflight == 2);
    dlcreuse::end_load(t, p1, 0);   // (the first fails)
    check("the first failed: the slot stays while the second is in flight", dlcreuse::used(t) == 1);
    dlcreuse::end_load(t, p2, 0);   // (rewritten to the failing path: fails too)
    check("both failed: the slot is freed", dlcreuse::used(t) == 0);
    p1 = dlcreuse::begin_load(t, "DLC11:\\dll\\enemy\\DLL_FCskl.dll");
    dlcreuse::end_load(t, p1, 0x1000);
    p2 = dlcreuse::begin_load(t, "DLC17:\\dll\\enemy\\DLL_fCskl.dll");
    dlcreuse::unloaded(t, 0x1000);   // (the last stand-in goes while the second load is in flight)
    check("unloaded to 0 with a load in flight: the slot stays, its handle cleared",
          dlcreuse::used(t) == 1 && t.slots[p2.slot].handle == 0);
    dlcreuse::end_load(t, p2, 0x2000);   // (the runtime loaded it fresh: a new handle)
    check("the in-flight load's new handle is the slot's", t.slots[p2.slot].handle == 0x2000 && t.slots[p2.slot].refs == 1);
    g_logs.clear();
    dlcreuse::Plan p3 = dlcreuse::begin_load(t, "DLC11:\\dll\\enemy\\DLL_FCskl.dll");
    dlcreuse::end_load(t, p3, 0x3000);
    check("a reused load with another handle: not counted, logged once",
          t.slots[p2.slot].refs == 1 && g_logs.size() == 1 && g_logs[0].find("another handle") != std::string::npos);
    dlcreuse::unloaded(t, 0x2000);
    check("then the slot is freed", dlcreuse::used(t) == 0);
  }
  // ---- unload: a stray handle is ignored
  {
    fresh(t);
    Runtime rt;
    uint32_t a = load(t, rt, "DLC11:\\dll\\enemy\\DLL_FCskl.dll");
    dlcreuse::unloaded(t, 0x12345678);
    dlcreuse::unloaded(t, 0);
    check("a stray handle and 0 change nothing", dlcreuse::used(t) == 1 && t.slots[0].refs == 1 && t.slots[0].handle == a);
  }
  // ---- another length on the loaded slot: no rewrite, logged once
  {
    fresh(t);
    g_logs.clear();
    dlcreuse::Plan p1 = dlcreuse::begin_load(t, "DLC11:\\dll\\enemy\\DLL_FCskl.dll");
    dlcreuse::end_load(t, p1, 0x1000);
    memcpy(t.slots[p1.slot].path + t.slots[p1.slot].len, "x", 2);   // (a slot path of another length, as another drive
    t.slots[p1.slot].len++;                                           //  format would give)
    dlcreuse::Plan p2 = dlcreuse::begin_load(t, "DLC17:\\dll\\enemy\\DLL_fCskl.dll");
    check("another length: passed through, logged", p2.slot < 0 && !p2.rewrite && g_logs.size() == 1);
  }
  // ---- a full table
  {
    fresh(t);
    g_logs.clear();
    for (int i = 0; i < dlcreuse::kMaxSlots; i++) {
      char p[64];
      snprintf(p, sizeof p, "DLC11:\\dll\\enemy\\DLL_E%02d.dll", i);
      dlcreuse::end_load(t, dlcreuse::begin_load(t, p), 0x1000 + i);
    }
    dlcreuse::Plan p = dlcreuse::begin_load(t, "DLC11:\\dll\\enemy\\DLL_FCskl.dll");
    dlcreuse::Plan q = dlcreuse::begin_load(t, "DLC11:\\dll\\enemy\\DLL_FCzombi.dll");
    check("a full table passes through and logs once", p.slot < 0 && q.slot < 0 && g_logs.size() == 1 &&
                                                         dlcreuse::used(t) == dlcreuse::kMaxSlots);
  }
  // ---- threads: stock and variant spawned at once, many times; never an overwrite, every slot freed
  {
    fresh(t);
    Runtime rt;
    SRWLOCK rl = SRWLOCK_INIT;   // (the fake runtime's own lock)
    int over = 0;
    for (int round = 0; round < 200; round++) {
      uint32_t hs[4] = {};
      std::vector<std::thread> th;
      const char* ps[4] = {"DLC11:\\dll\\enemy\\DLL_FCskl.dll", "DLC17:\\dll\\enemy\\DLL_fCskl.dll",
                           "DLC17:\\dll\\enemy\\DLL_FCSKL.dll", "DLC09:\\dll\\enemy\\DLL_fcskl.dll"};
      for (int i = 0; i < 4; i++)
        th.emplace_back([&, i] {
          char guest[64], copy[64];
          strcpy_s(guest, ps[i]);
          strcpy_s(copy, ps[i]);
          hs[i] = dlcreuse::around_load(
              t, (uint8_t*)guest, copy,
              [&] {
                AcquireSRWLockExclusive(&rl);
                uint32_t h = rt.load(guest);
                ReleaseSRWLockExclusive(&rl);
                return h;
              },
              [](const char*, int, const char*) {});
        });
      for (auto& x : th) x.join();
      over += rt.overwrites;
      rt.overwrites = 0;
      for (int i = 0; i < 4; i++) {
        dlcreuse::unloaded(t, hs[i]);
        rt.unload(hs[i]);
      }
    }
    check("threads: 200 rounds of 4 drives at once, no overwrite, every slot freed, the runtime empty",
          over == 0 && dlcreuse::used(t) == 0 && rt.mods.empty());
  }

  // ---- by source
  const std::string feats = read_file("../../features.h"), cpp = read_file("../../hodproxy.cpp"),
                    masks = read_file("../../hubmasks.h");
  check("features.h: load row 826565F0, order 5",
        feats.find("{\"dlc-module-reuse\", 0x826565F0, 0x130, 0xAC4D7500B6DD9028ull, 5, &dlcmod::load,") != std::string::npos);
  check("features.h: load row 826565A8, order 5",
        feats.find("{\"dlc-module-reuse\", 0x826565A8, 0x130, 0x0D52C89524A4A8A8ull, 5, &dlcmod::load,") != std::string::npos);
  check("features.h: unload row 82656530, order 5",
        feats.find("{\"dlc-module-reuse\", 0x82656530, 0x100, 0x927FC2A3E3C03611ull, 5, &dlcmod::unload,") != std::string::npos);
  check("features.h: the code check covers the three wrappers",
        feats.find("kWrappers[] = {0x826565F0, 0x826565A8, 0x82656530}") != std::string::npos);
  check("hodproxy.cpp: implied always", cpp.find("std::string add = \",dlc-module-reuse\";") != std::string::npos);
  check("hubmasks.h: 82656530 has its guest check", masks.find("{0x82656530, 0x100,") != std::string::npos);

  printf("%d of %d checks passed\n", g_n - g_fail, g_n);
  return g_fail ? 1 : 0;
}
