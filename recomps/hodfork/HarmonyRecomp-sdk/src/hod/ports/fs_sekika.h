// openhod: the shot Brauner's sekika makes, with its per-frame steps scaled by the frame time
// (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): its update sub_824A9568 as a whole-function
// copy-port (gen_fs_sekika.py; fs_sekika.cpp says what each step was and became).
#pragma once

#include <cmath>
#include <cstdint>
#include <cstring>

#include <rex/ppc/context.h>

#include "../guestaddr.h"
#include "framestep.h"

namespace hod::fs_sekika {

// The port's added lines, each right before the instruction that takes the step; with frames == 1.0f each leaves the
// registers as they are.
// A vector of additive steps (each lane c) -> Step(c, frames).
inline void StepV(PPCVRegister& v, float frames) {
  for (int i = 0; i < 4; ++i) v.f32[i] = ::hod::framestep::Step(v.f32[i], frames);
}
// A vector of per-frame factors (each lane c) -> Factor(c, frames) = c ^ frames.
inline void FactorV(PPCVRegister& v, float frames) {
  for (int i = 0; i < 4; ++i) v.f32[i] = ::hod::framestep::Factor(v.f32[i], frames);
}
// A float field of the object in r31.
inline float Field(PPCContext& ctx, uint8_t* base, uint32_t off) {
  const uint32_t u =
      __builtin_bswap32(*reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(base, ctx.r31.u32 + off)));
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}

// State 2 (0x824A99C4): the game plays sound 320 when int(t * 60) % 60 == 0, t = its timer +452 before this call adds
// dt (f29) to it at 0x824A9C50. Off the original step cr0.eq (the branch's "play") is set when this call's step
// crosses a frame number k % 60 == 0 (framestep::FramesBetween: consecutive calls tile the frames).
inline void SoundGate(PPCContext& ctx, uint8_t* base, float frames) {
  if (frames == 1.0f) return;
  const float t = Field(ctx, base, 452);
  const float next = static_cast<float>(static_cast<double>(t) + ctx.f29.f64);  // the game's fadds f0,f0,f29
  ctx.cr0.eq = ::hod::framestep::FramesBetween(t, next, 60) > 0 ? 1 : 0;
}

// State 4 (0x824A96D0): an effect comes when the timer +456 passes 0.2 + a random number in [-0.05, 0.05] rolled anew
// every call, so the more calls, the sooner a low roll lets it through. A roll x is below the timer's margin with
// chance F (even odds over the range); over `frames` frames of 60 FPS that has to be 1 - (1 - F) ^ frames. The roll
// the game made (still one a call) is moved to the place in the range that gives this chance.
inline constexpr float kWaitLo = -0.05f, kWaitHi = 0.05f;  // 0x821D6E6C, 0x821BFA40: the roll's range
inline void WaitRoll(PPCRegister& f, float frames) {
  if (frames == 1.0f) return;
  float u = (static_cast<float>(f.f64) - kWaitLo) / (kWaitHi - kWaitLo);
  u = u < 0.0f ? 0.0f : u > 1.0f ? 1.0f : u;
  f.f64 = static_cast<double>(kWaitLo + (kWaitHi - kWaitLo) * (1.0f - std::pow(1.0f - u, 1.0f / frames)));
}

// sub_824A9568 with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it
// (r3 = the object, f1 = dt in seconds). With frames == 1.0f it is the game's function bit for bit.
void Run(PPCContext& ctx, uint8_t* base, float frames);

}  // namespace hod::fs_sekika
