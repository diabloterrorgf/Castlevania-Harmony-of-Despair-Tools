// Offline checks for widemap.h (online positions past 6553.6 px; B-online-wide-map-x-wrap). Build and run:
//   clang++ -std=c++20 -O1 tools/hodproxy/test_widemap.cpp -o work/behaviour_dev/out/test_widemap.exe
#include "widemap.h"
#include <cstdio>
#include <cstring>
#include <initializer_list>

static int g_fail = 0, g_n = 0;
#define CHECK(c)                                                       \
  do {                                                                 \
    g_n++;                                                             \
    if (!(c)) g_fail++, std::printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #c); \
  } while (0)
static bool approx(double a, double b, double e = 1e-3) { return a - b < e && b - a < e; }

using namespace widemap;

// The wire value the game makes of a true position (8243F648: (int)(v * 10) & 0xFFFF, then times 0.1)
static double wire(double v) {
  long long t = (long long)(v * 10.0);
  return (double)(uint16_t)(t & 0xFFFF) * 0.1;
}

static void test_max_k() {
  CHECK(max_k(0) == 0);
  CHECK(max_k(6553.6) == 0);       // (409.6 tiles: still one period)
  CHECK(max_k(409 * 16.0) == 0);   // (a 409-tile stage: untouched)
  CHECK(max_k(410 * 16.0) == 1);
  CHECK(max_k(820 * 16.0) == 2);
  CHECK(max_k(1e300 * 1e300) == 0);   // (inf)
}

static void test_unwrap() {
  // a normal axis: never changed, whatever the reference
  CHECK(unwrap(100.0, 6000.0, 0) == 100.0);
  CHECK(unwrap(6500.0, 0.0, 0) == 6500.0);
  // walking right over the line and back, reference one frame behind
  for (double x = 6000; x < 14000; x += 7.3) {
    double w = wire(x);
    CHECK(approx(unwrap(w, x - 7.3, 2), x, 0.11));
    CHECK(approx(unwrap(w, x + 7.3, 2), x, 0.11));
  }
  // half a period of lag is still right
  CHECK(approx(unwrap(wire(7000), 7000 - 3000, 2), 7000, 0.11));
  CHECK(approx(unwrap(wire(7000), 7000 + 3000, 2), 7000, 0.11));
  // clamped to the stage's periods: a reference far right never gives a value past the last period
  CHECK(approx(unwrap(wire(100), 50000, 1), 100 + kPeriod, 0.11));
  // k = -1 allowed (a little above the top): -20 px arrives as 6533.6
  CHECK(approx(unwrap(wire(-20), 10, 1), -20, 0.11));
  // a warp from 100 to 6000 inside the first period, no hint: k = -1 is refused (not just under the top)
  CHECK(approx(unwrap(wire(6000), 100, 1), 6000, 0.11));
  // not a wire value (out of [0, period)): left alone
  CHECK(unwrap(7000.0, 7000.0, 2) == 7000.0);
  CHECK(unwrap(-5.0, 0.0, 2) == -5.0);
}

static void test_pack_y() {
  uint32_t r7, r8;
  for (double y : {0.0, 1.0, 6553.6, 9000.4, 32767.0, -40.0}) {
    pack_y(y, &r7, &r8);
    CHECK(r7 <= 0xFF && r8 <= 0xFF);
    CHECK(approx(unpack_y(r7, r8), std::round(y), 0.5));
  }
  pack_y(1e9, &r7, &r8);
  CHECK(unpack_y(r7, r8) == 32767.0);
}

