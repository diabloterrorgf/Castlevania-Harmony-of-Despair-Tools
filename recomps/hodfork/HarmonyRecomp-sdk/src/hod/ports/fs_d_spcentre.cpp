// openhod: the turning centre of Dracula's and Shanoa's ray attacks scaled by the frame time (fs_d_spcentre.h;
// framestep.h). The labels in the comments are the game's addresses (title update 2).
//
// Each function is its generated body (fs_d_spcentre_*.inc, written by gen_fs_d_spcentre.py from the codegen) with two
// lines added. Everything else is the game's code as the codegen gives it.
//   sub_824BC768 (p_sp08):  the centre of Dracula's big attack 2 (made by 824BBDB8; 824BC358 throws its rays)
//   sub_8250A690 (p_ram0b): the same for Shanoa's glyph union 8 (made by 82509F30; 8250A450 throws its rays)
// Both are vt+0x68 updates, called only by the shots' move step 824823A0 with its dt in f1. While the attack runs, two
// sprites at the centre turned by pi/16 once a call, one each way: 824BC7E8 / 824BC834 (states 1 and 2), 8250A70C /
// 8250A758 (states 0 and 1, once its byte +397 is set) -> Step(pi/16, frames). The angle is the sprite's own (+40: read
// by its vt+104, set by vt+100), is wrapped into one turn by the game right after, and nothing tests it.
// Left as the game has them: the timers (+356 / +368, +396 += dt) and what they time (Dracula's next ray at 0.1 s each,
// his wait's 0.0625 s and 2 s, the fade before 1.7 s, set anew from the timer in each call), the state changes, and the
// check that every ray is gone.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_d_spcentre.cpp): plain C functions instead of
// hooks, the test's fakes for every method the bodies call.
#include "fs_d_spcentre.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
REX_EXTERN(__savegprlr_29);
REX_EXTERN(__restgprlr_29);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_d_spcentre {

void RunSp08(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_d_spcentre_sp08.inc"
}

void RunRam0b(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_d_spcentre_ram0b.inc"
}

}  // namespace hod::fs_d_spcentre

// The hooks: dt is each function's f1 (each adds it to its timer).
PORT_FUNC(sub_824BC768) {
  hod::fs_d_spcentre::RunSp08(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_8250A690) {
  hod::fs_d_spcentre::RunRam0b(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
