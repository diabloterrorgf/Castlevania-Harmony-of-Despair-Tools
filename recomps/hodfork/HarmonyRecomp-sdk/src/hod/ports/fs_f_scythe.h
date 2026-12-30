// openhod: Death's scythe (the boss's, and the player's soul 2 and spell 16), with its per-frame steps scaled by the frame
// time (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): its update sub_824F0360 as a
// whole-function copy-port (gen_fs_f_bosses.py; fs_f_scythe.cpp says what each step was and became).
#pragma once

#include <cstdint>

#include "fs_f_bosssteps.h"

namespace hod::fs_f_scythe {

// How far it turns in this call: +376 is the spin as this call left it. While it still grows (by 1/120 a frame) a call
// of half a frame, times half, would miss a quarter of a frame's growth: the second term keeps the sum over equal time.
inline void SpinF(PPCRegister& f, float frames) {
  if (frames == 1.0f) return;
  float a = static_cast<float>(f.f64);
  if (a < 0.4f) a += (1.0f - frames) * (0.5f / 120.0f);
  f.f64 = static_cast<double>(a * frames);
}

// sub_824F0360 with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it (r3 =
// the object, f1 = dt in seconds). With frames == 1.0f it is the game's function bit for bit.
void Run(PPCContext& ctx, uint8_t* base, float frames);

}  // namespace hod::fs_f_scythe
