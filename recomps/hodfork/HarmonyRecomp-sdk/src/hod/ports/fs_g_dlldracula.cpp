// openhod: Dracula's (the DLC one) per-frame steps scaled by the frame time (T-recomp-fork-gfx-pacing; framestep.h; fs_f_dllsteps.h).
// The addresses are those of the game's DLL dll_fcdracula, which this file is compiled into (CMakeLists.txt).
//
// The part he throws off: vy +17696 += 9.81 a call (8BF123E8) -> Step. The place +17684 / +17688 moves by velocity * dt.
//
// fs_g_dlldracula.inc is the function's generated body with a line added at each step (gen_fs_f_dlls.py). HOD_PORT_TEST builds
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
REX_EXTERN(sub_8BF113E8);

namespace hod::fs_g_dlldracula {

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_g_dlldracula.inc"
}

}  // namespace hod::fs_g_dlldracula

// The port as the module calls it: dt is the function's f1.
PORT_FUNC(sub_8BF12380) {
  hod::fs_g_dlldracula::Run(ctx, base, hod::fs_f_dlls::Frames(static_cast<float>(ctx.f1.f64)));
}
