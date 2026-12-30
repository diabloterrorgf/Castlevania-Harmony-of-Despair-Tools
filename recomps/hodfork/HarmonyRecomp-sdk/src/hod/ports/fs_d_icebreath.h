// openhod: the Frozen Shade's ice puff with its per-frame steps scaled by the frame time (B-fork-breath-steps-per-call;
// OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): `sub_824DCFA0`, its move (vt+0x1C), and `sub_824DC668`, its update
// (vt+0x68), of the class with vtable 0x821EC690 (made by 824DC3F0 in the breath emitter's 8249A690, kind +404 = 1), as
// whole-function copy-ports (gen_fs_d_icebreath.py; fs_d_icebreath.cpp says what each step was and became).
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

#include "framestep.h"

namespace hod::fs_d_icebreath {

// An additive step c in an FPR (a float) -> Step(c, frames); with frames == 1.0f the register stays as it is.
inline void StepF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(::hod::framestep::Step(static_cast<float>(f.f64), frames));
}

// The functions with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls
// them (r3 = the puff, f1 = dt in seconds). With frames == 1.0f each is the game's function bit for bit.
void RunMove(PPCContext& ctx, uint8_t* base, float frames);   // sub_824DCFA0
void RunThink(PPCContext& ctx, uint8_t* base, float frames);  // sub_824DC668

}  // namespace hod::fs_d_icebreath
