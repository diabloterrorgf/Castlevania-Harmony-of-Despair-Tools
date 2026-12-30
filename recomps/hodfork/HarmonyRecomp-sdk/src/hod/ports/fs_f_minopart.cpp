// openhod: the part the Minotaur throws off when he dies, with the per-frame steps scaled by the frame
// time (fs_f_minopart.h; framestep.h). The addresses are the game's (title update 2).
//
// His vt+0xB0 (sub_82339940), called once a frame by his think 82337A00 in its dying state 9 (823394AC, f1 = the
// think's dt). The part is at obj + 62376: x +0, y +4, direction +8/+12 (0, -1), fall timer +16 (+= dt * 60: 60 FPS
// frames), fade +20, angle +24, spin +28, speed +32 (5), state +36. What stepped once a call, in state 1 (flying):
//   x += direction 82339AB0                                                    -> StepV
//   y += direction * speed 82339B0C, + 0.2 * the fall timer 82339AFC           -> StepV and RampBefore
// Left as the game has them: the timer, the angle and the fade (by dt); state 0 (places the part, one call); the
// floor probe that ends state 1 (once it falls faster than 6 px a frame: the timer past 55), a test and not a step.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_f_minopart.cpp): plain C functions instead of
// hooks, the test's fakes for every function the body calls.
#include "fs_f_minopart.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
using rex::i32;
using rex::i64;
// (what the body calls: the test's fakes)
REX_EXTERN(__restfpr_28);
REX_EXTERN(__restgprlr_26);
REX_EXTERN(__savefpr_28);
REX_EXTERN(__savegprlr_26);
REX_EXTERN(sub_822400E0);
REX_EXTERN(sub_82242798);
REX_EXTERN(sub_82271ED0);
REX_EXTERN(sub_82454930);
REX_EXTERN(sub_82755380);
REX_EXTERN(sub_82755460);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

// The game's enemy code reads the map through these in the fork (harmonyrecomp_hodcollision.toml redirects this
// function's calls). The redirects are applied when the body is generated, so the .inc calls the targets itself.
extern "C" REX_FUNC(HodFloorProbe_Enemy);

namespace hod::fs_f_minopart {

using namespace ::hod::fs_f_parts;

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_f_minopart.inc"
}

}  // namespace hod::fs_f_minopart

// The hook: dt is the function's f1 (it adds it to the part's timers).
PORT_FUNC(sub_82339940) {
  hod::fs_f_minopart::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
