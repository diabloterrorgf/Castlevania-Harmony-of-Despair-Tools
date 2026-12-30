// openhod: the Dead Warrior's think (`sub_82323778`, class halfh) as a whole-function port with its per-frame steps
// scaled by the frame time (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h).
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

namespace hod::fs_deadwarrior {

// The think with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)). With frames == 1.0f it does
// exactly what the game's sub_82323778 does. ctx as the game calls it: r3 = the object, f1 = dt (seconds).
void Run(PPCContext& ctx, uint8_t* base, float frames);

// The skid's dust rolls this call is worth: the skid's 60 FPS frame numbers k in (c - frames, c], 0 <= k <= 20, where
// c = (240 - speed) / 12 is the frame number of the skid speed `speed` at this call (the skid starts at 240 and loses
// 12 a frame). 1 when frames == 1 (the game: one roll a call).
int SkidRolls(float speed, float next, float frames);

}  // namespace hod::fs_deadwarrior
