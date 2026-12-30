// Services::view (hodai_exe.h, the AI view overlay): what one think's senses read is handed out as asked, with the
// probe points; nothing is noted without a view. Built and run by senses_test.py. A fake guest memory: a wall at
// x >= 200 on the right, a wall at x < 100 on the left, no floor anywhere.
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cmath>
#include <vector>
#include "hodai_exe.h"

static std::vector<uint8_t> mem(0x20000);
static int g_wall_calls = 0;
static void fn_wall_l(void*, uint8_t*) {}
static void fn_wall_r(void*, uint8_t*) {}
static void fn_floor(void*, uint8_t*) {}
static void fn_ground(void*, uint8_t*) {}
static bool ok_fn(uint8_t*, uint32_t a, uint32_t n, uint32_t) { return a + n <= mem.size(); }
static bool call_fn(void*, uint8_t*, hodexe::GuestFn fn, const uint64_t* a, int, const double*, uint64_t* r3) {
  const int32_t x = int32_t(uint32_t(a[0]));
  if (fn == fn_wall_r) { g_wall_calls++; *r3 = x >= 200 ? uint64_t(uint32_t(-3)) : 0; return true; }
  if (fn == fn_wall_l) { g_wall_calls++; *r3 = x < 100 ? 3 : 0; return true; }
  if (fn == fn_floor) { *r3 = 0; return true; }    // (free everywhere)
  if (fn == fn_ground) { *r3 = 1; return true; }   // (standing)
  return false;
}
static bool g_clear = false;
static int g_sight_calls = 0;
static bool sight_fn(void*, uint8_t*, double, double, double, double, double* wall) {
  g_sight_calls++;
  *wall = g_clear ? 0.0 : 50.0;   // (a wall 50 px away, or none)
  return true;
}

static int fails = 0;
static void expect(const char* what, double got, double want) {
  if (!(std::fabs(got - want) < 1e-9)) { std::printf("FAIL %s: %g, want %g\n", what, got, want); fails++; }
}

