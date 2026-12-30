// openhod: a player's body that breaks into six pieces, with its per-frame steps scaled by the frame time
// (fs_f_bodyparts.h; framestep.h). The addresses are the game's (title update 2).
//
// The player's component 7 (vtable 0x821E9588, made for every player by 82464070, 76 bytes) is, while its flag +52 is
// set, a body in six pieces: 8246A428 puts them where the parts 0 to 5 of the character's animation 31 are, throws them
// (sound 168) and sets the alpha +72 to 255; sub_8246A698 moves them once a call (8246A318, its only caller, hands it
// the player's dt; kept in f28). It is started by the character's own event list (vt+1012 / +1016, 824474D8). Looks only:
// the pieces hit nothing. What stepped once a call:
//   the alpha +72 (an int) -= 2 8246A6E8; under 0 it is over: a puff, sound 56, the pieces freed -> 2 a frame (AlphaStep)
//   each piece in the air: its angle +24 += the spin +68 8246AAA0                                 -> Step
//   each piece in the air: vy +12 += 9.8 * its fall timer +28 8246AAC0                            -> Step
// Left as the game has them: a piece's move by velocity * dt and its fall timer (+= dt); what a landing does once: back
// out of the floor or wall, vx * 0.3, vy * -0.3, the timer 0, sound 169 for piece 4.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_f_bodyparts.cpp): a plain C function instead of the
// hook, the test's fakes for every function the body calls.
#include "fs_f_bodyparts.h"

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
REX_EXTERN(__savefpr_25);
REX_EXTERN(__restfpr_25);
REX_EXTERN(sub_8222D4D0);
REX_EXTERN(sub_822328E8);
REX_EXTERN(sub_823C29C8);
REX_EXTERN(sub_823C2D80);
REX_EXTERN(sub_823C31D8);
REX_EXTERN(sub_82453918);
REX_EXTERN(sub_8246A428);
REX_EXTERN(sub_8246AD60);
REX_EXTERN(sub_825FC4B0);
REX_EXTERN(sub_825FC588);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_f_bodyparts {

using ::hod::fs_f_shots::StepF;

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_f_bodyparts.inc"
}

}  // namespace hod::fs_f_bodyparts

// The hook: dt is the function's f1.
PORT_FUNC(sub_8246A698) {
  hod::fs_f_bodyparts::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
