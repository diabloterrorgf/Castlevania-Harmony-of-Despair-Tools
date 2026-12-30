// openhod: the bolt of Holy Lightning (spirit 2), with its per-frame steps scaled by the frame time
// (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): its update sub_82544318 as a whole-function
// copy-port (gen_fs_f_bosses.py; fs_f_holylightning.cpp says what each step was and became).
#pragma once

#include <cstdint>

#include "fs_f_bosssteps.h"

namespace hod::fs_f_holylightning {

inline float Field(PPCContext& ctx, uint8_t* base, uint32_t off) {
  return ::hod::fs_f_bosses::LoadF(base, ctx.r31.u32 + off);
}
// State 4's growth: f13 = the t * t the size gets 8 times of.
inline void BurstSize(PPCRegister& f13, float t0, float t1, float frames) {
  using ::hod::fs_f_bosses::SquareSum;
  if (frames != 1.0f) f13.f64 = static_cast<float>((SquareSum(t1 * 60.0) - SquareSum(t0 * 60.0)) / 3600.0);
}
// What state 4 has taken of the alpha after `x` frames of 60 FPS: frame n takes 400 * (n / 60)^2 = n * n / 9 and what
// the int drops, so n * n / 9 + 1 in whole numbers (1 1 2 2 3 5 6 8 10 ...: 255 after 19 frames); even between frames.
inline int BurstTaken(double x) {
  int n = static_cast<int>(x), sum = 0;
  if (n > 60) n = 60, x = 60;  // (long gone)
  for (int i = 1; i <= n; ++i) sum += i * i / 9 + 1;
  return sum + static_cast<int>((x - n) * ((n + 1) * (n + 1) / 9 + 1));
}
inline void BurstFade(PPCRegister& f0, const PPCRegister& alpha, float t0, float t1, float frames) {
  if (frames != 1.0f) f0.f64 = alpha.f64 - (BurstTaken(t1 * 60.0) - BurstTaken(t0 * 60.0));
}
inline void Fade(PPCRegister& f0, const PPCRegister& alpha, float t0, float t1, float frames) {
  if (frames != 1.0f) f0.f64 = alpha.f64 - (static_cast<int>(t1 * 420.0f) - static_cast<int>(t0 * 420.0f));
}

// sub_82544318 with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it (r3 =
// the object, f1 = dt in seconds). With frames == 1.0f it is the game's function bit for bit.
void Run(PPCContext& ctx, uint8_t* base, float frames);

}  // namespace hod::fs_f_holylightning
