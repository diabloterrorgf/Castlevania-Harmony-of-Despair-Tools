// bh_timeguard.h: the CPU time guard (spec v0.15 "workable form", v0.16, v0.17). At a handler's entry: one wall-clock
// read and one thread-cycle read. The deadline is entry + limit of wall time, pushed back by time spent in excluded
// engine calls. Checks (Lua: every 1,000-instruction hook and the allocator; WASM: every 64th gas op) compare only the
// wall clock; at the deadline the guard reads CPU once: if the script's own CPU is under the limit the deadline moves
// to now + (limit - CPU used), otherwise the handler is stopped. CPU can't exceed wall time, so the cheap compare never
// misses a stop.
//   - excluded calls: lock waits read cycles around themselves and subtract them (v0.16/v0.17; base_call, dropped v0.45);
//     physics queries are excluded by wall time only (their duration pushes the deadline back, v0.17);
//   - a nested entry of the same mod inside an excluded call adds its own CPU back (v0.17: the exclusion pauses).
// Plain C: no allocation, no lock.
#pragma once
#include "bh_clock.h"

namespace bh {

struct Exclusion;

struct TimeGuard {
  int64_t entry_qpc, deadline_qpc;
  uint64_t entry_cycles;
  uint64_t excluded_cycles;  // CPU of excluded calls (lock waits), subtracted
  double limit_ms;
  Exclusion* open;           // the excluded call running now (nested entries add their CPU back to it)
};

struct Exclusion {
  TimeGuard* g;
  Exclusion* prev;
  int64_t q0;
  uint64_t c0;
  uint64_t nested_cycles;    // CPU of nested script entries inside this call: not excluded
  int64_t nested_qpc;        // their wall time, and inner exclusions' (already pushed into the deadline)
  uint64_t inner_cycles;     // inner exclusions' excluded CPU (already subtracted by them)
  bool cpu;                  // false: wall only (physics queries)
};

static void guard_start(TimeGuard& g, double limit_ms) {
  g.limit_ms = limit_ms;
  g.entry_qpc = qpc_now();
  g.entry_cycles = cycles_now();
  g.excluded_cycles = 0;
  g.deadline_qpc = g.entry_qpc + (int64_t)(limit_ms * g_clock.qpc_per_ms);
  g.open = nullptr;
}

// The script's own CPU so far (ms)
static double guard_cpu_ms(const TimeGuard& g) {
  uint64_t c = cycles_now() - g.entry_cycles;
  return cycles_to_ms(c > g.excluded_cycles ? c - g.excluded_cycles : 0);
}

// true = stop the handler (its own CPU reached the limit)
static bool guard_check(TimeGuard& g) {
  int64_t q = qpc_now();
  if (q < g.deadline_qpc) return false;
  double used = guard_cpu_ms(g);
  if (used >= g.limit_ms) return true;
  g.deadline_qpc = q + (int64_t)((g.limit_ms - used) * g_clock.qpc_per_ms) + 1;
  return false;
}

static void exclusion_begin(Exclusion& e, TimeGuard& g, bool cpu) {
  e.g = &g;
  e.prev = g.open;
  e.q0 = qpc_now();
  e.c0 = cpu ? cycles_now() : 0;
  e.nested_cycles = 0;
  e.nested_qpc = 0;
  e.inner_cycles = 0;
  e.cpu = cpu;
  g.open = &e;
}
static void exclusion_end(Exclusion& e) {
  TimeGuard& g = *e.g;
  int64_t dq = qpc_now() - e.q0 - e.nested_qpc;
  if (dq > 0) g.deadline_qpc += dq;   // (both kinds: their wall time doesn't count toward the deadline)
  uint64_t mine = 0;
  if (e.cpu) {
    uint64_t dc = cycles_now() - e.c0, skip = e.nested_cycles + e.inner_cycles;
    mine = dc > skip ? dc - skip : 0;
    g.excluded_cycles += mine;
  }
  g.open = e.prev;
  if (e.prev) {   // (an exclusion inside another: counted once, by the inner one)
    e.prev->nested_qpc += dq > 0 ? dq : 0;
    e.prev->inner_cycles += mine;
  }
}

// A nested same-mod entry ran for `cycles` inside the outer guard's open exclusion: that CPU is the script's (v0.17)
static void guard_nested_ran(TimeGuard& outer, uint64_t cycles, int64_t wall_qpc) {
  if (!outer.open) return;
  if (outer.open->cpu) outer.open->nested_cycles += cycles;
  outer.open->nested_qpc += wall_qpc;   // (and its wall time counts toward the outer deadline again)
}

}  // namespace bh
