// openhod: the collision world's inner tests in source, without the detours the game's code takes on a PC
// (T-recomp-fork-enemy-speed). With 17,213 enemies in a stage they were 85% of a frame of 1,067 ms (measured
// 2026-12-16: 60 s of samples, HoD Tools work/ch1_speed).
//
//   - Point against solids: every ground and wall probe asks every solid object of its room (823C3FB8) and of room 0,
//     and the rectangle test (825FF700, 825FFA78) passes each number through memory and switches the processor's
//     rounding flags about ten times. Same numbers here, in plain float arithmetic.
//   - Touch query 823C5098: it made a list of rooms and a queue of box lists on the game's heap for every asking box,
//     under the heap's lock, with every worker waiting for it. Same order of boxes here, without memory.
//
// Nothing is remembered between two calls, no result differs, and no order of tests changes.
#pragma once

#include <atomic>
#include <cstdint>

#include "port_common.h"

namespace hod::solids {

// The behaviour engine's part in its own looks (823C5098 with mask bit 0x40000000; features.h behaviour_look_pass): true:
// the look goes on past this box, whose attack can't hit the request's owner again yet. Null until the engine starts.
extern std::atomic<bool (*)(void* ctx, uint8_t* base, uint32_t request, uint32_t box)> g_look_pass;

// A box touched the request's owner and he refused the hit (result +12): the game tells the box's object nothing. This is told
// instead; it changes nothing of the query (scriptenemy/shot.cpp: a chasing shot at another PC's player). Null: nobody asks.
inline std::atomic<void (*)(uint8_t* base, uint32_t request, uint32_t box)> g_refused_hit{nullptr};

constexpr uint32_t kRect = 1;  // a shape's kind at +4: rectangle (corners at +8 and +16); 2 circle, 3 quad

inline float LF(uint8_t* b, uint32_t a) { return __builtin_bit_cast(float, port::L32(b, a)); }

// A rectangle's edges as the game works them out (825FF700: centre and half size, then 824D3CB8 / 826005E8)
struct Edges {
  float x0, y0, x1, y1;
};

inline Edges EdgesOf(float ax, float ay, float bx, float by) {
  const float cx = (bx + ax) * 0.5f, cy = (by + ay) * 0.5f;
  const float hx = __builtin_fabsf((bx - ax) * 0.5f), hy = __builtin_fabsf((by - ay) * 0.5f);
  return {cx - hx, cy - hy, cx + hx, cy + hy};
}
inline Edges EdgesOf(uint8_t* base, uint32_t shape) {
  return EdgesOf(LF(base, shape + 8), LF(base, shape + 12), LF(base, shape + 16), LF(base, shape + 20));
}

// Edges count as inside. Written as the game's comparisons: one with a NaN is false, so it does not exclude.
inline bool Inside(const Edges& e, float x, float y) { return !(e.x0 > x || x > e.x1 || e.y0 > y || y > e.y1); }
inline bool Overlap(const Edges& a, const Edges& b) {
  return !(a.x0 > b.x1 || b.x0 > a.x1 || a.y0 > b.y1 || b.y0 > a.y1);
}

}  // namespace hod::solids
