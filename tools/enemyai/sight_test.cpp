// `sees_player` (B-em-sees-player-never): both engines ask the game's line test for the right line and read its answer.
// Built by sight_test.py over hodai_engine.cpp (copies of DLC enemies) and, with SIGHT_EXE, over hodai_exe.h
// (copies of base-game enemies): with a body, SIGHT_FEET feet only, SIGHT_NO_BOX neither. The line test here does what the game's sub_8224E890 does: a point and
// a DIRECTION, made 4096 px long, and the way to the first solid cell or 0.0 (slopes and one-way floors are
// solid cells to it). OpenHoD's test_enemyhost.cpp Sight has the same cases on the game's own code.
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <utility>
#include <vector>

// a room 40 x 20 cells, its floor at y 240; outside it all is solid
static std::vector<std::pair<int, int>> g_solid;
static int g_asked = 0;
static bool solid(double x, double y) {
  const int cx = int(std::floor(x / 16)), cy = int(std::floor(y / 16));
  if (cx < 0 || cy < 0 || cx >= 40 || cy >= 15) return true;
  for (auto [sx, sy] : g_solid)
    if (sx == cx && sy == cy) return true;
  return false;
}
static double line_test(double x, double y, double dx, double dy) {
  g_asked++;
  const double n = std::hypot(dx, dy), sx = std::trunc(x), sy = std::trunc(y);
  if (!(n > 0)) return 0.0;
  for (double d = 0; d < 4096; d += 0.25)
    if (solid(sx + dx / n * d, sy + dy / n * d)) return std::hypot(sx + dx / n * d - x, sy + dy / n * d - y);
  return 0.0;
}
static uint64_t cell_code(uint64_t x, uint64_t y) { return solid(int32_t(uint32_t(x)), int32_t(uint32_t(y))) ? 3 : 0; }

#ifdef SIGHT_EXE
#include <cstring>
#include "hodai_exe.h"
static std::vector<uint8_t> mem(0x20000);
constexpr uint32_t kObj = 0x1000;
constexpr uint32_t kStageVar = 0x100, kStage = 0x200, kHeader = 0x300;
static void cell_fn(void*, uint8_t*) {}
static void setup() {
  mem[kStageVar + 2] = kStage >> 8, mem[kStage + 0x12] = kHeader >> 8;
  mem[kHeader + 5] = 40, mem[kHeader + 7] = 20;
}
static int sees(float x, float y, float tx, float ty) {
  hodexe::Services sv;
  sv.ok = [](uint8_t*, uint32_t a, uint32_t n, uint32_t) { return a + n <= mem.size(); };
  sv.cell = cell_fn, sv.stage_var = kStageVar;
  sv.call = [](void*, uint8_t*, hodexe::GuestFn fn, const uint64_t* a, int, const double*, uint64_t* r3) {
    if (fn != cell_fn || a[0] != kStage) return false;
    *r3 = cell_code(a[1], a[2]);
    return true;
  };
  sv.sight = [](void*, uint8_t*, double x, double y, double dx, double dy, double* wall) {
    *wall = line_test(x, y, dx, dy);
    return true;
  };
  hodexe::stf(mem.data(), kObj + hodexe::kPosX, x), hodexe::stf(mem.data(), kObj + hodexe::kPosY, y);
  hodexe::stf(mem.data(), kObj + hodexe::kTgtX, tx), hodexe::stf(mem.data(), kObj + hodexe::kTgtY, ty);
  hodexe::Enemy e;
  hodexe::ClassInfo ci;
  hodexe::ExeHost h(nullptr, mem.data(), kObj, e, sv, ci);
  h.pts_c = true;
  h.pts_v = hodgame::Points();   // (SIGHT_NO_BOX: a flyer without collision of its own)
#ifndef SIGHT_NO_BOX
  h.pts_v = hodgame::box_points(-9, -35, 9, 1);
#endif
#ifdef SIGHT_FEET
  h.pts_v.nw = 0;   // (Disc Armor)
#endif
  return int(h.ext(8, nullptr, 0));
}
#else
#include <windows.h>
#include <cstdlib>
#include <cstring>
struct PPCReg {
  union {
    uint64_t u64;
    uint32_t u32;
    double f64;
  };
};
struct PPCContext {
  PPCReg r1, r3, r4, r5, r6, f1;
  uint32_t fpscr;
};
#define REX_LOAD_U8(a) (base[uint32_t(a)])
#define REX_STORE_U8(a, v) (void)(base[uint32_t(a)] = uint8_t(v))
#define REX_LOAD_U32(a) _byteswap_ulong(*reinterpret_cast<uint32_t*>(base + uint32_t(a)))
#define REX_STORE_U32(a, v) (void)(*reinterpret_cast<uint32_t*>(base + uint32_t(a)) = _byteswap_ulong(uint32_t(v)))
constexpr uint32_t kExeCellFn = 0x823C31D8;
static void guest_call(uint32_t fn, PPCContext& ctx, uint8_t* base) {
  if (fn == kExeCellFn) ctx.r3.u64 = cell_code(ctx.r4.u64, ctx.r5.u64);
  if (fn != 0x8224E890) return;
  float v[4];
  for (int i = 0; i < 4; i++) {
    const uint32_t w = REX_LOAD_U32((i < 2 ? ctx.r3.u32 : ctx.r4.u32) + 4 * (i & 1));
    std::memcpy(&v[i], &w, 4);
  }
  ctx.f1.f64 = line_test(v[0], v[1], v[2], v[3]);
}
#define REX_CALL_INDIRECT_FUNC(a) guest_call(uint32_t(a), ctx, base)
#include "hodai_engine.cpp"
extern "C" void own_think(PPCContext& __restrict, uint8_t*) {}
constexpr uint32_t kObj = 0x40010000;
static uint8_t* base;
static void setup() {
  base = static_cast<uint8_t*>(VirtualAlloc(nullptr, 0x100000000ull, MEM_RESERVE, PAGE_NOACCESS));
  for (auto [at, n] : {std::pair{0x40010000u, 0x70000u}, {0x82240000u, 0x10000u}, {0x82250000u, 0x10000u}, {0x823C0000u, 0x10000u}, {0x82910000u, 0x10000u}})
    VirtualAlloc(base + at, n, MEM_COMMIT, PAGE_READWRITE);
  REX_STORE_U32(0x8224E890 + 0xC, 0xC0030000u);   // (the line test's code, as fmt2_calls wants it)
  REX_STORE_U32(0x8224E890 + 0x14, 0xC1A30004u);
  g_exe_queries = 2;   // (the map's queries, taken as known)
  REX_STORE_U32(0x8291D918, 0x40050000), REX_STORE_U32(0x40050010, 0x40051000), REX_STORE_U32(0x40051004, 40 << 16 | 20);
}
static int sees(float x, float y, float tx, float ty) {
  st_f32(base, kObj + 164, x), st_f32(base, kObj + 168, y);
  st_f32(base, kObj + 156, tx), st_f32(base, kObj + 160, ty);
  PPCContext c{};
  c.r1.u64 = 0x40070000;
  Enemy e;
  GameHost h(c, base, kObj, e);
  return int(h.ext(8, nullptr, 0));
}
#endif

