// bh_clock.h: the clocks behind the CPU time guard (spec v0.13-v0.17). Wall time from QueryPerformanceCounter; the
// handler's own CPU from QueryThreadCycleTime, turned into milliseconds with a calibration made once when the first
// behaviour mod loads (a 10 ms spin, never at the proxy's boot).
#pragma once
#include <windows.h>
#include <cstdint>

namespace bh {

struct Clock {
  double qpc_per_ms;     // QueryPerformanceFrequency / 1000
  double cycles_per_ms;  // thread cycles per ms of CPU (calibrated)
  bool ready;
};
static Clock g_clock = {0, 0, false};

static inline int64_t qpc_now() {
  LARGE_INTEGER q;
  QueryPerformanceCounter(&q);
  return q.QuadPart;
}
static inline uint64_t cycles_now() {
  ULONG64 c = 0;
  QueryThreadCycleTime(GetCurrentThread(), &c);
  return c;
}
static inline uint64_t now_ms() { return GetTickCount64(); }

// Spins ~10 ms three times and keeps the highest cycles-per-ms (a spin that was preempted counts fewer cycles for its
// wall time, so the highest is the closest to the real rate; a low estimate would only make the guard stricter)
static bool clock_calibrate() {
  if (g_clock.ready) return true;
  LARGE_INTEGER f;
  if (!QueryPerformanceFrequency(&f) || f.QuadPart <= 0) return false;
  g_clock.qpc_per_ms = (double)f.QuadPart / 1000.0;
  double best = 0;
  for (int k = 0; k < 3; k++) {
    int64_t q0 = qpc_now();
    uint64_t c0 = cycles_now();
    int64_t end = q0 + (int64_t)(g_clock.qpc_per_ms * 10);
    volatile uint32_t sink = 0;
    while (qpc_now() < end) sink = sink + 1;
    double ms = (double)(qpc_now() - q0) / g_clock.qpc_per_ms;
    double r = (double)(cycles_now() - c0) / ms;
    if (r > best) best = r;
  }
  if (best <= 0) return false;
  g_clock.cycles_per_ms = best;
  g_clock.ready = true;
  return true;
}

static inline double qpc_to_ms(int64_t d) { return (double)d / g_clock.qpc_per_ms; }
static inline double cycles_to_ms(uint64_t d) { return (double)d / g_clock.cycles_per_ms; }

}  // namespace bh
