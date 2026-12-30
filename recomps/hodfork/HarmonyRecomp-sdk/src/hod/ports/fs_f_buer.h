// openhod: Buer's think and his roll when he dies (`buer`), with the per-frame steps scaled by the frame
// time (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h), as a whole-function copy-port
// (gen_fs_f_parts.py; fs_f_buer.cpp says what each step was and became).
#pragma once

#include <cstdint>

#include "fs_f_partsteps.h"

namespace hod::fs_f_buer {

// sub_822C9C58 with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it
// (r3 = the object, f1 = dt in seconds). With frames == 1.0f it is the game's function bit for bit.
void RunThink(PPCContext& ctx, uint8_t* base, float frames);
// sub_822CB5F8 with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it
// (r3 = the object, f1 = dt in seconds). With frames == 1.0f it is the game's function bit for bit.
void RunRoll(PPCContext& ctx, uint8_t* base, float frames);

}  // namespace hod::fs_f_buer
