// openhod: the ball of lightning of the spell Thunderbolt, of the Thunder Demon and of his soul, and its sparks, with
// their per-frame steps scaled by the frame time (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h):
// its update sub_824FD988 and the sparks' sub_824FDFD0 as whole-function copy-ports (gen_fs_f_skills.py; fs_f_sparks.cpp
// says what each step was and became).
#pragma once

#include <cstdint>

#include "fs_f_shotsteps.h"

namespace hod::fs_f_sparks {

// Going out: the speed +944 = speed * dt * 30, so it halves a frame at 60 FPS (and a call at 120 would leave a quarter
// of it) -> 0.5 ^ frames.
inline void SlowDown(PPCContext& ctx, uint8_t* base, float frames) {
  if (frames == 1.0f) return;
  ctx.f0.f64 = static_cast<double>(::hod::fs_f_shots::Field(ctx, base, 944) * ::hod::framestep::Factor(0.5f, frames));
}
// The hum: once per 10th frame number of the timer (f13, after its step; the next call reads f13 + dt, dt = f31).
inline void SoundGate(PPCContext& ctx, float frames) {
  if (frames == 1.0f) return;
  const float t = static_cast<float>(ctx.f13.f64);
  ctx.cr0.eq = ::hod::framestep::FramesBetween(t, t + static_cast<float>(ctx.f31.f64), 10) > 0;
}
// The sparks' start count goes 0 to 20 and round again, one a frame, and spark i (of 20) starts once it is 4 * i or more:
// it counts the 60 FPS frame numbers the timer +964 crosses, and stops at 20 on its way round, so that spark 5 starts.
// The game's own 1 is added by the instruction itself.
inline void StartCount(PPCContext& ctx, uint8_t* base, float frames) {
  if (frames == 1.0f) return;
  const float t = ::hod::fs_f_shots::Field(ctx, base, 964);
  const int64_t now = ctx.r11.s32;
  int64_t next = now + ::hod::fs_f_shots::Crossed(t, t + static_cast<float>(ctx.f31.f64), 60.0f);
  if (now < 20 && next > 20) next = 20;
  ctx.r11.s64 = next - 1;
}

// sub_824FD988 with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it
// (r3 = the ball, f1 = dt in seconds). With frames == 1.0f it is the game's function bit for bit.
void Run(PPCContext& ctx, uint8_t* base, float frames);
// sub_824FDFD0 (r3 = the ball, r4 = which spark, r5 = its picture), which gets no dt: Run hands it its frames.
void RunSpark(PPCContext& ctx, uint8_t* base, float frames);

}  // namespace hod::fs_f_sparks
