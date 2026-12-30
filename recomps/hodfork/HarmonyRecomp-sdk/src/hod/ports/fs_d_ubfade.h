// openhod: two soul objects with their per-frame steps scaled by the frame time (T-recomp-fork-gfx-pacing;
// OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): the Fleaman soul's flea (p_ub05) and the Amalaric Sniper soul's object
// (p_ub00), both made by spawner 82577520, as whole-function copy-ports (gen_fs_d_ubfade.py; fs_d_ubfade.cpp says what
// each step was and became).
#pragma once

#include <cmath>
#include <cstdint>

#include <rex/ppc/context.h>

#include "framestep.h"

namespace hod::fs_d_ubfade {

// The ports' added lines, each right before the instruction that takes the step; with frames == 1.0f each leaves the
// registers as they are.
// An additive step c in an FPR (a float, as lfs loaded it) -> Step(c, frames).
inline void StepF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(::hod::framestep::Step(static_cast<float>(f.f64), frames));
}
// A vector of additive steps (each lane c) -> Step(c, frames).
inline void StepV(PPCVRegister& v, float frames) {
  for (int i = 0; i < 4; ++i) v.f32[i] = ::hod::framestep::Step(v.f32[i], frames);
}

// The flea's fade (0x8257D55C) plays sound 171 when int(t * 60) % 5 == 0, t = its timer +428 after this call's += dt
// (f13). `t_prev` is the timer before it, the value the last call stored (kept in a local of RunFlea at 0x8257D52C).
// Off the original step, cr0.eq (the branch's "play") is set when a frame number k % 5 == 0 lies in
// (int(t_prev * 60), int(t * 60)]: consecutive calls tile the frame numbers exactly. The fade's timer starts at 0 and
// grows first, so frame number 0 never plays, as at 60 FPS.
inline void SoundGate(PPCContext& ctx, float t_prev, float frames) {
  if (frames == 1.0f) return;
  const float t = static_cast<float>(ctx.f13.f64);
  int n = 0;
  if (t_prev >= 0.0f && t >= 0.0f)
    n = ::hod::framestep::MultiplesIn(static_cast<int>(t_prev * 60.0f) + 1, static_cast<int>(t * 60.0f) + 1, 5);
  ctx.cr0.eq = n > 0 ? 1 : 0;
}

// The Amalaric Sniper object's grow step (0x8257944C): once a frame, size += 1 / d, then d *= c (c = 1.12). Over n
// frames the size grows by (1 / d) (1 + r + ... + r^(n-1)) with r = 1 / c, that is (1 / d) (1 - r^n) / (1 - r). The same
// formula with n = frames makes any split of the time add up to the same size: `inv_d` (1 / d) becomes this call's
// growth and `c` becomes c ^ frames.
inline void GrowStep(PPCRegister& inv_d, PPCRegister& c, float frames) {
  if (frames == 1.0f) return;
  const double r = 1.0 / c.f64;
  inv_d.f64 = static_cast<double>(
      static_cast<float>(inv_d.f64 * (1.0 - std::pow(r, static_cast<double>(frames))) / (1.0 - r)));
  c.f64 = static_cast<double>(::hod::framestep::Factor(static_cast<float>(c.f64), frames));
}

// The functions with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls
// them (r3 = the object, f1 = dt in seconds). With frames == 1.0f each is the game's function bit for bit.
void RunFlea(PPCContext& ctx, uint8_t* base, float frames);    // sub_8257D4A8
void RunSniper(PPCContext& ctx, uint8_t* base, float frames);  // sub_82579010
void RunGrow(PPCContext& ctx, uint8_t* base, float frames);    // sub_825793F0

}  // namespace hod::fs_d_ubfade
