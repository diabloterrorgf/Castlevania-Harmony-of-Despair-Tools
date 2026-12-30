// openhod: the flame of the breath emitter with its per-frame steps scaled by the frame time (T-recomp-fork-gfx-pacing;
// OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): `sub_8249B160`, vt+0x68 of the class with vtable 0x821EA438 (made by
// 8249ADA0 in the emitter's 8249A690, kind +404 = 0), as a whole-function copy-port (gen_fs_d_shotfriction.py;
// fs_d_shotfriction.cpp says what each step was and became).
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

#include "framestep.h"

namespace hod::fs_d_shotfriction {

// The port's added lines; with frames == 1.0f each leaves the register as it is.
// An additive step c in an FPR (a float) -> Step(c, frames).
inline void StepF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(::hod::framestep::Step(static_cast<float>(f.f64), frames));
}
// A vector of additive steps (each lane c) -> Step(c, frames).
inline void StepV(PPCVRegister& v, float frames) {
  for (int i = 0; i < 4; ++i) v.f32[i] = ::hod::framestep::Step(v.f32[i], frames);
}

// sub_8249B160 with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it
// (r3 = the flame, f1 = dt in seconds). With frames == 1.0f it is the game's function bit for bit.
void Run(PPCContext& ctx, uint8_t* base, float frames);

}  // namespace hod::fs_d_shotfriction
