// openhod: fixed-step ports of Brauner's timed spawner sub_82270FC8 and his state 7 handler sub_82270168
// (fs_brauner.cpp; framestep.h).
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

namespace hod::fs_brauner {

// The game's sub_82270FC8 with its two frame-number events fired once per 60 FPS frame number crossed in a step of
// `frames` (framestep.h Crossings). With frames == 1.0f it is the game's code exactly (same calls, stores, registers).
void Run(PPCContext& ctx, uint8_t* base, float frames);

// The game's sub_82270168 (Brauner's state 7 handler, f1 = dt), whose call of sub_82270FC8 comes before it adds dt to
// the timer: it runs the spawner with the window of frame numbers this frame's add covers. With frames == 1.0f it is
// the game's code exactly.
void RunState7(PPCContext& ctx, uint8_t* base, float frames);

}  // namespace hod::fs_brauner
