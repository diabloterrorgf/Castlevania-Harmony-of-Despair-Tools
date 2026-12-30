// openhod: the thrown objects' own collision move (sub_82484EB0, for an object with +180 set) with its per-frame fall
// scaled by the frame time (B-fork-shot-move-gravity-rate; T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2;
// framestep.h), as a whole-function copy-port (gen_fs_f_shots.py; fs_f_objmove.cpp says what the step was and became).
#pragma once

#include <cstdint>

#include "fs_f_shotsteps.h"

namespace hod::fs_f_objmove {

// sub_82484EB0 with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it
// (r3 = the object, f1 = dt in seconds). With frames == 1.0f, and at any `frames` for an object without +262, it is the
// game's function bit for bit.
void Run(PPCContext& ctx, uint8_t* base, float frames);

}  // namespace hod::fs_f_objmove
