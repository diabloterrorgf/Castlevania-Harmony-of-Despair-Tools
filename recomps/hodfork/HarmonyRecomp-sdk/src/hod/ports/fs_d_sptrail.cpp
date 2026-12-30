// openhod: the sparks of Dracula's and Shanoa's ray objects with their per-frame damping scaled by the frame time
// (fs_d_sptrail.h; framestep.h). The labels in the comments are the game's addresses (title update 2).
//
// Each function is its generated body (fs_d_sptrail_*.inc, written by gen_fs_d_sptrail.py from the codegen) with two
// lines added. Everything else is the game's code as the codegen gives it.
//   sub_824BCE28 (p_sp08):  one ray of Dracula's big attack 2 (his request +0xF732 makes 824BBDB8, whose 824BC358 makes
//                           the rays)
//   sub_8250AC98 (p_ram0b): the same ray for Shanoa's glyph union 8 (82509F30, whose 8250A450 makes the rays): the same
//                           code with its fields 12 bytes further on
// Both are vt+0x68 updates with f1 = dt, called only by the object's own step 824BDA68 (which moves nothing).
//
// State 0 (one call) finds where the ray meets a wall, places the hit's sprite and its 8 sparks there and gives each
// spark a random speed (8 pairs in the vector at [+420] / [+432]: made once, no history of positions). State 1: while
// the hit's sprite plays, each spark moves by its speed * dt (sprite vt+68: position += the pair) and its speed is damped
// x0.9 once a call: 824BD1C8 / 824BD204, 8250B038 / 8250B074 -> Factor(0.9, frames), and the way the damped speed goes
// in a call of `frames` frames (GlideDt), so a spark ends where it ends at 60 FPS.
// Left as the game has them: the timer +408 / +420 (+= dt; the fade from 0.2 s and the end at 1.2 s are set from it anew
// in each call), the ray's picture, scale and angle (from the sprite's frame number, anew in each call), the loops of
// state 0 (steps along the ray until a wall, all in one call).
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_d_sptrail.cpp): plain C functions instead of hooks,
// the test's fakes for every function the bodies call.
#include "fs_d_sptrail.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
// (what the bodies call: the test's fakes)
REX_EXTERN(__savegprlr_20);
REX_EXTERN(__restgprlr_20);
REX_EXTERN(__savefpr_26);
REX_EXTERN(__restfpr_26);
REX_EXTERN(sub_82250AD8);
REX_EXTERN(sub_8225CEC0);
REX_EXTERN(sub_822D2870);
REX_EXTERN(sub_823C2468);
REX_EXTERN(sub_823C2720);
REX_EXTERN(sub_823C29C8);
REX_EXTERN(sub_823C2D80);
REX_EXTERN(sub_823C31D8);
REX_EXTERN(sub_82483410);
REX_EXTERN(sub_824BE740);
REX_EXTERN(sub_825C0248);
REX_EXTERN(sub_825C0408);
REX_EXTERN(sub_825C0958);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_d_sptrail {

void RunSp08(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_d_sptrail_sp08.inc"
}

void RunRam0b(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_d_sptrail_ram0b.inc"
}

}  // namespace hod::fs_d_sptrail

// The hooks: dt is each function's f1 (each keeps it in f31 and adds it to its timer).
PORT_FUNC(sub_824BCE28) {
  hod::fs_d_sptrail::RunSp08(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_8250AC98) {
  hod::fs_d_sptrail::RunRam0b(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
