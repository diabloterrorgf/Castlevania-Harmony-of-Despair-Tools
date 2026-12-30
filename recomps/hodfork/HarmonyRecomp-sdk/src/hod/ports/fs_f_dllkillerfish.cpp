// openhod: the Killer Fish soul's per-frame steps scaled by the frame time (T-recomp-fork-gfx-pacing; framestep.h; fs_f_dllsteps.h).
// The addresses are those of the game's DLL dllshotpskillerfsoul, which this file is compiled into (CMakeLists.txt).
//
// The update of the Killer Fish soul's shot (its vtable 0x84801D98 + 36), called as the Bat soul's (fs_f_dllbat.cpp); it
// keeps dt in f31. State +792 (1 appear, 2 swim, 3 vanish, 4 end), kind +796, position +92 / +96, velocity +100 / +104,
// heading +820. What stepped once a call:
//   state 2: heading toward the target by 0.15, with a snap (the speed is always 269.73)      848122C8 / 8481230C
//   state 3 (1 s on its timer), +796 set: velocity x0.9                                       84811F04 / 84811F08
//   state 3, +796 clear: heading +-0.015, the side by +808's sign                             84811FE8 / 84811FF0
// -> Step, FactorD (fs_f_dllsteps.h).
// Left as the game has them: the timers +800 and +812 (by dt), the alpha (from the timer), and the trail's timer +816: by
// dt, but set to 0 by the call that finds it above 0.05 s, so the puffs come every 4 calls at 60 FPS (15 a second) and
// every 7 at 120 (17 a second), as every timer in the game that restarts at 0.
//
// fs_f_dllkillerfish.inc is the function's generated body with one line added at each step (gen_fs_f_dlls.py). HOD_PORT_TEST builds the
// file for its test: a plain C function, the test's fakes for what the body calls.
#include "fs_f_dllsteps.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
using rex::f32;
using rex::f64;
#endif
#define PORT_FUNC(name) extern "C" REX_FUNC(name)

// What the body calls: the module's own functions.
REX_EXTERN(__savegprlr_26);
REX_EXTERN(__restgprlr_26);
REX_EXTERN(sub_84810000);
REX_EXTERN(sub_848125D0);
REX_EXTERN(sub_84818B90);
REX_EXTERN(sub_84818B98);
REX_EXTERN(sub_84818C78);

namespace hod::fs_f_dllkillerfish {

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_f_dllkillerfish.inc"
}

}  // namespace hod::fs_f_dllkillerfish

// The port as the module calls it: dt is the function's f1.
PORT_FUNC(sub_84811DD0) {
  hod::fs_f_dllkillerfish::Run(ctx, base, hod::fs_f_dlls::Frames(static_cast<float>(ctx.f1.f64)));
}
