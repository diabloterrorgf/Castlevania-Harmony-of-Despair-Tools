// openhod: the piece the Minotaur throws (made by his sub_82337340), with its per-frame steps scaled by the frame time
// (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): its update sub_824EE470 as a whole-function
// copy-port (gen_fs_minoshot.py; fs_minoshot.cpp says what each step was and became).
#pragma once

#include <cstdint>
#include <cstring>

#include <rex/ppc/context.h>

#include "../guestaddr.h"
#include "framestep.h"

namespace hod::fs_minoshot {

// The port's added lines, each right before the instruction that takes the step; with frames == 1.0f each leaves the
// registers as they are.
// An additive step c in an FPR (a float, as lfs loaded it) -> Step(c, frames).
inline void StepF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(::hod::framestep::Step(static_cast<float>(f.f64), frames));
}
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

// After a hit (+384 > 0) the game makes an effect in each of the first three calls (counted in +408; 0x824EE570: cr6
// is +408 against 3) and fades by 8 a call (+424, an int; 0x824EE5AC). The timer +392 went from `t_old` to its new
// value in this call, and consecutive calls tile it, so both follow it exactly at any frame time:
// - an effect only in a call that crosses a 60 FPS frame number (above 60 FPS; below it one a call, three in all);
inline void HitGate(PPCContext& ctx, uint8_t* base, float t_old, float frames) {
  if (frames == 1.0f) return;
  if (::hod::framestep::FramesBetween(t_old, Field(ctx, base, 392), 1) == 0) ctx.cr6.lt = 0;  // bge: skip it
}
// - the fade by 8 a frame = 480 a second: the 1/480 s the timer crossed, whole numbers with nothing lost (the
//   instruction after this adds the game's 8).
inline void FadeStep(PPCContext& ctx, uint8_t* base, float t_old, float frames) {
  if (frames == 1.0f) return;
  const int n = static_cast<int>(Field(ctx, base, 392) * 480.0f) - static_cast<int>(t_old * 480.0f);
  ctx.r11.s64 = ctx.r11.s64 + (n - 8);
}

// sub_824EE470 with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it
// (r3 = the object, f1 = dt in seconds). With frames == 1.0f it is the game's function bit for bit.
void Run(PPCContext& ctx, uint8_t* base, float frames);

}  // namespace hod::fs_minoshot
