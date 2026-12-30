// openhod: the Ghost soul's per-frame steps scaled by the frame time (T-recomp-fork-gfx-pacing; framestep.h; fs_f_dllsteps.h).
// The addresses are those of the game's DLL dllshotsoulfcghost, which this file is compiled into (CMakeLists.txt).
//
// The update of the Ghost soul's shot (its vtable 0x83F01DB8 + 36), the DLL's twin of the homing ghost 8257B6E0
// (fs_homing.cpp); called and laid out as the Bat soul's (fs_f_dllbat.cpp). What stepped once a call:
//   state 3 step 2 (brake): speed x0.95 (the velocity is set from it), until it is under +836     83F12068
//   state 3 step 1: speed += 2, capped at 80                                                      83F1217C
//   state 3 step 1: heading toward the target by 0.03, with a snap                                83F12148 / 83F12268
//   state 2: speed toward +836 by 0.5, with a snap                                                83F12404 / 83F12418
//   state 2: heading toward the circle's point by 0.03, with a snap                               83F1257C / 83F12740
//   states 2 and 3: the visible byte +880 flips every call while it vanishes; state 2: appears    83F1222C / 83F12458
//   state 2: the search roll, 1 in 100 a call                                                     83F125D8..83F125F8
// -> Step, Factor, Blink, RollRange + RollHit (fs_f_dllsteps.h). Left as the game has them: the timers and the circle's
// angle (by dt), the speed's random part, the values set at a state change.
//
// fs_f_dllghost.inc is the function's generated body with one line added at each step (gen_fs_f_dlls.py). HOD_PORT_TEST builds the
// file for its test: a plain C function, the test's fakes for what the body calls.
#include "fs_f_dllsteps.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
using rex::f32;
using rex::f64;
#endif
#define PORT_FUNC(name) extern "C" REX_FUNC(name)

// What the body calls: the module's own functions.
REX_EXTERN(__savegprlr_21);
REX_EXTERN(__restgprlr_21);
REX_EXTERN(__savefpr_28);
REX_EXTERN(__restfpr_28);
REX_EXTERN(sub_83F12920);
REX_EXTERN(sub_83F18CB8);
REX_EXTERN(sub_83F18D98);
REX_EXTERN(sub_83F18E78);

namespace hod::fs_f_dllghost {

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_f_dllghost.inc"
}

}  // namespace hod::fs_f_dllghost

// The port as the module calls it: dt is the function's f1.
PORT_FUNC(sub_83F11F78) {
  hod::fs_f_dllghost::Run(ctx, base, hod::fs_f_dlls::Frames(static_cast<float>(ctx.f1.f64)));
}
