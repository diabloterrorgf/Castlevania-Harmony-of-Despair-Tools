// OpenHoD patrol paths (src/hod/levelrules/paths.cpp, built with /DHOD_PATHS_TEST): the HoD proxy's own harness
// (tools/hodproxy/test_enemypaths.cpp) carried over to the source port, plus the pure rules (paths_core.h) and what the
// port changed: the boot from HOD_FEATURES / HOD_FEATURE_DATA, the velocity as an answer (the object's +128 / +132
// never written; a rest_vy flyer's +132 0), and the caller's registers intact around the class's own calls. The game's
// functions (face helper, set-anim, Glasya Labolas's room and sight tests) are stand-ins that clobber registers.
#include <windows.h>

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>

#include "levelrules/levelrules.h"
#include "levelrules/paths_internal.h"

using namespace hod::levelrules;
namespace P = hod::levelrules::paths;

static int g_fail, g_pass, g_logs;
static void check(const char* what, bool ok) {
  ok ? g_pass++ : g_fail++;
  printf("%s %s\n", ok ? "ok  " : "FAIL", what);
}
void PathsTestLog(const char* line) {
  printf("log: %s\n", line);
  g_logs++;
}

static uint32_t g_copy_of;   // (the module object that is a copy, and of what)
static const char* g_copy_base;
static int g_copy_mode;
bool PathsTestCopy(uint32_t object, const char** base, int* mode) {
  if (object != g_copy_of || !g_copy_base) return false;
  return *base = g_copy_base, *mode = g_copy_mode, true;
}

static bool g_copy_moves, g_copy_falls;
bool PathsTestCopyMoves(uint32_t object) { return object == g_copy_of && g_copy_moves; }
bool PathsTestCopyFalls(uint32_t object) { return object == g_copy_of && g_copy_falls; }

// ---- a fake guest memory: 4 GB reserved, pages committed on demand
static uint8_t* g_b;
static void commit(uint32_t a, uint32_t n) { VirtualAlloc(g_b + a, n, MEM_COMMIT, PAGE_READWRITE); }
static void w8(uint32_t a, uint8_t v) { *(g_b + a) = v; }
static void w32(uint32_t a, uint32_t v) { *(uint32_t*)(g_b + a) = _byteswap_ulong(v); }
static uint32_t rd32(uint32_t a) { return _byteswap_ulong(*(uint32_t*)(g_b + a)); }
static void wf(uint32_t a, float f) {
  uint32_t u;
  memcpy(&u, &f, 4);
  w32(a, u);
}
static float rf(uint32_t a) {
  uint32_t u = rd32(a);
  float f;
  memcpy(&f, &u, 4);
  return f;
}
static float fbits(uint32_t u) {
  float f;
  memcpy(&f, &u, 4);
  return f;
}
static void wstr(uint32_t a, const char* s) { memcpy(g_b + a, s, strlen(s) + 1); }

constexpr uint32_t kEM = 0x50000000, kTable = 0x50001000, kStageMgr = 0x50002000, kStageList = 0x50003000;
constexpr uint32_t kStageEntry = 0x50004000, kStageStr = 0x50005000, kName = 0x50006000;
constexpr uint32_t kSkel = 0x51000000, kOther = 0x51100000, kSprite = 0x51200000, kSprList = 0x51300000;
constexpr uint32_t kSpriteVt = 0x51400000, kStackTop = 0x60010000;
static void set_stage(const char* s) { wstr(kStageStr, s); }
static void make_world() {
  g_b = (uint8_t*)VirtualAlloc(nullptr, 1ull << 32, MEM_RESERVE, PAGE_NOACCESS);
  commit(0x8291D000, 0x1000), commit(0x82933000, 0x2000);
  for (uint32_t a : {kEM, kTable, kStageMgr, kStageList, kStageEntry, kStageStr, kName, kSprite, kSprList, kSpriteVt})
    commit(a, 0x1000);
  commit(kSkel, 0x10000), commit(kOther, 0x10000);
  commit(kStackTop - 0x10000, 0x10000);
  w32(P::kEntityManager, kEM), w32(kEM + 0xAC, kTable), w32(kEM + 0xB0, kTable + 16 * 16);
  w32(kTable + 16, 0x00010001), w32(kTable + 16 + 4, kSkel);
  w32(kTable + 32, 0x00010002), w32(kTable + 32 + 4, kOther);
  w32(P::kStageList, kStageMgr), w32(kStageMgr + 12, 0), w32(kStageMgr + 0xCC, kStageList),
      w32(kStageMgr + 0xD0, kStageList + 4);
  w32(kStageList, kStageEntry), w32(kStageEntry + 0x10, kStageStr);
  set_stage("stage31_00");
  w32(kSkel, 0x821E54F8);  // (ya_skl's vtable)
  w32(kOther, 0x821E54F8);
  wf(kSkel + 88, 100.f), wf(kSkel + 92, 200.f), wf(kSkel + 120, 1.f);
  w32(kSkel + 264, kSprList), w32(kSkel + 268, kSprList + 4), w32(kSprList, kSprite), w32(kSprite, kSpriteVt);
  w32(kSpriteVt + 0x70, 0x8225C258);
  *(uint16_t*)(g_b + kSprite + 8) = _byteswap_ushort(2);  // (it stands: animation 2)
  wf(kOther + 88, 100.f), wf(kOther + 92, 200.f);
  w8(kSkel + 279, 1), w8(kOther + 279, 1);  // (active)
}

// ---- the game's functions: stand-ins that count, answer and clobber the caller's registers
static int g_calls_face, g_calls_anim, g_calls_room, g_calls_sight;
static uint64_t g_room_ans = 1, g_sight_ans = 1;
static bool g_call_frame_ok = true;   // (every call ran below the caller's r1, with its back chain)
static float g_face_x, g_face_y;      // (the point the face helper was given)
static bool g_face_turns;             // (it turns the enemy, as the game's does)
static void clobber(PPCContext& c) {
  c.r7.u64 = 0xDEAD, c.r11.u64 = 0xDEAD, c.f1.f64 = -99.0, c.lr = 0x1234, c.r31.u64 = 0xDEAD;
}
static void frame_check(PPCContext& c) {
  if (c.r1.u32 >= kStackTop - 0x100 || rd32(c.r1.u32) != kStackTop - 0x100) g_call_frame_ok = false;
}
static void fn_face(PPCContext& c, uint8_t*) {
  frame_check(c);
  g_calls_face++;
  g_face_x = rf(c.r4.u32), g_face_y = rf(c.r4.u32 + 4);
  if (g_face_turns) wf(c.r3.u32 + 120, g_face_x > rf(c.r3.u32 + 88) ? 1.f : -1.f), w32(kSprite + 0x30, g_face_x > rf(c.r3.u32 + 88) ? 2 : 0);
  clobber(c);
  c.r3.u64 = 0;
}
static void fn_anim(PPCContext& c, uint8_t*) {
  frame_check(c);
  g_calls_anim++;
  if (c.r3.u32 != kSprite || c.f1.f64 != 0.0 || c.r5.u64 != 1 || c.r6.u64 != 0 || c.r7.u64 != 1) g_call_frame_ok = false;
  *(uint16_t*)(g_b + c.r3.u32 + 8) = _byteswap_ushort((uint16_t)c.r4.u32);   // (as the game's call: the sprite plays it)
  clobber(c);
}
static void fn_room(PPCContext& c, uint8_t*) {
  frame_check(c);
  g_calls_room++;
  clobber(c);
  c.r3.u64 = g_room_ans;
}
static void fn_sight(PPCContext& c, uint8_t*) {
  frame_check(c);
  g_calls_sight++;
  clobber(c);
  c.r3.u64 = g_sight_ans;
}
PPCFunc* PathsTestFn(uint32_t guest) {
  switch (guest) {
    case 0x82242A88: return fn_face;
    case 0x8225CEC0: return fn_anim;
    case 0x82322E38: return fn_room;
    case 0x82322610: return fn_sight;
  }
  return nullptr;
}

// ---- the spawn's binding and the integrate's copy-port, as the game build calls them
static void spawn(const char* nm, int x, int y, uint32_t h) {
  wstr(kName, nm);
  static PPCContext ctx;
  PathBind(ctx, g_b, kName, x >> 1, y, h);
}
static float g_seen_vx, g_seen_vy;   // (the velocity the position step used)
static double g_dt = 1.0 / 60;
static bool g_regs_ok = true;        // (r3, r7, f1, r1, lr as the caller had them after every PathIntegrate)
static PathVel integrate(uint32_t obj) {
  static PPCContext ctx;
  ctx.r3.u64 = obj, ctx.r7.u64 = obj, ctx.f1.f64 = g_dt, ctx.r1.u64 = kStackTop - 0x100, ctx.lr = 0x82241300;
  ctx.r31.u64 = 0x31;
  w32(kStackTop - 0x100, 0);
  PathVel pv = PathIntegrate(ctx, g_b, ctx.r3.u32, ctx.f1.f64);
  if (ctx.r3.u32 != obj || ctx.r7.u32 != obj || memcmp(&ctx.f1.f64, &g_dt, 8) ||ctx.r1.u32 != kStackTop - 0x100 ||
      ctx.lr != 0x82241300 || ctx.r31.u64 != 0x31)
    g_regs_ok = false;
  g_seen_vx = fbits(pv.vx), g_seen_vy = fbits(pv.vy);
  wf(obj + 88, rf(obj + 88) + g_seen_vx / 60.f);   // (the position step: pos += vel * dt at 60 fps)
  return pv;
}
static void drop() { set_stage("stage05_00"), spawn("x", 0, 0, 0x00010001), set_stage("stage31_00"); }

static const char* kLoaderText =
    "kinds 1\npts stage31_00 1 1 60 30 1 80 200 140 200 200 200\npts stage31_00 5001 1 90 30 1 80 200 140 200 200 200\n"
    "path:n stage31_00 200 200 ya_skl 1\npath:h stage31_00 200 200 ya_skl 5001\n";

