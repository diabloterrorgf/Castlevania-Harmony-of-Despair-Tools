// openhod: the hit object of the Cave Troll and Gergoth with its per-frame steps scaled by the frame time (fs_d_trollhit.h;
// framestep.h). The labels in the comments are the game's addresses (title update 2).
//
// The function is its generated body (fs_d_trollhit.inc, written by gen_fs_d_trollhit.py from the codegen) with one line
// added right before each instruction that takes a per-frame step; its calls and dt-scaled timers stay as they are. 
// The Cave Troll (822FDA28), Gergoth (8228F3B8) and 8248BE68 (called from 82488AE8) make the object (824AC220). Fields: state +812, full
// size +476 (H), size +484, growth +384, side +452, speed factor +472. What stepped once a call:
//   state 1 (swing): size += growth (824AC7C0), growth x0.95 (824AC7F0); starts at 0.1 H, ends at size >= H (14 frames)
//   state 2 (end):   size -= growth (824AC6EC), growth = 0.04 * H * +472 there; ends at size <= 0.01
// -> the growth by the sum of its own damped steps (GrowF), the damping by Factor, the shrink by Step.
// The size is gameplay, not only looks: in state 1 vt+0x78 (824ACE50) builds the attack's box each frame, 16 * size px
// long, so off 60 FPS the reach grew at the wrong speed and the attack window had the wrong length.
// No exact test reads a stepped field (the size's tests are < full and > 0.01), so a rate switched mid-life is safe.
// Left as the game has them: the timers +404 and +412..+432 (+= dt; they start by a compare with +404), the position
// (set from the owner, not stepped), and what a state change sets once.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_d_trollhit.cpp): a plain C function instead of the
// hook, the test's fakes for every function the body calls.
#include "fs_d_trollhit.h"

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
REX_EXTERN(sub_82250AD8);
REX_EXTERN(sub_824488D8);
REX_EXTERN(sub_82449F80);
REX_EXTERN(sub_82454930);
REX_EXTERN(sub_824D3CB8);
REX_EXTERN(sub_825C0368);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_d_trollhit {

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_d_trollhit.inc"
}

}  // namespace hod::fs_d_trollhit

// The hook: f1 is dt. The caller is sub_824823A0 (vt+0x1C): it moves the object by velocity * its f1, then puts the same
// f1 back (824824B8) for vt+0x68 (824824D4).
PORT_FUNC(sub_824AC4E8) { hod::fs_d_trollhit::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64))); }
