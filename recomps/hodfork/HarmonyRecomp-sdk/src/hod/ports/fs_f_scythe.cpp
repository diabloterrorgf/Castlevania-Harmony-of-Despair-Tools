// openhod: Death's scythe, with its per-frame steps scaled by the frame time (fs_f_scythe.h; framestep.h). The addresses are
// the game's (title update 2).
//
// Vtable 0x821ECF58. Its move 824823A0 (vt+0x1C) moves it by velocity * dt, puts dt back into f1 (824824B8) and calls
// this update (vt+0x68), which keeps it in f30. What stepped once a call in states 1 to 3 (+356):
//   the angle of its pictures -= or += the spin +376, by its direction +360: picture +216 (824F044C) and, for the kinds 0
//     and 1 (+364), picture +200 too (824F0410, 824F0424) -> SpinF. The spin grows by dt / 2 to 0.4 rad a frame.
// Its hit boxes are the boxes of picture +200 (vt+0x78 824844B8), and a picture's boxes turn with its angle (8225C270 ->
// 823D39D0), so they spin with it.
// Left as the game has them: the spin's growth, the timers +380 / +400, the speed +384 and the turn to the player
// (824F05DC), all by dt; the throw's speed, set once.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_f_scythe.cpp): a plain C function instead of the
// hook, the test's fakes for every function the body calls.
#include "fs_f_scythe.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
using rex::i64;
// (what the body calls: the test's fakes)
REX_EXTERN(__savegprlr_27);
REX_EXTERN(__restgprlr_27);
REX_EXTERN(sub_8222ADA8);
REX_EXTERN(sub_8225CEC0);
REX_EXTERN(sub_8236E4F8);
REX_EXTERN(sub_823C3150);
REX_EXTERN(sub_82454930);
REX_EXTERN(sub_824F0B68);
REX_EXTERN(sub_82599310);
REX_EXTERN(sub_825C0D50);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_f_scythe {


void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_f_scythe.inc"
}

}  // namespace hod::fs_f_scythe

// The hook: dt is the function's f1.
PORT_FUNC(sub_824F0360) {
  hod::fs_f_scythe::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
