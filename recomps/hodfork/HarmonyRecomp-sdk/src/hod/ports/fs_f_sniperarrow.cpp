// openhod: the Amalaric Sniper's arrow p_ub00, with its per-frame steps scaled by the frame time (fs_f_sniperarrow.h;
// framestep.h). The addresses are the game's (title update 2).
//
// The Amalaric Sniper (822ED590, 822F0FC0) and the skill object with the same arrow (82578E58, once per shot) make it
// with 82497A20 (vtable 0x821EA258). Its move 824823A0 (vt+0x1C) moves it by velocity * dt, puts dt back into f1
// (824824B8) and calls this update (vt+0x68), which keeps it in f31. What stepped once a call (state +356):
//   2 flying and 3 let go: the angle +388 += +392 824981D0 / 8249839C                    -> Step
//     (+392 is 0 until the arrow is given up, +400 > 0: the Sniper's 822ED0E8 counts it up for its arrows; then 0.5
//     one way or the other in state 2, a random -0.25 to 0.25 in state 3)
//   the same arrow's fade +404 (an int) += int(dt * 480) 824981DC / 82498518, gone (5) at 255: by dt, but the int drops
//     the rest every call                                                                -> the 1/480 s its timer
//                                                                                           crosses (FadeStep)
// Left as the game has them: the timer +380 (+= dt; the end after 10 s, and after 0.6 s in state 4); state 2's velocity,
// set anew each call; state 3's fall (vy += 600 * dt) and state 4's (vy += 588 * dt up to 300), spin (+-15.7 * dt) and
// fade (from the timer); what a call does once: state 0 (set-up, the glow), 1 (waits), the glow put out (+396), the
// sound, the roll of state 3's first call, 5 (gone).
// An arrow given up in state 2 also sets +262, the shared gravity (fs_objgravity.cpp), but takes its velocity back every
// call, so of that gravity only the last step is ever in its velocity: 9.8 * +264 px/s at 60 FPS and half of it at 120.
// It sinks 1.4 px in its fade at 60 FPS, 0.7 px at 120: left so.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_f_sniperarrow.cpp): a plain C function instead of
// the hook, the test's fakes for every function the body calls.
#include "fs_f_sniperarrow.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
using rex::i64;
// (what the body calls: the test's fakes)
REX_EXTERN(__savegprlr_26);
REX_EXTERN(__restgprlr_26);
REX_EXTERN(sub_822328E8);
REX_EXTERN(sub_822329C8);
REX_EXTERN(sub_82232BA0);
REX_EXTERN(sub_82233D28);
REX_EXTERN(sub_822509C0);
REX_EXTERN(sub_82250AD8);
REX_EXTERN(sub_82454930);
REX_EXTERN(sub_825C0958);
REX_EXTERN(sub_825FC4B0);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_f_sniperarrow {

using ::hod::fs_f_shots::StepF;

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_f_sniperarrow.inc"
}

}  // namespace hod::fs_f_sniperarrow

// The hook: dt is the function's f1.
PORT_FUNC(sub_82497F68) {
  hod::fs_f_sniperarrow::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
