// openhod: a dead Dead Warrior's flying part with its gravity scaled by the frame time (T-recomp-fork-gfx-pacing;
// OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): `sub_82324570` (obj, part 0-12, f1 dt), as a whole-function copy-port
// (gen_fs_d_dwpart.py; fs_d_dwpart.cpp says what the step was and became).
#pragma once

#include <cmath>
#include <cstdint>

#include <rex/ppc/context.h>

#include "framestep.h"

namespace hod::fs_d_dwpart {

// The port's added lines, each right before the instruction that takes the step; with frames == 1.0f each leaves the
// register as it is.
// An additive step c in an FPR (a float, as lfs loaded it) -> Step(c, frames).
inline void StepF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(::hod::framestep::Step(static_cast<float>(f.f64), frames));
}

// The function with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it.
// With frames == 1.0f it is the game's function bit for bit.
void Run(PPCContext& ctx, uint8_t* base, float frames);  // sub_82324570

}  // namespace hod::fs_d_dwpart
