// openhod: the bottle of the skill object p_mg14, with its per-frame steps scaled by the frame time
// (B-fork-mg14-bottle-rate; T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): its update
// sub_82577E10 as a whole-function copy-port (gen_fs_f_shots.py; fs_f_mg14bottle.cpp says what each step was and became).
#pragma once

#include <cstdint>

#include "fs_f_shotsteps.h"

namespace hod::fs_f_mg14bottle {

// After a bounce (+376 > 0) the alpha +384 (an int, 255 at first) goes down by 2 a frame = 120 a second: the 1/120 s the
// timer +360 crossed in this call (the instruction after this takes the game's 2 off r11). The game's end test is "0 or
// less", so an alpha a rate change left odd still ends.
inline void FadeStep(PPCContext& ctx, uint8_t* base, float t_old, float frames) {
  if (frames == 1.0f) return;
  ctx.r11.s64 += 2 - ::hod::fs_f_shots::Crossed(t_old, ::hod::fs_f_shots::Field(ctx, base, 360), 120.0f);
}

// sub_82577E10 with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it
// (r3 = the bottle, f1 = dt in seconds). With frames == 1.0f it is the game's function bit for bit.
void Run(PPCContext& ctx, uint8_t* base, float frames);

}  // namespace hod::fs_f_mg14bottle
