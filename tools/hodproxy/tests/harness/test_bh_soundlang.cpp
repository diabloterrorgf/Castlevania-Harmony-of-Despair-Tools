// The sound banks (hod.sound_bank) and cues (hod.sound) of script mods in both voice languages
// (B-bh-own-voice-bank-japanese): features.h's own code, copied by extract_features.py, on a fake game that does what
// the real one does with a name: 82590680 loads the path it is given, 82239218 swaps a voice cue to the game's switch
// on its way to 82591818, and only a loaded bank's cue is heard. build_soundlang.cmd builds it.
#include <windows.h>
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <map>
#include <set>
#include <string>
#include <vector>
#include "../../../enemyai/hodai_sound.h"
#include "../../behaviour/bh_soundfind.h"

static int g_fail, g_pass;
#define CHECK(c, what)                                              \
  do {                                                              \
    if (c) g_pass++;                                                \
    else { g_fail++; printf("FAIL %s (line %d)\n", what, __LINE__); } \
  } while (0)

// ---- guest memory: 4 GB of addresses, the pages used committed
static uint8_t* B;
static void commit(uint32_t a, uint32_t n) { VirtualAlloc(B + a, n, MEM_COMMIT, PAGE_READWRITE); }
static void put32(uint32_t a, uint32_t v) { v = _byteswap_ulong(v), memcpy(B + a, &v, 4); }
static int g_queries;   // (VirtualQuery checks made)
static bool gok(uint8_t* b, uint32_t a, uint32_t n, uint32_t = 4) {
  g_queries++;
  MEMORY_BASIC_INFORMATION m;
  return VirtualQuery(b + a, &m, sizeof m) && m.State == MEM_COMMIT && (uint8_t*)m.BaseAddress + m.RegionSize >= b + a + n;
}
// (bcx.h's: the pages are touched; here asked without counting)
static bool bcx_gok(uint8_t* b, uint32_t a, uint32_t n, uint32_t = 4) {
  const bool ok = a >= 0x10000u && gok(b, a, n);
  if (a >= 0x10000u) g_queries--;
  return ok;
}
static std::string g_log;
static void logf(const char* f, ...) {
  char t[1024];
  va_list v;
  va_start(v, f);
  vsnprintf(t, sizeof t, f, v);
  va_end(v);
  g_log += t, g_log += "\n";
}
static bool said(const char* s) { return g_log.find(s) != std::string::npos; }
struct Ctx {
  uint64_t r[32];
};
static uint64_t& reg(void* c, int n) { return ((Ctx*)c)->r[n]; }
namespace hubcore {
static uint8_t rd8(uint8_t* b, uint32_t a) { return b[a]; }
}
namespace gc {
static uint32_t rd(uint8_t* b, uint32_t a) { return hodsnd::be32(b, a); }
constexpr uint32_t kAudioQueue = 0x82930B10, kFnSoundAt = 0x82239218, kFnBankQueue = 0x82590680, kFnBankKick = 0x82590878;
}
static const uint32_t kBlocks = 0x30000000, kBanks = 0x31000000, kRecs = 0x32000000, kMgr = 0x33000000, kOwn = 0x34000000;

// ---- the game's loader and player
struct Disk {
  std::set<std::string> cues;
};
static std::map<std::string, Disk> g_disk;         // "DLC13:\data\sound\VX_x" -> what that bank holds
static std::vector<std::string> g_queued;          // every path given to 82590680
static std::vector<std::string> g_loaded;          // the banks in the game's list, entry by entry
static std::string g_heard, g_asked;               // the last cue a loaded bank had; the last one 82591818 was given
static int g_bank_where = 62;
namespace redirects {
static bool game_file(const char* rel, std::wstring&) {   // (D: files)
  std::string p = std::string("D:\\data\\sound\\") + (strrchr(rel, '/') + 1);
  return g_disk.count(p.substr(0, p.size() - 4)) != 0;
}
}
static const wchar_t* const kContent = L"out\\soundlang";
static std::vector<std::wstring> behaviour_content_dirs() { return {kContent}; }
static bool behaviour_game_stage_name(uint8_t* b, char* out, size_t n) {
  if (!gc::rd(b, 0x8291D9C8)) return false;
  snprintf(out, n, "s");
  return true;
}
namespace hub {
constexpr uint32_t kRefused = 0xFFFFFFFFu;
static bool g_own_voice;   // (the next call is 823DC320's own, silent for a mod's character)
struct Next {
  void operator()(void* c, uint8_t* b) const {   // 82591818 itself
    if (g_own_voice) {
      g_own_voice = false;
      return;
    }
    g_asked = (const char*)b + (uint32_t)reg(c, 3);
    g_heard.clear();
    for (auto& p : g_loaded)
      if (g_disk[p].cues.count(g_asked)) g_heard = g_asked;
    reg(c, 3) = 0x00010003;
  }
};
static uint32_t block(const char* name, uint32_t, void*, uint8_t*) { return strcmp(name, "voice-language") ? kBlocks : kBlocks + 0x1000; }
static bool call(void* c, uint8_t* b, uint32_t fn, const uint64_t* a, int n, uint64_t* r3 = nullptr);
}

