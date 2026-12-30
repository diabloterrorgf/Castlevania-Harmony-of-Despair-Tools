// openhod: the host address of a guest address, as the generated code computes it (REX_RAW_ADDR in
// harmonyrecomp_pch.h, rex::memory::GuestPtr). From 0xE0000000 up (the 4 KiB-page view of physical memory, where the
// game's XPhysicalAlloc blocks are: the sound heap, textures) some builds add 0x1000 in code: Android always, Linux on
// arm64 and macOS with the SDK's option. On Windows the view itself starts there and nothing is added. A plain
// `base + address` is right on Windows only: there it reads 4 KiB away from what the game wrote.
// No runtime includes: the tests use it on a fake guest memory.
#pragma once

#include <cstdint>

#if !defined(REX_PHYSICAL_OFFSET_IN_CODE) && !defined(_WIN32)
#error "REX_PHYSICAL_OFFSET_IN_CODE (the SDK's compile definition) is not set: the guest offset is unknown"
#endif

namespace hod {

constexpr uint32_t GuestOffset([[maybe_unused]] uint32_t a) {
#if defined(REX_PHYSICAL_OFFSET_IN_CODE) && REX_PHYSICAL_OFFSET_IN_CODE
  return a >= 0xE0000000u ? 0x1000u : 0u;
#else
  return 0u;
#endif
}

inline uint8_t* GuestAt(uint8_t* base, uint32_t a) { return base + a + GuestOffset(a); }
inline const uint8_t* GuestAt(const uint8_t* base, uint32_t a) { return base + a + GuestOffset(a); }

}  // namespace hod
