// openhod: the Fleaman soul's flea and the Amalaric Sniper soul's object with their per-frame steps scaled by the frame
// time (fs_d_ubfade.h; framestep.h). The labels in the comments are the game's addresses (title update 2).
//
// Each function is its generated body (fs_d_ubfade_*.inc, written by gen_fs_d_ubfade.py from the codegen) with one line
// added right before each instruction that takes a per-frame step. Everything else is the game's code as the codegen
// gives it. Both objects are made by spawner 82577520 (its kinds 2 and 3: souls 31 Fleaman, 9 Amalaric Sniper); their
// updates are vt+0x68, called only by the shots' move step 824823A0 with its dt in f1, after it moved the object by
// velocity * dt. What stepped once a call:
//   sub_8257D4A8 (flea):    state 1 (hops for 3 s): gravity vy +72 += 10 + 0.4 t^2 8257DB20, t = +428, the seconds since
//                           the last landing; the game caps vy at 300 after it
//                           state 2 step 1 (fade): +392 += 4 8257D594, alpha = 255 - it, gone under 0; the sound 171 on
//                           every 5th frame number of +428 8257D55C
//   sub_82579010 (sniper):  state 3 (fade): +372 += 5 825790A0, alpha = 255 - it, gone at 0
//   sub_825793F0 (sniper):  state 1 (grows out): size +392 += 1 / d and d (+384, from 8) *= 1.12, 8257946C / 8257944C,
//                           until the size is 1. Called from 82579218 only, where f1 is still the update's dt.
// -> additive steps Step(c, frames), the sound by the frame numbers a call crosses, the growth by its closed form
//    (GrowStep). The caps and ends are the game's own compares.
// Left as the game has them: the timers (+412, +428, +364 += dt), all one-shot sets (the start position and speed, a
// landing's sound and new vy, the wall bounce's vx = -vx, the end effect), what is set anew from the state in each call
// (frame picture, hit box, alpha, scale), and the sniper object's events by its sprite's frame number (>= 40, > 80,
// > 103, each once behind a flag or a state change; the sprite's animation steps by dt).
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_d_ubfade.cpp): plain C functions instead of hooks,
// the test's fakes for every function the bodies call.
#include "fs_d_ubfade.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
// (what the bodies call: the test's fakes)
REX_EXTERN(__savegprlr_27);
REX_EXTERN(__restgprlr_27);
REX_EXTERN(__savegprlr_29);
REX_EXTERN(__restgprlr_29);
REX_EXTERN(sub_82228780);
REX_EXTERN(sub_822328E8);
REX_EXTERN(sub_82250AD8);
REX_EXTERN(sub_8225CEC0);
REX_EXTERN(sub_823C2720);
REX_EXTERN(sub_82454930);
REX_EXTERN(sub_825793F0);
REX_EXTERN(sub_8257DF88);
REX_EXTERN(sub_825C08C8);
REX_EXTERN(sub_825C0958);
REX_EXTERN(sub_825FC4B0);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_d_ubfade {

void RunFlea(PPCContext& __restrict ctx, uint8_t* base, float frames) {
  float fade_prev = 0.0f;  // the fade timer before this call (the .inc sets it; SoundGate reads it)
#include "fs_d_ubfade_flea.inc"
}

void RunSniper(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_d_ubfade_sniper.inc"
}

void RunGrow(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_d_ubfade_grow.inc"
}

}  // namespace hod::fs_d_ubfade

// The hooks: dt is each function's f1 (the grow step's too: its one caller is sub_82579010 in state 1, before anything
// there changes f1).
PORT_FUNC(sub_8257D4A8) {
  hod::fs_d_ubfade::RunFlea(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_82579010) {
  hod::fs_d_ubfade::RunSniper(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_825793F0) {
  hod::fs_d_ubfade::RunGrow(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
