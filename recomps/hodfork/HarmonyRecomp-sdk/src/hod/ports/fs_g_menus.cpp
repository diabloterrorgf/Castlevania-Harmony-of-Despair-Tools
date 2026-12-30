// openhod: per-frame steps of the menus and of the camera, scaled by the frame time (fs_g_menus.h; framestep.h). The
// addresses are the game's (title update 2). The cards of the menu book have theirs in book_cards.cpp.
//
// - sub_823D8E40 (a page of the menu book turns: sub_823D9758 calls it with f1 = dt and r4 = 0): its five points go 40 %
//   of the way to their places -> BlendF. The other callers (r4 = 1) put the points there at once.
// - sub_8240DFB8 (a list of seven entries): the one under the cursor grows, the others shrink, x0.75 of what is left
//   -> FactorF.
// - sub_8239A828 (`p_hd_menu00` in a stage): position += step -> StepV.
// - sub_823983F8 (three of its icons): go to their places by a fixed step and stop there -> StepF.
// - sub_82597678 (the camera, looking round with the right stick): the push +88 follows the stick by 0.12 -> StepF. It
//   gets no dt, it asks for the frame time itself (sub_825C01B8).
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_g_menus.cpp): plain C functions instead of hooks, the
// test's fakes for every function the bodies call.
#include "fs_g_menus.h"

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
REX_EXTERN(__restgprlr_25);
REX_EXTERN(__restgprlr_27);
REX_EXTERN(__savefpr_25);
REX_EXTERN(__savegprlr_25);
REX_EXTERN(__savegprlr_27);
REX_EXTERN(sub_82223348);
REX_EXTERN(sub_8222EA00);
REX_EXTERN(sub_82340028);
REX_EXTERN(sub_823D2520);
REX_EXTERN(sub_823DCB20);
REX_EXTERN(sub_82445318);
REX_EXTERN(sub_82445380);
REX_EXTERN(sub_82454930);
REX_EXTERN(sub_8245CCE8);
REX_EXTERN(sub_8245CD58);
REX_EXTERN(sub_82472740);
REX_EXTERN(sub_82472E40);
REX_EXTERN(sub_82597138);
REX_EXTERN(sub_82598150);
REX_EXTERN(sub_825981C0);
REX_EXTERN(sub_82598780);
REX_EXTERN(sub_82598BB8);
REX_EXTERN(sub_82598EE8);
REX_EXTERN(sub_825C01B8);
REX_EXTERN(sub_825C1030);
REX_EXTERN(sub_825C43C8);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_g {

void RunTurn(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_g_menus_turn.inc"
}

void RunList(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_g_menus_list.inc"
}

void RunStageMenu(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_g_menus_stagemenu.inc"
}

void RunIcons(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_g_menus_icons.inc"
}

void RunLook(PPCContext& __restrict ctx, uint8_t* base) {
  float frames = 1.0f;  // set by an added line
#include "fs_g_menus_look.inc"
}

}  // namespace hod::fs_g

// The hooks.
PORT_FUNC(sub_823D8E40) {
  hod::fs_g::RunTurn(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_8240DFB8) {
  hod::fs_g::RunList(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_8239A828) {
  hod::fs_g::RunStageMenu(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_823983F8) {
  hod::fs_g::RunIcons(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_82597678) {
  hod::fs_g::RunLook(ctx, base);
}
