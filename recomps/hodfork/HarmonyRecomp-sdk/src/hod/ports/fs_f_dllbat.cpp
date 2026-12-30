// openhod: the Bat soul's per-frame steps scaled by the frame time (T-recomp-fork-gfx-pacing; framestep.h; fs_f_dllsteps.h).
// The addresses are those of the game's DLL dllshotsoulfcbat, which this file is compiled into (CMakeLists.txt).
//
// The update of the Bat soul's shot (its vtable 0x83D81DB8 + 36), the DLL's twin of the homing bat 82579C00 (fs_homing.cpp).
// The exe's wrapper calls it once a frame with f1 = dt (82490310, after the move by velocity * dt; SHOT_MODULE_CONTRACT.md
// s9); it keeps dt in f29. The shot: state +792 (0 spawn, 1 set up, 2 circle the player, 3 attack, 4 end), state 3's step
// +796, position +92 / +96, velocity +100 / +104, speed +832 and its target +836, heading +852. What stepped once a call:
//   state 3 step 3 (brake): speed and velocity x0.85, until the speed is under +836           83D920A4..83D920B4
//   state 3 step 2: speed += 40, capped at 400                                                83D92104
//   state 3 step 1 (drift, 0.5 s on its timer): velocity x0.95                                 83D921B4 / 83D921B8
//   state 2: speed toward +836 by 1, with a snap                                              83D92378 / 83D9238C
//   state 2: heading toward the circle's point by 0.05, with a snap                           83D92534 / 83D9272C
//   state 2: the part's visible byte +880 (part +41) flips every call while the timer +876 runs up to 0.5 s (appearing)
//     or down to 0 (vanishing)                                                                83D923D8 / 83D926F0
//   state 2: the search for a target starts when random(0, 100) is 0, a chance of 1 in 100 a call, once +856 has run out
//                                                                                             83D92590..83D925B0
// -> Step, Factor, Blink, RollRange + RollHit (fs_f_dllsteps.h). The caps and snaps are the game's own compares.
// Left as the game has them: the timers +844, +856, +876 and the circle's angle +840 (by dt), the speed's random +-6 in
// state 2 (drawn anew each call around the same middle), the kick when an attack starts (velocity - direction * 100) and
// the values set at a state change, the cap at the distance to the point.
//
// fs_f_dllbat.inc is the function's generated body with one line added at each step (gen_fs_f_dlls.py). HOD_PORT_TEST builds the
// file for its test: a plain C function, the test's fakes for what the body calls.
#include "fs_f_dllsteps.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
using rex::f32;
using rex::f64;
#endif
#define PORT_FUNC(name) extern "C" REX_FUNC(name)

// What the body calls: the module's own functions.
REX_EXTERN(__savegprlr_22);
REX_EXTERN(__restgprlr_22);
REX_EXTERN(__savefpr_28);
REX_EXTERN(__restfpr_28);
REX_EXTERN(sub_83D94728);
REX_EXTERN(sub_83D98CA8);
REX_EXTERN(sub_83D98D88);
REX_EXTERN(sub_83D98F60);

namespace hod::fs_f_dllbat {

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_f_dllbat.inc"
}

}  // namespace hod::fs_f_dllbat

// The port as the module calls it: dt is the function's f1.
PORT_FUNC(sub_83D91F88) {
  hod::fs_f_dllbat::Run(ctx, base, hod::fs_f_dlls::Frames(static_cast<float>(ctx.f1.f64)));
}
