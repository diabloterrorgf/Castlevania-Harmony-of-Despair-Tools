// The library parts in windows_kit/std/openhod_more.h, run as a program of their own (test_pc_modules.py builds it with the kit alone).
// Ends with the number of the first check that fails, 0 when all hold.
#include <cmath>
#include <cstdio>
#include <cstring>
#include <unordered_map>

static int alive = 0;
struct Counted {   // (every value made is destroyed once)
  int v = 0;
  Counted() { ++alive; }
  Counted(const Counted& o) : v(o.v) { ++alive; }
  ~Counted() { --alive; }
};

static unsigned g_random = 12345;
static unsigned any() { return g_random = g_random * 1664525u + 1013904223u; }

static int table() {
  constexpr unsigned kKeys = 700;
  static bool there[kKeys];
  static int value[kKeys];
  static bool seen[kKeys];
  unsigned count = 0;
  {
    std::unordered_map<unsigned, Counted> map;
    if (map.begin() != map.end() || map.erase(3u) || map.count(3u) || !map.empty()) return 1;
    for (int round = 0; round < 60000; ++round) {
      const unsigned k = any() / 7 % kKeys, key = k * 0x10000u + 0x40;   // (as guest addresses are: many low bits the same)
      switch (any() / 11 % 5) {
        case 0: case 1: case 2:
          if (!there[k]) { there[k] = true; ++count; }
          map[key].v = value[k] = round;
          break;
        case 3:
          if (map.erase(key) != there[k]) return 2;
          if (there[k]) { there[k] = false; --count; }
          break;
        default: {
          auto it = map.find(key);
          if ((it != map.end()) != there[k] || map.count(key) != there[k]) return 3;
          if (there[k] && (it->first != key || it->second.v != value[k])) return 4;
        }
      }
      if (map.size() != count || alive != int(count)) return 5;
      if (round % 3000 == 2999) {   // (all of them once, and every third one out on the way)
        memset(seen, 0, sizeof seen);
        unsigned met = 0;
        for (auto it = map.begin(); it != map.end();) {
          const unsigned at = (it->first - 0x40) / 0x10000u;
          if (at >= kKeys || seen[at] || !there[at] || it->second.v != value[at]) return 6;
          seen[at] = true;
          if (++met % 3) it = std::next(it);
          else { it = map.erase(it); there[at] = false; --count; }
        }
        if (met != count + met / 3) return 7;
      }
    }
    Counted* kept = &map[0x99u];   // (a value stays where it is while others come)
    for (unsigned i = 0; i < 5000; ++i) map[0x80000000u + i];
    if (kept != &map[0x99u]) return 8;
    map.clear();
    if (alive || map.size() || map.begin() != map.end()) return 9;
    map[1u].v = 5;
    if (map.size() != 1 || map.find(1u)->second.v != 5) return 10;
  }
  return alive ? 11 : 0;
}

static int text() {
  char out[16];
  if (snprintf(out, sizeof out, "VX_%s_S%02d", "Bat", 7) != 10 || strcmp(out, "VX_Bat_S07")) return 20;
  if (snprintf(out, 4, "%s", "longer") != 6 || strcmp(out, "lon")) return 21;
  if (snprintf(out, sizeof out, "%.*s\\VXJ%s", 2, "abcd", "_x") != 8 || strcmp(out, "ab\\VXJ_x")) return 22;
  int a = 0, b = 0;
  if (sscanf("12:-34", "%d:%d", &a, &b) != 2 || a != 12 || b != -34) return 23;
  if (sscanf("12", "%d:%d", &a, &b) != 1) return 24;
  const char* path = "a_b\\c_d";
  if (strrchr(path, '\\') != path + 3 || strchr(path, '_') != path + 1 || strnlen(path, 3) != 3 || strncmp(path, "a_x", 2)) return 25;
  return 0;
}

static int numbers() {
  volatile double none = 0.0;
  const double nan = none / none;
  if (std::isfinite(nan) || std::isfinite(1.0 / none) || !std::isfinite(none)) return 30;
  if (std::fmin(nan, 2.0) != 2.0 || std::fmax(3.0, nan) != 3.0 || std::fmin(1.0f, 2.0f) != 1.0f || std::fmax(-1.0, -2.0) != -1.0) return 31;
  if (std::hypot(3.0, 4.0) != 5.0 || std::hypot(3.0f, 4.0f) != 5.0f || std::fmod(7.5, 2.0) != 1.5 || std::round(-2.5) != -3.0) return 32;
  if (std::copysign(2.0, -0.0) != -2.0 || std::fabs(std::sin(0.5f) - 0.47942555f) > 1e-6f || std::fabs(std::atan2(1.0, 1.0) - 0.78539816339744831) > 1e-15) return 33;
  return 0;
}

extern "C" [[noreturn]] __declspec(dllimport) void __stdcall ExitProcess(unsigned);
extern "C" void TestStart() {
  int bad = table();
  if (!bad) bad = text();
  if (!bad) bad = numbers();
  ExitProcess(static_cast<unsigned>(bad));
}
