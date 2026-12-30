// openhod: a player's body that breaks into six pieces (the player's component 7), with its per-frame steps scaled by the
// frame time (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): its sub_8246A698 as a
// whole-function copy-port (gen_fs_f_skills.py; fs_f_bodyparts.cpp says what each step was and became).
#pragma once

#include <cmath>
#include <cstdint>

#include "fs_f_shotsteps.h"
#include "fs_objgravity.h"

namespace hod::fs_f_bodyparts {

// The alpha +72 (an int, 255 at the start) loses 2 a frame. At 120 FPS that is 1 a call, but at 144 FPS 0.83, and the
// component has no timer to count with: what a call takes off short of a whole number is kept in 1/65536 in the two
// unused bytes behind the component's flag +52 (+54; the game neither sets nor reads them, and whatever is there at the
// start is less than one step). The game's own -2 is added by the instruction itself.
inline void AlphaStep(PPCContext& ctx, uint8_t* base, float frames) {
  if (frames == 1.0f) return;
  auto* rest = reinterpret_cast<volatile uint16_t*>(::hod::GuestAt(base, ctx.r27.u32 + 54));
  const int64_t sum = __builtin_bswap16(*rest) + std::llround(static_cast<double>(frames) * 2.0 * 65536.0);
  *rest = __builtin_bswap16(static_cast<uint16_t>(sum & 0xFFFF));
  ctx.r10.s64 = ctx.r10.s32 - (sum >> 16) + 2;
}

// sub_8246A698 with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls it
// (r3 = the component, f1 = dt in seconds). With frames == 1.0f it is the game's function bit for bit.
void Run(PPCContext& ctx, uint8_t* base, float frames);

}  // namespace hod::fs_f_bodyparts