static void core_tests() {
  static P::Tables t;
  char w[200];
  check("core: the loader's text parses", P::parse(kLoaderText, t, w, sizeof w) && t.rows.size() == 2 && t.paths.size() == 2);
  const P::Path& p0 = t.paths[0];
  check("core: points, speed, pause, mode, resume", p0.n == 3 && p0.x[0] == 80.f && p0.x[2] == 200.f &&
                                                       p0.speed == 60.f && p0.pause == 30 && p0.mode == 1 && p0.resume);
  check("core: :h row with its own path id", t.rows[1].diff == 1 && t.paths[t.rows[1].path].id == 5001 &&
                                                 t.rows[0].diff == 0);
  check("core: a row's x is the spawn's (record x >> 1)", t.rows[0].px == 100 && t.rows[0].py == 200);
  check("core: spawn_y sign-extends bit 13", P::spawn_y(0x3FFF) == -1 && P::spawn_y(0x1000) == 0x1000);
  const char* bad[] = {"kinds 2\npts s 1 0 60 0 1 0 0 1 1\npath s 2 2 ya_skl 1\n",
                       "kinds 1\npts s 1 0 60 0 1 0 0\npath s 2 2 ya_skl 1\n",
                       "kinds 1\npts s 1 3 60 0 1 0 0 1 1\npath s 2 2 ya_skl 1\n",
                       "kinds 1\npts s 1 0 999 0 1 0 0 1 1\npath s 2 2 ya_skl 1\n",
                       "kinds 1\npts s 1 0 60 0 1 0 0 1 1\npath s 2 2 ya_skl 7\n",
                       "kinds 1\npts s 1 0 60 0 1 0 0 1 1\npath:x s 2 2 ya_skl 1\n",
                       "kinds 1\npts s 1 0 60 0 1 0 0 1 1\npts s 1 0 60 0 1 0 0 1 1\npath s 2 2 ya_skl 1\n",
                       "kinds 1\npts s 1 0 60 0 1 0 0 1 1\n",
                       "kinds 1\npts s 1 0 60 0 1 0 0 1 99999\npath s 2 2 ya_skl 1\n",
                       "kinds 1\npts s 1 0 60 0 1 0 0 1 1\npath s 2 2 ya_skl 1 extra\n"};
  int refused = 0;
  // (the seventh has its path id twice: the first pts row counts, so its path row is good)
  for (const char* b : bad) refused += !P::parse(b, t, w, sizeof w);
  P::parse(bad[6], t, w, sizeof w);
  check("core: a file with no good path row is refused", refused == 9 && t.rows.size() == 1 && t.paths.size() == 1);
  check("core: CRLF lines and blank lines are accepted",
        P::parse("kinds 1\r\n\r\npts s 1 0 60 0 1 0 0 1 1\r\n   \r\npath s 2 2 ya_skl 1\r\n", t, w, sizeof w));
  {
    static std::string named;
    auto log = [](const char* line) { named += std::string(line) + "\n"; };
    named.clear();
    const bool ok = P::parse("kinds 1\ndrop stage31_09 3 7\ndrop x\npts a 1 0 60 0 1 0 0 1 1\npts a 2 9 60 0 1 0 0 1 1\n"
                             "path a 2 2 ya_skl 1\npath a 4 2 ya_skl 2\npath b 2 2 ya_skl 1\npath a 6 2 ya_skl 1\n",
                             t, w, sizeof w, log);
    auto has = [&](const char* q) { return named.find(q) != std::string::npos; };
    check("core: a bad path leaves out itself and the placements on it, each named; the rest stays",
          ok && t.paths.size() == 1 && t.rows.size() == 2 && t.rows[1].px == 3 && has("line 3 left out") &&
              has("line 5 left out: id 1 or more") && has("line 7 left out") && has("line 8 left out") &&
              !has("line 6") && !has("line 9"));
    check("core: the drop line is logged once", has("left out stage stage31_09 (3 paths, 7 placements)") &&
                                                    named.find("stage31_09") == named.rfind("stage31_09"));
    // 100 chapters, each with more than one start's tables held before (1024 paths, 4096 rows, 32 points, 1 MB)
    std::string big = "kinds 1\n";
    for (int ch = 0; ch < 100; ch++) {
      const std::string st = " stage" + std::to_string(100 + ch) + "_00 ";
      for (int i = 1; i <= 100; i++) big += "pts" + st + std::to_string(i) + " 1 60 0 1 0 0 10 0\n";
      for (int i = 0; i < 500; i++) big += "path" + st + std::to_string(2 * i) + " 0 ya_skl " + std::to_string(i % 100 + 1) + "\n";
    }
    big += "pts stage199_00 20000 0 60 0 1";
    for (int i = 0; i < 1000; i++) big += " " + std::to_string(i) + " 5";
    big += "\npath stage199_00 1 0 ya_skl 20000\n";
    named.clear();
    check("core: the full tables of 100 chapters", big.size() > (1u << 20) && P::parse(big, t, w, sizeof w, log) &&
                                                       t.paths.size() == 10001 && t.rows.size() == 50001 && named.empty() &&
                                                       t.rows_of.Of("stage150_00").size() == 500);
    check("core: a path of 1000 points", t.paths.back().n == 1000 && t.paths.back().x[999] == 999.f &&
                                             t.paths[t.rows.back().path].id == 20000);
  }
  // modes
  P::Path p{};
  p.n = 3, p.speed = 60, p.x = {0, 100, 200}, p.y = {0, 0, 0};
  P::Rec r{};
  r.dir = 1, r.wp = 2;
  p.mode = 0;
  check("core: loop: after the last point the first", P::advance(p, r) && r.wp == 0 && r.dir == 1);
  r.wp = 2, r.dir = 1, p.mode = 1;
  check("core: there and back: after the last point back to the one before", P::advance(p, r) && r.wp == 1 && r.dir == -1);
  r.wp = 0, r.dir = -1;
  check("core: there and back: at the first point out again", P::advance(p, r) && r.wp == 1 && r.dir == 1);
  r.wp = 2, r.dir = 1, p.mode = 2;
  check("core: once: no point after the last", !P::advance(p, r));
  {
    P::Rec q{};
    q.dir = 1, q.wp = 2, q.best = 1e30f, q.dt = 1.f / 60;
    float vx, vy, tx, ty;
    check("core: once: arriving at the last point ends it (2), then it stands",
          P::step(q, p, 199.f, 0.f, false, 60.f, &vx, &vy, &tx, &ty) == 2 && q.done &&
              P::step(q, p, 0.f, 0.f, false, 60.f, &vx, &vy, &tx, &ty) == 2 && vx == 0.f);
  }
  // the pause in seconds of dt, and the walker's step
  auto pause_calls = [&](double dt, int pause) {
    P::Path pp{};
    pp.n = 2, pp.speed = 60, pp.mode = 1, pp.pause = pause, pp.x = {100, 300}, pp.y = {200, 200};
    P::Rec q{};
    q.dir = 1, q.best = 1e30f, q.dt = (float)dt;
    float vx, vy, tx, ty;
    int n = 0;
    for (; n < 1000; n++)
      if (P::step(q, pp, 100.f, 200.f, false, 60.f, &vx, &vy, &tx, &ty) == 1) break;
    return n;
  };
  check("core: a 1 s pause (60): 31 calls at 30 fps, 61 at 60, 121 at 120 (the arrival, then 1 s)",
        pause_calls(1.0 / 30, 60) == 31 && pause_calls(1.0 / 60, 60) == 61 && pause_calls(1.0 / 120, 60) == 121);
  {
    // the fastest paths land on their points: from any distance the point is reached in the frames the way needs
    int late = 0;
    for (int fps : {30, 60, 120})
      for (float sp : {60.f, 240.f, 300.f, 480.f, 4800.f})
        for (int k = 0; k < 64; k++) {
          P::Path pp{};
          pp.n = 2, pp.speed = (int)sp, pp.mode = 1, pp.pause = 0, pp.x = {0, 100.f + k}, pp.y = {0, 0};
          P::Rec q{};
          q.dir = 1, q.wp = 1, q.best = 1e30f, q.dt = 1.f / fps;
          float x = 0.f, vx, vy, tx, ty;
          int n = 0;
          for (; n < 1000 && q.wp == 1; n++) P::step(q, pp, x, 0.f, false, sp, &vx, &vy, &tx, &ty), x += vx * q.dt;
          late += n > (int)((100.f + k) / (sp / fps)) + 2 || fabsf(x - (100.f + k)) >= 4.f;
        }
    check("core: a fast path stops on its point (no jumping over it and back)", late == 0);
  }
  check("core: a half-second pause (30) at 60 fps: 31 calls", pause_calls(1.0 / 60, 30) == 31);
  check("core: frame_dt: a dt that can't be a frame's is 1/60", P::frame_dt(std::nan("")) == P::kFrameDt &&
                                                                     P::frame_dt(0.0) == P::kFrameDt &&
                                                                     P::frame_dt(0.5) == P::kFrameDt &&
                                                                     P::frame_dt(1.0 / 30) == (float)(1.0 / 30));
  {
    P::Path pp{};
    pp.n = 2, pp.mode = 0, pp.x = {0, 100}, pp.y = {0, 100};
    P::Rec q{};
    q.dir = 1, q.wp = 1, q.best = 1e30f, q.dt = 1.f / 60;
    float vx, vy, tx, ty;
    P::step(q, pp, 0.f, 0.f, false, 60.f, &vx, &vy, &tx, &ty);
    bool walk = fabsf(vx - 60.f) < 1e-3f && vy == 0.f;
    q = P::Rec{}, q.dir = 1, q.wp = 1, q.best = 1e30f, q.dt = 1.f / 60;
    P::step(q, pp, 0.f, 0.f, true, 60.f, &vx, &vy, &tx, &ty);
    check("core: a walker goes by x only, a flyer along the line", walk && fabsf(vx - 42.426f) < 0.01f &&
                                                                       fabsf(vy - 42.426f) < 0.01f);
    // stuck: no progress for 2 s (timed by dt) -> on to the next point
    q = P::Rec{}, q.dir = 1, q.wp = 1, q.best = 1e30f, q.dt = 1.f / 60;
    int n = 0;
    while (n < 1000 && q.wp == 1) P::step(q, pp, 0.f, 0.f, false, 60.f, &vx, &vy, &tx, &ty), n++;
    check("core: stuck 2 s at 60 fps: the 122nd call goes on to the next point", n == 122 && q.wp == 0);
    q = P::Rec{}, q.dir = 1, q.wp = 1, q.best = 1e30f, q.dt = 1.f / 30;
    n = 0;
    while (n < 1000 && q.wp == 1) P::step(q, pp, 0.f, 0.f, false, 60.f, &vx, &vy, &tx, &ty), n++;
    check("core: stuck 2 s at 30 fps: the 62nd call", n == 62);
  }
  {
    P::Path pp{};
    pp.n = 2, pp.mode = 1, pp.x = {0, 300}, pp.y = {0, 0};
    P::Rec q{};
    q.dir = 1, q.wp = 1, q.best = 1e30f;
    check("core: hop_tried: room and nearer: hop", P::hop_tried(q, pp, 200.f, true) && q.best == 200.f);
    const bool h2 = P::hop_tried(q, pp, 200.f, true), h3 = P::hop_tried(q, pp, 200.f, true);
    const bool h4 = P::hop_tried(q, pp, 200.f, true);
    check("core: hop_tried: no nearer: two more hops, the third try without progress: on to the next point",
          h2 && h3 && !h4 && q.wp == 0 && q.dir == -1 && q.tries == 0);
    q.tries = 0;
    check("core: hop_tried: no room: no hop", !P::hop_tried(q, pp, 10.f, false));
    check("core: hop_arrive 24 before a hop, 0.6 of it after (at least 12)",
          P::hop_arrive(P::Rec{}) == 24.f && [] {
            P::Rec h{};
            h.hop_len = 40.f;
            P::Rec s{};
            s.hop_len = 10.f;
            return fabsf(P::hop_arrive(h) - 24.f) < 1e-4f && P::hop_arrive(s) == 12.f;
          }());
  }
}

