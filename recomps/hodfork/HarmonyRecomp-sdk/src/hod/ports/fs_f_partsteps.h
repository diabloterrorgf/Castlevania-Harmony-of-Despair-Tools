// openhod: the step lines the batch F ports of parts and boss steps share (gen_fs_f_parts.py; fs_f_minopart,
// fs_f_succ, fs_f_grasha, fs_f_ent, fs_f_amalafire, fs_f_buer, fs_f_gyuka; T-recomp-fork-gfx-pacing;
// OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h). With frames == 1.0f each leaves its register as it is.
#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>

#include <rex/ppc/context.h>

#include "../guestaddr.h"
#include "framestep.h"

namespace hod::fs_f_parts {

inline constexpr double kSecond = 60.0;  // the 60 FPS frames in one unit of a timer that counts seconds

inline float ReadF(uint8_t* base, uint32_t at) {
  const uint32_t u = __builtin_bswap32(*reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(base, at)));
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}
inline void WriteF(uint8_t* base, uint32_t at, float f) {
  uint32_t u;
  std::memcpy(&u, &f, 4);
  *reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(base, at)) = __builtin_bswap32(u);
}
inline void LoadF(PPCRegister& f, uint8_t* base, uint32_t at) { f.f64 = static_cast<double>(ReadF(base, at)); }

// An additive step c in an FPR (a float, as lfs loaded it) -> Step(c, frames).
inline void StepF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(::hod::framestep::Step(static_cast<float>(f.f64), frames));
}
// A vector of additive steps (each lane c) -> Step(c, frames).
inline void StepV(PPCVRegister& v, float frames) {
  for (int i = 0; i < 4; ++i) v.f32[i] = ::hod::framestep::Step(v.f32[i], frames);
}

// A step that grows with a timer: the game adds k * t once a frame, so after n frames it has added k * (the sum of
// the timer's values). SumBefore, SumAfter and SumSquares are those sums after x frames, a part of a frame counting
// as that part of its step: a call adds the sum at its end less the sum at its start. So the total is the game's at
// every frame time and it only ever grows, as the game's does. x a hair under 0 (a rounded timer) gives 0.
inline double SumBefore(double x) {  // 0 + 1 + ... : the timer read before its step
  const double n = std::floor(x);
  return n * (n - 1) / 2 + (x - n) * n;
}
inline double SumAfter(double x) {  // 1 + 2 + ... : the timer read after its step
  const double n = std::floor(x);
  return n * (n + 1) / 2 + (x - n) * (n + 1);
}
inline double SumSquares(double x) {  // 1 + 4 + 9 + ... : the timer squared, read after its step
  const double n = std::floor(x);
  return n * (n + 1) * (2 * n + 1) / 6 + (x - n) * (n + 1) * (n + 1);
}

// The timer in `f`, before or after this call's step, becomes what the game's frames in this call would have added of
// it. `unit`: the 60 FPS frames in one unit of the timer. `last`: the game adds nothing more from this value on.
inline void RampBefore(PPCRegister& f, float frames, double unit, double last = 1e30) {
  if (frames == 1.0f) return;
  const double x = f.f64 * unit;
  f.f64 = static_cast<float>((SumBefore(std::min(x + frames, last)) - SumBefore(x)) / unit);
}
inline void RampAfter(PPCRegister& f, float frames, double unit) {
  if (frames == 1.0f) return;
  const double x = f.f64 * unit;
  f.f64 = static_cast<float>((SumAfter(x) - SumAfter(x - frames)) / unit);
}
// The timer (seconds, after its step) that the game squares: the root of what its squares would have added.
inline void SquareAfter(PPCRegister& f, float frames) {
  if (frames == 1.0f) return;
  const double x = f.f64 * kSecond;
  f.f64 = static_cast<float>(std::sqrt(std::max(0.0, SumSquares(x) - SumSquares(x - frames))) / kSecond);
}

// How many 60 FPS frame numbers this call owns: the ones from the timer `t` (seconds, before its step) up to the
// timer after it. One with frames == 1.0f.
inline int NewFrames(const PPCRegister& t, const PPCRegister& dt, float frames) {
  if (frames == 1.0f) return 1;
  const float a = static_cast<float>(t.f64), b = static_cast<float>(t.f64 + dt.f64);
  return static_cast<int>(b * 60.0f) - static_cast<int>(a * 60.0f);
}

}  // namespace hod::fs_f_parts
