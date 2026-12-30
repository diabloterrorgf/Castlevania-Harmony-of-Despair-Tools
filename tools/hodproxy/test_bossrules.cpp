// Offline harness for bossrules.h's Stage boss rows (built and run by tools/hodlib/test_bossrules.py;
// docs/research/ANY_ENEMY_BOSS.md §5 P1-P3): the "boss" kind and "kinds 3", the boss byte at the spawn's HP setter
// call (P2: only for a boss row's placement, only on that call, only for a class on bossbyte.h's allow-list or a copy
// of one, never for a stand-in or Bone Pillar), the boss music
// once when a player enters the boss's map area and the fade when it is beaten (P1: not for a class with its own
// music), a boss that leaves without dying is not beaten while a need row's is (P3), a respawn stays beaten, and
// Survival keeps it all off. No game, no exe code: the game's functions are stand-ins on a fake guest memory.
#include <windows.h>
#include <cmath>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>

static uint64_t& reg(void* ctx, int n) { return ((uint64_t*)ctx)[n]; }
static int g_logs;
static char g_last_log[300];
static void logf(const char* f, ...) {
  va_list a;
  va_start(a, f);
  vsnprintf(g_last_log, sizeof g_last_log, f, a);
  va_end(a);
  printf("  log: %s\n", g_last_log);
  g_logs++;
}
static std::string g_kind;
static int g_switch_calls, g_switch_slot = -1;
static uint8_t* g_bp;
namespace hub {
using Fn = void (*)(void* ctx, uint8_t* base);
struct Next {
  Fn fn;
  void operator()(void* c, uint8_t* b) const { fn(c, b); }
};
static int kind_text(const char*, std::string& out) { return g_kind.empty() ? 0 : (out = g_kind, 1); }
static bool call(void*, uint8_t*, uint32_t guest, const uint64_t* a, int n, uint64_t* = nullptr, const double* = nullptr,
                 double* = nullptr);
static std::wstring data_path(const char*) { return L""; }
}  // namespace hub
#include "hubcore.h"
#include "gamecore.h"
#include "bossrules.h"

static int g_fail, g_pass;
static void check(const char* what, bool ok) {
  ok ? g_pass++ : g_fail++;
  printf("%s %s\n", ok ? "ok  " : "FAIL", what);
}

static uint8_t* g_b;
static void commit(uint32_t a, uint32_t n) { VirtualAlloc(g_b + a, n, MEM_COMMIT, PAGE_READWRITE); }
static void w32(uint32_t a, uint32_t v) { *(uint32_t*)(g_b + a) = _byteswap_ulong(v); }
static uint32_t r32(uint32_t a) { return _byteswap_ulong(*(uint32_t*)(g_b + a)); }
static void w16(uint32_t a, uint16_t v) { *(uint16_t*)(g_b + a) = _byteswap_ushort(v); }
static void wf(uint32_t a, float f) {
  uint32_t u;
  memcpy(&u, &f, 4);
  w32(a, u);
}
static void wstr(uint32_t a, const char* s) { memcpy(g_b + a, s, strlen(s) + 1); }

constexpr uint32_t kEM = 0x50000000, kTable = 0x50001000, kStageMgr = 0x50002000, kStageList = 0x50003000;
constexpr uint32_t kStageEntry = 0x50004000, kStageStr = 0x50005000, kName = 0x50006000, kMgr = 0x50007000;
constexpr uint32_t kMusic = 0x50008000, kMap = 0x50009000, kHdr = 0x5000A000, kLayer = 0x5000B000;
constexpr uint32_t kPList = 0x5000C000, kPHandles = 0x5000D000;
constexpr uint32_t kBoss = 0x51000000, kZomb = 0x51100000, kPlayer = 0x51200000, kBoss2 = 0x51300000;
constexpr uint32_t kSkelVt = 0x821E54F8, kZombVt = 0x821E55F0, kDulaVt = 0x821E3DC0;   // (Dullahan: on the list)
constexpr uint32_t hBoss = 0x00010001, hZomb = 0x00010002, hPlayer = 0x00010003, hBoss2 = 0x00010004;
constexpr uint32_t kW = 64, kH = 32;   // (the map: 64 x 32 cells of 16 px)

