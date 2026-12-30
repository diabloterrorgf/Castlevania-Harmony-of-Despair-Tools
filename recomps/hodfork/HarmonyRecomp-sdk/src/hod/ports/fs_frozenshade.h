// openhod: the Frozen Shade's per-frame steps scaled by the frame time (fs_frozenshade.cpp; framestep.h).
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

namespace hod::fs_frozenshade {

// The ports' bodies: each function's logic written as C++, with its per-call steps scaled by `frames` (60 FPS frames
// this call is worth). With frames == 1 each does exactly what the game's function does. ctx as the game calls it:
// r3 = the object (f1 = dt for the first two).
void RunDash(PPCContext& ctx, uint8_t* base, float frames);    // sub_82340788 (vt+108): state 0, 3 and 4 subs 2 / 3
void RunThink(PPCContext& ctx, uint8_t* base, float frames);   // sub_82340EC8 (vt+112, the think)
void RunSparks(PPCContext& ctx, uint8_t* base, float frames);  // sub_82342290 (vt+176, the death sparks)

// How many 60 FPS frame numbers a frame-valued timer crossed in this call's step (the timer is `x` after a step of
// `frames`): the numbers k in (floor(x - frames), floor(x)]. Exactly 1 at frames == 1. For a per-frame random roll.
int Rolls(float x, float frames);

}  // namespace hod::fs_frozenshade
