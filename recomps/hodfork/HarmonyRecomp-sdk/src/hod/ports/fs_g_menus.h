// openhod: menus' and the camera's functions with their per-frame steps scaled by the frame time (T-recomp-fork-gfx-pacing;
// OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h), as whole-function copy-ports (gen_fs_g.py; fs_g_menus.cpp says what each
// step was and became).
#pragma once

#include <cstdint>

#include "fs_g_steps.h"

namespace hod::fs_g {

// Each is the game's function with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the
// game calls it. With frames == 1.0f it is the game's function bit for bit.
void RunTurn(PPCContext& ctx, uint8_t* base, float frames);  // sub_823D8E40
void RunList(PPCContext& ctx, uint8_t* base, float frames);  // sub_8240DFB8
void RunStageMenu(PPCContext& ctx, uint8_t* base, float frames);  // sub_8239A828
void RunIcons(PPCContext& ctx, uint8_t* base, float frames);  // sub_823983F8
void RunLook(PPCContext& ctx, uint8_t* base);  // sub_82597678

}  // namespace hod::fs_g
