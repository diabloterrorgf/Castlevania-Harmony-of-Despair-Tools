// openhod: the thrown bone (the Skeleton's, made by 8236D030, and the player's bone item), with its per-frame steps
// scaled by the frame time (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): its update
// sub_8249DFD0 as a whole-function copy-port (gen_fs_boneshot.py; fs_boneshot.cpp says what each step was and became).
#pragma once

#include <cstdint>
#include <cstring>

#include <rex/ppc/context.h>

#include "../guestaddr.h"
#include "framestep.h"

namespace hod::fs_boneshot {

// The port's added lines, each right before the instruction that takes the step; with frames == 1.0f each leaves the
// registers as they are.
// A vector of additive steps (each lane c) -> Step(c, frames).
inline void StepV(PPCVRegister& v, float frames) {
  for (int i = 0; i < 4; ++i) v.f32[i] = ::hod::framestep::Step(v.f32[i], frames);
}
// A float field of the object in r31.
inline float Field(PPCContext& ctx, uint8_t* base, uint32_t off) {
  const uint32_t u =
      __builtin_bswap32(*reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(base, ctx.r31.u32 + off)));
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}
// How many 1/`rate` s the timer +360 crossed in this call, from `t_old` to its new value. Consecutive calls tile the
// timer, so nothing is lost at any frame time.
inline int Crossed(PPCContext& ctx, uint8_t* base, float t_old, float rate) {
  return static_cast<int>(Field(ctx, base, 360) * rate) - static_cast<int>(t_old * rate);
}
// After a hit (+376 > 0) the alpha +384 (an int) goes down by 2 a frame = 120 a second: the 1/120 s the timer crossed
// (the instruction after this takes the game's 2 off r11). The game's end test is "0 or less", so an alpha a rate
// change left odd still ends.
inline void FadeStep(PPCContext& ctx, uint8_t* base, float t_old, float frames) {
  if (frames == 1.0f) return;
  ctx.r11.s64 = ctx.r11.s64 + (2 - Crossed(ctx, base, t_old, 120.0f));
}

// sub_8249DFD0 with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it
// (r3 = the object, f1 = dt in seconds). With frames == 1.0f it is the game's function bit for bit.
void Run(PPCContext& ctx, uint8_t* base, float frames);

}  // namespace hod::fs_boneshot
