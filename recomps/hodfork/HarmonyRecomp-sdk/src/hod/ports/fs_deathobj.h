// openhod: Death's sickle (`sub_824EBD50`, vt+0x68 of the class with vtable 0x821ECB80, made by 824EBB50, called from
// 822C35B0, which allocates its 420 bytes; its sprite is a child of class 0x821ECB30 with data/opd/boss/sgami00/p_sgami00.opd) as a
// whole-function port with its per-frame steps scaled by the frame time (T-recomp-fork-gfx-pacing;
// OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h).
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

namespace hod::fs_deathobj {

// The sickle's update with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)). With frames == 1.0f
// it does exactly what the game's sub_824EBD50 does. ctx as the game calls it: r3 = the object, f1 = dt (seconds).
void Run(PPCContext& ctx, uint8_t* base, float frames);

// Off 60: the speed steps the gate timer `gate` (seconds, after this call's dt) is worth: one per two 60 FPS frames
// (the gate's cadence at 60 FPS: it passes 0.02 s on every second frame), the remainder kept by the caller.
int GateSteps(float gate);

}  // namespace hod::fs_deathobj
