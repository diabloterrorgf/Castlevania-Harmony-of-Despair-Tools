// openhod: the Frozen Shade's ice puff with its per-frame steps scaled by the frame time (fs_d_icebreath.h;
// framestep.h). The addresses are the game's (title update 2).
//
// Each function is its generated body (fs_d_icebreath_*.inc, written by gen_fs_d_icebreath.py from the codegen) with
// one line added at each per-frame step. dt: the object manager calls the move with dt in f1, as it calls the base move
// 824823A0; 824DCFA0 never writes f1 before it calls the update (824DD108), which keeps it in f29 and adds it to +384.
// What stepped once a call:
//   the move:        the position += velocity * 1/59.94 s (59.94 at 0x8291CC3C over the divisor 1 of 0x821F4988), where
//                    the base move takes dt (824DD088)                           -> Step(1, frames) / 59.94
//   the update, state 1 (flying):
//                    farther than the range +376 from its start, or once it met a wall (+420): the fade +396 += 30 + a
//                    roll in 0-4 (824DC838; the alpha is 255 - +396, at 0 the puff ends) -> Step, the 30 and the roll
//                    in a wall: vx += +412 * 8, vy += +416 * 8 (the depth in px, up to 15): the velocity is kept from
//                    call to call here, so this is a step (the flame 8249B160 sets its velocity anew) (824DCC9C,
//                    824DCD18)                                                  -> Step (the 8, once for both)
// The roll: one a call at any rate, each worth `frames` of a frame: the mean fade a second is the game's, its spread is
// sqrt(frames) of the game's (0.71 at 120 FPS, 1.41 at 30).
// Left as the game has them: the timer +384 += dt, the size (3 * +384 + +400) and the 10 s limit on it; the look ahead
// for walls (10 px along the way); state 0 (one call: the rolls of speed and angle) and state 2 (one call: gone).
// The tests a stepped field reaches are all < or > (the fade, the range), so a change of the frame rate in mid-life
// leaves nothing between two whole numbers that a later == would miss.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_d_icebreath.cpp): plain C functions instead of
// hooks, the test's fakes for every function the bodies call.
#include "fs_d_icebreath.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
// (what the bodies call: the test's fakes)
REX_EXTERN(__savegprlr_23);
REX_EXTERN(__restgprlr_23);
REX_EXTERN(__savegprlr_27);
REX_EXTERN(__restgprlr_27);
REX_EXTERN(sub_823C2720);
REX_EXTERN(sub_823C2D80);
REX_EXTERN(sub_823C31D8);
REX_EXTERN(sub_82454930);
REX_EXTERN(sub_825C0368);
REX_EXTERN(sub_825C0958);
REX_EXTERN(sub_82755380);
REX_EXTERN(sub_82755460);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_d_icebreath {

void RunMove(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_d_icebreath_move.inc"
}

void RunThink(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_d_icebreath_think.inc"
}

}  // namespace hod::fs_d_icebreath

PORT_FUNC(sub_824DCFA0) {
  hod::fs_d_icebreath::RunMove(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_824DC668) {
  hod::fs_d_icebreath::RunThink(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
