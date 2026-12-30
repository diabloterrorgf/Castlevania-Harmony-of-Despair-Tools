// openhod: the step lines the batch E copy-ports share (gen_fs_e.py; fs_e_*.cpp; T-recomp-fork-gfx-pacing;
// OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h).
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

#include "framestep.h"

namespace hod::fs_e {

// The ports' added lines, each right before the instruction that takes the step; with frames == 1.0f each leaves the
// register as it is.
// An additive step c in an FPR (a float, as lfs loaded it) -> Step(c, frames).
inline void StepF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(::hod::framestep::Step(static_cast<float>(f.f64), frames));
}
// A per-frame factor c in an FPR -> Factor(c, frames) = c ^ frames.
inline void FactorF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(::hod::framestep::Factor(static_cast<float>(f.f64), frames));
}
// A vector of per-frame factors (each lane c) -> Factor(c, frames).
inline void FactorV(PPCVRegister& v, float frames) {
  for (int i = 0; i < 4; ++i) v.f32[i] = ::hod::framestep::Factor(v.f32[i], frames);
}

}  // namespace hod::fs_e
