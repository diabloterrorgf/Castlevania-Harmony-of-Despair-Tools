// openhod: the thrown objects' shared gravity with its per-frame step scaled by the frame time (fs_objgravity.h;
// framestep.h). The labels in the comments are the game's addresses (title update 2).
//
// sub_824822B8 is vt+0x14 of the base object of projectiles and effects (825BF068 calls it for every object, f1 = dt).
// Unless the object is held (vt+72) or not ready (+328 = 0) it runs the object's update vt+0x64 (dt); then, when the
// object asks for gravity (+262; off when it is made, turned on by a dozen classes) and is not still (+180): its fall timer
// +264 += dt, and vy (+72) += 9.8 * +264 once a call 82482378.
// -> Step(9.8 * +264, frames). The function is its generated body (fs_objgravity_step.inc, written by
//    gen_fs_objgravity.py from the codegen) with one line added right before that instruction.
// Found with the Minotaur's piece (fs_minoshot.h): it sets +262 when it is made, and half its fall comes from here.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_objgravity.cpp): a plain C function instead of a
// hook.
#include "fs_objgravity.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_objgravity {

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_objgravity_step.inc"
}

}  // namespace hod::fs_objgravity

// The hook: dt is the function's f1 (it keeps it in f31, hands it to the update and adds it to +264).
PORT_FUNC(sub_824822B8) {
  hod::fs_objgravity::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
