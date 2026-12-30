// openhod: the breath emitter with its per-call events and its puffs counted in 60 FPS frames
// (B-fork-breath-steps-per-call; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): `sub_8249A9F8` (vt+0x68) and
// `sub_8249A690` (vt+0x14, makes the puffs) of the class with vtable 0x821EA3A0 (made by 8249A4C8), as whole-function
// copy-ports (gen_fs_d_breathemit.py; fs_d_breathemit.cpp says what each was and became).
#pragma once

#include <cmath>
#include <cstdint>
#include <cstring>

#include <rex/ppc/context.h>

#include "../guestaddr.h"
#include "framestep.h"

namespace hod::fs_d_breathemit {

inline uint32_t Load(uint8_t* base, uint32_t a) {
  return __builtin_bswap32(*reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(base, a)));
}
inline float LoadF(uint8_t* base, uint32_t a) {
  const uint32_t u = Load(base, a);
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}

// 8249A9F8: the game starts the sound 108 (kind 0) or the effect 8249AB60 (kind 1) in every call whose int(+388) is a
// multiple of 100. +388 is the emitter's age in 60 FPS frames: 0 when it is made, tested first, then += dt * 60 at
// 0x8249AB38. At 60 FPS one call reads each number; at 120 FPS two do. Off the original step, cr0.eq (the branches'
// "start it") is "this call owns a multiple of 100": the numbers from int(+388) up to, not including, the int(+388) the
// next call reads (the game's own fmuls and fadds), so each number belongs to exactly one call, 0 included, and a call
// with dt = 0 owns none. The owner is the last call that reads the number, so a start comes less than a frame later.
// A change of the rate in between keeps this, but for one case: the last call at the original step read a multiple of 100
// and added a little less than a frame, so the next call reads it too and starts it again (that exact frame only).
inline void EventGate(PPCContext& ctx, uint8_t* base, float frames) {
  if (frames == 1.0f) return;
  const float t = LoadF(base, ctx.r31.u32 + 388);
  const float add = static_cast<float>(ctx.f31.f64 * 60.0);
  const float next = static_cast<float>(static_cast<double>(add) + static_cast<double>(t));
  ctx.cr0.eq = ::hod::framestep::MultiplesIn(static_cast<int>(t), static_cast<int>(next), 100) > 0 ? 1 : 0;
}

// 8249A690: a puff when int(+392) >= +408 (2; the Spittle Bone 4), +392 the frames since the last one (+= dt * 60 in
// 8249A9F8), then +392 = 0. At 60 FPS that is every second call. At rates whose calls do not add up to a whole number of
// frames the reset throws the rest away at each puff (144 FPS: a puff every 5 calls = 2.08 frames; 120 FPS with a dt a
// hair short: every 5 calls = 2.5 frames). Off the original step f0, the value stored, is that rest, less than one
// puff's worth, so the puffs a second are the game's.
inline void KeepRest(PPCContext& ctx, uint8_t* base, float frames) {
  if (frames == 1.0f) return;
  const float per = static_cast<float>(static_cast<int32_t>(Load(base, ctx.r31.u32 + 408)));
  float rest = per > 0.0f ? LoadF(base, ctx.r31.u32 + 392) - per : 0.0f;
  if (rest >= per && per > 0.0f) rest = std::fmod(rest, per);
  ctx.f0.f64 = static_cast<double>(rest);
}

// The functions with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls
// them (r3 = the emitter, f1 = dt in seconds). With frames == 1.0f each is the game's function bit for bit.
void Run(PPCContext& ctx, uint8_t* base, float frames);       // sub_8249A9F8
void RunPuffs(PPCContext& ctx, uint8_t* base, float frames);  // sub_8249A690

}  // namespace hod::fs_d_breathemit
