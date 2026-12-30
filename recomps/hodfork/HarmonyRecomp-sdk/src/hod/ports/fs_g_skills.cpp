// openhod: per-frame steps of skills and shots, scaled by the frame time (fs_g_skills.h; framestep.h). The addresses are
// the game's (title update 2). All are called with f1 = dt.
//
// - sub_824DB270 (the Moldy Corpse's spores; soul 48, spell 15): in a wall the velocity gets 8 * its depth a call
//   -> StepF; one of its pictures changes at every 5th call -> the 60 FPS frames of the call.
// - sub_82524380 (a union's object): size += 0.05 + 0.3 t^2 -> StepF, SquareAfter; an effect at every 5th frame number
//   -> EveryAfter.
// - sub_8254CE38 (the union with `SE_WAZA_THUMMER`): brightness -= 1 % of its direction -> StepV, and -= its end's timer
//   -> RampAfter. Its trail shows the places of the last 5 calls and is left as it is (shorter by 40 ms at 120 FPS).
// - sub_825170B8 (the Buer soul's flames): 30 % of the way to the player -> BlendV.
// - sub_82540A90 (Blue Splash), sub_82526760 (a union, sound 31), sub_824DD928 (Hellfire, dark magic, Aliorumnas): a splash,
//   sound or afterimage at every 6th, 50th and 3rd frame number -> EveryBefore.
// - sub_8258D628 (a weapon's object): angle += 15 rad -> StepF.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_g_skills.cpp): plain C functions instead of hooks, the
// test's fakes for every function the bodies call.
#include "fs_g_skills.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
using rex::i32;
using rex::i64;
// (what the bodies call: the test's fakes)
REX_EXTERN(__restfpr_25);
REX_EXTERN(__restgprlr_23);
REX_EXTERN(__restgprlr_25);
REX_EXTERN(__restgprlr_27);
REX_EXTERN(__restgprlr_28);
REX_EXTERN(__restgprlr_29);
REX_EXTERN(__savefpr_25);
REX_EXTERN(__savegprlr_23);
REX_EXTERN(__savegprlr_25);
REX_EXTERN(__savegprlr_27);
REX_EXTERN(__savegprlr_28);
REX_EXTERN(__savegprlr_29);
REX_EXTERN(sub_822269F0);
REX_EXTERN(sub_82226B70);
REX_EXTERN(sub_82227048);
REX_EXTERN(sub_82227110);
REX_EXTERN(sub_82250AD8);
REX_EXTERN(sub_82367E00);
REX_EXTERN(sub_82371AF8);
REX_EXTERN(sub_823C2720);
REX_EXTERN(sub_823C2D80);
REX_EXTERN(sub_823C3150);
REX_EXTERN(sub_82448730);
REX_EXTERN(sub_82454930);
REX_EXTERN(sub_8245CD58);
REX_EXTERN(sub_824B9AB0);
REX_EXTERN(sub_824D3CB8);
REX_EXTERN(sub_824DE400);
REX_EXTERN(sub_82525018);
REX_EXTERN(sub_82525D88);
REX_EXTERN(sub_82541C60);
REX_EXTERN(sub_8254D568);
REX_EXTERN(sub_8254EC18);
REX_EXTERN(sub_825C0368);
REX_EXTERN(sub_825C08C8);
REX_EXTERN(sub_825C0958);
REX_EXTERN(sub_825FC4B0);
REX_EXTERN(sub_825FC588);
REX_EXTERN(sub_82755380);
REX_EXTERN(sub_82755460);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_g {

void RunSpores(PPCContext& __restrict ctx, uint8_t* base, float frames) {
  int n = 1;  // the 60 FPS frames this call owns (set by an added line)
#include "fs_g_skills_spores.inc"
}

void RunUnion(PPCContext& __restrict ctx, uint8_t* base, float frames) {
  float t_old = 0.0f;  // the timer before its step (set by an added line)
#include "fs_g_skills_union.inc"
}

void RunThunder(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_g_skills_thunder.inc"
}

void RunFlames(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_g_skills_flames.inc"
}

void RunSplash(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_g_skills_splash.inc"
}

void RunHum(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_g_skills_hum.inc"
}

void RunHellfire(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_g_skills_hellfire.inc"
}

void RunSpin(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_g_skills_spin.inc"
}

}  // namespace hod::fs_g

// The hooks.
PORT_FUNC(sub_824DB270) {
  hod::fs_g::RunSpores(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_82524380) {
  hod::fs_g::RunUnion(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_8254CE38) {
  hod::fs_g::RunThunder(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_825170B8) {
  hod::fs_g::RunFlames(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_82540A90) {
  hod::fs_g::RunSplash(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_82526760) {
  hod::fs_g::RunHum(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_824DD928) {
  hod::fs_g::RunHellfire(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_8258D628) {
  hod::fs_g::RunSpin(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
