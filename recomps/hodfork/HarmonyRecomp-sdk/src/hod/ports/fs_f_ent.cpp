// openhod: the Treant's think (`ent`), with the per-frame steps scaled by the frame
// time (fs_f_ent.h; framestep.h). The addresses are the game's (title update 2).
//
// The think sub_8230AA28 (vt+0x70, f1 = dt, kept in f24; docs/research/ai_copies/ent.md). Its state is at +78812, its
// timer (seconds) at +78880. What happened once a call:
//   state 8 (it falls to pieces), pieces of 64 bytes from +62424:
//     vy (+24) += random(0, 3) + 9.8 * the piece's timer (+28) 8230C9A0        -> StepF and RampAfter
//   state 7 (it dies): the sound 171 when int(t * 60) % 10 is 0 8230C168, and on each joint of its model a roll of
//     1 in 6 for an effect when int(t * 60) % 5 is 0 8230C2AC                  -> EveryNth: the frame numbers it owns
//   two puffs of dust (8230D0B8) a call while the timer is in a window: the steps in states 2 and 3 (0.9..1.0 and
//     2.1..2.2 s: 8230B0B8, 8230B244, 8230B728, 8230B8C0), state 4's blow (1.85..1.95 s: 8230BD44), state 7's fall
//     (1.65..1.75 s: 8230C354)      -> once for each frame number the call owns (none, one, or two at 30 FPS)
// Left as the game has them: the timers, the pieces' moves and fades (by dt), when each piece comes loose (timer * 60
// >= its number), the model's motions (823CEEA0 with dt: they move it and time its foot and blow sounds), velocities
// set and not stepped, rolls once a motion, a piece's landing (once).
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_f_ent.cpp): plain C functions instead of hooks,
// the test's fakes for every function the body calls.
#include "fs_f_ent.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
using rex::i32;
using rex::i64;
// (what the body calls: the test's fakes)
REX_EXTERN(__restfpr_23);
REX_EXTERN(__restgprlr_14);
REX_EXTERN(__savefpr_23);
REX_EXTERN(__savegprlr_14);
REX_EXTERN(sub_82242798);
REX_EXTERN(sub_8224EEB8);
REX_EXTERN(sub_8224F0F8);
REX_EXTERN(sub_82250AD8);
REX_EXTERN(sub_8230D0B8);
REX_EXTERN(sub_8230D220);
REX_EXTERN(sub_8230D420);
REX_EXTERN(sub_8230DED0);
REX_EXTERN(sub_8230E018);
REX_EXTERN(sub_8230E108);
REX_EXTERN(sub_823C4E00);
REX_EXTERN(sub_823CEEA0);
REX_EXTERN(sub_823CEF60);
REX_EXTERN(sub_823CF568);
REX_EXTERN(sub_82523E48);
REX_EXTERN(sub_825C08C8);
REX_EXTERN(sub_825C0958);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#endif

// The game's enemy code reads the map through these in the fork (harmonyrecomp_hodcollision.toml redirects this
// function's calls). The redirects are applied when the body is generated, so the .inc calls the targets itself.
extern "C" REX_FUNC(HodCellRead_Enemy);

namespace hod::fs_f_ent {

using namespace ::hod::fs_f_parts;

namespace {
// The game's test for an event at every `period`-th frame number is `number - (number / period) * period` == 0;
// `less` is what it takes off `number`. The event comes when the call owns such a number: the timer (the float at
// `at`) has not had its dt yet.
void EveryNth(PPCRegister& less, const PPCRegister& number, int period, uint8_t* base, uint32_t at, const PPCRegister& dt,
              float frames) {
  if (frames == 1.0f) return;
  const float t = ReadF(base, at), t_next = static_cast<float>(static_cast<double>(t) + dt.f64);
  less.s64 = number.s64 + (::hod::framestep::FramesBetween(t, t_next, period) > 0 ? 0 : 1);
}
}  // namespace

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
  int puffs = 1;  // the 60 FPS frame numbers this call owns (set by added lines)
  int again = 0;  // which block of puffs runs
#include "fs_f_ent.inc"
}

}  // namespace hod::fs_f_ent

// The hook: dt is the think's f1 (it adds it to its timers).
CAI_PORT_FUNC(sub_8230AA28) {   // (the think: base clones' AI hooks it, framestep.h)
  hod::fs_f_ent::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
