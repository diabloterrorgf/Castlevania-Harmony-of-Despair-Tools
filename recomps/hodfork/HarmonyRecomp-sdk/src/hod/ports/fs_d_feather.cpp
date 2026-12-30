// openhod: the Harpy's feather with its fades scaled by the frame time (fs_d_feather.h; framestep.h). The labels in the
// comments are the game's addresses (title update 2).
//
// The function is its generated body (fs_d_feather.inc, written by gen_fs_d_feather.py from the codegen) with one line
// added right before each instruction that takes a per-frame step. Fields: state +356, timer +380, fade-in +400 (sprite
// vt+0x50), fade-out +396 (alpha = 255 - it), ending +408, speed +392. What stepped once a call, both in state 2:
//   +400 += 0.1 up to 1 (824D7144)               -> Step(0.1, frames)
//   +396 += int(dt * 960) when ending (824D7244) -> 16 * frames: the cut to a whole number lost part of it off 60 FPS
// No exact test reads a stepped field (< 1, < 255, and the alpha stops at 0), so a rate switched mid-life is safe.
// Makers of the object (824D6D88): the Harpy (822D3090), 824D6C10 and 82535200 (a shot's own code, items/shots_game.cpp).
// Left as the game has them: the timers (+380 += dt; 0.1 s in state 1, ending after 1 s in state 2), the velocity +68/+72
// (set to direction * 300 px/s, not stepped here; the caller moves by it * dt. When the feather ends, 824D721C sets +262:
// the shared gravity 824822B8 then adds to vy, but the next call sets it anew), the point +52/+56 (10 px ahead, set), and
// what state 0 sets once.
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_d_feather.cpp): a plain C function instead of the
// hook, the test's fakes for every function the body calls.
#include "fs_d_feather.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
// (what the body calls: the test's fakes)
REX_EXTERN(__savegprlr_27);
REX_EXTERN(__restgprlr_27);
REX_EXTERN(sub_82250AD8);
REX_EXTERN(sub_82454930);
REX_EXTERN(sub_825C0368);
REX_EXTERN(sub_825C0408);
REX_EXTERN(sub_82755380);
REX_EXTERN(sub_82755460);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_d_feather {

void Run(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_d_feather.inc"
}

}  // namespace hod::fs_d_feather

// The hook: f1 is dt. The caller is sub_824823A0 (vt+0x1C): it moves the object by velocity * its f1, then puts the same
// f1 back (824824B8) for vt+0x68 (824824D4).
PORT_FUNC(sub_824D70C8) { hod::fs_d_feather::Run(ctx, base, hod::framestep::Frames(static_cast<float>(ctx.f1.f64))); }
