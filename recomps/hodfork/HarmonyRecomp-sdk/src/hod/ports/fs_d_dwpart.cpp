// openhod: a dead Dead Warrior's flying part with its gravity scaled by the frame time (fs_d_dwpart.h; framestep.h).
// The labels in the comments are the game's addresses (title update 2).
//
// The function is its generated body (fs_d_dwpart.inc, written by gen_fs_d_dwpart.py from the codegen) with one line
// added right before the instruction that takes the per-frame step. A part is 36 bytes at obj + 62376 + 36 * i: state
// +0, position +4/+8, angle +12, turn speed +16, alpha +20, fall speed +24, throw speed +28. What stepped once a call:
//   state 1 (flying): fall speed += 5 (8232496C) -> Step(5, frames)
// Left as the game has them: the angle (+= turn speed * dt, 8232498C), the position (+= the throw direction obj +
// 62860 * throw speed, plus the fall speed, all * dt), the two random speeds of state 0 and the effect of state 2 (once
// each), the floor probe (a test, not a step).
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_d_dwpart.cpp): a plain C function instead of the
// hook, the test's fakes for every function the body calls.
#include "fs_d_dwpart.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
// (what the body calls: the test's fakes)
REX_EXTERN(__savegprlr_23);
REX_EXTERN(__restgprlr_23);
REX_EXTERN(__savefpr_28);
REX_EXTERN(__restfpr_28);
REX_EXTERN(sub_82228780);
REX_EXTERN(sub_822328E8);
REX_EXTERN(sub_822400E0);
REX_EXTERN(sub_82325480);
REX_EXTERN(sub_825C08C8);
REX_EXTERN(sub_825FC4B0);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

// The floor probe sub_823C2D80 as the game's enemy code calls it in the fork: harmonyrecomp_hodcollision.toml redirects
// this function's call to it. The redirect is applied when the body is generated, so the .inc calls the target itself.
extern "C" REX_FUNC(HodFloorProbe_Enemy);

namespace hod::fs_d_dwpart {

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_d_dwpart.inc"
}

}  // namespace hod::fs_d_dwpart

// The hook: f1 is dt. The only caller is the Dead Warrior's think sub_82323778, ported in fs_deadwarrior.cpp: its Death()
// sets f1 = dt before each of the 13 calls.
PORT_FUNC(sub_82324570) { hod::fs_d_dwpart::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64))); }