namespace hub {
static bool call(void*, uint8_t*, uint32_t guest, const uint64_t* a, int n, uint64_t*, const double*, double*) {
  if (guest == bossrules::kFnMusicSwitchBoss) {
    g_switch_calls++, g_switch_slot = n ? (int)a[0] : -1;
    w32(kMusic + 4, 3);   // (the game's switch: fading the old cue)
  }
  return true;
}
}  // namespace hub

static void set_area(int x0, int x1, int area) {   // (cells x0..x1 of every row: the high byte is the map area)
  for (uint32_t cy = 0; cy < kH; cy++)
    for (int cx = x0; cx <= x1; cx++) w16(kLayer + 2 * (cy * kW + (uint32_t)cx), (uint16_t)(area << 8));
}
static void make_world() {
  g_b = (uint8_t*)VirtualAlloc(nullptr, 1ull << 32, MEM_RESERVE, PAGE_NOACCESS);
  g_bp = g_b;
  commit(0x8291D000, 0x1000), commit(0x82933000, 0x2000), commit(0x821E1000, 0x5000);
  for (uint32_t a : {kEM, kTable, kStageMgr, kStageList, kStageEntry, kStageStr, kName, kMgr, kMusic, kMap, kHdr, kLayer,
                     kPList, kPHandles})
    commit(a, 0x1000);
  for (uint32_t a : {kBoss, kZomb, kPlayer, kBoss2}) commit(a, 0x10000);
  // every vtable's first slot (+0) its own function (a copy keeps it); +20 the base update most classes share
  uint32_t vts[] = {kSkelVt, kZombVt, kDulaVt, bossrules::kStandinVt, bossrules::kHonebVt, 0x821E2C68, 0x821E2658, 0x821E2748,
                    0x821E1F38, 0x821E29E0, 0x821E1AE8, 0x821E22E0, 0x821E2478, 0x821E1CD8};
  for (uint32_t i = 0; i < sizeof vts / 4; i++) w32(vts[i], 0x82300000 + 0x100 * i), w32(vts[i] + 20, 0x82241300);
  w32(gc::kGlobalFacts[(int)gc::G::entity_manager].addr, kEM), w32(kEM + 0xAC, kTable), w32(kEM + 0xB0, kTable + 16 * 16);
  w32(kTable + 16, hBoss), w32(kTable + 16 + 4, kBoss);
  w32(kTable + 32, hZomb), w32(kTable + 32 + 4, kZomb);
  w32(kTable + 48, hPlayer), w32(kTable + 48 + 4, kPlayer);
  w32(kTable + 64, hBoss2), w32(kTable + 64 + 4, kBoss2);
  w32(gc::kGlobalFacts[(int)gc::G::stage_manager].addr, kStageMgr), w32(kStageMgr + 12, 0), w32(kStageMgr + 0xCC, kStageList),
      w32(kStageMgr + 0xD0, kStageList + 4);
  w32(kStageList, kStageEntry), w32(kStageEntry + 0x10, kStageStr);
  wstr(kStageStr, "stage31_99");
  w32(bossrules::kEnemyMgr, kMgr);
  w32(gc::kGlobalFacts[(int)gc::G::music_manager].addr, kMusic), w32(kMusic + 4, 2), w32(kMusic + 76, 5), w32(kMusic + 44, 9);   // (stage music on)
  w32(gc::kGlobalFacts[(int)gc::G::stage_world].addr, kMap), w32(kMap + 0x10, kHdr), w32(kMap + 0x14, kLayer), w16(kHdr + 4, kW), w16(kHdr + 6, kH);
  set_area(0, 31, 1), set_area(32, 63, 3);   // (two rooms: x < 512 px area 1, the rest area 3)
  w32(gc::kGlobalFacts[(int)gc::G::char_table].addr, kPList), w32(kPList + 0x14, kPHandles), w32(kPHandles, hPlayer);
  w32(kPlayer + 8, 2), wf(kPlayer + 0x8D4, 100.f), wf(kPlayer + 0x8D8, 100.f);   // (a player in area 1)
  w32(kBoss, kSkelVt), wf(kBoss + 88, 700.f), wf(kBoss + 92, 100.f);      // (the boss in area 3)
  w32(kZomb, kZombVt), wf(kZomb + 88, 300.f), wf(kZomb + 92, 100.f);
  w32(kBoss2, kSkelVt);
  w32(bossrules::kGameState + bossrules::kModeOff, 1);   // (co-op)
}

