// openhod: the pieces of weapon skill 41 (P_ARSW08), whose own copy of the thrown objects' gravity steps once a call:
// scaled by the frame time (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h), as a whole-function
// copy-port (gen_fs_f_skills.py; fs_f_skill41.cpp says what the step was and became).
#pragma once

#include <cstdint>

#include "fs_objgravity.h"

namespace hod::fs_f_skill41 {

// sub_8255B7E8 with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it
// (r3 = the piece, f1 = dt in seconds). With frames == 1.0f it is the game's function bit for bit.
void Run(PPCContext& ctx, uint8_t* base, float frames);

}  // namespace hod::fs_f_skill41
