// openhod: the water splash fades by the frame time once its water is gone (T-recomp-fork-gfx-pacing;
// OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): the splash's draw and its two kinds of parts, as whole-function
// copy-ports (gen_fs_splash.py; fs_splash.cpp says what each step was and became).
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

#include "framestep.h"

namespace hod::fs_splash {

// The ports' added lines, each right before the subtraction that takes the step `step` (the game's 0.05). With
// frames == 1.0f each leaves the register as it is.
// -> Step(c, frames) (the game stops this one at 0 itself).
inline void StepF(PPCRegister& step, float frames) {
  if (frames != 1.0f) step.f64 = static_cast<double>(::hod::framestep::Step(static_cast<float>(step.f64), frames));
}
// -> Step(c, frames), cut to what is left of `x`, so x ends on 0: under 0 its alpha byte wraps to nearly 255 for a
// draw.
// With frames == 1.0f the game's own wrap stays where the game itself can come to it. `state` (the part's +24) tells:
// only state 5 changes x by the measured time, so there the game has any value. Before it x comes from 1 by whole steps
// of 0.05, which end a rounding error under 0 (no wrap); a value that would wrap there is one a scaled step left (the
// player switched the rate), and is cut too.
inline void StepDown(PPCRegister& step, const PPCRegister& x, uint32_t state, float frames) {
  const float s = ::hod::framestep::Step(static_cast<float>(step.f64), frames);
  const float left = static_cast<float>(x.f64);
  if (frames == 1.0f && (state == 5 || (left - s) * 255.0f > -1.0f)) return;
  step.f64 = static_cast<double>(s > left ? left : s);
}

// The functions with `frames` = the 60 FPS frames this draw is worth (framestep::Frames(dt)); ctx as the game calls
// them. With frames == 1.0f each is the game's function bit for bit for every value the game itself reaches.
void RunDraw(PPCContext& ctx, uint8_t* base, float frames);  // sub_8223E2E0 (r3 = the splash)
void RunA(PPCContext& ctx, uint8_t* base, float frames);     // sub_8223EF18 (r3 = a part of its list +96)
void RunB(PPCContext& ctx, uint8_t* base, float frames);     // sub_8223F428 (r3 = a part of its list +112)

}  // namespace hod::fs_splash
