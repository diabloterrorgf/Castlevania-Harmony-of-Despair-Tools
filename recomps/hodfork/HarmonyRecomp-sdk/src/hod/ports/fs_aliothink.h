// openhod: Aliorumnas's think (`sub_82332338`) as a whole-function port with its per-frame steps scaled by the frame
// time (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h). Its overlay fade sub_82334420, which it
// calls at the end, is ported on its own in fs_aliorumnas.cpp.
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

namespace hod::fs_aliothink {

// The think with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)). With frames == 1.0f it does
// exactly what the game's sub_82332338 does. ctx as the game calls it: r3 = the object, f1 = dt (seconds).
void Run(PPCContext& ctx, uint8_t* base, float frames);

}  // namespace hod::fs_aliothink
