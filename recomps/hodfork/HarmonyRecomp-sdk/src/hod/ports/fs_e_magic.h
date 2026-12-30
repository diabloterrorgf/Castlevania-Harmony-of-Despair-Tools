// openhod: batch E, group `magic`: the ice needle p_mg06, the effect p_rbc08 and Hellfire's shot
// p_ub11 with their per-frame steps scaled by the frame time (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2;
// framestep.h): their updates (vt+0x68) as whole-function copy-ports (gen_fs_e.py with fs_e_magic_sites.py;
// fs_e_magic.cpp says what each step was and became).
#pragma once

#include <cstdint>
#include <cstring>

#include <rex/ppc/context.h>

#include "../guestaddr.h"
#include "fs_e_steps.h"

namespace hod::fs_e_magic {

using ::hod::fs_e::FactorF;
using ::hod::fs_e::StepF;

inline float GuestF(uint8_t* base, uint32_t addr) {
  const uint32_t u = __builtin_bswap32(*reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(base, addr)));
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}

// p_mg06's trail puff: the game makes one when int(t * 60) % (rand + 5) == 0, t = its timer +380, which this call steps
// by dt (f29) further down (824D07BC / 824D09B8). Off the original step, cr0.eq (the branch's "make it") is set when
// this call owns a frame number that is a multiple of the period just rolled (r3 = the roll, -2 to 1). At 120 FPS a call
// that owns no frame number makes none; at 30 FPS a call owns two, and a period is at least 3, so never two at once.
inline void TrailGate(PPCContext& ctx, uint8_t* base, float frames) {
  if (frames == 1.0f) return;
  const float t = GuestF(base, ctx.r31.u32 + 380);
  const float next = static_cast<float>(static_cast<double>(t) + ctx.f29.f64);
  ctx.cr0.eq = ::hod::framestep::FramesBetween(t, next, ctx.r3.s32 + 5) > 0 ? 1 : 0;
}

// p_ub11's afterimage: the game makes one when int(t * 100) % 2 == 0, t = its timer +380, stepped by dt (f30) at
// 824D90EC: at 60 FPS that is the frames k (= t * 60) with int(k * 100 / 60) even, three of every six. Off the original
// step, cr0.eq is set when this call owns such a frame. One afterimage a call at most: at 30 FPS, where a call can own
// two of them, both would be at the same place (20 a second there, as the game itself makes at 30 FPS; 30 at 60 and up).
inline void FeatherGate(PPCContext& ctx, uint8_t* base, float frames) {
  if (frames == 1.0f) return;
  const float t = GuestF(base, ctx.r31.u32 + 380);
  const float next = static_cast<float>(static_cast<double>(t) + ctx.f30.f64);
  bool make = false;
  if (t >= 0.0f && next >= 0.0f) {
    const int hi = static_cast<int>(next * 60.0f);
    for (int k = static_cast<int>(t * 60.0f); k < hi && !make; ++k) make = (k * 5 / 3) % 2 == 0;
  }
  ctx.cr0.eq = make ? 1 : 0;
}

// The functions with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls
// them (r3 = the object, f1 = dt in seconds). With frames == 1.0f each is the game's function bit for bit.
void RunMg06(PPCContext& ctx, uint8_t* base, float frames);   // sub_824D0388
void RunRbc08(PPCContext& ctx, uint8_t* base, float frames);  // sub_824E96A0
void RunUb11(PPCContext& ctx, uint8_t* base, float frames);   // sub_824D8880

}  // namespace hod::fs_e_magic
