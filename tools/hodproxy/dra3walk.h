// dra3walk.h: Dracula copies' 3rd form (DRA3) walks to its own room's centre before its big attacks
// (T-proxy-boss-copy-lost-room-words, first item). DRA3's states 7 (82286FB8) and 8 (82287360), run from its think,
// and 10 (82287A58), run from vt+0x6C, start with the same two steps (step word +0xF3A8) [code, 2026-12-07]:
//   - step 0: byte +0xF720 = 0; velocity (+0x80, +0x84) = (320 - x, [821F8AD0]) with x = +0x58; step 1.
//   - step 1: when |x - 320| < 8 (821C0328): +0x80 = 0.0 (821030C4); if byte +0xF720 is 0, it becomes 1 and
//     8228D3D0(obj, obj + 0x58, -, K, &int -1, f1 F) runs (state 7: K 4, F 1.0 at 82102FDC; 8: K 0, F 1.0; 10: K 2,
//     F 5.0 at 821D8700); state 7 only: when byte [82223348() + 4036] is set (Hard mode), byte +0xF737 = 1; then
//     step 2 and float +0xF6D8 = 0.0.
// 320 (the vector 821F90C0) is read by other code too (823BBD48), so it stays stock (roomscope's rule). After the
// game's call this does the same steps for the copy's room centre mc instead (copy the engine):
//   - the walk started in this call (the step went to 1): +0x80 += mc - 320, so the velocity is mc - x;
//   - the step stayed at 1 in the same state and |x - mc| < 8: the arrival branch, with the game's own constants and
//     its function 8228D3D0 (a callback here).
// A copy whose room centre is 320 needs nothing (the stock steps are its own). Pure logic on guest memory (big-endian
// words); the proxy passes the game calls in. Used by hodproxy.cpp (dra3_think / dra3_vt6c); tested by
// tests/harness/test_dra3walk.cpp.
#pragma once

#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>

namespace dra3w {

constexpr uint32_t kX = 0x58, kVx = 0x80, kState = 0xF3A4, kStep = 0xF3A8, kOnce = 0xF720, kHard = 0xF737,
                   kTimer = 0xF6D8;
constexpr float kStockX = 320.0f, kNear = 8.0f;
// The game's constants (read from the exe by the caller: 821030C4 0.0, 82102FDC 1.0, 821D8700 5.0)
struct Consts { float zero, one, five; };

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

// The walk states each entry runs: the think (7, 8), vt+0x6C (10)
inline bool walk_state(bool think, uint32_t st) { return think ? (st == 7 || st == 8) : st == 10; }

struct Snap { uint32_t state = 0, step = 0; };
inline Snap snap(const uint8_t* b, uint32_t obj) { return {ld32(b, obj + kState), ld32(b, obj + kStep)}; }

enum class Act { none, start, arrive };
// What the copy needs after the game's call (before: the state and step at the call's start; mc: the copy's room
// centre x; x: its position now)
inline Act decide(bool think, const Snap& before, const Snap& now, float x, float mc) {
  if (!std::isfinite(mc) || !std::isfinite(x) || mc == kStockX || !walk_state(think, now.state) || now.step != 1)
    return Act::none;
  if (before.state == now.state && before.step == 1)   // (a walk going on: the stock arrival test missed)
    return std::fabs(x - mc) < kNear ? Act::arrive : Act::none;
  return Act::start;   // (step 0 ran in this call)
}

// The walk's start: the velocity toward mc instead of 320
inline void start(uint8_t* b, uint32_t obj, float mc) { stf(b, obj + kVx, ldf(b, obj + kVx) + (mc - kStockX)); }

// The arrival branch of the state now running, as the game runs it. walk(K, F) calls 8228D3D0 (obj, obj + 0x58, K,
// &-1, f1 F); hard() answers byte [82223348() + 4036] (state 7 only). Answers false when walk() failed (no stack room:
// the step and the once byte are still set, as the game would have).
template <class Walk, class Hard>
inline bool arrive(uint8_t* b, uint32_t obj, const Consts& c, Walk&& walk, Hard&& hard) {
  const uint32_t st = ld32(b, obj + kState);
  stf(b, obj + kVx, c.zero);
  bool ok = true;
  if (!b[obj + kOnce]) {
    b[obj + kOnce] = 1;
    ok = st == 7 ? walk(4, c.one) : st == 8 ? walk(0, c.one) : walk(2, c.five);
  }
  if (st == 7 && hard()) b[obj + kHard] = 1;
  st32(b, obj + kStep, 2);
  stf(b, obj + kTimer, c.zero);
  return ok;
}

}  // namespace dra3w
