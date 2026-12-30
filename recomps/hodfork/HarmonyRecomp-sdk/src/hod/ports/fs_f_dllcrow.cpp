// openhod: the Crow soul's per-frame steps scaled by the frame time (T-recomp-fork-gfx-pacing; framestep.h; fs_f_dllsteps.h).
// The addresses are those of the game's DLL dllshotsoulfccrow, which this file is compiled into (CMakeLists.txt).
//
// The update of the Crow soul's shot: the Bat soul's code (fs_f_dllbat.cpp says what stepped once a call) at 0x7FFF8 more,
// with the same constants and fields.
//
// fs_f_dllcrow.inc is the function's generated body with one line added at each step (gen_fs_f_dlls.py). HOD_PORT_TEST builds the
// file for its test: a plain C function, the test's fakes for what the body calls.
#include "fs_f_dllsteps.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
using rex::f32;
using rex::f64;
#endif
#define PORT_FUNC(name) extern "C" REX_FUNC(name)

// What the body calls: the module's own functions.
REX_EXTERN(__savegprlr_22);
REX_EXTERN(__restgprlr_22);
REX_EXTERN(__savefpr_28);
REX_EXTERN(__restfpr_28);
REX_EXTERN(sub_83E14720);
REX_EXTERN(sub_83E18CA0);
REX_EXTERN(sub_83E18D80);
REX_EXTERN(sub_83E18F58);

namespace hod::fs_f_dllcrow {

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_f_dllcrow.inc"
}

}  // namespace hod::fs_f_dllcrow

// The port as the module calls it: dt is the function's f1.
PORT_FUNC(sub_83E11F80) {
  hod::fs_f_dllcrow::Run(ctx, base, hod::fs_f_dlls::Frames(static_cast<float>(ctx.f1.f64)));
}