// Two copies on a there-and-back path of 1000 px, the second late by `late` s (or early: < 0): every half second it is told
// how far behind it is, when both walk the same way. The gap (px) after `secs`, and the longest move in one frame.
static float catch_up_gap(float speed, float dt, float late, float secs, float* longest) {
  P::Path p{};
  p.n = 2, p.speed = speed, p.mode = 1, p.pause = 30, p.x = {0, 1000}, p.y = {0, 0};
  struct Copy { P::Rec r{}; float x = 0; } a, b;
  for (Copy* c : {&a, &b}) c->r.dir = 1, c->r.wp = 1, c->r.best = 1e30f, c->r.dt = dt;
  auto walk = [&](Copy& c) {
    float vx, vy, tx, ty;
    const float x0 = c.x;
    if (c.r.mvx != 0.f) c.x += P::pull(c.r, speed, fabsf(p.x[c.r.wp] - c.x), 4.f) * (c.r.mvx > 0 ? 1 : -1);
    const int k = P::step(c.r, p, c.x, 0.f, false, speed, &vx, &vy, &tx, &ty, P::arrive_at(c.r, speed));
    c.r.on_path = true, c.r.mvx = vx;
    if (k == 1) c.x += vx * P::catch_up(c.r, speed) * dt;
    *longest = fmaxf(*longest, fabsf(c.x - x0));
  };
  *longest = 0;
  for (float t = 0; t < fabsf(late); t += dt) walk(late > 0 ? a : b);
  int n = 0;
  const int every = (int)(0.5f / dt + 0.5f);
  for (float t = 0; t < secs; t += dt) {
    if (++n % every == 0 && a.r.mvx * b.r.mvx > 0) b.r.owed = (a.x - b.x) * (a.r.mvx > 0 ? 1 : -1);
    walk(a), walk(b);
  }
  return fabsf(a.x - b.x);
}
static void catch_up_tests() {
  bool level = true, steps = true;
  for (float sp : {60.f, 200.f, 240.f, 400.f, 470.f, 480.f})
    for (float dt : {1.f / 30, 1.f / 60, 1.f / 120})
      for (float late : {0.6f, -0.6f, 1.5f, -1.5f}) {
        if (sp * dt > 8.01f) continue;  // (the step itself passes the arrival test at that frame rate, alone too)
        float longest;
        const float gap = catch_up_gap(sp, dt, late, 30.f, &longest);
        if (gap > sp * dt * 2 + 1.f) level = false, printf("  %.0f px/s, dt 1/%.0f, %.1f s late: %.1f px\n", sp, 1 / dt, late, gap);
        if (longest > 12.01f) steps = false;
      }
  check("catch-up: 0.6 and 1.5 s late or early, 60 to 480 px/s, 30 to 120 fps: level within 30 s", level);
  check("catch-up: never more than 12 px in a frame (the walls are tested to 16)", steps);
  P::Rec r{};
  r.dt = 1.f / 60, r.on_path = true, r.owed = 10.f;
  check("catch-up: a small gap is made up walking only", P::pull(r, 60.f, 500.f, 4.f) == 0.f);
  r.owed = 300.f;
  check("catch-up: a big one by steps too, none near the next point", P::pull(r, 60.f, 500.f, 4.f) == 4.f && r.owed == 296.f &&
                                                                          r.made_up == 4.f && P::pull(r, 60.f, 15.f, 4.f) == 0.f);
}

static void turn_tests() {
  P::Path p{};
  p.n = 3, p.mode = 1, p.speed = 60, p.x = {0, 200, 400}, p.y = {0, 0, 0};
  P::Rec r{};
  r.wp = 2, r.dir = 1, r.owed = 50.f, r.stuck = 1.f;
  check("turn: the owner's walks back: the record too, nothing left to make up",
        P::turn_to(r, p, false, 150.f, 90.f, -60.f, 0.f) == 2 && r.wp == 0 && r.dir == -1 && r.owed == 0.f && r.stuck == 0.f);
  check("turn: on that stretch already: left alone", P::turn_to(r, p, false, 100.f, 0.f, -60.f, 0.f) == 1 && r.wp == 0 && r.dir == -1);
  check("turn: too far from every stretch, or standing: no turn",
        P::turn_to(r, p, false, 440.f, 0.f, 60.f, 0.f) == 0 && P::turn_to(r, p, false, 100.f, 0.f, 0.f, 0.f) == 0 && r.wp == 0);
  P::Path q{};
  q.n = 4, q.mode = 0, q.speed = 60, q.x = {0, 200, 200, 0}, q.y = {0, 0, 200, 200};
  r.wp = 1, r.dir = 1;
  check("turn: a loop's last stretch, back to its first point", P::turn_to(r, q, true, 3.f, 100.f, 0.f, -60.f) == 2 && r.wp == 0 && r.dir == 1);
  check("turn: a loop is never walked backwards", P::turn_to(r, q, true, 100.f, 0.f, -60.f, 0.f) == 0 && r.wp == 0 && r.dir == 1);
}

static std::string g_dir;
static void write_kind(const char* text) {
  CreateDirectoryA(g_dir.c_str(), nullptr);
  CreateDirectoryA((g_dir + "\\kinds").c_str(), nullptr);
  FILE* f = nullptr;
  fopen_s(&f, (g_dir + "\\kinds\\enemy_paths.txt").c_str(), "wb");
  if (f) fwrite(text, 1, strlen(text), f), fclose(f);
}

