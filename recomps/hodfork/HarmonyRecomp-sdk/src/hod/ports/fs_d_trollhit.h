// openhod: the hit object of the Cave Troll and Gergoth with its per-frame steps scaled by the frame time (T-recomp-fork-gfx-pacing;
// OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): `sub_824AC4E8`, vt+0x68 of the class with vtable 0x821EADA8 (made by
// 824AC220), as a whole-function copy-port (gen_fs_d_trollhit.py; fs_d_trollhit.cpp says what each step was and became).
#pragma once

#include <cmath>
#include <cstdint>

#include <rex/ppc/context.h>

#include "framestep.h"

namespace hod::fs_d_trollhit {

// The port's added lines, each right before the instruction that takes the step; with frames == 1.0f each leaves the
// register as it is.
// An additive step c in an FPR (a float, as lfs loaded it) -> Step(c, frames).
inline void StepF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(::hod::framestep::Step(static_cast<float>(f.f64), frames));
}
// The size grows by v a frame while v shrinks x0.95 a frame. n frames of that add v (1 + 0.95 + ... + 0.95^(n-1)) =
// v (1 - 0.95^n) / (1 - 0.95): the step for n = `frames`, any fraction. With the factor below, the size after a given
// game time is the same at every rate (v * frames would not be: 1.3% smaller at 120 FPS, 2.6% bigger at 30).
inline constexpr float kGrowDamp = 0.95f;  // the game's 0x821F8AC0
inline void GrowF(PPCRegister& f, float frames) {
  if (frames == 1.0f) return;
  const double c = static_cast<double>(kGrowDamp);
  const double n = (1.0 - std::pow(c, static_cast<double>(frames))) / (1.0 - c);
  f.f64 = static_cast<double>(static_cast<float>(f.f64 * n));
}
// A vector of per-frame factors (each lane c) -> Factor(c, frames) = c ^ frames.
inline void FactorV(PPCVRegister& v, float frames) {
  for (int i = 0; i < 4; ++i) v.f32[i] = ::hod::framestep::Factor(v.f32[i], frames);
}

// The function with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it.
// With frames == 1.0f it is the game's function bit for bit.
void Run(PPCContext& ctx, uint8_t* base, float frames);  // sub_824AC4E8

}  // namespace hod::fs_d_trollhit
