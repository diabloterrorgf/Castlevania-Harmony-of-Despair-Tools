// openhod: Brauner's flight in state 2 (the swoop, the hover and the drop), with its per-frame steps scaled by the frame
// time (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): sub_8226B498 as a whole-function
// copy-port (gen_fs_f_bosses.py; fs_f_braunermove.cpp says what each step was and became).
#pragma once

#include <cstdint>

#include "fs_f_bosssteps.h"

namespace hod::fs_f_braunermove {

// sub_8226B498 with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it
// (r3 = Brauner, f1 = dt in seconds). With frames == 1.0f it is the game's function bit for bit.
void Run(PPCContext& ctx, uint8_t* base, float frames);

}  // namespace hod::fs_f_braunermove