int main() {
  setup();
  int fails = 0, checks = 0;
  auto wall = [](int col) { return std::vector<std::pair<int, int>>{{col, 10}, {col, 11}, {col, 12}, {col, 13}, {col, 14}}; };
  struct Look {
    const char* what;
    float x, y, tx, ty;
    std::vector<std::pair<int, int>> solid;
    int sees, asked;
  };
#ifdef SIGHT_NO_BOX
  const int stairs = 0;   // (nothing says where its feet are: no such enemy walks)
#else
  const int stairs = 1;
#endif
  const auto ledge = [&](std::vector<std::pair<int, int>> more) {   // a one-way floor in the cell over its position
    more.push_back({18, 10});
    return more;
  };
  std::vector<std::pair<int, int>> stair;   // (45 degrees up to the right from column 18: whole cells to the line test)
  for (int c = 18; c < 30; c++)
    for (int r = 14 - (c - 18); r < 15; r++) stair.push_back({c, r});
  const Look looks[] = {{"on the flat floor, right", 300, 239, 500, 239, {}, 1, 1},
                        {"on the flat floor, left", 300, 239, 60, 239, {}, 1, 1},
                        {"on the floor's edge", 300, 240, 500, 240, {}, 1, 1},
                        {"a wall between, right", 300, 239, 500, 239, wall(25), 0, 1},
                        {"a wall between, left", 300, 239, 60, 239, wall(10), 0, 1},
                        {"a wall behind the player", 300, 239, 500, 239, wall(34), 1, 1},
                        {"a wall right behind the player", 300, 239, 503, 239, wall(32), 1, 1},
                        {"a wall behind the enemy", 300, 239, 500, 239, wall(10), 1, 1},
                        {"above it, in the air", 300, 239, 300, 100, {}, 1, 1},
                        {"above it, on a platform", 300, 239, 300, 159, {{17, 10}, {18, 10}, {19, 10}}, 0, 1},
                        {"below it, from the air", 300, 100, 420, 239, {}, 1, 1},
                        {"a player's middle, right", 300, 239, 500, 219.5f, {}, 1, 1},
                        {"in a slope's cell, whole pixels", 300, 235, 420, 219, {{18, 14}}, stairs, stairs},
                        {"in a slope's cell, between pixels", 300.4f, 235.4f, 420, 219.5f, {{18, 14}}, stairs, stairs},
                        {"up a stair", 300.4f, 226.4f, 396, 111.5f, stair, stairs, 1},
                        {"in a slope's cell, a wall between", 300, 235, 420, 219, {{18, 14}, {22, 10}, {22, 11}, {22, 12}, {22, 13}, {22, 14}}, 0, stairs},
                        {"a one-way floor over it", 300, 178, 620, 219, ledge({}), 1, 1},
                        {"a one-way floor over it, a wall between", 300, 178, 500, 219, ledge(wall(25)), 0, 1},
                        {"... between pixels", 300.4f, 178.4f, 500, 219.5f, ledge(wall(25)), 0, 1},
                        {"wholly inside a wall", 300, 200, 500, 219, {{18, 10}, {18, 11}, {18, 12}, {18, 13}}, 0, 0},
                        {"no player", 300, 239, 0, 0, {}, 0, 0}};
  for (const Look& l : looks) {
    g_solid = l.solid, g_asked = 0;
    const int got = sees(l.x, l.y, l.tx, l.ty);
    checks += 2;
    if (got != l.sees) std::printf("FAIL %s: sees %d, want %d\n", l.what, got, l.sees), fails++;
    if (g_asked != l.asked) std::printf("FAIL %s: asked the game %d times, want %d\n", l.what, g_asked, l.asked), fails++;
  }
  // (on the player's spot, body to feet: nothing to ask, or a line of a few pixels: seen either way)
  g_solid.clear();
  checks++;
  if (sees(300, 239, 300, 239) != 1) std::printf("FAIL on its spot: not seen\n"), fails++;
  std::printf("sight_test: %d checks, %d failed\n", checks, fails);
  return fails != 0;
}
