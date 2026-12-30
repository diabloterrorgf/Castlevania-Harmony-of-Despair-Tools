// openhod: Brauner's flying creature (VX_BRN_WAZA_F), with its per-frame steps scaled by the frame time
// (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): its update sub_824A2638 as a whole-function
// copy-port (gen_fs_f_bosses.py; fs_f_braunerbeast.cpp says what each step was and became).
#pragma once

#include <cstdint>

#include "fs_f_bosssteps.h"

namespace hod::fs_f_braunerbeast {

// The brake: f0 = 0.8, f30 = the roll * 60 (what the game's fmadds multiplies by dt and adds). Off the original step it
// makes f0 the brake of this call and f30 0, and returns the pull's share (PullV).
inline float Brake(PPCRegister& f0, PPCRegister& f30, float frames) {
  if (frames == 1.0f) return 1.0f;
  const float c = static_cast<float>(f0.f64) + static_cast<float>(f30.f64) / 60.0f;
  const float now = ::hod::framestep::Factor(c, frames);
  f0.f64 = now;
  f30.f64 = 0.0;
  return (1.0f - now) / (1.0f - c);
}
inline void PullV(PPCVRegister& v, float share, float frames) {
  if (frames != 1.0f)
    for (int i = 0; i < 4; ++i) v.f32[i] *= share;
}

// sub_824A2638 with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it (r3 =
// the object, f1 = dt in seconds). With frames == 1.0f it is the game's function bit for bit.
void Run(PPCContext& ctx, uint8_t* base, float frames);

}  // namespace hod::fs_f_braunerbeast
