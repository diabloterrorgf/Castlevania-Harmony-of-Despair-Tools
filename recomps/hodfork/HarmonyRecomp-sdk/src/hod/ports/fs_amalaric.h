// openhod: the Amalaric Sniper's think with its per-frame steps scaled by the frame time (fs_amalaric.cpp;
// framestep.h).
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

namespace hod::fs_amalaric {

// The port's body: sub_822EE1F8 (the think, r3 = the object, f1 = dt) written as C++, with its per-call steps scaled by
// `frames` (60 FPS frames this call is worth). With frames == 1 it does exactly what the game's function does.
void Run(PPCContext& ctx, uint8_t* base, float frames);

// A per-call "1 in n" roll (the game: sub_825C08C8(0, n) == 0) at another frame rate: it hits when
// sub_825C08C8(0, range) < below, with below / range = frames / n (at most 1), so the expected hits per second stay
// those of 60 FPS (exactly while frames x 7200 is a whole number: 30, 60, 120, 144, 240 FPS ...). At frames == 1 the
// port rolls the game's own sub_825C08C8(0, n) == 0.
struct Odds {
  int32_t range, below;
};
Odds OddsFor(int32_t n, float frames);

}  // namespace hod::fs_amalaric
