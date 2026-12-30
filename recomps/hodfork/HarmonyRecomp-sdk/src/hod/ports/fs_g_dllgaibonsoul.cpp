// openhod: the Gaibon soul's per-frame steps scaled by the frame time (T-recomp-fork-gfx-pacing; framestep.h; fs_f_dllsteps.h).
// The addresses are those of the game's DLL dllshotpsgaibonsoul, which this file is compiled into (CMakeLists.txt).
//
// The flight of the soul's Gaibon: heading +820 toward its goal by 0.1 a call, with a snap (84E1238C / 84E123D0) -> Step.
// The speed +812 and the timer +824 are by dt already.
//
// fs_g_dllgaibonsoul.inc is the function's generated body with a line added at each step (gen_fs_f_dlls.py). HOD_PORT_TEST builds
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
REX_EXTERN(__restfpr_27);
REX_EXTERN(__restgprlr_28);
REX_EXTERN(__savefpr_27);
REX_EXTERN(__savegprlr_28);
REX_EXTERN(sub_84E12008);
REX_EXTERN(sub_84E18EF0);

namespace hod::fs_g_dllgaibonsoul {

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_g_dllgaibonsoul.inc"
}

}  // namespace hod::fs_g_dllgaibonsoul

// The port as the module calls it: dt is the function's f1.
PORT_FUNC(sub_84E12120) {
  hod::fs_g_dllgaibonsoul::Run(ctx, base, hod::fs_f_dlls::Frames(static_cast<float>(ctx.f1.f64)));
}
