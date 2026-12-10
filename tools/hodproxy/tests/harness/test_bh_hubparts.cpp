// Offline harness for tools/hodproxy/hub.h's boot with Spec::part (B-proxy-feature-id-sharing): a hook that names a
// part and can't be installed turns off only that part's hooks (logged as a "features: warning:" line the Mod Loader
// shows), while a plain hook that can't be installed still turns its whole feature off. The fake game functions are
// byte arrays inside this exe's image (boot only accepts host code inside the exe); nothing here calls them.
// usage (from tools\hodproxy\tests\harness): out\test_bh_hubparts.exe   (exit 0 when every check passed)
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <array>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <regex>
#include <string>
#include <vector>

static std::string g_logtext;
static void logf(const char* fmt, ...) {
  char buf[1024];
  va_list a;
  va_start(a, fmt);
  vsnprintf(buf, sizeof buf, fmt, a);
  va_end(a);
  g_logtext += buf;
  g_logtext += '\n';
}
static bool readable(const void* p, size_t n) {
  MEMORY_BASIC_INFORMATION mi;
  return p && VirtualQuery(p, &mi, sizeof mi) && mi.State == MEM_COMMIT &&
         (uintptr_t)p + n <= (uintptr_t)mi.BaseAddress + mi.RegionSize;
}
namespace collshapes {
inline uint64_t fnv64(const void* p, size_t n) {
  uint64_t h = 0xcbf29ce484222325ull;
  for (size_t i = 0; i < n; i++) h = (h ^ ((const uint8_t*)p)[i]) * 0x100000001b3ull;
  return h;
}
}  // namespace collshapes
#include "../../../../tools/hodproxy/hub.h"

static int g_fail, g_pass;
#define CHECK(c, what)                                \
  do {                                                \
    if (c) {                                          \
      g_pass++;                                       \
    } else {                                          \
      g_fail++;                                       \
      printf("FAIL %s (line %d)\n", what, __LINE__);  \
    }                                                 \
  } while (0)

static int count(const std::string& s, const std::string& what) {
  int n = 0;
  for (size_t at = s.find(what); at != std::string::npos; at = s.find(what, at + 1)) n++;
  return n;
}

// a movable prologue (the hub self-check's: 18 bytes), padded; and one that starts with a call (refused)
#define GOOD {0x56, 0x57, 0x48, 0x83, 0xEC, 0x28, 0x48, 0x89, 0xD6, 0x48, 0x89, 0xCF, 0x8B, 0x81, 0, 0, 0, 0, 0xC3}
#define BAD {0xE8, 0, 0, 0, 0, 0xC3}
alignas(16) static uint8_t fA[64] = GOOD, fB[64] = GOOD, fC[64] = BAD, fD[64] = GOOD, fE[64] = BAD, fF[64] = GOOD,
                           fG[64] = GOOD;
struct Map {
  uint32_t guest;
  uint8_t* host;
};
static const Map kMap[] = {{0x82000A00, fA}, {0x82000B00, fB}, {0x82000C00, fC}, {0x82000D00, fD},
                           {0x82000E00, fE}, {0x82000F00, fF}, {0x82001000, fG}};   // (0x82001100: not mapped)
static hub::Fn get(void*, uint32_t guest) {
  for (const Map& m : kMap)
    if (m.guest == guest) return (hub::Fn)m.host;
  return nullptr;
}
static void hnd(const hub::Next& next, void* c, uint8_t* b) { next(c, b); }

static bool hooked(uint32_t g) {
  for (int h = 0; h < hub::g_nhooks; h++)
    if (hub::g_hooks[h].guest == g) return true;
  return false;
}

