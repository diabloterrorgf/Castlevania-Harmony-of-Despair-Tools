// openhod: the sparks of two ray objects with their per-frame damping scaled by the frame time
// (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2; framestep.h): Dracula's big attack 2 (p_sp08) and
// Shanoa's glyph union 8 (p_ram0b) as whole-function copy-ports (gen_fs_d_sptrail.py; fs_d_sptrail.cpp says what each
// step was and became).
#pragma once

#include <cmath>
#include <cstdint>
#include <cstring>

#include <rex/ppc/context.h>

#include "../guestaddr.h"
#include "framestep.h"

namespace hod::fs_d_sptrail {

inline constexpr uint32_t kDampAt = 0x821F9210u;  // the sparks' factor a frame, 0.9 in each lane

inline float GuestF(uint8_t* base, uint32_t addr) {
  const uint32_t u = __builtin_bswap32(*reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(base, addr)));
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}

// The ports' added lines; with frames == 1.0f each leaves the register as it is.
// The loop moves each spark by speed * dt and then damps the speed by c. Over n frames of 60 FPS that is a way of
// speed * dt60 * (1 - c^n) / (1 - c). So a call worth `frames` frames moves for dt / frames * (1 - c^frames) / (1 - c)
// seconds instead of dt: any split of the time then gives the same way (a plain dt would go 2.6% less far at 120 FPS).
inline void GlideDt(PPCRegister& dt, uint8_t* base, float frames) {
  if (frames == 1.0f || !(frames > 0.0f)) return;
  const double c = GuestF(base, kDampAt), n = frames;
  dt.f64 = static_cast<double>(static_cast<float>(dt.f64 / n * (1.0 - std::pow(c, n)) / (1.0 - c)));
}
// A vector of per-frame factors (each lane c) -> Factor(c, frames).
inline void FactorV(PPCVRegister& v, float frames) {
  for (int i = 0; i < 4; ++i) v.f32[i] = ::hod::framestep::Factor(v.f32[i], frames);
}

// The functions with `frames` = the 60 FPS frames this call is worth (framestep::Frames(dt)); ctx as the game calls
// them (r3 = the object, f1 = dt in seconds). With frames == 1.0f each is the game's function bit for bit.
void RunSp08(PPCContext& ctx, uint8_t* base, float frames);   // sub_824BCE28
void RunRam0b(PPCContext& ctx, uint8_t* base, float frames);  // sub_8250AC98

}  // namespace hod::fs_d_sptrail