// ---- the engine's side (bh_sound.h): the banks asked for and the languages set by tag
#include "../../behaviour/bh_stable.h"
namespace bh {
struct SoundBank {
  char xsb[64], xwb[64];
  bool both, select;
};
static Stable<SoundBank> g_banks;
static std::atomic<int> g_nbanks{0};
static std::atomic<bool> g_vlang_on{false};
static std::atomic<int> g_vlang_gen{0}, g_banks_gen{0};
static int g_select_calls;   // (bank_select_langs calls: an update's work per bank)
static std::map<std::string, int> g_tags;
static int g_others = -1;
struct ThreadState {   // (bh_thread.h's)
  int collision_lock;
};
static ThreadState g_ts;
static ThreadState* ts() { return &g_ts; }
static bool voice_name_tag(const char* s, int* pre, size_t* n) {
  *pre = !strncmp(s, "VXJ_", 4) ? 4 : !strncmp(s, "VX_", 3) ? 3 : 0;
  return *pre && (*n = strcspn(s + *pre, "_.")) != 0;
}
static int voice_lang_of(const char* tag, size_t n, bool = true) {
  auto i = g_tags.find(std::string(tag, n));
  return i == g_tags.end() ? g_others : i->second;
}
// (bh_character.h's part, tested by test_bh_char.cpp: one character at seat 13, tag C13, its select voice in bank 0)
constexpr int kFirstHostSeat = 12, EV_MENU = 1, MS_SELECT_CONFIRM = 2;
struct HostChar {
  const char *cue, *cue_ja;
};
static HostChar g_char;
static const HostChar* char_of_seat(int seat) { return seat == 13 && g_char.cue ? &g_char : nullptr; }
static int char_voice_lang(const HostChar&, int game) {
  int lang = voice_lang_of("C13", 3);
  return lang < 0 ? game : lang;
}
static bool char_select_voice_cue(int, int lang, char* out) {
  strcpy(out, lang == 1 && g_char.cue_ja ? g_char.cue_ja : g_char.cue);
  return true;
}
static unsigned bank_select_langs(int k, int game) {
  g_select_calls++;
  return g_banks[k].select ? (char_voice_lang(g_char, game) == 1 ? 2u : 1u) : 0;
}
static bool ev_has(int) { return false; }
static bool char_num_ok(int, int) { return false; }
static void ev_menu(int, int) {}
struct GameScope {
  GameScope(void*, uint8_t*) {}
};
}
#define HOD_FEATURE_REDIRECTS 1
#include "out/soundlang_extract.inc"

