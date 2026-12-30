// Beside its own AI, the states of a class's own attack or leap that end only where it gets to (hodexe::OwnTrip): the
// AI's move and jump wait there (ExeHost::own_trip). Built and run by owntrip_test.py. Aliorumnas' wind-up and the
// Witch's flight as their code flies them, beside a script that says `velocity 0, 0` for good (what their presets said
// until 2026-12-24: without the wait both stay in the state for ever), then the rule's edges.
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <vector>
#include "hodai_exe.h"
using namespace hodexe;

static std::vector<uint8_t> mem(0x20000);
static bool g_ok = true;
static bool ok_fn(uint8_t*, uint32_t a, uint32_t n, uint32_t) { return a + n <= mem.size() && (g_ok || a < 0x1000 + 0xF000); }
static int fails = 0;
static void expect(bool ok, const char* what, double got) {
  if (!ok) std::printf("FAIL %s: %g\n", what, got), fails++;
}

int main() {
  // state a: velocity 0, 0; wait 100 (a script's compiled form, given by owntrip_test.py)
  static const uint8_t blob[] = {
#include "owntrip_blob.inc"
  };
  hodai::Program prg;
  if (!prg.load(blob, sizeof blob)) return std::printf("FAIL program\n"), 1;
  uint8_t* b = mem.data();
  const uint32_t o = 0x1000;
  ClassInfo ci;
  ci.collides = false;
  Enemy e;
  Services sv;
  sv.ok = ok_fn;
  const auto fresh = [&] {
    std::fill(mem.begin(), mem.end(), uint8_t(0));
    e = Enemy();
    b[o + kActivated] = 1;
    stf(b, o + kPosX, 400), stf(b, o + kPosY, 200);
    stf(b, o + kHp, 40);
  };
  const auto move = [&] {
    stf(b, o + kPosX, ldf(b, o + kPosX) + ldf(b, o + kVelX) / 60), stf(b, o + kPosY, ldf(b, o + kPosY) + ldf(b, o + kVelY) / 60);
  };

  // Aliorumnas: state 1 starts its attack now and then; 2 flies to its point at up to 1.5 px a frame, within 10 px of it
  // goes on; 3 casts for a second
  {
    static const OwnTrip trip{.state_off = 0xF470, .states = 1u << 2};
    for (const bool with : {true, false}) {
      fresh();
      sv.own_trip = with ? &trip : nullptr;
      int attacks = 0, stay = 0, longest = 0, t = 0;
      float speed = 0, tx = 0, ty = 0;
      const auto own = [&] {
        const uint32_t s = ld32(b, o + 0xF470);
        stay = s == 2 ? stay + 1 : 0, longest = stay > longest ? stay : longest;
        if (s < 2) {
          stf(b, o + kVelX, 0), stf(b, o + kVelY, 0);
          if (++t > 80) {
            const float side = attacks & 1 ? -100.f : 100.f;   // (the player walks from one side to the other)
            st32(b, o + 0xF470, 2), tx = 400 + side, ty = 210, speed = 0, t = 0;
          }
        } else if (s == 2) {
          const float dx = tx - ldf(b, o + kPosX), dy = ty - ldf(b, o + kPosY), d = std::sqrt(dx * dx + dy * dy);
          speed = std::fmin(speed + 0.05f, 1.5f);
          stf(b, o + kVelX, dx / d * speed * 60), stf(b, o + kVelY, dy / d * 1.5f * 60);
          if (d < 10) st32(b, o + 0xF470, 3), attacks++, t = 0;
        } else {
          stf(b, o + kVelX, 0), stf(b, o + kVelY, 0);
          if (++t > 60) st32(b, o + 0xF470, 1), t = 0;
        }
      };
      for (int f = 0; f < 60 * 60; f++) think(nullptr, b, o, 1.0 / 60, MODE_EXTEND, prg, e, sv, ci, own), move();
      if (with) expect(attacks >= 10, "Aliorumnas attacks on", attacks), expect(longest < 60 * 4, "its longest wind-up, frames", longest);
      else expect(attacks == 0, "without the wait it stays in its wind-up (the model is the game's)", attacks);
    }
  }
  // The Witch: states 1 and 3 fly at 80 to 120 px/s to within 24 px of a spot picked once
  {
    static const OwnTrip trip{.state_off = 0xF3A4, .states = 1u << 1 | 1u << 3};
    for (const uint32_t state : {1u, 3u}) {
      fresh();
      sv.own_trip = &trip;
      st32(b, o + 0xF3A4, state);
      float v = 80;
      int took = 0;
      const auto own = [&] {
        if (ld32(b, o + 0xF3A4) == 0) return stf(b, o + kVelX, 0), stf(b, o + kVelY, 0);
        const float dx = 640 - ldf(b, o + kPosX), dy = 160 - ldf(b, o + kPosY), d = std::sqrt(dx * dx + dy * dy);
        v = std::fmin(v + 80 / 60.f, 120.f);
        stf(b, o + kVelX, dx / d * v), stf(b, o + kVelY, dy / d * v), took++;
        if (d < 24) st32(b, o + 0xF3A4, 0);
      };
      for (int f = 0; f < 60 * 10; f++) think(nullptr, b, o, 1.0 / 60, MODE_EXTEND, prg, e, sv, ci, own), move();
      expect(ld32(b, o + 0xF3A4) == 0 && took < 60 * 4, "the Witch's flight ends, frames", took);
    }
  }
  // The Witch with her ready-made AI (attack own left out: the services have none), her own AI deciding each second beside
  // it, the player pacing: she stays with the player. With the script from before, whose own flight ends only near its spot,
  // she is moved off it by hers and leaves the level (the check that this model shows it)
  {
    static const uint8_t now[] = {
#include "owntrip_witch.inc"
    }, before[] = {
#include "owntrip_witch_old.inc"
    };
    static const OwnTrip trip{.state_off = 0xF3A4, .states = 1u << 1 | 1u << 3};
    int lost[2] = {}, flights = 0;
    for (int k = 0; k < 2; k++) {
      hodai::Program witch;
      if (!witch.load(k ? before : now, k ? sizeof before : sizeof now)) return std::printf("FAIL the Witch's program\n"), 1;
      for (uint32_t run = 0; run < 60; run++) {
        fresh();
        st32(b, o + kHandle, 0x100 + run);
        sv.own_trip = &trip;
        uint32_t rnd = run * 7919 + 1;
        const auto r01 = [&] { return ((rnd = rnd * 1103515245u + 12345u) >> 8 & 0xFFFF) / 65536.0; };
        double px = 480, dir = 90, clock = r01();
        float ux = 0, uy = 0, sx = 0, sy = 0, v = 0;
        bool glide = false;
        const auto own = [&] {
          if (ld32(b, o + 0xF3A4) == 0) {
            stf(b, o + kVelX, 0), stf(b, o + kVelY, 0);
            if ((clock -= 1.0 / 60) > 0) return;
            clock = 1;
            const double dx = px - ldf(b, o + kPosX), dy = 260 - ldf(b, o + kPosY);
            if (std::hypot(dx, dy) >= 320) return;
            sx = float(px + (dx < 0 ? -1 : 1) * (24 + 36 * r01())), sy = float(260 - 12 - 36 * r01());
            ux = sx - ldf(b, o + kPosX), uy = sy - ldf(b, o + kPosY);
            const float d = std::sqrt(ux * ux + uy * uy);
            ux /= d, uy /= d, v = 80, glide = false;
            st32(b, o + 0xF3A4, r01() < 0.45 ? 3 : 1), flights += !k;
          }
          glide |= std::hypot(sx - ldf(b, o + kPosX), sy - ldf(b, o + kPosY)) < 24;
          v = glide ? v - 2 : std::fmin(v + 80 / 60.f, 120.f);
          if (v <= 0) v = 0, clock = 1, st32(b, o + 0xF3A4, 0);
          stf(b, o + kVelX, ux * v), stf(b, o + kVelY, uy * v);
        };
        for (int f = 0; f < 60 * 120; f++) {
          px += dir / 60;
          if (px > 630 || px < 330) dir = -dir;
          stf(b, o + kTgtX, float(px)), stf(b, o + kTgtY, 260);
          stf(b, o + kFacing, px < ldf(b, o + kPosX) ? -1.f : 1.f);   // (it has no sprite: always turned to the player)
          think(nullptr, b, o, 1.0 / 60, MODE_EXTEND, witch, e, sv, ci, own), move();
        }
        lost[k] += std::hypot(px - ldf(b, o + kPosX), 260 - ldf(b, o + kPosY)) > 600;
      }
    }
    expect(lost[0] == 0, "the Witch leaves the level, runs of 60", lost[0]);
    expect(lost[1] > 0, "with the script from before she does (the model shows it)", lost[1]);
    expect(flights > 60 * 10, "her own flights, 60 runs", flights);
  }
  // A brake that reads its speed back from the object (the demons, the Mimic) beside a steady move: it ends
  {
    hodai::Program walk;
    static const uint8_t steady[] = {
#include "owntrip_walk.inc"
    };
    if (!walk.load(steady, sizeof steady)) return std::printf("FAIL the steady move\n"), 1;
    static const OwnTrip trip{.state_off = 0xF430, .at = {1000, 1001, 1002, 1003}};
    fresh();
    sv.own_trip = &trip;
    st32(b, o + 0xF430, 1003), stf(b, o + kVelX, 200);
    for (int f = 0; f < 120; f++)
      think(nullptr, b, o, 1.0 / 60, MODE_EXTEND, walk, e, sv, ci, [&] {
        const float v = ldf(b, o + kVelX);
        if (ld32(b, o + 0xF430) == 1003) stf(b, o + kVelX, v * 0.9f), v < 10 ? st32(b, o + 0xF430, 5) : void();
      });
    expect(ld32(b, o + 0xF430) == 5 && ldf(b, o + kVelX) == 60, "the brake ends, then the script's move, px/s", ldf(b, o + kVelX));
    // the Fleaman's hop: sideways the script's, up and down its own
    static const OwnTrip hop{.vertical = true, .state_off = 0xF3A4, .states = 1u << 2, .sub_off = 0xF3B8, .subs = 1u << 2};
    for (const hodai::Program* p : {&walk, &prg}) {
      fresh();
      sv.own_trip = &hop;
      st32(b, o + 0xF3A4, 2), st32(b, o + 0xF3B8, 2);
      think(nullptr, b, o, 1.0 / 60, MODE_EXTEND, *p, e, sv, ci, [&] { stf(b, o + kVelX, -100), stf(b, o + kVelY, -300); });
      expect(ldf(b, o + kVelX) == (p == &walk ? 60 : 0), "its hop goes the script's way", ldf(b, o + kVelX));
      expect(ldf(b, o + kVelY) == -300, "its hop's height is its own", ldf(b, o + kVelY));
    }
  }
  // the rule's edges: one think with the class's own velocity (90, -30) in a state
  const auto left = [&](const OwnTrip& t, uint32_t state, uint32_t sub, int mode = MODE_EXTEND) {
    fresh();
    sv.own_trip = &t;
    st32(b, o + 0xF3A4, state), st32(b, o + 0xF3B8, sub);
    think(nullptr, b, o, 1.0 / 60, mode, prg, e, sv, ci, [&] { stf(b, o + kVelX, 90), stf(b, o + kVelY, -30); });
    return std::fabs(ldf(b, o + kVelX)) + std::fabs(ldf(b, o + kVelY));
  };
  const OwnTrip whole{.state_off = 0xF3A4, .states = 1u << 5};
  expect(left(whole, 5, 0) == 120, "in the state its own speed stays", left(whole, 5, 0));
  expect(left(whole, 4, 0) == 0, "in another the script's counts", left(whole, 4, 0));
  expect(left(whole, 5 + 32, 0) == 0, "a state past 31 is none of them", left(whole, 37, 0));
  expect(left(whole, 5, 0, MODE_REPLACE) == 0, "only my AI: the script's", left(whole, 5, 0, MODE_REPLACE));
  const OwnTrip part{.state_off = 0xF3A4, .states = 1u << 2 | 1u << 4, .sub_off = 0xF3B8, .subs = 1u << 2};
  expect(left(part, 4, 2) == 120, "in the sub-state", left(part, 4, 2));
  expect(left(part, 4, 1) == 0, "in another sub-state", left(part, 4, 1));
  expect(left(part, 3, 2) == 0, "in another state's sub-state", left(part, 3, 2));
  const OwnTrip handler{.state_off = 0xF3A4, .at = {0x8231E478u, 0x8231EB50u}};
  expect(left(handler, 0x8231EB50u, 0) == 120, "a handler's address", left(handler, 0x8231EB50u, 0));
  expect(left(handler, 0x8231E1B8u, 0) == 0, "another handler", left(handler, 0x8231E1B8u, 0));
  expect(left(handler, 0, 0) == 0, "no handler", left(handler, 0, 0));
  g_ok = false;
  expect(left(whole, 5, 0) == 0, "a state that can't be read", left(whole, 5, 0));
  std::printf(fails ? "%d failed\n" : "owntrip: all ok\n", fails);
  return fails != 0;
}
