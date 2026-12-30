// openhod: Brauner's projectiles with their per-frame steps scaled by the frame time (fs_brauner_shots.h;
// framestep.h). The labels in the comments are the game's addresses (title update 2).
//
// Each function is its generated body (fs_bshots_*.inc, written by gen_fs_brauner_shots.py from the codegen) with one
// line added right before each instruction that takes a per-frame step. Everything else is the game's code as the
// codegen gives it, so its calls (the game's functions, the vtable calls) and its dt-scaled timers and fades stay as
// they are. All four are vt+0x68 updates with f1 = dt; the object's position moves by velocity * dt after them (the
// object manager), so only the velocity steps and the spins below ran at the call rate. What stepped once a call:
//   sub_824A3FB8 (p_noroi):  state 3: vy += 9.8 (vector 0x821F9240) 824A4358; the spin +448 += +452 (+-0.3, the
//                            sprite's angle, vt+100) 824A428C
//                            state 4: vx, vy x0.8 (vector 0x821F8C10) 824A43FC / 824A441C; the spin 824A4398 (the
//                            state ends when the spin passes pi or 0, so its length follows the spin)
//   sub_824A5AA0 (p_doku):   state 3 from 0.25 s on: vx, vy x0.85 (vector 0x821F8C00) 824A63F0 / 824A63FC
//                            state 5: sound 317 on int(+416 * 60) % 20 == 0 (824A5B28): a frame-number event
//   sub_824A77F0 (the object the doku class 824A6F68 spawns):
//                            states 1 and 2: vy += 9.8 (vector 0x821F9240) 824A7C58 / 824A7A34; the angle +388 +-=
//                            0.01 (0x821C8AF0, vt+100) 824A7B9C / 824A7BA4 / 824A7958 / 824A7960
//   sub_824A8740:            state 3: vy += 9.8 824A8BCC; the spin +392 += +396 (+-0.25) 824A8B08
//                            state 4: vx, vy x0.8 (0x821F8C10) 824A8958 / 824A8978; the spin 824A88FC (the state
//                            ends when |vy| < 8 and the spin passes +-4 pi)
// -> additive steps Step(c, frames), factors Factor(c, frames), the sound framestep::FramesBetween on the timer the
//    state steps (SoundGate): each moves, turns and slows as much per second of game time at any rate.
// Left as the game has them: the timers and fades (+424..+444, +376/+380/+400, +416, +428/+432, +388 in the doku,
// all += dt or dt * k), the one-shot velocity and angle sets when a state starts, the state counter +356 (one step per
// state change), and p_doku's ten calls of sub_824A7160 a call (each gets dt in f1; not ported here).
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_brauner_shots.cpp): plain C functions instead of
// hooks, the test's fakes for every function the bodies call.
#include "fs_brauner_shots.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
// (what the bodies call: the test's fakes)
REX_EXTERN(__savegprlr_24);
REX_EXTERN(__restgprlr_24);
REX_EXTERN(__savegprlr_25);
REX_EXTERN(__restgprlr_25);
REX_EXTERN(__savegprlr_29);
REX_EXTERN(__restgprlr_29);
REX_EXTERN(__savefpr_25);
REX_EXTERN(__restfpr_25);
REX_EXTERN(__savefpr_28);
REX_EXTERN(__restfpr_28);
REX_EXTERN(sub_82223348);
REX_EXTERN(sub_82250AD8);
REX_EXTERN(sub_8225CEC0);
REX_EXTERN(sub_82340028);
REX_EXTERN(sub_82367E00);
REX_EXTERN(sub_823C2468);
REX_EXTERN(sub_823C2720);
REX_EXTERN(sub_823C2D80);
REX_EXTERN(sub_823C3150);
REX_EXTERN(sub_82454930);
REX_EXTERN(sub_824A7160);
REX_EXTERN(sub_824A8E28);
REX_EXTERN(sub_825C0958);
REX_EXTERN(sub_82755380);
REX_EXTERN(sub_82755460);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_brauner_shots {

void RunNoroi(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_bshots_noroi.inc"
}

void RunDoku(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_bshots_doku.inc"
}

void RunDokuDrop(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_bshots_dokudrop.inc"
}

void Run8740(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_bshots_8740.inc"
}

}  // namespace hod::fs_brauner_shots

// The hooks: dt is each function's f1 (each keeps it in f30, the doku in f28, and adds it to its timers).
PORT_FUNC(sub_824A3FB8) {
  hod::fs_brauner_shots::RunNoroi(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_824A5AA0) {
  hod::fs_brauner_shots::RunDoku(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_824A77F0) {
  hod::fs_brauner_shots::RunDokuDrop(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_824A8740) {
  hod::fs_brauner_shots::Run8740(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
