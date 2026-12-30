// openhod: skills' and shots' functions with their per-frame steps scaled by the frame time (T-recomp-fork-gfx-pacing;
// OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h), as whole-function copy-ports (gen_fs_g.py; fs_g_skills.cpp says what each
// step was and became).
#pragma once

#include <cstdint>

#include "fs_g_steps.h"

namespace hod::fs_g {

// Each is the game's function with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the
// game calls it. With frames == 1.0f it is the game's function bit for bit.
void RunSpores(PPCContext& ctx, uint8_t* base, float frames);  // sub_824DB270
void RunUnion(PPCContext& ctx, uint8_t* base, float frames);  // sub_82524380
void RunThunder(PPCContext& ctx, uint8_t* base, float frames);  // sub_8254CE38
void RunFlames(PPCContext& ctx, uint8_t* base, float frames);  // sub_825170B8
void RunSplash(PPCContext& ctx, uint8_t* base, float frames);  // sub_82540A90
void RunHum(PPCContext& ctx, uint8_t* base, float frames);  // sub_82526760
void RunHellfire(PPCContext& ctx, uint8_t* base, float frames);  // sub_824DD928
void RunSpin(PPCContext& ctx, uint8_t* base, float frames);  // sub_8258D628

}  // namespace hod::fs_g
