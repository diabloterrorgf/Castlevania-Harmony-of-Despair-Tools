// openhod: the step lines the batch G copy-ports share (gen_fs_g.py; fs_g_gergoth, fs_g_effects, fs_g_skills,
// fs_g_menus; T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h), on top of batch F's
// (fs_f_partsteps.h). With frames == 1.0f each leaves its register as it is.
#pragma once

#include <cmath>
#include <cstdint>

#include "fs_f_partsteps.h"

namespace hod::fs_g {

using namespace ::hod::fs_f_parts;

// A per-frame factor c in an FPR (a float) -> c ^ frames.
inline void FactorF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(::hod::framestep::Factor(static_cast<float>(f.f64), frames));
}
// The share k (0 to 1) of the way to its goal a value goes per frame -> 1 - (1 - k) ^ frames.
inline float Blend(float k, float frames) { return 1.0f - ::hod::framestep::Factor(1.0f - k, frames); }
inline void BlendF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(Blend(static_cast<float>(f.f64), frames));
}
inline void BlendV(PPCVRegister& v, float frames) {  // ... in every lane of a vector
  if (frames == 1.0f) return;
  for (int i = 0; i < 4; ++i) v.f32[i] = Blend(v.f32[i], frames);
}
// c * t in `f`, a step that grows with the timer `t` (seconds, after its own step) -> c * what the game's frames in this
// call would have added of t (RampAfter), where the game keeps c * t itself, too.
inline void RampProduct(PPCRegister& f, const PPCRegister& t, float frames) {
  if (frames == 1.0f || !(t.f64 > 0.0)) return;
  PPCRegister ramp = t;
  RampAfter(ramp, frames, kSecond);
  f.f64 = static_cast<double>(static_cast<float>(f.f64 * (ramp.f64 / t.f64)));
}
// An int that the game has just to lower by `step` (r still holds the old value and the game's own code takes `step`
// off): lowered by step * frames, rounded.
inline void FadeBy(PPCRegister& r, int step, float frames) {
  if (frames != 1.0f) r.s64 += step - static_cast<int>(std::lround(static_cast<float>(step) * frames));
}

// The game's test for an event at every `period`-th number is `number - multiple` == 0, `multiple` being the largest
// one not above the number. Each of these makes that difference 0 when the event is this call's, and not 0 when it is
// not. Calls tile their numbers, so no event is lost or doubled at any frame time.
inline void Hit(PPCRegister& multiple, const PPCRegister& number, bool hit) { multiple.s64 = number.s64 + (hit ? 0 : 1); }

// The number is int(t * 60) of a timer `t` that gets its dt later in this call.
inline void EveryBefore(PPCRegister& multiple, const PPCRegister& number, int period, const PPCRegister& t,
                        const PPCRegister& dt, float frames) {
  if (frames == 1.0f) return;
  const float t0 = static_cast<float>(t.f64), t1 = static_cast<float>(t.f64 + dt.f64);
  Hit(multiple, number, ::hod::framestep::FramesBetween(t0, t1, period) > 0);
}
// ... of a timer that has just got its dt (`t_old`: before it).
inline void EveryAfter(PPCRegister& multiple, const PPCRegister& number, int period, float t_old, const PPCRegister& t,
                       float frames) {
  if (frames == 1.0f) return;
  const int lo = static_cast<int>(t_old * 60.0f), hi = static_cast<int>(static_cast<float>(t.f64) * 60.0f);
  Hit(multiple, number, ::hod::framestep::MultiplesIn(lo + 1, hi + 1, period) > 0);
}
// The number is a count of the game's frames that this call has just raised by `n` (NewFrames; `count` is the new one).
inline void NthAfter(PPCRegister& multiple, const PPCRegister& count, int period, int n, float frames) {
  if (frames == 1.0f) return;
  Hit(multiple, count, ::hod::framestep::MultiplesIn(count.s32 - n + 1, count.s32 + 1, period) > 0);
}
// ... that this call raises by `n` later (`count` is the old one).
inline void NthBefore(PPCRegister& multiple, const PPCRegister& count, int period, int n, float frames) {
  if (frames == 1.0f) return;
  Hit(multiple, count, ::hod::framestep::MultiplesIn(count.s32, count.s32 + n, period) > 0);
}

// A timer in guest memory, as the register the game would load it into.
inline PPCRegister TimerAt(uint8_t* base, uint32_t at) {
  PPCRegister t{};
  LoadF(t, base, at);
  return t;
}
// The object manager's dt this frame, for a function that gets none (a draw): the frame time times the time scale
// (fs_brauner.cpp says where the game makes it).
inline float ObjectDt(uint8_t* base) { return ReadF(base, 0x8291CC50) * ReadF(base, 0x8291CC38); }

}  // namespace hod::fs_g
