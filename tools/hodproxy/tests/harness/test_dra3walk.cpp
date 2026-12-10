// Offline test of Dracula copies' 3rd-form walk (tools/hodproxy/dra3walk.h; T-proxy-boss-copy-lost-room-words) on fake
// guest memory:
//   - decide(): which entry runs which state (think 7 / 8, vt+0x6C 10), the walk's start, the arrival near the room
//     centre, nothing for a room centred on 320 or a non-finite centre, nothing outside step 1;
//   - start(): the velocity becomes mc - x;
//   - arrive(): each state's K and F, the once byte, state 7's Hard-mode byte, the step and timer words;
//   - a frame simulation of the game's steps 0 and 1 (as 82286FB8 runs them) plus the position update: a copy walks to
//     its room's centre and attacks once; the stock room (centre 320) is left to the game's own steps;
//   - a source check of hodproxy.cpp: DRA3 copies get our vtable, dra_form_call runs dra3_walk with the game's
//     addresses.
// Build: build_dra3walk.cmd; run from tools\hodproxy\tests\harness (the source check reads ..\..\hodproxy.cpp).
#include <windows.h>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

#include "../../dra3walk.h"

static int g_fail = 0;
#define CHECK(c)                                                       \
  do {                                                                 \
    if (!(c)) {                                                        \
      printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c);              \
      g_fail++;                                                        \
    }                                                                  \
  } while (0)

using namespace dra3w;
static std::vector<uint8_t> g_mem(0x20000);
static uint8_t* B = g_mem.data();
static constexpr uint32_t O = 0x100;   // the DRA3 object
static const Consts kC{0.0f, 1.0f, 5.0f};

struct Calls { int n = 0, k = -1, hard = 0; float f = 0; };
static void reset_obj(uint32_t state, uint32_t step, float x) {
  memset(B, 0, g_mem.size());
  st32(B, O + kState, state);
  st32(B, O + kStep, step);
  stf(B, O + kX, x);
}

static void t_decide() {
  const Snap s60{6, 0}, s70{7, 0}, s71{7, 1}, s81{8, 1}, s101{10, 1}, s72{7, 2};
  CHECK(decide(true, s60, s71, 500, 1000) == Act::start);    // (the brain set state 7, step 0 ran)
  CHECK(decide(true, s70, s71, 500, 1000) == Act::start);
  CHECK(decide(true, s71, s81, 500, 1000) == Act::start);    // (another state's walk)
  CHECK(decide(false, Snap{10, 0}, s101, 500, 1000) == Act::start);
  CHECK(decide(false, s60, s71, 500, 1000) == Act::none);    // (vt+0x6C runs only state 10)
  CHECK(decide(true, Snap{10, 0}, s101, 500, 1000) == Act::none);   // (the think runs only 7 and 8)
  CHECK(decide(true, s70, s71, 500, 320) == Act::none);      // (room centred on 320: the stock steps are its own)
  CHECK(decide(true, s70, s71, 500, NAN) == Act::none);
  CHECK(decide(true, s70, s71, NAN, 1000) == Act::none);
  CHECK(decide(true, s70, s72, 500, 1000) == Act::none);     // (not step 1)
  CHECK(decide(true, s71, s71, 500, 1000) == Act::none);     // (walking, far)
  CHECK(decide(true, s71, s71, 993, 1000) == Act::arrive);   // (|x - mc| < 8)
  CHECK(decide(true, s71, s71, 1007.5f, 1000) == Act::arrive);
  CHECK(decide(true, s71, s71, 1008, 1000) == Act::none);    // (8 is not < 8)
  CHECK(decide(true, s81, s81, 1000, 1000) == Act::arrive);
  CHECK(decide(false, s101, s101, 1000, 1000) == Act::arrive);
}

static void t_start() {
  reset_obj(7, 1, 900);
  stf(B, O + kVx, 320.0f - 900.0f);   // (what step 0 wrote)
  start(B, O, 1000);
  CHECK(std::fabs(ldf(B, O + kVx) - 100.0f) < 1e-3f);
  reset_obj(10, 1, 50);
  stf(B, O + kVx, 320.0f - 50.0f);
  start(B, O, 200);
  CHECK(std::fabs(ldf(B, O + kVx) - 150.0f) < 1e-3f);
}

static void t_arrive() {
  struct Case { uint32_t state; int k; float f; bool hard_asked; };
  const Case cases[] = {{7, 4, 1.0f, true}, {8, 0, 1.0f, false}, {10, 2, 5.0f, false}};
  for (const Case& cs : cases) {
    for (int once = 0; once < 2; once++) {
      for (int hardmode = 0; hardmode < 2; hardmode++) {
        reset_obj(cs.state, 1, 1000);
        stf(B, O + kVx, 123.0f);
        stf(B, O + kTimer, 9.0f);
        B[O + kOnce] = (uint8_t)once;
        Calls c;
        const bool ok = arrive(
            B, O, kC, [&](int k, float f) { c.n++, c.k = k, c.f = f; return true; },
            [&]() { c.hard++; return hardmode != 0; });
        CHECK(ok);
        CHECK(ldf(B, O + kVx) == 0.0f);
        CHECK(B[O + kOnce] == 1);
        CHECK(c.n == (once ? 0 : 1));
        if (!once) CHECK(c.k == cs.k && c.f == cs.f);
        CHECK(c.hard == (cs.hard_asked ? 1 : 0));
        CHECK(B[O + kHard] == (cs.hard_asked && hardmode ? 1 : 0));
        CHECK(ld32(B, O + kStep) == 2);
        CHECK(ldf(B, O + kTimer) == 0.0f);
        CHECK(ld32(B, O + kState) == cs.state);
      }
    }
  }
  // a failed call (no stack room): the steps are still taken, as the game took them
  reset_obj(8, 1, 1000);
  const bool ok = arrive(B, O, kC, [](int, float) { return false; }, []() { return false; });
  CHECK(!ok && ld32(B, O + kStep) == 2 && B[O + kOnce] == 1);
}

