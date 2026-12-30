// openhod: the flame of the breath emitter with its per-frame steps scaled by the frame time (fs_d_shotfriction.h;
// framestep.h). The addresses are the game's (title update 2).
//
// Who makes it: the emitter 8249A4C8 with kind +404 = 0, made by the White Dragon (wdrag 823689C8, its breath), the
// Minotaur (minoHD 82337340), the Spittle Bone (boosk 822F7658, its spit) and the built-in shot type 8 id 4
// (8248CD30). (The Frozen Shade's emitter has kind 1: another class, 824DC3F0, whose move 824DCFA0
// and update 824DC668 are ported in fs_d_icebreath.cpp; the emitter itself in fs_d_breathemit.cpp.)
//
// The function is its generated body (fs_d_shotfriction.inc, written by gen_fs_d_shotfriction.py from the codegen) with
// one line added at each per-frame step. dt: the object's move 824823A0 (vt+0x1C) moves the position by velocity * dt,
// puts dt back into f1 (824824B8) and calls vt+0x68 (824824D4); the flame keeps it in f31. What stepped once a call
// (state +380):
//   state 1 (flying): the speed +396 -= +388 * t * t (t = +384), and 3 times that again when the flame is farther than
//                     its range +376 from its start (8249B5B0, 8249B5E0); not below 10            -> Step (f11, once
//                     for both)
//   state 2 (it hit; set by vt+0x84 8249C240): vx and vy 5 toward 0, stopping there (8249B2A8, 8249B338, 8249B3E8,
//                     8249B478)                                                                   -> Step
// Left as the game has them: the timer +384 and the size +404 += +408 * dt; the fade +400 -= 500 * dt (it ends states 1
// and 2); the velocity of state 1, set anew each call from the direction and the speed; the push away from a wall
// (+424/+428, up to 15 px deep, times 8 px/s added to that new velocity: a velocity, not a step); state 0 (one call: the
// rolls).
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_d_shotfriction.cpp): a plain C function instead of
// the hook, the test's fakes for every function the body calls.
#include "fs_d_shotfriction.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
// (what the body calls: the test's fakes)
REX_EXTERN(__savegprlr_25);
REX_EXTERN(__restgprlr_25);
REX_EXTERN(sub_823C2720);
REX_EXTERN(sub_823C2D80);
REX_EXTERN(sub_82454930);
REX_EXTERN(sub_824F19D0);
REX_EXTERN(sub_825C0408);
REX_EXTERN(sub_825C08C8);
REX_EXTERN(sub_825C0958);
REX_EXTERN(sub_82755380);
REX_EXTERN(sub_82755460);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_d_shotfriction {

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_d_shotfriction.inc"
}

}  // namespace hod::fs_d_shotfriction

PORT_FUNC(sub_8249B160) {
  hod::fs_d_shotfriction::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
