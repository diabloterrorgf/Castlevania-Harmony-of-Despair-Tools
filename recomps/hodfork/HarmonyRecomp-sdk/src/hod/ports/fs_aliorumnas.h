// openhod: three whole-function ports with their per-frame steps scaled by the frame time (T-recomp-fork-gfx-pacing;
// OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h):
//   sub_82334420  Aliorumnas: the fade of its pose overlays (parts 4..7), called from its think sub_82332338.
//   sub_824D4418  a player skill object's think (vtable 0x821EC1C8, after "data/opd/skill/ram/p_ram02.opd"; vt+104):
//                 a flying shot with a smoke trail, a burst of six sparks and six falling debris pieces.
//   sub_824D5E30  that skill's smoke puff update (one of its 20 trail slots), called only from sub_824D4418.
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

namespace hod::fs_aliorumnas {

// `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)). With frames == 1.0f each does exactly what
// the game's function does.

// sub_82334420: ctx as the game calls it (r3 = the Aliorumnas object).
void RunFade(PPCContext& ctx, uint8_t* base, float frames);

// sub_824D4418: r3 = the skill object, f1 = dt (seconds).
void RunSkill(PPCContext& ctx, uint8_t* base, float frames);

// sub_824D5E30: r3 = the skill object, r4 = the smoke slot (0..20).
void RunSmoke(PPCContext& ctx, uint8_t* base, float frames);

}  // namespace hod::fs_aliorumnas
