// openhod: the thrown axe, with its per-frame steps scaled by the frame time (fs_axeshot.h; framestep.h). The labels in
// the comments are the game's addresses (title update 2).
//
// The player's axe sub-weapon (82488250 -> 8248B820) and the Axe Knight (822F6DE0) make it with sub_82498EA8.
// sub_82499240 is its update (vt+0x68 of 0x821EA310, f1 = dt), called by 824823A0 with the frame's dt right after that
// moved the axe by velocity (+68/+72) * dt. The function is its generated body (fs_axeshot_update.inc, written by
// gen_fs_axeshot.py from the codegen) with one line added right before each instruction that takes a per-frame step
// (and one that keeps the timer's old value). The player's axe is always kind 0 (+392; 82498FE0), the Axe Knight's 0, 1
// or 2. What stepped once a call in state 1 (+432):
//   every axe: the angle +364 += +368 * 1.5 (kind 2: -=) 82499718 / 82499720: 0.3 a call, it spun twice as fast at
//     120 FPS.
//   kind 0 (a lob): the fall timer +264 += 1/59.94 8249939C (its own fall is vy += 588 * dt, up to 600: right already).
//     The shared gravity (fs_objgravity.cpp) reads +264 once a hit or a bounce sets +262, so a later fall was faster.
//   kinds 1 and 2 (thrown straight), from 1 s on: vx -= +408 / 30 until it has turned round to -(+408) 82499570.
//   after a hit or a bounce (+376 > 0): the fade +380 = int(+380 + 240 * dt) 82499618. It uses dt, but the int drops
//     the rest every call: 4 at 60 FPS, 1 of 1.67 at 144, 1 of 1.99 in a call just under 1/120 s.
//   past 5 s: the hits +376 += 1 8249975C (the first starts the fade; a later bounce divides by the count).
//   an enemy's axe (+402): sound 83 in every call with int(+360 * 60) % 20 == 0 824992CC: twice at 120 FPS.
// -> additive steps Step(c, frames); the turn stops at -(+408) (TurnStep); the fade counts the 1/240 s its timer +360
//    crossed (FadeStep), the hits its 60 FPS frames (AgeStep), the sound comes once a frame number (SoundGate).
// Left as the game has them: the timer +360 (+= dt), kind 0's fall, and what a call does once: state 0 (set-up), the end
// at fade 255, state 2 (gone), the glow put where the axe is, the hit 8249A3C0 and the bounce 82499C30.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_axeshot.cpp): plain C functions instead of hooks,
// the test's fakes for every function the body calls.
#include "fs_axeshot.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
using rex::i64;
// (what the body calls: the test's fakes)
REX_EXTERN(__savegprlr_25);
REX_EXTERN(__restgprlr_25);
REX_EXTERN(sub_822328E8);
REX_EXTERN(sub_82232BA0);
REX_EXTERN(sub_82233D28);
REX_EXTERN(sub_822509C0);
REX_EXTERN(sub_82250AD8);
REX_EXTERN(sub_823C3150);
REX_EXTERN(sub_825FC4B0);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_axeshot {

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
  float t_old = 0.0f;  // the timer +360 before this call's dt (set by an added line)
#include "fs_axeshot_update.inc"
}

}  // namespace hod::fs_axeshot

// The hook: dt is the function's f1 (it adds it to its timer +360).
PORT_FUNC(sub_82499240) {
  hod::fs_axeshot::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
