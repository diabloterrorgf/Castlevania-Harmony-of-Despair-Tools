// openhod: per-frame steps of effects, scaled by the frame time (fs_g_effects.h; framestep.h). The addresses are the
// game's (title update 2).
//
// - sub_82271C80 (Brauner, weapon skill 41) and sub_8228DCB8 (Dracula): the height +116 grows by 0.005 t and by t a call
//   -> RampProduct, RampAfter.
// - sub_822D6800 (the Harpy's puff): +132 *= +184, +100 *= +184 + 0.01 -> FactorF.
// - sub_8249D950 (the Brauner soul's paint): vy += 0.098 -> StepV.
// - sub_823A6DF8 (drifting motes of a stage): position += drift -> StepV. The part that follows the camera stays.
// - sub_8238E498 (swinging pieces beside the chandelier's code): angle += spin -> StepF. Its cell reads are the fork's
//   (harmonyrecomp_hodcollision.toml).
// - sub_824D5630 (feathers of the glyph `ram02`, a draw): fade += random -> StepF by the object manager's dt.
// - sub_824C2868 (Dracula's ray): alpha -= 32 at its end -> FadeBy.
// - sub_824C6F88 (Dracula's ash): the colours' bytes +-5, which turn round at exactly 0 and 255 -> whole steps, one for
//   each 60 FPS frame its timer crosses.
// - sub_824C9F08: one of 4 pictures a call -> the same.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_g_effects.cpp): plain C functions instead of hooks, the
// test's fakes for every function the bodies call.
#include "fs_g_effects.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
using rex::i32;
using rex::i64;
// (what the bodies call: the test's fakes)
REX_EXTERN(__restfpr_14);
REX_EXTERN(__restfpr_18);
REX_EXTERN(__restfpr_26);
REX_EXTERN(__restfpr_28);
REX_EXTERN(__restgprlr_23);
REX_EXTERN(__restgprlr_25);
REX_EXTERN(__restgprlr_26);
REX_EXTERN(__restgprlr_28);
REX_EXTERN(__restgprlr_29);
REX_EXTERN(__savefpr_14);
REX_EXTERN(__savefpr_18);
REX_EXTERN(__savefpr_26);
REX_EXTERN(__savefpr_28);
REX_EXTERN(__savegprlr_23);
REX_EXTERN(__savegprlr_25);
REX_EXTERN(__savegprlr_26);
REX_EXTERN(__savegprlr_28);
REX_EXTERN(__savegprlr_29);
REX_EXTERN(sub_822328E8);
REX_EXTERN(sub_82233740);
REX_EXTERN(sub_82233840);
REX_EXTERN(sub_822338E0);
REX_EXTERN(sub_8225CEC0);
REX_EXTERN(sub_822D2870);
REX_EXTERN(sub_8238EE78);
REX_EXTERN(sub_823A7228);
REX_EXTERN(sub_823C2D80);
REX_EXTERN(sub_823C37D0);
REX_EXTERN(sub_823D3330);
REX_EXTERN(sub_824827F0);
REX_EXTERN(sub_824CA438);
REX_EXTERN(sub_825C0408);
REX_EXTERN(sub_825C0958);
REX_EXTERN(sub_825FC4B0);
REX_EXTERN(sub_82755778);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

// The game's code reads the map through these in the fork (harmonyrecomp_hodcollision.toml redirects these functions'
// calls). The redirects are applied when the body is generated, so the .inc calls the targets itself.
extern "C" REX_FUNC(HodCellRead_Enemy);

namespace hod::fs_g {

void RunStretchA(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_g_effects_stretch_a.inc"
}

void RunStretchB(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_g_effects_stretch_b.inc"
}

void RunPuff(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_g_effects_puff.inc"
}

void RunPaint(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_g_effects_paint.inc"
}

void RunMotes(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_g_effects_motes.inc"
}

void RunSwing(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_g_effects_swing.inc"
}

void RunFeathers(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_g_effects_feathers.inc"
}

void RunRayEnd(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_g_effects_rayend.inc"
}

void RunAsh(PPCContext& __restrict ctx, uint8_t* base, float frames) {
  int n = 1;  // the 60 FPS frames this call owns (set by an added line)
#include "fs_g_effects_ash.inc"
}

void RunFlicker(PPCContext& __restrict ctx, uint8_t* base, float frames) {
  int n = 1;  // the 60 FPS frames this call owns (set by an added line)
#include "fs_g_effects_flicker.inc"
}

}  // namespace hod::fs_g

// The hooks.
PORT_FUNC(sub_82271C80) {
  hod::fs_g::RunStretchA(ctx, base, hod::framestep::Frames(hod::fs_g::ReadF(base, ctx.r3.u32 + 8)));
}
PORT_FUNC(sub_8228DCB8) {
  hod::fs_g::RunStretchB(ctx, base, hod::framestep::Frames(hod::fs_g::ReadF(base, ctx.r3.u32 + 8)));
}
PORT_FUNC(sub_822D6800) {
  hod::fs_g::RunPuff(ctx, base, hod::framestep::Frames(hod::fs_g::ReadF(base, ctx.r3.u32 + 8)));
}
PORT_FUNC(sub_8249D950) {
  hod::fs_g::RunPaint(ctx, base, hod::framestep::Frames(hod::fs_g::ReadF(base, ctx.r3.u32 + 8)));
}
PORT_FUNC(sub_823A6DF8) {
  hod::fs_g::RunMotes(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_8238E498) {
  hod::fs_g::RunSwing(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_824D5630) {
  hod::fs_g::RunFeathers(ctx, base, hod::framestep::Frames(hod::fs_g::ObjectDt(base)));
}
PORT_FUNC(sub_824C2868) {
  hod::fs_g::RunRayEnd(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_824C6F88) {
  hod::fs_g::RunAsh(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_824C9F08) {
  hod::fs_g::RunFlicker(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
