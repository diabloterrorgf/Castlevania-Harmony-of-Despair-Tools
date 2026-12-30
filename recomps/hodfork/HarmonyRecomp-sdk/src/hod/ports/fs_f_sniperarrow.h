// openhod: the Amalaric Sniper's arrow p_ub00, with its per-frame steps scaled by the frame time
// (B-fork-mg14-bottle-rate; T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): its update
// sub_82497F68 as a whole-function copy-port (gen_fs_f_shots.py; fs_f_sniperarrow.cpp says what each step was and
// became).
#pragma once

#include <cstdint>

#include "fs_f_shotsteps.h"

namespace hod::fs_f_sniperarrow {

// The fade +404 (an int) grows by -int(dt * -480): 8 a frame at 60 FPS, 480 a second. The int drops the rest every call
// (3 of 3.33 at 144 FPS), so off the original step it counts the 1/480 s that the timer +380 crosses in this call (the
// function adds dt, f31, to it at its end). `step` is the register the game takes off the fade.
inline void FadeStep(PPCContext& ctx, uint8_t* base, PPCRegister& step, float frames) {
  if (frames == 1.0f) return;
  const float t = ::hod::fs_f_shots::Field(ctx, base, 380);
  step.s64 = -::hod::fs_f_shots::Crossed(t, t + static_cast<float>(ctx.f31.f64), 480.0f);
}

// sub_82497F68 with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it
// (r3 = the arrow, f1 = dt in seconds). With frames == 1.0f it is the game's function bit for bit.
void Run(PPCContext& ctx, uint8_t* base, float frames);

}  // namespace hod::fs_f_sniperarrow
