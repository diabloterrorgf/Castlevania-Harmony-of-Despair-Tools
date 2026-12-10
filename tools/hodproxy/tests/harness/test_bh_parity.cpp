// Lua/WASM parity (user 2026-12-03: "All calls should be available in both lua and wasm"): the imports added for the
// calls that were Lua-only (key, collision_boxes, cells, cell_runs, cell_mask, ceiling_push), driven through a real
// module (wasm_test/paritymod.c) on a mocked stage: a 4 x 3 cell map, codes (cx + 4 cy) % 3, one shape cell, three
// recorded collision shapes and a ceiling push-out of y + 5. Built by build_parity.cmd; run from tools\hodproxy\tests\harness.
#include <windows.h>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>
#include "../../../../tools/hodproxy/behaviour/bh_thread.h"
#include "../../../../tools/hodproxy/behaviour/bh_loader.h"

using namespace bh;
static int g_fail = 0, g_ok = 0;
#define CHECK(c, what)                                \
  do {                                                \
    if (c) {                                          \
      g_ok++;                                         \
    } else {                                          \
      g_fail++;                                       \
      printf("FAIL %s (line %d)\n", what, __LINE__); \
    }                                                 \
  } while (0)

static std::string g_log;
static void sink(const char* line) {
  g_log += line;
  g_log += "\n";
}
static std::vector<uint8_t> g_mod;
static uint8_t g_fake_base[64];

// ---- the mocked game
static bool mock_stage_size(uint8_t*, double* w, double* h) { return *w = 64, *h = 48, true; }
static int mock_cell(uint8_t*, int, int32_t cx, int32_t cy, uint32_t*) {
  return cx < 0 || cy < 0 || cx >= 4 || cy >= 3 ? -1 : (cx + 4 * cy) % 3;
}
static int mock_mask(uint8_t*, int32_t cx, int32_t cy, uint16_t rows[16], int* kind, int* water) {
  if (cx != 1 || cy != 1) return 0;
  for (int i = 0; i < 16; i++) rows[i] = (uint16_t)(i * 3 + 1);
  *kind = 2, *water = 1;
  return 1;
}
static bool mock_call(void*, uint8_t*, GameFn fn, const uint64_t* a, int, const double*, uint64_t* r3, double*) {
  if (fn != GF_CEILING_PUSH) return false;
  *r3 = (uint32_t)((int32_t)a[1] + 5);
  return true;
}

// ---- the module
struct M {
  Mod mod;
  WasmMod* wm;
};
static M* load() {
  M* m = new M();
  mod_init(m->mod, "t", 0, sink);
  g_log.clear();
  m->wm = wm_load(&m->mod, g_mod.data(), (uint32_t)g_mod.size(), api_link_wasm, nullptr);
  return m;
}
static void drop(M* m) {
  wm_close(m->wm);
  delete m;
}
union Arg {
  int32_t i;
  double d;
};
static Arg I(int32_t v) { Arg a; a.i = v; return a; }
static Arg D(double v) { Arg a; a.d = v; return a; }
// fn(args); its result into *out (an int32_t or a double, as the export returns)
static WasmCallResult call(M* m, const char* fn, std::vector<Arg> a, void* out) {
  const void* av[8];
  for (size_t i = 0; i < a.size(); i++) av[i] = &a[i];
  IM3Function f = nullptr;
  WasmCallResult r = wm_call(m->wm, fn, (uint32_t)a.size(), av, kWasmHandlerUnits, 200, &f);
  if (r == WCALL_OK && out) {
    const void* rv[1] = {out};
    wm_get_results(m->wm, f, 1, rv);
  }
  return r;
}
static int32_t ci(M* m, const char* fn, std::vector<Arg> a, WasmCallResult* rr = nullptr) {
  int32_t v = -99999;
  WasmCallResult r = call(m, fn, a, &v);
  if (rr) *rr = r;
  return r == WCALL_OK ? v : -99999;
}
static double cd(M* m, const char* fn, std::vector<Arg> a) {
  double v = -99999;
  return call(m, fn, a, &v) == WCALL_OK ? v : -99999;
}

