// openhod: the skill objects p_mg15 and p_mg14 appear and vanish by the frame time (fs_mgappear.h; framestep.h). The
// labels in the comments are the game's addresses (title update 2).
//
// Each function is its generated body (fs_mgappear_*.inc, written by gen_fs_mgappear.py from the codegen) with one line
// added right before the add that takes the per-frame step. The objects are made by 82577520; their updates (vt+0x68)
// are 8257CB58 (p_mg15) and 8257E638 (p_mg14), state +408: 0 wait (+364 += dt until 0.1 s x +392), 1 appear, 2 act,
// 3 vanish. +384 is how much of the object is there (0 to 1): its x scale and alpha (x 255), its y scale is
// 1 + (1 - +384) x 8. What stepped once a call:
//   sub_8257CF10 (p_mg15, state 1):   +384 += 0.125 (0x821DC450) 8257CF38, r3 = 1 once it is >= 1 (scales and colour
//                                     are then set to 1 / 255)
//   sub_8257E988 (p_mg14, state 1):   the same 8257E9B0, but at the end only the colour is set: the scales stay what
//                                     the last step gave, so a step past 1 would leave the object squashed while it acts
//   sub_8257D078 (both, state 3):     +384 -= 0.125 8257D09C, r3 = 1 once it is <= 0 (the object then goes)
// -> Step(0.125, frames), cut to land on 1 / 0 exactly: 8 frames (0.133 s) each at any rate, also when the rate is
//    switched on the way.
//
// dt: the three functions do not use their f1, but it is dt all the same. The updates get dt in f1 (state 0 adds it to
// +364), and on the way to each of the three calls (8257CC98, 8257E730, 8257CBB4, 8257E694) they only copy it to f31:
// no call and no other write of f1 comes before. These four are the only calls of the three functions (no vtable or
// table holds their addresses).
//
// The rest of the two updates has no per-call step: the wait's timer adds dt, its place (+44 / +48) is set anew each
// call from +356 / +360, the draw offsets and animations are set, and state 2 ends with the sprite's animation (byte
// +74, dt-stepped); the shot (+404) and the sound are one-shots.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_mgappear.cpp): plain C functions instead of hooks,
// the test's fakes for every function the bodies call.
#include "fs_mgappear.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::f32;
using rex::f64;
// (what the bodies call: the test's fakes)
REX_EXTERN(__savegprlr_28);
REX_EXTERN(__restgprlr_28);
REX_EXTERN(__savegprlr_29);
REX_EXTERN(__restgprlr_29);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_mgappear {

void RunIn15(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_mgappear_in15.inc"
}

void RunIn14(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_mgappear_in14.inc"
}

void RunOut(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_mgappear_out.inc"
}

}  // namespace hod::fs_mgappear

// The hooks: f1 still holds the calling update's dt (see above).
PORT_FUNC(sub_8257CF10) {
  hod::fs_mgappear::RunIn15(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_8257E988) {
  hod::fs_mgappear::RunIn14(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_8257D078) {
  hod::fs_mgappear::RunOut(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
