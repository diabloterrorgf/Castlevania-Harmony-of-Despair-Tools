// openhod: the thrown axe (the player's axe sub-weapon and the Axe Knight's axes), with its per-frame steps scaled by the
// frame time (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): its update sub_82499240 as a
// whole-function copy-port (gen_fs_axeshot.py; fs_axeshot.cpp says what each step was and became).
#pragma once

#include <cstdint>
#include <cstring>

#include <rex/ppc/context.h>

#include "../guestaddr.h"
#include "framestep.h"

namespace hod::fs_axeshot {

// The port's added lines, each right before the instruction that takes the step; with frames == 1.0f each leaves the
// registers as they are.
// An additive step c in an FPR (a float) -> Step(c, frames).
inline void StepF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(::hod::framestep::Step(static_cast<float>(f.f64), frames));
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
// Sound 83 when int(+360 * 60) % 20 == 0 (0x824992CC: cr0.eq), read before this call's dt (f31) is added: once for each
// such frame number this call owns.
inline void SoundGate(PPCContext& ctx, uint8_t* base, float frames) {
  if (frames == 1.0f) return;
  const float t = Field(ctx, base, 360);
  ctx.cr0.eq = ::hod::framestep::FramesBetween(t, t + static_cast<float>(ctx.f31.f64), 20) > 0;
}
// vx (v63) -= v0 / 30 (v62), v0 = the first vx (+408), in each call that finds vx short of -v0: the scaled step stops
// there, as the game's 60 steps do (within a rounding).
inline void TurnStep(PPCContext& ctx, uint8_t* base, float frames) {
  if (frames == 1.0f) return;
  const float left = ctx.v63.f32[0] + Field(ctx, base, 408);
  for (int i = 0; i < 4; ++i) {
    const float c = ::hod::framestep::Step(ctx.v62.f32[i], frames);
    ctx.v62.f32[i] = (left > 0.0f && c > left) || (left < 0.0f && c < left) ? left : c;
  }
}
// After a hit (+376 > 0) the fade +380 (an int, in f13 as a float) grows by 240 a second: the 1/240 s the timer crossed
// (the instruction after this makes f0 the new int). The game's end test is "255 or more".
inline void FadeStep(PPCContext& ctx, uint8_t* base, float t_old, float frames) {
  if (frames == 1.0f) return;
  ctx.f0.f64 = ctx.f13.f64 + Crossed(ctx, base, t_old, 240.0f);
}
// Past 5 s the hits +376 (r11) go up by one a frame: the 60 FPS frames the timer crossed since 5 s, at least the first
// (it starts the fade). The instruction after this adds the game's one.
inline void AgeStep(PPCContext& ctx, uint8_t* base, float t_old, float frames) {
  if (frames == 1.0f) return;
  int n = Crossed(ctx, base, t_old > 5.0f ? t_old : 5.0f, 60.0f);
  if (n < 1 && ctx.r11.u32 == 0) n = 1;
  ctx.r11.s64 = ctx.r11.s64 + (n - 1);
}

// sub_82499240 with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it
// (r3 = the object, f1 = dt in seconds). With frames == 1.0f it is the game's function bit for bit.
void Run(PPCContext& ctx, uint8_t* base, float frames);

}  // namespace hod::fs_axeshot
