// openhod: the homing twins p_gs16 and p_mg13 with their per-frame steps scaled by the frame time (fs_homing.h;
// framestep.h). The labels in the comments are the game's addresses (title update 2).
//
// Each function is its generated body (fs_homing_*.inc, written by gen_fs_homing.py from the codegen) with one line
// added right before each instruction that takes a per-frame step. Everything else is the game's code as the codegen
// gives it, so its calls (the game's functions, the vtable calls) and its dt-scaled timers and fades stay as they are.
// Both are vt+0x68 updates with f1 = dt (kept in f29); the object's position moves by velocity * dt after them (the
// object manager), so only the speed, velocity and heading steps below ran at the call rate. The objects: state +368
// (0 spawn, 1 set up, 2 homing, 3 lost target, 4 end), state 3's step +372, speed +416 and its target +420, velocity
// +68/+72, heading +452 (velocity = (sin, cos)(heading) * speed in state 2). What stepped once a call:
//   sub_82579C00 (p_gs16):   state 3 step 3 (brake): speed x0.85 82579E1C, velocity x0.85 (vector 0x821F8C00)
//                            82579E64 / 82579E6C, until the speed is under +420 (then state 2)
//                            state 3 step 2: speed += 40 (0x821D8F34) 82579ECC, capped at 400 (0x821EB7E0)
//                            state 3 step 1 (drift, 0.5 s on its timer): velocity x0.95 (0x821F8AC0) 8257A068 /
//                            8257A074
//                            state 2: speed toward +420 by +-1 (0x82102FDC) with a snap 8257A42C / 8257A444; heading
//                            toward the target by 0.05 (0x821BFA40, sub_8224EE38's step f3: snaps within a step)
//                            8257A644
//   sub_8257B6E0 (p_mg13):   state 3 step 2 (brake): speed x0.95 (0x821CA2B4) 8257B810 (the velocity is set from it)
//                            state 3 step 1: speed += 2 (0x821D8F38) 8257B920, capped at 80 (0x821D64D0); heading
//                            toward the target by 0.03 (0x821BEEBC) 8257B8E8
//                            state 2: speed toward +420 by +-0.5 (0x82103838) with a snap 8257BCF0 / 8257BD08; heading
//                            by 0.03 8257BEA4
// -> additive steps Step(c, frames), factors Factor(c, frames). The caps and snaps are the game's own compares, so they
//    stay exact at every rate and only the step scales; each speeds up, brakes and turns as much per second of game
//    time at any rate.
// Left as the game has them: the timers (+424, +428, +432 += dt, +456 -= dt) and fades (alpha += dt * 400 in,
// -= dt * 600 out), the one-shot sets when a state starts, the state counters +368 / +372 (one step per state change),
// the speed's cap at the distance to the orbit point (sub_8257AD18: a distance, not a step), p_gs16's sounds 159 /
// 158 (SE_EN_BAT_WING / SE_EN_BAT_OUT, sub_82250AD8 at 82579DB4 / 8257A8BC; p_mg13 has none): one-shot triggers behind
// the sprite's cycle-end byte +74 == 0, so once per animation cycle (the sprite's animation steps by dt), and the
// retarget roll in state 2 (after +456 runs out, int(random(0, 100) + 200) % 200 == 0, about 1 in 100 calls, sets
// +493: a per-call chance, which no framestep form scales; at 120 FPS it comes about twice as soon on average).
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_homing.cpp): plain C functions instead of hooks,
// the test's fakes for every function the bodies call.
#include "fs_homing.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
// (what the bodies call: the test's fakes)
REX_EXTERN(__savegprlr_20);
REX_EXTERN(__restgprlr_20);
REX_EXTERN(__savegprlr_21);
REX_EXTERN(__restgprlr_21);
REX_EXTERN(sub_822328E8);
REX_EXTERN(sub_82232BA0);
REX_EXTERN(sub_82233D28);
REX_EXTERN(sub_8224EE38);
REX_EXTERN(sub_82250A78);
REX_EXTERN(sub_82250AD8);
REX_EXTERN(sub_82340028);
REX_EXTERN(sub_82454930);
REX_EXTERN(sub_824D3CB8);
REX_EXTERN(sub_8257AD18);
REX_EXTERN(sub_8257B3F8);
REX_EXTERN(sub_8257C460);
REX_EXTERN(sub_8257C580);
REX_EXTERN(sub_825C0368);
REX_EXTERN(sub_825C0408);
REX_EXTERN(sub_825C0958);
REX_EXTERN(sub_825FC4B0);
REX_EXTERN(sub_82755380);
REX_EXTERN(sub_82755460);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_homing {

void RunGs16(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_homing_gs16.inc"
}

void RunMg13(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_homing_mg13.inc"
}

}  // namespace hod::fs_homing

// The hooks: dt is each function's f1 (each keeps it in f29 and adds it to its timers).
PORT_FUNC(sub_82579C00) {
  hod::fs_homing::RunGs16(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_8257B6E0) {
  hod::fs_homing::RunMg13(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
