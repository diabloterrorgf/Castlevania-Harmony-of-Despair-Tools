// openhod: Brauner's beam with its per-frame steps scaled by the frame time (fs_d_shotramp.h; framestep.h). The
// addresses are the game's (title update 2).
//
// Each function is its generated body (fs_d_shotramp*.inc, written by gen_fs_d_shotramp.py from the codegen) with one
// line added at each per-frame step. dt: the object's move 824823A0 (called by the beam's vt+0x1C 824A0638 with its own
// f1) moves the position by velocity * dt, puts dt back into f1 (824824B8) and calls vt+0x68 (824824D4); the beam keeps
// it in f31 and hands it to each segment (824A15D4). What stepped once a call (state +2036):
//   state 2 (flight):  the speed +2100 += 20, up to 500 (824A0D54)            -> Step
//                      a spark (824A1C20) whenever +2092 >= 0.01 s: every call at 60 FPS, 100 a second at 120 (824A0CE8)
//                                                                              -> one per 60 FPS frame crossed
//                      sound 312 on int(+2084 * 60) % 8 == 0 (824A0D18)       -> once per 8th frame crossed
//   state 3 (braking): the speed x0.8 (824A0AF4)                              -> Factor
//   state 5 (stopped): the alpha byte's lost fraction (824A07DC)              -> 4 per frame crossed
//   a tail segment that has hit (its state 2): its size x(0.8 +- 0.05) (824A16B8) -> Factor
// Left as the game has them: the timers +2084, +2088, +2092 and the segment's +16 (+= dt); the fades that are functions
// of those timers (state 1 t * 720, state 3 255 - t * 600, the tail 255 - t * 320, a segment 255 - t * 1000); the tail's
// two points +2068..+2080 (+= speed * 0.85 or 1 * dt); the number of segments (from the length, 1 per 12 px); the state
// changes (one-shot) and a segment's states 0 and 1 (one call each, no motion). A hit segment rolls its +-0.05 once a
// call at any rate (each roll then weighs `frames` of a frame: the same mean, a little less scatter at 120 FPS).
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_d_shotramp.cpp): plain C functions instead of
// hooks, the test's fakes for every function the bodies call.
#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
// (what the bodies call: the test's fakes)
REX_EXTERN(__savegprlr_20);
REX_EXTERN(__restgprlr_20);
REX_EXTERN(__savegprlr_26);
REX_EXTERN(__restgprlr_26);
REX_EXTERN(__savefpr_28);
REX_EXTERN(__restfpr_28);
REX_EXTERN(sub_82226B70);
REX_EXTERN(sub_82250AD8);
REX_EXTERN(sub_822F1868);
REX_EXTERN(sub_82340028);
REX_EXTERN(sub_82371AF8);
REX_EXTERN(sub_82483918);
REX_EXTERN(sub_824A1600);
REX_EXTERN(sub_825C0408);
REX_EXTERN(sub_825C08C8);
REX_EXTERN(sub_825C0958);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

#include "fs_d_shotramp.h"

namespace hod::fs_d_shotramp {

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_d_shotramp.inc"
}

void RunSegment(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_d_shotramp_seg.inc"
}

}  // namespace hod::fs_d_shotramp

PORT_FUNC(sub_824A0730) {
  hod::fs_d_shotramp::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_824A1600) {
  hod::fs_d_shotramp::RunSegment(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
