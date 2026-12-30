// openhod: Dracula's bob in the air (his DRA3 form), with its per-frame step scaled by the frame time
// (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): sub_82288DF8 as a whole-function copy-port
// (gen_fs_f_bosses.py; fs_f_drabob.cpp says what the step was and became).
#pragma once

#include <cstdint>

#include "fs_f_bosssteps.h"

namespace hod::fs_f_drabob {

// sub_82288DF8 with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it (r3 =
// the object, f1 = dt in seconds). With frames == 1.0f it is the game's function bit for bit.
void Run(PPCContext& ctx, uint8_t* base, float frames);

}  // namespace hod::fs_f_drabob
