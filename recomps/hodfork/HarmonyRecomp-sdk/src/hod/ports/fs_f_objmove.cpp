// openhod: the thrown objects' own collision move with its per-frame fall scaled by the frame time (fs_f_objmove.h;
// framestep.h). The addresses are the game's (title update 2).
//
// 824823A0 (vt+0x1C of every thrown object) moves the object by velocity * dt and calls its update (vt+0x68); then, when
// +180 is set, it calls this function (824824F4, f1 = dt again; its only caller), which pushes the object out of walls,
// floors and ceilings, follows slopes and tells the object what it touched (vt+108). One thing in it stepped once a
// call: in the air, with +262 set too, +264 += dt (by dt already) and then y += 4.9 * (+264)^2 824856F8.
// -> 4.9 * frames (Step). It is linear in the frames, not a square: the sum over T seconds of calls dt apart is
//    4.9 * T^3 / (3 * dt), 98 * T^3 at 60 FPS, the same curve as the shared gravity's vy += 9.8 * +264 a frame
//    (fs_objgravity.cpp, which leaves objects with +180 out), so each call's share is its number of frames.
// No object of the game or its DLC sets both; a mod's own shot module can (wrapper 824920E0).
// Left as the game has them, none of them a step in time: the slope's height (|vx| * dt); the push out of a wall, a floor
// or a ceiling (whole pixels, one less than its depth, from where the object is: the next call starts from there); the
// position put on a whole pixel where a push of 16 px or more is asked; +268, +264 = 0 on the floor.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_f_objmove.cpp): a plain C function instead of the
// hook, the test's fakes for every function the body calls.
#include "fs_f_objmove.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
using rex::i32;
using rex::i64;
// (what the body calls: the test's fakes)
REX_EXTERN(__savefpr_27);
REX_EXTERN(__restfpr_27);
REX_EXTERN(__savegprlr_19);
REX_EXTERN(__restgprlr_19);
REX_EXTERN(sub_823C2468);
REX_EXTERN(sub_823C2720);
REX_EXTERN(sub_823C29C8);
REX_EXTERN(sub_823C2D80);
REX_EXTERN(sub_823C31D8);
REX_EXTERN(sub_82454930);
REX_EXTERN(sub_824D3CB8);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_f_objmove {

using ::hod::fs_f_shots::StepF;

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_f_objmove.inc"
}

}  // namespace hod::fs_f_objmove

// The hook: dt is the function's f1 (it adds it to the fall timer +264).
PORT_FUNC(sub_82484EB0) {
  hod::fs_f_objmove::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
