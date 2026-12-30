// openhod: the homing twins p_gs16 and p_mg13 with their per-frame steps scaled by the frame time
// (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): the updates (vt+0x68) of the two objects
// spawner 82577520 makes, as whole-function copy-ports (gen_fs_homing.py; fs_homing.cpp says what each step was and
// became).
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

#include "framestep.h"

namespace hod::fs_homing {

// The ports' added lines, each right before the instruction that takes the step; with frames == 1.0f each leaves the
// register as it is.
// An additive step c in an FPR (a float, as lfs loaded it) -> Step(c, frames).
inline void StepF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(::hod::framestep::Step(static_cast<float>(f.f64), frames));
}
// A per-frame factor c in an FPR -> Factor(c, frames) = c ^ frames.
inline void FactorF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(::hod::framestep::Factor(static_cast<float>(f.f64), frames));
}
// A vector of per-frame factors (each lane c) -> Factor(c, frames).
inline void FactorV(PPCVRegister& v, float frames) {
  for (int i = 0; i < 4; ++i) v.f32[i] = ::hod::framestep::Factor(v.f32[i], frames);
}

// The functions with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls
// them (r3 = the object, f1 = dt in seconds). With frames == 1.0f each is the game's function bit for bit.
void RunGs16(PPCContext& ctx, uint8_t* base, float frames);  // sub_82579C00
void RunMg13(PPCContext& ctx, uint8_t* base, float frames);  // sub_8257B6E0

}  // namespace hod::fs_homing
