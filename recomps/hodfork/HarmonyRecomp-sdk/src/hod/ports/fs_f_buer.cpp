// openhod: Buer's think and his roll when he dies (`buer`), with the per-frame steps scaled by the frame
// time (fs_f_buer.h; framestep.h). The addresses are the game's (title update 2).
//
// The think sub_822C9C58 (vt+0x70, f1 = dt, kept in f28; docs/research/ai_copies/buer.md) and sub_822CB5F8, its state
// 5 (dying; its only caller, 822CA964, hands it the think's dt). t is the timer +62416 after this call's dt, the
// speed is +62412 (px/s), the wheel's spin +62420 (rad/s). What stepped once a call:
//   state 2 (sees a player, speeds up): speed += 90 t^2, spin += 4 t^2 822CAD14, held at 120 and 6   -> SquareAfter
//   state 4 (slows down): speed -= 4.5 t^2, spin -= 0.2 t^2 822CA9A4, until 30 and 2                 -> SquareAfter
//   state 5: speed -= 0.75 t, spin -= 0.05 t 822CB684, until the speed is under 0.1 or turns its sign -> RampAfter
// Left as the game has them: every timer and the wheel's angle (by dt), the velocity (set from the speed), the wall
// and slope turns (once a touch), the fade (45 a second), what comes once.
// His sparks come when their timer +62424 (+= dt) passes 0.05, 0.1 or 0.25 s and starts again from 0, so the time
// between two is a whole number of calls: 17 in state 4's second at 120 FPS, 20 at 60. Not a per-call step: left so.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_f_buer.cpp): plain C functions instead of hooks,
// the test's fakes for every function the body calls.
#include "fs_f_buer.h"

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
REX_EXTERN(__restgprlr_15);
REX_EXTERN(__restgprlr_26);
REX_EXTERN(__savefpr_28);
REX_EXTERN(__savegprlr_15);
REX_EXTERN(__savegprlr_26);
REX_EXTERN(sub_82240348);
REX_EXTERN(sub_82242798);
REX_EXTERN(sub_822CB3D0);
REX_EXTERN(sub_822CB910);
REX_EXTERN(sub_822CBA88);
REX_EXTERN(sub_82454930);
REX_EXTERN(sub_824D3CB8);
REX_EXTERN(sub_825993B0);
REX_EXTERN(sub_822CB5F8);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

// The game's enemy code reads the map through these in the fork (harmonyrecomp_hodcollision.toml redirects this
// function's calls). The redirects are applied when the body is generated, so the .inc calls the targets itself.
extern "C" REX_FUNC(HodCellRead_Enemy);

namespace hod::fs_f_buer {

using namespace ::hod::fs_f_parts;

void RunThink(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_f_buer_think.inc"
}

void RunRoll(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_f_buer_roll.inc"
}

}  // namespace hod::fs_f_buer

// The hooks: dt is each function's f1 (they add it to their timers).
CAI_PORT_FUNC(sub_822C9C58) {   // (the think: base clones' AI hooks it, framestep.h)
  hod::fs_f_buer::RunThink(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_822CB5F8) {
  hod::fs_f_buer::RunRoll(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
