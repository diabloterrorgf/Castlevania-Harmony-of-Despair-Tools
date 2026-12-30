// openhod: Gaibon's per-frame steps scaled by the frame time (T-recomp-fork-gfx-pacing; framestep.h; fs_f_dllsteps.h).
// The addresses are those of the game's DLL dll_psgaibon, which this file is compiled into (CMakeLists.txt).
//
// Gaibon's flight, move 2 (or the default) of his think 88D91850 (his vtable 0x88D81DB8 + 28: the exe's 82252E88 calls it
// once a frame with f1 = dt), which hands its dt on in f1; kept in f29. State +17604 (0 set up, 1 fly, 2 slow down),
// velocity +172 / +176, speed +17628 up to +17632, heading +17636. What stepped once a call:
//   state 1: heading toward the player's side by 0.05, with a snap                            88D91E00 / 88D91E44
// -> Step (fs_f_dllsteps.h). The speed (+-60 or 180 * dt) and the timers +17620, +17644 are by dt already.
//
// fs_f_dllgaibon.inc is the function's generated body with one line added at each step (gen_fs_f_dlls.py). HOD_PORT_TEST builds the
// file for its test: a plain C function, the test's fakes for what the body calls.
#include "fs_f_dllsteps.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
using rex::f32;
using rex::f64;
#endif
#define PORT_FUNC(name) extern "C" REX_FUNC(name)

// What the body calls: the module's own functions.
REX_EXTERN(sub_88D91A08);
REX_EXTERN(sub_88D91A80);
REX_EXTERN(sub_88D96990);
REX_EXTERN(sub_88D96998);
REX_EXTERN(sub_88D96A78);

namespace hod::fs_f_dllgaibon {

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_f_dllgaibon.inc"
}

}  // namespace hod::fs_f_dllgaibon

// The port as the module calls it: dt is the function's f1.
PORT_FUNC(sub_88D91BF8) {
  hod::fs_f_dllgaibon::Run(ctx, base, hod::fs_f_dlls::Frames(static_cast<float>(ctx.f1.f64)));
}