// the game's spawn stand-in: its factory made the object; it calls the HP setter (return 0x8224C74C), which records
// what the boss byte was when the game's setter ran; returns the handle
static uint32_t g_obj, g_handle, g_lr = bossrules::kHpSetterRet;
static int g_seen_boss = -1;
static void game_hp(void* c, uint8_t*) { g_seen_boss = hubcore::rd8(g_bp, (uint32_t)reg(c, 3) + 236); }
static void game_spawn(void* c, uint8_t* b) {
  uint64_t ctx[40] = {};
  ctx[3] = g_obj, ctx[0x100 / 8] = g_lr;
  bossrules::hp_setter(hub::Next{game_hp}, ctx, b);
  reg(c, 3) = g_handle;
}
static void spawn(const char* nm, int x, int y, uint32_t obj, uint32_t h) {
  wstr(kName, nm);
  uint64_t ctx[40] = {};
  ctx[3] = kName, ctx[4] = (uint64_t)(x >> 1), ctx[5] = (uint64_t)y;
  g_obj = obj, g_handle = h, g_seen_boss = -1;
  bossrules::spawn(hub::Next{game_spawn}, ctx, g_b);
}
static void game_nothing(void*, uint8_t*) {}
static void frame() {
  uint64_t ctx[40] = {};
  bossrules::stage_update(hub::Next{game_nothing}, ctx, g_b);
}
static bool beaten_all() {   // (the view's verdict for this stage)
  bossrules::View v;
  bossrules::view(g_b, v);
  return v.all_beaten;
}

