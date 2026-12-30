// openhod: the Ectoplasm's think (sub_822CFF10) as a fixed-step port (framestep.h; fs_ectoplasm.cpp).
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

namespace hod::fs_ectoplasm {

// The game's logic with every per-frame step scaled by `frames` (60 FPS frames this call is worth). With frames ==
// 1.0f it does exactly what the game's code does.
void Run(PPCContext& ctx, uint8_t* base, float frames);

// The frames the hit wobble's counter (+0xF4B4, whole 60 FPS frames) moves in a call of a state with no frames clock
// of its own (state 0, swirl sub-states 0, 1, 3) when frames != 1: round(frames) from one frame up, else 1 (no exact
// time to count sub-frame calls by there: above 60 FPS the wobble runs fast in those states, as in the game).
int WobbleSteps(float frames);

}  // namespace hod::fs_ectoplasm