int main() {
  core_tests();
  catch_up_tests();
  turn_tests();

  // ---- the boot (HOD_FEATURES, HOD_FEATURE_DATA)
  char tmp[MAX_PATH];
  GetTempPathA(sizeof tmp, tmp);
  g_dir = std::string(tmp) + "hod_test_paths_" + std::to_string(GetCurrentProcessId());
  SetEnvironmentVariableA("HOD_FEATURES", nullptr);
  SetEnvironmentVariableA("HOD_FEATURE_DATA", g_dir.c_str());
  write_kind(kLoaderText);
  int logs = g_logs;
  check("boot: the feature not named: off, nothing said", !PathsBoot() && !PathsOn() && g_logs == logs);
  PathsResetBootForTest();
  SetEnvironmentVariableA("HOD_FEATURES", "menu-icons,enemy-pathsx, boss-rules");
  check("boot: a name that only starts the same is not it", !PathsBoot());
  PathsResetBootForTest();
  DeleteFileA((g_dir + "\\kinds\\enemy_paths.txt").c_str());
  SetEnvironmentVariableA("HOD_FEATURES", "menu-icons, enemy-paths ,boss-rules");
  logs = g_logs;
  check("boot: named, no file: off, one line", !PathsBoot() && g_logs == logs + 1);
  PathsResetBootForTest();
  write_kind("kinds 1\n");
  check("boot: no rows: off", !PathsBoot());
  PathsResetBootForTest();
  write_kind(kLoaderText);
  check("boot: the loader's file: on", PathsBoot() && PathsOn());
  check("boot: once per process (a second call reads nothing again)", (DeleteFileA((g_dir + "\\kinds\\enemy_paths.txt").c_str()), PathsBoot()));
  RemoveDirectoryA((g_dir + "\\kinds").c_str()), RemoveDirectoryA(g_dir.c_str());

  // ---- the integrate (the proxy's harness)
  make_world();
  integrate(kSkel);
  check("nothing recorded: the object's own velocity, untouched", g_seen_vx == 0.f && rf(kSkel + 128) == 0.f);
  set_stage("stage05_00");
  spawn("ya_skl", 200, 200, 0x00010001);
  integrate(kSkel);
  check("a stage without rows records nothing", PathsRecCountForTest() == 0 && g_seen_vx == 0.f);
  set_stage("stage31_00");
  *(g_b + 0x82933588 + 4036) = 0;
  spawn("ya_skl", 200, 200, 0x00010001);
  check("the row's placement is recorded", PathsRecCountForTest() == 1);
  spawn("ya_skl", 202, 200, 0x00010002);
  check("another placement is not", PathsRecCountForTest() == 1);
  spawn("ya_skl", 200, 200, 0);
  check("handle 0 (nothing spawned): nothing recorded", PathsRecCountForTest() == 1);
  w32(kSkel + 0xF3A4, 1), wf(kSkel + 128, 7.f), wf(kSkel + 132, 3.f);
  integrate(kSkel);
  check("a start-up state before its first idle frame is not a wake", g_seen_vx == 7.f && !PathsRecForTest(0).woke);
  {
    const P::Rec before = PathsRecForTest(0);
    PathMove m;
    w8(kSkel + 279, 0);
    const float x0 = rf(kSkel + 88);
    bool still = true;
    for (int i = 0; i < 400; i++)  // (the game's integrate does not move it then: put back)
      integrate(kSkel), still = still && g_seen_vx == rf(kSkel + 128), wf(kSkel + 88, x0);
    const P::Rec& r = PathsRecForTest(0);
    check("not active yet: no path motion, and its record stands still (no other point after the stuck time)",
          still && !PathMotion(kSkel, 0x00010001, &m) && r.wp == before.wp && r.dir == before.dir && r.stuck == 0.f && r.wait == before.wait);
    w8(kSkel + 279, 1);
  }
  w32(kSkel + 0xF3A4, 0), wf(kSkel + 128, 7.f);
  integrate(kSkel);
  check("idle: the position step gets the path's velocity", fabsf(fabsf(g_seen_vx) - 60.f) < 0.01f);
  check("the object's own +128 is never written", rf(kSkel + 128) == 7.f);
  check("a walker's vy is its own (+132)", g_seen_vy == 3.f && rf(kSkel + 132) == 3.f);
  check("it walks toward its nearest point (x 80: left)", g_seen_vx < 0.f);
  check("it was turned (it faced right) and its walk animation played", g_calls_face == 1 && g_calls_anim == 1);
  check("the face helper got the point (x 80, its own y 200: a walker)", g_face_x == 80.f && g_face_y == 200.f);
  check("the class's calls ran in a frame below r1; the caller's r3 r7 f1 r1 lr r31 back after them",
        g_call_frame_ok && g_regs_ok);
  {
    PathMove m;
    check("online: its real velocity and the path's speed", PathMotion(kSkel, 0x00010001, &m) && fabsf(m.vx + 60.f) < 0.01f &&
                                                                m.vy == 0.f && !m.flyer && m.speed == 60.f && m.made_up == 0.f);
    check("online: not for another handle or object", !PathMotion(kSkel, 0x00020001, &m) && !PathMotion(kOther, 0x00010001, &m));
    PathCatchUp(kSkel, 0x00010001, 0.4f);
    integrate(kSkel);
    const float fast = g_seen_vx;
    integrate(kSkel);
    const float rest = g_seen_vx;
    integrate(kSkel);
    check("online: behind: a quarter faster until it is made up, then as before",
          fabsf(fast + 75.f) < 0.01f && fabsf(rest + 69.f) < 0.05f && fabsf(g_seen_vx + 60.f) < 0.01f);
    PathCatchUp(kSkel, 0x00010001, -5.f);
    integrate(kSkel);
    check("online: ahead: a quarter slower", fabsf(g_seen_vx + 45.f) < 0.01f);
    check("online: what was made up is counted, the path's velocity stays its own",
          PathMotion(kSkel, 0x00010001, &m) && fabsf(m.made_up - 0.15f) < 0.001f && fabsf(m.owed + 4.75f) < 0.001f && fabsf(m.vx + 60.f) < 0.01f);
    PathCatchUp(kSkel, 0x00010001, 0.f);
    check("online: a turn: not for another handle; on the owner's stretch already: left alone",
          PathTurn(kSkel, 0x00020001, rf(kSkel + 88), 200.f, -60.f, 0.f) == 0 && PathTurn(kSkel, 0x00010001, rf(kSkel + 88), 200.f, -60.f, 0.f) == 2 &&
              PathTurn(kSkel, 0x00010001, rf(kSkel + 88), 200.f, -60.f, 0.f) == 1);
  }
  integrate(kOther);
  check("an object never recorded is never touched", g_seen_vx == 0.f && rf(kOther + 128) == 0.f);
  w32(kSkel + 0xF3A4, 1);
  integrate(kSkel);
  check("woken: the class's own velocity", g_seen_vx == 7.f);
  {
    PathMove m;
    check("online: awake: no path motion", !PathMotion(kSkel, 0x00010001, &m));
  }
  w32(kSkel + 0xF3A4, 0);
  integrate(kSkel);
  check("idle again with resume: back on the path", fabsf(fabsf(g_seen_vx) - 60.f) < 0.01f);
  for (int i = 0; i < 200; i++) {
    integrate(kSkel);
    if (g_seen_vx == 0.f) break;
  }
  check("at a point it stands for its pause", g_seen_vx == 0.f);
  check("standing: its stand animation (2) went back", g_calls_anim == 2 &&
                                                          _byteswap_ushort(*(uint16_t*)(g_b + kSprite + 8)) == 2);
  for (int i = 0; i < 40; i++) integrate(kSkel);
  check("then sets out for the next point (right)", g_seen_vx > 0.f);
  *(g_b + kSkel + 466) = 1;
  integrate(kSkel);
  check("dying: left alone", g_seen_vx == 7.f);
  *(g_b + kSkel + 466) = 0;
  w32(kTable + 16, 0x00020001);
  integrate(kSkel);
  check("a freed handle: the object is left alone", g_seen_vx == 7.f);
  w32(kTable + 16, 0x00010001);
  set_stage("stage05_00");
  spawn("ya_skl", 200, 200, 0x00010002);
  check("a spawn in another stage drops the records", PathsRecCountForTest() == 0);
  integrate(kSkel);
  check("and the old object is no longer steered", g_seen_vx == 7.f);
  set_stage("stage31_00");
  *(g_b + 0x82933588 + 4036) = 1;
  spawn("ya_skl", 200, 200, 0x00010001);
  check("on Hard the :h row records it", PathsRecCountForTest() == 1 && PathsRecForTest(0).path == 1);
  PathsStageEnter(g_b);
  check("the stage enter drops the records", PathsRecCountForTest() == 0);
  *(g_b + 0x82933588 + 4036) = 0;

  // ---- many enemies on paths at once, most of them freed and others made in their place
  {
    constexpr uint32_t kMany = 600, kBig = 0x52000000, kObjs = 0x53000000, kStep = 0x10000;
    commit(kBig, (kMany + 16) * 16);
    w32(kEM + 0xAC, kBig), w32(kEM + 0xB0, kBig + (kMany + 16) * 16);
    std::string text = "kinds 1\n";
    for (uint32_t i = 0; i < kMany; i++) {   // (each its own path: 1000 right of its own spawn)
      const std::string n = std::to_string(i + 1), x = std::to_string(2 * i + 1000);
      text += "pts stage31_00 " + n + " 1 60 0 1 " + x + " 200 " + std::to_string(2 * i + 2000) + " 200\n";
      text += "path stage31_00 " + std::to_string(2 * i) + " 200 ya_skl " + n + "\n";
    }
    PathsLoadForTest(text);
    auto handle = [](uint32_t slot, uint32_t gen) { return gen << 16 | (slot + 1); };
    auto make = [&](uint32_t slot, uint32_t gen, uint32_t row) {
      const uint32_t o = kObjs + slot * kStep;
      commit(o, 0x1000), commit(o + 0xF000, 0x1000);
      w8(o + 279, 1);
      w32(o, 0x821E54F8), wf(o + 88, 2.f * row), wf(o + 92, 200.f), wf(o + 120, 1.f);
      w32(kBig + 16 * (slot + 1), handle(slot, gen)), w32(kBig + 16 * (slot + 1) + 4, o);
      spawn("ya_skl", static_cast<int>(2 * row), 200, handle(slot, gen));
    };
    // how many slots' records don't name their own object, handle and path (row_of: -1, a freed slot)
    auto wrong = [&](const std::vector<int>& row_of, uint32_t gen_odd) {
      int bad = 0;
      for (uint32_t s = 0; s < kMany; s++) {
        if (row_of[s] < 0) continue;
        int found = 0;
        for (int i = 0; i < PathsRecCountForTest(); i++) {
          const P::Rec& r = PathsRecForTest(i);
          found += r.obj == kObjs + s * kStep && r.handle == handle(s, s % 2 ? gen_odd : 1) && r.path == row_of[s];
        }
        bad += found != 1;
        g_seen_vx = 0.f;
        integrate(kObjs + s * kStep);
        bad += g_seen_vx != 60.f;   // (steered to the right, to its own path's first point)
      }
      return bad;
    };
    drop();
    std::vector<int> row_of(kMany);
    for (uint32_t s = 0; s < kMany; s++) make(s, 1, s), row_of[s] = static_cast<int>(s);
    check("600 enemies on paths at once: each its own record and path", PathsRecCountForTest() == kMany && !wrong(row_of, 1));
    for (uint32_t s = 1; s < kMany; s += 2) w32(kBig + 16 * (s + 1), 0);   // (every second one freed)
    for (uint32_t s = 1; s < kMany; s += 2) row_of[s] = -1;
    check("half of them freed: the others keep theirs", !wrong(row_of, 1));
    for (uint32_t s = 1; s < kMany; s += 2) make(s, 2, kMany - s), row_of[s] = static_cast<int>(kMany - s);
    check("new enemies at the freed addresses: their own paths, and no second record", PathsRecCountForTest() == kMany &&
                                                                                           !wrong(row_of, 2));
    bool bounded = true;
    for (uint32_t g = 3; g < 12; g++)   // (one enemy at a time made and freed at ever new addresses: the list stays)
      for (uint32_t s = 1; s < kMany; s += 2) {
        w32(kBig + 16 * (s + 1), 0);
        const uint32_t o = kObjs + (kMany + (g - 3) * kMany + s) * 0x1000 + 0x3000000;
        commit(o, 0x1000), commit(o + 0xF000, 0x1000);
        w32(o, 0x821E54F8), w32(kBig + 16 * (s + 1), handle(s, g)), w32(kBig + 16 * (s + 1) + 4, o);
        spawn("ya_skl", static_cast<int>(2 * s), 200, handle(s, g));
        row_of[s] = -1;
        bounded = bounded && PathsRecCountForTest() <= static_cast<int>(2 * kMany + 1);
      }
    check("2700 more made and freed: at most twice the live ones are kept", bounded && !wrong(row_of, 1));
    PathsStageEnter(g_b);
    w32(kEM + 0xAC, kTable), w32(kEM + 0xB0, kTable + 16 * 16);
  }

  // ---- the first point: the nearest to the spawn's own point (at the spawn's end the object's position is still 0)
  PathsLoadForTest("kinds 1\npts stage31_00 1 0 60 0 1 80 200 140 200 200 200\npath stage31_00 400 200 ya_skl 1\n");
  drop();
  wf(kSkel + 80, 200.f), wf(kSkel + 84, 200.f), wf(kSkel + 88, 0.f), wf(kSkel + 92, 0.f);
  spawn("ya_skl", 400, 200, 0x00010001);
  check("an unplaced object sets out for the point nearest its spawn, not nearest (0, 0)",
        PathsRecCountForTest() == 1 && PathsRecForTest(0).wp == 2);
  wf(kSkel + 88, 100.f), wf(kSkel + 92, 200.f);

  // ---- base-game walkers: one that turns by itself on its way, and a fall
  {
    static PPCContext ctx;
    const auto faces = [&] {
      ctx.r3.u64 = kSkel, ctx.r1.u64 = kStackTop - 0x100, ctx.lr = 0x82241984;
      w32(kStackTop - 0x100, 0);
      PathFaces(ctx, g_b, kSkel);
      return ctx.r3.u32 == kSkel && ctx.lr == 0x82241984;
    };
    const uint32_t vt = rd32(kSkel), flip = rd32(kSprite + 0x30);
    const float f120 = rf(kSkel + 120), v128 = rf(kSkel + 128);
    g_face_turns = true;
    w32(kSkel, 0x821E3B00), w32(kSkel + 0xF3A4, 1);
    PathsLoadForTest("kinds 1\npts stage31_00 1 0 60 0 1 100 200 400 200\npath stage31_00 400 200 axe_am 1\n");
    drop(), spawn("axe_am", 400, 200, 0x00010001), wf(kSkel + 88, 100.f);
    integrate(kSkel), integrate(kSkel);
    check("the Axe Knight walks his path to the right", g_seen_vx == 60.f && rf(kSkel + 120) == 1.f);
    wf(kSkel + 0xF3C0, -1.f), wf(kSkel + 128, -30.f), wf(kSkel + 120, -1.f), w32(kSprite + 0x30, 0);   // (his timer turns him)
    const bool regs = faces();
    check("... turned round by his own think: turned back in the same frame, his own walk too, the registers as they were",
          regs && rf(kSkel + 120) == 1.f && rd32(kSprite + 0x30) == 2 && rf(kSkel + 0xF3C0) == 1.f && rf(kSkel + 128) == 30.f);
    int calls = g_calls_face;
    faces();
    check("... nothing called while he looks the right way", g_calls_face == calls);
    w32(kSprite + 0x30, 0), faces();
    check("... his picture alone counts too", rd32(kSprite + 0x30) == 2);
    w32(kSkel + 0xF3A4, 2), wf(kSkel + 120, -1.f), wf(kSkel + 0xF3C0, -1.f), faces();
    check("... not once he has noticed someone", rf(kSkel + 120) == -1.f && rf(kSkel + 0xF3C0) == -1.f);
    // the Skeleton: his fall (4) is no wake, with Resume off either
    w32(kSkel, vt), w32(kSkel + 0xF3A4, 0), wf(kSkel + 128, 7.f), wf(kSkel + 120, 1.f);
    PathsLoadForTest("kinds 1\npts stage31_00 1 0 60 0 0 100 200 400 200\npath stage31_00 400 200 ya_skl 1\n");
    drop(), spawn("ya_skl", 400, 200, 0x00010001), wf(kSkel + 88, 100.f);
    integrate(kSkel), integrate(kSkel);
    const int anims = g_calls_anim;
    w32(kSkel + 0xF3A4, 4), integrate(kSkel), integrate(kSkel);
    check("the Skeleton falls on his way: the path's velocity goes on, no picture of ours", g_seen_vx == 60.f && g_calls_anim == anims);
    w32(kSkel + 0xF3A4, 0), *(uint16_t*)(g_b + kSprite + 8) = _byteswap_ushort(2), integrate(kSkel);   // (landed: he shows his stand)
    check("... landed: on along the path without Resume, his walk begun again", g_seen_vx == 60.f && g_calls_anim == anims + 1);
    w32(kSkel + 0xF3A4, 2), integrate(kSkel);
    check("... awake: his own way", g_seen_vx == 7.f);
    w32(kSkel + 0xF3A4, 4), integrate(kSkel), w32(kSkel + 0xF3A4, 0), integrate(kSkel);
    check("... and a fall in his fight doesn't bring him back", g_seen_vx == 7.f);
    g_face_turns = false, w32(kSprite + 0x30, flip), wf(kSkel + 120, f120), wf(kSkel + 128, v128), w32(kSkel, vt), w32(kSkel + 0xF3A4, 0), wf(kSkel + 88, 100.f);
  }

  // ---- ".*" rows, bosses, an AI's first move
  PathsLoadForTest("kinds 1\npts stage31_00 1 1 60 0 1 80 200 200 200\npath stage31_00 400 200 ya_skl.* 1\n"
                   "path stage31_00 404 200 axe_am.* 1\n");
  drop();
  spawn("ya_skl.190", 400, 200, 0x00010001);
  check("a copy's installed name is recorded through its .* row", PathsRecCountForTest() == 1);
  spawn("ya_skl.191", 404, 200, 0x00010002);
  check("a .* row of another class does not take a Skeleton copy", PathsRecCountForTest() == 1);
  w32(kSkel + 0xF3A4, 0), wf(kSkel + 128, 7.f), wf(kSkel + 88, 100.f);
  integrate(kSkel);
  check("the copy walks its path", fabsf(fabsf(g_seen_vx) - 60.f) < 0.01f);
  PathAiMoved(kSkel);
  integrate(kSkel);
  check("after its AI's first move the path lets go for good", g_seen_vx == 7.f);
  {
    auto spr_anim = [](int n) { *(uint16_t*)(g_b + kSprite + 8) = _byteswap_ushort((uint16_t)n); };
    spr_anim(2);
    check("move path, moving with its stand showing: its walk (0)", PathAnim(g_b, kSkel, 1) == 0);
    spr_anim(0);
    check("waiting with its walk showing: its stand (2)", PathAnim(g_b, kSkel, 0) == 2 && PathAnim(g_b, kSkel, 1) == -1);
    spr_anim(2);
  }
  drop();
  *(g_b + kSkel + 0xEC) = 1;
  spawn("ya_skl.190", 400, 200, 0x00010001);
  check("a placement made a boss (boss byte +0xEC) is left alone", PathsRecCountForTest() == 0);
  *(g_b + kSkel + 0xEC) = 0;

  // ---- a DLC flyer
  {
    constexpr uint32_t kDll = 0x52000000, kParts = 0x52010000;
    commit(kDll, 0x6000), commit(kParts, 0x1000);
    w32(kOther, P::kStandIn), w32(kOther + P::kDllObj, kDll);
    w32(kDll + 696, kParts), w32(kDll + 700, kParts + 2 * 132);
    w32(kParts + 48, 0), w32(kParts + 132 + 48, 0);
    wf(kDll + 17612, -1.f);
    wf(kOther + 88, 300.f), wf(kOther + 92, 100.f), wf(kOther + 128, 5.f), wf(kOther + 132, 6.f);
    PathsLoadForTest("kinds 1\npts stage31_00 1 0 60 0 1 300 100 400 100 400 200\npath stage31_00 600 100 DLL_FCbat 1\n"
                     "path stage31_00 602 100 DLL_FCbigbat 1\n");
    drop();
    spawn("DLL_FCcrow", 600, 100, 0x00010002);
    check("a DLC enemy whose name has no row is not recorded", PathsRecCountForTest() == 0);
    spawn("DLL_FCbat", 600, 100, 0x00010002);
    check("a DLC bat at its row is recorded", PathsRecCountForTest() == 1);
    w32(kDll + 17600, 0);
    integrate(kOther);
    integrate(kOther);
    check("it flies to point 2 (right): the path's vx and vy (0)", fabsf(g_seen_vx - 60.f) < 0.01f &&
                                                                     fabsf(g_seen_vy) < 0.01f);
    check("its own +128 / +132 never written", rf(kOther + 128) == 5.f && rf(kOther + 132) == 6.f);
    PathAfterThink(g_b, kOther);
    check("turned by its parts' flip and side float", rd32(kParts + 48) == 2 && rd32(kParts + 132 + 48) == 2 &&
                                                          rf(kDll + 17612) == 1.f);
    check("part 0 plays its flight animation (1)", rd32(kParts) == 1);
    w32(kDll + 17600, 2);
    integrate(kOther);
    check("woken: its own velocity", g_seen_vx == 5.f && g_seen_vy == 6.f);
    drop();
    *(g_b + kDll + 17660) = 1;
    spawn("DLL_FCbigbat", 602, 100, 0x00010002);
    check("a Phantom Bat in its Giant form is left alone", PathsRecCountForTest() == 0);
  }

  // ---- DLC walkers (docs/research/ENEMY_PATROL_PATHS.md §10)
  {
    constexpr uint32_t kDll = 0x52000000, kParts = 0x52010000;
    const auto place = [&](const char* row, const char* name, float side, uint32_t side_at, int once = 0) {
      memset(g_b + kDll, 0, 0x6000), memset(g_b + kParts, 0, 0x1000);
      w32(kOther, P::kStandIn), w32(kOther + P::kDllObj, kDll);
      w32(kDll, kDll + 0x5F00);   // (its table)
      w32(kDll + 696, kParts), w32(kDll + 700, kParts + 132);
      w32(kParts + 48, side > 0 ? 2 : 0), wf(kDll + side_at, side);
      wf(kOther + 88, 300.f), wf(kOther + 92, 100.f), wf(kOther + 128, 0.f), wf(kOther + 132, 6.f), w8(kOther + 466, 0), w8(kOther + 285, 0);
      const std::string pts = once ? "pts stage31_00 1 2 60 0 1 300 100 400 100\n" : "pts stage31_00 1 0 60 0 1 300 100 400 100\n";
      PathsLoadForTest("kinds 1\n" + pts + "path stage31_00 600 100 " + row + " 1\n");
      drop(), spawn(name, 600, 100, 0x00010002);
    };
    uint32_t own = 0;
    // the Panther: runs along its path while it only waits, its probe turned with it, and the wall test sees the path's way
    place("DLL_FCpanther", "DLL_FCpanther", -1.f, 17612);
    check("the Panther at its row is recorded", PathsRecCountForTest() == 1);
    integrate(kOther), integrate(kOther);
    check("it runs right: the path's vx, its own vy", fabsf(g_seen_vx - 60.f) < 0.01f && g_seen_vy == 6.f);
    PathAfterThink(g_b, kOther);
    check("its run picture, its side, its floor probe", rd32(kParts) == 2 && rf(kDll + 17612) == 1.f && rf(kDll + 568) == 18.f &&
                                                            rf(kDll + 572) == 6.f && *(g_b + kDll + 616) == 1);
    w32(kParts, 0), PathAfterThink(g_b, kOther);   // (its think begins its idle state: the crouch)
    check("its own crouch while it runs a path: the run again", rd32(kParts) == 2);
    w32(kParts, 5), PathAfterThink(g_b, kOther);
    check("... no other picture of its own", rd32(kParts) == 5);
    w32(kParts, 2);
    check("the collision sees the path's vx", PathCollides(g_b, kOther, &own) && fabsf(rf(kOther + 128) - 60.f) < 0.01f);
    PathCollided(g_b, kOther, own);
    check("... and its own is back after it", rf(kOther + 128) == 0.f);
    w32(kDll + 17600, 1), wf(kOther + 128, 150.f);
    integrate(kOther);
    check("it noticed someone: its own run, and the collision is its own", g_seen_vx == 150.f && !PathCollides(g_b, kOther, &own));
    place("DLL_FCpanther", "DLL_FCpanther", 1.f, 17612, 1);
    integrate(kOther), integrate(kOther);
    check("a path walked once: it runs", rd32(kParts) == 2);
    for (int i = 0; i < 130; i++) integrate(kOther);   // (something is in its way for two seconds: the path is over)
    check("... stopped by a wall before its end: it crouches, not running on the spot", rd32(kParts) == 0 && g_seen_vx == 0.f);
    // the Black Knight walks and turns by itself while idle
    place("DLL_FClance", "DLL_FClance", -1.f, 17608);
    wf(kOther + 128, -30.f);
    integrate(kOther), integrate(kOther);
    check("the Black Knight turned right: its own walk points there too, his side only after his think", rf(kDll + 17608) == -1.f && rf(kOther + 128) == 30.f);
    PathAfterThink(g_b, kOther);
    check("... then that too", rf(kDll + 17608) == 1.f && rd32(kParts + 48) == 2);
    wf(kDll + 17608, -1.f), w32(kParts + 48, 0), wf(kDll + 172, -30.f), wf(kDll + 568, -4.f);   // (its own turn, at a ledge)
    PathAfterThink(g_b, kOther);
    check("its own turn on a path is taken back before it is drawn", rf(kDll + 17608) == 1.f && rd32(kParts + 48) == 2 &&
                                                                        rf(kDll + 172) == 30.f && rf(kDll + 568) == 4.f);
    wf(kDll + 17608, -1.f), wf(kDll + 172, -60.f), w32(kDll + 17600, 1);
    PathAfterThink(g_b, kOther);
    check("not once it has noticed someone", rf(kDll + 17608) == -1.f && rf(kDll + 172) == -60.f);
    // a path walked once: it stands at its end, though its class walks while idle
    place("DLL_FuSimon", "DLL_FuSimon", 1.f, 17608, 1);
    integrate(kOther), wf(kOther + 88, 400.f), integrate(kOther), wf(kOther + 128, 40.f), integrate(kOther);
    check("Hellmont stands at the end of a path walked once", g_seen_vx == 0.f && g_seen_vy == 6.f);
    check("... for the collision too", PathCollides(g_b, kOther, &own) && rf(kOther + 128) == 0.f);
    PathCollided(g_b, kOther, own);
    // Gaibon rests in an idle state between two attacks: aware for good, no path then
    place("DLL_PSgaibon", "DLL_PSgaibon", 1.f, 17616);
    integrate(kOther), integrate(kOther);
    check("Gaibon flies his path", fabsf(g_seen_vx - 60.f) < 0.01f);
    w32(kDll + 17600, 1), w8(kDll + 17659, 1), wf(kOther + 128, 3.f);
    integrate(kOther);
    check("... not once he has seen someone, also with Resume", g_seen_vx == 3.f);
    // Enemy Maker copies of DLC enemies: by what they are made from
    g_copy_of = kDll, g_copy_base = "DLL_PSanfauglir", g_copy_mode = 0;
    place("DLL_PSanfauglir.*", "DLL_Ab12C", 1.f, 17608);
    check("a copy of the Warg, whose row has 17 characters", PathsRecCountForTest() == 1);
    g_copy_base = "DLL_FCbonep";
    place("DLL_FCbonep.*", "DLL_Ab12C", 1.f, 17608);
    check("a copy of an enemy without a row: not recorded", PathsRecCountForTest() == 0);
    g_copy_base = "DLL_FCskl";
    place("DLL_FCskl.*", "DLL_Ab12C", 1.f, 17612);
    check("a copy of the DLC Skeleton is", PathsRecCountForTest() == 1);
    place("DLL_FCaxe.*", "DLL_Ab12C", 1.f, 17612);
    check("... not by another enemy's row", PathsRecCountForTest() == 0);
    place("DLL_FCskl", "DLL_FCskl", 1.f, 17612);
    check("... nor by the enemy's own", PathsRecCountForTest() == 0);
    g_copy_mode = 1;
    place("DLL_FCskl.*", "DLL_Ab12C", 1.f, 17612);
    integrate(kOther), integrate(kOther), PathAfterThink(g_b, kOther), integrate(kOther);
    check("a copy with a script beside its base's AI follows too, while the script lets it", PathsRecCountForTest() == 1 && g_seen_vx == 60.f);
    g_copy_moves = true, PathAfterThink(g_b, kOther), g_copy_moves = false, wf(kOther + 128, 7.f);
    integrate(kOther), PathAfterThink(g_b, kOther), integrate(kOther);
    check("... and not once the script has moved it", g_seen_vx == 7.f && !PathCollides(g_b, kOther, &own));
    g_copy_mode = 2;
    place("DLL_FCskl.*", "DLL_Ab12C", 1.f, 17612);
    integrate(kOther), integrate(kOther), PathAfterThink(g_b, kOther);
    {
      double vx = 9, vy = 9;
      const float own_vx = g_seen_vx;
      DllPathStep(g_b, kDll, 0, false, &vx, &vy);   // (at point 1: on to 2)
      const int k = DllPathStep(g_b, kDll, 0, false, &vx, &vy);
      check("a copy its script runs alone is left to it until it asks: `move path`", PathsRecCountForTest() == 1 && own_vx == 0.f && DllPathHas(g_b, kDll) == 1);
      check("... then the step along the path, at the path's speed", k == 1 && vx == 60. && vy == 0.);
      check("... or its own", DllPathStep(g_b, kDll, 30, false, &vx, &vy) == 1 && vx == 30.);
      check("... not for another enemy's module", DllPathStep(g_b, kDll + 0x100, 0, false, &vx, &vy) == -1 && vx == 0. && !DllPathHas(g_b, kDll + 0x100));
      g_copy_base = "DLL_FCpanther";
      place("DLL_FCpanther.*", "DLL_Ab12C", 1.f, 17612), w32(kParts, 0);
      check("... with its class's run while it moves", DllPathAnim(g_b, kDll, 1) == 2);
      w32(kParts, 2);
      check("... and its stand while it waits, no picture else", DllPathAnim(g_b, kDll, 1) == -1 && DllPathAnim(g_b, kDll, 0) == 0);
    }
    g_copy_base = nullptr;
    // ---- step 2
    // (as the game: the exe's gravity byte and its sprite's flip into the module, its think, ours, and back)
    uint32_t sprite_flip = 2;
    const auto think = [&](uint32_t state, int own_pic = -1) {
      w8(kDll + 553, *(g_b + kOther + 285)), w32(kDll + 17600, state), w8(kParts + 28, 0), w32(kParts + 48, sprite_flip);
      if (own_pic >= 0) w32(kParts, own_pic), w8(kParts + 28, 1);
      PathAfterThink(g_b, kOther);
      w8(kOther + 285, *(g_b + kDll + 553)), sprite_flip = rd32(kParts + 48);
    };
    // every DLC enemy a path turns: its sprite looks the way it goes, both ways
    for (const P::Class& c : P::kClasses) {
      if (!c.dll || !c.part_turn || c.hop_state) continue;
      uint32_t idle = 0;
      while (!(c.idle >> idle & 1)) idle++;
      place(c.name, c.name, -1.f, c.side_off), sprite_flip = c.flip_l, w32(kDll + 17600, idle), w8(kDll + c.alt_off * !!c.alt_off + (c.alt_off ? 0 : 0x5E00), 1);
      for (int i = 0; i < 3; i++) integrate(kOther), think(idle);
      const bool right = g_seen_vx == 60.f && sprite_flip == c.flip_r;
      wf(kOther + 88, 399.f);
      for (int i = 0; i < 4; i++) integrate(kOther), think(idle);
      const bool left = g_seen_vx == -60.f && sprite_flip == c.flip_l;
      check((std::string(c.name) + ": its picture looks the way it goes, there and back").c_str(), right && left);
    }
    w8(kOther + 285, 0);
    place("DLL_FCaltair", "DLL_FCaltair", 1.f, 17616), w32(kDll + 17600, 1), w8(kDll + 543, 3), w8(kDll + 545, 9);
    integrate(kOther), integrate(kOther), wf(kDll + 17616, -1.f), wf(kDll + 172, -130.f), think(1);
    check("the Eagle: its own turn taken back, its home the room it is in", rf(kDll + 17616) == 1.f && rf(kDll + 172) == 130.f && *(g_b + kDll + 543) == 9 &&
                                                                               g_seen_vx == 60.f && g_seen_vy == 0.f);
    place("DLL_FCzombi", "DLL_FCzombi", 1.f, 17608), w32(kDll + 17600, 1), wf(kOther + 128, 0.f);
    integrate(kOther);
    check("the Zombie rising: not led yet", g_seen_vx == 0.f);
    w32(kDll + 17600, 2), integrate(kOther), integrate(kOther);
    check("... risen: its path", g_seen_vx == 60.f);
    w32(kDll + 17600, 3), integrate(kOther);
    check("... a fall is no wake", g_seen_vx == 60.f);
    place("DLL_PSkillerf", "DLL_PSkillerf", 1.f, 17608), w32(kDll + 17600, 2);
    integrate(kOther), integrate(kOther), w32(kParts, 2), think(2);
    check("the Killer Fish swims on, its turning picture taken back", rd32(kParts) == 1);
    place("DLL_FuHannya", "DLL_FuHannya", 1.f, 17612), w32(kDll + 17600, 1), w8(kDll + 17635, 2), wf(kOther + 128, 9.f);
    integrate(kOther), integrate(kOther);
    check("Pejora's Mask with Travel changes its height by itself: not led", g_seen_vx == 9.f);
    place("DLL_FuHannya", "DLL_FuHannya", 1.f, 17612), w32(kDll + 17600, 1), wf(kDll + 17624, 7.f);
    integrate(kOther), integrate(kOther), think(1);
    check("... with Travel 0 it is, and its two heights are where the path has it", g_seen_vx == 60.f && rf(kDll + 17624) == 100.f && rf(kDll + 17628) == 100.f);
    place("DLL_PSanfauglir", "DLL_PSanfauglir", -1.f, 17608), w32(kDll + 17600, 1), wf(kDll + 17632, 1000.f), w32(kParts, 1);
    integrate(kOther), integrate(kOther), w32(kParts, 1), think(1);
    check("the Warg walks (0) though its think stands (1), its start goes with it, with the game's gravity",
          rd32(kParts) == 0 && rf(kDll + 17632) == rf(kOther + 88) && *(g_b + kDll + 553) == 1 && rd32(kParts + 104) == 0xFFFF0000 && rf(kDll + 17608) == 1.f);
    think(1), think(1, 1);
    check("... its think's own stand picture taken back without starting the walk anew", rd32(kParts) == 0 && *(g_b + kParts + 28) == 0);
    w8(kDll + 17642, 1), w8(kDll + 67, 1), wf(kOther + 128, 4.f), think(1), integrate(kOther), think(1);
    check("... aware in the air: its own way, the gravity until it lands", g_seen_vx == 4.f && *(g_b + kOther + 285) == 1);
    w8(kDll + 67, 0), think(1), integrate(kOther), think(1);
    check("... and without it from then on", *(g_b + kOther + 285) == 0);
    place("DLL_PSberrigan", "DLL_PSberrigan", 1.f, 17608), w32(kDll + 17600, 1), w8(kDll + 17624, 1);
    integrate(kOther), integrate(kOther), think(1);
    check("Slogra walks with his spear (0)", rd32(kParts) == 0);
    w8(kDll + 17624, 0), think(1);
    check("... and without (9)", rd32(kParts) == 9);
    place("DLL_FCmummy", "DLL_FCmummy", 1.f, 17612), w32(kDll + 17600, 1);
    integrate(kOther), integrate(kOther), think(1);
    check("the Mummy walks (1) with the game's gravity", rd32(kParts) == 1 && *(g_b + kDll + 553) == 1 && PathCollides(g_b, kOther, &own));
    PathCollided(g_b, kOther, own);
    think(2), integrate(kOther), think(2), integrate(kOther), think(2);
    check("... awake: without, for good", *(g_b + kOther + 285) == 0);
    for (const bool falls : {false, true}) {
      g_copy_of = kDll, g_copy_base = "DLL_FCmummy", g_copy_mode = 1, g_copy_falls = falls, w8(kOther + 285, 0), w8(kDll + 67, 0);
      place("DLL_FCmummy.*", "DLL_Ab12C", 1.f, 17612), w32(kDll + 17600, 1);
      integrate(kOther), integrate(kOther), think(1);
      const bool led = *(g_b + kOther + 285) == 1;
      g_copy_moves = true, think(1), g_copy_moves = false;
      check(falls ? "... a copy whose script turned the gravity on keeps it" : "... a copy its script moves: without", led && *(g_b + kOther + 285) == falls);
    }
    g_copy_base = nullptr, g_copy_falls = false;
    // ---- step 3: the two that hop (a frame: the position step, the think, ours). hop_frames: until the next hop begins
    for (const bool flower : {false, true}) {
      const char* name = flower ? "DLL_FuHisyouka" : "DLL_FCnomi";
      const auto begins = [&](int most) {
        for (int i = 1; i <= most; i++)
          if (integrate(kOther), think(rd32(kDll + 17600)), rd32(kDll + 17600) == 2) return i;
        return 0;
      };
      const auto lands = [&](float dx, bool hit = false, uint8_t want = 0) {  // (its hop: in the air, hit there or not, and down)
        integrate(kOther), think(2);
        if (hit) w8(kDll + 17619, 1);
        integrate(kOther), w8(kDll + 17619, 0), think(2);
        wf(kOther + 88, rf(kOther + 88) + dx), integrate(kOther), w8(kDll + 17662, 1), think(1);
        return rd32(kDll + 17600) == want;
      };
      place(name, name, -1.f, 17612), w8(kOther + 285, 1);
      int n = begins(30);
      check(flower ? "the Flying Flower hops toward its point after its own rest" : "the Hunchback hops toward its point after its own rest", n >= 6 && n <= 8);
      check("... turned to it", rf(kDll + 17612) == 1.f && rd32(kParts + 48) == 0);
      if (flower)
        check("... begun as its own code does: its picture, its own pull, its speed for the first of two hops over 100 px", fabsf(rf(kDll + 172) - 80.f * 50.f / 58.f) < 0.01f && rf(kDll + 176) == -110.f && rd32(kParts) == 0 &&
                                                                                         *(g_b + kDll + 553) == 0 && *(g_b + kDll + 17616) == 1);
      else
        check("... its own code begins it, without a turn of its own", *(g_b + kDll + 17660) == 1 && *(g_b + kDll + 17616) == 0 && *(g_b + kDll + 553) == 1);
      PathMove m;
      const float px = 50.f;   // (100 px to its point: two of the Flower's 58 px, two of the Hunchback's 47)
      if (!flower) {
        w8(kDll + 17616, 1), wf(kDll + 172, 140.f), integrate(kOther), think(2);
        check("... the speed its own entry sets fitted to the way", fabsf(rf(kDll + 172) - 140.f * px / 47.f) < 0.01f);
        think(2);
        check("... once", fabsf(rf(kDll + 172) - 140.f * px / 47.f) < 0.01f);
      }
      const bool down = lands(px);
      check("... landed: it sits again, no leap at the player", down && *(g_b + kDll + 17616) == 0 && (flower || (!*(g_b + kDll + 17662) && !*(g_b + kDll + 17660))));
      integrate(kOther);
      check("... online: on its path by hops", PathMotion(kOther, 0x00010002, &m) && m.hops && m.vx == 0.f);
      think(0);
      n = begins(60);
      check("... and hops on as fast as the path says (its hop's way at 60 px/s)", n >= px - 6 && n <= px);
      lands(px);
      begins(60);
      check("... on its point after so many hops: back", rf(kDll + 17612) == -1.f && rd32(kParts + 48) == 2);
      check("... hit in the air: awake once it lands", lands(-px, true, 1));
      integrate(kOther), think(1);
      check("... and left to its own AI", rd32(kDll + 17600) == 1 && !PathMotion(kOther, 0x00010002, &m));
    }
    place("DLL_FCmedusa", "DLL_FCmedusa", 1.f, 17612), w32(kParts, 5);
    integrate(kOther), integrate(kOther), think(0);
    check("Queen Medusa: led, no picture and no turn, her starting point where she is", g_seen_vx == 60.f && rd32(kParts) == 5 && rd32(kParts + 48) == 2 &&
                                                                                             rf(kDll + 17628) == rf(kOther + 88) && rf(kDll + 17632) == rf(kOther + 92));
    place("DLL_PSukobach", "DLL_PSukobach", 1.f, 17608, 1), w32(kDll + 17600, 1);
    integrate(kOther), wf(kOther + 88, 400.f), integrate(kOther), wf(kOther + 132, 33.f), integrate(kOther);
    check("Ukoback hovers at the end of a path flown once", g_seen_vx == 0.f && g_seen_vy == 0.f);
    place("DLL_FCskl.*", "DLL_fcSKL", 1.f, 17612);
    check("a copy with other colours, its base's name in other letters", PathsRecCountForTest() == 1);
    place("DLL_FCskl.*", "DLL_Anything", 1.f, 17612);
    check("... or any name, by the module its record runs", PathsRecCountForTest() == 1);
    place("DLL_FCskl", "DLL_fcSKL", 1.f, 17612);
    check("... not by the enemy's own row", PathsRecCountForTest() == 0);
  }

  // ---- a rest_vy flyer (Peeping Eye): the path's vy for the step, its own +132 0 (as landing would)
  {
    w32(kOther, 0x821E2F20), w32(kOther + 0xF3A4, 1);
    wf(kOther + 88, 100.f), wf(kOther + 92, 100.f), wf(kOther + 128, 5.f), wf(kOther + 132, 6.f);
    w32(kOther + 264, 0), w32(kOther + 268, 0);   // (no sprite list: not turned, nothing played)
    PathsLoadForTest("kinds 1\npts stage31_00 1 0 60 0 1 100 100 100 300\npath stage31_00 700 100 eye 1\n");
    drop();
    spawn("eye", 700, 100, 0x00010002);
    integrate(kOther);   // (at point 1: on to point 2)
    integrate(kOther);
    check("rest_vy: the step gets the path's vy (60 down)", fabsf(g_seen_vy - 60.f) < 0.01f && fabsf(g_seen_vx) < 0.01f);
    check("rest_vy: its own +132 is 0 after, +128 its own", rf(kOther + 132) == 0.f && rf(kOther + 128) == 5.f);
  }

  // ---- AI-only records: a scripted enemy's "*" row, PathStep
  {
    w32(kOther, 0x821E0000);
    wf(kOther + 88, 100.f), wf(kOther + 92, 200.f), wf(kOther + 128, 5.f), wf(kOther + 132, 6.f);
    PathsLoadForTest("kinds 1\npts stage31_00 1 1 60 2 1 100 200 200 200\npath stage31_00 700 200 * 1\n");
    drop();
    double vx = 1, vy = 1;
    check("no record: PathStep -1 with no velocity, PathHas 0",
          PathStep(g_b, kOther, 0, false, &vx, &vy) == -1 && vx == 0 && vy == 0 && PathHas(g_b, kOther) == 0);
    spawn("dLL_PWorm", 700, 200, 0x00010002);
    check("a \"*\" row records whatever is placed at its spot, AI-only",
          PathsRecCountForTest() == 1 && PathsRecForTest(0).ai && PathsRecForTest(0).cls == -1);
    integrate(kOther);
    check("the integrate never steers an AI-only record", g_seen_vx == 5.f);
    check("PathHas 1", PathHas(g_b, kOther) == 1);
    int k1 = PathStep(g_b, kOther, 0, false, &vx, &vy);
    check("at a point: 0 (its pause)", k1 == 0 && vx == 0 && vy == 0);
    PathStep(g_b, kOther, 0, false, &vx, &vy), PathStep(g_b, kOther, 0, false, &vx, &vy);
    int k2 = PathStep(g_b, kOther, 0, false, &vx, &vy);
    check("then 1: toward point 2 at the path's speed", k2 == 1 && fabs(vx - 60) < 0.01 && fabs(vy) < 0.01);
    check("a speed given is used instead", PathStep(g_b, kOther, 90, false, &vx, &vy) == 1 && fabs(vx - 90) < 0.01);
  }

  // ---- Glasya Labolas
  {
    w32(kSkel, 0x821E4238);
    PathsLoadForTest("kinds 1\npts stage31_00 1 1 60 0 1 20 200 300 200\npath stage31_00 800 200 grasha 1\n");
    drop();
    wf(kSkel + 88, 100.f), wf(kSkel + 128, 7.f), wf(kSkel + 120, 1.f), w32(kSkel + 0xF3A4, 1), w32(kSkel + 0xF3D0, 9);
    *(g_b + kSkel + 0xF3F4) = 0, *(g_b + kSprite + 74) = 1;
    spawn("grasha", 800, 200, 0x00010001);
    integrate(kSkel);
    check("Glasya Labolas mid idle loop: no hop, its own velocity", g_seen_vx == 7.f && rd32(kSkel + 0xF3A4) == 1);
    int faces = g_calls_face;
    *(g_b + kSprite + 74) = 0;
    integrate(kSkel);
    check("loop end, its point behind it: turned, the hop waits", g_calls_face == faces + 1 && rd32(kSkel + 0xF3A4) == 1);
    wf(kSkel + 120, -1.f);
    int rooms = g_calls_room;
    integrate(kSkel);
    check("facing it: its room test asked, its own hop started (state 4, step 0)",
          g_calls_room == rooms + 1 && rd32(kSkel + 0xF3A4) == 4 && rd32(kSkel + 0xF3D0) == 0 && g_seen_vx == 7.f);
    integrate(kSkel);
    check("during its hop: left to the game, not a wake", rd32(kSkel + 0xF3A4) == 4 && !PathsRecForTest(0).woke);
    w32(kSkel + 0xF3A4, 1), wf(kSkel + 88, 60.f);
    integrate(kSkel);
    check("the hop measured (40 px) and the next one started", fabsf(PathsRecForTest(0).hop_len - 40.f) < 0.5f &&
                                                                    rd32(kSkel + 0xF3A4) == 4);
    w32(kSkel + 0xF3A4, 1), wf(kSkel + 88, 30.f);
    *(g_b + kSprite + 74) = 1;
    integrate(kSkel);
    check("within half a hop of its point: on to the next", PathsRecForTest(0).wp == 1 && rd32(kSkel + 0xF3A4) == 1);
    *(g_b + kSprite + 74) = 0, wf(kSkel + 120, 1.f), g_room_ans = 0;
    for (int i = 0; i < 3; i++) integrate(kSkel);
    check("no room ahead three times: on to the next point", rd32(kSkel + 0xF3A4) == 1 && PathsRecForTest(0).wp == 0);
    g_room_ans = 1;
    *(g_b + kSkel + 0xF3F4) = 1, g_sight_ans = 1;
    for (int i = 0; i < 300; i++) integrate(kSkel);
    check("alert while seen: its own AI, the flag kept", g_seen_vx == 7.f && *(g_b + kSkel + 0xF3F4) == 1);
    g_sight_ans = 0;
    for (int i = 0; i < 179; i++) integrate(kSkel);
    check("unseen for 179 frames: the flag still set", *(g_b + kSkel + 0xF3F4) == 1);
    w32(kSkel + 0xF3A4, 6);
    integrate(kSkel);
    check("the 180th frame mid-move (state 6): not cleared", *(g_b + kSkel + 0xF3F4) == 1);
    w32(kSkel + 0xF3A4, 1);
    integrate(kSkel);
    check("lost, in its idle state: the flag cleared", *(g_b + kSkel + 0xF3F4) == 0);
    wf(kSkel + 120, -1.f), wf(kSkel + 88, 100.f);
    integrate(kSkel);
    check("idle again: back on its path (hops)", rd32(kSkel + 0xF3A4) == 4 && !PathsRecForTest(0).woke);
    check("after the room and sight calls the caller's registers are intact", g_call_frame_ok && g_regs_ok);
    g_sight_ans = 1, *(g_b + kSprite + 74) = 1;
  }

  // ---- the Succubus
  {
    w32(kSkel, 0x821E4CF0);
    PathsLoadForTest("kinds 1\npts stage31_00 1 1 60 0 1 80 200 200 200\npath stage31_00 900 200 sakyu 1\n");
    drop();
    wf(kSkel + 88, 100.f), wf(kSkel + 128, 7.f), w32(kSkel + 0xF3A8, 0x82348600);
    w32(kSprite + 0x30, 2), w32(kSkel + 0xF3CC, 2);
    spawn("sakyu", 900, 200, 0x00010001);
    integrate(kSkel);
    check("a Succubus in another handler is not steered", g_seen_vx == 7.f);
    int faces = g_calls_face;
    w32(kSkel + 0xF3A8, 0x823489B0);
    integrate(kSkel);
    check("in her handler 0x823489B0 she walks her path (left)", fabsf(g_seen_vx + 60.f) < 0.01f);
    check("turned by sprite 0's flip 0 and +0xF3CC 0, not the face helper",
          rd32(kSprite + 0x30) == 0 && rd32(kSkel + 0xF3CC) == 0 && g_calls_face == faces);
  }

  // ---- the timers count the integrate's dt
  {
    auto pause_calls = [&](double dt) {
      w32(kSkel, 0x821E54F8), w32(kSkel + 0xF3A4, 0), wf(kSkel + 88, 100.f), wf(kSkel + 128, 7.f);
      PathsLoadForTest("kinds 1\npts stage31_00 1 1 60 60 1 100 200 300 200\npath stage31_00 950 200 ya_skl 1\n");
      drop();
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
    check("a 1 s pause: 31 calls at 30 fps, 61 at 60, 121 at 120", n30 == 31 && n60 == 61 && n120 == 121);
    check("an f1 that can't be a frame's time: timed at 60 fps",
          pause_calls(std::nan("")) == 61 && pause_calls(0.0) == 61 && pause_calls(0.5) == 61);
  }
  check("every call: the caller's registers intact", g_call_frame_ok && g_regs_ok);
  printf("%d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