int main() {
  uint8_t* base = mem.data();
  const uint32_t obj = 0x1000;
  hodexe::Services sv;
  sv.ok = ok_fn;
  sv.call = call_fn;
  sv.wall_left = fn_wall_l;
  sv.wall_right = fn_wall_r;
  sv.floor_q = fn_floor;
  sv.on_ground = fn_ground;
  sv.sight = sight_fn;
  hodexe::Senses view;
  hodexe::ClassInfo ci;   // (collides false: a flyer for the probes)
  hodexe::stf(base, obj + hodexe::kPosX, 192.0f);
  hodexe::stf(base, obj + hodexe::kPosY, 300.0f);
  {   // wall points: the last point asked is noted (the hit, as the loop stops there)
    hodexe::Enemy e;
    sv.view = &view;
    hodexe::ExeHost h(nullptr, base, obj, e, sv, ci);
    h.pts_c = true;
    h.pts_v = hodgame::Points();
    h.pts_v.nw = 2;
    h.pts_v.wx[0] = 10, h.pts_v.wy[0] = -4;
    h.pts_v.wx[1] = 10, h.pts_v.wy[1] = -20;
    expect("wall right", h.wall_ahead(1) ? 1 : 0, 1);
    expect("wall right x (the first point's, 192 + 12)", h.wpt[1][0], 204);
    expect("wall right y", h.wpt[1][1], 296);
    expect("wall left", h.wall_ahead(-1) ? 1 : 0, 0);
    expect("wall left x (the last point asked)", h.wpt[0][0], 180);
    expect("wall left y", h.wpt[0][1], 280);
    const int calls = g_wall_calls;
    h.wall_ahead(1);   // (asked again this think: the answer kept, nothing asked again)
    expect("wall asked once a think", g_wall_calls, calls);
    hodexe::Senses s;
    h.senses(s);
    expect("filled", s.filled, 1);
    expect("senses wall left", s.wall[0], 0);
    expect("senses wall right", s.wall[1], 1);
    expect("senses wall right point", s.wp[1][0], 204);
    expect("senses ledge not asked", s.ledge[0], -1);
    expect("senses ledge not asked (right)", s.ledge[1], -1);
    expect("no target", s.target, 0);
    expect("sight not asked", s.sight, -1);
  }
  {   // no wall points: the fixed probe kWallX ahead; a flyer's ledge probe; sight with a target
    hodexe::Enemy e;
    e.pdir = -1;
    hodexe::ExeHost h(nullptr, base, obj, e, sv, ci);
    h.pts_c = true;
    h.pts_v = hodgame::Points();
    h.wall_ahead(1);
    expect("fixed probe x", h.wpt[1][0], 192 + hodexe::kWallX);
    expect("fixed probe y (a flyer)", h.wpt[1][1], 300 + hodexe::kFlyWallY);
    h.ledge_ahead(-1);
    expect("flyer ledge asked", h.floor_c[0] >= 0 ? 1 : 0, 1);
    expect("flyer ledge x", h.lpt[0][0], 192 - hodexe::kFlyFloorX);
    expect("flyer ledge y", h.lpt[0][1], 300 + hodexe::kFlyFloorY);
    hodexe::stf(base, obj + hodexe::kTgtX, 400.0f);
    hodexe::stf(base, obj + hodexe::kTgtY, 280.0f);
    g_clear = false;
    expect("sees_player blocked", h.ext(8, nullptr, 0), 0);
    hodexe::Senses s;
    h.senses(s);
    expect("target", s.target, 1);
    expect("target x", s.tx, 400);
    expect("target y", s.ty, 280);
    expect("sight blocked", s.sight, 0);
    expect("patrol side", s.pdir, -1);
    expect("senses ledge left", s.ledge[0], h.floor_c[0]);
    expect("senses position x", s.x, 192);
    g_clear = true;
    hodexe::ExeHost h2(nullptr, base, obj, e, sv, ci);
    h2.ext(8, nullptr, 0);
    h2.senses(s);
    expect("sight clear", s.sight, 1);
    hodexe::stf(base, obj + hodexe::kTgtX, 0.0f);
    hodexe::stf(base, obj + hodexe::kTgtY, 0.0f);
  }
  {   // no view: no points noted
    hodexe::Enemy e;
    sv.view = nullptr;
    hodexe::ExeHost h(nullptr, base, obj, e, sv, ci);
    h.pts_c = true;
    h.pts_v = hodgame::Points();
    h.pts_v.nw = 1;
    h.pts_v.wx[0] = 10, h.pts_v.wy[0] = -4;
    h.wall_ahead(1);
    h.ledge_ahead(1);
    expect("no view: no wall point", h.wpt[1][0], 0);
    expect("no view: no tap", h.tapped ? 1 : 0, 0);
    expect("no view: no ledge point", h.lpt[1][0], 0);
  }
  {   // think(): filled when the AI steps, not filled while dying or before activation
    const uint8_t blob[] = {72, 65, 73, 49, 1, 1, 0, 0, 0, 0, 0, 0, 7, 0, 66, 200, 0, 0, 11, 13};   // state a: wait 100
    hodai::Program prg;
    if (!prg.load(blob, sizeof blob)) { std::printf("FAIL program\n"); return 1; }
    hodexe::Enemy e;
    sv.view = &view;
    auto own = [&]() {};
    hodexe::stf(base, obj + hodexe::kTgtX, 150.0f);
    hodexe::stf(base, obj + hodexe::kTgtY, 310.0f);
    base[obj + hodexe::kActivated] = 0;
    view.filled = true;
    hodexe::think(nullptr, base, obj, 1.0 / 60, hodexe::MODE_REPLACE, prg, e, sv, ci, own);
    expect("not activated: not filled", view.filled, 0);
    base[obj + hodexe::kActivated] = 1;
    hodexe::think(nullptr, base, obj, 1.0 / 60, hodexe::MODE_REPLACE, prg, e, sv, ci, own);
    expect("stepped: filled", view.filled, 1);
    expect("stepped: target x", view.tx, 150);
    expect("stepped: nothing probed", view.wall[0] + view.wall[1] + view.ledge[0] + view.ledge[1], -4);
    const int sc = g_sight_calls;
    expect("stepped: sight not asked", view.sight, -1);
    expect("the view asks nothing itself", g_sight_calls, sc);
    base[obj + hodexe::kDying] = 1;
    hodexe::think(nullptr, base, obj, 1.0 / 60, hodexe::MODE_REPLACE, prg, e, sv, ci, own);
    expect("dying: not filled", view.filled, 0);
    base[obj + hodexe::kDying] = 0;
  }
  std::printf(fails ? "%d failed\n" : "senses: all passed\n", fails);
  return fails ? 1 : 0;
}
