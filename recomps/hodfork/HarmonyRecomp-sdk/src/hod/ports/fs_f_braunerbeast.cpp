// openhod: Brauner's flying creature, with its per-frame steps scaled by the frame time (fs_f_braunerbeast.h;
// framestep.h). The addresses are the game's (title update 2).
//
// Vtable 0x821EA800. Its move 824823A0 (vt+0x1C, through 8250C728) moves it by velocity * dt, puts dt back into f1
// (824824B8) and calls this update (vt+0x68), which keeps it in f31. What stepped once a call, in state 4 (+356: it has
// passed the player's side and goes after him):
//   the brake: velocity +68 / +72 x (0.8 + roll(0, 0.05) * 60 * dt) 824A2760. The part with dt makes the game's own 60
//     FPS factor 0.8 + roll; at 120 FPS the call as it was braked twice, each time a little harder
//     -> (0.8 + roll) ^ frames, the same brake a second at every rate
//   the pull: once its timer +388 is past 0.1 + roll(0, 0.5), +364 / +368 += +372 / +376 (10 to the player) within
//     +-100 824A287C, 824A295C, and that is the velocity -> the pull and the brake go together (v = c * v + a a
//     frame, a top speed of about 57), so the pull is a * (1 - c ^ frames) / (1 - c): the same speeds at every rate
// Left as the game has them: the roll of the pull's start, which is a chance a call that rises to 1 at 0.6 s: twice the
// calls pull half as much; the angle +396, state 1's and 2's speed (500 * dt) and fade, by dt; what a call does once.
// The end tests `nearer than 7 px`, so a switched frame rate is safe.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_f_braunerbeast.cpp): a plain C function instead of the
// hook, the test's fakes for every function the body calls.
#include "fs_f_braunerbeast.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
using rex::i64;
// (what the body calls: the test's fakes)
REX_EXTERN(__savegprlr_27);
REX_EXTERN(__restgprlr_27);
REX_EXTERN(__savefpr_28);
REX_EXTERN(__restfpr_28);
REX_EXTERN(sub_82250AD8);
REX_EXTERN(sub_8225CEC0);
REX_EXTERN(sub_823C2468);
REX_EXTERN(sub_823C2720);
REX_EXTERN(sub_823C2D80);
REX_EXTERN(sub_82454930);
REX_EXTERN(sub_824A35B0);
REX_EXTERN(sub_825C0958);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_f_braunerbeast {


void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
  float share = 1.0f;
#include "fs_f_braunerbeast.inc"
}

}  // namespace hod::fs_f_braunerbeast

// The hook: dt is the function's f1.
PORT_FUNC(sub_824A2638) {
  hod::fs_f_braunerbeast::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
