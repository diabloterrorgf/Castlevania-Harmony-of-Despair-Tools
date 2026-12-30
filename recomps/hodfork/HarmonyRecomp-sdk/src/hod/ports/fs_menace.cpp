// openhod: Menace's bombs and body parts with their per-frame steps scaled by the frame time (fs_menace.h;
// framestep.h). The labels in the comments are the game's addresses (title update 2).
//
// Each function is its generated body (fs_menace_*.inc, written by gen_fs_menace.py from the codegen) with one line
// added at each per-call step: after each load of a damping factor into a vector register Damp(v, frames), the factor
// c becoming c ^ frames (framestep::Factor); in the bomb also after the load of an additive step StepF(f, frames)
// (framestep::Step), and before a frame-number sound test SoundGate. Everything else is the game's code as the codegen
// gives it, so its calls (the game's functions, the vtable calls) and its dt-scaled steps stay as they are. What
// stepped once a call:
//   sub_822D7050 (LastBomb, Menace's bombs; vt+0x70, f1 = dt, kept in f31; its timers +0xF3E0 etc. step by dt,
//   dt * 60 and dt * 120): the velocity +128/+132 *= c in five states of +0xF3A4:
//     2: x0.95 (vector 0x821F8AC0) 822D72A8 / 822D72C4      3: x0.95 822D7384 / 822D7388
//     5: x f30 = 0.95 (0x821CA2B4), 0.9 (0x821BD4A8) when sub_82223348's +4036 is set, 822D773C / 822D7748
//     6: x f30 (the same pick) 822D79A8 / 822D79AC          9: x0.96 (vector 0x821F9A00) 822D7C00 / 822D7C1C
//   -> Factor(c, frames); and three more steps:
//     2: +0xF3CC += timer +0xF3E0 * 0.06 (0x821E01F0, f13) at 822D7260 until it reaches 1 -> Step(0.06, frames)
//     8: the turn of +0xF3D0 toward the target by at most 0.06 rad (0x821C4CC8, f3 of 8224EE38 at 822D7B08)
//        -> Step(0.06, frames) (state 4's call at 822D767C caps at 512 rad, no cap a call: left)
//     12: sound 171 when int(+0xF3E0 * 0.5) % 7 == 0 (822D7D60; the timer += dt * 120, half frames) -> played when the
//        call crosses a 60 FPS frame number k % 7 == 0 (SoundGate: framestep::MultiplesIn), once per 7 frames of time
//   sub_822A53D8 (a body part's state handler; f1 = dt, its move is velocity * dt through sub_823CEF60) and its twin
//   sub_822A5AF8: the part's velocity (obj + 0x10000 - 3076):
//     state 2: x0.985 (vector 0x821F9630) 822A5474 / 822A5B94
//     state 1: its x x0.9 (vector 0x821F9210) once past x 2650 (0x821DC7D0, a room word bosscopy.cpp moves for his
//       copies: read here as the game reads it) 822A57A4 / 822A5E30; that state's acceleration is dt-scaled already
// -> Factor(c, frames) for each: the velocity loses as much per second of game time at any rate.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_menace.cpp): plain C functions instead of hooks,
// the test's fakes for every function the bodies call.
#include "fs_menace.h"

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
REX_EXTERN(sub_82223348);
REX_EXTERN(sub_822400E0);
REX_EXTERN(sub_8224EE38);
REX_EXTERN(sub_82250AD8);
REX_EXTERN(sub_8225CEC0);
REX_EXTERN(sub_822A7700);
REX_EXTERN(sub_822AAFC8);
REX_EXTERN(sub_822D8080);
REX_EXTERN(sub_822D8398);
REX_EXTERN(sub_823C37D0);
REX_EXTERN(sub_823CEF60);
REX_EXTERN(sub_82444F20);
REX_EXTERN(sub_824D3CB8);
REX_EXTERN(sub_824F19D0);
REX_EXTERN(sub_82598C40);
REX_EXTERN(sub_825C08C8);
REX_EXTERN(sub_825C0958);
REX_EXTERN(sub_82755380);
REX_EXTERN(sub_82755460);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_menace {

void RunBomb(PPCContext& ctx, uint8_t* base, float frames) {
#include "fs_menace_bomb.inc"
}

void RunPart(PPCContext& ctx, uint8_t* base, float frames) {
#include "fs_menace_part.inc"
}

void RunPart2(PPCContext& ctx, uint8_t* base, float frames) {
#include "fs_menace_part2.inc"
}

}  // namespace hod::fs_menace

// The hooks: dt is each function's f1 (the bomb adds it to its timers and keeps it in f31; the parts move by velocity
// * f1 and accelerate by f1 * k).
PORT_FUNC(sub_822D7050) {
  hod::fs_menace::RunBomb(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_822A53D8) {
  hod::fs_menace::RunPart(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
PORT_FUNC(sub_822A5AF8) {
  hod::fs_menace::RunPart2(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
