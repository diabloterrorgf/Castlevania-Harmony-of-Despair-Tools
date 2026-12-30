// openhod: the player's mist with its per-frame steps scaled by the frame time (T-recomp-fork-gfx-pacing;
// OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): the update of the player's component 3, sub_82468008, as a whole-function
// copy-port (gen_fs_misttrail.py; fs_misttrail.cpp says what each step was and became).
#pragma once

#include <cmath>
#include <cstdint>

#include <rex/ppc/context.h>

#include "framestep.h"

namespace hod::fs_misttrail {

// The port's added lines, each right before the instruction that takes the step; with frames == 1.0f each leaves the
// register as it is.
// `x += (target - x) * c` a frame (c in an FPR) leaves 1 - c of the way: c -> 1 - (1 - c) ^ frames.
inline void ApproachF(PPCRegister& f, float frames) {
  if (frames == 1.0f) return;
  const double left = 1.0 - f.f64;
  f.f64 = static_cast<float>(1.0 - (left > 0.0 ? std::pow(left, static_cast<double>(frames)) : 0.0));
}
// A per-frame factor c in an FPR -> Factor(c, frames) = c ^ frames.
inline void FactorF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(::hod::framestep::Factor(static_cast<float>(f.f64), frames));
}
// A length made from this call's move, where the game means the move of a frame (the speed) -> length / frames.
inline void PerFrame(PPCRegister& f, float frames) {
  if (frames != 1.0f && frames > 0.0f) f.f64 = static_cast<float>(f.f64 / frames);
}

// The function with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it
// (r3 = the component, f1 = dt in seconds). With frames == 1.0f it is the game's function bit for bit.
void RunUpdate(PPCContext& ctx, uint8_t* base, float frames);  // sub_82468008

}  // namespace hod::fs_misttrail