static bool g_nowhere;   // (the last cue was played by name, without a place)
static uint32_t g_wait_ms, g_waits;   // (the loader mutex's last wait; how many)
static bool g_loader_busy;
static bool hub::call(void* c, uint8_t* b, uint32_t fn, const uint64_t* a, int n, uint64_t* r3) {
  uint64_t r = 0;
  if (fn == kBhFnWait) g_wait_ms = (uint32_t)a[1], g_waits++, r = g_loader_busy ? 0x102 : 0;
  if (fn == 0x8259B9C0u) {
    if ((uint32_t)a[1] == 62) strcpy((char*)b + kRecs, "DLC13"), r = kRecs;
  } else if (fn == gc::kFnBankQueue) {
    std::string p = (const char*)b + (uint32_t)a[0];
    g_queued.push_back(p), r = 1;
    std::string stem = p.substr(0, p.size() - 4);
    if (a[1] == 1 && g_disk.count(stem)) {   // (loaded: an entry of the list with its path and handle)
      uint32_t e = kBanks + 0x10C * (uint32_t)g_loaded.size(), h = kOwn + 0x100 * (uint32_t)g_loaded.size();
      strcpy((char*)b + e, p.c_str());
      put32(e + 0x100, h), put32(h, h + 4), put32(h + 4, 0x82001234);
      g_loaded.push_back(stem);
    }
  } else if (fn == 0x82001234u) {            // (a bank's lookup)
    r = g_disk[g_loaded[((uint32_t)a[0] - kOwn) / 0x100]].cues.count((const char*)b + (uint32_t)a[1]) ? 0 : 0xFFFF;
  } else if (fn == gc::kFnSoundAt || fn == 0x82591818u) {
    Ctx k = {};
    k.r[3] = a[0];
    g_nowhere = fn != gc::kFnSoundAt;
    if (fn == gc::kFnSoundAt) {              // (825993B0 -> 825919B0: its own copy, in the switch's language)
      char name[64];
      bhsnd::cue_as_played((const char*)b + (uint32_t)a[0], true, gc::rd(b, 0x8291CB84) != 0, -1, name, sizeof name);
      strcpy((char*)b + kRecs + 0x100, name), k.r[3] = kRecs + 0x100;
    }
    behaviour_vl_play(hub::Next{}, &k, b);
    r = k.r[3];
  }
  (void)n, (void)c;
  if (r3) *r3 = r;
  return true;
}

// ---- the fixtures
static void package_file(const std::string& name) {
  for (const char* e : {".xsb", ".xwb"}) {
    std::string p = "out\\soundlang\\HoDGameMod_62\\data\\sound\\" + name + e;
    if (FILE* f = fopen(p.c_str(), "wb")) fclose(f);
  }
}
static void bank_in_package(const char* name, std::set<std::string> cues) {
  package_file(name);
  g_disk[std::string("DLC13:\\data\\sound\\") + name] = {cues};
}
static void ask(const char* name, bool both = false) {
  bh::SoundBank& k = *bh::g_banks.at((size_t)bh::g_nbanks++);
  snprintf(k.xsb, 64, "D:\\data\\sound\\%s.xsb", name);
  snprintf(k.xwb, 64, "D:\\data\\sound\\%s.xwb", name);
  k.both = both;
}
static uint32_t g_queue = 1;
static void stage(bool running = true) {   // (a new stage: another audio queue, the last one's banks gone)
  put32(gc::kAudioQueue, ++g_queue);
  put32(0x8291D9C8, running ? kMgr : 0);
  memset(B + kBanks, 0, 0x400000);
  g_loaded.clear(), g_queued.clear(), g_log.clear();
}
static void reset() {
  system("rmdir /s /q out\\soundlang 2>nul & mkdir out\\soundlang\\HoDGameMod_62\\data\\sound");
  bh::g_nbanks = 0, bh::g_vlang_on = false, bh::g_tags.clear(), bh::g_others = -1;
  g_bh_bank.reset();
  g_bh_bank_work.reset();
  bh::g_banks.reset();
  g_disk.clear();
  put32(0x8291CB84, 0);
  stage();
}
static void japanese(bool on) { put32(0x8291CB84, on); }
static void update() {
  Ctx c = {};
  const int queries = g_queries;
  const bool first = !g_bh_snd_code;   // (the code words are checked once a run, with gok)
  behaviour_banks_keep(&c, B);
  if (!first && g_queries != queries) g_fail++, printf("FAIL a bank update made %d VirtualQuery checks\n", g_queries - queries);
}
static std::string play(const char* cue, int* answer = nullptr) {   // what is heard ("": nothing)
  Ctx c = {};
  uint32_t gh = 0;
  g_heard.clear(), g_asked.clear();
  int r = behaviour_game_sound_h(&c, B, cue, 10, 20, &gh);
  if (answer) *answer = r;
  return g_heard;
}
static std::string play_all(const char* cue, int* answer = nullptr) {   // the same with no place (hod.sound_everywhere)
  Ctx c = {};
  uint32_t gh = 0;
  g_heard.clear(), g_asked.clear();
  int r = behaviour_game_sound_all(&c, B, cue, &gh);
  if (answer) *answer = r;
  return g_heard;
}
static int queued(const char* stem) {
  int n = 0;
  for (auto& p : g_queued) n += p == std::string("DLC13:\\data\\sound\\") + stem + ".xsb" || p == std::string("D:\\data\\sound\\") + stem + ".xsb";
  return n;
}
static void own_lines() {
  bank_in_package("VX_K1", {"VX_K1_ROAR", "VX_K1_ONLY"});
  bank_in_package("VXJ_K1", {"VXJ_K1_ROAR"});
  ask("VX_K1");
}

