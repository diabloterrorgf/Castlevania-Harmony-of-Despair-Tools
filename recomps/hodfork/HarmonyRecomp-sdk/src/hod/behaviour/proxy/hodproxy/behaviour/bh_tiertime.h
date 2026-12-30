// bh_tiertime.h: handler timing per runtime tier (B5 in game, 2026-12-01). The game holds 60 fps with every bench load
// the budgets allow, so the log's timestamps can't tell Lua, wasm3 and the AOT tier apart. This measures each counted
// handler entry's own CPU instead (the CPU time guard's clocks, bh_clock.h): the thread's cycles from the guard's entry
// read to the end of the call (minus any excluded calls the guard recorded), so a preempted or blocked handler isn't
// charged for the time it didn't run. Wall time (QPC) is kept beside it.
// Off unless HOD_BH_TIMING=<N> (1-36000) is set when the mods load: a dev/test switch, never in a player's start. Off,
// it costs one branch per entry. On, one cycle read and one QPC read at each entry's end (the start reads are the
// guard's), a few relaxed atomic adds, and every N stage frames (the frame mark) one line per mod and tier that ran:
//   "<mod>: timing: tier=<lua|wasm3|aot> frames=<a>-<b> calls=<n> cpu_us=<t> per_call_us=<c> per_frame_us=<f>
//    wall_us=<w> max_call_us=<m> cycles=<k>"
// frames a-b: the stage frames the line covers (g_frame_no, b - a + 1 = N; logged at frame b + 1's mark, before its
// handlers); per_frame_us = cpu_us / N. Counted
// entries are the ones the frame budget counts (handlers and timers; not the load, hod_init or engine entries). The
// lines have their own cap (256 KB per start, then one notice), apart from the engine log's.
#pragma once
#include <windows.h>
#include <atomic>
#include <cstdint>
#include <cstdio>
#include "bh_clock.h"

namespace bh {

enum TimingTier { TT_LUA = 0, TT_WASM3, TT_AOT, TT_COUNT };
static const char* const kTimingTierNames[TT_COUNT] = {"lua", "wasm3", "aot"};

struct TierTimes {
  std::atomic<uint64_t> calls, cycles, max_cycles;
  std::atomic<int64_t> qpc;
};
struct ModTiming {
  TierTimes t[TT_COUNT];
  size_t logged;   // bytes of timing lines this start
};

static uint32_t g_timing_every = 0;   // N frames per report; 0 = off (set once at load, read racily after)
static uint32_t g_timing_from = 0;    // the first frame of the current report window
static const size_t kTimingLogCap = 256u << 10;

static void timing_init(ModTiming& mt) {
  for (TierTimes& t : mt.t) {
    t.calls.store(0, std::memory_order_relaxed);
    t.cycles.store(0, std::memory_order_relaxed);
    t.max_cycles.store(0, std::memory_order_relaxed);
    t.qpc.store(0, std::memory_order_relaxed);
  }
  mt.logged = 0;
}

// At the mods' load (bh_loader.h): reads HOD_BH_TIMING. Returns N (0 = off; an unusable value is off too).
static uint32_t timing_read_env(uint32_t frame_now) {
  char v[16];
  DWORD n = GetEnvironmentVariableA("HOD_BH_TIMING", v, sizeof v);
  uint32_t every = 0;
  if (n && n < sizeof v) {
    char* end = nullptr;
    unsigned long x = strtoul(v, &end, 10);
    if (end && end != v && !*end && x >= 1 && x <= 36000) every = (uint32_t)x;
  }
  g_timing_every = every;
  g_timing_from = frame_now + 1;
  return every;
}

// After a counted entry: entry_cycles / entry_qpc are the guard's reads at its start, excluded its excluded cycles
static inline void timing_add(ModTiming& mt, int tier, uint64_t entry_cycles, int64_t entry_qpc, uint64_t excluded) {
  uint64_t c = cycles_now() - entry_cycles;
  int64_t q = qpc_now() - entry_qpc;
  c = c > excluded ? c - excluded : 0;
  TierTimes& t = mt.t[tier];
  t.calls.fetch_add(1, std::memory_order_relaxed);
  t.cycles.fetch_add(c, std::memory_order_relaxed);
  t.qpc.fetch_add(q > 0 ? q : 0, std::memory_order_relaxed);
  uint64_t m = t.max_cycles.load(std::memory_order_relaxed);
  while (c > m && !t.max_cycles.compare_exchange_weak(m, c, std::memory_order_relaxed)) {
  }
}

// The frame mark's report point, at the start of frame `now` (before its handlers run): true when frames
// g_timing_from..now-1, N of them, are complete (the caller then reports every mod with timing_report and calls
// timing_window_done)
static inline bool timing_due(uint32_t now) {
  uint32_t every = g_timing_every;
  return every && (int32_t)(now - g_timing_from) >= (int32_t)every;
}
static inline void timing_window_done(uint32_t now) { g_timing_from = now; }

// One mod's lines for the window g_timing_from..now-1; its counters start again from zero
static void timing_report(ModTiming& mt, const char* id, void (*sink)(const char*), uint32_t now) {
  uint32_t frames = now - g_timing_from, last = now - 1;
  for (int k = 0; k < TT_COUNT; k++) {
    TierTimes& t = mt.t[k];
    uint64_t calls = t.calls.exchange(0, std::memory_order_relaxed);
    uint64_t cyc = t.cycles.exchange(0, std::memory_order_relaxed);
    uint64_t mx = t.max_cycles.exchange(0, std::memory_order_relaxed);
    int64_t q = t.qpc.exchange(0, std::memory_order_relaxed);
    if (!calls || !sink || mt.logged > kTimingLogCap) continue;
    char line[320];
    if (g_clock.ready) {
      double us = cycles_to_ms(cyc) * 1000.0;
      snprintf(line, sizeof line,
               "%s: timing: tier=%s frames=%u-%u calls=%llu cpu_us=%.1f per_call_us=%.2f per_frame_us=%.2f "
               "wall_us=%.1f max_call_us=%.2f cycles=%llu",
               id, kTimingTierNames[k], g_timing_from, last, (unsigned long long)calls, us, us / (double)calls,
               us / (double)(frames ? frames : 1), qpc_to_ms(q) * 1000.0, cycles_to_ms(mx) * 1000.0,
               (unsigned long long)cyc);
    } else {   // (no calibration: raw cycles only)
      snprintf(line, sizeof line, "%s: timing: tier=%s frames=%u-%u calls=%llu cycles=%llu max_call_cycles=%llu", id,
               kTimingTierNames[k], g_timing_from, last, (unsigned long long)calls, (unsigned long long)cyc,
               (unsigned long long)mx);
    }
    mt.logged += strlen(line);
    if (mt.logged > kTimingLogCap) snprintf(line, sizeof line, "%s: timing lines capped (256 KB) this start", id);
    sink(line);
  }
}

}  // namespace bh
