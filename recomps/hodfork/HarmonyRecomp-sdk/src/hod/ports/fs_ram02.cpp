// openhod: the ram02 beam skill with its per-frame steps scaled by the frame time (fs_ram02.h; framestep.h). The labels
// in the comments are the game's addresses (title update 2).
//
// The object (class vtable 0x821EDBD0, constructor 82503558, made by the players' skill factory 8248B620 and by the Sea
// Demon's 8234D9F0) flies to a wall, stands there as 5 (4 to 7) growing beams that hit, fades and drops feathers.
// sub_82503B08 is its vt+0x68 with f1 = dt: 824823A0 (vt+0x1C) moves the object by velocity * f31 and calls it with
// f1 = f31, and it adds f1 to its own timer +5100 in seconds. What stepped once a call:
//   state 2 (flight):  one trail sprite (825055E8) a call, 82503EC4
//   state 4 (beams):   the sprite frame +5360 += +5364 (+-0.5, 16 to 31 and back) 82504140; each beam's size
//                      +5192[i] *= +5272[i] (1.2, 1.4 or 1.6) up to 1, 825041E8; the counter +5356 += 1 82504268, at
//                      37 the state ends; a spark per beam (825055E8) on every second count, 82504310; each beam's
//                      fade += a roll of 4 to 8 up to 178 (825051E8, 8250544C)
//   states 5 to 7:     four feathers a beam: the angle +28 += +32 825045F0; y += the speed +36 8250466C; the speed
//                      x1.05 82504680; the age +20 += 1 82504910 (from 31 on, or on the ground, they fade)
// -> Step, Factor, the sum of the ramp (RampV), and for the counter, the sparks and the trail the whole frames that end
//    in the call (WholeFrames, the rest of a frame kept in the object's unused float +5108).
// Left as the game has them: +5100 and the feathers' fade +24 (both by dt already), the state changes, the one-shot sets
// (states 0, 1 and 3, 5's first call), the wall tests.
//
// 825051E8 is called by 82503B08 only (8250445C), so its port is called from there and hooks nothing.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_ram02.cpp): plain C functions instead of hooks, the
// test's fakes for every function the bodies call.
#include "fs_ram02.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
// (what the bodies call: the test's fakes)
REX_EXTERN(__savegprlr_19);
REX_EXTERN(__restgprlr_19);
REX_EXTERN(__savegprlr_23);
REX_EXTERN(__restgprlr_23);
REX_EXTERN(__savefpr_19);
REX_EXTERN(__restfpr_19);
REX_EXTERN(__savefpr_23);
REX_EXTERN(__restfpr_23);
REX_EXTERN(sub_82250AD8);
REX_EXTERN(sub_823C2720);
REX_EXTERN(sub_823C2D80);
REX_EXTERN(sub_823C31D8);
REX_EXTERN(sub_82454930);
REX_EXTERN(sub_82504DA0);
REX_EXTERN(sub_82505018);
REX_EXTERN(sub_825C02C8);
REX_EXTERN(sub_825C0958);
REX_EXTERN(sub_82755380);
REX_EXTERN(sub_82755460);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_ram02 {

void RunUpdate(PPCContext& __restrict ctx, uint8_t* base, float frames) {
  int whole = 1;  // the 60 FPS frames that end in this call (state 4)
#include "fs_ram02_update.inc"
}

void RunBeams(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_ram02_beams.inc"
}

}  // namespace hod::fs_ram02

// The hook: dt is the function's f1 (it keeps it in f24 and adds it to +5100).
PORT_FUNC(sub_82503B08) {
  hod::fs_ram02::RunUpdate(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
