// openhod: weapon skill 41's pieces, their gravity scaled by the frame time (fs_f_skill41.h; framestep.h). The
// addresses are the game's (title update 2).
//
// sub_8255B7E8 is vt+0x14 of the two pieces of weapon skill 41 (vtables 0x821F12A0 and 0x821F1338), called for every
// object with f1 = dt (825BF068). It is the shared gravity 824822B8 (fs_objgravity.cpp) with a sound's volume or place
// kept up to date first (823C4E00, for the sound handle +172): the update vt+0x64; then, with +262 set and +180 clear,
// the fall timer +264 += dt and vy (+72) += 9.8 * +264 once a call 8255B934          -> Step(9.8 * +264, frames)
// Nothing else in it steps. The pieces' own update 8255AC80 (vt+0x68) was read too: its timers +368, +372 and +396 += dt
// and its fall vy += dt * k are by dt already.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_f_skill41.cpp): a plain C function instead of the
// hook, the test's fakes for every function the body calls.
#include "fs_f_skill41.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
// (what the body calls: the test's fakes)
REX_EXTERN(__savegprlr_29);
REX_EXTERN(__restgprlr_29);
REX_EXTERN(sub_82223348);
REX_EXTERN(sub_823C4E00);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_f_skill41 {

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_f_skill41.inc"
}

}  // namespace hod::fs_f_skill41

// The hook: dt is the function's f1.
PORT_FUNC(sub_8255B7E8) {
  hod::fs_f_skill41::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64)));
}
