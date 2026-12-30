// openhod: the drops of Brauner's poison cloud, as many a second at every frame rate (fs_f_dokurolls.h;
// framestep.h). The addresses are the game's (title update 2).
//
// Vtable 0x821EA970, vt+0x64: the shots' own step 824822B8 (vt+0x14, with f1 = dt) calls it with that dt. In state 5
// (+356: the cloud stands) and while both its ends are in one room it rolls twice a call:
//   1 in 48 (0) 824A5A08: a drop at +392, when that puff shows (+408 above 127.5), and no second roll
//   1 in 48 (1) 824A5A3C: a drop at +400, when that puff shows (+412)
//   -> 1 in 48 a frame: the chance of `frames` rolls (Odds), below and above one frame a call (30 FPS: 1 in 24 a call)
// Everything else is set anew each call.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_f_dokurolls.cpp): a plain C function instead of the
// hook, the test's fakes for every function the body calls.
#include "fs_f_dokurolls.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
using rex::i64;
// (what the body calls: the test's fakes)
REX_EXTERN(__savegprlr_29);
REX_EXTERN(__restgprlr_29);
REX_EXTERN(sub_823C3150);
REX_EXTERN(sub_824A6F68);
REX_EXTERN(sub_825C08C8);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_f_dokurolls {


void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
  int32_t below = 1;
#include "fs_f_dokurolls.inc"
}

}  // namespace hod::fs_f_dokurolls

// The hook: dt is the function's f1.
PORT_FUNC(sub_824A5920) {
  hod::fs_f_dokurolls::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
