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
//   - the script debug panel (spec v0.71; T-api-debug-panel; drawn by bh_panel.h): each row's CPU summed per global
//     frame (the last two frames kept: the panel shows the last complete one); a log ring (16 engine lines about a
//     Debug mod, kept always: errors, stops, limits, reload results) and an event ring (16 handler labels, coalesced,
//     only while the panel shows the mod), each under its own small lock (pushes come from the mod's entries, the
//     pure-function pool and paths outside the mod's lock); the watch values of hod.watch / hod.debug.watch (under
//     the mod's lock, as its watch names).
#pragma once
#include <atomic>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include "bh_clock.h"
#include "bh_game.h"   // (g_frame_no: the per-frame sums and the rings' frame numbers)

namespace bh {

static const int kStatRows = 80, kStatLabel = 16;
static const int kMeasureMax = 16, kMeasureName = 24;
static const int kNetNames = 16;
static const uint64_t kStatNoKey = UINT64_MAX;   // (a row found by its label, not a handler)
// A handler's row: its module (WASM; 0 for Lua), its event and its rank among the module's handlers of that event
static inline uint64_t stat_key_of(uint32_t module, uint8_t ev, uint32_t rank) {
  return (uint64_t)(module & 0xFFFFFF) << 40 | (uint64_t)ev << 32 | rank;
}
static inline uint32_t stat_rank(uint64_t key) { return (uint32_t)key; }
static inline uint32_t stat_module(uint64_t key) { return (uint32_t)(key >> 40); }

// Entry notes (OpenHoD's crash log, T-recomp-fork-crash-context): a host may set these to note each outermost entry
// into a mod's code (bh_lua.h lm_call, bh_wasm.h wm_call_fn). begin gets the runtime ('L' Lua, 'W' WebAssembly), the
// mod id and the entry's label (the same label hod.debug.stats uses) and returns a token; end gets the token back when
// the entry returns. Both run on the entry's thread and must not allocate, lock or raise. Unset (the HoD proxy):
// nothing is noted.
struct EntryNotes {
  uint32_t (*begin)(char runtime, const char* mod_id, const char* label);
  void (*end)(uint32_t token);
};
static EntryNotes g_entry_notes = {nullptr, nullptr};
static inline uint32_t entry_note_begin(char runtime, const char* mod_id, const char* label) {
  return g_entry_notes.begin ? g_entry_notes.begin(runtime, mod_id, label) : 0;
}
static inline void entry_note_end(uint32_t token) {
  if (token && g_entry_notes.end) g_entry_notes.end(token);
}

struct HandlerStat {
  uint64_t key;              // stat_key_of; kStatNoKey: by label
  uint8_t rt;                // 0 Lua, 1 WASM
  char label[kStatLabel];    // the event's name, "timer", "hod_init", ... ("other": the overflow row)
  uint32_t calls;
  int64_t last, max, total;  // instructions (WASM: ops)
  float cpu_last, cpu_max;   // ms of the entry's own CPU (excluded engine calls left out, as the time guard)
  uint32_t fr_no, fr_prev_no;      // the panel (v0.71): the global frame being summed and the one before it
  float fr_cpu, fr_prev_cpu;       //  their CPU (ms, the entries of that frame summed)
  uint16_t fr_calls, fr_prev_calls;   //  and their entries
};
// The panel's rings (v0.71)
static const int kPanelRing = 16, kPanelText = 57, kPanelWatchText = 49, kPanelWatchRows = 32;
enum PanelKind : uint8_t { PN_INFO = 0, PN_ERROR, PN_STOP, PN_RELOAD, PN_EVENT };
struct PanelEntry {
  uint32_t frame, count;     // the frame of its newest push, the pushes it stands for (an event's coalesced count)
  uint8_t kind;              // PanelKind
  char text[kPanelText];     // cut to 56 characters (the log keeps the whole line)
};
struct PanelRing {
  SRWLOCK lk;
  uint32_t n;                // pushes so far (the newest is e[(n - 1) % kPanelRing])
  PanelEntry e[kPanelRing];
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
  // the script debug panel (v0.71; bh_panel.h)
  PanelRing log, events;          // engine lines (Debug mods, always), handler labels (only while shown)
  std::atomic<bool> panel_shown;  // the panel shows this mod now (its event ring records; hod.watch keeps)
  char wval[kPanelWatchRows][kPanelWatchText];   // the watch rows' values (row = the mod's watch name's row)
  uint32_t wframe[kPanelWatchRows];             // the frame each was last kept in (0: never)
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
  for (PanelRing* g : {&s.log, &s.events}) {
    InitializeSRWLock(&g->lk);
    g->n = 0;
    memset(g->e, 0, sizeof g->e);
  }
  s.panel_shown.store(false);
  memset(s.wval, 0, sizeof s.wval);
  memset(s.wframe, 0, sizeof s.wframe);
}
// A reload's fresh start of the counters (the handlers are new; net names stay: the messages are the same)
static void dstats_reset(DebugStats& s) {
  s.nrows = 0;
  memset(s.rows, 0, sizeof s.rows);
  s.nmeasure = 0;
  memset(s.measure, 0, sizeof s.measure);
  memset(s.wval, 0, sizeof s.wval);   // (the panel's watch values go with the watch names; its rings stay: the reload's
  memset(s.wframe, 0, sizeof s.wframe);   //  own result lines are in the log ring)
}

// The panel's rings (v0.71): one push under the ring's lock; coalesce: the same kind and text as the newest entry
// adds to its count instead (events)
static void panel_ring_push(PanelRing& g, uint8_t kind, uint32_t frame, const char* text, bool coalesce) {
  AcquireSRWLockExclusive(&g.lk);
  PanelEntry* t = g.n ? &g.e[(g.n - 1) % kPanelRing] : nullptr;
  if (coalesce && t && t->kind == kind && !strncmp(t->text, text, kPanelText - 1)) {
    if (t->count < 0xFFFFFFFFu) t->count++;
    t->frame = frame;
  } else {
    PanelEntry& e = g.e[g.n++ % kPanelRing];
    e.frame = frame, e.count = 1, e.kind = kind;
    snprintf(e.text, sizeof e.text, "%s", text);
  }
  ReleaseSRWLockExclusive(&g.lk);
}
// An engine line's kind, by its text (a script position is "<script>:<line>:", as Lua reports an error)
static bool panel_has_pos(const char* t) {
  for (const char* p = strchr(t, ':'); p; p = strchr(p + 1, ':')) {
    const char* q = p + 1;
    while (*q >= '0' && *q <= '9') q++;
    if (q > p + 1 && *q == ':') return true;
  }
  return false;
}
static uint8_t panel_kind_of(const char* t) {
  if (!strncmp(t, "reload", 6)) return PN_RELOAD;
  if (strstr(t, "stopped") || strstr(t, "turned off") || strstr(t, "CPU time guard")) return PN_STOP;
  if (strstr(t, "error") || strstr(t, "trap") || panel_has_pos(t)) return PN_ERROR;
  return PN_INFO;
}
// An engine line about a Debug mod (bh_mod.h mod_log / mod_log_must, before the line's own formatting)
static void panel_log_line(DebugStats& s, const char* fmt, va_list ap) {
  char t[kPanelText];
  vsnprintf(t, sizeof t, fmt, ap);
  for (char* p = t; *p; p++)
    if (*p == '\n' || *p == '\r' || *p == '\t') *p = ' ';
  panel_ring_push(s.log, panel_kind_of(t), g_frame_no.load(std::memory_order_relaxed), t, false);
}
// A watch row's value (the mod's lock held, as its watch names)
static void dstats_watch_keep(DebugStats& s, int row, const char* v, size_t n) {
  if (row < 0 || row >= kPanelWatchRows) return;
  if (n > (size_t)kPanelWatchText - 1) n = kPanelWatchText - 1;
  memcpy(s.wval[row], v, n);
  s.wval[row][n] = 0;
  uint32_t f = g_frame_no.load(std::memory_order_relaxed);
  s.wframe[row] = f ? f : 1;
}
// A row's CPU and entries in global frame f (complete frames: the panel asks for the one before the current)
static void dstats_frame(const HandlerStat& r, uint32_t f, float* cpu, uint32_t* calls) {
  *cpu = 0, *calls = 0;
  if (r.fr_no == f) *cpu = r.fr_cpu, *calls = r.fr_calls;
  else if (r.fr_prev_no == f) *cpu = r.fr_prev_cpu, *calls = r.fr_prev_calls;
}

// The row of key (or of label when key is kStatNoKey); the last row collects the rest when they are all taken
static HandlerStat* dstats_row(DebugStats& s, uint64_t key, uint8_t rt, const char* label) {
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
static void dstats_entry(DebugStats& s, uint64_t key, uint8_t rt, const char* label, int64_t instr, double cpu_ms) {
  HandlerStat* r = dstats_row(s, key, rt, label);
  if (instr < 0) instr = 0;
  r->calls++;
  r->last = instr;
  if (instr > r->max) r->max = instr;
  r->total += instr;
  r->cpu_last = (float)cpu_ms;
  if ((float)cpu_ms > r->cpu_max) r->cpu_max = (float)cpu_ms;
  uint32_t f = g_frame_no.load(std::memory_order_relaxed);   // (the panel's per-frame sum, v0.71)
  if (r->fr_no != f) {
    r->fr_prev_no = r->fr_no, r->fr_prev_cpu = r->fr_cpu, r->fr_prev_calls = r->fr_calls;
    r->fr_no = f, r->fr_cpu = 0, r->fr_calls = 0;
  }
  r->fr_cpu += (float)cpu_ms;
  if (r->fr_calls < 0xFFFF) r->fr_calls++;
  if (s.panel_shown.load(std::memory_order_relaxed)) panel_ring_push(s.events, PN_EVENT, f, r->label, true);
}

// The CPU an entry's guard measured so far, without its excluded calls (ms)
static inline double dstats_cpu_ms(uint64_t entry_cycles, uint64_t excluded) {
  uint64_t c = cycles_now() - entry_cycles;
  return cycles_to_ms(c > excluded ? c - excluded : 0);
}

}  // namespace bh
