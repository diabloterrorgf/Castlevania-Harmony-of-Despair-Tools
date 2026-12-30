// openhod: batch E, group `parts`: the Ectoplasm's blobs, the pieces of p_es06 and the sluice water's props with their
// per-frame steps scaled by the frame time (fs_e_parts.h; framestep.h). The labels in the comments are the game's
// addresses (title update 2).
//
// Each function is its generated body (fs_e_parts_*.inc, written by gen_fs_e.py from the codegen) with one line added at
// each instruction that takes a per-frame step; everything else is the game's code as the codegen gives it.
//
// dt (each function's f1):
//   sub_822D18F8: one caller, the Ectoplasm's think 822CFF10 (its port fs_ectoplasm.cpp puts dt in f1 before the call);
//     kept at r1+716, and it steps the blob's clock by dt * 60 and its fade by dt * 4000.
//   sub_8249CC70: called only by p_es06's vt+0x68 8249C8E0 (three places, each with `fmr f1,f31` = its own f1, which it
//     adds to its timers too); the vt+0x1C 8249C680 hands its f1 on to 824823A0, which calls vt+0x68 with it.
//   sub_823B6A50: one caller, 823B6778 (`fmr f1,f31` for each prop), called by sluiceWater's update 823B5B60 with its f1
//     (f27), which it adds to its own timer +232.
//
// What stepped once a call:
//   sub_822D18F8 (five blobs of 36 bytes from +0xF4C4: x, y, vx, vy, clock, fade, blink counter, state byte):
//     x += vx, y += vy 822D1CF0 / 822D1D04 (a move per call with no dt: vx = the Ectoplasm's course reversed, length 1,
//     in its swirl; a new random -5 to 5 each call while it dies; vy = -(0.5 to 1.8), set when the blob appears);
//     the blink counter += 1 822D1E0C, the blob hidden while it is odd
//   sub_8249CC70 (60 pieces of 32 bytes from +368: alpha +8, timer +16, state +28):
//     state 1 alpha += 0.1 up to 1 8249CE54; states 2 and 4 alpha -= 0.1 down to 0 8249CE04 / 8249CD14
//   sub_823B6A50 (a log, box, apple or chick of p_drift.opd: state +8, timer +12, x +24, y +28, size +76, angle +80,
//     turn speed +84, drift +88 (0.2 to 0.3 px), sink step +92 (0 to 1 px), sink depth +96, drawn at y + depth):
//     state 5 (it plunges into the lower pool, 0.5 s): depth += sink step 823B6C74
//     state 6 (it comes up and turns upright): depth -= 0.15 823B6ACC, and -= 0.3 more in each call that finds it
//     upright 823B6B78 / 823B6BF8; x -= or += drift 823B6B94 / 823B6C14
// -> additive steps Step(c, frames). The caps and the ends (alpha 1 and 0, depth 0) are the game's own < / > compares, so
//    they hold at every rate; the depth's "below one step: 0" (823B6AC4) compares with the scaled step. The dying blobs'
//    random walk steps by sqrt(frames) (BlobStepX), the blink by the clock's frame numbers (BlinkSteps).
// Left as the game has them:
//   blobs: the clock (dt * 60), the fade (dt * 4000) and the size from the clock; the fade steps when the clock is past
//     random(10, 30), rolled each call: the step is times dt, so it fades as much per second at any rate; the two calls a
//     faded blob waits before it appears again (state byte 2 -> 0 -> 1); the number of blobs (from the zoom and the
//     distance to the camera's centre +0xF4BC, 822CFEB0: not a step); the one-shot sets when a blob appears.
//   p_es06: the timer +16 (dt; the piece goes after 3 s), the sounds 313 and the sets, each once at a state change. Its
//     caller lays at most one piece a call, 14 px after the last (a distance, not a step).
//   props: the angle (dt), state 2's speed += force * dt and x += speed * dt, state 3's x += +72 (set each call to
//     speed * dt, 823B6F40), state 4's fall (260 px/s), state 5's bob (from its timer), the one-shot sets.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_e_parts.cpp): plain C functions instead of hooks,
// the test's fakes for every function the bodies call.
#include "fs_e_parts.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
// (what the bodies call: the test's fakes)
REX_EXTERN(__savegprlr_21);
REX_EXTERN(__restgprlr_21);
REX_EXTERN(__savegprlr_26);
REX_EXTERN(__restgprlr_26);
REX_EXTERN(__savegprlr_29);
REX_EXTERN(__restgprlr_29);
REX_EXTERN(__savefpr_14);
REX_EXTERN(__restfpr_14);
REX_EXTERN(__savefpr_28);
REX_EXTERN(__restfpr_28);
REX_EXTERN(sub_82226B70);
REX_EXTERN(sub_82250AD8);
REX_EXTERN(sub_822D2870);
REX_EXTERN(sub_82340028);
REX_EXTERN(sub_82371AF8);
REX_EXTERN(sub_823B72C0);
REX_EXTERN(sub_823D2520);
REX_EXTERN(sub_82454930);
REX_EXTERN(sub_82483918);
REX_EXTERN(sub_825989E8);
REX_EXTERN(sub_825C08C8);
REX_EXTERN(sub_825C0958);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_e_parts {

void RunBlobs(PPCContext& __restrict ctx, uint8_t* base, float frames) {
  int blink = 1;  // this blob's blink steps (set before the counter's step in every pass of the loop that reaches it)
#include "fs_e_parts_blobs.inc"
}

void RunEs06(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_e_parts_es06.inc"
}

void RunDrift(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_e_parts_drift.inc"
}

}  // namespace hod::fs_e_parts

// The hooks: dt is each function's f1.
PORT_FUNC(sub_822D18F8) {
  hod::fs_e_parts::RunBlobs(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_8249CC70) {
  hod::fs_e_parts::RunEs06(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_823B6A50) {
  hod::fs_e_parts::RunDrift(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
