// Offline harness for tools/hodproxy/hub.h's guest check (PLAYER_LOG_2026-12-02.md 1.7): every hooked function's guest
// code against hubmasks.h's gsize/gfnv, at the first chain call. The game's title update 2 image
// (work/re/default_image.bin) sits in a fake guest space at 0x82000000.
// usage (from tools\hodproxy\tests\harness): out\test_bh_hubguest.exe   (exit 0 when every check passed)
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
static int g_orig_calls;
static void fake_original(void*, uint8_t*) { g_orig_calls++; }

int main() {
  FILE* f = fopen("..\\..\\..\\..\\work\\re\\default_image.bin", "rb");
  if (!f) {   // (the game's memory image is game data, not in the repository: a clean clone skips this suite)
    printf("SKIPPED: no work\\re\\default_image.bin (the game's memory image, made locally; run from tools\\hodproxy\\tests\\harness)\n0 passed, 0 failed\n");
    return 0;
  }
  std::vector<uint8_t> img;
  uint8_t buf[65536];
  size_t n;
  while ((n = fread(buf, 1, sizeof buf, f)) > 0) img.insert(img.end(), buf, buf + n);
  fclose(f);
  // the image in committed memory; base + 0x82000000 is its first byte
  uint8_t* mem = (uint8_t*)VirtualAlloc(nullptr, img.size(), MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
  memcpy(mem, img.data(), img.size());
  uint8_t* base = mem - 0x82000000u;

  // the generated table (gen_hubmasks.py: it grows with each hooked function; 103 entries 2026-12-06), the design's
  // example hash
  uint32_t total = 0, nent = 0;
  for (const hubmasks::Entry& e : hubmasks::kEntries) total += e.gsize, nent++;
  CHECK(nent >= 71 && total >= 53576 && nent == sizeof hubmasks::kEntries / sizeof hubmasks::kEntries[0],
        "hubmasks: at least the first 71 functions (53,576 bytes of guest code)");
  const std::string all_n = "all " + std::to_string(nent) + " hooked functions";
  const hubmasks::Entry* ex = hubmasks::find(0x8244CA98);
  CHECK(ex && ex->gsize == 0x3F0 && ex->gfnv == 0x8150691A712F6EECull, "hubmasks: sub_8244CA98's guest size and hash");

  // pairs as boot makes them: every table function under feature "a", two of them also under "b", one listed twice
  std::vector<hub::GuestPair> pairs;
  for (const hubmasks::Entry& e : hubmasks::kEntries) pairs.push_back({"a", e.guest});
  pairs.push_back({"b", 0x8244CA98});
  pairs.push_back({"b", 0x8244CA98});
  pairs.push_back({"b", hubmasks::kEntries[0].guest});
  hub::g_gpairs = pairs.data();
  hub::g_ngpairs = (int)pairs.size();

  // 1. the image as it is: one line, no warning
  g_logtext.clear();
  hub::guest_check(base);
  CHECK(g_logtext == "features: game code: " + all_n + " are HarmonyRecomp v0.6.0's (title update 2)\n",
        "the TU2 image: every table function matches");

  // 2. one byte of sub_8244CA98 changed: a warning per feature, once each, in the loader's form
  base[0x8244CA98 + 0x100] ^= 0x40;
  g_logtext.clear();
  hub::guest_check(base);
  CHECK(count(g_logtext, "features: warning: a: sub_8244CA98: the game's own code is not HarmonyRecomp v0.6.0's") == 1 &&
            count(g_logtext, "features: warning: b: sub_8244CA98: ") == 1 && count(g_logtext, "warning") == 2,
        "a changed function: one warning per feature");
  CHECK(count(g_logtext, "features: game code: " + std::to_string(nent - 1) + " of " + std::to_string(nent) +
                             " hooked functions are HarmonyRecomp v0.6.0's (title update 2); 1 differ, "
                         "0 could not be read, 0 not in the table") == 1,
        "a changed function: the summary");
  std::regex warn_re(R"(^features: warning: ([a-z0-9-]+): (.+?)\s*$)");   // (hodmods.py PROXY_WARN_RE)
  std::regex off_re(R"(^features: ([a-z0-9-]+) off \((.+)\)\s*$)");
  std::smatch m;
  std::string first = g_logtext.substr(0, g_logtext.find('\n'));
  CHECK(std::regex_match(first, m, warn_re) && m[1] == "a" && m[2].str().find("sub_8244CA98") == 0,
        "the warning matches the Mod Loader's PROXY_WARN_RE");
  CHECK(first.find("differs from HarmonyRecomp") == std::string::npos,
        "the warning avoids the Setup wording's key (the loader's old note applies)");
  base[0x8244CA98 + 0x100] ^= 0x40;

  // 3. a function past the end of committed memory: not read, not a warning
  uint32_t last = 0;
  const hubmasks::Entry* le = nullptr;
  for (const hubmasks::Entry& e : hubmasks::kEntries)
    if (e.guest > last) last = e.guest, le = &e;
  uint8_t* small = (uint8_t*)VirtualAlloc(nullptr, 0x10000, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
  uint8_t* base2 = small + 0x10000 - le->gsize / 2 - last;   // (the last function straddles the end of the block)
  hub::GuestPair one[] = {{"c", last}};
  hub::g_gpairs = one;
  hub::g_ngpairs = 1;
  g_logtext.clear();
  hub::guest_check(base2);
  CHECK(g_logtext == "features: game code: 0 of 1 hooked functions are HarmonyRecomp v0.6.0's (title update 2); 0 differ, "
                     "1 could not be read, 0 not in the table (not checked)\n",
        "unreadable guest code: counted, no warning");

  // 4. a function not in the table
  hub::GuestPair unk[] = {{"d", 0x82220000}, {"d", 0x8244CA98}};
  hub::g_gpairs = unk;
  hub::g_ngpairs = 2;
  g_logtext.clear();
  hub::guest_check(base);
  CHECK(count(g_logtext, "1 of 2 hooked functions are HarmonyRecomp v0.6.0's (title update 2); 0 differ, 0 could not be read, "
                         "1 not in the table") == 1 && count(g_logtext, "warning") == 0,
        "a function the table lacks: counted, no warning");

  // 5. the trigger: the first chain call checks once (not before arming, not with no guest base)
  hub::g_gpairs = pairs.data();
  hub::g_ngpairs = (int)pairs.size();
  hub::g_hooks[0] = hub::HookRt{};
  hub::g_hooks[0].original = &fake_original;
  hub::g_nhooks = 1;
  uint64_t ctx[8] = {};
  g_logtext.clear();
  hub::g_gstate = 0;
  hub::kEntries[0](ctx, base);
  CHECK(g_logtext.empty() && g_orig_calls == 1, "not armed (boot's self-check, or no hooks): no check");
  hub::g_gstate = 1;
  hub::kEntries[0](ctx, nullptr);
  CHECK(g_logtext.empty() && hub::g_gstate == 1 && g_orig_calls == 2, "no guest base: no check, still armed");
  hub::kEntries[0](ctx, base);
  hub::kEntries[0](ctx, base);
  CHECK(count(g_logtext, "features: game code: " + all_n) == 1 && hub::g_gstate == 2 && g_orig_calls == 4,
        "armed: the first call checks once, the chain runs each time");
  CHECK(!std::regex_search(g_logtext, off_re), "no line reads as a feature off");

  printf("%d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
