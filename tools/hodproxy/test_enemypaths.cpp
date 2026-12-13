// Offline harness for enemypaths.h (built and run by tools/hodlib/test_enemypaths.py): the kind file's parser against
// the loader's text, the four vanilla gates, and the integrate hook on a fake guest memory: a recorded idle Skeleton
// moves by the path's velocity during the game's call and gets its own velocity back after it, a woken one is left
// alone, an object never recorded is never touched, and a stage change drops the records. No game, no exe code: the
// game's functions (the spawn, the integrate, the face helper, the animation call) are stand-ins here.
#include <windows.h>
#include <cmath>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>

static uint64_t g_regs[40];
static uint64_t& reg(void* ctx, int n) { return ((uint64_t*)ctx)[n]; }
static int g_logs;
static void logf(const char* f, ...) {
  va_list a;
  va_start(a, f);
  vprintf(f, a);
  printf("\n");
  va_end(a);
  g_logs++;
}
static std::string g_kind;   // (the kind file's text: what hub::kind_text hands the parser)
static int g_calls_face, g_calls_anim, g_next_calls;
static uint64_t g_room_ans = 1, g_sight_ans = 1;   // (Glasya Labolas's room-ahead and sight tests' answers)
static int g_calls_room, g_calls_sight;
namespace hub {
using Fn = void (*)(void* ctx, uint8_t* base);
struct Next {
  Fn fn;
  void operator()(void* c, uint8_t* b) const { g_next_calls++, fn(c, b); }
};
static int kind_text(const char*, std::string& out) { return g_kind.empty() ? 0 : (out = g_kind, 1); }
static uint32_t block(const char*, uint32_t, void*, uint8_t*) { return 0x40001000; }
static bool call(void*, uint8_t*, uint32_t guest, const uint64_t*, int, uint64_t* r3 = nullptr, const double* = nullptr,
                 double* = nullptr) {
  if (guest == 0x82242A88) g_calls_face++;
  if (guest == 0x8225CEC0) g_calls_anim++;
  if (guest == 0x82322E38 && r3) g_calls_room++, *r3 = g_room_ans;
  if (guest == 0x82322610 && r3) g_calls_sight++, *r3 = g_sight_ans;
  return true;
}
static std::wstring data_path(const char*) { return L""; }
}  // namespace hub
#include "hubcore.h"
#include "gamecore.h"
#include "enemypaths.h"

static int g_fail, g_pass;
static void check(const char* what, bool ok) {
  ok ? g_pass++ : g_fail++;
  printf("%s %s\n", ok ? "ok  " : "FAIL", what);
}

// ---- a fake guest memory: 4 GB reserved, pages committed on demand
static uint8_t* g_b;
static void commit(uint32_t a, uint32_t n) { VirtualAlloc(g_b + a, n, MEM_COMMIT, PAGE_READWRITE); }
static void w32(uint32_t a, uint32_t v) { *(uint32_t*)(g_b + a) = _byteswap_ulong(v); }
static void wf(uint32_t a, float f) {
  uint32_t u;
  memcpy(&u, &f, 4);
  w32(a, u);
}
static float rf(uint32_t a) {
  uint32_t u = _byteswap_ulong(*(uint32_t*)(g_b + a));
  float f;
  memcpy(&f, &u, 4);
  return f;
}
static void wstr(uint32_t a, const char* s) { memcpy(g_b + a, s, strlen(s) + 1); }

