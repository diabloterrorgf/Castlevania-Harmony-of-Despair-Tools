// openhod: the Moldy Corpse's part updates (sub_8232FA00, and sub_8232FF80 for the two thrown at its death) with
// their per-frame steps scaled by the frame time (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2;
// framestep.h), as whole-function copy-ports (gen_fs_moldypart.py; fs_moldypart.cpp says what each step was and became).
#pragma once

#include <cmath>
#include <cstdint>

#include <rex/ppc/context.h>

#include "framestep.h"

namespace hod::fs_moldypart {

// The ports' added lines, each right before the instruction that takes the step; with frames == 1.0f each leaves the
// registers as they are.
// An additive step c in an FPR (a float, as lfs loaded it) -> Step(c, frames).
inline void StepF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(::hod::framestep::Step(static_cast<float>(f.f64), frames));
}
// A vector of additive steps (each lane c) -> Step(c, frames).
inline void StepV(PPCVRegister& v, float frames) {
  for (int i = 0; i < 4; ++i) v.f32[i] = ::hod::framestep::Step(v.f32[i], frames);
}

// The thrown part's fall: v = age * 0.05 is what the game adds to y in the frame of that age (0x823300E8). A call worth
// `frames` frames adds what those frames would: 0.05 * (age + (age + 1) + ...) = 0.05 * frames *
// (age + (frames - 1) / 2), so y is the 60 FPS one at every 60 FPS frame, whatever the rate.
inline void FallV(PPCVRegister& v, float frames) {
  if (frames == 1.0f) return;
  for (int i = 0; i < 4; ++i) v.f32[i] = (v.f32[i] + 0.05f * (frames - 1.0f) * 0.5f) * frames;
}

// The thrown part's end (0x82330148: the age f0 against the limit f13 = f1 * (i - 4) + 20, f1 a roll in [5, 10] made
// anew every call, i = r29 = 4 or 5). At 60 FPS the frame of age k ends it with chance F(k) (part 4: 1 once k > 20). A
// call decides for the frames it completes, the k with age <= k and k + 1 <= age + frames (none in some calls above 60
// FPS), with one roll: chance 1 - the product of their (1 - F(k)). kSlack is for the age's rounding.
inline void EndGate(PPCContext& ctx, float frames) {
  if (frames == 1.0f) return;
  constexpr float kSlack = 1.0f / 1024.0f;
  const float age = static_cast<float>(ctx.f0.f64), n = static_cast<float>(ctx.r29.s32 - 4);
  const float roll = (static_cast<float>(ctx.f1.f64) - 5.0f) / 5.0f;  // [0, 1]
  const int end = static_cast<int>(std::floor(age + frames + kSlack));
  float stays = 1.0f;
  for (int k = static_cast<int>(std::floor(age + kSlack)); k < end; ++k) {
    const float over = static_cast<float>(k) - 20.0f - 5.0f * n;  // the age past the lowest limit
    const float f = over <= 0.0f ? 0.0f : over >= 5.0f * n ? 1.0f : over / (5.0f * n);
    stays *= 1.0f - f;
  }
  ctx.f13.f64 = ctx.f0.f64 + (stays <= 0.0f || roll < 1.0f - stays ? -1.0 : 1.0);
}

// sub_8232FA00 with `frames` = the 60 FPS frames this call is worth; ctx as the game calls it (r3 = the Moldy Corpse,
// r4 = the part). With frames == 1.0f it is the game's function bit for bit. The game's function gets no dt and its
// object keeps none, so it is no hook: its only caller, the think's port (fs_moldycorpse.cpp), calls this with its own
// `frames`.
void Run(PPCContext& ctx, uint8_t* base, float frames);

// sub_8232FF80 the same way (r4 = 4 or 5, f1 = the side it flies to: not a dt).
void RunThrow(PPCContext& ctx, uint8_t* base, float frames);

}  // namespace hod::fs_moldypart
