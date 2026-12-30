// openhod: the bottle of the skill object p_mg14, with its per-frame steps scaled by the frame time (fs_f_mg14bottle.h;
// framestep.h). The addresses are the game's (title update 2).
//
// 8257E400 makes it (vtable 0x821F2988) with its gravity on (+262), alpha 255 and hits 0. One frame of it, as of the
// thrown bone (fs_boneshot.cpp): the shared gravity 824822B8 (fs_objgravity.cpp), then 824823A0 (vt+0x1C) moves it by
// velocity * dt, puts dt back into f1 (824824B8) and calls this update (vt+0x68). What stepped once a call in state 1
// (+388):
//   the angle +364 += +368 (0.05 to 0.2, rolled in state 0) 82577E74                     -> Step
//   after a bounce (+376 > 0) the alpha +384 (an int) -= 2 82577ED0; gone at 0           -> the 1/120 s its timer
//                                                                                           crossed (FadeStep)
// Left as the game has them: the timer +360 (+= dt; the end after 10 s); state 0 (one call: the rolls); state 2 (gone);
// +380 put back in the call after a bounce; the bounce 82577FC0 itself (vt+0x6C), once in a call that finds the floor.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_f_mg14bottle.cpp): a plain C function instead of the
// hook, the test's fakes for every function the body calls.
#include "fs_f_mg14bottle.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::f32;
using rex::f64;
using rex::i64;
// (what the body calls: the test's fakes)
REX_EXTERN(__savegprlr_29);
REX_EXTERN(__restgprlr_29);
REX_EXTERN(sub_823C3150);
REX_EXTERN(sub_825C0958);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_f_mg14bottle {

using ::hod::fs_f_shots::StepF;

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
  float t_old = 0.0f;  // the timer +360 before this call's dt (set by an added line)
#include "fs_f_mg14bottle.inc"
}

}  // namespace hod::fs_f_mg14bottle

// The hook: dt is the function's f1 (it adds it to its timer +360).
PORT_FUNC(sub_82577E10) {
  hod::fs_f_mg14bottle::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