constexpr uint32_t kEM = 0x50000000, kTable = 0x50001000, kStageMgr = 0x50002000, kStageList = 0x50003000;
constexpr uint32_t kStageEntry = 0x50004000, kStageStr = 0x50005000, kName = 0x50006000;
constexpr uint32_t kSkel = 0x51000000, kOther = 0x51100000, kSprite = 0x51200000, kSprList = 0x51300000;
constexpr uint32_t kSpriteVt = 0x51400000;
static void set_stage(const char* s) { wstr(kStageStr, s); }
static void make_world() {
  g_b = (uint8_t*)VirtualAlloc(nullptr, 1ull << 32, MEM_RESERVE, PAGE_NOACCESS);
  commit(0x8291D000, 0x1000), commit(0x82933000, 0x2000);
  for (uint32_t a : {kEM, kTable, kStageMgr, kStageList, kStageEntry, kStageStr, kName, kSprite, kSprList, kSpriteVt})
    commit(a, 0x1000);
  commit(kSkel, 0x10000), commit(kOther, 0x10000);
  w32(gc::kGlobalFacts[(int)gc::G::entity_manager].addr, kEM), w32(kEM + 0xAC, kTable), w32(kEM + 0xB0, kTable + 16 * 16);
  // handles 0x00010001 (the Skeleton), 0x00010002 (another enemy)
  w32(kTable + 16, 0x00010001), w32(kTable + 16 + 4, kSkel);
  w32(kTable + 32, 0x00010002), w32(kTable + 32 + 4, kOther);
  w32(enemypaths::kStageList, kStageMgr), w32(kStageMgr + 12, 0), w32(kStageMgr + 0xCC, kStageList),
      w32(kStageMgr + 0xD0, kStageList + 4);
  w32(kStageList, kStageEntry), w32(kStageEntry + 0x10, kStageStr);
  set_stage("stage31_00");
  w32(kSkel, 0x821E54F8);       // (ya_skl's vtable)
  w32(kOther, 0x821E54F8);
  wf(kSkel + 88, 100.f), wf(kSkel + 92, 200.f), wf(kSkel + 120, 1.f);
  w32(kSkel + 264, kSprList), w32(kSkel + 268, kSprList + 4), w32(kSprList, kSprite), w32(kSprite, kSpriteVt);
  w32(kSpriteVt + 0x70, 0x8225C258);
  *(uint16_t*)(g_b + kSprite + 8) = _byteswap_ushort(2);   // (it stands: animation 2)
  wf(kOther + 88, 100.f), wf(kOther + 92, 200.f);
}
// the game's spawn stand-in: returns the handle in r3
static uint32_t g_spawn_handle;
static void game_spawn(void* c, uint8_t*) { reg(c, 3) = g_spawn_handle; }
static float g_seen_vx, g_seen_vy;   // (the velocity the game's integrate saw)
static void game_integrate(void* c, uint8_t*) {
  uint32_t o = (uint32_t)reg(c, 3);
  g_seen_vx = rf(o + 128), g_seen_vy = rf(o + 132);
  wf(o + 88, rf(o + 88) + g_seen_vx / 60.f);
}
static void spawn(const char* nm, int x, int y, uint32_t h) {
  wstr(kName, nm);
  uint64_t ctx[40] = {};
  ctx[3] = kName, ctx[4] = (uint64_t)(x >> 1), ctx[5] = (uint64_t)y;
  g_spawn_handle = h;
  enemypaths::spawn(hub::Next{game_spawn}, ctx, g_b);
}
static double g_dt = 1.0 / 60;   // (the integrate's f1: the game's frame time)
static void integrate(uint32_t obj) {
  uint64_t ctx[48] = {};
  ctx[3] = obj;
  memcpy((uint8_t*)ctx + enemypaths::kCtxF1, &g_dt, 8);
  enemypaths::integrate(hub::Next{game_integrate}, ctx, g_b);
}

