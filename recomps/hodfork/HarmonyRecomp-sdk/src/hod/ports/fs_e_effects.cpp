// openhod: batch E, group `effects`: the shared puff, the potion effect and the pulsing ring with their per-frame steps
// scaled by the frame time (fs_e_effects.h; framestep.h). The labels in the comments are the game's addresses (title
// update 2).
//
// Each function is its generated body (fs_e_effects_*.inc, written by gen_fs_e.py from the codegen with
// fs_e_effects_sites.py) with one line added at each per-frame step; the rest is the game's code as the codegen gives
// it. All three are updates (vt+0xC) of objects in the game's effect list. Its runner sub_82232DD0 calls vt+8 (sub_82228568:
// [+8] = f1, the frame time sub_825C01B8 gives), adds +8 to the age +12 and calls the update, so +8 is this call's dt; the
// functions take no f1. What stepped once a call:
//   sub_82497288 (the death / smoke puff, constructor 824970A0, 24 makers):
//                            velocity +168 *= +176 82497534, +172 *= +180 82497540 (the makers set 0.7, 0.95 or a
//                            roll in 0.8..0.95; 1 when they set none)
//                            the five parts' drift factors +144..+160 *= 0.8 (0x821C497C) 8249758C
//   sub_82238780 (the potion effect, potion_effect00 / 01, made by 82509CB8; 1 s long):
//                            the first picture's turn step +128 += 0.0004 (0x821DFD24) 822388C0
//                            its angle +120 -= +128 822388E0; the second's +124 -= +132 (0.02) 82238904
//                            the sizes +136 / +140 -= 0.005 (0x821DFAF0) 822388CC / 822388F8, stopped at 0 by the game
//   sub_825487B0 (the ring of nodes that pulse outward, constructor 82548090; made by 82547A70, 82547988 (skill p_uy00)
//   and 8253D288):
//                            a node's frame counter (node +8, a float) += 1 82548974, compared == with the pulse
//                            length +68 (0.2 s in 59.94 FPS frames: 11), and the index of its pulse table
//                            one node a call: the timer +88 += dt reaches the interval +64 (0.2 s / 15 or 0.2 s / 32,
//                            both under a frame) and is set to 0, 82548854
// -> additive steps Step(c, frames), factors Factor(c, frames). The potion's angle takes the step and its growth both
//    scaled, so it ends within 0.1% of 60 FPS. The puff moves by velocity * dt before the velocity shrinks, so its way
//    is a sum over the calls: with the strongest factors (0.8 for the parts, 0.7 for one maker) 5% / 8% short of 60 FPS's
//    at 120 FPS and 11% / 18% over at 30 FPS (the original: 50% short, twice as far). The ring's nodes come at 60 FPS's rate, and a counter past the length counts as equal to it
//    (NodeInterval, MoreNodes, PulseEnd, NextPulse in fs_e_effects.h).
// Left as the game has them:
//   puff: the fade +60 += rand(8, 16) * dt * 60, the position (+16/+20, vt+0x18) and the parts' +64.. += velocity * dt * 60,
//         the end (age +12 > +188 + 3, or faded out); the sway across its direction, 0.3 * sin(a random part of the age)
//         rolled anew each call and multiplied by dt: noise with the same mean, a little smoother at 120 FPS;
//   potion: the timer +100 += dt with the two alphas taken from it, the move sub_822285A8 (+= velocity * dt), the
//         loading steps of sub_822385B8 (+68, +72: one a call until both pictures are loaded, nothing on screen);
//   ring: its state +116 and sub_82548460 / sub_82548688 (one-shots), the count of done nodes +100 (made new each call).
//
// HOD_PORT_TEST builds the file for its test (src/hod/tests/test_fs_e_effects.cpp): plain C functions instead of hooks,
// the test's fakes for every function the bodies call.
#include "fs_e_effects.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
using rex::ppc::simd::kVectorMaskL;
using rex::f32;
using rex::f64;
// (what the bodies call: the test's fakes)
REX_EXTERN(__restfpr_27);
REX_EXTERN(__restgprlr_23);
REX_EXTERN(__restgprlr_27);
REX_EXTERN(__savefpr_27);
REX_EXTERN(__savegprlr_23);
REX_EXTERN(__savegprlr_27);
REX_EXTERN(sub_822269F0);
REX_EXTERN(sub_82226B70);
REX_EXTERN(sub_82227048);
REX_EXTERN(sub_82227110);
REX_EXTERN(sub_822285A8);
REX_EXTERN(sub_822385B8);
REX_EXTERN(sub_82371AF8);
REX_EXTERN(sub_82454930);
REX_EXTERN(sub_82548460);
REX_EXTERN(sub_82548688);
REX_EXTERN(sub_825C0958);
REX_EXTERN(sub_82755460);
#else
#include "harmonyrecomp_funcs.h"
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::fs_e_effects {

void RunPuff(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_e_effects_puff.inc"
}

void RunPotion(PPCContext& __restrict ctx, uint8_t* base, float frames) {
#include "fs_e_effects_potion.inc"
}

void RunRing(PPCContext& __restrict ctx, uint8_t* base, float frames) {
  float over = 0.0f;  // the frames a node's pulse is over by (PulseEnd, NextPulse)
#include "fs_e_effects_ring.inc"
}

}  // namespace hod::fs_e_effects

// The hooks: dt is the object's +8, set by the effect list's runner right before the call.
PORT_FUNC(sub_82497288) {
  hod::fs_e_effects::RunPuff(ctx, base, hod::framestep::Frames(hod::fs_e_effects::GuestF(base, ctx.r3.u32 + 8)));
}
PORT_FUNC(sub_82238780) {
  hod::fs_e_effects::RunPotion(ctx, base, hod::framestep::Frames(hod::fs_e_effects::GuestF(base, ctx.r3.u32 + 8)));
}
PORT_FUNC(sub_825487B0) {
  hod::fs_e_effects::RunRing(ctx, base, hod::framestep::Frames(hod::fs_e_effects::GuestF(base, ctx.r3.u32 + 8)));
}
