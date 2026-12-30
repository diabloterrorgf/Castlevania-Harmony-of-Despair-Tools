// openhod: Ukoback's fire's per-frame steps scaled by the frame time (T-recomp-fork-gfx-pacing; framestep.h; fs_f_dllsteps.h).
// The addresses are those of the game's DLL dllshotpsukobachfire, which this file is compiled into (CMakeLists.txt).
//
// The fire going out (state +792 1): size +808 -= 0.1 a call until it is 0 (83C11D60) -> Step.
//
// fs_g_dllukofire.inc is the function's generated body with a line added at each step (gen_fs_f_dlls.py). HOD_PORT_TEST builds
// the file for its test: a plain C function, the test's fakes for what the body calls.
#include "fs_f_dllsteps.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
using rex::f32;
using rex::f64;
using rex::i64;
#endif
#define PORT_FUNC(name) extern "C" REX_FUNC(name)

// What the body calls: the module's own functions.
REX_EXTERN(__restgprlr_29);
REX_EXTERN(__savegprlr_29);

namespace hod::fs_g_dllukofire {

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_g_dllukofire.inc"
}

}  // namespace hod::fs_g_dllukofire

// The port as the module calls it: dt is the function's f1.
PORT_FUNC(sub_83C11C50) {
  hod::fs_g_dllukofire::Run(ctx, base, hod::fs_f_dlls::Frames(static_cast<float>(ctx.f1.f64)));
}
