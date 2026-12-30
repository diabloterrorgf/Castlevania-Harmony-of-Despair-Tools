// openhod: the ball of lightning and its sparks with their per-frame steps scaled by the frame time (fs_f_sparks.h;
// framestep.h). The addresses are the game's (title update 2).
//
// sub_824FD988 is the ball's update (vt+0x68 of 0x821ED868, f1 = dt, kept in f31): the spell Thunderbolt's, the Thunder
// Demon's and his soul's. It calls sub_824FDFD0 for each spark that runs (28 bytes each from +356); nothing else does, and
// that function gets no dt. What stepped once a call (state +932):
//   3 flying: the sparks' start count +936 += 1, 0 to 20 and round; spark i starts at 4 * i 824FDD4C -> StartCount
//   3 sound 127 on every 10th frame number of the timer 824FDC94                                     -> SoundGate
//   4 going out: the speed +944 = +944 * dt * 30 824FDA74 (half a frame at 60 FPS)                   -> SlowDown
//   a spark (3 and 4): its fade +12 += 478.2 / 59.94 824FE244 (by a frame time the game keeps fixed, 0x8291CC3C), over at
//     127.5 after 16 frames; its size +16 += its +20 = 0.0666 824FE254                                 -> Step
// Left as the game has them: the timer +964, the speed in state 3 (-= +948 * dt) and the pictures' fade +952 (+= 960 *
// dt); the count +940 of the picture's ended cycles (its +74, by dt); a spark's place, made anew each call from the ball's
// (one fixed frame ahead of it and 5 px along its way: no step); what is done once (states 0, 1, 2's end, a spark's
// start). A spark takes one call to start again after its end, so its round is 16.5 frames at 120 FPS and 17 at 60.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_f_sparks.cpp): a plain C function instead of the hook,
// the test's fakes for every function the bodies call.
#include "fs_f_sparks.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
using rex::i64;
// (what the bodies call: the test's fakes)
REX_EXTERN(__savegprlr_26);
REX_EXTERN(__restgprlr_26);
REX_EXTERN(__savegprlr_28);
REX_EXTERN(__restgprlr_28);
REX_EXTERN(sub_82250AD8);
REX_EXTERN(sub_8225CEC0);
REX_EXTERN(sub_823D4098);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_f_sparks {

using ::hod::fs_f_shots::StepF;

void RunSpark(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_f_sparks_one.inc"
}

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
// (the body's calls of the sparks' function go to the port, with the frames)
#define sub_824FDFD0(c, b) RunSpark(c, b, frames)
#include "fs_f_sparks.inc"
#undef sub_824FDFD0
}

}  // namespace hod::fs_f_sparks

// The hook: dt is the function's f1.
PORT_FUNC(sub_824FD988) {
  hod::fs_f_sparks::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
