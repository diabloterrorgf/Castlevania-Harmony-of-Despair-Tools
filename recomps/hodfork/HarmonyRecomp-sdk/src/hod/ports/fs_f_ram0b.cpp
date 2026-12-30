// openhod: the beam ram0b with its per-frame steps scaled by the frame time (fs_f_ram0b.h; framestep.h). The addresses
// are the game's (title update 2).
//
// sub_8250C730 is the beam's update (vt+0x68 of 0x821EE0C0, f1 = dt, kept in f27): the Nova Skeleton's, his soul's and
// the spell Piercing Beam's. What stepped once a call (state +1092 = 1):
//   the length +1192 += 0.05 * its goal +1188 until it is there 8250CF4C (20 frames; past it, it takes the goal)
//                                                                                                -> Step
//   the thickness +1196 += t^2 until 1 8250CF64, t = the timer +1156 (22 frames)                 -> the same sum (FadeIn)
//   the end, from t > 1: the alpha +1139 (a byte) -= 800 * dt 8250D140, over at 0: by dt, but the byte drops the rest
//     every call                                                                                 -> 840 a second (FadeOut)
// It is gameplay: the hit box is made anew every frame from these two (8250DAA0, vt+0x78: its reach is +1192 and +1200
// times the sprite's sizes, its half height +1196 times one), so at 120 FPS the beam reached its target in half the time.
// Left as the game has them: the timers +1156, +1160, +1164, +1168 and +1172 (+= dt; the pieces and the sparks that come
// every 0.05 s take the 0.05 s off again), the beam's height following a crouching player by 100 px/s, the thickness at
// the end (-= 3 * dt), the search for the wall and the goal +1188 (made anew each call), and what is done once (the
// start, its sound). The pieces' own steps 8250D270 and 8250D628 are by dt.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_f_ram0b.cpp): a plain C function instead of the hook,
// the test's fakes for every function the body calls.
#include "fs_f_ram0b.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
using rex::i64;
// (what the body calls: the test's fakes)
REX_EXTERN(__savegprlr_23);
REX_EXTERN(__restgprlr_23);
REX_EXTERN(__savefpr_27);
REX_EXTERN(__restfpr_27);
REX_EXTERN(sub_82250AD8);
REX_EXTERN(sub_823C2468);
REX_EXTERN(sub_823C2720);
REX_EXTERN(sub_823D7260);
REX_EXTERN(sub_82448730);
REX_EXTERN(sub_82448998);
REX_EXTERN(sub_8250D270);
REX_EXTERN(sub_8250D628);
REX_EXTERN(sub_8250DD30);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_f_ram0b {

using ::hod::fs_f_shots::StepF;

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_f_ram0b.inc"
}

}  // namespace hod::fs_f_ram0b

// The hook: dt is the function's f1.
PORT_FUNC(sub_8250C730) {
  hod::fs_f_ram0b::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
