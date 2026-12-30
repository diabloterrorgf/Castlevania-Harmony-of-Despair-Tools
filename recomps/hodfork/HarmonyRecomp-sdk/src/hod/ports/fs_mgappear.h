// openhod: the skill objects p_mg15 and p_mg14 appear and vanish by the frame time (T-recomp-fork-gfx-pacing;
// OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): the three functions their updates call for it, as whole-function
// copy-ports (gen_fs_mgappear.py; fs_mgappear.cpp says what the step was and became).
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

#include "framestep.h"

namespace hod::fs_mgappear {

// The ports' added lines, each right before the add that takes the step: `step` (the game's 0.125) -> Step(c, frames),
// cut to what is left to the end (1 or 0), so the add lands on it exactly. With frames == 1.0f too: the game's own
// steps land on the end by themselves (from 0 or 1 in 8 of 0.125, so 0.125 is never more than what is left and the
// register stays as it is), but a value a scaled step left between them (the player can switch the rate at any time)
// would pass it.
inline void StepUp(PPCRegister& step, const PPCRegister& x, float frames) {
  const float s = ::hod::framestep::Step(static_cast<float>(step.f64), frames);
  const float left = 1.0f - static_cast<float>(x.f64);
  step.f64 = static_cast<double>(s > left ? left : s);
}
inline void StepDown(PPCRegister& step, const PPCRegister& x, float frames) {
  const float s = ::hod::framestep::Step(static_cast<float>(step.f64), frames);
  const float left = static_cast<float>(x.f64);
  step.f64 = static_cast<double>(s > left ? left : s);
}

// The functions with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls
// them (r3 = the object). r3 = 1 when the object is all there / gone. With frames == 1.0f each is the game's function
// bit for bit for every +384 the game's own steps give (0 to 1 by 0.125).
void RunIn15(PPCContext& ctx, uint8_t* base, float frames);  // sub_8257CF10
void RunIn14(PPCContext& ctx, uint8_t* base, float frames);  // sub_8257E988
void RunOut(PPCContext& ctx, uint8_t* base, float frames);   // sub_8257D078

}  // namespace hod::fs_mgappear
