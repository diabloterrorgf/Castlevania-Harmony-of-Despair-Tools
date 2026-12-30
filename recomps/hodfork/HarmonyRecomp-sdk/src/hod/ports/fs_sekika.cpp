// openhod: the shot Brauner's sekika makes, with its per-frame steps scaled by the frame time (fs_sekika.h;
// framestep.h). The labels in the comments are the game's addresses (title update 2).
//
// sub_824A9568 is the update (vt+0x68 of 0x821EABA8, f1 = dt kept in f29) of the seven objects the sekika (p_sekika,
// its update 824A85E0) makes. The function is its generated body (fs_sekika_shot.inc, written by gen_fs_sekika.py from
// the codegen) with one line added right before each instruction that takes a per-frame step. The game
// (824823A0, vt+0x1C) moves the object by velocity (+68/+72) * dt, then calls this with the same dt. Its states (+404)
// and what stepped once a call:
//   0 start (one call). 1 fly out: +428 (vy) x0.85 824AA0A4, until it is 8 or less.
//   2 hover: vx goes to +424 by 960 * dt; the bob +428 += +436 (about +-2 pi) 824A9CB8, turned round at +-120 (+-150
//     with the game's flag +4036); sound 320 on int(+452 * 60) % 60 == 0 824A99C4; after +456 (7) seconds, or in
//     another map cell than it came from, it fades by 600 * dt.
//   3 pushed back by a hit (824AA6A8): vx, vy x0.95 824A98A8 / 824A98B8, until the speed is 5 or less, then 2.
//   4 broken (824AA758): vx, vy x0.85 824A9674 / 824A969C; an effect each time +456 passes 0.2 + random(-0.05, 0.05),
//     the random number new every call 824A96D0; fades by 200 * dt. 5 gone.
// -> the factors Factor(c, frames), the bob Step(c, frames), the sound framestep::FramesBetween on its timer, the
//    random wait with the chance of `frames` rolls (WaitRoll).
// Left as the game has them: the timers +452/+456, the fades +480, the size +464 and vx in state 2 (all with dt
// already), the turn of the bob (it stops at the limit and turns there), and what a state's start or end sets once.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_sekika.cpp): plain C functions instead of hooks,
// the test's fakes for every function the body calls.
#include "fs_sekika.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
// (what the body calls: the test's fakes)
REX_EXTERN(__savegprlr_26);
REX_EXTERN(__restgprlr_26);
REX_EXTERN(sub_82223348);
REX_EXTERN(sub_822328E8);
REX_EXTERN(sub_82232BA0);
REX_EXTERN(sub_82233D28);
REX_EXTERN(sub_8224AE48);
REX_EXTERN(sub_82250A78);
REX_EXTERN(sub_82250AD8);
REX_EXTERN(sub_8225CEC0);
REX_EXTERN(sub_823C3150);
REX_EXTERN(sub_824AAC00);
REX_EXTERN(sub_824AAE38);
REX_EXTERN(sub_825C0958);
REX_EXTERN(sub_825FC4B0);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_sekika {

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_sekika_shot.inc"
}

}  // namespace hod::fs_sekika

// The hook: dt is the function's f1 (it keeps it in f29 and adds it to its timers).
PORT_FUNC(sub_824A9568) {
  hod::fs_sekika::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
