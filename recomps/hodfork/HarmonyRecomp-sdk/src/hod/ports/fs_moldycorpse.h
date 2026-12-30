// openhod: the Moldy Corpse's think (`sub_8232ED70`) as a whole-function port with its per-frame steps scaled by the
// frame time (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h).
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

namespace hod::fs_moldycorpse {

// The think with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)). With frames == 1.0f it does
// exactly what the game's sub_8232ED70 does. ctx as the game calls it: r3 = the object, f1 = dt (seconds).
void Run(PPCContext& ctx, uint8_t* base, float frames);

// The wake-up hold's counter step this call is worth (the game: +1 a call): 1 at frames == 1, else frames rounded to
// the nearest whole frame, at least 1 (an integer counter has no room for part of a frame).
int HoldStep(float frames);

}  // namespace hod::fs_moldycorpse