static void test_want_send() {
  TxState s{};
  CHECK(!want_send(s, 100, 100, 99, 100));      // (first period, nothing sent: nothing)
  CHECK(want_send(s, 6000, 100, 100, 100));     // (a warp inside the first period, nothing sent yet: a hint)
  CHECK(want_send(s, 7000, 100, 6990, 100));    // (past the first period: the first hint)
  s = {true, 7000, 100, 1, 0, 0};
  CHECK(!want_send(s, 7010, 100, 7000, 100));
  s.frames = kRefreshFrames;
  CHECK(want_send(s, 7010, 100, 7000, 100));    // (the refresh)
  s.frames = 0;
  CHECK(want_send(s, 6500, 100, 6560, 100));    // (walked back over the line)
  s = {true, 6500, 100, 0, 0, 0};
  CHECK(!want_send(s, 6510, 100, 6500, 100));   // (back in the first period: quiet)
  CHECK(want_send(s, 1000, 100, 6000, 100));    // (a warp inside the first period)
  s.frames = kRefreshFrames;
  CHECK(want_send(s, 6510, 100, 6500, 100));    // (the refresh goes on in the first period: a lost hint is mended)
  CHECK(want_send(s, 6500, 7000, 6500, 6990));  // (y over the line)
}

static void test_table() {
  for (auto& r : g_rx) r.member = 0, r.player = 0, r.hint = 0;
  note(3, 0x40001000);
  note(5, 0x40002000);
  CHECK(player_of_member(3) == 0x40001000);
  CHECK(player_of_member(5) == 0x40002000);
  CHECK(rx_of(0x40002000) != nullptr);
  rx_of(0x40002000)->hint = 0x40002000;
  note(5, 0x40003000);   // (a new stage's copy)
  CHECK(player_of_member(5) == 0x40003000);
  CHECK(rx_of(0x40002000) == nullptr);
  CHECK(player_of_member(9) == 0 && rx_of(0) == nullptr);
  note(0, 0x40004000);   // (member 0 is no member)
  CHECK(rx_of(0x40004000) == nullptr);
  for (uint32_t m = 10; m < 30; m++) note(m, 0x41000000 + m);   // (a full table drops the rest quietly)
  CHECK(player_of_member(5) == 0x40003000);
}

// A remote copy across a whole walk and a warp, as features.h's replay does it: the copy's position is the reference,
// a hint replaces it once
static void test_walk_and_warp() {
  double copy = 100;   // the remote copy's +2260
  for (double x = 100; x <= 12000; x += 9) copy = unwrap(wire(x), copy, 1);
  CHECK(approx(copy, 11998, 0.2));
  // a warp from 11998 to 200 with no hint: continuity picks the wrong period
  double bad = unwrap(wire(200), copy, 1);
  CHECK(approx(bad, 200 + kPeriod, 0.2));
  // with the hint (exact x) the next record is right
  double hinted = unwrap(wire(200), 200.0, 1);
  CHECK(approx(hinted, 200, 0.2));
}

// The host's boss and enemy commands (B-online-wide-map-host-points): features.h's site hooks unwrap only the fields
// the game's function changed, against the object's own position before the call
static uint32_t bits(float f) {
  uint32_t u;
  std::memcpy(&u, &f, 4);
  return u;
}
static void test_commands() {
  double v;
  // an enemy at x 7000 (period 1): the host's point 7100 arrives as 546.4 and is moved back
  float w = (float)wire(7100), old = 6990.f;
  CHECK(fix_written(bits(old), bits(w), w, 7000, 1, &v) && approx(v, 7100, 0.11));
  // a field the call left alone stays as it is, even a wire-looking value far from the enemy
  CHECK(!fix_written(bits(w), bits(w), w, 7000, 1, &v) && v == (double)w);
  // a normal axis (kmax 0), and a true point in period 0 near the enemy: nothing to fix
  CHECK(!fix_written(bits(old), bits(w), w, 7000, 0, &v) && v == (double)w);
  CHECK(!fix_written(bits(old), bits(300.f), 300.f, 250, 1, &v) && v == 300.0);
  // a value past one period the game wrote itself (not off the wire): left as it is
  CHECK(!fix_written(bits(old), bits(7100.f), 7100.f, 7000, 1, &v) && v == 7100.0);
  // y on a tall stage: an enemy at y 6600; 6450 stays in period 0, 6700 comes back from 146.4
  CHECK(!fix_written(bits(1.f), bits((float)wire(6450)), (float)wire(6450), 6600, 1, &v));
  CHECK(fix_written(bits(1.f), bits((float)wire(6700)), (float)wire(6700), 6600, 1, &v) && approx(v, 6700, 0.11));
  // a boss target up to just under half a period away, either side, in any period of a 3-period stage
  for (double boss = 50; boss < 3 * kPeriod - 50; boss += 377.7)
    for (double d = -3200; d <= 3200; d += 400) {
      double t = boss + d;
      if (t < 0 || t >= 3 * kPeriod) continue;
      float tw = (float)wire(t);
      fix_written(bits(-5.f), bits(tw), tw, boss, 2, &v);
      CHECK(approx(v, t, 0.11));
    }
  // Shanoa's magnet (PAMA +56/+60) unwrapped against the player: her held magnet near a player at 7000, and the
  // default -1 of the others (6552.6 on the wire) back to -1 near the left edge
  CHECK(approx(unwrap(wire(7030), 7000, 1), 7030, 0.11));
  CHECK(approx(unwrap(wire(-1.0 + kPeriod), 100, 1), -1, 0.11));
  // the "point - own position" Dracula's forms store (Site.diff_to) follows the fixed point
  double fixed = unwrap(wire(7100), 7000, 1);
  CHECK(approx(fixed - 7000, 100, 0.11));
}

