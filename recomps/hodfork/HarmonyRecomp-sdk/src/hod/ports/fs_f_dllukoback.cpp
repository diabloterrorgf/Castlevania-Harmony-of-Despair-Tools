// openhod: Ukoback's per-frame steps scaled by the frame time (T-recomp-fork-gfx-pacing; framestep.h; fs_f_dllsteps.h).
// The addresses are those of the game's DLL dll_psukobach, which this file is compiled into (CMakeLists.txt).
//
// Ukoback's end, move 2 of his think 88791A28 (his vtable 0x88781D98 + 28: the exe's 82252E88 calls it once a frame with
// f1 = dt), which hands its dt on in f1. State +17604 (0 set up, 1 slide, 2 fade), velocity +172 / +176 = direction
// +17608 / +17612 * speed +17624. What stepped once a call:
//   state 1: speed x0.9, until it is under 1                                                  88792024
// -> Factor (fs_f_dllsteps.h). The fade +17616 is by dt; the ten pieces come once, at the state's end.
//
// fs_f_dllukoback.inc is the function's generated body with one line added at each step (gen_fs_f_dlls.py). HOD_PORT_TEST builds the
// file for its test: a plain C function, the test's fakes for what the body calls.
#include "fs_f_dllsteps.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
using rex::f32;
using rex::f64;
#endif
#define PORT_FUNC(name) extern "C" REX_FUNC(name)

// What the body calls: the module's own functions.
REX_EXTERN(__savegprlr_27);
REX_EXTERN(__restgprlr_27);
REX_EXTERN(sub_88790000);
REX_EXTERN(sub_88793F88);
REX_EXTERN(sub_88794370);
REX_EXTERN(sub_88798820);

namespace hod::fs_f_dllukoback {

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_f_dllukoback.inc"
}

}  // namespace hod::fs_f_dllukoback

// The port as the module calls it: dt is the function's f1.
PORT_FUNC(sub_88791F60) {
  hod::fs_f_dllukoback::Run(ctx, base, hod::fs_f_dlls::Frames(static_cast<float>(ctx.f1.f64)));
}
