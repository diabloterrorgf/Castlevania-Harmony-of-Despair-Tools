// openhod: Yorick's think (`succ`), with the per-frame steps scaled by the frame
// time (fs_f_succ.h; framestep.h). The addresses are the game's (title update 2).
//
// The think sub_82356AE0 (vt+0x70, f1 = dt, kept in f28; docs/research/ai_copies/succ.md). What stepped once a call:
//   dead (+62521 set by 82358428), his five parts i, all in the block at 82357D54 that runs after every state:
//     angle +62656 + 4i += 0.5 82357FA8                                        -> StepF
//     vy (+62580 + 8i) += 9.8 * its timer +62676 + 4i 82357FB8                 -> RampAfter
//     the fade +62696 (an int, from 255) -= 2 82358018, removed at 0 or below  -> FadeStep: whole steps, the rest in
//       the byte +62522 in 1/256 (the game writes that byte once, 0 when he dies, and never reads it)
// Left as the game has them: every timer that adds dt (the turn, the attack's 0.5 s, the parts' timers), the parts'
// moves (velocity * dt), his fall (240 * dt), velocities set and not stepped, the rolls (one a decision), a part's
// bounce (82358C48, once a touch of the ground). State 6 sub 1's count +62512 += 1 82356F30 is not one either: it
// counts his hops, one each time he stands on the ground (vy = -175 there lifts him off it in the same frame at every
// rate). The two sends' redirects of the net code (harmonyrecomp_netredirects.toml, net/ports_types11_16.cpp:
// HodNetSucc_BoxPoint keeps the point, HodNetSend_Succ adds the tail) are calls in the .inc like the game's own;
// nothing here changes them.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_f_succ.cpp): plain C functions instead of hooks,
// the test's fakes for every function the body calls.
#include "fs_f_succ.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
using rex::i32;
using rex::i64;
// (what the body calls: the test's fakes)
REX_EXTERN(__restfpr_28);
REX_EXTERN(__restgprlr_20);
REX_EXTERN(__savefpr_28);
REX_EXTERN(__savegprlr_20);
REX_EXTERN(sub_82240348);
REX_EXTERN(sub_82242960);
REX_EXTERN(sub_82242A88);
REX_EXTERN(sub_82250AD8);
REX_EXTERN(sub_8225CEC0);
REX_EXTERN(sub_822B9C70);
REX_EXTERN(sub_82340028);
REX_EXTERN(sub_82358960);
REX_EXTERN(sub_82358C48);
REX_EXTERN(sub_82359460);
REX_EXTERN(sub_82359BB8);
REX_EXTERN(sub_8243F648);
REX_EXTERN(sub_8243F6D0);
REX_EXTERN(sub_82441B00);
REX_EXTERN(sub_82441F48);
REX_EXTERN(sub_82454930);
REX_EXTERN(sub_825C08C8);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#endif

// The fork's targets of this function's redirected calls (harmonyrecomp_hodcollision.toml: the map as enemies see it;
// harmonyrecomp_netredirects.toml: the message of type 15). The redirects are applied when the body is generated, so
// the .inc calls the targets itself.
extern "C" REX_FUNC(HodCellRead_Enemy);
extern "C" REX_FUNC(HodNetSend_Succ);
extern "C" REX_FUNC(HodNetSucc_BoxPoint);
extern "C" REX_FUNC(HodWallProbeR_Enemy);

namespace hod::fs_f_succ {

using namespace ::hod::fs_f_parts;

namespace {
constexpr uint32_t kFadeRest = 62522;

// The fade loses 2 a frame: r11 (the game takes 2 off it) becomes the new fade plus 2.
void FadeStep(PPCContext& ctx, uint8_t* base, float frames) {
  if (frames == 1.0f) return;
  uint8_t* const rest = ::hod::GuestAt(base, ctx.r31.u32 + kFadeRest);
  const int parts = static_cast<int>(std::lround(frames * 2.0f * 256.0f)) + *rest;
  *rest = static_cast<uint8_t>(parts & 255);
  ctx.r11.s64 = ctx.r11.s32 + 2 - (parts >> 8);
}
}  // namespace

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_f_succ.inc"
}

}  // namespace hod::fs_f_succ

// The hook: dt is the think's f1 (it adds it to its timers).
CAI_PORT_FUNC(sub_82356AE0) {   // (the think: base clones' AI hooks it, framestep.h)
  hod::fs_f_succ::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
