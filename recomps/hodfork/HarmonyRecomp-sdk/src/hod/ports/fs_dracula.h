// openhod: two of Dracula's shots as whole-function ports with their per-frame steps scaled by the frame time
// (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h):
// - the orb (`sub_824BEE18`, vt+0x68 of class 0x1E8 "es05", vtable 0x821EB540, made by 824BEAF0 for his +0xF479
//   request; docs/research/ai_copies/x1dr00.md "Shot maker");
// - a flame (`sub_824C3610`, vt+0x68 of class 0x1B4, vtable 0x821EB7E8, made n at a time by 824C2FA8 for his
//   +0xF478 request).
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

namespace hod::fs_dracula {

// The orb's update with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)). With frames == 1.0f it
// does exactly what the game's sub_824BEE18 does. ctx as the game calls it: r3 = the orb, f1 = dt (seconds).
void RunOrb(PPCContext& ctx, uint8_t* base, float frames);

// A flame's update, the same way (sub_824C3610).
void RunFlame(PPCContext& ctx, uint8_t* base, float frames);

// The flame's trail test (0x824C3A18): a trail puff when trunc(timer * k100) is even (k100 = 100.0 at 0x821C4464),
// fctiwz as the game does it.
bool FlameTrailFrame(float timer, float k100);

}  // namespace hod::fs_dracula
