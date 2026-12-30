// openhod: the Harpy's second shot, with its per-frame steps scaled by the frame time (fs_f_harpyshot.h; framestep.h).
// The addresses are the game's (title update 2).
//
// 822D3090 makes it (vtable 0x821EC378). Its move 824823A0 (vt+0x1C) moves it by velocity * dt, puts dt back into f1
// (824824B8) and calls this update (vt+0x68), which keeps it in f30. What stepped once a call in state 1 (+356, flying):
//   the angle +384 += +388 (0.5 one way or the other: 30 rad/s) 824D7C70                 -> Step
//   once it has hit something or flown 10 s (+404 not 0), the fade +396 (a float) += int(dt * 480) 824D7D9C, gone (2) at
//     255: by dt, but the int drops the rest every call                                  -> the 1/480 s its timer
//                                                                                           crosses (FadeStep)
// Left as the game has them: the timer +380 (+= dt); the velocity, set anew each call; the picture's offset +52/+56 (10 px
// along the flight); state 3 (after a hit 824D83D0 or in another room 824D7F68): its fall (vy += 588 * dt up to 300),
// spin (+-31.4 * dt), fade and end after 0.6 s, all by dt; what a call does once: state 0 (the angle at the start), 2
// (gone).
// A fading shot also sets +262, the shared gravity, but takes its velocity back every call: as the Sniper's arrow
// (fs_f_sniperarrow.cpp) it sinks 1.4 px in its fade at 60 FPS and 0.7 px at 120: left so.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_f_harpyshot.cpp): a plain C function instead of the
// hook, the test's fakes for every function the body calls.
#include "fs_f_harpyshot.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
using rex::i32;
using rex::i64;
// (what the body calls: the test's fakes)
REX_EXTERN(__savegprlr_28);
REX_EXTERN(__restgprlr_28);
REX_EXTERN(sub_82454930);
REX_EXTERN(sub_825C0368);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_f_harpyshot {

using ::hod::fs_f_shots::StepF;

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_f_harpyshot.inc"
}

}  // namespace hod::fs_f_harpyshot

// The hook: dt is the function's f1.
PORT_FUNC(sub_824D7A60) {
  hod::fs_f_harpyshot::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
