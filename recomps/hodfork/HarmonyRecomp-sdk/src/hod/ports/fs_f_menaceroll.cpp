// openhod: Menace's update with its per-call roll scaled by the frame time (fs_f_menaceroll.h; framestep.h). The
// addresses are the game's (title update 2).
//
// sub_8229EBA8 is Menace's vt+0x6C (f1 = dt). What it does once a call: places his body parts (822A1360, dt), picks his
// target (822AB0C0, +0xF414), and, while he fights (+0xF4F4; not in the states 12, 13 and 22 of +0xF3A4), rolls
// 1 in 1000 (8229ED70). A hit picks one of three mouths and one of his bombs (+0xF4EC of them) and throws it:
// 8229FDB0(Menace, bomb, mouth) plays the mouth's sound (11, 15 or 17) and, when that bomb is idle (its +0xF3A4 == 1),
// 822D7EB0 puts it at the mouth and starts it (state 2, damage from his own). So the roll is gameplay: an extra bomb
// (LastBomb, fs_menace.h) about every 17 s at 60 FPS, every 8 s at 120. Online only the host rolls (8243F6D0, 82441F48)
// and tells the others in packet 7 of the 44-byte kind (82441518), which their 822AAA68 plays, so the rate is the
// host's.                                                          -> a hit with chance frames / 1000 (RollRange, RollHit)
// Everything else is set anew each call from the parts' places and the target: nothing else steps.
//
// The game's sub_8229EBA8 is already hooked: bosscopy_game.cpp wraps it for Menace's copies. So in the game this port is
// openhod_fs_sub_8229EBA8, and that wrapper runs it as the game's own function.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_f_menaceroll.cpp) under the game's name, with the
// test's fakes for every function the body calls.
#include "fs_f_menaceroll.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
// (what the body calls: the test's fakes)
REX_EXTERN(__savegprlr_24);
REX_EXTERN(__restgprlr_24);
REX_EXTERN(sub_82242798);
REX_EXTERN(sub_8229FDB0);
REX_EXTERN(sub_822A1360);
REX_EXTERN(sub_822AA6E0);
REX_EXTERN(sub_822AAA68);
REX_EXTERN(sub_822AB0C0);
REX_EXTERN(sub_822ABC00);
REX_EXTERN(sub_823CECC0);
REX_EXTERN(sub_8243F6D0);
REX_EXTERN(sub_82440F20);
REX_EXTERN(sub_82441518);
REX_EXTERN(sub_82441B00);
REX_EXTERN(sub_82441F48);
REX_EXTERN(sub_82448730);
REX_EXTERN(sub_8245CCE8);
REX_EXTERN(sub_8245CD58);
REX_EXTERN(sub_824D3CB8);
REX_EXTERN(sub_825C08C8);
REX_EXTERN(sub_825FC4B0);
REX_EXTERN(sub_82755380);
REX_EXTERN(sub_82755460);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) extern "C" REX_FUNC(openhod_fs_##name)
#endif

namespace hod::fs_f_menaceroll {

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_f_menaceroll.inc"
}

}  // namespace hod::fs_f_menaceroll

// As the wrapper calls it: dt is the function's f1.
PORT_FUNC(sub_8229EBA8) {
  hod::fs_f_menaceroll::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
