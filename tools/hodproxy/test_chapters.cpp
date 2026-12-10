// Offline harness for chapters.h (chapters 33-99 in single player; DLC_99_AND_HODPATCH.md §11.3 step 3). Built and run
// by tools/hodlib/test_chapters_proxy.py. No game, no exe code: each hooked function's original is a stand-in that does
// what the game's code does with the save slots (read, compare, write), on a fake guest memory, and the store's file
// goes to a temporary content root.
#include <windows.h>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>

static uint64_t& reg(void* ctx, int n) { return ((uint64_t*)ctx)[n]; }
static int g_logs;
static char g_last_log[400];
static void logf(const char* f, ...) {
  va_list a;
  va_start(a, f);
  vsnprintf(g_last_log, sizeof g_last_log, f, a);
  va_end(a);
  printf("  log: %s\n", g_last_log);
  g_logs++;
}
namespace hub {
using Fn = void (*)(void* ctx, uint8_t* base);
struct Next {
  Fn fn;
  void operator()(void* c, uint8_t* b) const { fn(c, b); }
};
// the BGM table lookup (sub_82599228) stand-in: the keys in g_table answer an index, others -1; it clobbers r3-r10 as a
// guest call on the hook's context could
static uint32_t g_table[4];
static int g_calls;
static bool call(void* ctx, uint8_t*, uint32_t guest, const uint64_t* args, int n, uint64_t* r3 = nullptr,
                 const double* = nullptr, double* = nullptr) {
  g_calls++;
  if (guest != 0x82599228u || n != 1) return false;
  int32_t idx = -1;
  for (int i = 0; i < 4; i++)
    if (g_table[i] && g_table[i] == (uint32_t)args[0]) idx = i;
  for (int r = 3; r <= 10; r++) ((uint64_t*)ctx)[r] = 0xDEADu;
  if (r3) *r3 = (uint64_t)(int64_t)idx;
  return true;
}
}  // namespace hub
static std::wstring g_root;
static bool test_root(wchar_t* out, size_t n) {
  if (g_root.empty()) return false;
  wcsncpy_s(out, n, g_root.c_str(), _TRUNCATE);
  return true;
}
#define CHAPTERS_ROOT test_root
#include "hubcore.h"
#include "chapters.h"

using namespace chapters;
using hub::g_table;
using hub::g_calls;
static int g_fail, g_pass;
static void check(const char* what, bool ok) {
  ok ? g_pass++ : g_fail++;
  printf("%s %s\n", ok ? "ok  " : "FAIL", what);
}

static uint8_t* g_b;
static void commit(uint32_t a, uint32_t n) { VirtualAlloc(g_b + a, n, MEM_COMMIT, PAGE_READWRITE); }
static void w32(uint32_t a, uint32_t v) { *(uint32_t*)(g_b + a) = _byteswap_ulong(v); }
static uint32_t r32(uint32_t a) { return _byteswap_ulong(*(uint32_t*)(g_b + a)); }
static void w8(uint32_t a, uint8_t v) { g_b[a] = v; }

constexpr uint32_t kMgr = 0x50000000, kList = 0x50001000, kEntries = 0x50002000, kTask = 0x50003000;
constexpr uint32_t kScreen = 0x50004000, kRows = 0x50005000;

static uint64_t g_ctx[64];
static int g_orig;   // (times a stand-in original ran)
static void orig_nop(void*, uint8_t*) { g_orig++; }

