// openhod: batch E, group `magic`: p_mg06, p_rbc08 and p_ub11 with their per-frame steps scaled by the frame time
// (fs_e_magic.h; framestep.h). The labels in the comments are the game's addresses (title update 2).
//
// What they are: p_mg06 is an ice needle (attack id 1868, Ice Needle, at +280): built-in spell 7 (8248C830), soul 40
// (8248BF68) and the enemy Frozen Shade (82340788) make its spawner 824CFD00. p_ub11 is Hellfire (attack id 1879; dark
// magic 2, 824886C0; also 82535150). p_rbc08 is made and ended by the player component 82467BE8 (by its bolts and its
// 65 px reach most likely the glyph Magnes; inferred, not seen in the game).
//
// Each function is its generated body (fs_e_magic_*.inc, written by gen_fs_e.py from the codegen) with one line added at
// each instruction that takes a per-frame step; everything else is the game's code as the codegen gives it.
//
// dt: all three are only reached through their class's vtable (+0x68 of 0x821EC030, 0x821EC978, 0x821EC430; no direct
// call in the game). Their vt+0x1C is sub_824823A0 (p_ub11's, 824D9C90, calls it with its own dt): it keeps dt from f1 in
// f31, moves the object by velocity * dt, then does `fmr f1,f31` (824824B8) and calls vt+0x68 (824824D4). So f1 is dt on
// entry for p_rbc08 too, whose body never reads it.
//
// What stepped once a call:
//   sub_824D0388 (p_mg06; state +376, timer +380):
//     state 3 (falling after a hit): vy += 9.8 (0x821F9240) 824D05C0; the sprite's spin +392 += +396 (20 or -20 degrees)
//     824D052C; states 1 and 2: the trail puff 824D0D50 when int(t * 60) % (random 3 to 6) == 0, rolled each call
//     824D0834 / 824D064C
//   sub_824E96A0 (p_rbc08; state +644; it has no timer):
//     state 1: size +652 x1.02 (0x821DC8D4) up to 65 824EA480; the ring's frame +676 += +680 (0.5), back to 0 at 31
//     824EA3D8; state 2 (closing): size x1.02 824E9874, fade +668 += 20 up to 255 824E98F4
//   sub_824D8880 (p_ub11; state +372, timer +380), state 1:
//     scale +400 += 0.1 up to 1 824D8B48; speed +388 += +392 (10) up to 300 824D8C7C; fade +396 += 32 once t > 1.5
//     824D917C; the afterimage 824D94B8 when int(t * 100) % 2 == 0 824D9040
// -> additive steps Step(c, frames), factors Factor(c, frames), the two frame-number events by the frame numbers a call
//    owns (TrailGate, FeatherGate). The caps and wraps are the game's own >= / < compares, so they hold at every rate.
// Left as the game has them:
//   p_mg06: the timers and fades (already times dt), x -= +400 * dt * 250; y = base + sin(t * 6) * 40 (set from the
//     timer; the branch that adds it to y itself, 824D087C, needs +384 > 0.17 at the start of a state 1 call, and +384 is
//     0 from the constructor on and state 1 ends in the call that passes 0.17); vx = +-150 in state 3 (set, not added);
//     the one-shot sets when a state starts.
//   p_rbc08: the lightning's rolls (each bolt's sprite 3 to 5 and its end's random offset, 824E9EB0 / 824E9F5C /
//     824E9F70): new ones each call, so the flicker follows the frame rate; its size does not, and the object has no timer
//     to hold a roll by. Everything else is set from the positions.
//   p_ub11: the direction's y (+360) from the distance past its band (set from the position, 824D8FF8).
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_e_magic.cpp): plain C functions instead of hooks,
// the test's fakes for every function the bodies call.
#include "fs_e_magic.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
// (what the bodies call: the test's fakes)
REX_EXTERN(__savegprlr_15);
REX_EXTERN(__restgprlr_15);
REX_EXTERN(__savegprlr_24);
REX_EXTERN(__restgprlr_24);
REX_EXTERN(__savegprlr_26);
REX_EXTERN(__restgprlr_26);
REX_EXTERN(__savefpr_22);
REX_EXTERN(__restfpr_22);
REX_EXTERN(sub_82228780);
REX_EXTERN(sub_822328E8);
REX_EXTERN(sub_82232BA0);
REX_EXTERN(sub_82234C70);
REX_EXTERN(sub_82235D40);
REX_EXTERN(sub_82250AD8);
REX_EXTERN(sub_823C3150);
REX_EXTERN(sub_82454930);
REX_EXTERN(sub_824D0D50);
REX_EXTERN(sub_824D94B8);
REX_EXTERN(sub_824D9880);
REX_EXTERN(sub_825C0368);
REX_EXTERN(sub_825C08C8);
REX_EXTERN(sub_825C0958);
REX_EXTERN(sub_825FC4B0);
REX_EXTERN(sub_82755380);
REX_EXTERN(sub_82755460);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_e_magic {

void RunMg06(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_e_magic_mg06.inc"
}

void RunRbc08(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_e_magic_rbc08.inc"
}

void RunUb11(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_e_magic_ub11.inc"
}

}  // namespace hod::fs_e_magic

// The hooks: dt is each function's f1.
PORT_FUNC(sub_824D0388) {
  hod::fs_e_magic::RunMg06(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_824E96A0) {
  hod::fs_e_magic::RunRbc08(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_824D8880) {
  hod::fs_e_magic::RunUb11(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
