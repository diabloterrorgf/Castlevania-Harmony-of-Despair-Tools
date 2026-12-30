// openhod: the piece the Minotaur throws, with its per-frame steps scaled by the frame time (fs_minoshot.h;
// framestep.h). The labels in the comments are the game's addresses (title update 2).
//
// The Minotaur's method sub_82337340 (in its vtable right before its think 82337A00, minoHD) makes the piece;
// sub_824EE470 is the piece's update (vt+0x64 of 0x821ECCA0, f1 = dt). The function is its generated body
// (fs_minoshot_update.inc, written by gen_fs_minoshot.py from the codegen) with one line added right before each
// instruction that takes a per-frame step (and one that keeps the timer's old value). The game calls it
// from 824822B8 (vt+0x14) with the frame's dt and moves the object by velocity (+68/+72) * dt in 824823A0. Its states
// (+380) and what stepped once a call:
//   0 start (one call). 1 fly: vy += 5 (vector 0x821F8A10) 824EE4F8; the angle +400 += random(0.1, 1.5) * +404
//     (+-0.05) * 0.5 824EE524; after a hit or a bounce (+384 > 0) an effect in each of the first three calls (+408)
//     824EE570 and the fade +424 (an int) += 8 824EE5AC, alpha 255 - fade; it ends (2) when the fade is 255 or more,
//     or after 10 s.
//   2 gone.
// -> additive steps Step(c, frames); the fade counts the 1/480 s its timer +392 crossed (FadeStep), the effects wait
//    for a 60 FPS frame number (HitGate).
// Left as the game has them: the timer +392 (+= dt) and the bounce it asks for (vt+108) in a call that finds the
// floor.
// The other half of its fall is 824822B8's own (+262 is set when it is made, 824EE398): fs_objgravity.cpp.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_minoshot.cpp): plain C functions instead of hooks,
// the test's fakes for every function the body calls.
#include "fs_minoshot.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
// (what the body calls: the test's fakes)
REX_EXTERN(__savegprlr_27);
REX_EXTERN(__restgprlr_27);
REX_EXTERN(sub_823C2D80);
REX_EXTERN(sub_823C3150);
REX_EXTERN(sub_82454930);
REX_EXTERN(sub_825C0958);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_minoshot {

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
  float t_old = 0.0f;  // the timer +392 before this call's dt (set by an added line)
#include "fs_minoshot_update.inc"
}

}  // namespace hod::fs_minoshot

// The hook: dt is the function's f1 (it adds it to its timer +392).
PORT_FUNC(sub_824EE470) {
  hod::fs_minoshot::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
