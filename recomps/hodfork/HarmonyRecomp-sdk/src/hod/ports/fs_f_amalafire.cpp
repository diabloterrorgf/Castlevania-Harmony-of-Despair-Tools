// openhod: the Amalaric Sniper's shots (vt+0x6C), with the per-frame steps scaled by the frame
// time (fs_f_amalafire.h; framestep.h). The addresses are the game's (title update 2).
//
// sub_822ED590 (vt+0x6C, f1 = dt, kept in f27) runs every frame beside her think (fs_amalaric.cpp): state 8's arrow,
// and state 9's volley of 16 arrows (docs/research/ai_copies/amala.md). What stepped once a call, in state 9:
//   sub (+63460) 2: arrow i starts when the timer +63468 (60 FPS frames) passes 50 + i and moves out from her until
//     its count +63096 + 20i (+= dt * 60) is 11, 55 px in all: x +63084 + 20i += cos * the count 822EDA9C, y +63088 +
//     20i
//     -= sin * the count 822EDAFC                                              -> RampBefore, up to 11
//   sub 3 (the arrows are off): the flash's fade +63464 += 16 * the timer before its step 822ED798  -> RampBefore
// Left as the game has them: the timers and counts (by dt * 60), sizes and colours (from the timers), what happens
// once (sub 1 makes the arrows, sub 3's first call lets them go, state 8's arrow behind its flag +63525).
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_f_amalafire.cpp): plain C functions instead of
// hooks, the test's fakes for every function the body calls.
#include "fs_f_amalafire.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
using rex::i32;
using rex::i64;
// (what the body calls: the test's fakes)
REX_EXTERN(__restfpr_27);
REX_EXTERN(__restgprlr_18);
REX_EXTERN(__savefpr_27);
REX_EXTERN(__savegprlr_18);
REX_EXTERN(sub_82232BA0);
REX_EXTERN(sub_822400E0);
REX_EXTERN(sub_82242798);
REX_EXTERN(sub_8225CEC0);
REX_EXTERN(sub_822F0FC0);
REX_EXTERN(sub_82497A20);
REX_EXTERN(sub_82498CF0);
REX_EXTERN(sub_824D3CB8);
REX_EXTERN(sub_825FC4B0);
REX_EXTERN(sub_82755380);
REX_EXTERN(sub_82755460);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_f_amalafire {

using namespace ::hod::fs_f_parts;

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_f_amalafire.inc"
}

}  // namespace hod::fs_f_amalafire

// The hook: dt is the function's f1 (it adds dt * 60 to its timers).
PORT_FUNC(sub_822ED590) {
  hod::fs_f_amalafire::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
