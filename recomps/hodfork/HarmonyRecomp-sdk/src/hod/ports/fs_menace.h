// openhod: Menace's per-frame velocity damping scaled by the frame time (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md
// §3.2; framestep.h): his bombs' update (`sub_822D7050`, LastBomb, vt+0x70) and his two body-part state handlers
// (`sub_822A53D8`, `sub_822A5AF8`, called by his think 8229F598) as whole-function copy-ports (gen_fs_menace.py).
#pragma once

#include <cmath>
#include <cstdint>
#include <cstring>

#include <rex/ppc/context.h>

#include "../guestaddr.h"
#include "framestep.h"

namespace hod::fs_menace {

// The ports' damping change: a vector of per-frame factors (each lane c) becomes c ^ frames (framestep::Factor), so the
// game's `v *= c` once a call damps as much per 60 FPS frame of time. With frames == 1.0f the register is unchanged.
inline void Damp(PPCVRegister& v, float frames) {
  for (int i = 0; i < 4; ++i) v.f32[i] = ::hod::framestep::Factor(v.f32[i], frames);
}

// The bomb's other per-call steps (gen_fs_menace.py). An additive step c in an FPR (a float, as lfs loaded it) ->
// Step(c, frames): state 2's ramp +0xF3CC += timer * 0.06 (f13) and state 8's turn cap 0.06 rad (f3, 8224EE38's
// argument). With frames == 1.0f the register is unchanged.
inline void StepF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(::hod::framestep::Step(static_cast<float>(f.f64), frames));
}

// State 12 (0x822D7D60): the game plays sound 171 when int(t * 0.5) % 7 == 0, t = its timer +0xF3E0 (r30), which this
// call steps after the test by dt * 120 (0x821C3110; f31 = dt) at 0x822D7DDC: t counts half frames, int(t * 0.5) is the
// 60 FPS frame number, and the test runs once a call, so at 120 FPS the sound plays on two calls of such a frame and at
// 30 FPS only on every other one. Off the original step, cr0.eq (the branch's "play") is set when this call's step
// crosses a frame number k % 7 == 0 (framestep::MultiplesIn over [int(t * 0.5), int(t_next * 0.5)), t_next the value
// the game's fmadds stores: consecutive calls tile the frame numbers). The 0.5 is read where the game reads it (r26 =
// 0x82103838). With frames == 1.0f the game's own test stands.
inline float GuestF(uint8_t* base, uint32_t addr) {
  const uint32_t u = __builtin_bswap32(*reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(base, addr)));
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}
inline void SoundGate(PPCContext& ctx, uint8_t* base, float frames) {
  if (frames == 1.0f) return;
  const float t = GuestF(base, ctx.r30.u32);
  const float half = GuestF(base, ctx.r26.u32);
  const float k = GuestF(base, 0x821C3110u);
  const float next = static_cast<float>(std::fma(ctx.f31.f64, static_cast<double>(k), static_cast<double>(t)));
  int n = 0;
  if (t >= 0.0f && next >= 0.0f)
    n = ::hod::framestep::MultiplesIn(static_cast<int>(t * half), static_cast<int>(next * half), 7);
  ctx.cr0.eq = n > 0 ? 1 : 0;
}

// The functions with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls
// them (r3 = the object, f1 = dt in seconds). With frames == 1.0f each is the game's function bit for bit.
void RunBomb(PPCContext& ctx, uint8_t* base, float frames);   // sub_822D7050
void RunPart(PPCContext& ctx, uint8_t* base, float frames);   // sub_822A53D8
void RunPart2(PPCContext& ctx, uint8_t* base, float frames);  // sub_822A5AF8

}  // namespace hod::fs_menace
