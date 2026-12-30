// openhod: Berigan's per-frame steps scaled by the frame time (T-recomp-fork-gfx-pacing; framestep.h; fs_f_dllsteps.h).
// The addresses are those of the game's DLL dll_psberrigan, which this file is compiled into (CMakeLists.txt).
//
// An effect at every 20th 60 FPS frame number of the timer +17640 (88D12B98), which gets its dt at the function's end
// -> EveryBefore. Everything else is by dt.
//
// fs_g_dllberrigan.inc is the function's generated body with a line added at each step (gen_fs_f_dlls.py). HOD_PORT_TEST builds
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
REX_EXTERN(sub_88D14220);

namespace hod::fs_g_dllberrigan {

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_g_dllberrigan.inc"
}

}  // namespace hod::fs_g_dllberrigan

// The port as the module calls it: dt is the function's f1.
PORT_FUNC(sub_88D12B30) {
  hod::fs_g_dllberrigan::Run(ctx, base, hod::fs_f_dlls::Frames(static_cast<float>(ctx.f1.f64)));
}
