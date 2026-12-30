// openhod: the player's mist with its per-frame steps scaled by the frame time (fs_misttrail.h; framestep.h). The labels
// in the comments are the game's addresses (title update 2).
//
// sub_82468008 is vt+12 of the player's component 3 (vtable 0x821E9548). The player's update 82448C70 calls that slot of
// every component with f1 = its own dt (82448D54), and this one adds f1 to its timer +64 and moves its waves +20 by
// +24 * f1: seconds. It runs for every player, but goes on only while the character module says the mist is at work
// (entry 266, bit 0x20; the fork's answer knows the call by its return address 824680A0, which the copied body keeps).
//
// The mist is a sheet of 17 x 17 points round a centre (+72, +76) that lags behind the player. +56 holds each point's
// offset (x, y first; 40 bytes a point), +80 points at the mist's alpha: a float of the character module's state (Alucard 37 and 38: +28, from the state's
// timer +24, which adds the module's dt: by time already), 0 to 1 as he turns to mist, -1 to 0 as he forms again. There is
// no list of past places and no point pushed a call: the sheet's length comes from the offsets. What each call does:
//   forming (82468174):  the centre goes f12 = alpha + 1 of the way to the player, the offsets lose f12 of themselves
//                        (82468228, 82468224, 8246825C, 82468264): an approach per call
//   the player more than 32 px off on an axis (824682D0, 8246838C, 824684B8, 8246857C): the centre is dragged to 32 px
//                        and every offset goes back by as much (by distance: right at any rate); the front column or
//                        row is set to -move * |place| / 16, so it bends by the move of ONE CALL; the points behind it
//                        follow at most 2 px a point apart (a limit, not a step)
//   not (82468484, 82468680): the offsets x0.95 per call; the centre creeps by at most 8 px/s * dt (by dt already)
//   the rest:            the vertices +60 are written anew each call from +56, +72, +76 and the alpha
// -> f12 becomes 1 - (1 - f12)^frames, 0.95 becomes 0.95^frames, and the bend is taken from the move per 60 FPS frame.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_misttrail.cpp): a plain C function instead of a
// hook, the test's fakes for every function the body calls.
#include "fs_misttrail.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
// (what the body calls: the test's fakes)
REX_EXTERN(__savegprlr_25);
REX_EXTERN(__restgprlr_25);
REX_EXTERN(__savefpr_24);
REX_EXTERN(__restfpr_24);
REX_EXTERN(sub_822D2870);
REX_EXTERN(sub_824486B8);
REX_EXTERN(sub_824648F8);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_misttrail {

void RunUpdate(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_misttrail_update.inc"
}

}  // namespace hod::fs_misttrail

// The hook: dt is the function's f1 (it keeps it in f25 and adds it to +64).
PORT_FUNC(sub_82468008) {
  hod::fs_misttrail::RunUpdate(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
