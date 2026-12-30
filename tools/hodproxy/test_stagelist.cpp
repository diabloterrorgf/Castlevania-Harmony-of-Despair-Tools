// Offline harness for stagelist.h (stage-list-99: Select a Chapter holds 99 entries; DLC_99_AND_HODPATCH.md §7.2). Built
// and run by tools/hodlib/test_stagelist.py, which also checks the site table against HarmonyRecomp v0.6.0's exe. No game:
// each function is a buffer of filler bytes with the table's forms placed in it.
#include <windows.h>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <map>
#include <vector>

static char g_last_log[400];
static void logf(const char* f, ...) {
  va_list a;
  va_start(a, f);
  vsnprintf(g_last_log, sizeof g_last_log, f, a);
  va_end(a);
  printf("  log: %s\n", g_last_log);
}
static bool readable(const void*, size_t) { return true; }
#define STAGELIST_NO_STOP 1
#include "stagelist.h"

using namespace stagelist;
static int g_fail, g_pass;
static void check(const char* what, bool ok) {
  ok ? g_pass++ : g_fail++;
  printf("%s %s\n", ok ? "ok  " : "FAIL", what);
}

// fake host code: one buffer per guest function, 0xCC filler, each row's form placed `count` times from offset 32
struct Fake {
  std::map<uint32_t, std::vector<uint8_t>> fn;
  std::map<uint32_t, size_t> used;
  void build() {
    fn.clear();
    used.clear();
    for (const Site& s : kSites) {
      auto& v = fn[s.guest];
      if (v.empty()) v.assign(0x400, 0xCC), used[s.guest] = 32;
      for (int k = 0; k < s.count; k++) {
        size_t at = used[s.guest];
        memcpy(v.data() + at, s.bytes, s.n);
        used[s.guest] = at + s.n + 3;
      }
    }
  }
  Range range(uint32_t g) {
    auto it = fn.find(g);
    if (it == fn.end()) return {nullptr, nullptr};
    return {it->second.data(), it->second.data() + it->second.size()};
  }
  uint32_t imm_at(uint32_t g, size_t off) {
    uint32_t v;
    memcpy(&v, fn[g].data() + off, 4);
    return v;
  }
};

int main() {
  Fake f;
  char why[200];
  std::vector<Write> w;
  auto rf = [&](uint32_t g) { return f.range(g); };

  // the table itself
  int sites = 0, fns = 0;
  std::vector<uint32_t> seen;
  for (const Site& s : kSites) {
    sites += s.count;
    if (std::find(seen.begin(), seen.end(), s.guest) == seen.end()) seen.push_back(s.guest), fns++;
  }
  check("the table: 33 sites in 10 functions (DLC_99 §7.2, the older PC build)", sites == 33 && fns == 10);
  bool sizes = false;
  for (const Site& s : kSites) sizes = sizes || (s.from == kOldSize && s.to == kNewSize);
  check("the table: the allocation 924 -> 2532", sizes);
  bool moves = true;
  for (const Site& s : kSites)
    if (s.from >= 0x374 && s.from <= 0x39C) moves = moves && s.to == s.from + 1608;
  check("the table: every field +884..+924 moves by 1608 (67 slots x 24)", moves);
  bool counts = true;
  for (const Site& s : kSites)
    if (s.from == 0x20 || s.from == 0x1F) counts = counts && s.to == s.from + 67;
  check("the table: the slot counts 32 -> 99 and 31 -> 98", counts);

  // a whole plan
  f.build();
  bool ok = plan(rf, w, why, sizeof why);
  check("plan: every form found as often as the table says", ok && w.size() == 33);
  ok = apply(w);   // (heap memory: VirtualProtect works on it too)
  bool all = ok;
  for (const Site& s : kSites) {
    size_t at = 32;
    for (const Site& t : kSites) {   // (where build() put this row's first copy)
      if (&t == &s) break;
      if (t.guest == s.guest) at += (t.n + 3) * t.count;
    }
    for (int k = 0; k < s.count; k++) all = all && f.imm_at(s.guest, at + (s.n + 3) * k + s.at) == s.to;
  }
  check("apply: every immediate now holds its new value", all);
  MEMORY_BASIC_INFORMATION mi;
  VirtualQuery(f.fn.begin()->second.data(), &mi, sizeof mi);
  check("apply: the pages got their own protection back", mi.Protect == PAGE_READWRITE);
  f.build();
  check("apply: the filler around the sites is untouched", f.fn[0x82414908][31] == 0xCC);

  // refusals: nothing written
  f.build();
  auto& v = f.fn[0x82414908];
  memcpy(v.data() + 0x300, kSites[17].bytes, kSites[17].n);   // (a sixth mov eax,0x398 in sub_82414908)
  check("plan: one copy too many refuses the whole patch", !plan(rf, w, why, sizeof why) && w.empty() &&
                                                                 strstr(why, "sub_82414908") && strstr(why, "over"));
  f.build();
  memset(f.fn[0x82417E48].data() + 32, 0xCC, 8);   // (the allocation size form gone)
  check("plan: a form that is missing refuses the whole patch", !plan(rf, w, why, sizeof why) && w.empty() &&
                                                                    strstr(why, "sub_82417E48"));
  f.build();
  f.fn.erase(0x82415010);
  check("plan: a function that isn't found refuses", !plan(rf, w, why, sizeof why) && strstr(why, "not found"));
  f.build();
  auto& p = f.fn[0x824159E0];
  memset(p.data() + 32, 0xCC, 5);
  memcpy(p.data() + 4, kSites[25].bytes, kSites[25].n);   // (the form in the function's first 16 bytes)
  check("plan: a site in the prologue refuses (the hub's jump lives there)", !plan(rf, w, why, sizeof why) &&
                                                                                 strstr(why, "first 16 bytes"));
  // boot's off line (no exe functions here: the dispatcher answers null)
  stagelist::boot([](void*, uint32_t) -> void* { return nullptr; }, nullptr);
  check("boot: off with a line (and the game stopped) when a function is not found",
        strstr(g_last_log, "stage-list-99: off (") && strstr(g_last_log, "the game is stopped"));
  check("boot: a refused boot leaves the shared grow value 0 (the panel hook keeps the game's layout)",
        selectgrow::g_grow == 0);
  check("the mark the Mod Loader looks for", !strcmp(kMark, "hodstagelist99 1") && !strcmp(kId, "stage-list-99"));

  printf("%d passed, %d failed\n", g_pass, g_fail);
  if (!g_fail) printf("passed\n");
  return g_fail ? 1 : 0;
}