// The game's state-7 steps 0 and 1 as 82286FB8 runs them (stock 320), K/F through `walk`
struct Sim { int walks = 0, stock_arrivals = 0; };
static void game_state7(Sim& sim) {
  const uint32_t step = ld32(B, O + kStep);
  const float x = ldf(B, O + kX);
  if (step == 0) {
    B[O + kOnce] = 0;
    stf(B, O + kVx, kStockX - x);
    st32(B, O + kStep, 1);
  } else if (step == 1 && std::fabs(x - kStockX) < kNear) {
    sim.stock_arrivals++;
    stf(B, O + kVx, 0.0f);
    if (!B[O + kOnce]) {
      B[O + kOnce] = 1;
      sim.walks++;
    }
    st32(B, O + kStep, 2);
    stf(B, O + kTimer, 0.0f);
  }
}
// frames of think + fix + position update; answers the frame the step reached 2 (-1: never)
static int simulate(float x0, float mc, Sim& sim, float dt = 1.0f / 60.0f) {
  reset_obj(6, 3, x0);   // (an earlier state's leftovers)
  for (int fr = 0; fr < 600; fr++) {
    const Snap before = snap(B, O);
    if (fr == 1) st32(B, O + kState, 7), st32(B, O + kStep, 0);   // (the brain picks the attack)
    if (ld32(B, O + kState) == 7) game_state7(sim);
    const Snap now = snap(B, O);
    const float x = ldf(B, O + kX);
    const Act a = decide(true, before, now, x, mc);
    if (a == Act::start) start(B, O, mc);
    else if (a == Act::arrive)
      arrive(B, O, kC, [&](int, float) { sim.walks++; return true; }, []() { return false; });
    if (ld32(B, O + kStep) == 2) return fr;
    stf(B, O + kX, ldf(B, O + kX) + ldf(B, O + kVx) * dt);
  }
  return -1;
}

static void t_sim() {
  struct Room { float x0, mc; };
  const Room rooms[] = {{1500, 1000}, {600, 1000}, {2200, 2400}, {60, 200}, {4000, 3300}};
  for (const Room& r : rooms) {
    Sim sim;
    const int fr = simulate(r.x0, r.mc, sim);
    CHECK(fr > 1);
    CHECK(sim.walks == 1);
    CHECK(sim.stock_arrivals == 0);
    CHECK(std::fabs(ldf(B, O + kX) - r.mc) < kNear);
    CHECK(ldf(B, O + kVx) == 0.0f);
    if (fr <= 1 || sim.walks != 1) printf("  room x0 %.0f mc %.0f: frame %d walks %d\n", r.x0, r.mc, fr, sim.walks);
  }
  // the stock room (centre 320): the game's own arrival, nothing from the fix
  Sim sim;
  const int fr = simulate(500, 320, sim);
  CHECK(fr > 1 && sim.stock_arrivals == 1 && sim.walks == 1);
  CHECK(std::fabs(ldf(B, O + kX) - 320.0f) < kNear);
}

static void t_source() {
  std::ifstream f("..\\..\\hodproxy.cpp", std::ios::binary);
  if (!f) {
    printf("FAIL: ..\\..\\hodproxy.cpp not found (run from tools\\hodproxy\\tests\\harness)\n");
    g_fail++;
    return;
  }
  std::stringstream ss;
  ss << f.rdbuf();
  const std::string s = ss.str();
  CHECK(s.find("#include \"dra3walk.h\"") != std::string::npos);
  CHECK(s.find("if (walk) dra3_walk(ctx, base, obj, k == 1, before);") != std::string::npos);
  CHECK(s.find("kFnDra3Walk = 0x8228D3D0, kFnDra3Hard = 0x82223348") != std::string::npos);
  CHECK(s.find("kDra3Zero = 0x821030C4, kDra3One = 0x82102FDC, kDra3Five = 0x821D8700") != std::string::npos);
  CHECK(s.find("g_d3w.walk = g_get(g_disp, kFnDra3Walk)") != std::string::npos);
  CHECK(s.find("g_d3w.hard = g_get(g_disp, kFnDra3Hard)") != std::string::npos);
  // (DRA3 gets our vtable copy although its room table is empty: the walk flag lets it past the boot's skip, which
  // drapk::form_hooked makes since 750e8613; test_drapick checks the 2nd form's pick flag)
  CHECK(s.find("{0x821E2478, 0x6C, 0x70, &g_rt_dra3, true, false}") != std::string::npos);
  CHECK(s.find("if (!drapk::form_hooked(kDraForms[f].t->n, kDraForms[f].walk, kDraForms[f].pick)) {") !=
        std::string::npos);
  CHECK(s.find("const bool walk = kDraForms[f].walk && gok(base, obj, kDra3Size);") != std::string::npos);
  // (DRA3's think is k 1, its vt+0x6C k 0: dra_form_call(1, 1, ...) / (1, 0, ...))
  CHECK(s.find("static void dra3_vt6c(void* ctx, uint8_t* base) { dra_form_call(1, 0, ctx, base); }") != std::string::npos);
  CHECK(s.find("static void dra3_think(void* ctx, uint8_t* base) { dra_form_call(1, 1, ctx, base); }") != std::string::npos);
}

int main() {
  t_decide();
  t_start();
  t_arrive();
  t_sim();
  t_source();
  printf(g_fail ? "test_dra3walk: %d FAILED\n" : "test_dra3walk: PASS\n", g_fail);
  return g_fail ? 1 : 0;
}
