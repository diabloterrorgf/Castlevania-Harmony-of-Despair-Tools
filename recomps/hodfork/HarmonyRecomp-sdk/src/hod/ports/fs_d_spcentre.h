// openhod: the turning centre of two ray attacks scaled by the frame time (T-recomp-fork-gfx-pacing;
// OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): Dracula's big attack 2 (p_sp08) and Shanoa's glyph union 8 (p_ram0b),
// the objects that throw the rays of fs_d_sptrail.h, as whole-function copy-ports (gen_fs_d_spcentre.py;
// fs_d_spcentre.cpp says what each step was and became).
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

#include "framestep.h"

namespace hod::fs_d_spcentre {

// The ports' added line, right before the instruction that takes the step: an additive step c in an FPR (a float, as
// lfs loaded it) -> Step(c, frames). With frames == 1.0f the register stays as it is.
inline void StepF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(::hod::framestep::Step(static_cast<float>(f.f64), frames));
}

// The functions with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls
// them (r3 = the object, f1 = dt in seconds). With frames == 1.0f each is the game's function bit for bit.
void RunSp08(PPCContext& ctx, uint8_t* base, float frames);   // sub_824BC768
void RunRam0b(PPCContext& ctx, uint8_t* base, float frames);  // sub_8250A690

}  // namespace hod::fs_d_spcentre
