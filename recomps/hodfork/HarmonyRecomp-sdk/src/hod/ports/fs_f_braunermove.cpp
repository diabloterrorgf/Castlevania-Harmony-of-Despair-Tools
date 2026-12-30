// openhod: Brauner's flight in state 2, with its per-frame steps scaled by the frame time (fs_f_braunermove.h;
// framestep.h). The addresses are the game's (title update 2).
//
// Brauner's think 8226A990 calls it with f1 = dt (8226AC68: from the think's own f1, kept in f31). It keeps dt in f28. The
// step of the flight is +62376. What stepped once a call:
//   4 (to the middle): the flight turns to its goal by 0.1 of the way 8226C6F8     -> 1 - 0.9 ^ frames
//   8 (before a swoop): his speeds +62556 / +62560 x 0.97 for 1 s 8226D0DC          -> 0.97 ^ frames
//   9 (the swoop): +62556 += +62564 (20) up to +-300 / 200 8226D354; +62560 += +62568 (-5) from 200 to below -120,
//     where the swoop ends 8226D444                                                 -> Step
//   12 (the hover): +62556 += +62564 (10, to the middle) within +-200 8226D7FC; +62560 += +62568 (5) within +-100
//     8226D8F4                                                                      -> Step
//   13 (the brake after the hover): the velocity +128 / +132 x 0.85 for 0.5 s 8226DC80 -> 0.85 ^ frames
//   14 (the drop): the velocity +132 += 9.8 until he lands (y 594) or 3 s 8226DD88  -> Step
// Left as the game has them: the timers +62580 / +62584 and the fade +62592 (by dt); step 3's hover (+62556 += +62564 *
// 60 * dt 8226C0A0 and +62560 8226C1B4: by dt already); step 5's sink (y += 80 * t * dt); the wing's place in steps 1
// and 6 (from the timer); what a change of step does once (step 12's last velocity x 0.85 8226D774). The exits test
// `below` or `past` a value, and every speed is held within its limits after its step, so a switched frame rate is safe.
// The game moves him by velocity * dt after this (the base's update).
// Steps 12 to 14 call his spawner 82270FC8 with the timer after dt was added: its port (fs_brauner.cpp) counts from that.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_f_braunermove.cpp): a plain C function instead of the
// hook, the test's fakes for every function the body calls.
#include "fs_f_braunermove.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
using rex::i64;
// (what the body calls: the test's fakes)
REX_EXTERN(__savegprlr_14);
REX_EXTERN(__restgprlr_14);
REX_EXTERN(__savefpr_26);
REX_EXTERN(__restfpr_26);
REX_EXTERN(sub_82223348);
REX_EXTERN(sub_822400E0);
REX_EXTERN(sub_82242718);
REX_EXTERN(sub_82242A88);
REX_EXTERN(sub_82250698);
REX_EXTERN(sub_822506F8);
REX_EXTERN(sub_82250AD8);
REX_EXTERN(sub_8225CEC0);
REX_EXTERN(sub_82269360);
REX_EXTERN(sub_82270F30);
REX_EXTERN(sub_82270FC8);
REX_EXTERN(sub_822ABC00);
REX_EXTERN(sub_822FD040);
REX_EXTERN(sub_823C22C0);
REX_EXTERN(sub_8243F6D0);
REX_EXTERN(sub_82453960);
REX_EXTERN(sub_82454930);
REX_EXTERN(sub_8245CD58);
REX_EXTERN(sub_82534650);
REX_EXTERN(sub_825993B0);
REX_EXTERN(sub_825C0408);
REX_EXTERN(sub_825C08C8);
REX_EXTERN(sub_825C09A8);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_f_braunermove {

using ::hod::fs_f_bosses::BlendF;
using ::hod::fs_f_bosses::FactorV;
using ::hod::fs_f_bosses::StepV;

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_f_braunermove.inc"
}

}  // namespace hod::fs_f_braunermove

// The hook: dt is the function's f1.
PORT_FUNC(sub_8226B498) {
  hod::fs_f_braunermove::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