// ---- the stage task's state 18 as the game runs it (0x8247B5B4..0x8247B718): time and score from the task
static int32_t g_time = 12345, g_score = 5000;
static void orig_task(void* c, uint8_t* b) {
  g_orig++;
  uint32_t t = (uint32_t)reg(c, 3);
  if (r32(t + 32) != 18) return;   // (another state: not the record writes)
  int32_t result = (int32_t)r32(t + 148);
  if (r32(kGameData + 4024) == 2 || !(result == 1 || result == -1 || result == -2 || result == -4)) return;
  if (b[kGameData + 4040]) return;
  uint32_t ch = r32(r32(kStageMgrPtr) + 16);
  int d = b[kGameData + 4036] != 0;
  if (result == 1) {
    uint32_t a = kSave + 4 * (2 * (ch - 1) + d + 3319);
    if (g_time < (int32_t)r32(a)) w32(a, (uint32_t)g_time);
  }
  uint32_t a = kSave + 4 * (2 * (ch - 1) + d + 3255);
  if (g_score > (int32_t)r32(a)) w32(a, (uint32_t)g_score);
  w32(t + 32, 20);
}
// ---- stage start: the BGM keys it read
static uint32_t g_keys[3];
static void orig_start(void* c, uint8_t* b) {
  g_orig++;
  uint32_t mgr = r32(kStageMgrPtr);
  uint32_t ch = r32(r32(r32(mgr + 204) + 4 * (uint32_t)reg(c, 3)));
  for (int i = 0; i < 3; i++) g_keys[i] = r32(kSave + kBgmKeys + 12 * ch + 4 * i);
  w32(mgr + 12, (uint32_t)reg(c, 3));
  w32(mgr + 16, ch);
}
// ---- the score panel: what each row read (high score, best time)
static int32_t g_shown[2][2];
static void orig_panel(void* c, uint8_t* b) {
  g_orig++;
  uint32_t s = (uint32_t)reg(c, 3), first = (uint32_t)reg(c, 4), tab = r32(s + 96);
  // (the game's panel as stage-list-99 leaves it: its list immediates moved by the growth when that is on)
  uint32_t lo = r32(s + 16 * tab + selectgrow::g_grow + 892), hi = r32(s + 16 * tab + selectgrow::g_grow + 896);
  int n = (int)((hi - lo) >> 3), rows = n > 2 ? 2 : n;
  for (int k = 0; k < rows; k++) {
    uint32_t ch = r32(lo + 8 * (first + k));
    g_shown[k][0] = (int32_t)r32(kSave + 4 * (2 * (ch - 1) + tab + 3255));
    g_shown[k][1] = (int32_t)r32(kSave + 4 * (2 * (ch - 1) + tab + 3319));
  }
}

static void ctx_args(uint64_t r3, uint64_t r4 = 0, uint64_t r5 = 0, uint64_t r6 = 0) {
  memset(g_ctx, 0, sizeof g_ctx);
  reg(g_ctx, 3) = r3, reg(g_ctx, 4) = r4, reg(g_ctx, 5) = r5, reg(g_ctx, 6) = r6;
}
static bool save_same(const uint8_t* before) { return !memcmp(before, g_b + kSave, 15104); }
static bool file_has(const std::wstring& p, const char* what) {
  FILE* f = _wfopen(p.c_str(), L"rb");
  if (!f) return false;
  char buf[65536];
  size_t n = fread(buf, 1, sizeof buf - 1, f);
  fclose(f);
  buf[n] = 0;
  return strstr(buf, what) != nullptr;
}
static int count_dirs(const std::wstring& dir, const wchar_t* pat) {
  WIN32_FIND_DATAW fd;
  HANDLE f = FindFirstFileW((dir + L"\\" + pat).c_str(), &fd);
  if (f == INVALID_HANDLE_VALUE) return 0;
  int n = 0;
  do n++;
  while (FindNextFileW(f, &fd));
  FindClose(f);
  return n;
}
static void rmtree(const std::wstring& d) {
  WIN32_FIND_DATAW fd;
  HANDLE f = FindFirstFileW((d + L"\\*").c_str(), &fd);
  if (f != INVALID_HANDLE_VALUE) {
    do {
      std::wstring n = fd.cFileName;
      if (n == L"." || n == L"..") continue;
      std::wstring p = d + L"\\" + n;
      if (fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) rmtree(p);
      else DeleteFileW(p.c_str());
    } while (FindNextFileW(f, &fd));
    FindClose(f);
  }
  RemoveDirectoryW(d.c_str());
}