// widemap::pair: a point as two float words in one register (x high, y low), each axis unwrapped against its reference
static uint64_t fpair(float x, float y) {
  uint32_t ux, uy;
  std::memcpy(&ux, &x, 4);
  std::memcpy(&uy, &y, 4);
  return uint64_t(ux) << 32 | uy;
}
static float pf(uint64_t xy, int hi) {
  uint32_t u = hi ? uint32_t(xy >> 32) : uint32_t(xy);
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}
static void test_pair() {
  // x wrapped (a spot 100 px right of a boss at 7000 comes off the wire as 546.4), y in period 0: x back, y's bits kept
  uint64_t in = fpair((float)wire(7100), 300.f), o = pair(in, 7000, 340, 1, 1);
  CHECK(approx(pf(o, 1), 7100, 0.11) && (uint32_t)o == (uint32_t)in);
  // y wrapped, x in period 0: y back, x's bits kept
  in = fpair(300.f, (float)wire(7100));
  o = pair(in, 340, 7000, 1, 1);
  CHECK(approx(pf(o, 0), 7100, 0.11) && (uint32_t)(o >> 32) == (uint32_t)(in >> 32));
  // both wrapped
  in = fpair((float)wire(7100), (float)wire(13700));
  o = pair(in, 7000, 13600, 2, 2);
  CHECK(approx(pf(o, 1), 7100, 0.11) && approx(pf(o, 0), 13700, 0.11));
  // the -1 period: a point just above / left of the stage (6552.6 on the wire) near the edge
  in = fpair((float)wire(-1.0 + kPeriod), (float)wire(-1.0 + kPeriod));
  o = pair(in, 100, 100, 1, 1);
  CHECK(approx(pf(o, 1), -1, 0.11) && approx(pf(o, 0), -1, 0.11));
  // kx = 0 / ky = 0: that axis keeps its bits, the other still unwrapped
  in = fpair((float)wire(7100), (float)wire(7100));
  o = pair(in, 7000, 7000, 0, 1);
  CHECK((uint32_t)(o >> 32) == (uint32_t)(in >> 32) && approx(pf(o, 0), 7100, 0.11));
  o = pair(in, 7000, 7000, 1, 0);
  CHECK((uint32_t)o == (uint32_t)in && approx(pf(o, 1), 7100, 0.11));
  CHECK(pair(in, 7000, 7000, 0, 0) == in);
  // nothing to change (near its reference in period 0, non-finite reference): the very same register
  in = fpair(300.f, 200.f);
  CHECK(pair(in, 310, 190, 2, 2) == in);
  CHECK(pair(in, std::nan(""), std::nan(""), 2, 2) == in);
  // a NaN / out of range word is left as it is
  in = fpair(std::nanf(""), -500.f);
  CHECK(pair(in, 7000, 7000, 2, 2) == in);
}

int main() {
  test_pair();
  test_commands();
  test_max_k();
  test_unwrap();
  test_pack_y();
  test_want_send();
  test_table();
  test_walk_and_warp();
  std::printf("test_widemap: %d checks, %d failed\n", g_n, g_fail);
  return g_fail ? 1 : 0;
}