// Character Select's confirm of the character: what is heard
static std::string confirm() {
  Ctx c = {};
  c.r[3] = 13;
  g_heard.clear(), g_asked.clear();
  hub::g_own_voice = true;
  behaviour_select_voice(hub::Next{}, &c, B);
  return g_heard;
}
// The character's select voice in a bank with the tag K1. game, mine, others: 0 English, 1 Japanese, -1 the game's
static std::string select_voice(int game, int mine, int others, bool ja) {
  reset();
  bank_in_package("VX_K1", {"VX_K1_SELECT", "VX_K1_ROAR"});
  if (ja) bank_in_package("VXJ_K1", {"VXJ_K1_SELECT", "VXJ_K1_ROAR"});
  ask("VX_K1", !ja);
  bh::g_banks[0].select = true;
  bh::g_char = {"VX_K1_SELECT", ja ? "VXJ_K1_SELECT" : nullptr};
  bh::g_vlang_on = mine >= 0 || others >= 0, bh::g_others = others, bh::g_tags["C13"] = mine;
  japanese(game == 1), stage(false), update();
  return confirm();
}

// T-recomp-fork-nolimit-script-tables d, review 1: 5,000 voice banks with their twins, game files (D:; files in a
// package would make the test write 20,000 files). They are looked for over several updates (each within
// g_bh_bank_look_us, set short here), queued once each in their order; an update with
// nothing new works on no bank; the game's switch to Japanese re-picks every bank (each twin queued once); a new stage
// queues them all again; the load checks run over updates, at most g_bh_bank_checks each.
static double update_us() {
  auto t0 = std::chrono::steady_clock::now();
  update();
  return std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count();
}
static void many_banks() {
  const int N = 5000;
  reset();
  char name[16];
  for (int i = 0; i < N; i++) {
    snprintf(name, sizeof name, "VX_Q%04d", i), g_disk[std::string("D:\\data\\sound\\") + name] = {};
    snprintf(name, sizeof name, "VXJ_Q%04d", i), g_disk[std::string("D:\\data\\sound\\") + name] = {};
  }
  const int64_t look_us = g_bh_bank_look_us;
  g_bh_bank_look_us = 100;
  for (int i = 0; i < N; i++) snprintf(name, sizeof name, "VX_Q%04d", i), ask(name);
  put32(hodsnd::kSbCap, 2 * N + 16), put32(hodsnd::kWbCap, 2 * N + 16);
  stage();
  int updates = 0;
  double worst = 0;
  while (g_bh_bank_work.looked < N && updates < 100000) worst = (std::max)(worst, update_us()), updates++;
  CHECK(g_bh_bank_work.looked == N && updates > 1, "5,000 banks: looked for over several updates");
  bool order = g_queued.size() == 2u * N;
  for (int i = 0; order && i < N; i++) {
    snprintf(name, sizeof name, "VX_Q%04d", i);
    order = g_queued[2 * i] == std::string("D:\\data\\sound\\") + name + ".xsb";
  }
  CHECK(order, "5,000 banks: each queued once (both files), in the order they were asked for");
  CHECK(g_loaded.size() == (size_t)N && g_loaded.back() == "D:\\data\\sound\\VX_Q4999", "5,000 banks: all in the game's list");
  bh::g_select_calls = 0;
  const size_t before = g_queued.size();
  double quiet = 0;
  for (int i = 0; i < 100; i++) quiet += update_us();
  CHECK(g_bh_bank_work.touched == 0 && bh::g_select_calls == 0 && g_queued.size() == before,
        "5,000 banks: an update with nothing new works on no bank");
  japanese(true);
  bh::g_select_calls = 0;
  const double sw = update_us();
  CHECK(bh::g_select_calls == N && g_bh_bank_work.touched == N, "5,000 banks: the game's switch re-picks every bank");
  int twins = 0;
  for (size_t i = before; i < g_queued.size(); i++) twins += g_queued[i].find("VXJ_Q") != std::string::npos;
  CHECK(twins == 2 * N && g_queued.size() == before + 2u * N, "5,000 banks: every twin queued once, in Japanese");
  bh::g_select_calls = 0, update();
  CHECK(bh::g_select_calls == 0, "5,000 banks: and quiet again after it");
  stage(), bh::g_select_calls = 0, update();
  CHECK(bh::g_select_calls == N && queued("VXJ_Q0000") == 1 && queued("VXJ_Q4999") == 1, "5,000 banks: a new stage queues them all again");
  // the load checks, 10 s of stage time after the files were queued
  put32(kMgr + 8, 0x1000);
  auto at = [](float s) { uint32_t u; memcpy(&u, &s, 4), put32(kMgr + 0x50, u); };
  at(1.0f), stage(), update();
  at(5.0f), update();
  CHECK(g_bh_bank_work.touched == 0, "5,000 banks: no check before 10 s");
  at(12.0f);
  int rounds = 0, most = 0;
  while (g_bh_bank_work.head < g_bh_bank_work.check.size() && rounds < 1000) update(), most = (std::max)(most, g_bh_bank_work.touched), rounds++;
  size_t told = 0;   // (the fake list holds the xsb paths only, so every check finds its xwb missing and tells)
  for (size_t p = g_log.find("did not load"); p != std::string::npos; p = g_log.find("did not load", p + 1)) told++;
  CHECK(most <= g_bh_bank_checks && rounds >= N / g_bh_bank_checks && told == (size_t)N,
        "5,000 banks: every bank's load check runs, over updates, at most g_bh_bank_checks each");
  update();
  CHECK(g_bh_bank_work.touched == 0, "5,000 banks: quiet after the checks");
  printf("5,000 banks: looked for in %d updates (worst %.0f us); quiet update %.2f us; switch to Japanese %.0f us; checks in %d updates\n",
         updates, worst, quiet / 100, sw, rounds);
  put32(hodsnd::kSbCap, 64), put32(hodsnd::kWbCap, 64), put32(kMgr + 0x50, 0);
  g_bh_bank_look_us = look_us;
}

