// openhod: Aliorumnas's shot with its per-frame steps scaled by the frame time (T-recomp-fork-gfx-pacing;
// OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): its update sub_824EAC98 as a whole-function copy-port
// (gen_fs_f_skills.py; fs_f_alioshot.cpp says what each step was and became).
#pragma once

#include <cstdint>

#include "fs_f_shotsteps.h"

namespace hod::fs_f_alioshot {

// After a hit the fade +712 (an int, in f9) grows by 400 * dt and drops the rest, at 60 FPS 6 a frame (6.67), 360 a
// second. Off the original step it counts the 1/360 s of its neighbour +376, a float that grows by 800 * dt in the same
// call (f10: before; in the object: after), so 0.45 of it.
inline void HitFade(PPCContext& ctx, uint8_t* base, float frames) {
  if (frames == 1.0f) return;
  ctx.f12.f64 = ctx.f9.f64 + ::hod::fs_f_shots::Crossed(static_cast<float>(ctx.f10.f64),
                                                        ::hod::fs_f_shots::Field(ctx, base, 376), 0.45f);
}
// 0.5 s after it was shot the fade +712 grows by 8 a frame, 480 a second: the 1/480 s its timer +684 crosses in this call
// (the function adds dt, f30, to it at its end). The game's own 8 is added by the instruction itself.
inline void EndFade(PPCContext& ctx, uint8_t* base, float frames) {
  if (frames == 1.0f) return;
  const float t = ::hod::fs_f_shots::Field(ctx, base, 684);
  ctx.r11.s64 += ::hod::fs_f_shots::Crossed(t, t + static_cast<float>(ctx.f30.f64), 480.0f) - 8;
}
// The trail's two pictures: 824EB1B8 (vt+0x90, r30 = which) shows alpha 204 - fade and then adds 8 to the fade. It gets
// no dt, and only this function calls it, so its step is put right after the call.
inline float TrailFade(PPCContext& ctx, uint8_t* base) {
  return ::hod::fs_f_shots::Field(ctx, base, 376 + 32 * ctx.r30.u32);
}
inline void TrailStep(PPCContext& ctx, uint8_t* base, float before, float frames) {
  if (frames == 1.0f || TrailFade(ctx, base) != before + 8.0f) return;
  const float after = before + ::hod::framestep::Step(8.0f, frames);
  uint32_t u;
  std::memcpy(&u, &after, 4);
  *reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(base, ctx.r31.u32 + 376 + 32 * ctx.r30.u32)) =
      __builtin_bswap32(u);
}

// sub_824EAC98 with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it
// (r3 = the shot, f1 = dt in seconds). With frames == 1.0f it is the game's function bit for bit.
void Run(PPCContext& ctx, uint8_t* base, float frames);

}  // namespace hod::fs_f_alioshot
