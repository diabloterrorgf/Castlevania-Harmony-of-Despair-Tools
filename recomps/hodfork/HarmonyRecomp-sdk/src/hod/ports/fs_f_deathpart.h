// openhod: the part that flies off Death in his defeat scene, with its per-frame steps scaled by the frame time
// (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): sub_822C3AD0 as a whole-function copy-port
// (gen_fs_f_bosses.py; fs_f_deathpart.cpp says what each step was and became).
#pragma once

#include <cstdint>

#include "fs_f_bosssteps.h"

namespace hod::fs_f_deathpart {

struct Step2 {
  float x, y;
};
// One of the call's two steps off the original step (r26 = the throw, r29 = the half-gravity's vector, 0 and 9.80665; the
// timer +62476 already has this call's dt).
inline Step2 Fall(PPCContext& ctx, uint8_t* base, float t_old, float frames) {
  using namespace ::hod::fs_f_bosses;
  if (frames == 1.0f) return {};
  const float t = LoadF(base, ctx.r25.u32);
  const double sum = 0.5 / 3600.0 * (SquareSum(t * 60.0) - SquareSum(t_old * 60.0));
  auto axis = [&](uint32_t o) {
    return static_cast<float>(LoadF(base, ctx.r26.u32 + o) * static_cast<double>(frames) +
                              LoadF(base, ctx.r29.u32 + o) * sum);
  };
  return {axis(0), axis(4)};
}
// ... put where the game has its sum.
inline void PutFall(uint8_t* base, uint32_t at, const Step2& s, float frames) {
  if (frames == 1.0f) return;
  ::hod::fs_f_bosses::StoreF(base, at, s.x);
  ::hod::fs_f_bosses::StoreF(base, at + 4, s.y);
}

// sub_822C3AD0 with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it (r3 =
// the object, f1 = dt in seconds). With frames == 1.0f it is the game's function bit for bit.
void Run(PPCContext& ctx, uint8_t* base, float frames);

}  // namespace hod::fs_f_deathpart
