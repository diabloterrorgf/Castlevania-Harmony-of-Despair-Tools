// openhod: Gergoth's per-frame steps, scaled by the frame time (fs_g_gergoth.h; framestep.h). The addresses are the
// game's (title update 2); his fields are obj + the number.
//
// - sub_82292760 (his slide) and sub_82293218 (his vacuum attack, state 3), both called by his think with f1 = dt: the
//   speed +62544 goes back to 0 by 128 (512) * t^2 a call, t the timer +62540 (82292A68, 822936BC) -> SquareAfter;
//   the count of the calls +62580, with dust at every 10th -> the 60 FPS frames of the call (NewFrames, NthAfter).
// - sub_8229A268: three drops that fall from him: speed += t^2, y += speed, in pixels a call 8229A390 -> SquareAfter,
//   StepF. The floor probe that ends the fall is the fork's (harmonyrecomp_hodcollision.toml).
// - sub_8229B640: 32 bits of him; those that are off: vy += gravity * t^2 8229BB9C -> SquareAfter. Their moves are by dt.
// - sub_82297470: his brake: speed +62568 -= 1.5 a call until it is 0 82297F08 -> StepF. His move is by speed * dt.
// Left as they are: the dust of sub_82294A98 and of the brake, at every 10th call by a count that no timer goes with:
// twice as much of it at 120 FPS.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_g_gergoth.cpp): plain C functions instead of hooks, the
// test's fakes for every function the bodies call.
#include "fs_g_gergoth.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
using rex::i32;
using rex::i64;
// (what the bodies call: the test's fakes)
REX_EXTERN(__restfpr_27);
REX_EXTERN(__restgprlr_15);
REX_EXTERN(__restgprlr_20);
REX_EXTERN(__restgprlr_21);
REX_EXTERN(__restgprlr_22);
REX_EXTERN(__restgprlr_23);
REX_EXTERN(__savefpr_27);
REX_EXTERN(__savegprlr_15);
REX_EXTERN(__savegprlr_20);
REX_EXTERN(__savegprlr_21);
REX_EXTERN(__savegprlr_22);
REX_EXTERN(__savegprlr_23);
REX_EXTERN(sub_82223348);
REX_EXTERN(sub_8224E890);
REX_EXTERN(sub_8228E530);
REX_EXTERN(sub_82290B58);
REX_EXTERN(sub_8229A038);
REX_EXTERN(sub_8229C2B0);
REX_EXTERN(sub_822B9BC8);
REX_EXTERN(sub_82340028);
REX_EXTERN(sub_823C37D0);
REX_EXTERN(sub_823CF6F8);
REX_EXTERN(sub_823CF748);
REX_EXTERN(sub_82454930);
REX_EXTERN(sub_824D3CB8);
REX_EXTERN(sub_824E1558);
REX_EXTERN(sub_824E1620);
REX_EXTERN(sub_824E16E0);
REX_EXTERN(sub_82591AB8);
REX_EXTERN(sub_82599310);
REX_EXTERN(sub_825993B0);
REX_EXTERN(sub_825C0958);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

// The game's code reads the map through these in the fork (harmonyrecomp_hodcollision.toml redirects these functions'
// calls). The redirects are applied when the body is generated, so the .inc calls the targets itself.
extern "C" REX_FUNC(HodFloorProbe_Enemy);

namespace hod::fs_g {

void RunSlide(PPCContext& __restrict ctx, uint8_t* base, float frames) {
  int n = 1;  // the 60 FPS frames this call owns (set by an added line)
#include "fs_g_gergoth_slide.inc"
}

void RunVacuum(PPCContext& __restrict ctx, uint8_t* base, float frames) {
  int n = 1;  // the 60 FPS frames this call owns (set by an added line)
#include "fs_g_gergoth_vacuum.inc"
}

void RunDrops(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_g_gergoth_drops.inc"
}

void RunBits(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_g_gergoth_bits.inc"
}

void RunBrake(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_g_gergoth_brake.inc"
}

}  // namespace hod::fs_g

// The hooks.
PORT_FUNC(sub_82292760) {
  hod::fs_g::RunSlide(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_82293218) {
  hod::fs_g::RunVacuum(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_8229A268) {
  hod::fs_g::RunDrops(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_8229B640) {
  hod::fs_g::RunBits(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_82297470) {
  hod::fs_g::RunBrake(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
