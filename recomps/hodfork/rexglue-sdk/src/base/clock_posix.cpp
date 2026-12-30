/**
 * @file        base/clock_posix.cpp
 * @brief       Host clock on Linux and macOS
 *
 * @modified    HoD fork, 2026 - Linux tick frequency and uptime in nanosecond units, based on
 *              Dojutsu/Harmony-of-Despair ee3f97c5 (rexglue-sdk/windows-private-lan,
 *              BSD 3-Clause; see CREDITS.md)
 */

#include <rex/assert.h>
#include <rex/chrono.h>
#include <rex/platform.h>

static_assert(REX_PLATFORM_LINUX || REX_PLATFORM_MAC, "This file is POSIX-only");

#include <sys/time.h>

#ifdef __APPLE__
#include <mach/mach_time.h>
#endif

namespace rex {

u64 Clock::GetHostTickFrequency() noexcept {
#ifdef __APPLE__
  mach_timebase_info_data_t info;
  mach_timebase_info(&info);
  return static_cast<u64>((1000000000ull * static_cast<u64>(info.denom)) /
                          static_cast<u64>(info.numer));
#else
  // GetHostTickCount counts CLOCK_MONOTONIC in nanoseconds; clock_getres describes its precision,
  // not its units, so a coarse clock must not change the frequency (HoD fork, after Dojutsu SDK
  // commit ee3f97c5, BSD-3-Clause).
  return 1000000000ull;
#endif
}

u64 Clock::GetHostTickCount() noexcept {
#ifdef __APPLE__
  // Ticks must stay in mach units, since nanoseconds against the 24 MHz frequency run 41x fast.
  return mach_absolute_time();
#else
  timespec tp;
  int error = clock_gettime(CLOCK_MONOTONIC, &tp);
  REX_ASSERT(error == 0);

  return tp.tv_nsec + tp.tv_sec * 1000000000ull;
#endif
}

u64 Clock::QueryHostSystemTime() noexcept {
  constexpr u64 kSecondsPerDay = u64{3600} * 24;
  constexpr u64 kSeconds1601To1970 = ((u64{369} * 365 + 89) * kSecondsPerDay);

  timeval now;
  int error = gettimeofday(&now, nullptr);
  REX_ASSERT(error == 0);

  // FILETIME counts 100ns intervals.
  return static_cast<u64>((static_cast<i64>(now.tv_sec) + kSeconds1601To1970) * 10000000ull +
                          now.tv_usec * 10);
}

u64 Clock::QueryHostUptimeMillis() {
#ifdef __APPLE__
  return GetHostTickCount() * 1000 / GetHostTickFrequency();
#else
  // Nanoseconds: divide directly, since multiplying by 1000 first wraps after about 213 days.
  return GetHostTickCount() / 1000000ull;
#endif
}

}  // namespace rex
