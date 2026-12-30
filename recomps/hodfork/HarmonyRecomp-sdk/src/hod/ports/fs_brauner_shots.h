// openhod: Brauner's projectiles with their per-frame steps scaled by the frame time (T-recomp-fork-gfx-pacing;
// OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): the updates (vt+0x68) of four objects his spawner 82269CC0 makes, as
// whole-function copy-ports (gen_fs_brauner_shots.py; fs_brauner_shots.cpp says what each step was and became).
#pragma once

#include <cstdint>
#include <cstring>

#include <rex/ppc/context.h>

#include "../guestaddr.h"
#include "framestep.h"

namespace hod::fs_brauner_shots {

// The ports' added lines, each right before the instruction that takes the step; with frames == 1.0f each leaves the
// register as it is.
// An additive step c in an FPR (a float, as lfs loaded it) -> Step(c, frames).
inline void StepF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(::hod::framestep::Step(static_cast<float>(f.f64), frames));
}
// A vector of additive steps (each lane c) -> Step(c, frames).
inline void StepV(PPCVRegister& v, float frames) {
  for (int i = 0; i < 4; ++i) v.f32[i] = ::hod::framestep::Step(v.f32[i], frames);
}
// A vector of per-frame factors (each lane c) -> Factor(c, frames) = c ^ frames.
inline void FactorV(PPCVRegister& v, float frames) {
  for (int i = 0; i < 4; ++i) v.f32[i] = ::hod::framestep::Factor(v.f32[i], frames);
}

// p_doku's state 5 (0x824A5B28): the game plays sound 317 when int(t * 60) % 20 == 0, t = its timer +416 (r31) before
// this call adds dt (f28) to it at 0x824A5BB0; once a call, so at 120 FPS twice per such frame and at 30 FPS on every
// other one only. Off the original step, cr0.eq (the branch's "play") is set when this call's step crosses a frame
// number k % 20 == 0 (framestep::FramesBetween from t to the t the add stores: consecutive calls tile the frames). With
// frames == 1.0f the game's own test stands.
inline void SoundGate(PPCContext& ctx, uint8_t* base, float frames) {
  if (frames == 1.0f) return;
  uint32_t u = __builtin_bswap32(*reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(base, ctx.r31.u32 + 416)));
  float t;
  std::memcpy(&t, &u, 4);
  const float next = static_cast<float>(static_cast<double>(t) + ctx.f28.f64);  // the game's fadds f0,f0,f28
  ctx.cr0.eq = ::hod::framestep::FramesBetween(t, next, 20) > 0 ? 1 : 0;
}

// The functions with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls
// them (r3 = the object, f1 = dt in seconds). With frames == 1.0f each is the game's function bit for bit.
void RunNoroi(PPCContext& ctx, uint8_t* base, float frames);     // sub_824A3FB8
void RunDoku(PPCContext& ctx, uint8_t* base, float frames);      // sub_824A5AA0
void RunDokuDrop(PPCContext& ctx, uint8_t* base, float frames);  // sub_824A77F0
void Run8740(PPCContext& ctx, uint8_t* base, float frames);      // sub_824A8740

}  // namespace hod::fs_brauner_shots
