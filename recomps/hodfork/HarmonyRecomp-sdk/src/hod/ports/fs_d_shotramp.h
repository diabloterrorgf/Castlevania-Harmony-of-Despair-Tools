// openhod: Brauner's beam with its per-frame steps scaled by the frame time (T-recomp-fork-gfx-pacing;
// OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): `sub_824A0730`, vt+0x68 of the class with vtable 0x821EA720 (made by
// 824A0160 in the beam emitter 8249F430, which Brauner owns: 8249F1B0 in his set-up 82268C80), and `sub_824A1600`, the
// update of one segment of its tail, which only it calls; whole-function copy-ports (gen_fs_d_shotramp.py;
// fs_d_shotramp.cpp says what each step was and became).
#pragma once

#include <cstdint>
#include <cstring>

#include <rex/ppc/context.h>

#include "../guestaddr.h"
#include "framestep.h"

extern "C" REX_FUNC(sub_824A1C20);  // (r3 = the beam): makes one spark at its position

namespace hod::fs_d_shotramp {

// The ports' added lines; with frames == 1.0f each leaves everything as it is.
// An additive step c in an FPR (a float, as lfs loaded it) -> Step(c, frames).
inline void StepF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(::hod::framestep::Step(static_cast<float>(f.f64), frames));
}
// A per-frame factor c in an FPR -> Factor(c, frames) = c ^ frames.
inline void FactorF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(::hod::framestep::Factor(static_cast<float>(f.f64), frames));
}

// The frame numbers k % period == 0 this call owns on the beam's timer at r31 + `field`: from the value it holds now to
// the one this call stores later (the game's fadds with dt = f31), so consecutive calls tile them.
inline int Crossed(PPCContext& ctx, uint8_t* base, uint32_t field, int period) {
  uint32_t u = __builtin_bswap32(*reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(base, ctx.r31.u32 + field)));
  float t;
  std::memcpy(&t, &u, 4);
  const float next = static_cast<float>(static_cast<double>(t) + ctx.f31.f64);
  return ::hod::framestep::FramesBetween(t, next, period);
}

// State 2 (0x824A0CE8): the game adds dt to +2092 and makes a spark when it is >= 0.01 s, then takes 0.01 off: at 60 FPS
// that is every call (60 a second), at 120 FPS 100 a second. Off the original step the branch's "no spark" (cr6.lt) is
// "no 60 FPS frame of the timer +2084 crossed" (+2084 grows by dt at 0x824A1324 in every state 2 call). +2092
// decides nothing off the original step (0.01 is taken off per spark made) and nothing else reads it.
inline void SparkGate(PPCContext& ctx, uint8_t* base, float frames) {
  if (frames == 1.0f) return;
  ctx.cr6.lt = Crossed(ctx, base, 2084, 1) > 0 ? 0 : 1;
}
// ... and the call that crosses n > 1 frames (below 60 FPS) makes n sparks.
inline void MoreSparks(PPCContext& ctx, uint8_t* base, float frames) {
  if (frames == 1.0f) return;
  for (int n = Crossed(ctx, base, 2084, 1); n > 1; --n) {
    ctx.r3.u64 = ctx.r31.u64;
    sub_824A1C20(ctx, base);
  }
}
// ... and with a spark, the sound 312 on every 8th frame number (cr0.eq = play).
inline void SoundGate(PPCContext& ctx, uint8_t* base, float frames) {
  if (frames == 1.0f) return;
  ctx.cr0.eq = Crossed(ctx, base, 2084, 8) > 0 ? 1 : 0;
}

// State 5 (0x824A07DC): the three sprites' alpha byte becomes int(alpha - 200 dt). At 60 FPS the 3.33 always costs a
// whole 4 (the byte has no fraction), so the fade is 240 a second; at other rates the lost fraction gives another speed
// (120 FPS: the same 240, 144 FPS: 288, 30 FPS: 210). Off the original step: 4 for each 60 FPS frame crossed on the
// state's own timer +2088 (0 when the beam is made, += dt at 0x824A0970). f0 = 0 and f13 = the new alpha make the
// game's f0 = -(f31 * f0 - f13) exactly that; past 0 the game's own test (0x824A07F4) ends the fade.
inline void FadeByte(PPCContext& ctx, uint8_t* base, float frames) {
  if (frames == 1.0f) return;
  ctx.f13.f64 -= 4.0 * Crossed(ctx, base, 2088, 1);
  ctx.f0.f64 = 0.0;
}

// The functions with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls
// them (r3 = the beam, f1 = dt in seconds; the segment also r4 = its number). With frames == 1.0f each is the game's
// function bit for bit.
void Run(PPCContext& ctx, uint8_t* base, float frames);         // sub_824A0730
void RunSegment(PPCContext& ctx, uint8_t* base, float frames);  // sub_824A1600

}  // namespace hod::fs_d_shotramp