int main(int argc, char** argv) {
  // ---- the parser
  std::string why;
  char w[200];
  check("no file: off (no hooks: gate 1)", !enemypaths::ready());
  enemypaths::g_loaded = false;
  g_kind = "kinds 1\n";
  check("no rows: off (gate 1)", !enemypaths::ready());
  enemypaths::g_loaded = false;
  g_kind = argc > 1 ? argv[1] : "";
  if (g_kind.empty()) {
    FILE* f = fopen("enemy_paths.txt", "rb");
    char buf[8192];
    size_t n = f ? fread(buf, 1, sizeof buf, f) : 0;
    if (f) fclose(f);
    g_kind.assign(buf, n);
  }
  check("the loader's text parses", enemypaths::ready() && enemypaths::g_nrows == 2 && enemypaths::g_npaths == 2);
  const enemypaths::Path& p0 = enemypaths::g_paths[0];
  check("the Normal path's points, speed, pause, mode", p0.n == 3 && p0.x[0] == 80.f && p0.x[2] == 200.f &&
                                                           p0.speed == 60.f && p0.pause == 30 && p0.mode == 1 && p0.resume);
  check("the Hard row has its own path id (+5000) and :h", enemypaths::g_rows[1].diff == 1 &&
                                                                enemypaths::g_paths[enemypaths::g_rows[1].path].id == 5001);
  check("a row's x is the spawn's (record x >> 1)", enemypaths::g_rows[0].px == 100 && enemypaths::g_rows[0].py == 200);
  {
    const char* bad[] = {"kinds 2\npts s 1 0 60 0 1 0 0 1 1\npath s 2 2 ya_skl 1\n",
                         "kinds 1\npts s 1 0 60 0 1 0 0\npath s 2 2 ya_skl 1\n",
                         "kinds 1\npts s 1 3 60 0 1 0 0 1 1\npath s 2 2 ya_skl 1\n",
                         "kinds 1\npts s 1 0 999 0 1 0 0 1 1\npath s 2 2 ya_skl 1\n",
                         "kinds 1\npts s 1 0 60 0 1 0 0 1 1\npath s 2 2 ya_skl 7\n",
                         "kinds 1\npts s 1 0 60 0 1 0 0 1 1\npath:x s 2 2 ya_skl 1\n",
                         "kinds 1\npts s 1 0 60 0 1 0 0 1 1\npts s 1 0 60 0 1 0 0 1 1\npath s 2 2 ya_skl 1\n"};
    int refused = 0;
    for (const char* t : bad) refused += !enemypaths::parse(t, w, sizeof w);
    check("bad files are refused whole", refused == 7);
    // (the tables of one start: 1024 paths and 4096 rows fit, one more of either is refused; a drop line is logged)
    std::string big = "kinds 1\ndrop stage31_09 3 7\n", rows;
    for (int i = 0; i < 1024; i++) {
      char ln[96];
      snprintf(ln, sizeof ln, "pts st%d %d 1 60 0 1 0 0 10 0\n", i / 8, i % 8 + 1);
      big += ln;
    }
    for (int i = 0; i < 4096; i++) {
      char ln[96];
      snprintf(ln, sizeof ln, "path st%d %d 0 ya_skl %d\n", i % 128, 2 * i, i / 128 % 8 + 1);
      rows += ln;
    }
    int logs = g_logs;
    bool ok = enemypaths::parse(big + rows, w, sizeof w);
    check("1024 paths and 4096 rows fit; the drop line is logged", ok && enemypaths::g_npaths == 1024 &&
                                                                       enemypaths::g_nrows == 4096 && g_logs == logs + 1);
    check("the last row names its own stage's path", enemypaths::g_rows[4095].path >= 0 &&
              !strcmp(enemypaths::g_paths[enemypaths::g_rows[4095].path].stage, "st127") &&
              enemypaths::g_paths[enemypaths::g_rows[4095].path].id == 8);
    check("a 4097th row is refused", !enemypaths::parse(big + rows + "path st0 1 0 ya_skl 1\n", w, sizeof w));
    check("a 1025th path is refused", !enemypaths::parse(big + "pts st200 1 1 60 0 1 0 0 10 0\n" + rows, w, sizeof w));
    check("a bad drop line is refused", !enemypaths::parse("kinds 1\ndrop x\n" + rows, w, sizeof w));
    enemypaths::parse(g_kind, w, sizeof w);   // (back to the good table)
  }

  // ---- the integrate
  make_world();
  integrate(kSkel);
  check("nothing recorded: the game's call, the object untouched (gate 3)", g_seen_vx == 0.f && g_next_calls == 1 &&
                                                                               rf(kSkel + 128) == 0.f);
  set_stage("stage05_00");   // (a stage without rows: a default chapter's)
  spawn("ya_skl", 200, 200, 0x00010001);
  integrate(kSkel);
  check("a stage without rows records nothing", enemypaths::g_nrec == 0 && g_seen_vx == 0.f);
  set_stage("stage31_00");
  w32(0x82933588 + 4036, 0);   // (Normal; the byte is the first of the word)
  *(g_b + 0x82933588 + 4036) = 0;
  spawn("ya_skl", 200, 200, 0x00010001);
  check("the row's placement is recorded", enemypaths::g_nrec == 1);
  spawn("ya_skl", 202, 200, 0x00010002);
  check("another placement is not", enemypaths::g_nrec == 1);
  // a state outside the idle mask before its first idle frame (a class's one-frame start, the Minotaur's 0): not a wake
  w32(kSkel + 0xF3A4, 1), wf(kSkel + 128, 7.f);
  integrate(kSkel);
  check("a start-up state before its first idle frame is not a wake", g_seen_vx == 7.f &&
                                                                         !enemypaths::g_rec[0].woke);
  // idle (state 0), its own vx 0: it walks toward point 1 (x 80 is nearest? 100 - 80 = 20; it starts at the nearest)
  w32(kSkel + 0xF3A4, 0), wf(kSkel + 128, 7.f);
  integrate(kSkel);
  check("idle: the game's integrate sees the path's velocity", fabsf(fabsf(g_seen_vx) - 60.f) < 0.01f);
  check("its own velocity is back after the call", rf(kSkel + 128) == 7.f);
  check("it walks toward its nearest point (x 80: left)", g_seen_vx < 0.f);
  check("it was turned (it faced right) and its walk animation played", g_calls_face == 1 && g_calls_anim == 1);
  integrate(kOther);
  check("an object never recorded is never touched", g_seen_vx == 0.f && rf(kOther + 128) == 0.f);
  // woken (state 1): left alone
  w32(kSkel + 0xF3A4, 1);
  integrate(kSkel);
  check("woken: the class's own velocity (its fight is its own)", g_seen_vx == 7.f);
  // idle again: back on the path (resume 1)
  w32(kSkel + 0xF3A4, 0);
  integrate(kSkel);
  check("idle again with resume: back on the path", fabsf(fabsf(g_seen_vx) - 60.f) < 0.01f);
  // reach the point: it pauses (velocity 0), then sets out for the next
  for (int i = 0; i < 200; i++) {
    integrate(kSkel);
    if (g_seen_vx == 0.f) break;
  }
  check("at a point it stands for its pause", g_seen_vx == 0.f);
  for (int i = 0; i < 40; i++) integrate(kSkel);
  check("then sets out for the next point (right)", g_seen_vx > 0.f);
  // dying: left alone
  *(g_b + kSkel + 466) = 1;
  integrate(kSkel);
  check("dying: left alone", g_seen_vx == 7.f);
  *(g_b + kSkel + 466) = 0;
  // the handle freed and the address reused: not ours any more
  w32(kTable + 16, 0x00020001);
  integrate(kSkel);
  check("a freed handle: the object is left alone", g_seen_vx == 7.f);
  w32(kTable + 16, 0x00010001);
  // a stage change drops the records (gate 4)
  set_stage("stage05_00");
  spawn("ya_skl", 200, 200, 0x00010002);
  check("a spawn in another stage drops the records", enemypaths::g_nrec == 0);
  integrate(kSkel);
  check("and the old object is no longer steered", g_seen_vx == 7.f);
  // Hard: the :h row
  set_stage("stage31_00");
  *(g_b + 0x82933588 + 4036) = 1;
  spawn("ya_skl", 200, 200, 0x00010001);
  check("on Hard the :h row records it", enemypaths::g_nrec == 1);
  // ---- Enemy Maker copies (rows "<class>.*"), made bosses, an "extend" AI's first move
  check("name_match: a .* row matches its class's copies only", enemypaths::name_match("ya_skl.*", "ya_skl.190") &&
                                                                     !enemypaths::name_match("ya_skl.*", "ya_skl") &&
                                                                     !enemypaths::name_match("ya_skl.*", "ya_sklx.1") &&
                                                                     enemypaths::name_match("ya_skl", "ya_skl"));
  check("row_class_is: the row names the object's class", enemypaths::row_class_is("ya_skl.*", 0) &&
                                                             enemypaths::row_class_is("ya_skl", 0) &&
                                                             !enemypaths::row_class_is("axe_am.*", 0) &&
                                                             !enemypaths::row_class_is("ya_sk", 0));
  *(g_b + 0x82933588 + 4036) = 0;
  enemypaths::parse("kinds 1\npts stage31_00 1 1 60 0 1 80 200 200 200\npath stage31_00 400 200 ya_skl.* 1\n"
                    "path stage31_00 404 200 axe_am.* 1\n", w, sizeof w);
  set_stage("stage05_00"), spawn("x", 0, 0, 0x00010001), set_stage("stage31_00");   // (records dropped)
  spawn("ya_skl.190", 400, 200, 0x00010001);
  check("a copy's installed name is recorded through its .* row", enemypaths::g_nrec == 1);
  spawn("ya_skl.191", 404, 200, 0x00010002);
  check("a .* row of another class does not take a Skeleton copy", enemypaths::g_nrec == 1);
  w32(kSkel + 0xF3A4, 0), wf(kSkel + 128, 7.f);
  integrate(kSkel);
  check("the copy walks its path", fabsf(fabsf(g_seen_vx) - 60.f) < 0.01f);
  enemypaths::note_ai_moved(kSkel);
  integrate(kSkel);
  check("after its extend AI's first move the path lets go for good", g_seen_vx == 7.f);
  w32(kSkel + 0xF3A4, 0);
  integrate(kSkel);
  check("even when idle again", g_seen_vx == 7.f);
  {   // (its AI's `move path` then: path_anim, the walk / stand of its class (ya_skl 0 / 2) on the first sprite)
    auto spr_anim = [](int n) { *(uint16_t*)(g_b + kSprite + 8) = _byteswap_ushort((uint16_t)n); };
    spr_anim(2);
    check("move path, moving with its stand showing: its walk (0)", enemypaths::path_anim(g_b, kSkel, 1) == 0);
    spr_anim(0);
    check("moving with its walk showing: nothing", enemypaths::path_anim(g_b, kSkel, 1) == -1);
    check("waiting at a point with its walk showing: its stand (2)", enemypaths::path_anim(g_b, kSkel, 0) == 2 &&
                                                                          enemypaths::path_anim(g_b, kSkel, 2) == 2);
    spr_anim(1);
    check("another animation (its attack) is left alone", enemypaths::path_anim(g_b, kSkel, 1) == -1 &&
                                                              enemypaths::path_anim(g_b, kSkel, 0) == -1);
    spr_anim(2), w32(kSkel + 0xF3A4, 1);
    check("its own think out of its idle state: nothing", enemypaths::path_anim(g_b, kSkel, 1) == -1);
    w32(kSkel + 0xF3A4, 0);
    check("no path (-1): nothing", enemypaths::path_anim(g_b, kSkel, -1) == -1);
    check("an object not recorded: nothing", enemypaths::path_anim(g_b, kOther, 1) == -1);
    spr_anim(0);
  }
  set_stage("stage05_00"), spawn("x", 0, 0, 0x00010001), set_stage("stage31_00");
  *(g_b + kSkel + 0xEC) = 1;
  spawn("ya_skl.190", 400, 200, 0x00010001);
  check("a copy made a boss (boss byte +0xEC) is left alone", enemypaths::g_nrec == 0);
  *(g_b + kSkel + 0xEC) = 0;
  // ---- a DLC flyer (the stand-in, its module object, state +17600, parts' flip and side float)
  {
    constexpr uint32_t kDll = 0x52000000, kParts = 0x52010000;
    commit(kDll, 0x6000), commit(kParts, 0x1000);
    w32(kOther, enemypaths::kStandIn), w32(kOther + enemypaths::kDllObj, kDll);
    w32(kDll + 696, kParts), w32(kDll + 700, kParts + 2 * 132);
    w32(kParts + 48, 0), w32(kParts + 132 + 48, 0);   // (facing left: flip 0)
    wf(kDll + 17612, -1.f);
    wf(kOther + 88, 300.f), wf(kOther + 92, 100.f), wf(kOther + 128, 5.f), wf(kOther + 132, 6.f);
    enemypaths::parse("kinds 1\npts stage31_00 1 0 60 0 1 300 100 400 100 400 200\npath stage31_00 600 100 DLL_FCbat 1\n"
                      "path stage31_00 602 100 DLL_FCbigbat 1\n", w, sizeof w);
    set_stage("stage05_00"), spawn("x", 0, 0, 0x00010001), set_stage("stage31_00");
    spawn("DLL_FCcrow", 600, 100, 0x00010002);
    check("a DLC enemy whose name has no row is not recorded", enemypaths::g_nrec == 0);
    spawn("DLL_FCbat", 600, 100, 0x00010002);
    check("a DLC bat at its row is recorded (by its placed name)", enemypaths::g_nrec == 1);
    w32(kDll + 17600, 0);   // (hangs: idle)
    integrate(kOther);      // (at point 1: its pause is 0, on to point 2)
    integrate(kOther);
    check("it flies to point 2 (right) through the stand-in's velocity", fabsf(g_seen_vx - 60.f) < 0.01f &&
                                                                         fabsf(g_seen_vy) < 0.01f);
    check("its own velocity is back", rf(kOther + 128) == 5.f && rf(kOther + 132) == 6.f);
    check("turned by its parts' flip and side float (right: flip 2, +1.0)",
          *(uint32_t*)(g_b + kParts + 48) == _byteswap_ulong(2) && *(uint32_t*)(g_b + kParts + 132 + 48) == _byteswap_ulong(2) &&
          rf(kDll + 17612) == 1.f);
    check("part 0 plays its flight animation (1)", *(uint32_t*)(g_b + kParts) == _byteswap_ulong(1));
    w32(kDll + 17600, 2);   // (woken)
    integrate(kOther);
    check("woken: its own velocity", g_seen_vx == 5.f);
    set_stage("stage05_00"), spawn("x", 0, 0, 0x00010001), set_stage("stage31_00");
    *(g_b + kDll + 17660) = 1;
    spawn("DLL_FCbigbat", 602, 100, 0x00010002);
    check("a Phantom Bat in its Giant form is left alone", enemypaths::g_nrec == 0);
  }
  auto rd32 = [](uint32_t a) { return _byteswap_ulong(*(uint32_t*)(g_b + a)); };
  // ---- AI-only records: a scripted enemy's "*" row, and path_step (an AI's `move path`, hod.enemy_path)
  {
    w32(kOther, 0x821E0000);   // (a class the hook has no row for)
    wf(kOther + 88, 100.f), wf(kOther + 92, 200.f), wf(kOther + 128, 5.f);
    enemypaths::parse("kinds 1\npts stage31_00 1 1 60 2 1 100 200 200 200\npath stage31_00 700 200 * 1\n", w, sizeof w);
    set_stage("stage05_00"), spawn("x", 0, 0, 0x00010001), set_stage("stage31_00");
    double vx = 1, vy = 1;
    check("no record: path_step -1 with no velocity, path_has 0",
          enemypaths::path_step(g_b, kOther, 0, false, &vx, &vy) == -1 && vx == 0 && vy == 0 &&
              enemypaths::path_has(g_b, kOther) == 0);
    spawn("dLL_PWorm", 700, 200, 0x00010002);
    check("a \"*\" row records whatever is placed at its spot, AI-only", enemypaths::g_nrec == 1 &&
                                                                         enemypaths::g_rec[0].ai &&
                                                                         enemypaths::g_rec[0].cls == -1);
    integrate(kOther);
    check("the hook never steers an AI-only record", g_seen_vx == 5.f);
    check("path_has 1", enemypaths::path_has(g_b, kOther) == 1);
    int k1 = enemypaths::path_step(g_b, kOther, 0, false, &vx, &vy);   // (at point 1: its 2-frame pause)
    check("at a point: 0 (its pause), no velocity", k1 == 0 && vx == 0 && vy == 0);
    enemypaths::path_step(g_b, kOther, 0, false, &vx, &vy), enemypaths::path_step(g_b, kOther, 0, false, &vx, &vy);
    int k2 = enemypaths::path_step(g_b, kOther, 0, false, &vx, &vy);
    check("then 1: toward point 2 (right) at the path's speed", k2 == 1 && fabs(vx - 60) < 0.01 && fabs(vy) < 0.01);
    int k3 = enemypaths::path_step(g_b, kOther, 90, false, &vx, &vy);
    check("a speed given is used instead of the path's", k3 == 1 && fabs(vx - 90) < 0.01);
    check("a class the hook has no row for: no picture", enemypaths::path_anim(g_b, kOther, 1) == -1);
    *(g_b + kOther + 0xEC) = 1;
    set_stage("stage05_00"), spawn("x", 0, 0, 0x00010001), set_stage("stage31_00");
    spawn("dLL_PWorm", 700, 200, 0x00010002);
    check("never a boss (its boss byte), AI-only or not", enemypaths::g_nrec == 0);
    *(g_b + kOther + 0xEC) = 0;
  }
  // ---- Glasya Labolas: idle only while its alert flag +0xF3F4 is 0; it hops by its own lunge (state 4 from step 0)
  // at its idle loop's end; lost for kLoseSecs with Resume on: the flag cleared, back to its path
  {
    w32(kSkel, 0x821E4238);
    enemypaths::parse("kinds 1\npts stage31_00 1 1 60 0 1 20 200 300 200\npath stage31_00 800 200 grasha 1\n", w,
                      sizeof w);
    set_stage("stage05_00"), spawn("x", 0, 0, 0x00010001), set_stage("stage31_00");
    wf(kSkel + 88, 100.f), wf(kSkel + 128, 7.f), wf(kSkel + 120, 1.f), w32(kSkel + 0xF3A4, 1), w32(kSkel + 0xF3D0, 9);
    *(g_b + kSkel + 0xF3F4) = 0, *(g_b + kSprite + 74) = 1;   // (mid-loop)
    spawn("grasha", 800, 200, 0x00010001);
    integrate(kSkel);
    check("Glasya Labolas mid idle loop: no hop yet, no velocity of the path's (its own 7)",
          g_seen_vx == 7.f && rd32(kSkel + 0xF3A4) == 1);
    int faces = g_calls_face;
    *(g_b + kSprite + 74) = 0;   // (its idle loop's end)
    integrate(kSkel);
    check("loop end, its point (x 20) behind it: turned by the face helper, the hop waits",
          g_calls_face == faces + 1 && rd32(kSkel + 0xF3A4) == 1 && g_seen_vx == 7.f);
    wf(kSkel + 120, -1.f);   // (as the face helper leaves it)
    int rooms = g_calls_room;
    integrate(kSkel);
    check("facing it: its room test asked, its own hop started (state 4, step 0), no velocity written",
          g_calls_room == rooms + 1 && rd32(kSkel + 0xF3A4) == 4 && rd32(kSkel + 0xF3D0) == 0 && g_seen_vx == 7.f);
    integrate(kSkel);
    check("during its hop: left to the game, not a wake", rd32(kSkel + 0xF3A4) == 4 && !enemypaths::g_rec[0].woke);
    w32(kSkel + 0xF3A4, 1), wf(kSkel + 88, 60.f);   // (landed 40 px on)
    integrate(kSkel);
    check("the hop measured (40 px) and the next one started at once (loop end, 40 px to go)",
          fabsf(enemypaths::g_rec[0].hop_len - 40.f) < 0.5f && rd32(kSkel + 0xF3A4) == 4);
    w32(kSkel + 0xF3A4, 1), wf(kSkel + 88, 30.f);   // (10 px from its point: there, about half a hop)
    *(g_b + kSprite + 74) = 1;
    integrate(kSkel);
    check("within half a hop of its point: there, on to the next (x 300)", enemypaths::g_rec[0].wp == 1 &&
                                                                         rd32(kSkel + 0xF3A4) == 1);
    *(g_b + kSprite + 74) = 0, wf(kSkel + 120, 1.f), g_room_ans = 0;
    for (int i = 0; i < 3; i++) integrate(kSkel);
    check("no room ahead three times: no hop, on to the next point (back to x 20)",
          rd32(kSkel + 0xF3A4) == 1 && enemypaths::g_rec[0].wp == 0);
    g_room_ans = 1;
    *(g_b + kSkel + 0xF3F4) = 1, g_sight_ans = 1;   // (it saw the player)
    for (int i = 0; i < 300; i++) integrate(kSkel);
    check("alert while its sight test sees the player: its own AI, the flag kept", g_seen_vx == 7.f &&
                                                                                 *(g_b + kSkel + 0xF3F4) == 1);
    g_sight_ans = 0;
    for (int i = 0; i < 179; i++) integrate(kSkel);
    check("unseen for 179 frames: the flag still set", *(g_b + kSkel + 0xF3F4) == 1);
    w32(kSkel + 0xF3A4, 6);
    integrate(kSkel);
    check("the 180th frame in its beam (state 6): not cleared mid-move", *(g_b + kSkel + 0xF3F4) == 1);
    w32(kSkel + 0xF3A4, 1);
    integrate(kSkel);
    check("lost, in its idle state: the flag cleared", *(g_b + kSkel + 0xF3F4) == 0);
    wf(kSkel + 120, -1.f), wf(kSkel + 88, 100.f);
    integrate(kSkel);
    check("idle again: back on its path (it hops toward x 20)", rd32(kSkel + 0xF3A4) == 4 && !enemypaths::g_rec[0].woke);
    // (Resume off: lost or not, it stays awake)
    enemypaths::parse("kinds 1\npts stage31_00 1 1 60 0 0 20 200 300 200\npath stage31_00 800 200 grasha 1\n", w,
                      sizeof w);
    set_stage("stage05_00"), spawn("x", 0, 0, 0x00010001), set_stage("stage31_00");
    w32(kSkel + 0xF3A4, 1), *(g_b + kSkel + 0xF3F4) = 0, *(g_b + kSprite + 74) = 1;
    spawn("grasha", 800, 200, 0x00010001);
    integrate(kSkel);
    *(g_b + kSkel + 0xF3F4) = 1, g_sight_ans = 0;
    for (int i = 0; i < 400; i++) integrate(kSkel);
    check("Resume off: never cleared, never steered again", *(g_b + kSkel + 0xF3F4) == 1 && rd32(kSkel + 0xF3A4) == 1);
    g_sight_ans = 1, *(g_b + kSprite + 74) = 1;
  }
  // ---- the Succubus: idle while her handler is 0x823489B0; turned by sprite 0's flip and +0xF3CC
  {
    w32(kSkel, 0x821E4CF0);
    enemypaths::parse("kinds 1\npts stage31_00 1 1 60 0 1 80 200 200 200\npath stage31_00 900 200 sakyu 1\n", w,
                      sizeof w);
    set_stage("stage05_00"), spawn("x", 0, 0, 0x00010001), set_stage("stage31_00");
    wf(kSkel + 88, 100.f), wf(kSkel + 128, 7.f), w32(kSkel + 0xF3A8, 0x82348600);   // (another handler: disguised)
    w32(kSprite + 0x30, 2), w32(kSkel + 0xF3CC, 2);                                 // (drawn facing right)
    spawn("sakyu", 900, 200, 0x00010001);
    integrate(kSkel);
    check("a Succubus in another handler (disguised) is not steered", g_seen_vx == 7.f);
    int faces = g_calls_face;
    w32(kSkel + 0xF3A8, 0x823489B0);
    integrate(kSkel);
    check("in her handler 0x823489B0 she walks her path (left, to x 80)", fabsf(g_seen_vx + 60.f) < 0.01f);
    check("turned as her turn does: sprite 0's flip 0 and +0xF3CC 0, not the face helper",
          rd32(kSprite + 0x30) == 0 && rd32(kSkel + 0xF3CC) == 0 && g_calls_face == faces);
  }
  // ---- the timers count the game's frame time (the integrate's f1), not frames: a 1 s pause (60) lasts 1 s at 30,
  // 60 and 120 fps; path_step (`move path`, hod.enemy_path) times by the dt its record's last integrate saw
  {
    auto pause_calls = [&](double dt) {   // (calls from its arrival at point 1 until it moves again)
      w32(kSkel, 0x821E54F8), w32(kSkel + 0xF3A4, 0), wf(kSkel + 88, 100.f), wf(kSkel + 128, 7.f);
      enemypaths::parse("kinds 1\npts stage31_00 1 1 60 60 1 100 200 300 200\npath stage31_00 950 200 ya_skl 1\n", w,
                        sizeof w);
      set_stage("stage05_00"), spawn("x", 0, 0, 0x00010001), set_stage("stage31_00");
      spawn("ya_skl", 950, 200, 0x00010001);
      g_dt = dt;
      int n = 0;
      for (; n < 1000; n++) {
        integrate(kSkel);
        if (g_seen_vx != 0.f) break;
      }
      g_dt = 1.0 / 60;
      return n;
    };
    int n30 = pause_calls(1.0 / 30), n60 = pause_calls(1.0 / 60), n120 = pause_calls(1.0 / 120);
    check("a 1 s pause: 31 calls at 30 fps, 61 at 60, 121 at 120 (the arrival call, then 1 s of frames)",
          n30 == 31 && n60 == 61 && n120 == 121);
    double nan = std::nan("");
    check("an f1 that can't be a frame's time (NaN, 0, over 0.25 s): timed at 60 fps",
          pause_calls(nan) == 61 && pause_calls(0.0) == 61 && pause_calls(0.5) == 61);
    w32(kOther, 0x821E0000);
    wf(kOther + 88, 100.f), wf(kOther + 92, 200.f);
    enemypaths::parse("kinds 1\npts stage31_00 1 1 60 60 1 100 200 200 200\npath stage31_00 700 200 * 1\n", w, sizeof w);
    set_stage("stage05_00"), spawn("x", 0, 0, 0x00010001), set_stage("stage31_00");
    spawn("dLL_PWorm", 700, 200, 0x00010002);
    g_dt = 1.0 / 30;
    integrate(kOther);   // (an AI-only record: not steered, but its dt is kept)
    g_dt = 1.0 / 60;
    double vx = 0, vy = 0;
    int waits = 0;
    while (waits < 1000 && enemypaths::path_step(g_b, kOther, 0, false, &vx, &vy) == 0) waits++;
    check("path_step times its pause by the record's integrate dt (30 fps: 1 s in 31 calls)", waits == 31);
  }
  printf("%d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
