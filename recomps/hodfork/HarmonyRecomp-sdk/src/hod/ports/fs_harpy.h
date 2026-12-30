// openhod: the Harpy's per-frame wind-up glide and kick dive scaled by the frame time (T-recomp-fork-gfx-pacing;
// OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): its think (`sub_822D3590`, vt+0x70; docs/research/ai_copies/harpy.md)
// as a whole-function copy-port (gen_fs_harpy.py).
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

#include "framestep.h"

namespace hod::fs_harpy {

// The port's changes, each on an FPR right where the game loads or uses it (a float, as lfs loaded it). With
// frames == 1.0f the register is unchanged.
// A per-frame factor c -> c ^ frames (framestep::Factor): the wind-up speed's x0.9.
inline void FactorF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(::hod::framestep::Factor(static_cast<float>(f.f64), frames));
}
// A per-frame step c -> c * frames (framestep::Step): the wind-up angle's step by the speed; the kick's vy change.
inline void StepF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(::hod::framestep::Step(static_cast<float>(f.f64), frames));
}

// The think with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it
// (r3 = the object, f1 = dt in seconds). With frames == 1.0f it is the game's function bit for bit.
void RunThink(PPCContext& ctx, uint8_t* base, float frames);  // sub_822D3590

}  // namespace hod::fs_harpy
