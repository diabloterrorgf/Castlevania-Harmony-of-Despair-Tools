// openhod: Glasya Labolas' think (`grasha`), with the per-frame steps scaled by the frame
// time (fs_f_grasha.h; framestep.h). The addresses are the game's (title update 2).
//
// The think sub_82320D70 (vt+0x70, f1 = dt, kept in f26; docs/research/ai_copies/grasha.md).
// What stepped once a call:
//   dead (+62445 set, state 9), 67 parts i:
//     each part still on the body comes off when int(random(0, 4)) is 0 823222A0 -> ReleaseRoll: 1 - 0.75 ^ frames
//     angle +64068 + 4i -= its spin +64336 + 4i 8232257C                       -> StepF
//     vy (+62996 + 8i) += random(0, 3) + 9.8 * its timer +64604 + 4i 823225A0  -> StepF and RampAfter
//   the slides after the lunge (state 4 sub 3) and the back-step (state 5 sub 3):
//     vx -= (5: +=) side * 4 * the timer +62428 before its step 82321690 / 823219E4 -> SlowStep / RampBefore
//     the frame count +62436 += 1 823216B0 / 82321C30                          -> the frame numbers the timer crosses
//     four puffs of dust when that count % 6 is a roll of 2 or 3 8232159C / 82321B6C -> DustHit: one roll a call, for
//       the frame numbers the call owns
// Left as the game has them: the timers and the fade (by dt), the parts' moves (velocity * dt), the counts of
// finished animation loops (+62436 in the sub 1s), rolls once a decision, sounds and effects once (flags), a part's
// landing.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_f_grasha.cpp): plain C functions instead of
// hooks, the test's fakes for every function the body calls.
#include "fs_f_grasha.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
using rex::i32;
using rex::i64;
// (what the body calls: the test's fakes)
REX_EXTERN(__restfpr_26);
REX_EXTERN(__restgprlr_14);
REX_EXTERN(__savefpr_26);
REX_EXTERN(__savegprlr_14);
REX_EXTERN(sub_822400E0);
REX_EXTERN(sub_82240348);
REX_EXTERN(sub_82242A88);
REX_EXTERN(sub_82250AD8);
REX_EXTERN(sub_8225CEC0);
REX_EXTERN(sub_82322610);
REX_EXTERN(sub_823229A8);
REX_EXTERN(sub_82322D28);
REX_EXTERN(sub_82322E38);
REX_EXTERN(sub_825C08C8);
REX_EXTERN(sub_825C0958);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#endif

// The game's enemy code reads the map through these in the fork (harmonyrecomp_hodcollision.toml redirects this
// function's calls). The redirects are applied when the body is generated, so the .inc calls the targets itself.
extern "C" REX_FUNC(HodCellRead_Enemy);

namespace hod::fs_f_grasha {

using namespace ::hod::fs_f_parts;

namespace {
// Whether the frame count % 6 is the roll in one of the `dust` frames from the count (the word at r26) on: r11
// (compared with the roll) is the roll, or -1.
void DustHit(PPCContext& ctx, uint8_t* base, int roll, int dust, float frames) {
  if (frames == 1.0f) return;
  const auto n = static_cast<int32_t>(
      __builtin_bswap32(*reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(base, ctx.r26.u32))));
  ctx.r11.s64 = -1;
  for (int i = 0; i < dust; ++i)
    if ((n + i) % 6 == roll) ctx.r11.s64 = roll;
}
// f12 = the timer before its step * the side (the float at r20) -> what the timer adds in this call * the side.
void SlowStep(PPCContext& ctx, uint8_t* base, float t_old, float frames) {
  if (frames == 1.0f) return;
  PPCRegister t{};
  t.f64 = static_cast<double>(t_old);
  RampBefore(t, frames, kSecond);
  ctx.f12.f64 = static_cast<double>(static_cast<float>(t.f64 * static_cast<double>(ReadF(base, ctx.r20.u32))));
}
// A part comes off once, when the random float (0 to 4) is below 1, one try a frame: it stays on with 3/4 a frame, so
// with 0.75 ^ frames a call.
void ReleaseRoll(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = f.f64 < 4.0 * (1.0 - std::pow(0.75, static_cast<double>(frames))) ? 0.0 : 1.0;
}
}  // namespace

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
  float t_old = 0.0f;  // the slide's timer before this call's dt (set by an added line)
  int dust = 1;        // the 60 FPS frame numbers this call owns (set by added lines)
#include "fs_f_grasha.inc"
}

}  // namespace hod::fs_f_grasha

// The hook: dt is the think's f1 (it adds it to its timers).
CAI_PORT_FUNC(sub_82320D70) {   // (the think: base clones' AI hooks it, framestep.h)
  hod::fs_f_grasha::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
