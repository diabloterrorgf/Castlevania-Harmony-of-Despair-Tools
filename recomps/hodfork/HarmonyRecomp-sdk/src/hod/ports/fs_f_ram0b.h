// openhod: the beam ram0b (Nova Skeleton, his soul, Piercing Beam) with its per-frame steps scaled by the frame time
// (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): its update sub_8250C730 as a whole-function
// copy-port (gen_fs_f_skills.py; fs_f_ram0b.cpp says what each step was and became).
#pragma once

#include <cmath>
#include <cstdint>

#include "fs_f_shotsteps.h"

namespace hod::fs_f_ram0b {

// The thickness grows by t^2 a frame, t = the beam's timer in seconds after its step. Over n frames that is
// (1 + 4 + ... + n^2) / 3600 = n (n + 1) (2n + 1) / 21600; taken for any n (a frame number with a fraction), a call adds
// the difference between its end and its start, so every rate has the same thickness at every 60 FPS frame. The game
// squares f13: it gets the root of the call's part. (dt is f27.)
inline double Thickness(double n) { return n > 0.0 ? n * (n + 1.0) * (2.0 * n + 1.0) / 21600.0 : 0.0; }
inline void FadeIn(PPCContext& ctx, float frames) {
  if (frames == 1.0f) return;
  const double n = ctx.f13.f64 * 60.0, step = Thickness(n) - Thickness(n - ctx.f27.f64 * 60.0);
  ctx.f13.f64 = static_cast<double>(static_cast<float>(std::sqrt(step > 0.0 ? step : 0.0)));
}
// The end takes 800 * dt off a byte and drops the rest, at 60 FPS 14 a frame (13.33, always cut away from 255), 840 a
// second. Off the original step a call takes off the 1/840 s its timer +1156 (already stepped by dt) crossed, so it goes
// out in the same time at any rate.
inline void FadeOut(PPCContext& ctx, uint8_t* base, float frames) {
  if (frames == 1.0f) return;
  const float t = ::hod::fs_f_shots::Field(ctx, base, 1156);
  ctx.f0.f64 = ctx.f13.f64 - ::hod::fs_f_shots::Crossed(t - static_cast<float>(ctx.f27.f64), t, 840.0f);
}

// sub_8250C730 with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it
// (r3 = the beam, f1 = dt in seconds). With frames == 1.0f it is the game's function bit for bit.
void Run(PPCContext& ctx, uint8_t* base, float frames);

}  // namespace hod::fs_f_ram0b
