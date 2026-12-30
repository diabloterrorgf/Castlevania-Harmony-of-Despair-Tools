// openhod: the Peeping Eye's think (sub_822CC4A8) and its aim (sub_822CD778, vtable +0xB0) as fixed-step ports
// (framestep.h; fs_peepingeye.cpp).
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

namespace hod::fs_peepingeye {

// The think's logic with every per-frame step scaled by `frames` (60 FPS frames this call is worth). With frames ==
// 1.0f it does exactly what the game's code does. r3 = the object, f1 = dt (seconds).
void Run(PPCContext& ctx, uint8_t* base, float frames);

// The aim (the pupil's turn toward its target point, 0.05 rad a frame) the same way. r3 = the object.
void RunAim(PPCContext& ctx, uint8_t* base, float frames);

// The frames the aim's hook uses for an f1 on entry: dt x 60 when f1 is a frame time the game hands out (0 < dt <=
// 0.25 s), else 1 (the game's own step) for a caller that does not pass dt.
float AimFrames(double f1);

}  // namespace hod::fs_peepingeye