int main() {
  B = (uint8_t*)VirtualAlloc(nullptr, 1ull << 32, MEM_RESERVE, PAGE_READWRITE);
  if (!B) return printf("no address space\n"), 1;
  for (uint32_t a : {kBlocks, kRecs, kMgr}) commit(a, 0x10000);
  commit(kBanks, 0x400000), commit(kOwn, 0x400000);   // (the game's bank list and banks: 5,000 in many_banks)
  commit(0x82590000, 0x10000), commit(0x825C0000, 0x20000), commit(0x82650000, 0x10000), commit(0x82910000, 0x30000);
  put32(hodsnd::kSbCap, 64), put32(hodsnd::kSbPtr, kBanks), put32(hodsnd::kWbCap, 64), put32(hodsnd::kWbPtr, kBanks);
  put32(0x8291D9D4, kRecs + 0x800);
  put32(kMgr + 8, 0x1000);
  g_bh_snd_code = 1;   // (the code words: not this test's)

  reset(), own_lines(), update();
  CHECK(queued("VX_K1") == 1 && !queued("VXJ_K1"), "English: the bank named is queued");
  CHECK(play("VX_K1_ROAR") == "VX_K1_ROAR", "English: its line is heard");
  CHECK(!g_nowhere && play_all("VX_K1_ROAR") == "VX_K1_ROAR" && g_nowhere, "with no place: the game's play by name");
  {
    int r = 9;
    CHECK(play_all("VX_K1_NONE", &r).empty() && r == 0, "with no place: a cue in no bank isn't played");
  }

  reset(), own_lines(), japanese(true), update();
  CHECK(play("VX_K1_ROAR") == "VXJ_K1_ROAR", "the game's Japanese setting: the line is heard in Japanese");
  CHECK(play_all("VX_K1_ROAR") == "VXJ_K1_ROAR" && g_nowhere, "with no place: in Japanese too");
  CHECK(queued("VXJ_K1") == 1 && !queued("VX_K1"), "the game's Japanese setting: the twin instead of the bank");
  update();
  CHECK(g_queued.size() == 2, "queued once a stage");
  stage(), update();
  CHECK(queued("VXJ_K1") == 1 && play("VX_K1_ROAR") == "VXJ_K1_ROAR", "and again in the next stage");

  reset(), own_lines(), bh::g_vlang_on = true, bh::g_others = 1, update();
  CHECK(play("VX_K1_ROAR") == "VXJ_K1_ROAR", "hod.voice_language(\"*\", \"ja\") with the game in English");
  reset(), own_lines(), bh::g_vlang_on = true, bh::g_tags["K1"] = 0, japanese(true), update();
  CHECK(queued("VX_K1") == 1 && !queued("VXJ_K1") && play("VX_K1_ROAR") == "VX_K1_ROAR",
        "hod.voice_language(tag, \"en\") with the game in Japanese");

  // B-bh-sound-in-hurt-holds-collision-lock: hod.sound's look-up makes no VirtualQuery per bank entry, and in a hurt
  // handler (inside the collision lock) it doesn't wait for the loader
  reset(), own_lines(), update();
  {
    const int q = g_queries;
    int ans = -1;
    put32(gc::kAudioQueue, 0x77);
    CHECK(play("VX_K1_ROAR", &ans) == "VX_K1_ROAR" && ans == 1 && g_queries == q, "a cue's look-up touches the pages, no VirtualQuery");
    CHECK(g_wait_ms == 4, "outside the lock: the loader waited for up to 4 ms");
    bh::g_ts.collision_lock = 1;
    CHECK(play("VX_K1_ROAR", &ans) == "VX_K1_ROAR" && ans == 1 && g_wait_ms == 0, "inside the collision lock: no wait, same answer");
    g_loader_busy = true;
    const uint32_t w = g_waits;
    CHECK(play("VX_K1_ROAR", &ans) == "VX_K1_ROAR" && ans != 1 && g_wait_ms == 0 && g_waits == w + 1,
          "the loader busy there: played all the same, the answer not known");
    g_loader_busy = false, bh::g_ts.collision_lock = 0;
  }

  // a mod with English voices only: its lines as they are
  reset(), bank_in_package("VX_E", {"VX_E_HI"}), ask("VX_E"), japanese(true), update();
  int r = 0;
  CHECK(queued("VX_E") == 1 && play("VX_E_HI", &r) == "VX_E_HI" && r == 1, "no Japanese twin: the English line is heard");
  CHECK(play("VX_E_NONE", &r).empty() && r == 0 && g_asked.empty() && said("VX_E_NONE: in no loaded sound bank"),
        "a cue no bank has: not played, answered false");
  bh::g_vlang_on = true, bh::g_others = 1;
  CHECK(play("VX_E_HI") == "VX_E_HI", "the same with the language set by tag");
  CHECK(play("VX_E_HI") == "VX_E_HI" && !g_bh_cue_exact[0], "and the name as it is holds for its own call only");

  // the menus (no stage): the game plays by name with no swap
  reset(), own_lines(), japanese(true), stage(false), update();
  CHECK(play("VX_K1_ROAR") == "VXJ_K1_ROAR", "on a menu: the loaded twin's line");

  // the language changed while the bank is loaded (Character Select's confirm)
  reset(), own_lines(), stage(false), update(), japanese(true), update();
  CHECK(queued("VX_K1") == 1 && queued("VXJ_K1") == 1 && play("VX_K1_ROAR") == "VX_K1_ROAR", "a menu: both loaded now");
  put32(0x8291D9C8, kMgr);
  CHECK(play("VX_K1_ROAR") == "VXJ_K1_ROAR", "the stage of the same audio queue: in Japanese");

  // both banks named by the mods: both stay, each queued once
  reset(), own_lines(), ask("VXJ_K1"), japanese(true), update();
  CHECK(queued("VX_K1") == 1 && queued("VXJ_K1") == 1, "a mod that names both banks keeps both, once each");
  reset(), bank_in_package("VX_K1", {"VX_K1_ROAR"}), bank_in_package("VXJ_K1", {"VXJ_K1_ROAR"}), ask("VXJ_K1"), update();
  CHECK(queued("VX_K1") == 1 && !queued("VXJ_K1") && play("VXJ_K1_ROAR") == "VX_K1_ROAR", "a bank named VXJ_: its English twin");

  // a select voice without a Japanese cue of its own
  reset(), own_lines(), bh::g_banks[0].both = true, japanese(true), update();
  CHECK(queued("VX_K1") == 1 && queued("VXJ_K1") == 1, "a bank whose own name is needed stays beside its twin");

  // the character's select voice in every choice of the three languages; the cue goes by the character's
  for (int game : {0, 1})
    for (int mine : {-1, 0, 1})
      for (int others : {-1, 0, 1}) {
        const int lang = mine < 0 ? game : mine, bank = others < 0 ? game : others;
        char what[120];
        snprintf(what, sizeof what, "select voice: game %d, mod characters %d, others %d", game, mine, others);
        const std::string heard = select_voice(game, mine, others, true);
        CHECK(heard == (lang ? "VXJ_K1_SELECT" : "VX_K1_SELECT"), what);
        CHECK(queued("VX_K1") == (!lang || !bank) && queued("VXJ_K1") == (lang || bank), (std::string(what) + ", the banks queued").c_str());
        CHECK(select_voice(game, mine, others, false) == "VX_K1_SELECT", (std::string(what) + ", English only").c_str());
      }
  // the script's lines of such a character: by the cue's own tag, and heard whatever was chosen for the character
  for (int others : {-1, 0, 1}) {
    select_voice(1, others == 1 ? 0 : 1, others, true), stage(), update();
    CHECK(play("VX_K1_ROAR") == (others ? "VXJ_K1_ROAR" : "VX_K1_ROAR"), "its other lines go by the bank's language");
  }
  reset(), bank_in_package("VX_K1", {"VX_C13_HI"}), bank_in_package("VXJ_K1", {"VXJ_C13_HI"}), ask("VX_K1");
  bh::g_vlang_on = true, bh::g_tags["C13"] = 1, update();
  CHECK(play("VX_C13_HI") == "VX_C13_HI", "a cue with the character's tag in a bank of another: heard in the bank's language");
  japanese(true), bh::g_tags["C13"] = 0, stage(), update();
  CHECK(play("VX_C13_HI") == "VXJ_C13_HI", "and the other way round");

  // other banks and places
  reset(), g_disk["D:\\data\\sound\\SE_X"] = {{"SE_X_HIT"}}, ask("SE_X"), japanese(true), update();
  CHECK(queued("SE_X") == 1 && play("SE_X_HIT") == "SE_X_HIT", "a bank that is no voice bank: as it is");
  reset(), g_disk["D:\\data\\sound\\VX_G"] = {{"VX_G_A"}}, g_disk["D:\\data\\sound\\VXJ_G"] = {{"VXJ_G_A"}};
  ask("VX_G"), japanese(true), update();
  CHECK(queued("VXJ_G") == 1 && play("VX_G_A") == "VXJ_G_A", "a served game file: its twin from the same place");
  reset(), bank_in_package("VX_G", {"VX_G_A"}), g_disk["D:\\data\\sound\\VXJ_G"] = {{"VXJ_G_B"}};
  ask("VX_G"), japanese(true), update();
  CHECK(queued("VX_G") == 1 && !queued("VXJ_G") && play("VX_G_A") == "VX_G_A", "a twin elsewhere is another mod's");
  {
    const std::string n(36, 'x');   // ("VX_" + 36 is 39 characters; 40 is the most a mod can name)
    const std::string en = "VX_" + n + "y", ja = "VXJ_" + n + "y";
    reset(), bank_in_package(en.c_str(), {en}), bank_in_package(ja.c_str(), {ja}), ask(en.c_str()), japanese(true), update();
    CHECK(queued(ja.c_str()) == 1 && play(en.c_str()) == ja, "the longest name's twin fits");
  }
  many_banks();
  system("rmdir /s /q out\\soundlang 2>nul");
  printf("%d ok, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