static bhcv::Rec rec(uint8_t kind, uint8_t owner, uint32_t shape, std::initializer_list<float> v, float x0, float y0,
                     float x1, float y1) {
  bhcv::Rec r = {};
  r.kind = kind, r.owner = owner, r.shape = shape, r.flags = 0x1234 + kind, r.list = (uint8_t)(kind + 4);
  r.query = kind == 2;
  int k = 0;
  for (float f : v) r.v[k++] = f;
  r.bx0 = x0, r.by0 = y0, r.bx1 = x1, r.by1 = y1;
  return r;
}

int main() {
  setvbuf(stdout, nullptr, _IONBF, 0);
  thread_init();
  if (!clock_calibrate()) return 2;
  FILE* f = fopen("out\\paritymod.wasm", "rb");
  if (!f) {
    printf("no out\\paritymod.wasm (run from tools\\hodproxy\\tests\\harness)\n");
    return 1;
  }
  uint8_t tmp[65536];
  size_t n = fread(tmp, 1, sizeof tmp, f);
  fclose(f);
  g_mod.assign(tmp, tmp + n);

  g_game = {};
  g_game.stage_size = &mock_stage_size;
  g_game.cell = &mock_cell;
  g_game.call = &mock_call;
  g_cell_mask = &mock_mask;
  ts()->game_ctx = (void*)1, ts()->game_base = g_fake_base;

  // load: the imports link, and importing collision_boxes asks for the capture rows (as naming it in Lua does)
  g_wants_colview.store(false);
  M* m = load();
  CHECK(m->wm && !m->mod.off.load(), "the module importing all six loads");
  if (!m->wm) printf("  log: %s\n", g_log.c_str());
#if HOD_WASM_AOT
  if (m->wm) printf("[aot] parity module: %s\n", m->wm->aot_inst ? "compiled tier" : "runs on wasm3");   // (run_aot.sh)
#endif
  CHECK(g_wants_colview.load(), "importing collision_boxes sets g_wants_colview");

  // key: 0 or 1 for known names (the test's console is not the game's window: 0)
  CHECK(ci(m, "t_key", {I(0)}) == 0, "key F5 -> 0 (no game window in front)");
  CHECK(ci(m, "t_key", {I(1)}) == 0, "key PAD_A -> 0");

  // collision_boxes: the last complete frame's three shapes, 20 doubles each
  bhcv::reset();
  bhcv::record(10, rec(1, 1, 0x100, {1, 2, 11, 22}, 1, 2, 11, 22));
  bhcv::record(10, rec(2, 2, 0x200, {50, 60, 5}, 45, 55, 55, 65));
  bhcv::record(10, rec(3, 0, 0x300, {0, 0, 8, 0, 8, 4, 0, 4}, 0, 0, 8, 4));
  g_frame_no.store(11);
  CHECK(ci(m, "t_boxes", {I(8)}) == 3, "collision_boxes -> 3");
  auto bx = [&](int i) { return cd(m, "t_box", {I(i)}); };
  CHECK(bx(0) == 1 && bx(1) == 1 && bx(2) == 2 && bx(3) == 11 && bx(4) == 22 && bx(5) == 6 && bx(6) == 12 &&
            bx(7) == 0 && bx(8) == 0x1235 && bx(9) == 5 && bx(10) == 0 && bx(11) == 1,
        "box 0: rect, bounds, centre, flags, list, not a query, player");
  CHECK(bx(20) == 2 && bx(25) == 50 && bx(26) == 60 && bx(27) == 5 && bx(30) == 1 && bx(31) == 2,
        "box 1: circle centre and radius, a query, enemy");
  CHECK(bx(40) == 3 && bx(51) == 0 && bx(52) == 0 && bx(54) == 8 && bx(57) == 4 && bx(58) == 0 && bx(59) == 4,
        "box 2: quad vertices, other");
  CHECK(ci(m, "t_boxes", {I(2)}) == 2, "collision_boxes max 2 -> 2");
  CHECK(ci(m, "t_boxes", {I(0)}) == 0, "collision_boxes max 0 -> 0");
  CHECK(bhcv::armed(GetTickCount64()), "collision_boxes keeps the capture on");

  // cells: the 4 x 3 map, codes (cx + 4 cy) % 3
  CHECK(ci(m, "t_cells", {D(0), D(0), D(63), D(47), I(64)}) == 12, "cells: the whole map -> 12");
  bool codes = true;
  for (int i = 0; i < 12; i++) codes &= ci(m, "t_cell", {I(i)}) == i % 3;
  CHECK(codes, "cells: the codes row-major");
  CHECK(ci(m, "t_rect", {I(0)}) == 0 && ci(m, "t_rect", {I(1)}) == 0 && ci(m, "t_rect", {I(2)}) == 4 &&
            ci(m, "t_rect", {I(3)}) == 3,
        "cells: rect 0, 0, 4, 3");
  CHECK(ci(m, "t_cells", {D(-500), D(-500), D(9999), D(9999), I(8)}) == 8 && ci(m, "t_rect", {I(2)}) == 4 &&
            ci(m, "t_rect", {I(3)}) == 2,
        "cells: clamped to the map, max 8 cuts the bottom row (4 x 2)");
  CHECK(ci(m, "t_cells", {D(20), D(20), D(20), D(20), I(64)}) == 1 && ci(m, "t_cell", {I(0)}) == 2 &&
            ci(m, "t_rect", {I(0)}) == 1 && ci(m, "t_rect", {I(1)}) == 1,
        "cells: one cell (1, 1), code 2");
  CHECK(ci(m, "t_cells", {D(-100), D(-100), D(-50), D(-50), I(64)}) == -1, "cells: off the map -> -1 (nil)");

  // cell_runs: the same runs as the Lua call's (dv_cell_runs on the same reader)
  {
    uint8_t cls[256];
    for (int c = 0; c < 256; c++) cls[c] = c == 0 ? 0 : c == 1 ? 1 : 200;
    int32_t want[32][4];
    int wn = dv_cell_runs(0, 0, 4, 3, cls, [](int32_t x, int32_t y) { return mock_cell(nullptr, 0, x, y, nullptr); },
                          want, 32);
    int got = ci(m, "t_runs", {D(0), D(0), D(63), D(47), I(32)});
    bool same = got == wn && wn > 0;
    for (int i = 0; same && i < wn * 4; i++) same = ci(m, "t_run", {I(i)}) == want[i / 4][i % 4];
    CHECK(same, "cell_runs: the runs dv_cell_runs makes");
    CHECK(ci(m, "t_runs", {D(0), D(0), D(63), D(47), I(2)}) == 2, "cell_runs: max 2 -> 2");
    CHECK(ci(m, "t_runs", {D(-100), D(-100), D(-50), D(-50), I(32)}) == -1, "cell_runs: off the map -> -1 (nil)");
  }

  // cell_mask: the shape cell (1, 1) is a hazard (kind 2) with water, rows i * 3 + 1; others nil
  CHECK(ci(m, "t_mask", {D(20), D(20)}) == (2 + 1 | 0x100), "cell_mask (1, 1): hazard (kind 2) | water");
  bool rows = true;
  for (int i = 0; i < 16; i++) rows &= ci(m, "t_row", {I(i)}) == i * 3 + 1;
  CHECK(rows, "cell_mask: the 16 rows, top first");
  CHECK(ci(m, "t_mask", {D(0), D(0)}) == 0, "cell_mask (0, 0): 0 (a stock cell)");

  // ray_cell (v0.56): the cells along the segment, in order; the default stops at the wall bit (code 2 here)
  {
    auto ro = [&](int i) { return cd(m, "t_rayo", {I(i)}); };
    CHECK(ci(m, "t_ray", {D(8), D(8), D(60), D(8), I(0)}) == 1 && ro(0) == 2 && ro(1) == 0 && ro(2) == 2 && ro(3) == 32 &&
              ro(4) == 8,
          "ray_cell: (8, 8) -> (60, 8) passes codes 0 and 1, stops at cell (2, 0) code 2, entering at x 32");
    CHECK(ci(m, "t_ray", {D(8), D(8), D(60), D(8), I(1)}) == 1 && ro(0) == 1 && ro(3) == 16,
          "ray_cell: a class table (code 1 stops) stops at (1, 0), x 16");
    CHECK(ci(m, "t_ray", {D(8), D(8), D(24), D(24), I(0)}) == 1 && ro(0) == 1 && ro(1) == 1 && ro(3) == 16 && ro(4) == 16,
          "ray_cell: through the corner (16, 16): the x neighbour (1, 0) first, then (1, 1) code 2 at (16, 16)");
    CHECK(ci(m, "t_ray", {D(2), D(2), D(10), D(10), I(0)}) == 0, "ray_cell: inside one empty cell -> 0 (false)");
    CHECK(ci(m, "t_ray", {D(-40), D(8), D(8), D(8), I(0)}) == -1, "ray_cell: a failed read (the mock's off-map) -> -1");
    int32_t c3[3];
    double p2[2];
    auto rd = [](int32_t x, int32_t y) { return mock_cell(nullptr, 0, x, y, nullptr); };
    CHECK(dv_ray(56, 8, 0, 8, nullptr, rd, c3, p2) == 1 && c3[0] == 2 && c3[1] == 0 && p2[0] == 48,
          "ray_cell: leftwards from (56, 8): (3, 0) code 0, then (2, 0), entering at x 48");
    CHECK(dv_ray(8, 40, 8, 0, nullptr, rd, c3, p2) == 1 && c3[0] == 0 && c3[1] == 2 && p2[1] == 40,
          "ray_cell: the start's own cell (0, 2) code 2 stops at the start");
    {   // (an end on a corner, moving left and down: the end's cell (2, 2) is reached, nothing past it)
      int32_t seen[8][2], ns = 0;
      auto rec = [&](int32_t x, int32_t y) { if (ns < 8) seen[ns][0] = x, seen[ns][1] = y, ns++; return 0; };
      CHECK(dv_ray(40, 8, 32, 32, nullptr, rec, c3, p2) == 0 && ns == 3 && seen[1][0] == 2 && seen[1][1] == 1 && seen[2][0] == 2 &&
                seen[2][1] == 2,
            "ray_cell: (40, 8) -> (32, 32) on a corner: (2, 0), (2, 1), then the end's own cell (2, 2), nothing past it");
    }
    int32_t walked = 0;
    CHECK(dv_ray(2, 2, 2, 2, nullptr, rd, c3, p2, &walked) == 0 && walked == 1, "ray_cell: a zero-length segment reads one cell");
    CHECK(dv_ray(0, 8, 1e6, 8, nullptr, [](int32_t, int32_t) { return 0; }, c3, p2, &walked) == 0 &&
              walked == kMaxRayCells,
          "ray_cell: an open line stops after 4096 cells (false)");
  }
  // ceiling_push: the game call's value; NaN with no game scope
  CHECK(cd(m, "t_ceil", {D(10), D(30)}) == 35, "ceiling_push (10, 30) -> 35");
  ts()->game_ctx = nullptr;
  CHECK(std::isnan(cd(m, "t_ceil", {D(10), D(30)})), "ceiling_push with no game scope -> NaN (nil)");
  ts()->game_ctx = (void*)1;
  drop(m);

  // traps fail the mod closed: an unknown key, a buffer outside the memory
  {
    M* k = load();
    WasmCallResult r;
    ci(k, "t_key", {I(2)}, &r);
    CHECK(r == WCALL_FATAL && k->mod.off.load() && g_log.find("unknown key") != std::string::npos,
          "key \"NOPE\" traps (unknown key), the mod off");
    drop(k);
    k = load();
    ci(k, "t_cells_oob", {}, &r);
    CHECK(r == WCALL_FATAL && k->mod.off.load(), "cells into a buffer past the memory traps");
    drop(k);
  }
  printf("%d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
