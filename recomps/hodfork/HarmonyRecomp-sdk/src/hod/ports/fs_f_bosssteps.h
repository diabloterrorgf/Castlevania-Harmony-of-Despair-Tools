// openhod: the step lines the batch F boss copy-ports share (gen_fs_f_bosses.py; fs_f_braunermove, fs_f_braunerbeast,
// fs_f_dokurolls, fs_f_drabob, fs_f_scythe, fs_f_deathpart, fs_f_holylightning; T-recomp-fork-gfx-pacing;
// OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h). With frames == 1.0f each leaves the register as it is.
#pragma once

#include <cmath>
#include <cstdint>
#include <cstring>

#include <rex/ppc/context.h>

#include "../guestaddr.h"
#include "framestep.h"

namespace hod::fs_f_bosses {

// An additive step c in an FPR (a float) -> Step(c, frames).
inline void StepF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(::hod::framestep::Step(static_cast<float>(f.f64), frames));
}
// An additive step in every lane of a vector (the game's vector code works on a float copied into all four).
inline void StepV(PPCVRegister& v, float frames) {
  if (frames == 1.0f) return;
  for (int i = 0; i < 4; ++i) v.f32[i] = ::hod::framestep::Step(v.f32[i], frames);
}
// A per-frame factor c in every lane of a vector -> c ^ frames.
inline void FactorV(PPCVRegister& v, float frames) {
  if (frames == 1.0f) return;
  for (int i = 0; i < 4; ++i) v.f32[i] = ::hod::framestep::Factor(v.f32[i], frames);
}
// The share k (0 to 1) of the way a value goes to its goal per frame -> 1 - (1 - k) ^ frames.
inline void BlendF(PPCRegister& f, float frames) {
  if (frames == 1.0f) return;
  f.f64 = static_cast<double>(1.0f - ::hod::framestep::Factor(1.0f - static_cast<float>(f.f64), frames));
}

// 1 + 4 + 9 + ... + n^2 for a whole n, and the same curve between them: what a step of (frame number)^2 a frame has
// added after n frames. A call that goes from x0 to x1 frames takes SquareSum(x1) - SquareSum(x0), so equal times give
// equal sums at every frame rate.
inline double SquareSum(double x) { return x * (x + 1.0) * (2.0 * x + 1.0) / 6.0; }

// A float in guest memory.
inline float LoadF(uint8_t* base, uint32_t a) {
  const uint32_t u = __builtin_bswap32(*reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(base, a)));
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}
inline void StoreF(uint8_t* base, uint32_t a, float f) {
  uint32_t u;
  std::memcpy(&u, &f, 4);
  *reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(base, a)) = __builtin_bswap32(u);
}

}  // namespace hod::fs_f_bosses
