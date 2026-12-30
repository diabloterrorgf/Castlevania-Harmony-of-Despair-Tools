// openhod: Menace's update sub_8229EBA8, whose 1-in-1000 roll a call for an extra bomb is scaled by the frame time
// (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h), as a whole-function copy-port
// (gen_fs_f_skills.py; fs_f_menaceroll.cpp says what the roll does).
#pragma once

#include <cmath>
#include <cstdint>

#include <rex/ppc/context.h>

#include "framestep.h"

namespace hod::fs_f_menaceroll {

// The game: sub_825C08C8(0, 1000) == 0, once a call. At another rate one call hits with chance frames / 1000, so the
// expected bombs per second stay those of 60 FPS (fs_amalaric.h's OddsFor, the same form): the roll is out of
// 1000 x 7200 and hits below frames x 7200, a whole number at 30, 60, 120, 144, 240 FPS. With frames == 1.0f both lines
// leave the register as it is.
inline constexpr int32_t kOneIn = 1000, kParts = 7200;
inline void RollRange(PPCRegister& r, float frames) {
  if (frames != 1.0f) r.s64 = kOneIn * kParts;
}
inline void RollHit(PPCRegister& r, float frames) {
  if (frames == 1.0f) return;
  const double below = frames > 0.0f ? std::round(static_cast<double>(frames) * kParts) : 0.0;
  r.s64 = r.s32 < below ? 0 : 1;
}

// sub_8229EBA8 with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it
// (r3 = Menace, f1 = dt in seconds). With frames == 1.0f it is the game's function bit for bit.
void Run(PPCContext& ctx, uint8_t* base, float frames);

}  // namespace hod::fs_f_menaceroll
