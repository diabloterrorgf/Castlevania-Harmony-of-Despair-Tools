// openhod: Aliorumnas's shot with its per-frame steps scaled by the frame time (fs_f_alioshot.h; framestep.h). The
// addresses are the game's (title update 2).
//
// sub_824EAC98 is the shot's update (vt+0x68 of 0x821ECA30, f1 = dt, kept in f30). What stepped once a call (state +676):
//   1 flying: from 0.5 s on the fade +712 (an int) += 8 824EB05C; the shot is gone (3) at 255, 32 frames later, and hits
//     until then (its hit box 824EB2A8 goes by +720)              -> the 1/480 s its timer crosses (EndFade)
//   1 its two trail pictures' fades +376 and +408 += 8, inside 824EB1B8, called for each 824EB104 -> TrailStep
//   2 after a hit: the fade +712 += 400 * dt 824EAE68, gone at 204: by dt, but the int drops the rest every call
//                                                                 -> 360 a second as at 60 FPS (HitFade)
// Left as the game has them: the timer +684 (+= dt; in state 2 a puff 824EB540 every 0.05 s), state 2's trail fade +376
// (+= 800 * dt), the pictures' sides and the trail's place behind the shot (made anew each call), the end after 10 s, and
// what a state does once (0, 2's first call, 3).
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_f_alioshot.cpp): a plain C function instead of the
// hook, the test's fakes for every function the body calls.
#include "fs_f_alioshot.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
using rex::i64;
// (what the body calls: the test's fakes)
REX_EXTERN(__savegprlr_27);
REX_EXTERN(__restgprlr_27);
REX_EXTERN(sub_823C3150);
REX_EXTERN(sub_82454930);
REX_EXTERN(sub_824EB540);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_f_alioshot {

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
  float trail = 0.0f;
#include "fs_f_alioshot.inc"
}

}  // namespace hod::fs_f_alioshot

// The hook: dt is the function's f1.
PORT_FUNC(sub_824EAC98) {
  hod::fs_f_alioshot::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
