// openhod: batch E, group `effects`: the shared death / smoke puff, the potion effect and the pulsing ring with their
// per-frame steps scaled by the frame time (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): their
// updates (vt+0xC) as whole-function copy-ports (gen_fs_e.py with fs_e_effects_sites.py; fs_e_effects.cpp says what each
// step was and became).
#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>

#include <rex/ppc/context.h>

#include "../guestaddr.h"
#include "fs_e_steps.h"

namespace hod::fs_e_effects {

using ::hod::fs_e::FactorF;
using ::hod::fs_e::StepF;

inline float GuestF(uint8_t* base, uint32_t addr) {
  const uint32_t u = __builtin_bswap32(*reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(base, addr)));
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}
inline void GuestSetF(uint8_t* base, uint32_t addr, float f) {
  uint32_t u;
  std::memcpy(&u, &f, 4);
  *reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(base, addr)) = __builtin_bswap32(u);
}

// The ring makes a node when its timer +88 (+= dt) reaches the interval +64, and then sets the timer to 0. So at 60 FPS
// the interval is a whole number of frames, at least one: 0.2 s / 15 and 0.2 s / 32 are both one node a frame. Off the
// original step the compare gets that rounded-up interval, in seconds.
inline void NodeInterval(PPCRegister& interval, float frames) {
  if (frames == 1.0f) return;
  const float calls = std::ceil(static_cast<float>(interval.f64) * 59.94f);
  interval.f64 = static_cast<double>(std::max(calls, 1.0f) / 60.0f);
}

// The nodes a call makes: r11 = the new count +84 (one more), f0 = the timer, f13 = the interval, r10 = the most (+76).
// The timer keeps what is over the interval (the game has just stored 0), and a call worth two intervals makes two. A new
// node's counter starts at the frames since it was due, so nodes made in one call are as far apart in their pulse as
// 60 FPS makes them; it stays inside the pulse table (+68 entries).
inline void MoreNodes(PPCContext& ctx, uint8_t* base, float frames) {
  if (frames == 1.0f) return;
  const uint32_t obj = ctx.r31.u32;
  const float interval = static_cast<float>(ctx.f13.f64);
  const float last = static_cast<float>(
      static_cast<int32_t>(__builtin_bswap32(*reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(base, obj + 68)))) - 1);
  const bool backward = *::hod::GuestAt(base, obj + 93) != 0;  // the nodes run from the end of the list
  const uint32_t list = __builtin_bswap32(
      *reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(base, obj + (backward ? 128 : 124))));
  float over = static_cast<float>(ctx.f0.f64) - interval;
  int32_t n = ctx.r11.s32;
  for (;; ++n, over -= interval) {
    const uint32_t node = backward ? list - 16u * static_cast<uint32_t>(n) : list + 16u * static_cast<uint32_t>(n - 1);
    GuestSetF(base, node + 8, std::max(0.0f, std::min(over * 60.0f, last)));
    if (n >= ctx.r10.s32 || over < interval) break;
  }
  GuestSetF(base, obj + 88, n < ctx.r10.s32 ? over : 0.0f);
  ctx.r11.s64 = n;
}

// A node's pulse ends when its frame counter (f13) == the pulse length (f0), which a scaled counter can step over: a
// counter at or past it compares equal. Returns the frames it is over by. Also with the original step: the player can
// switch to 60 FPS while a ring lives, and its counters are then between frame numbers and would pass the length for
// good (and the index the end of the pulse table: the game's error exit). The game's own counters are whole and never
// pass it, so for them this changes nothing.
inline float PulseEnd(PPCRegister& counter, const PPCRegister& length) {
  if (!(length.f64 > 0.0) || !(counter.f64 >= length.f64)) return 0.0f;
  const float over = std::fmod(static_cast<float>(counter.f64), static_cast<float>(length.f64));
  counter.f64 = length.f64;
  return over;
}
// The game has just set the counter to 0: a ring that loops (+94) goes on from what was over.
inline void NextPulse(PPCContext& ctx, uint8_t* base, float over) {
  if (over > 0.0f && *::hod::GuestAt(base, ctx.r31.u32 + 94) != 0) GuestSetF(base, ctx.r30.u32 + 8, over);
}

// The functions with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls
// them (r3 = the object). With frames == 1.0f each is the game's function bit for bit.
void RunPuff(PPCContext& ctx, uint8_t* base, float frames);    // sub_82497288
void RunPotion(PPCContext& ctx, uint8_t* base, float frames);  // sub_82238780
void RunRing(PPCContext& ctx, uint8_t* base, float frames);    // sub_825487B0

}  // namespace hod::fs_e_effects
