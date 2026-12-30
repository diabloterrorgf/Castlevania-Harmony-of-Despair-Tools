// openhod: the Amalaric Sniper's shots (vt+0x6C), with the per-frame steps scaled by the frame
// time (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h), as a whole-function copy-port
// (gen_fs_f_parts.py; fs_f_amalafire.cpp says what each step was and became).
#pragma once

#include <cstdint>

#include "fs_f_partsteps.h"

namespace hod::fs_f_amalafire {

// sub_822ED590 with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it
// (r3 = the object, f1 = dt in seconds). With frames == 1.0f it is the game's function bit for bit.
void Run(PPCContext& ctx, uint8_t* base, float frames);

}  // namespace hod::fs_f_amalafire
