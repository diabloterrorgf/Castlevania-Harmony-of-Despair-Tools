// bh_timers.h: a mod's timers (spec §5.10, §5.11, v0.15/v0.17): hod.after(s, fn) / hod.every(s, fn) in Lua, the
// after/every/cancel imports in WASM (bh_api.h). Plain C, a list in the Mod record:
//   - any number per mod on OpenHoD (the list grows, its memory counts in the mod's 16 MB), at most 256 in the older
//     proxy (Lua and WASM together); s ≥ 1/60 and at most a year, counted in 60 Hz ticks of the mod's
//     clock (rounded up), which advances only when the engine runs the mod's timers from the tick (timers_run in
//     bh_api.h: a paused game doesn't advance it);
//   - a timer fires at the first tick on or after its due tick, each its own entry with the handler budget, in
//     (due, id) order; `every` is rescheduled before it runs (one firing per tick at most: no catch-up bursts);
//   - registrations rule (v0.15/v0.17): a Lua timer made in an entry that is stopped (any stop, time stops too) is
//     discarded when the outermost entry ends; WASM stops are fatal, so WASM timers need no such step;
//   - timers made outside the mod's load last until the stage ends (dropped at stage_end and at the next
//     stage_start, like stage_start's hod.on registrations); those made at load last for the start;
//   - a dead Lua timer keeps its registry reference until a protected call releases it (luaL_unref writes the
//     registry; the unprotected-raise rule above lm_call): hod.cancel does it at once, the rest is swept at the next
//     timers_run or registration.
#pragma once
#include <atomic>
#include <cstdint>
#include <cstdlib>
#include "bh_grow.h"
#include "bh_memory.h"

