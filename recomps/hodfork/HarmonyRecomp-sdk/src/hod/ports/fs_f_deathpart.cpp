// openhod: the part that flies off Death in his defeat scene, with its per-frame steps scaled by the frame time
// (fs_f_deathpart.h; framestep.h). The addresses are the game's (title update 2).
//
// His defeat 822C0AA8 calls it first with its own f1 = dt (822C0AD4), once the part is thrown. What stepped once a call,
// until it lands (+62480): the offset +62456 / +62460 += the throw +62464 / +62468 + g / 2 * t * t (t = the timer
// +62476), and that twice, before (822C3CF8, 822C3D30) and after the test of the floor (822C401C, 822C4024)
//   -> the throw * frames, and what the fall's part adds in the whole frames' sum (Fall, SquareSum): equal at equal times.
// Left as the game has them: the timer and the turn (from the timer). The floor is a cell read of the enemies' kind
// (HodCellRead_Enemy: harmonyrecomp_hodcollision.toml's redirect of 823C31D8, in the copied body), tested `below his
// feet`, so a switched frame rate is safe.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_f_deathpart.cpp): a plain C function instead of the
// hook, the test's fakes for every function the body calls.
#include "fs_f_deathpart.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
using rex::i64;
// (what the body calls: the test's fakes)
REX_EXTERN(__savegprlr_21);
REX_EXTERN(__restgprlr_21);
REX_EXTERN(sub_824D3CB8);
REX_EXTERN(sub_82592868);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif
// the game: sub_823C31D8, redirected
extern "C" REX_FUNC(HodCellRead_Enemy);

namespace hod::fs_f_deathpart {


void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
  float t_old = 0.0f;
  Step2 fall{};
#include "fs_f_deathpart.inc"
}

}  // namespace hod::fs_f_deathpart

// The hook: dt is the function's f1.
PORT_FUNC(sub_822C3AD0) {
  hod::fs_f_deathpart::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
