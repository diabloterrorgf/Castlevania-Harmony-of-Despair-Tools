// openhod: the breath emitter with its per-call events and its puffs counted in 60 FPS frames (fs_d_breathemit.h;
// framestep.h). The addresses are the game's (title update 2).
//
// Who has one: kind +404 = 0 (the flame 8249B160, fs_d_shotfriction.cpp): the White Dragon, the Minotaur, the Spittle
// Bone and the built-in shot type 8 id 4; kind 1 (the ice puff 824DC3F0, fs_d_icebreath.cpp): the Frozen Shade.
//
// Each function is its generated body (fs_d_breathemit*.inc, written by gen_fs_d_breathemit.py from the codegen) with
// one line added at each of these. dt: the move 824823A0 puts its dt into f1 for vt+0x68 (824824B8, 824824D4); vt+0x14
// gets the same dt: 825BF378 stores one value for both, 825BF680 -> 825BF068 passes it to vt+0x14, 825BD7D0 to vt+0x1C.
//   8249A9F8: the sound 108 (8249AA4C) and the ice's effect 8249AB60 (8249AAB0) at every 100th frame of its age
//                                                                         -> once per 100th frame number crossed
//   8249A690: the frames since the last puff start again at 0 (8249A898, 8249A980) -> at what is over
// Left as the game has them: +388 and +392 += dt * 60; the end when the owner is gone; the place and direction (set
// anew each call); what a puff and an effect roll when they are made (once each). The effect 8249AB60 itself has no
// step: it makes one particle object, whose own update works on times.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_d_breathemit.cpp): plain C functions instead of
// hooks, the test's fakes for every function the bodies call.
#include "fs_d_breathemit.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
// (what the bodies call: the test's fakes)
REX_EXTERN(__savegprlr_29);
REX_EXTERN(__restgprlr_29);
REX_EXTERN(sub_82250AD8);
REX_EXTERN(sub_82448730);
REX_EXTERN(sub_82454930);
REX_EXTERN(sub_8249AB60);
REX_EXTERN(sub_8249ADA0);
REX_EXTERN(sub_824DC3F0);
REX_EXTERN(sub_825C08C8);
REX_EXTERN(sub_825FC4B0);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_d_breathemit {

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_d_breathemit.inc"
}

void RunPuffs(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_d_breathemit_puffs.inc"
}

}  // namespace hod::fs_d_breathemit

PORT_FUNC(sub_8249A9F8) {
  hod::fs_d_breathemit::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_8249A690) {
  hod::fs_d_breathemit::RunPuffs(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
