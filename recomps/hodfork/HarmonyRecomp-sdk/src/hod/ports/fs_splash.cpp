// openhod: the water splash fades by the frame time once its water is gone (fs_splash.h; framestep.h). The labels in
// the comments are the game's addresses (title update 2).
//
// Each function is its generated body (fs_splash_*.inc, written by gen_fs_splash.py from the codegen); the two parts'
// draws have one line added right before the subtraction that takes a per-frame step, and the draw calls their ports.
// A splash (8223DD90; made by the players' 82453BF0 and the Mermen's 822E1C88) has two lists of parts, +96 and +112.
// Its draw, 8223E2E0 (vt+0x10), draws every part once a frame. A part of a moving pool (kind 0 or 1, not 2) asks for
// that pool's surface (823772F0) and sits on it; when the pool is not there any more, the part fades. What stepped once
// a draw:
//   sub_8223EF18 (parts +96):    alpha +56 -= 0.05 (0x821BFA40) 8223EF8C, not under 0
//   sub_8223F428 (parts +112):   alpha +112 -= 0.05 8223F4C8 while it is > 0; at 0 the part is not drawn
// -> Step(0.05, frames): 20 frames (0.333 s) from 1 to 0 at any rate. The second is also cut at 0: the game lets it
//    pass 0 and draws once with the alpha byte wrapped, but only in the part's last state (+24 = 5), whose own fade
//    goes by the measured time; at the original rate it still does there. In the states before it a value that would
//    wrap comes from a switch of the rate, and is cut at any rate (fs_splash.h). In state 5 the two can't be told
//    apart.
//
// dt: a draw gets no time, but the splash holds it: its updater 82232DD0 (the one of all effects; ports/effects.cpp)
// hands the frame clock's time (825C01B8(0)) to vt+8 = 82228568 (`stfs f1,8(r3)`) before each update, the only
// writer of +8 after the constructor, and the splash's own update 8223E118 passes +8 to its parts as their dt. So +8
// is this frame's dt when 82232E90 draws it. (While the updates stand still the draw reads the last dt, so a fade goes
// on in a pause, as the game's does.)
//
// The two parts' draws have no other step and no other caller (no vtable or table holds their addresses), so only the
// draw is hooked. The parts' updates (8223ECB8, 8223F138: positions, sizes, turn and the fade of their last state) and
// the splash's timers all go by dt already.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_splash.cpp): plain C functions instead of hooks,
// the test's fakes for every function the bodies call.
#include "fs_splash.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::ppc::simd::kVectorShiftTableL;
using rex::f32;
using rex::f64;
// (what the bodies call: the test's fakes)
REX_EXTERN(__savegprlr_28);
REX_EXTERN(__restgprlr_28);
REX_EXTERN(__savegprlr_29);
REX_EXTERN(__restgprlr_29);
REX_EXTERN(sub_82377280);
REX_EXTERN(sub_823772F0);
REX_EXTERN(sub_823D2648);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_splash {

void RunA(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_splash_a.inc"
}

void RunB(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_splash_b.inc"
}

void RunDraw(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_splash_draw.inc"
}

}  // namespace hod::fs_splash

// The hook: dt is the splash's +8 (see above).
PORT_FUNC(sub_8223E2E0) {
  const float dt = __builtin_bit_cast(float, static_cast<uint32_t>(REX_LOAD_U32(ctx.r3.u32 + 8)));
  hod::fs_splash::RunDraw(ctx, base, hod::framestep::Frames(dt));
}
