// openhod: the thrown objects' shared gravity (sub_824822B8, vt+0x14 of over a hundred object classes) with its
// per-frame step scaled by the frame time (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h), as a
// whole-function copy-port (gen_fs_objgravity.py; fs_objgravity.cpp says what the step was and became).
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

#include "framestep.h"

namespace hod::fs_objgravity {

// The port's added line, right before the instruction that takes the step; with frames == 1.0f it leaves the register
// as it is.
// A vector of additive steps (each lane c) -> Step(c, frames).
inline void StepV(PPCVRegister& v, float frames) {
  for (int i = 0; i < 4; ++i) v.f32[i] = ::hod::framestep::Step(v.f32[i], frames);
}

// sub_824822B8 with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it
// (r3 = the object, f1 = dt in seconds). With frames == 1.0f it is the game's function bit for bit.
void Run(PPCContext& ctx, uint8_t* base, float frames);

}  // namespace hod::fs_objgravity
