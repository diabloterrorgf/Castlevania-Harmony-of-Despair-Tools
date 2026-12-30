// openhod: the skull of Yorick (and of his soul, soul 20), whose roll is scaled by the frame time
// (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): its update sub_824F7EB8 as a whole-function
// copy-port (gen_fs_f_skills.py; fs_f_yorickskull.cpp says what the step was and became).
#pragma once

#include <cstdint>

#include "fs_f_shotsteps.h"

namespace hod::fs_f_yorickskull {

// sub_824F7EB8 with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it
// (r3 = the skull, f1 = dt in seconds). With frames == 1.0f it is the game's function bit for bit.
void Run(PPCContext& ctx, uint8_t* base, float frames);

}  // namespace hod::fs_f_yorickskull
