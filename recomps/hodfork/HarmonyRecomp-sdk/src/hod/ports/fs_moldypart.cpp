// openhod: the Moldy Corpse's part updates with their per-frame steps scaled by the frame time (fs_moldypart.h;
// framestep.h). The labels in the comments are the game's addresses (title update 2).
//
// The think (sub_8232ED70) calls sub_8232FA00(obj, i) for its parts 0-3 once a call from the rise on: bits that float
// up from it, swing and fade. The function is its generated body (fs_moldypart_update.inc, written by
// gen_fs_moldypart.py from the codegen) with one line added right before each instruction that takes a per-frame step.
// A part (obj + 0xF3A8 + 48 i) with age 0 starts at the corpse (one call); then, once a call:
//   the angle +20 += random(0.1, 1) * +40 * 0.04 8232FC94 (+40 turns round past +-pi/4)
//   x += +8 (sin(angle - pi/2)) * random(0.5, 1.5) 8232FDC8
//   y += +12 * +24 8232FE44, + age * 0.012 8232FE64, - sin(angle - pi/2) * 0.6 8232FE70
//   the fade +32 += 8 once the age passes 200 8232FEA4; alpha 255 - fade, hidden below 0
//   the age +16 += 0.8 8232FF68
// -> all additive: Step(c, frames).
// Left as the game has them: what the start sets once, the turn of the swing, and the hiding (each call once faded
// out).
//
// At its death it calls sub_8232FF80(obj, i, side) for parts 4 and 5 once a call (fs_moldypart_throw.inc). The first
// call places the part and rolls its direction (+44 = 1); then, once a call:
//   x += +8 8233008C; y += +12 * +24 823300C8, + age * 0.05 823300E8
//   it ends when the age passes random(5, 10) * (i - 4) + 20, rolled anew every call 82330148: three trail effects
//   (82330600), the sprite hidden, sound 100, +44 = 2 (all once; each later call hides it again)
//   the age +16 += 1 82330300
// -> Step(c, frames); the fall is the sum of the frames' own values (FallV); the end is decided once a 60 FPS frame
//    (EndGate), so the sound and the effects still come once, after as long.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_moldypart.cpp): the test's
// fakes for every function the body calls.
#include "fs_moldypart.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
// (what the body calls: the test's fakes)
REX_EXTERN(__savegprlr_25);
REX_EXTERN(__restgprlr_25);
REX_EXTERN(__savefpr_28);
REX_EXTERN(__restfpr_28);
REX_EXTERN(sub_822400E0);
REX_EXTERN(sub_82242798);
REX_EXTERN(sub_82250AD8);
REX_EXTERN(sub_82271ED0);
REX_EXTERN(sub_82330600);
REX_EXTERN(sub_82454930);
REX_EXTERN(sub_825C0958);
REX_EXTERN(sub_82755460);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#endif

namespace hod::fs_moldypart {

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_moldypart_update.inc"
}

void RunThrow(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_moldypart_throw.inc"
}

}  // namespace hod::fs_moldypart
