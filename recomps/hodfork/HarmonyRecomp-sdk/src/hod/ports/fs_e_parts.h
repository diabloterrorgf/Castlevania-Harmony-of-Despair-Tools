// openhod: batch E, group `parts`: the Ectoplasm's floating blobs, the pieces of the skill object p_es06 and the sluice
// water's floating props with their per-frame steps scaled by the frame time (T-recomp-fork-gfx-pacing;
// OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h), as whole-function copy-ports (gen_fs_e.py with fs_e_parts_sites.py;
// fs_e_parts.cpp says what each step was and became).
#pragma once

#include <cmath>
#include <cstdint>

#include <rex/ppc/context.h>

#include "../guestaddr.h"
#include "fs_e_steps.h"

namespace hod::fs_e_parts {

using ::hod::fs_e::StepF;

// A blob's x += vx (vx in f13; r30 = the Ectoplasm, its state +0xF3A4). While the Ectoplasm dies (state 4) the game
// rolls a new vx in [-5, 5] every call, so the blob walks at random: n steps of size s spread by s * sqrt(n), and only a
// step of sqrt(frames) keeps that spread per second. In every other state vx is a velocity: x frames.
inline void BlobStepX(PPCContext& ctx, uint8_t* base, float frames) {
  if (frames == 1.0f) return;
  const uint32_t state =
      __builtin_bswap32(*reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(base, ctx.r30.u32 + 0xF3A4u)));
  StepF(ctx.f13, state == 4 ? std::sqrt(frames) : frames);
}

// A blob's blink: the game counts its calls and hides the blob on the odd ones, one frame on, one off. Its clock counts
// 60 FPS frames (dt * 60; f13 before this call's step, f11 after), so off the original step the counter moves when the
// clock passes a frame number: consecutive calls tile them. At most one a call: at 30 FPS a call passes two, and
// counting both would leave the blob always shown or always hidden instead of blinking. kBlinkPhase keeps the steady
// rates' clocks (whole, half, third and quarter frames) off the edge, where rounding would decide.
inline constexpr float kBlinkPhase = 0.2f;
inline int BlinkSteps(const PPCContext& ctx, float frames) {
  if (frames == 1.0f) return 1;
  return std::floor(static_cast<float>(ctx.f11.f64) + kBlinkPhase) >
                 std::floor(static_cast<float>(ctx.f13.f64) + kBlinkPhase)
             ? 1
             : 0;
}

// The functions with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls
// them (f1 = dt in seconds). With frames == 1.0f each is the game's function bit for bit.
void RunBlobs(PPCContext& ctx, uint8_t* base, float frames);  // sub_822D18F8 (r3 = the Ectoplasm)
void RunEs06(PPCContext& ctx, uint8_t* base, float frames);   // sub_8249CC70 (r3 = the object, r4 = the piece's index)
void RunDrift(PPCContext& ctx, uint8_t* base, float frames);  // sub_823B6A50 (r3 = the prop)

}  // namespace hod::fs_e_parts
