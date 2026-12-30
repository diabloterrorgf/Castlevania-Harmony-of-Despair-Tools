// The steps a DLC enemy's own code takes once a call, by the frame time (120 FPS and any other rate than 60): what
// hodlib/framesteps.py adds to a clone's generated code. The same lines as OpenHoD's ports of the game's own DLLs
// (its src/hod/ports/fs_f_dllsteps.h and framestep.h: the forms have to stay the same). A clone's DLL is built by the
// tools, so those ports are not in it.
//
// Included into the generated code after its own headers (PPCRegister is theirs). No Windows header here.
#pragma once

#include <cmath>

// The 60 FPS frames a call with this dt is worth: the game program's own answer (openhod_fs_frames; exactly 1 at the
// frame rate setting 60, as an online match has). 1 in a game without that function (hodai_steps.cpp).
extern "C" float hodai_fs_frames(float dt);

namespace hodai_steps {
// Each leaves its register as it is with frames == 1.
inline void StepF(PPCRegister& f, float frames) {   // `+= c` a call: c in an FPR
  if (frames != 1.0f) f.f64 = static_cast<double>(static_cast<float>(f.f64) * frames);
}
inline void FactorF(PPCRegister& f, float frames) {   // `*= c` a call
  if (frames != 1.0f) f.f64 = static_cast<double>(std::pow(static_cast<float>(f.f64), frames));
}
// An event at every `period`-th frame number of a timer `t` that gets its dt later in this call. The game tests
// `number - multiple` == 0: made 0 when a multiple of the period is in the numbers this call owns, else not 0.
inline void EveryBefore(PPCRegister& multiple, const PPCRegister& number, int period, const PPCRegister& t,
                        const PPCRegister& dt, float frames) {
  if (frames == 1.0f) return;
  const float t0 = static_cast<float>(t.f64), t1 = static_cast<float>(t.f64 + dt.f64);
  bool hit = false;
  if (t0 >= 0.0f && t1 >= 0.0f) {
    const int lo = static_cast<int>(t0 * 60.0f), hi = static_cast<int>(t1 * 60.0f);   // (owns lo .. hi - 1)
    hit = hi > lo && (hi - 1) / period - (lo - 1 + period) / period + 1 > 0;
  }
  multiple.s64 = number.s64 + (hit ? 0 : 1);
}
}  // namespace hodai_steps
