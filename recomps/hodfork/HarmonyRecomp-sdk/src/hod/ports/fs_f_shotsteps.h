// openhod: the step lines the batch F shot copy-ports share (gen_fs_f_shots.py; fs_f_mg14bottle, fs_f_sniperarrow,
// fs_f_harpyshot, fs_f_objmove; T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h).
#pragma once

#include <cstdint>
#include <cstring>

#include <rex/ppc/context.h>

#include "../guestaddr.h"
#include "framestep.h"

namespace hod::fs_f_shots {

// An additive step c in an FPR (a float, as lfs loaded it) -> Step(c, frames); with frames == 1.0f it stays as it is.
inline void StepF(PPCRegister& f, float frames) {
  if (frames != 1.0f) f.f64 = static_cast<double>(::hod::framestep::Step(static_cast<float>(f.f64), frames));
}
// A float field of the object in r31.
inline float Field(PPCContext& ctx, uint8_t* base, uint32_t off) {
  const uint32_t u =
      __builtin_bswap32(*reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(base, ctx.r31.u32 + off)));
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}
// How many 1/`rate` s a timer crosses from `t0` to `t1`. Consecutive calls tile the timer, so a fade that counts them
// loses nothing at any frame time.
inline int Crossed(float t0, float t1, float rate) { return static_cast<int>(t1 * rate) - static_cast<int>(t0 * rate); }

}  // namespace hod::fs_f_shots
