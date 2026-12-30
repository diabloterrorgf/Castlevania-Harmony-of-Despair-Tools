// openhod: the drops of Brauner's poison cloud (p_doku), as many a second at every frame rate
// (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): the cloud's sub_824A5920 as a whole-function
// copy-port (gen_fs_f_bosses.py; fs_f_dokurolls.cpp says what each step was and became). Its other update 824A5AA0 and
// the drop are ported in fs_brauner_shots.
#pragma once

#include <cstdint>

#include "fs_f_bosssteps.h"

namespace hod::fs_f_dokurolls {

// Off the original step a "1 in 48" roll sub_825C08C8(0, 48) becomes a roll in [0, 48 * 7200), of which `below` hit:
// 1/7200 of a frame is whole at 30, 60, 120, 144 and 240 FPS (as fs_amalaric.cpp OddsFor). r4 = the range.
inline int32_t Odds(PPCRegister& r4, float frames) {
  constexpr int32_t kParts = 7200;
  if (frames == 1.0f) return 1;
  const int32_t range = r4.s32 * kParts;
  const double below = frames > 0.0f ? std::round(static_cast<double>(frames) * kParts) : 0.0;
  r4.s64 = range;
  return below >= range ? range : static_cast<int32_t>(below);
}

// sub_824A5920 with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it (r3 =
// the object, f1 = dt in seconds). With frames == 1.0f it is the game's function bit for bit.
void Run(PPCContext& ctx, uint8_t* base, float frames);

}  // namespace hod::fs_f_dokurolls
