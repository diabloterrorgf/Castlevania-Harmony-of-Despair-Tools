// drapick.h: Dracula copies' 2nd-form move pick and 3rd-form brain slide, made again for the copy's own room
// (T-proxy-dra2-pick, T-proxy-dra3-brain-slide). Both test the boss's x against the stock room's centre 320 (vector
// 821F90C0) and the 2nd form's band 200 / 450 (821D7AA4, 82103C28): words other code reads too, so they stay stock
// (roomscope's rule) and the decision is worked out again with the copy's room centre mc (copy the engine) [code,
// 2026-12-07, wrexxial recomp]:
//
// The 2nd form's pick 822808F8(obj, d) (its decision 8227E198, sub-state +0xF3B0 == 2, run from vt+0x6C 8227AB30;
// d = |target - position|; r = (825C08C8(0, 10000, [obj+4]) % 10)):
//   - 200 < x < 450 and |x - 320| < 32: one roll, r 0-6 -> 5, 7 -> 6, 8-9 -> 3;
//   - 200 < x < 450, else (m = |x - 320|): R / L = room to the right / left wall (the game's ray 823C37D0 from
//     (x, y - 64), 2048 when nothing is hit). Facing right (+0x78 > 0) and R > L: roll; m < 64: 0-1 -> 5, 2-4 -> 6,
//     5-7 -> 3, 8-9 -> 1; m >= 64: 0-2 -> 6, 3-5 -> 3, 6-9 -> 1. Facing left (+0x78 < 0) and R < L: roll; m < 64:
//     0-1 -> 5, 2-4 -> 3, 5-7 -> 6, 8-9 -> 1; m >= 64: 0-2 -> 3, 3-5 -> 6, 6-9 -> 1. Else 4 (no roll);
//   - else (near a side): roll; d > 192: 0-2 -> 3, 3-5 -> 6, 6-9 -> 4; 128 < d <= 192: 0-4 -> 1, 5-9 -> 4; else 4;
//   - history: count +0xF4AC, picks +0xF4B0 / +0xF4B4. A count >= 2 becomes 1 with +0xF4B0 = +0xF4B4; the raw pick
//     goes to +0xF4B0 + 4 * count, count + 1; with two kept and both equal: roll; a 3 becomes 6 (0-4), 4 (5-7), 1 (8-9),
//     a 6 becomes 3 (0-4), 4 (5-7), 1 (8-9) (the history keeps the raw pick).
// Its caller then runs 82279FF0(obj, pick, 1.0, 0) (offline: +0xF3A4 = pick, +0xF3A8 = 0, +0xF3C8 = 0.0,
// +0xF3AC = -1 when the pick differs from the state) and +0xF3B0 = 0, +0xF3E4 = 0.0.
// The proxy (dra2_vt6c) lets the game's call run; when the pick ran in it (the state was 0 and the sub-state 2, now 0
// with a new state 1..6) and the copy's band (x mapped by mc - 320) differs from the stock one, it puts the state and
// history back and runs the pick again with the copy's band (the rolls from the game's random, the rays and d from the
// game's own functions), then 82279FF0 with the new pick. Same band: the game's pick stands (its line tests probe the
// world at his real x, so they are the copy's own already).
//
// The 3rd form's brain 82285360 (run first in its think 82284478 when byte +0xF664 is set, offline or host), mode 1
// (sub-state +0xF3B0 == 1, state +0xF3A4 != 0): timer +0xF3B8 += dt; [obj+44] == 0: sub 0, done. |x - 320| > 64: sub 0,
// timer 0.0, the same two rays, 82281D60(obj, R < L ? 5 : 4, 1.0, 0) (a slide; offline it sets +0xF3A4 and the state
// starts in the same think). Then d = |(+0x60 point) - position|: sub 2 when d < 128, else 0. Only the brain touches
// +0xF3B0 among DRA3's functions (and its constructor 82281580). The slide starts in the same think, so when the copy's
// decision (|x - mc| > 64) differs from the stock one the proxy runs mode 1 itself before the think, with mc, and parks
// the sub-state at 3 for the call (the brain returns at once for sub >= 3); after the call the sub-state it worked out
// goes back (if the call left the 3). Pure logic here; the proxy passes the game calls in. Tested by
// tests/harness/test_drapick.cpp.
#pragma once

