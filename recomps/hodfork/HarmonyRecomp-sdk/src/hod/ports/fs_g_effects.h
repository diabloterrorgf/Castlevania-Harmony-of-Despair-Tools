// openhod: effects' functions with their per-frame steps scaled by the frame time (T-recomp-fork-gfx-pacing;
// OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h), as whole-function copy-ports (gen_fs_g.py; fs_g_effects.cpp says what each
// step was and became).
#pragma once

#include <cstdint>

#include "fs_g_steps.h"

namespace hod::fs_g {

// Each is the game's function with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the
// game calls it. With frames == 1.0f it is the game's function bit for bit.
void RunStretchA(PPCContext& ctx, uint8_t* base, float frames);  // sub_82271C80
void RunStretchB(PPCContext& ctx, uint8_t* base, float frames);  // sub_8228DCB8
void RunPuff(PPCContext& ctx, uint8_t* base, float frames);  // sub_822D6800
void RunPaint(PPCContext& ctx, uint8_t* base, float frames);  // sub_8249D950
void RunMotes(PPCContext& ctx, uint8_t* base, float frames);  // sub_823A6DF8
void RunSwing(PPCContext& ctx, uint8_t* base, float frames);  // sub_8238E498
void RunFeathers(PPCContext& ctx, uint8_t* base, float frames);  // sub_824D5630
void RunRayEnd(PPCContext& ctx, uint8_t* base, float frames);  // sub_824C2868
void RunAsh(PPCContext& ctx, uint8_t* base, float frames);  // sub_824C6F88
void RunFlicker(PPCContext& ctx, uint8_t* base, float frames);  // sub_824C9F08

}  // namespace hod::fs_g
