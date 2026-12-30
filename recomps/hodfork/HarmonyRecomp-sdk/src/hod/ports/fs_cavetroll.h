// openhod: the Cave Troll's (cyupa) think (`sub_822FE178`) as a whole-function port with its per-frame steps scaled
// by the frame time (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h).
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

namespace hod::fs_cavetroll {

// The think with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)). With frames == 1.0f it does
// exactly what the game's sub_822FE178 does. ctx as the game calls it: r3 = the object, f1 = dt (seconds).
void Run(PPCContext& ctx, uint8_t* base, float frames);

// Frame-number events on a timer counted in 60 FPS frames (+0xF3D8 in the flail, +0xF3DC in its step 1): the frame
// numbers k in [trunc(t_now), trunc(t_next)) with k % period == 0, where t_now is what this call reads before its
// step and t_next what it stores (framestep::FramesBetween for a timer already in frames). 0 for a negative or NaN
// timer.
int FrameNumbersBetween(float t_now, float t_next, int period);

// The same for a timer in seconds that the game reads AFTER its step (+0xF3D8 in the death: `trunc(t * 60) % 2`):
// the frame numbers k in (trunc(t_before * 60), trunc(t_after * 60)] with k % period == 0. With a one-frame step that
// is exactly the game's test on t_after.
int FrameNumbersThrough(float t_before, float t_after, int period);

}  // namespace hod::fs_cavetroll