namespace bh {

#ifdef HOD_FORK_HOST   // (OpenHoD: no count of its own)
static const int kMaxTimers = INT32_MAX;
#else
static const int kMaxTimers = 256;   // per mod (spec §5.11)
#endif
static const int kFreeTimers = 256;   // (so many don't count in the mod's 16 MB: mem_list_bytes)
static const double kTimerHz = 60.0;
static const double kTimerMaxSeconds = 365.0 * 86400.0;

enum TimerKind : uint8_t { TK_FREE = 0, TK_LUA, TK_WASM };

struct Timer {
  uint32_t id;       // never 0 for a timer in use; ids are not reused within a start
  TimerKind kind;
  bool stage;        // made outside the load: dropped at the stage's end
  bool pending;      // Lua: made in the running outermost entry, kept only if it ends without a stop
  bool dead;         // cancelled, fired (after) or discarded: waiting for its reference to be released (Lua)
  int fn_ref;        // Lua: the function's registry reference
  void* fn;          // WASM: the callback (IM3Function, from the module's table at registration)
  void* wasm_mod;    // WASM: its module (WasmMod*)
  int64_t due;       // tick
  int64_t period;    // ticks (every), 0 (after)
};

// One timer due now (timers_run): its slot, where it stays as long as it lives
struct TimerDue {
  int64_t due;
  uint32_t id;
  int slot;
};

struct TimerSet {
  Timer* t;            // [cap]: moves when it grows, so nobody keeps a Timer& past a script call or a new timer
  int cap;
  int free_from;       // no free slot below this one
  TimerDue* due;       // timers_run's list of the tick (kept for the next)
  int due_cap;
  int64_t now;         // the mod's tick count
  uint32_t next_id;
  int npending;        // Lua timers waiting for their entry's end
  int ndead;           // Lua timers whose reference waits to be released
  std::atomic<bool> any;   // some slot may be in use (set with a timer, cleared by timers_run once all are free)
};

// Every timer gone, the clock at its start; the list's room stays (a reload, which closed the Lua state)
static inline void timers_clear(TimerSet& s) {
  for (int i = 0; i < s.cap; i++) s.t[i] = {};
  s.free_from = 0;
  s.now = 0;
  s.next_id = 1;
  s.npending = 0;
  s.ndead = 0;
  s.any.store(false, std::memory_order_relaxed);
}

static inline void timers_init(TimerSet& s) {   // (a new Mod: nothing in it is set yet)
  s.t = nullptr, s.cap = 0;
  s.due = nullptr, s.due_cap = 0;
  timers_clear(s);
}
static inline void timers_free(TimerSet& s, ModMem& m) {   // (a reload's fresh start, or the mod goes for good)
  mem_book(m, mem_list_bytes(sizeof(Timer), s.cap, kFreeTimers), 0, false);
  free(s.t), free(s.due);
  timers_init(s);
}

// Seconds to ticks (≥1), or -1 when s is out of range (NaN, under 1/60 s, over a year)
static inline int64_t timer_ticks(double s) {
  if (!(s >= 1.0 / kTimerHz - 1e-9) || !(s <= kTimerMaxSeconds)) return -1;
  double t = s * kTimerHz - 1e-6;
  int64_t n = (int64_t)t;
  if ((double)n < t) n++;
  return n < 1 ? 1 : n;
}

// A free slot (TK_FREE), or -1. Dead slots are not free until their reference is released.
static inline int timers_free_slot(TimerSet& s) {
  while (s.free_from < s.cap && s.t[s.free_from].kind != TK_FREE) s.free_from++;
  return s.free_from < s.cap ? s.free_from : -1;
}
// Slot i is free again
static inline void timer_free(TimerSet& s, int i) {
  s.t[i] = {};
  if (i < s.free_from) s.free_from = i;
}
// ... or a new one behind the others, counted in the mod's 16 MB; -1: kMaxTimers of them, or the memory is out
static inline int timers_new_slot(TimerSet& s, ModMem& m) {
  int i = timers_free_slot(s);
  if (i >= 0) return i;
  int before = s.cap;
  if (before >= kMaxTimers || before > INT32_MAX / 2) return -1;
  size_t old = mem_list_bytes(sizeof(Timer), before, kFreeTimers);   // (array_room: 16, then twice as many)
  size_t now = mem_list_bytes(sizeof(Timer), before ? before * 2 : 16, kFreeTimers);
  if ((now > old && !mem_list_room(m, now - old)) || !array_room(s.t, s.cap, before + 1)) return -1;
  mem_book(m, old, now, false);
  return s.free_from = before;
}

static inline int timers_find(const TimerSet& s, uint32_t id) {
  if (!id) return -1;
  for (int i = 0; i < s.cap; i++)
    if (s.t[i].kind != TK_FREE && !s.t[i].dead && s.t[i].id == id) return i;
  return -1;
}
// The timer in slot i while it is still that one (ids are not used again)
static inline bool timer_is(const TimerSet& s, int i, uint32_t id) {
  return s.t[i].kind != TK_FREE && !s.t[i].dead && s.t[i].id == id;
}

// Marks a timer dead (Lua: its reference waits for a release) or frees it (WASM)
static inline void timer_kill(TimerSet& s, int i) {
  Timer& t = s.t[i];
  if (t.kind == TK_FREE || t.dead) return;
  if (t.pending) {
    t.pending = false;
    s.npending--;
  }
  if (t.kind == TK_WASM) {
    timer_free(s, i);
    return;
  }
  t.dead = true;
  s.ndead++;
}

// The outermost Lua entry ended (lm_call): its pending timers are kept (ok) or discarded (a stop)
static inline void timers_settle(TimerSet& s, bool ok) {
  if (!s.npending) return;
  for (int i = 0; i < s.cap && s.npending; i++) {
    Timer& t = s.t[i];
    if (!t.pending) continue;
    if (ok) {
      t.pending = false;
      s.npending--;
    } else {
      timer_kill(s, i);
    }
  }
}

// The stage ended (or a new one starts): the timers made outside the load go
static inline void timers_stage_clear(TimerSet& s) {
  for (int i = 0; i < s.cap; i++)
    if (s.t[i].kind != TK_FREE && s.t[i].stage) timer_kill(s, i);
}

}  // namespace bh
