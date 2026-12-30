// openhod: the ram02 beam skill with its per-frame steps scaled by the frame time (T-recomp-fork-gfx-pacing;
// OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): the update (vt+0x68, sub_82503B08) of the object 82503558 makes and the
// beam fade it calls (sub_825051E8), as whole-function copy-ports (gen_fs_ram02.py; fs_ram02.cpp says what each step
// was and became).
#pragma once

#include <cmath>
#include <cstdint>
#include <cstring>

#include <rex/ppc/context.h>
#include <rex/ppc/recompiled_code.h>

#include "../guestaddr.h"
#include "framestep.h"

REX_EXTERN(sub_825055E8);  // the trail sprite / the spark: a small object of its own

namespace hod::fs_ram02 {

inline float LoadF(uint8_t* base, uint32_t addr) {
  const uint32_t u = __builtin_bswap32(*reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(base, addr)));
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}
inline void StoreF(uint8_t* base, uint32_t addr, float f) {
  uint32_t u;
  std::memcpy(&u, &f, 4);
  *reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(base, addr)) = __builtin_bswap32(u);
}

// The ports' added lines, each right before the instruction that takes the step; with frames == 1.0f each leaves
// everything as it is.
// An additive step c in an FPR (a float) -> Step(c, frames).
inline void StepF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(::hod::framestep::Step(static_cast<float>(f.f64), frames));
}
// A per-frame factor c in an FPR -> Factor(c, frames) = c ^ frames.
inline void FactorF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(::hod::framestep::Factor(static_cast<float>(f.f64), frames));
}
// `x *= c` where c has to stay in its register: x is set to x * c ^ (frames - 1), and the game's multiply does the rest.
inline void PreFactor(PPCRegister& x, const PPCRegister& c, float frames) {
  if (frames != 1.0f) x.f64 *= std::pow(c.f64, static_cast<double>(frames) - 1.0);
}
// `x += 1` where the 1 has to stay in its register: x is set to x + (frames - 1), and the game's add does the rest.
inline void PreStep(PPCRegister& x, float frames) {
  if (frames != 1.0f) x.f64 += static_cast<double>(frames) - 1.0;
}
// `y += v; v *= c` once a frame moves y by v (1 + c + c^2 ...): a call worth `frames` frames moves it by
// v (c^frames - 1) / (c - 1), so calls of any length add up to the game's own sum.
inline void RampV(PPCVRegister& v, const PPCRegister& c, float frames) {
  if (frames == 1.0f) return;
  const float k = static_cast<float>((std::pow(c.f64, static_cast<double>(frames)) - 1.0) / (c.f64 - 1.0));
  for (int i = 0; i < 4; ++i) v.f32[i] *= k;
}

// The whole 60 FPS frames that end in this call. The object has an integer frame counter (+5356) and no timer in
// states 2 and 4, so the part of a frame left over is kept in the object's float +5108: the constructor sets it to 0
// (0x82503694) and no code of the class reads it (0x825044C0 takes its address to reach +5112 first). 1e-4 of a frame
// absorbs the float sum of frame times that make exactly one frame. What a switch to 60 or the state before leaves there
// is under a frame, so it moves the next count by less than one. With frames == 1.0f the answer is 1
// and +5108 is left alone.
constexpr uint32_t kCarry = 5108;
inline int WholeFrames(PPCContext& ctx, uint8_t* base, float frames) {
  if (frames == 1.0f) return 1;
  float c = LoadF(base, ctx.r31.u32 + kCarry);
  if (!(c > -0.01f && c < 1.0f)) c = 0.0f;
  c += frames;
  const int n = static_cast<int>(c + 1e-4f);
  StoreF(base, ctx.r31.u32 + kCarry, c - static_cast<float>(n));
  return n;
}
// State 4's counter +5356 (in r11, before the game's += 1).
inline void CountStep(PPCRegister& r11, int whole) { r11.s64 += whole - 1; }
// State 4's sparks (0x82504310): on every second count (cr0.eq = +5356 is even; it is 0 on the state's last call). Only
// on a call in which a frame ends, and when two end one of them is even.
inline void EvenGate(PPCContext& ctx, uint8_t*, float frames, int whole) {
  if (frames != 1.0f) ctx.cr0.eq = whole >= 2 || (whole == 1 && ctx.cr0.eq) ? 1 : 0;
}
// State 4's sprite frame +5360 runs between 16 and 31 by 0.5 a frame and turns at the ends, which it meets exactly at
// 60 FPS. A step that would pass an end stops there (15 is another picture). Also with frames == 1.0f: after a switch to
// 60 in mid-flight the value can lie off the game's grid; on the grid (16 + n / 2) no step passes an end.
inline void FrameStop(PPCContext& ctx, uint8_t* base) {
  const float old = LoadF(base, ctx.r31.u32 + 5360);
  if (old < 31.0f && ctx.f0.f64 > 31.0) ctx.f0.f64 = 31.0;
  if (old > 16.0f && ctx.f0.f64 < 16.0) ctx.f0.f64 = 16.0;
}
// A beam's size +5192[i] (r30) grows to 1 or past it, and the next frame sets it to 1. When a call is worth more than a
// frame and the size got there in the first one, the later one has set it to 1.
inline void SizeStop(PPCContext& ctx, uint8_t* base, float frames) {
  if (!(frames > 1.0f)) return;
  if (LoadF(base, ctx.r30.u32) * LoadF(base, ctx.r30.u32 + 80) >= 1.0f) ctx.f0.f64 = 1.0;
}
// State 2 (0x82503EC4): the flying skill leaves one trail sprite a frame (825055E8: r3 = the object, r4 = the place on
// the stack). A call in which no frame ends leaves none; of two, the earlier one is a frame's move further back.
inline void TrailSpawn(PPCContext& ctx, uint8_t* base, float frames) {
  if (frames == 1.0f) {
    sub_825055E8(ctx, base);
    return;
  }
  const uint32_t at = ctx.r4.u32;
  const float x = LoadF(base, at), y = LoadF(base, at + 4);
  const float vx = LoadF(base, ctx.r31.u32 + 68), vy = LoadF(base, ctx.r31.u32 + 72);
  for (int k = WholeFrames(ctx, base, frames) - 1; k >= 0; --k) {
    StoreF(base, at, x - vx * static_cast<float>(k) / 60.0f);
    StoreF(base, at + 4, y - vy * static_cast<float>(k) / 60.0f);
    ctx.r3.u64 = ctx.r31.u64;
    ctx.r4.u64 = at;
    sub_825055E8(ctx, base);
  }
}

// The functions with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls
// them (r3 = the object, f1 = dt in seconds; the beams get no dt). With frames == 1.0f each is the game's function bit
// for bit.
void RunUpdate(PPCContext& ctx, uint8_t* base, float frames);  // sub_82503B08
void RunBeams(PPCContext& ctx, uint8_t* base, float frames);   // sub_825051E8

}  // namespace hod::fs_ram02
