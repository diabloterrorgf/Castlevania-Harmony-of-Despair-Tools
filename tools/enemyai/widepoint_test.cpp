// hodgame::wide_unwrap / wide_pair / wide_written (hodai_game.h: a DLC boss clone's unpacked host points on stages over
// 6553.6 px, hodai_engine.cpp HODAI_WIDE_SPOT / HODAI_WIDE_MOVE) agree with the HoD proxy's widemap::unwrap and mend the
// wrapped points of B-online-wide-map-host-points. Run by widepoint_test.py.
#include <cmath>
#include <cstdio>
#include <initializer_list>

#include "hodai_game.h"
#include "../hodproxy/widemap.h"

static int g_fail = 0;
#define CHECK(c)                                                    \
  do {                                                              \
    if (!(c)) {                                                     \
      std::printf("FAIL line %d: %s\n", __LINE__, #c);              \
      g_fail++;                                                     \
    }                                                               \
  } while (0)

// as 8243F648 packs (x in the high half, tenths, & 0xFFFF) and the module unpacks (x 0.1, float)
static uint32_t pack(double x, double y) {
  return uint32_t(int64_t(x * 10) & 0xFFFF) << 16 | uint32_t(int64_t(y * 10) & 0xFFFF);
}
static float unpack_hi(uint32_t w) { return float(double(w >> 16)) * 0.1f; }
static float unpack_lo(uint32_t w) { return float(double(w & 0xFFFF)) * 0.1f; }
static bool near(double a, double b) { return a - b < 0.2 && b - a < 0.2; }

int main() {
  using namespace hodgame;
  // the same rule as the proxy's, on a grid of wire values, references and stage sizes
  for (double ext : {4000.0, 6553.6, 6600.0, 8000.0, 14000.0, 20000.0}) {
    CHECK(wide_max_k(ext) == widemap::max_k(ext));
    const int k = wide_max_k(ext);
    for (double ref = -100; ref < ext + 100; ref += 37.3)
      for (double wire = -1; wire < 6560; wire += 12.7) CHECK(wide_unwrap(wire, ref, k) == widemap::unwrap(wire, ref, k));
  }
  CHECK(wide_max_k(440 * 16.0) == 1 && wide_max_k(409 * 16.0) == 0);
  // wide_pair == the proxy's widemap::pair (the Grim Reaper's sickle spot), bit for bit, over a grid of points, references
  // and axis counts (both axes, the -1 period, NaN and out-of-range words, a reference not finite)
  {
    const float xs[] = {-1.0f, 0.0f, 12.3f, 300.0f, 546.4f, 3200.0f, 6300.0f, 6552.6f, 6553.5f, 7000.0f, -500.0f, 1e30f,
                        std::nanf("")};
    const double refs[] = {-100.0, 0.0, 100.0, 3000.0, 6500.0, 7000.0, 13600.0, 19000.0, 1e300 * 1e300};
    long n = 0;
    for (float x : xs)
      for (float y : xs)
        for (double rx : refs)
          for (double ry : refs)
            for (int kx = 0; kx <= 2; kx++)
              for (int ky = 0; ky <= 2; ky++) {
                const uint64_t xy = uint64_t(wide_bits(x)) << 32 | wide_bits(y);
                n++;
                if (wide_pair(xy, rx, ry, kx, ky) != widemap::pair(xy, rx, ry, kx, ky)) CHECK(false);
              }
    CHECK(n > 100000);
  }

  // the Grim Reaper on a 440-tile stage, at x 7000: a sickle spot 100 px right of it and 40 up (its position + rand)
  {
    const int kx = wide_max_k(440 * 16.0), ky = wide_max_k(60 * 16.0);
    const uint32_t w = pack(7100.0, 300.0);
    const uint64_t r4 = uint64_t(wide_bits(unpack_hi(w))) << 32 | wide_bits(unpack_lo(w));
    CHECK(near(wide_float(uint32_t(r4 >> 32)), 7100.0 - 6553.6));   // (the wrap the bug is about)
    const uint64_t f = wide_pair(r4, 7000.0, 340.0, kx, ky);
    CHECK(near(wide_float(uint32_t(f >> 32)), 7100.0));
    CHECK(uint32_t(f) == uint32_t(r4));                              // (y on a short axis: the very same bits)
    // the same spot on a stage of 400 tiles: nothing changes, bit for bit
    const uint32_t w2 = pack(6400.0, 300.0);
    const uint64_t r2 = uint64_t(wide_bits(unpack_hi(w2))) << 32 | wide_bits(unpack_lo(w2));
    CHECK(wide_pair(r2, 6300.0, 340.0, wide_max_k(400 * 16.0), ky) == r2);
    // a spot left of it in the first period, the boss just past the line: stays in period 0
    const uint32_t w3 = pack(6500.0, 300.0);
    const uint64_t r3 = uint64_t(wide_bits(unpack_hi(w3))) << 32 | wide_bits(unpack_lo(w3));
    CHECK(wide_pair(r3, 6600.0, 340.0, kx, ky) == r3);
  }
  // Decapiclops: a received move's target written to its field; unchanged bits are left alone
  {
    const int kx = wide_max_k(520 * 16.0);
    const uint32_t w = pack(7637.7, 200.0);
    const float x = unpack_hi(w);
    float out = 0;
    CHECK(wide_written(wide_bits(10.0f), wide_bits(x), 7500.0, kx, &out) && near(out, 7637.7));
    CHECK(!wide_written(wide_bits(x), wide_bits(x), 7500.0, kx, &out));    // (no new command this call)
    CHECK(!wide_written(wide_bits(10.0f), wide_bits(x), 7500.0, 0, &out));  // (a stage of one period)
    // a target in the first period near the boss there: kept
    CHECK(!wide_written(wide_bits(10.0f), wide_bits(3000.0f), 3200.0, kx, &out));
    // tall stages: y the same way (a 500-tile-tall stage, the boss at y 7000)
    const int ky = wide_max_k(500 * 16.0);
    CHECK(wide_written(0, wide_bits(unpack_lo(pack(0, 7050.0))), 7000.0, ky, &out) && near(out, 7050.0));
  }
  std::printf(g_fail ? "widepoint_test: %d FAILED\n" : "widepoint_test: all passed\n", g_fail);
  return g_fail ? 1 : 0;
}