#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>

namespace drapk {

constexpr float kStockMid = 320.0f, kBandLo = 200.0f, kBandHi = 450.0f;
// 2nd form fields
constexpr uint32_t kX = 0x58, kY = 0x5C, kFacing = 0x78, kState = 0xF3A4, kStep = 0xF3A8, kSub = 0xF3B0,
                   kCount = 0xF4AC, kHist = 0xF4B0;
// 3rd form fields
constexpr uint32_t kBrainOn = 0xF664, kBrainTimer = 0xF3B8, kPoint = 0x60, kAlive = 44;
constexpr uint32_t kParked = 3;   // (a brain sub-state it returns on at once)

inline uint32_t ld32(const uint8_t* b, uint32_t a) {
  uint32_t v;
  memcpy(&v, b + a, 4);
  return _byteswap_ulong(v);
}
inline void st32(uint8_t* b, uint32_t a, uint32_t v) {
  v = _byteswap_ulong(v);
  memcpy(b + a, &v, 4);
}
inline float ldf(const uint8_t* b, uint32_t a) {
  const uint32_t v = ld32(b, a);
  float f;
  memcpy(&f, &v, 4);
  return f;
}
inline void stf(uint8_t* b, uint32_t a, float f) {
  uint32_t v;
  memcpy(&v, &f, 4);
  st32(b, a, v);
}

// ---- 2nd form
enum class Band { mid, inner, side };
// The band of x for a room centred on mc (the stock one: mc 320)
inline Band band(float x, float mc) {
  const float s = x - (mc - kStockMid);
  if (!(s > kBandLo && s < kBandHi)) return Band::side;   // (also NaN)
  return std::fabs(s - kStockMid) < 32.0f ? Band::mid : Band::inner;
}

// The raw pick (before the no-repeat rule). roll() answers the game's r (0..9) and is called exactly where the game
// rolls; rays(&R, &L) gives the room to each wall (only for the inner band, where the game probes); d: the distance.
template <class Roll, class Rays>
inline uint32_t pick_raw(Band bd, float m, float facing, float d, Roll&& roll, Rays&& rays) {
  if (bd == Band::mid) {
    const uint32_t r = roll();
    return r < 7 ? 5 : r < 8 ? 6 : 3;
  }
  if (bd == Band::inner) {
    float R = 2048.0f, L = 2048.0f;
    rays(&R, &L);
    if (facing > 0.0f && R > L) {
      const uint32_t r = roll();
      if (m < 64.0f) return r < 2 ? 5 : r < 5 ? 6 : r < 8 ? 3 : 1;
      return r < 3 ? 6 : r < 6 ? 3 : 1;
    }
    if (facing < 0.0f && R < L) {
      const uint32_t r = roll();
      if (m < 64.0f) return r < 2 ? 5 : r < 5 ? 3 : r < 8 ? 6 : 1;
      return r < 3 ? 3 : r < 6 ? 6 : 1;
    }
    return 4;
  }
  const uint32_t r = roll();
  if (d > 192.0f) return r < 3 ? 3 : r < 6 ? 6 : 4;
  if (d > 128.0f) return r < 5 ? 1 : 4;
  return 4;
}

// The history and the no-repeat rule, as the pick runs them on the object (count +0xF4AC, picks +0xF4B0)
template <class Roll>
inline uint32_t keep(uint8_t* b, uint32_t obj, uint32_t p, Roll&& roll) {
  uint32_t c = ld32(b, obj + kCount);
  if (c >= 2) {
    c = 1;
    st32(b, obj + kCount, 1);
    st32(b, obj + kHist, ld32(b, obj + kHist + 4));
  }
  st32(b, obj + kHist + 4 * c, p);
  st32(b, obj + kCount, ++c);
  if (c < 2 || ld32(b, obj + kHist) != ld32(b, obj + kHist + 4)) return p;
  const uint32_t r = roll();
  if (p == 3) return r < 5 ? 6 : r < 8 ? 4 : 1;
  if (p == 6) return r < 5 ? 3 : r < 8 ? 4 : 1;
  return p;
}

struct PickSnap { uint32_t state = 0, sub = 0, count = 0, h0 = 0, h1 = 0; };
inline PickSnap pick_snap(const uint8_t* b, uint32_t obj) {
  return {ld32(b, obj + kState), ld32(b, obj + kSub), ld32(b, obj + kCount), ld32(b, obj + kHist),
          ld32(b, obj + kHist + 4)};
}
// The pick ran in this call: the decision's step 2 (state 0, sub 2) left sub 0 and a picked state with step 0 (state
// 5 runs its step 0 in the same vt+0x6C, 8227D348 from 8227B184: animation 7 and step 1; the setter's state change
// then starts the copy's state over it)
inline bool pick_ran(const PickSnap& before, const uint8_t* b, uint32_t obj) {
  const uint32_t st = ld32(b, obj + kState), step = ld32(b, obj + kStep);
  return before.state == 0 && before.sub == 2 && ld32(b, obj + kSub) == 0 && st >= 1 && st <= 6 &&
         (step == 0 || (st == 5 && step == 1)) && before.count <= 2;
}
// The copy's pick is needed: its band differs from the band the game used (stock: centre 320), or both are the inner
// band and the 64 px test (m = |x - centre|) differs
inline bool pick_redo(float x, float mc) {
  if (!std::isfinite(x) || !std::isfinite(mc) || mc == kStockMid) return false;
  const Band mine = band(x, mc), stock = band(x, kStockMid);
  if (mine != stock) return true;
  return mine == Band::inner && (std::fabs(x - mc) < 64.0f) != (std::fabs(x - kStockMid) < 64.0f);
}
// Puts the history the game's pick wrote back to what it was before the call; state 0 again (the setter then runs
// with the copy's pick)
inline void pick_undo(uint8_t* b, uint32_t obj, const PickSnap& before) {
  st32(b, obj + kCount, before.count);
  st32(b, obj + kHist, before.h0);
  st32(b, obj + kHist + 4, before.h1);
  st32(b, obj + kState, before.state);
}

// ---- 3rd form's brain, mode 1
struct BrainPlan { bool run = false, slide = false; };
// Before the think: mode 1 will run (brain on, state != 0, sub 1, [obj+44] set) and the copy's slide decision differs
inline BrainPlan brain_plan(const uint8_t* b, uint32_t obj, float mc) {
  BrainPlan p;
  const float x = ldf(b, obj + kX);
  if (!b[obj + kBrainOn] || ld32(b, obj + kState) == 0 || ld32(b, obj + kSub) != 1 || ld32(b, obj + kAlive) == 0 ||
      !std::isfinite(x) || !std::isfinite(mc) || mc == kStockMid)
    return p;
  const bool stock = std::fabs(x - kStockMid) > 64.0f, mine = std::fabs(x - mc) > 64.0f;
  p.run = stock != mine;
  p.slide = mine;
  return p;
}
// Mode 1 with the copy's decision (the game's steps): rays(&R, &L) and slide(state) are the game's calls. Answers the
// sub-state the brain would leave (0 or 2); the caller parks the sub-state at kParked for the think and puts this back.
template <class Rays, class Slide>
inline uint32_t brain_run(uint8_t* b, uint32_t obj, const BrainPlan& p, float dt, float zero, Rays&& rays,
                          Slide&& slide) {
  stf(b, obj + kBrainTimer, ldf(b, obj + kBrainTimer) + dt);
  if (p.slide) {
    stf(b, obj + kBrainTimer, zero);
    float R = 2048.0f, L = 2048.0f;
    rays(&R, &L);
    slide(R < L ? 5u : 4u);
  }
  const float dx = ldf(b, obj + kPoint) - ldf(b, obj + kX), dy = ldf(b, obj + kPoint + 4) - ldf(b, obj + kY);
  return std::sqrt(dx * dx + dy * dy) < 128.0f ? 2u : 0u;
}

// The bcx install gives a Dracula form our vtable copy (thunks on its update) when the form has room words to map, or
// work to redo after the game's call: DRA3's walk, x1dr01's pick. A form with none keeps the stock vtable
// (B-proxy-dra2-pick-unhooked: the pick's form has no room words, so the install skipped it and dra2_pick never ran).
constexpr bool form_hooked(int room_words, bool walk, bool pick) { return room_words > 0 || walk || pick; }

}  // namespace drapk
