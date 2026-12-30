// openhod: what the fixed-step copy-ports inside the game's own DLLs share (gen_fs_f_dlls.py; fs_f_dllbat, fs_f_dllcrow,
// fs_f_dllghost, fs_f_dllkillerfish, fs_f_dllgaibon, fs_f_dllukoback, fs_g_dll*; T-recomp-fork-gfx-pacing; framestep.h).
//
// Each game DLL is its own library with its own generated code (generated/<module>), so each port is compiled into that
// module's target (CMakeLists.txt): a strong sub_X over the module's generated weak one, which its function table and its
// direct calls then use. framestep.h's settings are inline variables of the game program: a library would get its own copy
// that nobody sets. So a port here asks the program for the frames of its dt, by the name openhod_fs_frames
// (fs_f_dllframes.cpp). Never call framestep::Frames or OriginalStep in a file that goes into a DLL target.
#pragma once

#include <cmath>
#include <cstdint>

#include <rex/ppc/context.h>

#include "framestep.h"
#if !defined(HOD_PORT_TEST)
#include "../chars/portexport.h"
#endif

namespace hod::fs_f_dlls {

// The 60 FPS frames a call with this dt is worth (the program's framestep::Frames). A program without the function: 1,
// the game's own step.
inline float Frames(float dt) {
#if defined(HOD_PORT_TEST)
  return ::hod::framestep::Frames(dt);
#else
  using Fn = float (*)(float dt);
  static const Fn fn = ::openhod::PortExport<Fn>("frame step", "openhod_fs_frames");
  return fn ? fn(dt) : 1.0f;
#endif
}

// The added lines; with frames == 1.0f each leaves its register as it is.
// An additive step c in an FPR (a float, as lfs loaded it) -> Step(c, frames).
inline void StepF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(::hod::framestep::Step(static_cast<float>(f.f64), frames));
}
// A per-frame factor c in an FPR -> c ^ frames.
inline void FactorF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(::hod::framestep::Factor(static_cast<float>(f.f64), frames));
}
// ... a factor the game keeps as a double.
inline void FactorD(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = std::pow(f.f64, static_cast<double>(frames));
}

// A part that is shown and hidden in turn, once a call: r = the byte the game is about to flip. It flips only in a call
// whose timer crosses a 1/60 s (at most once a call, so below 60 FPS every call flips); otherwise r is flipped here and
// the game flips it back. t0, t1: the timer before and after this call; calls tile it, so no crossing is lost. The 0.3
// keeps the usual rates' values (halves, quarters, twelfths of a frame) off the whole numbers.
inline void Blink(PPCRegister& r, double t0, double t1, float frames) {
  if (frames == 1.0f) return;
  const auto frame = [](double t) { return std::floor(static_cast<double>(static_cast<float>(t)) * 60.0 + 0.3); };
  if (frame(t0) == frame(t1)) r.u64 = r.u32 == 0 ? 1 : 0;
}

// A chance of 1 in n a call, rolled as random(0, n) == 0 (n exclusive): 1 in n / frames. The bat, crow and ghost test
// (roll + 200) % 200, so a roll over the larger range counts only when it is 0.
inline void RollRange(PPCRegister& n, float frames) {
  if (frames == 1.0f) return;
  const double v = frames > 0.0f ? std::floor(static_cast<double>(n.s32) / static_cast<double>(frames) + 0.5) : 1e6;
  n.s64 = static_cast<int64_t>(v < 1.0 ? 1.0 : v > 1e6 ? 1e6 : v);
}
inline void RollHit(PPCRegister& roll, float frames) {
  if (frames != 1.0f && roll.u32 != 0) roll.u64 = 1;
}

// An event at every `period`-th 60 FPS frame number of a timer `t` that gets its dt later in this call. The game tests
// `number - multiple` == 0 (`multiple`: the largest multiple of the period not above the number); this makes it 0 when
// the call owns such a number and not 0 when it does not.
inline void EveryBefore(PPCRegister& multiple, const PPCRegister& number, int period, const PPCRegister& t,
                        const PPCRegister& dt, float frames) {
  if (frames == 1.0f) return;
  const float t0 = static_cast<float>(t.f64), t1 = static_cast<float>(t.f64 + dt.f64);
  multiple.s64 = number.s64 + (::hod::framestep::FramesBetween(t0, t1, period) > 0 ? 0 : 1);
}

}  // namespace hod::fs_f_dlls