int main() {
  g_b = (uint8_t*)VirtualAlloc(nullptr, 1ull << 32, MEM_RESERVE, PAGE_NOACCESS);
  commit(0x82900000, 0x40000);   // (the stage manager pointer, game data, the save block, the save manager)
  commit(0x50000000, 0x10000);
  w32(kStageMgrPtr, kMgr);
  // a "lived-in" save: every byte of the records area set, so a stray write or a missed restore shows
  for (uint32_t i = 0; i < 15104; i++) g_b[kSave + i] = (uint8_t)(i * 7 + 3);
  uint8_t before[15104];

  // ---- A: cleared
  ctx_args(kSave, 33, 0, 0);
  g_orig = 0;
  hub::Next nop{&orig_nop};
  cleared(nop, g_ctx, g_b);
  check("A: chapter 33 is not cleared in an empty store, and the game's code does not run", reg(g_ctx, 3) == 0 && g_orig == 0);
  ctx_args(kSave, 5, 1, 0);
  cleared(nop, g_ctx, g_b);
  check("A: chapter 5 goes to the game's code", g_orig == 1);
  ctx_args(kSave, 100, 0, 0);
  cleared(nop, g_ctx, g_b);
  check("A: chapter 100 goes to the game's code", g_orig == 2);

  // ---- B: unlocked
  g_orig = 0;
  ctx_args(kSave, 40, 0, 0);
  unlocked(nop, g_ctx, g_b);
  check("B: chapter 40 normal is open", reg(g_ctx, 3) == 1 && g_orig == 0);
  w8(kSave + kClear + 10, 0);
  ctx_args(kSave, 40, 1, 0);
  unlocked(nop, g_ctx, g_b);
  check("B: chapter 40 hard is locked while chapter 6 normal is not cleared", reg(g_ctx, 3) == 0);
  w8(kSave + kClear + 10, 1);
  ctx_args(kSave, 40, 0x101, 0);   // (hard given as a byte)
  unlocked(nop, g_ctx, g_b);
  check("B: chapter 40 hard opens once chapter 6 normal is cleared", reg(g_ctx, 3) == 1 && g_orig == 0);
  ctx_args(kSave, 10, 0, 0);
  unlocked(nop, g_ctx, g_b);
  check("B: chapter 10 goes to the game's code", g_orig == 1);
  ctx_args(kSave, 40, 0, 0x50009000);   // (the online lobby's table: the game's own answer, 0 above 32)
  unlocked(nop, g_ctx, g_b);
  check("B: chapter 40 with the lobby's table goes to the game's code", g_orig == 2);
  ctx_args(kSave, 99, 1, 0x50009000);
  unlocked(nop, g_ctx, g_b);
  check("B: chapter 99 hard with the lobby's table goes to the game's code", g_orig == 3);
  g_orig = 0;
  ctx_args(kSave, 33, 0, 0x50009000);
  cleared(nop, g_ctx, g_b);
  check("A: chapter 33 with the lobby's table goes to the game's code", g_orig == 1);
  // (the online forms call B with no table: their return addresses get the game's own answer; GTC 3 batch 3)
  static const uint32_t online_lr[] = {0x824034CCu, 0x82404438u, 0x8240561Cu, 0x8241060Cu, 0x824107F4u};
  for (uint32_t lr : online_lr) {
    g_orig = 0;
    ctx_args(kSave, 33, 0, 0);
    g_ctx[32] = lr;
    unlocked(nop, g_ctx, g_b);
    char what[120];
    snprintf(what, sizeof what, "B: chapter 33 with no table from the online form at %08X goes to the game's code",
             (unsigned)lr);
    check(what, g_orig == 1);
  }
  g_orig = 0;
  ctx_args(kSave, 33, 0, 0);
  g_ctx[32] = 0x82404438u;
  cleared(nop, g_ctx, g_b);
  check("A: chapter 33 with no table from the Create Team form goes to the game's code", g_orig == 1);
  g_orig = 0;
  ctx_args(kSave, 33, 0, 0);
  g_ctx[32] = 0x82415CCCu;   // (single player's list builder, sub_82415AF8, with no table)
  unlocked(nop, g_ctx, g_b);
  check("B: chapter 33 with no table from single player's list builder is answered open", reg(g_ctx, 3) == 1 && g_orig == 0);

  // ---- E: the results' records
  w32(kMgr + 16, 33);
  w32(kTask + 32, 18);
  w32(kTask + 148, 1);
  w8(kGameData + 4040, 0);
  w32(kGameData + 4024, 0);
  w8(kGameData + 4036, 0);
  memcpy(before, g_b + kSave, sizeof before);
  ctx_args(kTask);
  hub::Next tk{&orig_task};
  g_orig = 0;
  task(tk, g_ctx, g_b);
  const Rec& r33 = g.live.r[0];
  check("E: the game's code ran once", g_orig == 1 && r32(kTask + 32) == 20);
  check("E: chapter 33 normal: best time, high score and cleared taken",
        r33.bt[0] == 12345 && r33.hs[0] == 5000 && r33.cleared[0] == 1);
  check("E: hard untouched", r33.bt[1] == kNoTime && r33.hs[1] == kNoScore && r33.cleared[1] == 0);
  check("E: the save block is byte for byte as before", save_same(before));
  ctx_args(kSave, 33, 0, 0);
  cleared(nop, g_ctx, g_b);
  check("A: chapter 33 now reads as cleared on normal", reg(g_ctx, 3) == 1);
  // a worse run: no new record
  g_time = 20000, g_score = 100;
  w32(kTask + 32, 18);
  ctx_args(kTask);
  task(tk, g_ctx, g_b);
  check("E: a slower, lower run keeps the records", r33.bt[0] == 12345 && r33.hs[0] == 5000 && save_same(before));
  // a better run on hard: the gate 4024 = 2 (no records)
  g_time = 9000, g_score = 9000;
  w8(kGameData + 4036, 1);
  w32(kGameData + 4024, 2);
  w32(kTask + 32, 18);
  ctx_args(kTask);
  task(tk, g_ctx, g_b);
  check("E: with game state +4024 = 2 nothing is taken", r33.bt[1] == kNoTime && r33.cleared[1] == 0 && save_same(before));
  w32(kGameData + 4024, 0);
  w32(kTask + 32, 18);
  task(tk, g_ctx, g_b);
  check("E: hard: records and cleared taken", r33.bt[1] == 9000 && r33.hs[1] == 9000 && r33.cleared[1] == 1);
  // a failed run (-1): score only, not cleared
  w32(kMgr + 16, 81);   // (81's best time lies on the BGM flags of chapters 1-32)
  w32(kTask + 148, (uint32_t)-1);
  w8(kGameData + 4036, 0);
  w32(kTask + 32, 18);
  g_score = 777;
  task(tk, g_ctx, g_b);
  const Rec& r81 = g.live.r[81 - kFirst];
  check("E: chapter 81 result -1: high score taken, not cleared, no time",
        r81.hs[0] == 777 && r81.cleared[0] == 0 && r81.bt[0] == kNoTime);
  check("E: chapter 81: the save block is byte for byte as before", save_same(before));
  // not state 18, or chapter 32: the game's code alone
  w32(kTask + 32, 17);
  g_orig = 0;
  task(tk, g_ctx, g_b);
  check("E: another state goes to the game's code untouched", g_orig == 1 && save_same(before));
  w32(kTask + 32, 18);
  w32(kMgr + 16, 32);
  w32(kTask + 148, 1);
  w32(bt_at(32, 0), kNoTime);
  memcpy(before, g_b + kSave, sizeof before);
  task(tk, g_ctx, g_b);
  check("E: chapter 32 is the game's own (its slot is written)", r32(bt_at(32, 0)) == 9000);
  memcpy(g_b + kSave, before, sizeof before);

  // ---- F: stage start
  w32(kMgr + 12, 0xFFFFFFFFu);
  w32(kMgr + 204, kList);
  w32(kMgr + 208, kList + 8);
  w32(kList, kEntries), w32(kList + 4, kEntries + 16);
  w32(kEntries, 3), w32(kEntries + 16, 40);
  ctx_args(1);
  hub::Next st{&orig_start};
  g_orig = 0;
  stage_start(st, g_ctx, g_b);
  check("F: chapter 40's stage start reads no BGM keys (default music)",
        g_orig == 1 && !g_keys[0] && !g_keys[1] && !g_keys[2]);
  check("F: the BGM keys get their bytes back", save_same(before));
  w32(kMgr + 12, 0xFFFFFFFFu);
  ctx_args(0);
  stage_start(st, g_ctx, g_b);
  check("F: chapter 3 reads its own keys", g_keys[0] == r32(kSave + kBgmKeys + 36) && save_same(before));
  ctx_args(1);
  stage_start(st, g_ctx, g_b);   // (+12 is set now: the game's own early return)
  check("F: a second start while one runs goes to the game's code", g_orig == 3 && save_same(before));

  // ---- F with music picks (§11.7): <root>\hodmods\_chapters\music.json
  {
    wchar_t mtmp[MAX_PATH];
    GetTempPathW(MAX_PATH, mtmp);
    g_root = std::wstring(mtmp) + L"hodchapters_music_" + std::to_wstring(GetCurrentProcessId());   // (own root)
    CreateDirectoryW(g_root.c_str(), nullptr);
    std::wstring mdir = g_root + L"\\hodmods\\_chapters", mp = mdir + L"\\music.json";
    CreateDirectoryW((g_root + L"\\hodmods").c_str(), nullptr);
    CreateDirectoryW(mdir.c_str(), nullptr);
    auto put = [&](const char* text) {
      HANDLE w = CreateFileW(mp.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, 0, nullptr);
      DWORD n = 0;
      WriteFile(w, text, (DWORD)strlen(text), &n, nullptr);
      CloseHandle(w);
    };
    check("F: cue_key is FNV-1 32 (savemusic.cue_key: BGM_1_1)", cue_key("BGM_1_1") == [] {
      uint32_t h = 0x811C9DC5u;
      for (const char* s = "BGM_1_1"; *s; s++) h = (h * 0x01000193u) ^ (uint8_t)*s;
      return h;
    }() && cue_key("") == 0);
    put("{\"format\": 1, \"chapters\": {\"40\": {\"stage\": \"BGM_3_1\", \"boss\": \"PACK_X\", \"extra\": \"\"},"
        " \"41\": {\"stage\": \"bad name!\"}}}");
    music_load();
    check("F: music.json read (40 stage + boss; 41's bad name dropped)",
          g_music.key[40 - kFirst][0] == cue_key("BGM_3_1") && g_music.key[40 - kFirst][1] == cue_key("PACK_X") &&
              !g_music.key[40 - kFirst][2] && !g_music.key[41 - kFirst][0]);
    // the music manager present; BGM_3_1 in the game, PACK_X not
    commit(kMusicMgrPtr & ~0xFFFu, 0x1000);
    w32(kMusicMgrPtr, 0x40000000u);
    g_table[0] = cue_key("BGM_3_1"), g_table[1] = 0;
    w32(kMgr + 12, 0xFFFFFFFFu);
    ctx_args(1);
    g_calls = 0;
    stage_start(st, g_ctx, g_b);
    check("F: chapter 40 reads its stage pick, and the missing boss cue reads 0 (the level's own music)",
          g_keys[0] == cue_key("BGM_3_1") && g_keys[1] == 0 && g_keys[2] == 0);
    check("F: the BGM lookup was asked for the two picks only", g_calls == 2);
    check("F: the position argument survives the lookups (the original got r3 = 1)", r32(kMgr + 12) == 1);
    check("F: the BGM keys get their bytes back after picks", save_same(before));
    // both cues in the game
    g_table[1] = cue_key("PACK_X");
    w32(kMgr + 12, 0xFFFFFFFFu);
    ctx_args(1);
    stage_start(st, g_ctx, g_b);
    check("F: with both cues in the game, chapter 40 reads both picks",
          g_keys[0] == cue_key("BGM_3_1") && g_keys[1] == cue_key("PACK_X") && save_same(before));
    // no music manager: the keys stay as picked and nothing is looked up
    w32(kMusicMgrPtr, 0);
    g_table[1] = 0;
    w32(kMgr + 12, 0xFFFFFFFFu);
    ctx_args(1);
    g_calls = 0;
    stage_start(st, g_ctx, g_b);
    check("F: no music manager: no lookup, picks passed as they are", g_calls == 0 && g_keys[1] == cue_key("PACK_X"));
    // chapter 3 never sees a pick
    w32(kMgr + 12, 0xFFFFFFFFu);
    ctx_args(0);
    stage_start(st, g_ctx, g_b);
    check("F: chapter 3 still reads its own save keys with music.json present",
          g_keys[0] == r32(kSave + kBgmKeys + 36) && save_same(before));
    // a broken file: no picks
    put("{\"format\": 1, \"chapters\": {\"40\": {\"stage\": \"BGM\\u0041\"}}}");
    music_load();
    w32(kMgr + 12, 0xFFFFFFFFu);
    ctx_args(1);
    stage_start(st, g_ctx, g_b);
    check("F: an unreadable music.json gives no picks (the level's own music)",
          !g_keys[0] && !g_keys[1] && !g_keys[2] && save_same(before));
    DeleteFileW(mp.c_str());
    music_load();
    check("F: no music.json: no picks", !g_music.key[40 - kFirst][0] && g_music.loaded);
    rmtree(g_root);
    g_root.clear();
  }

  // ---- I: the score panel
  w32(kScreen + 96, 0);
  w32(kScreen + 892, kRows);
  w32(kScreen + 896, kRows + 24);   // (three rows listed: two shown)
  w32(kRows, 2), w32(kRows + 8, 33), w32(kRows + 16, 34);
  ctx_args(kScreen, 1);
  hub::Next pn{&orig_panel};
  panel(pn, g_ctx, g_b);
  check("I: rows 33 and 34 show the store's records (34: no record)",
        g_shown[0][0] == 5000 && g_shown[0][1] == 12345 && g_shown[1][0] == kNoScore && g_shown[1][1] == kNoTime);
  check("I: the save block is byte for byte as before", save_same(before));
  w32(kRows, 1);   // (rows 1 and 33: 33's high score is 1's best time: the lower chapter wins)
  ctx_args(kScreen, 0);
  panel(pn, g_ctx, g_b);
  check("I: rows 1 and 33: row 1 reads its own records, row 33 its best time",
        g_shown[0][0] == (int32_t)r32(hs_at(1, 0)) && g_shown[0][1] == (int32_t)r32(bt_at(1, 0)) &&
            g_shown[1][1] == 12345);
  check("I: rows 1 and 33: the save block is byte for byte as before", save_same(before));
  w32(kScreen + 96, 1);
  w32(kScreen + 16 + 892, kRows + 8);
  w32(kScreen + 16 + 896, kRows + 16);   // (hard tab, one row: 33)
  ctx_args(kScreen, 0);
  panel(pn, g_ctx, g_b);
  check("I: the hard tab shows 33's hard records", g_shown[0][0] == 9000 && g_shown[0][1] == 9000 && save_same(before));

  // the grown layout (stage-list-99 on: the lists 1608 bytes further, the old offsets now slot 32's bytes)
  selectgrow::g_grow = 1608;
  w32(kScreen + 892, 0x821E9E2C), w32(kScreen + 896, 0x821E9E2C);   // (a slot's vtable where the old lists were)
  w32(kScreen + 16 + 892, 0), w32(kScreen + 16 + 896, 0);
  w32(kScreen + 1608 + 892, kRows + 8);
  w32(kScreen + 1608 + 896, kRows + 24);   // (normal tab: rows 33 and 34)
  w32(kScreen + 1608 + 16 + 892, kRows + 8);
  w32(kScreen + 1608 + 16 + 896, kRows + 16);   // (hard tab: row 33)
  w32(kRows + 8, 33), w32(kRows + 16, 34);
  w32(kScreen + 96, 0);
  ctx_args(kScreen, 0);
  g_said[3] = 0;
  g_last_log[0] = 0;
  memset(g_shown, 0, sizeof g_shown);
  panel(pn, g_ctx, g_b);
  check("I grown: rows 33 and 34 show the store's records from the moved lists",
        g_shown[0][0] == 5000 && g_shown[0][1] == 12345 && g_shown[1][0] == kNoScore && g_shown[1][1] == kNoTime &&
            strstr(g_last_log, "score panel shows the store's records") != nullptr);
  check("I grown: the save block is byte for byte as before", save_same(before));
  w32(kScreen + 96, 1);
  ctx_args(kScreen, 0);
  memset(g_shown, 0, sizeof g_shown);
  panel(pn, g_ctx, g_b);
  check("I grown: the hard tab shows 33's hard records", g_shown[0][0] == 9000 && g_shown[0][1] == 9000 && save_same(before));
  selectgrow::g_grow = 0;
  w32(kScreen + 16 + 892, kRows + 8), w32(kScreen + 16 + 896, kRows + 16);
  w32(kScreen + 892, kRows), w32(kScreen + 896, kRows + 24);

  // a save write or load holding the save block: no borrow (the panel shows the save as it is)
  AcquireSRWLockExclusive(&g_borrow);
  w32(kScreen + 96, 0);
  w32(kRows, 33);
  ctx_args(kScreen, 0);
  panel(pn, g_ctx, g_b);
  bool raw = g_shown[0][0] == (int32_t)r32(hs_at(33, 0)) && save_same(before);
  ReleaseSRWLockExclusive(&g_borrow);
  check("borrow: during a save write or load the panel borrows nothing", raw);

  // ---- the store's file
  Table t;
  reset(t);
  t.r[0].cleared[0] = 1, t.r[0].hs[0] = 5, t.r[66].bt[1] = 42;
  std::string js = to_json(t, L"B13EBABEBABEBABE");
  Table back;
  bool same = from_json(js.data(), js.size(), back);
  for (int i = 0; i < kCount; i++)
    for (int d = 0; d < 2; d++)
      same = same && back.r[i].cleared[d] == t.r[i].cleared[d] && back.r[i].hs[d] == t.r[i].hs[d] &&
             back.r[i].bt[d] == t.r[i].bt[d];
  check("json: written and read back the same", same);
  const char* bad[] = {"", "{}", "{\"format\": 2, \"chapters\": {}}", "{\"format\": 1, \"chapters\": {\"32\": {}}}",
                       "{\"format\": 1, \"chapters\": {\"40\": {\"normal\": {\"high_score\": 1.5}}}}",
                       "{\"format\": 1, \"chapters\": {}} x"};
  bool all_bad = true;
  for (const char* s : bad) all_bad = all_bad && !from_json(s, strlen(s), back);
  check("json: bad files are refused", all_bad);
  const char* extra = "{\"format\": 1, \"note\": {\"a\": [1]}, \"chapters\": {}}";
  check("json: a list is refused too (only the kinds the proxy writes)", !from_json(extra, strlen(extra), back));
  const char* more = "{\"format\": 1, \"note\": \"x\", \"chapters\": {\"50\": {\"normal\": {\"cleared\": true, \"x\": null}}}}";
  check("json: unknown keys are skipped", from_json(more, strlen(more), back) && back.r[17].cleared[0] == 1);

  wchar_t tmp[MAX_PATH];
  GetTempPathW(MAX_PATH, tmp);
  g_root = std::wstring(tmp) + L"hodchapters_test_" + std::to_wstring(GetCurrentProcessId());
  CreateDirectoryW(g_root.c_str(), nullptr);
  std::wstring prof = g_root + L"\\B13EBABEBABEBABE", sd = prof + L"\\58410A7A\\00000001\\dchd_savedata";
  CreateDirectoryW(prof.c_str(), nullptr);
  CreateDirectoryW((prof + L"\\58410A7A").c_str(), nullptr);
  CreateDirectoryW((prof + L"\\58410A7A\\00000001").c_str(), nullptr);
  CreateDirectoryW(sd.c_str(), nullptr);
  FILE* f = _wfopen((sd + L"\\savedata.dat").c_str(), L"wb");
  fputs("x", f);
  fclose(f);
  std::wstring dir = g_root + L"\\hodmods\\_chapters\\B13EBABEBABEBABE", js_path = dir + L"\\chapters.json";
  // a save: request op 2, then a good write of a known save
  w32(kSaveMgr + 0xE8, 0x1234), w32(kSaveMgr + 0x20, 0);
  ctx_args(0, 2);
  save_request(nop, g_ctx, g_b);
  g.live.r[5].cleared[1] = 1;   // (after the request: not in this save)
  save_write(nop, g_ctx, g_b);
  check("store: chapters.json written beside the save with the requested records",
        file_has(js_path, "\"33\": {\"normal\": {\"cleared\": true, \"high_score\": 5000, \"best_time\": 12345}") &&
            !file_has(js_path, "\"38\""));
  // the title drops what was never written
  title_made(nop, g_ctx, g_b);
  check("store: the title drops a change that was never saved", g.live.r[5].cleared[1] == 0 && g.live.r[0].hs[0] == 5000);
  // a load reads the file
  reset(g.live), reset(g.committed);
  save_load(nop, g_ctx, g_b);
  check("store: a good load reads the records back", g.live.r[0].bt[0] == 12345 && g.live.r[0].cleared[1] == 1 &&
                                                     g.live.r[81 - kFirst].hs[0] == 777);
  // a failed write keeps the file as it was
  g.live.r[10].hs[0] = 1;
  ctx_args(0, 2);
  save_request(nop, g_ctx, g_b);
  w32(kSaveMgr + 0x20, 5);
  save_write(nop, g_ctx, g_b);
  check("store: a failed game write leaves chapters.json as it was", !file_has(js_path, "\"43\""));
  w32(kSaveMgr + 0x20, 0);
  // an unreadable file: set aside at the next write, never overwritten
  f = _wfopen(js_path.c_str(), L"wb");
  fputs("{broken", f);
  fclose(f);
  save_load(nop, g_ctx, g_b);
  check("store: an unreadable file gives no records", g.live.r[0].bt[0] == kNoTime && g.bad_file);
  g.live.r[1].hs[0] = 3;
  save_write(nop, g_ctx, g_b);
  check("store: the unreadable file is set aside (.bad-) and a new one written",
        count_dirs(dir, L"chapters.json.bad-*") == 1 && file_has(js_path, "\"34\""));
  // a new game save: the old folder set aside, the new records written
  w32(kSaveMgr + 0xE8, 0);
  save_write(nop, g_ctx, g_b);
  check("store: a new game save sets the old records aside (.old-)",
        count_dirs(g_root + L"\\hodmods\\_chapters", L"B13EBABEBABEBABE.old-*") == 1 && file_has(js_path, "\"34\""));
  // a failed load: no records
  w32(kSaveMgr + 0x20, 7);
  save_load(nop, g_ctx, g_b);
  check("store: a failed load gives no records", g.live.r[1].hs[0] == kNoScore);
  // a file that is there but can't be opened (held without sharing, as a sync or scanner may): no records, never
  // written over; a later good load reads it and writes again
  w32(kSaveMgr + 0x20, 0), w32(kSaveMgr + 0xE8, 0x1234);
  HANDLE hold = CreateFileW(js_path.c_str(), GENERIC_READ, 0, nullptr, OPEN_EXISTING, 0, nullptr);
  save_load(nop, g_ctx, g_b);
  bool held = g.no_write && !g.bad_file && g.live.r[1].hs[0] == kNoScore;
  g.live.r[20].hs[0] = 11;   // (this start's record)
  ctx_args(0, 2);
  save_request(nop, g_ctx, g_b);
  save_write(nop, g_ctx, g_b);
  CloseHandle(hold);
  check("store: a file that can't be opened gives no records and is not written over",
        held && file_has(js_path, "\"34\"") && !file_has(js_path, "\"53\"") &&
            count_dirs(dir, L"chapters.json.bad-*") == 0);
  save_load(nop, g_ctx, g_b);
  check("store: the next load reads it again and writes are back on", !g.no_write && g.live.r[1].hs[0] == 3);
  rmtree(g_root);

  printf("%d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
