// openhod: Dracula's bob in the air, with its per-frame step scaled by the frame time (fs_f_drabob.h; framestep.h). The
// addresses are the game's (title update 2).
//
// His think 82284478 calls it last, with f1 = its own dt (822845F8, from f31). What stepped once a call: his place y +92 +=
// sin(+63092) * -0.25 82288EF8 -> Step. Left as the game has them: the angle +63092 (+= 4 * dt, back by 2 pi); his four
// boxes, set from his place each call.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_f_drabob.cpp): a plain C function instead of the
// hook, the test's fakes for every function the body calls.
#include "fs_f_drabob.h"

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
REX_EXTERN(sub_822D2870);
REX_EXTERN(sub_824D3CB8);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_f_drabob {

using ::hod::fs_f_bosses::StepF;

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_f_drabob.inc"
}

}  // namespace hod::fs_f_drabob

// The hook: dt is the function's f1.
PORT_FUNC(sub_82288DF8) {
  hod::fs_f_drabob::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
