// openhod: Yorick's skull with its roll scaled by the frame time (fs_f_yorickskull.h; framestep.h). The addresses are the
// game's (title update 2).
//
// sub_824F7EB8 is the skull's update (vt+0x68 of 0x821ED4D8, f1 = dt, kept in f29): Yorick's and soul 20's. What stepped
// once a call (state +420 = 1):
//   the angle +444 -= +448 824F8410; +448 = vx * 0.003, made anew each call (* 0.96 past +-0.01) -> Step
// Looks only: the angle goes to the picture, and nothing else reads it.
// Left as the game has them: gravity (vy += 300 * dt) and, for a kicked skull (+356 = 2), its own (+468 += 300 * dt up to
// 600, vy += +468 * dt); the timers +432 (5 s) and of the seven pictures at +360 (8224AE48, dt); what is made anew each
// call: the side +440, the damage +24 from the speed, the place of the trail +52 and of the light +408; what a hit by the
// player's kick does (the speed set to 250, 824F81E0) and what is done once (state 0, the stop under 10 px/s).
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_f_yorickskull.cpp): a plain C function instead of the
// hook, the test's fakes for every function the body calls.
#include "fs_f_yorickskull.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
using rex::i64;
// (what the body calls: the test's fakes)
REX_EXTERN(__savegprlr_21);
REX_EXTERN(__restgprlr_21);
REX_EXTERN(__savefpr_28);
REX_EXTERN(__restfpr_28);
REX_EXTERN(sub_822328E8);
REX_EXTERN(sub_82232AB0);
REX_EXTERN(sub_82232BA0);
REX_EXTERN(sub_82234D08);
REX_EXTERN(sub_82234F48);
REX_EXTERN(sub_8224AE48);
REX_EXTERN(sub_82250AD8);
REX_EXTERN(sub_82367E00);
REX_EXTERN(sub_823C4E00);
REX_EXTERN(sub_82454930);
REX_EXTERN(sub_824F97A8);
REX_EXTERN(sub_825C0408);
REX_EXTERN(sub_825FC4B0);
REX_EXTERN(sub_82755380);
REX_EXTERN(sub_82755460);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_f_yorickskull {

using ::hod::fs_f_shots::StepF;

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_f_yorickskull.inc"
}

}  // namespace hod::fs_f_yorickskull

// The hook: dt is the function's f1.
PORT_FUNC(sub_824F7EB8) {
  hod::fs_f_yorickskull::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
