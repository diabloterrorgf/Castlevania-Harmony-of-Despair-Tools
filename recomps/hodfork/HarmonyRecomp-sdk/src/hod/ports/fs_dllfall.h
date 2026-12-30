// openhod: how fast the DLC's walkers drop to their first floor (B-fork-dlc-walkers-drop-per-frame; fs_fall_*.cpp, one for each module).
//
// The stand-in calls its module object's method +20 once a frame with the frame time (sub_822527B0). In 15 enemies' modules
// that method puts the enemy (its y, +168) 8 px lower in every call (DLL_fuhbsr's 2 px) until it has stood on a floor once
// (its own byte says so), without a look at the frame time: twice as fast at 120 FPS. Here the drop of a call is that of its
// share of a 60 FPS frame.
//
// Only in custom levels: the official chapters keep the game's own drop at every rate. Below 60 FPS a call keeps its whole
// drop: a longer one could take them through a thin floor. The call in which they land, and one that moves them once for
// another reason (the Fleaman's 26 px), are the game's own. The White Dragon has similar code, but moves sideways, once.
#pragma once

#include <cstdint>
#include <cstring>

#include "../guestaddr.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define HOD_FALL_ORIGINAL(name) gen_##name
extern "C" float openhod_fs_fall_frames(uint8_t* base, float dt);
#else
#include <rex/ppc/context.h>
#include <rex/ppc/recompiled_code.h>

#include "../chars/portexport.h"
#define HOD_FALL_ORIGINAL(name) __imp__##name
#endif

namespace hod::fs_dllfall {

constexpr uint32_t kY = 168;

// The 60 FPS frames of a drop with this dt (fs_f_dllframes.cpp): 1 in an official chapter, or in a program without the function.
inline float Frames(uint8_t* base, float dt) {
#if defined(HOD_PORT_TEST)
  return ::openhod_fs_fall_frames(base, dt);
#else
  using Fn = float (*)(uint8_t* base, float dt);
  static const Fn fn = ::openhod::PortExport<Fn>("walkers' drop", "openhod_fs_fall_frames");
  return fn ? fn(base, dt) : 1.0f;
#endif
}

inline float Float(uint8_t* b, uint32_t a) {
  const uint32_t v = __builtin_bswap32(*reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(b, a)));
  float f;
  std::memcpy(&f, &v, 4);
  return f;
}
inline void Put(uint8_t* b, uint32_t a, float f) {
  uint32_t v;
  std::memcpy(&v, &f, 4);
  *reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(b, a)) = __builtin_bswap32(v);
}

// The method. landed: the byte that says that he has stood on a floor. copy: where the method keeps his y as well (0: nowhere).
inline void Run(PPCContext& __restrict ctx, uint8_t* base, PPCFunc* original, uint32_t landed, uint32_t copy) {
  const uint32_t obj = ctx.r3.u32;
  if (*::hod::GuestAt(base, obj + landed)) return original(ctx, base);
  const float dt = static_cast<float>(ctx.f1.f64), before = Float(base, obj + kY);
  original(ctx, base);
  if (*::hod::GuestAt(base, obj + landed)) return;
  const float frames = Frames(base, dt);
  if (!(frames < 1.0f)) return;
  const float y = before + (Float(base, obj + kY) - before) * frames;
  Put(base, obj + kY, y);
  if (copy) Put(base, obj + copy, y);
}

}  // namespace hod::fs_dllfall

#define HOD_DLL_FALL(name, landed, copy)                                               \
  extern "C" REX_FUNC(HOD_FALL_ORIGINAL(name));                                        \
  extern "C" REX_FUNC(name) {                                                          \
    ::hod::fs_dllfall::Run(ctx, base, &HOD_FALL_ORIGINAL(name), landed, copy);          \
  }
