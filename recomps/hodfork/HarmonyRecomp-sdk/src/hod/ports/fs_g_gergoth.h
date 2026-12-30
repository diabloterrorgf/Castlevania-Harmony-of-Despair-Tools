// openhod: Gergoth's functions with their per-frame steps scaled by the frame time (T-recomp-fork-gfx-pacing;
// OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h), as whole-function copy-ports (gen_fs_g.py; fs_g_gergoth.cpp says what each
// step was and became).
#pragma once

#include <cstdint>

#include "fs_g_steps.h"

namespace hod::fs_g {

// Each is the game's function with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the
// game calls it. With frames == 1.0f it is the game's function bit for bit.
void RunSlide(PPCContext& ctx, uint8_t* base, float frames);  // sub_82292760
void RunVacuum(PPCContext& ctx, uint8_t* base, float frames);  // sub_82293218
void RunDrops(PPCContext& ctx, uint8_t* base, float frames);  // sub_8229A268
void RunBits(PPCContext& ctx, uint8_t* base, float frames);  // sub_8229B640
void RunBrake(PPCContext& ctx, uint8_t* base, float frames);  // sub_82297470

}  // namespace hod::fs_g
