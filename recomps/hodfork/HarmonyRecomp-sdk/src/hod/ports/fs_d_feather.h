// openhod: the Harpy's feather with its fades scaled by the frame time (T-recomp-fork-gfx-pacing;
// OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): `sub_824D70C8`, vt+0x68 of the class with vtable 0x821EC2E8 (made by
// 824D6D88), as a whole-function copy-port (gen_fs_d_feather.py; fs_d_feather.cpp says what each step was and became).
#pragma once

#include <cmath>
#include <cstdint>

#include <rex/ppc/context.h>

#include "framestep.h"

namespace hod::fs_d_feather {

// The port's added lines, each right before the instruction that takes the step; with frames == 1.0f each leaves the
// register as it is.
// An additive step c in an FPR (a float, as lfs loaded it) -> Step(c, frames).
inline void StepF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(::hod::framestep::Step(static_cast<float>(f.f64), frames));
}
// The fade-out adds int(dt * 960), cut to a whole number: 16 a call at 60 FPS, but 8 at 120, 6 (not 6.67) at 144 and 7
// when a 120 FPS frame comes a little short. The step becomes 16 * frames, without the cut (+396 is a float).
inline constexpr float kFadeStep = 16.0f;  // the game's int(960 / 60)
inline void FadeF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(::hod::framestep::Step(kFadeStep, frames));
}

// The function with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it.
// With frames == 1.0f it is the game's function bit for bit.
void Run(PPCContext& ctx, uint8_t* base, float frames);  // sub_824D70C8

}  // namespace hod::fs_d_feather
