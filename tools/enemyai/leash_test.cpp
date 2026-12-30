// `move patrol` turns round at the end of `leash` as at a wall, and every other move stops there (T-em-patrol-turns-at-leash),
// in a copy of one of the game's enemies (hodai_exe.h) at 30, 60 and 120 FPS, with only its script and beside its own AI,
// whose own think turns and moves it every frame. Built and run by leash_test.py.
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <vector>
#include "hodai_exe.h"
using namespace hodexe;

static std::vector<uint8_t> mem(0x20000);
static bool ok_fn(uint8_t*, uint32_t a, uint32_t n, uint32_t) { return a + n <= mem.size(); }
static int fails = 0;
// a wall left of this x (the probe on the left side, sv.wall_left)
static double g_wall = -1e9;
static void wall_left(void*, uint8_t*) {}
static void wall_right(void*, uint8_t*) {}
static bool call(void*, uint8_t*, GuestFn fn, const uint64_t* args, int n, const double*, uint64_t* r3) {
  *r3 = fn == wall_left && n && int32_t(args[0]) < g_wall ? 3 : 0;
  return true;
}

struct Way {
  double lo = 0, hi = 0, last = 0;
  int turns = 0, still = 0;
};
static Way walk(const uint8_t* blob, size_t bytes, int mode, int fps, double from) {
  Way w;
  hodai::Program prg;
  if (!prg.load(blob, bytes)) return std::printf("FAIL program\n"), fails++, w;
  uint8_t* b = mem.data();
  const uint32_t o = 0x1000;
  std::fill(mem.begin(), mem.end(), uint8_t(0));
  b[o + kActivated] = 1;
  stf(b, o + kPosX, 400), stf(b, o + kPosY, 200), stf(b, o + kHp, 40), stf(b, o + kTgtX, 900), stf(b, o + kTgtY, 200);
  ClassInfo ci;
  ci.collides = false;
  Enemy e;
  Services sv;
  sv.ok = ok_fn, sv.call = call, sv.wall_left = wall_left, sv.wall_right = wall_right;
  double v0 = 0;
  for (int f = 0; f < fps * 12; f++) {
    think(nullptr, b, o, 1.0 / fps, mode, prg, e, sv, ci, [&] {
      if (mode == MODE_EXTEND) stf(b, o + kVelX, 25), stf(b, o + kFacing, 1.f);   // (its own AI goes to the right for good)
    });
    if (f == 0 && from) stf(b, o + kPosX, float(400 + from));   // (its home is where its AI began)
    const double v = ldf(b, o + kVelX), x = ldf(b, o + kPosX) + v / fps;
    stf(b, o + kPosX, float(x));
    if (f * 2 < fps * 6 && from) continue;   // (the way back into its range)
    w.lo = std::fmin(w.lo, x - 400), w.hi = std::fmax(w.hi, x - 400), w.last = x - 400;
    w.still = v ? 0 : w.still + 1;
    if (v) w.turns += v * v0 < 0, v0 = v;
  }
  return w;
}

int main() {
  static const uint8_t patrol[] = {
#include "leash_patrol.inc"
  }, chase[] = {
#include "leash_chase.inc"
  }, forward[] = {
#include "leash_forward.inc"
  };
  const auto say = [](bool ok, const char* what, int mode, int fps, const Way& w) {
    if (!ok) std::printf("FAIL %s (mode %d, %d FPS): %.2f to %.2f, %d turns, still for %d frames\n", what, mode, fps, w.lo, w.hi, w.turns, w.still), fails++;
  };
  for (const int mode : {MODE_EXTEND, MODE_REPLACE})
    for (const int fps : {30, 60, 120}) {
      g_wall = -1e9;
      for (const double from : {0.0, 150.0, -150.0}) {
        const Way w = walk(patrol, sizeof patrol, mode, fps, from);
        say(w.lo >= -60.01 && w.lo < -56 && w.hi <= 60.01 && w.hi > 56 && w.turns >= 2, from ? "a patrol comes back into its range" : "a patrol walks up and down", mode, fps, w);
      }
      Way w = walk(chase, sizeof chase, mode, fps, 0);
      say(w.hi <= 60.01 && w.hi > 56 && w.turns == 0 && w.still > fps * 2, "a chase stops at the end", mode, fps, w);
      w = walk(forward, sizeof forward, mode, fps, 0);
      say(std::fabs(w.last) <= 60.01 && std::fabs(w.last) > 56 && w.turns == 0 && w.still > fps * 2, "`move forward` stops at the end", mode, fps, w);
      g_wall = 1e9;   // (a wall behind it all the time: it stands at the end and doesn't turn to and fro)
      w = walk(patrol, sizeof patrol, mode, fps, 0);
      say(w.hi <= 60.01 && w.hi > 56 && w.turns <= 1 && w.still > fps * 2, "a wall right behind it", mode, fps, w);
    }
  std::printf(fails ? "%d failed\n" : "leash: all ok\n", fails);
  return fails != 0;
}
