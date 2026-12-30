// openhod: the float to integer conversions of the source ports that the C++ language leaves open (out of range, the
// rounding mode), as x64's cvtsd2si / cvttsd2si do them, on every CPU. The callers handle NaN and too-large values.
#pragma once

#include <cmath>
#include <cstdint>

#include <simde/x86/sse2.h>

namespace hod::platform {

inline int32_t TruncToInt32(double d) { return simde_mm_cvttsd_si32(simde_mm_set_sd(d)); }
inline int64_t TruncToInt64(double d) { return simde_mm_cvttsd_si64(simde_mm_set_sd(d)); }
// in the current rounding mode (the game's: to nearest, ties to even)
inline int64_t RoundToInt64(double d) {
#if defined(SIMDE_X86_SSE2_NATIVE) && defined(SIMDE_ARCH_AMD64)
  return simde_mm_cvtsd_si64(simde_mm_set_sd(d));
#else
  return std::llrint(d);  // (simde's own version off x64 rounds ties away from zero)
#endif
}

}  // namespace hod::platform
