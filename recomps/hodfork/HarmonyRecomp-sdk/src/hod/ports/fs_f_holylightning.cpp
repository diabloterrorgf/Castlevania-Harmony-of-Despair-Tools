// openhod: the bolt of Holy Lightning, with its per-frame steps scaled by the frame time (fs_f_holylightning.h; framestep.h).
// The addresses are the game's (title update 2).
//
// Vtable 0x821EFFF8. Its move 824823A0 (vt+0x1C) moves it by velocity * dt, puts dt back into f1 (824824B8) and calls
// this update (vt+0x68), which keeps it in f30. State +848: 0 waits, 1 set up, 2 flies on, 3 goes after its target +852,
// 4 bursts (after a hit 825456F8 or at a wall 825458AC), 5 gone. What stepped once a call:
//   3: the flight turns to its target by 0.1 of the way, less and less from 1 s to 1.1 s 82544528 -> 1 - 0.9 ^ frames
//   4: the size += 8 * t * t 825443D0 (t = the timer +888, from 0)             -> what whole frames add (BurstSize)
//   4: the alpha = int(alpha - 400 * t * t), gone at 0 82544420                  -> what whole frames take (BurstFade)
//   2 and 3, once it fades (+909): the alpha = int(alpha - 400 * dt) 82544694, 825448B0: by dt, but the int drops the
//     rest every call, so it took 7 a frame at 60 FPS (420 a second) and 480 a second at 120 -> the 1/420 s the
//     timer crosses (Fade)
// The burst's size is looks only: vt+0x78 825456D0, which tells the game what the bolt can hit, says nothing (+172 = -1)
// from state 4 on and while it fades. The hit boxes do follow the size (a picture's boxes are made with its scale and
// angle: 8225C270 -> 823D39D0), but the size they can hit with, in flight, grows by 3 * dt.
// Left as the game has them: the timer, the speed +896 (200 * dt up to 100) and the size in flight, by dt; states 0 and 1.
// Its small sparks 82544F30, called at the end, step by dt but each rolls 1 in 2 a call for its start.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_f_holylightning.cpp): a plain C function instead of the
// hook, the test's fakes for every function the body calls.
#include "fs_f_holylightning.h"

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
REX_EXTERN(sub_82250AD8);
REX_EXTERN(sub_823C3150);
REX_EXTERN(sub_82454930);
REX_EXTERN(sub_82534650);
REX_EXTERN(sub_82544F30);
REX_EXTERN(sub_825455F0);
REX_EXTERN(sub_825458D0);
REX_EXTERN(sub_82545DB8);
REX_EXTERN(sub_82755380);
REX_EXTERN(sub_82755460);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_f_holylightning {

using ::hod::fs_f_bosses::BlendF;

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
  float t_old = 0.0f;
#include "fs_f_holylightning.inc"
}

}  // namespace hod::fs_f_holylightning

// The hook: dt is the function's f1.
PORT_FUNC(sub_82544318) {
  hod::fs_f_holylightning::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