int main() {
  using hub::Spec;
  // f: a plain hook, part p's good hook listed before its refused one, part q (good)
  // g: a plain hook refused: the whole feature off, as before
  // h: part p's hook on a function the exe doesn't have, and a plain good hook
  static const Spec kSpecs[] = {
      {"f", 0x82000A00, 64, 0, 50, &hnd, "a plain"},
      {"f", 0x82000B00, 64, 0, 50, &hnd, "b part p", nullptr, "p"},
      {"f", 0x82000C00, 64, 0, 50, &hnd, "c part p (refused)", nullptr, "p"},
      {"f", 0x82000D00, 64, 0, 50, &hnd, "d part q", nullptr, "q"},
      {"g", 0x82000E00, 64, 0, 50, &hnd, "e plain (refused)"},
      {"g", 0x82000F00, 64, 0, 50, &hnd, "f plain"},
      {"h", 0x82001100, 64, 0, 50, &hnd, "missing part p", nullptr, "p"},
      {"h", 0x82001000, 64, 0, 50, &hnd, "g plain"},
  };
  SetEnvironmentVariableA("HOD_FEATURES", "f, g,h");
  SetEnvironmentVariableA("HOD_FEATURE_DATA", nullptr);
  CHECK(hub::part_on("f", "p") && hub::part_on(nullptr, "p") && hub::part_on("f", nullptr), "before boot every part is on");
  hub::boot(&get, nullptr, nullptr, kSpecs, (int)(sizeof kSpecs / sizeof kSpecs[0]), hub::Services{}, nullptr, 0, nullptr);

  // the parts
  CHECK(!hub::part_on("f", "p"), "f's part p is off (its second hook was refused)");
  CHECK(hub::part_on("f", "q"), "f's part q stays on");
  CHECK(!hub::part_on("h", "p"), "h's part p is off (not a function of the exe)");
  CHECK(hub::part_on("g", "p"), "a part named only by another feature: on for g");
  CHECK(hub::g_nparts_off == 2, "two parts off");

  // the hooks: f's plain and q, h's plain; not part p's good hook (B), not g's (the feature is off)
  CHECK(hooked(0x82000A00) && hooked(0x82000D00) && hooked(0x82001000), "f's plain, f's part q and h's plain are hooked");
  CHECK(!hooked(0x82000B00) && !hooked(0x82000C00), "neither hook of f's part p is installed");
  CHECK(!hooked(0x82000E00) && !hooked(0x82000F00), "g's hooks are not installed (g off)");
  CHECK(hub::g_nhooks == 3, "three hooked functions");

  // the log
  std::regex warn_re(R"(^features: warning: ([a-z0-9-]+): (.+?)\s*$)");   // (hodmods.py PROXY_WARN_RE)
  std::regex off_re(R"(^features: ([a-z0-9-]+) off \((.+)\)\s*$)");      // (hodmods.py PROXY_OFF_RE)
  std::vector<std::string> warns, offs;
  for (size_t p = 0; p < g_logtext.size();) {
    size_t e = g_logtext.find('\n', p);
    std::string ln = g_logtext.substr(p, e - p);
    p = e + 1;
    std::smatch m;
    if (std::regex_match(ln, m, warn_re)) warns.push_back(m[1].str() + "|" + m[2].str());
    if (std::regex_match(ln, m, off_re)) offs.push_back(m[1].str() + "|" + m[2].str());
  }
  CHECK(warns.size() == 2 &&
            warns[0] == "f|part p off (sub_82000C00 starts with an instruction the hub does not move): its hooks are "
                        "left out, the rest of f runs" &&
            warns[1] == "h|part p off (sub_82001100 is not a function of the exe here): its hooks are left out, the "
                        "rest of h runs",
        "one loader warning per part off, naming the function and why");
  CHECK(offs.size() == 1 && offs[0] == "g|sub_82000E00 starts with an instruction the hub does not move",
        "only g reads as a feature off");
  CHECK(count(g_logtext, "features: on (f: 2 hooks, h: 1 hook; 3 hooked functions") == 1, "the on line counts installed hooks");
  CHECK(count(g_logtext, "features: rows of f: a plain 82000A00, d part q 82000D00\n") == 1 &&
            count(g_logtext, "features: rows of h: g plain 82001000\n") == 1,
        "the rows lines name only installed hooks");
  CHECK(hub::g_ngpairs == 3, "the guest check covers the installed hooks only");

  if (g_fail) printf("--- log ---\n%s", g_logtext.c_str());
  printf("%d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
