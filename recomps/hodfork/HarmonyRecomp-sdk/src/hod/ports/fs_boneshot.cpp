// openhod: the thrown bone, with its per-frame steps scaled by the frame time (fs_boneshot.h; framestep.h). The labels
// in the comments are the game's addresses (title update 2).
//
// The Skeleton (8236D030) and the player's bone item (8248BBE0, 8248D7C0) make it with sub_8249DC40 and turn its gravity
// on (+262). sub_8249DFD0 is its update (vt+0x68 of 0x821EA5F0, f1 = dt). The function is its generated body
// (fs_boneshot_update.inc, written by gen_fs_boneshot.py from the codegen) with one line added right before each
// instruction that takes a per-frame step (and one that keeps the timer's old value).
// One frame of it: 825BF068 calls 824822B8 (vt+0x14), the gravity all thrown objects share (fs_objgravity.cpp:
// +264 += dt, vy += 9.8 * +264); then 825BD7D0 calls 824823A0 (vt+0x1C) with the same dt, which moves the bone by
// velocity (+68/+72) * dt and calls this update with that dt. What stepped once a call:
//   every state: vy += (10 + 5 * +392) * +264 8249E068, on top of the shared gravity.
//   1 fly: after a hit or a bounce (+376 > 0) the alpha +384 (an int from 255) -= 2 8249E120; it ends (2) at 0.
// -> Step(c, frames); the alpha counts the 1/120 s its timer +360 crossed (FadeStep).
// Left as the game has them: the timer +360 and the spin (+364 += +368 * dt), both by dt already; what a call does once:
// state 0 (set-up), the end after 10 s or at alpha 0, state 2 (gone), +380 put back in the call after a hit; and the
// bounce 8249E228 the move asks for in a call that finds the floor.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_boneshot.cpp): plain C functions instead of hooks,
// the test's fakes for every function the body calls.
#include "fs_boneshot.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
using rex::i64;
// (what the body calls: the test's fakes)
REX_EXTERN(__savegprlr_29);
REX_EXTERN(__restgprlr_29);
REX_EXTERN(sub_823C3150);
REX_EXTERN(sub_825993B0);
REX_EXTERN(sub_825C0958);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_boneshot {

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
  float t_old = 0.0f;  // the timer +360 before this call's dt (set by an added line)
#include "fs_boneshot_update.inc"
}

}  // namespace hod::fs_boneshot

// The hook: dt is the function's f1 (it adds it to its timer +360).
PORT_FUNC(sub_8249DFD0) {
  hod::fs_boneshot::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
