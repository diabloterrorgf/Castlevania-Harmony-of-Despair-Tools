// openhod: the Harpy's second shot, with its per-frame steps scaled by the frame time (B-fork-mg14-bottle-rate;
// T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): its update sub_824D7A60 as a whole-function
// copy-port (gen_fs_f_shots.py; fs_f_harpyshot.cpp says what each step was and became).
#pragma once

#include <cstdint>

#include "fs_f_shotsteps.h"

namespace hod::fs_f_harpyshot {

// The fade +396 (a float) grows by int(dt * 480): 8 a frame at 60 FPS. The int drops the rest every call (3 of 3.33 at
// 144 FPS), so off the original step it counts the 1/480 s that the timer +380 crosses in this call (the function adds
// dt, f30, to it at its end). f0 is what the game adds to the fade.
inline void FadeStep(PPCContext& ctx, uint8_t* base, float frames) {
  if (frames == 1.0f) return;
  const float t = ::hod::fs_f_shots::Field(ctx, base, 380);
  ctx.f0.f64 = ::hod::fs_f_shots::Crossed(t, t + static_cast<float>(ctx.f30.f64), 480.0f);
}

// sub_824D7A60 with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it
// (r3 = the shot, f1 = dt in seconds). With frames == 1.0f it is the game's function bit for bit.
void Run(PPCContext& ctx, uint8_t* base, float frames);

}  // namespace hod::fs_f_harpyshot
