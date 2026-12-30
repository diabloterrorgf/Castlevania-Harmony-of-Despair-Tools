// openhod: the pieces of the breaking wall `gyuka`, with the per-frame steps scaled by the frame
// time (fs_f_gyuka.h; framestep.h). The addresses are the game's (title update 2).
//
// sub_823B4148: the wall's update 823B3BD0 calls it every frame once it is broken (its +248 is 2) with its own f1,
// dt. Eleven pieces of 60 bytes from obj + 308; counted from obj + 348 + 60i: delay +0, position -40/-36, velocity
// -32/-28, angle -16, timer -12, first spin -8, spin -4, dust done +4, spin's brake +8, spin timer +12, spin stopped
// +16. What stepped once a call for a piece whose delay is over:
//   angle += spin 823B4240                                                     -> StepF
//   vy += 9.8 * its timer 823B4260                                             -> RampAfter
//   spin -= (or +=) brake * its spin timer squared 823B42FC, stopped once it has turned its sign -> SquareAfter
// Left as the game has them: the delay and the timers (by dt), the moves (velocity * dt), the two puffs of dust
// (once).
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_f_gyuka.cpp): plain C functions instead of hooks,
// the test's fakes for every function the body calls.
#include "fs_f_gyuka.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
using rex::i32;
using rex::i64;
// (what the body calls: the test's fakes)
REX_EXTERN(__restgprlr_27);
REX_EXTERN(__savegprlr_27);
REX_EXTERN(sub_823B47C0);
REX_EXTERN(sub_824D3CB8);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_f_gyuka {

using namespace ::hod::fs_f_parts;

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_f_gyuka.inc"
}

}  // namespace hod::fs_f_gyuka

// The hook: dt is the function's f1 (it adds it to the pieces' timers; 823B3BD0 leaves f1 as it got it).
PORT_FUNC(sub_823B4148) {
  hod::fs_f_gyuka::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