int main() {
  char w[200];
  // ---- the parser
  check("kinds 3 with a boss row parses", bossrules::parse("kinds 3\nboss stage31_99 1400 200 ya_skl\n"
                                                           "need stage31_99 600 200 zombi\nboss:h stage31_99 2 2 a\n",
                                                           w, sizeof w) &&
                                              bossrules::g_nrows == 3);
  const bossrules::Row& r0 = bossrules::g_rows[0];
  check("a boss row is a tag, a need and a boss", r0.boss && r0.tag && r0.need && !r0.gate && r0.px == 700);
  check("a need row is not a tag", bossrules::g_rows[1].need && !bossrules::g_rows[1].tag && !bossrules::g_rows[1].boss);
  check("boss:h is Hard only", bossrules::g_rows[2].boss && bossrules::g_rows[2].diff == 1);
  check("kinds 4 is refused", !bossrules::parse("kinds 4\nboss s 1 1 a\n", w, sizeof w));
  check("an unknown kind is refused", !bossrules::parse("kinds 3\nbos s 1 1 a\n", w, sizeof w));
  g_kind = "kinds 3\nboss stage31_99 1400 200 ya_skl\nneed stage31_99 600 200 zombi\n";
  bossrules::g_loaded = false;
  check("the file turns it on, and the HP setter's row too", bossrules::ready() && bossrules::boot_boss());

  make_world();
  // ---- P2: the boss byte (only for a class on bossbyte.h's list; the boss row's placement is a Dullahan here)
  w32(kSkelVt + 20, 0x82300F00);   // (the Skeleton: an update of its own, still not on the list)
  w32(kBoss, kDulaVt);
  spawn("ya_skl", 1400, 200, kBoss, hBoss);
  check("P2: the boss row's placement (a listed class) has the boss byte when the game's HP setter runs", g_seen_boss == 1);
  spawn("zombi", 600, 200, kZomb, hZomb);
  check("P2: a need row's placement does not", g_seen_boss == 0 && hubcore::rd8(g_b, kZomb + 236) == 0);
  hubcore::wr8(g_b, kBoss2 + 236, 0);
  g_lr = 0x82240000;
  spawn("ya_skl", 1400, 200, kBoss2, hBoss2);
  check("P2: another call of the HP setter (not the spawn's) is left alone", g_seen_boss == 0);
  g_lr = bossrules::kHpSetterRet;
  w32(kBoss2, bossrules::kHonebVt);
  spawn("ya_skl", 1400, 200, kBoss2, hBoss2);
  check("P2: Bone Pillar keeps no boss byte", g_seen_boss == 0);
  w32(kBoss2, bossrules::kStandinVt);
  spawn("ya_skl", 1400, 200, kBoss2, hBoss2);
  check("P2: the stand-in keeps its own (0 here)", g_seen_boss == 0);
  {
    uint64_t ctx[40] = {};
    ctx[3] = kBoss2, ctx[0x100 / 8] = bossrules::kHpSetterRet;
    w32(kBoss2, kSkelVt);
    bossrules::hp_setter(hub::Next{game_hp}, ctx, g_b);
    check("P2: the HP setter outside a boss row's spawn is left alone", g_seen_boss == 0);
  }
  spawn("ya_skl", 1400, 200, kBoss, hBoss);   // (the boss row's handle is the Dullahan's again)
  *(g_b + 0x82933588 + 4036) = 1;   // (Hard: the row is for both)
  hubcore::wr8(g_b, kBoss + 236, 0);
  spawn("ya_skl", 1400, 200, kBoss, hBoss);
  check("P2: a both-difficulty row on Hard too", g_seen_boss == 1);
  *(g_b + 0x82933588 + 4036) = 0;
  check("P2: every listed class is a class of the list (the list is the one bossbyte.h)",
        [] {
          for (const bossbyte::Entry& e : bossbyte::kAllow)
            if (!bossrules::boss_byte_class(g_b, e.vt)) return false;
          return sizeof bossbyte::kAllow / sizeof bossbyte::kAllow[0] == 10;
        }());
  w32(kBoss, kSkelVt);   // (not on the list, even with an update of its own)
  hubcore::wr8(g_b, kBoss + 236, 0);
  spawn("ya_skl", 1400, 200, kBoss, hBoss);
  check("P2: an unlisted class keeps no boss byte, even with an update of its own", g_seen_boss == 0 &&
                                                                                      hubcore::rd8(g_b, kBoss + 236) == 0);
  w32(kSkelVt + 20, bossrules::kBaseUpdate);   // (the Skeleton's real update: the base update)
  spawn("ya_skl", 1400, 200, kBoss, hBoss);
  check("P2: ... nor with the base update", g_seen_boss == 0 && hubcore::rd8(g_b, kBoss + 236) == 0);
  w32(kBoss, kZombVt);
  spawn("ya_skl", 1400, 200, kBoss, hBoss);
  check("P2: a Zombie keeps no boss byte (AB-1)", g_seen_boss == 0);
  w32(kBoss, 0x821E2C68);   // (death: an exe boss on the list, its vt+20 the base update)
  spawn("ya_skl", 1400, 200, kBoss, hBoss);
  check("P2: a listed exe boss whose update is the base update gets it", g_seen_boss == 1);
  commit(0x5000E000, 0x1000);
  w32(0x5000E000, r32(kDulaVt)), w32(0x5000E000 + 20, 0x82241300);   // (a copy of Dullahan's vtable: +0 kept)
  w32(kBoss, 0x5000E000), hubcore::wr8(g_b, kBoss + 236, 0);
  spawn("ya_skl", 1400, 200, kBoss, hBoss);
  check("P2: a copy of a listed class (its vtable's first slot) gets it", g_seen_boss == 1);
  w32(0x5000E000, r32(kZombVt));   // (a copy of the Zombie's)
  hubcore::wr8(g_b, kBoss + 236, 0);
  spawn("ya_skl", 1400, 200, kBoss, hBoss);
  check("P2: a copy of an unlisted class does not", g_seen_boss == 0);
  // ---- P2: the art loader 82242170 (B-proxy-stock-dula-boss-art): a P2 object loads its class's art, enemy/
  {
    auto art = [](uint32_t o, uint32_t name) {
      uint64_t ctx[40] = {};
      ctx[3] = o, ctx[4] = name, g_seen_boss = -1;
      bossrules::art_folder(hub::Next{game_hp}, ctx, g_b);
    };
    w32(kBoss, kDulaVt), hubcore::wr8(g_b, kBoss + 236, 0);
    spawn("ya_skl", 1400, 200, kBoss, hBoss);
    art(kBoss, kName);
    check("art: a stage boss given the byte loads with +236 clear (enemy/), and has it again after",
          g_seen_boss == 0 && hubcore::rd8(g_b, kBoss + 236) == 1);
    art(kBoss, kName);
    check("art: ... on every load of its art", g_seen_boss == 0 && hubcore::rd8(g_b, kBoss + 236) == 1);
    art(kBoss, 0);
    check("art: no name: left alone", g_seen_boss == 1);
    hubcore::wr8(g_b, kBoss2 + 236, 1), w32(kBoss2, 0x821E2C68);
    art(kBoss2, kName);
    check("art: an object with a byte of its own (not given here) keeps boss/", g_seen_boss == 1);
    w32(kBoss, kZombVt);
    art(kBoss, kName);
    check("art: the address reused by another class: left alone", g_seen_boss == 1);
    w32(kBoss, kDulaVt);
    bossrules::g_gen++;
    art(kBoss, kName);
    check("art: the address reused in another stage: left alone", g_seen_boss == 1);
    bossrules::g_gen--;
    hubcore::wr8(g_b, kBoss + 236, 0);
    art(kBoss, kName);
    check("art: byte 0: left alone", g_seen_boss == 0 && hubcore::rd8(g_b, kBoss + 236) == 0);
    {   // (the first spawn of a new stage: spawn() bumps the generation only after the game's spawn returns)
      char was[sizeof bossrules::g_stage];
      memcpy(was, bossrules::g_stage, sizeof was);
      snprintf(bossrules::g_stage, sizeof bossrules::g_stage, "stage_before");
      uint32_t gen0 = bossrules::g_gen;
      spawn("ya_skl", 1400, 200, kBoss, hBoss);
      art(kBoss, kName);
      check("art: the first boss spawned in a new stage loads from enemy/ too",
            bossrules::g_gen == gen0 + 1 && g_seen_boss == 0 && hubcore::rd8(g_b, kBoss + 236) == 1);
      memcpy(bossrules::g_stage, was, sizeof was);
    }
    for (uint32_t i = 0; i < bossrules::kMaxGiven + 1; i++) bossrules::given_add(g_b, 0x60000000 + 0x400 * i, kDulaVt);
    check("art: a full list gives way to the newest", bossrules::given_is(0x60000000 + 0x400 * bossrules::kMaxGiven, kDulaVt) &&
                                                          !bossrules::given_is(0x60000000, kDulaVt));
  }
  w32(kBoss, kSkelVt), hubcore::wr8(g_b, kBoss + 236, 0);   // (the rest as before: a Skeleton boss row)
  spawn("ya_skl", 1400, 200, kBoss, hBoss);

  // ---- P1: the music
  frame();
  check("P1: no player in the boss's area: no switch", g_switch_calls == 0);
  w32(kMusic + 76, 0xFFFFFFFF);   // (the intro: the stage's cue has not begun)
  wf(kPlayer + 0x8D4, 800.f);
  frame();
  check("P1: during the intro: the switch waits", g_switch_calls == 0);
  w32(kMusic + 76, 5);
  frame();
  check("P1: a player in the boss's area: the boss slot's switch, once", g_switch_calls == 1 && g_switch_slot == 0);
  w32(kMusic + 4, 5);
  frame(), frame();
  check("P1: ... not again in this run", g_switch_calls == 1);
  hubcore::wr8(g_b, kZomb + bossrules::kBeaten, 0);
  hubcore::wr8(g_b, kBoss + bossrules::kDying, 1);
  frame();
  check("P1: the boss dies but a need row lives: the music fades (every boss row beaten)",
        hubcore::rd8(g_b, kMusic + 36) == 1);
  check("P3: the clear still waits for the need row", !beaten_all());
  hubcore::wr8(g_b, kBoss + bossrules::kDying, 0);   // (its object reused: the row stays beaten for the run)
  check("P3: a row seen dying stays beaten", bossrules::g_rows[0].died);
  spawn("ya_skl", 1400, 200, kBoss, hBoss);
  check("P3: ... also after a respawn in the same run", bossrules::g_rows[0].died);

  // ---- a new run (another stage, then back): P3's stale guard and own music
  wstr(kStageStr, "stage31_98");
  spawn("ya_skl", 1400, 200, kBoss, hBoss);
  wstr(kStageStr, "stage31_99");
  hubcore::wr8(g_b, kMusic + 36, 0), w32(kMusic + 4, 2), g_switch_calls = 0;
  spawn("ya_skl", 1400, 200, kBoss, hBoss);
  spawn("zombi", 600, 200, kZomb, hZomb);
  check("a new run: the boss row is not beaten", !bossrules::g_rows[0].died);
  w32(kTable + 48 + 0, hPlayer);
  w32(kBoss, 0x821E2C68);   // (death: a class with its own boss music)
  frame();
  check("P1: a class with its own boss music: no switch", g_switch_calls == 0);
  commit(0x5000E000, 0x1000);
  w32(0x5000E000, r32(0x821E2C68)), w32(0x5000E000 + 20, 0x82241300);   // (a copy of death's vtable: +0 kept)
  w32(kBoss, 0x5000E000);
  frame();
  check("P1: ... nor a copy of one (its vtable's first slot)", g_switch_calls == 0);
  w32(0x5000E000, r32(kSkelVt));   // (a copy of the Skeleton's: no music of its own)
  check("P1: a copy of a normal class has none", !bossrules::own_music(g_b, kBoss));
  w32(kBoss, kSkelVt);
  w32(kTable + 16, 0);   // (the boss's handle goes stale: removed without dying)
  w32(kTable + 32, 0);   // (and the need row's Zombie's)
  int logs = g_logs;
  check("P3: a boss that left without dying is not beaten", !beaten_all() && g_logs > logs &&
                                                                strstr(g_last_log, "left without dying"));
  {
    bossrules::View v;
    bossrules::view(g_b, v);
    check("P3: ... while the need row's stale handle counts as beaten", !v.bosses_beaten && v.needs == 2);
  }
  w32(kTable + 16, hBoss), w32(kTable + 32, hZomb);

  // ---- secret: a need row without a tag whose object has the boss byte sleeps (+544) until a player reaches it
  {
    const uint32_t kFz = bossrules::kFrozen;
    auto new_run = [] {
      wstr(kStageStr, "stage31_97");
      spawn("ya_skl", 1400, 200, kBoss, hBoss);
      wstr(kStageStr, "stage31_99");
    };
    wf(kPlayer + 0x8D4, 800.f);   // (the player in area 3; the Zombie's row object at 300 px: area 1)
    hubcore::wr8(g_b, kZomb + 236, 1), hubcore::wr8(g_b, kZomb + kFz, 0);
    hubcore::wr8(g_b, kBoss + 236, 1), hubcore::wr8(g_b, kBoss + kFz, 0);
    new_run();
    spawn("zombi", 600, 200, kZomb, hZomb);
    check("secret: held from its spawn (before its first think)", hubcore::rd8(g_b, kZomb + kFz) == 1);
    hubcore::wr8(g_b, kZomb + kFz, 0);   // (the status code cleared it)
    frame();
    check("secret: held again by each stage update", hubcore::rd8(g_b, kZomb + kFz) == 1);
    spawn("ya_skl", 1400, 200, kBoss, hBoss);
    frame();
    check("secret: a tagged row's boss (a boss row) is not held", hubcore::rd8(g_b, kBoss + kFz) == 0);
    wf(kPlayer + 0x8D4, 100.f);   // (the player walks into area 1)
    frame();
    check("secret: a player in its area: +544 = 0, it wakes", hubcore::rd8(g_b, kZomb + kFz) == 0 &&
                                                                  bossrules::g_rows[1].woke &&
                                                                  strstr(g_last_log, "it wakes"));
    wf(kPlayer + 0x8D4, 800.f);
    hubcore::wr8(g_b, kZomb + kFz, 1);   // (a petrify later in the fight: the game's own)
    frame();
    check("secret: once woken, left alone for the run (the player gone again)", hubcore::rd8(g_b, kZomb + kFz) == 1);
    hubcore::wr8(g_b, kZomb + kFz, 0);
    new_run();
    spawn("zombi", 600, 200, kZomb, hZomb);
    check("secret: a new run holds it again", hubcore::rd8(g_b, kZomb + kFz) == 1 && !bossrules::g_rows[1].woke);
    hubcore::wr8(g_b, kZomb + kFz, 0), hubcore::wr8(g_b, kZomb + 236, 0);
    new_run();
    spawn("zombi", 600, 200, kZomb, hZomb);
    frame();
    check("secret: an object without the boss byte is not held", hubcore::rd8(g_b, kZomb + kFz) == 0);
    w32(kZomb, bossrules::kStandinVt), hubcore::wr8(g_b, kZomb + 236, 1);
    new_run();
    spawn("zombi", 600, 200, kZomb, hZomb);
    frame();
    check("secret: the stand-in (its module's boss) is not held", hubcore::rd8(g_b, kZomb + kFz) == 0);
    w32(kZomb, kZombVt);
    hubcore::wr8(g_b, kZomb + bossrules::kDying, 1);
    new_run();
    spawn("zombi", 600, 200, kZomb, hZomb);
    frame();
    check("secret: a dying one is not held", hubcore::rd8(g_b, kZomb + kFz) == 0);
    hubcore::wr8(g_b, kZomb + bossrules::kDying, 0);
    wf(kPlayer + 0x8D4, 100.f);
    new_run();
    spawn("zombi", 600, 200, kZomb, hZomb);
    check("secret: a player already in its area at the spawn: never held", hubcore::rd8(g_b, kZomb + kFz) == 0 &&
                                                                              bossrules::g_rows[1].woke &&
                                                                              !bossrules::g_rows[1].held);
    hubcore::wr8(g_b, kBoss + 236, 0), hubcore::wr8(g_b, kZomb + 236, 1);
    wf(kPlayer + 0x8D4, 800.f);
  }

  // ---- Survival
  w32(bossrules::kGameState + bossrules::kModeOff, 2);
  wstr(kStageStr, "stage31_99");
  g_switch_calls = 0;
  hubcore::wr8(g_b, kBoss2 + 236, 0);
  w32(kBoss2, kDulaVt);   // (a class P2 would give the byte outside Survival)
  spawn("ya_skl", 1400, 200, kBoss2, hBoss2);
  check("Survival: no boss byte", g_seen_boss == 0);
  frame();
  check("Survival: no music switch", g_switch_calls == 0);
  hubcore::wr8(g_b, kZomb + bossrules::kFrozen, 0);
  spawn("zombi", 600, 200, kZomb, hZomb);
  frame();
  check("Survival: no secret hold", hubcore::rd8(g_b, kZomb + bossrules::kFrozen) == 0);
  printf("%d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
