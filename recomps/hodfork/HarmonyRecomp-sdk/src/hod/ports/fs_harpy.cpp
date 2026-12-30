// openhod: the Harpy's think with its per-frame steps scaled by the frame time (fs_harpy.h; framestep.h). The labels in
// the comments are the game's addresses (title update 2); the states are in docs/research/ai_copies/harpy.md.
//
// The function is its generated body (fs_harpy_think.inc, written by gen_fs_harpy.py from the codegen) with one line
// added at each per-call step. Everything else is the game's code as the codegen gives it, so its calls (the game's
// functions, the vtable calls) and its dt-scaled steps stay as they are. What stepped once a call:
//   sub_822D3590 (the think, vt+0x70, f1 = dt, kept in f31), state 4 (the throw) sub-state 3 (0x822D3E44, the
//   wind-up): the speed +0xF3D4 (0.1 from sub-state 0) *= 0.9 (0x821BD4A8) at 822D3EC0, and the angle +0xF3D0 (its
//   rotation, 82240178's f1) -= the speed before that x side (+-1, vt+116) at 822D3EC8, both once a call; the glide
//   ends when the new speed is <= 0.01 (0x821C8AF0: speed = 0, then the timer +0xF3C8 += dt to 0.5 s)
//   -> FactorF after the factor's load (822D3EB4): 0.9 ^ frames; StepF on the speed's register before the angle's
//      step: speed x frames. The glide then lasts as long in game time at any rate and turns the same way (the sum of
//      a damped speed: within the first call's share, the test's tolerance).
//   the same think, state 3 (the kick) sub-state 3 (0x822D42C8, 0.8 s on the timer +0xF3C8): vx is set (side x 30)
//   but the dive vy +132 is stepped: f13 = 9 - 15 x t (t the timer after this call's dt; 0x821BD820, 0x821C4528) at
//   822D4330, added to the old vy at 822D436C (vaddfp128) and stored back at 822D4384 (std 128(r31)), once a call
//   -> StepF on f13 after it (822D4330; f13 is only stored to the stack copies 144..156, dead after): the change x
//      frames. The dive then takes the same vy curve and depth in game time at any rate (about 97 px at 60 FPS, the
//      game's own step at 120 FPS twice that; within a call's share, the test's tolerance).
// Left as they are (they already step by dt, or are not steps): every timer +0xF3C8 / +0xF3CC += dt; state 4.4's spin
// +0xF3D0 += speed x side x dt x 60 (822D3DD8); the flight's sink vy += dt x 90 (822D4818, 822D4E68); state 6's fall
// dt x 300 (822D36CC) and fade 255 - t x 127.5 (822D3748); velocities set, not stepped (the flaps vy = -60 / vx = +-70
// while the animation frame is 19..21, the approaches' direction x 100 / 30 / 70, the kick's vx); the animation rate
// |v| x 0.01; the kick's sound once (flag +0xF3DC) past animation tick 25; the dying feathers when the timer +0xF3CC
// passes (rand(0, 5) + 1) x 0.1 s (one a call at most, timer in seconds); the 15-feather loop of state 6.0 (a count,
// not frames); the attack roll (state 2) and the sound 0x42 (states 1-5) on the sprite's cycle-end byte +74, the
// sprite's own (its animation steps by dt).
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_harpy.cpp): plain C functions instead of hooks,
// the test's fakes for every function the body calls.
#include "fs_harpy.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
// (what the body calls: the test's fakes)
REX_EXTERN(__savegprlr_19);
REX_EXTERN(__restgprlr_19);
REX_EXTERN(sub_822400E0);
REX_EXTERN(sub_82240178);
REX_EXTERN(sub_82242960);
REX_EXTERN(sub_82242A88);
REX_EXTERN(sub_8224EEB8);
REX_EXTERN(sub_822506F8);
REX_EXTERN(sub_82250AD8);
REX_EXTERN(sub_8225CEC0);
REX_EXTERN(sub_822D5628);
REX_EXTERN(sub_822D57D8);
REX_EXTERN(sub_822F1868);
REX_EXTERN(sub_822FD040);
REX_EXTERN(sub_82340028);
REX_EXTERN(sub_823C3150);
REX_EXTERN(sub_82454930);
REX_EXTERN(sub_825993B0);
REX_EXTERN(sub_825C08C8);
REX_EXTERN(sub_825C0958);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#endif

namespace hod::fs_harpy {

void RunThink(PPCContext& ctx, uint8_t* base, float frames) {
#include "fs_harpy_think.inc"
}

}  // namespace hod::fs_harpy

// The hook: dt is the think's f1 (it adds it to its timers and keeps it in f31).
CAI_PORT_FUNC(sub_822D3590) {   // (the think: base clones' AI hooks it, framestep.h)
  hod::fs_harpy::RunThink(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
