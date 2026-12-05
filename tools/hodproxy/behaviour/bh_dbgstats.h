// bh_dbgstats.h: what hod.debug.stats, hod.debug.mark / measure and hod.debug.net keep per mod (spec v0.20 E and G;
// Behaviour API follow-up B part 7), plain data inside Mod (bh_mod.h), so the entry code (bh_lua.h lm_call, bh_wasm.h
// wm_call_fn) can count without the API layer. The calls themselves: bh_debugx.h.
//   - Per handler (bounded: 80 rows a mod; past them one "other" row): calls, instructions (Lua instructions, WASM ops
//     = gas / 50, the budget's units) last / max / total, CPU ms last / max. A handler's row is (runtime, module, event,
//     its rank among the module's handlers of that event): the same handler registered again each stage_start keeps its
//     row. Other entries (timers, hod_init, the stage clear) get a row by label. Counted for every outermost entry,
//     debug mode or not (one thread-cycle read and a search of at most 80 rows), under the mod's lock.
//   - mark / measure (debug): 16 names a mod; a mark is paired only with a measure in the same outermost entry.
//     min / avg / max of the spans, logged at each stage end (then cleared).
//   - net (debug): the message names the mod registered or sent (16; append-only, read lock-free by the drain).
#pragma once
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include "bh_clock.h"

namespace bh {

static const int kStatRows = 80, kStatLabel = 16;
static const int kMeasureMax = 16, kMeasureName = 24;
static const int kNetNames = 16;
static const uint32_t kStatNoKey = 0xFFFFFFFFu;   // (a row found by its label, not a handler)

struct HandlerStat {
  uint32_t key;              // rt << 24 | module << 16 | event << 8 | rank; kStatNoKey: by label
  uint8_t rt;                // 0 Lua, 1 WASM
  char label[kStatLabel];    // the event's name, "timer", "hod_init", ... ("other": the overflow row)
  uint32_t calls;
  int64_t last, max, total;  // instructions (WASM: ops)
  float cpu_last, cpu_max;   // ms of the entry's own CPU (excluded engine calls left out, as the time guard)
};
struct MeasureSlot {
  char name[kMeasureName];
  uint32_t mark_entry;       // the outermost entry the mark was made in (0: no mark open)
  int64_t mark_instr;
  uint64_t mark_cycles;
  uint32_t n;
  int64_t imin, imax, isum;
  double cmin, cmax, csum;   // ms
};
struct NetName {
  uint16_t tag;
  char name[41];
};
struct DebugStats {
  int nrows;
  HandlerStat rows[kStatRows];
  uint32_t entry_no;         // outermost entries so far (mark / measure pair inside one)
  int nmeasure;
  MeasureSlot measure[kMeasureMax];
  uint32_t overruns;         // survivable time stops this start (Lua: the CPU guard stopped a handler, bh_lua.h)
  bool net_on;               // hod.debug.net(true) (debug mode only)
  std::atomic<int> nnet;     // net names published (written before the count; never removed this start)
  NetName net[kNetNames];
};

static void dstats_init(DebugStats& s) {
  s.nrows = 0;
  memset(s.rows, 0, sizeof s.rows);
  s.entry_no = 0;
  s.nmeasure = 0;
  memset(s.measure, 0, sizeof s.measure);
  s.overruns = 0;
  s.net_on = false;
  s.nnet.store(0);
  memset(s.net, 0, sizeof s.net);
}
// A reload's fresh start of the counters (the handlers are new; net names stay: the messages are the same)
static void dstats_reset(DebugStats& s) {
  s.nrows = 0;
  memset(s.rows, 0, sizeof s.rows);
  s.nmeasure = 0;
  memset(s.measure, 0, sizeof s.measure);
}

// The row of key (or of label when key is kStatNoKey); the last row collects the rest when they are all taken
static HandlerStat* dstats_row(DebugStats& s, uint32_t key, uint8_t rt, const char* label) {
  char lb[kStatLabel];
  snprintf(lb, sizeof lb, "%s", label ? label : "-");
  size_t n = strlen(lb);
  if (n > 1 && lb[n - 1] == ':') lb[n - 1] = 0;   // ("net:" -> "net"; the same for the lookup and the new row)
  for (int i = 0; i < s.nrows; i++) {
    HandlerStat& r = s.rows[i];
    if (r.key == key && r.rt == rt && (key != kStatNoKey || !strcmp(r.label, lb))) return &r;
  }
  if (s.nrows < kStatRows - 1) {
    HandlerStat& r = s.rows[s.nrows++];
    r = {};
    r.key = key, r.rt = rt;
    memcpy(r.label, lb, sizeof lb);
    return &r;
  }
  HandlerStat& o = s.rows[kStatRows - 1];
  if (s.nrows < kStatRows) {
    s.nrows = kStatRows;
    o = {};
    o.key = kStatNoKey, o.rt = 2;
    snprintf(o.label, sizeof o.label, "other");
  }
  return &o;
}
// One outermost entry ended (the mod's lock held): what it spent
static void dstats_entry(DebugStats& s, uint32_t key, uint8_t rt, const char* label, int64_t instr, double cpu_ms) {
  HandlerStat* r = dstats_row(s, key, rt, label);
  if (instr < 0) instr = 0;
  r->calls++;
  r->last = instr;
  if (instr > r->max) r->max = instr;
  r->total += instr;
  r->cpu_last = (float)cpu_ms;
  if ((float)cpu_ms > r->cpu_max) r->cpu_max = (float)cpu_ms;
}

// The CPU an entry's guard measured so far, without its excluded calls (ms)
static inline double dstats_cpu_ms(uint64_t entry_cycles, uint64_t excluded) {
  uint64_t c = cycles_now() - entry_cycles;
  return cycles_to_ms(c > excluded ? c - excluded : 0);
}

}  // namespace bh
