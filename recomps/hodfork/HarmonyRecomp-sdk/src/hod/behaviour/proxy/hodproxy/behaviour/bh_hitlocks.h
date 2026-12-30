// bh_hitlocks.h: a hit always gets its handlers' answers (B-fork-hurt-handler-skipped-when-busy). A hit is worked out
// inside the game's collision query 823C5098, where a mod's lock may only be tried: with another worker in any handler
// of that mod, its hurt / mp_gain / mastery handler was skipped for that hit. So the locks are taken BEFORE the query,
// outside every lock, and only when it is going to touch something:
// (A weapon's or shot's own query asks no handler: no look, features.h behaviour_query_of_collider.)
//   1. look: the same query with mask bit 0x40000000, the game's own way to ask without telling the two objects. OpenHoD's
//      look goes past attacks that touch but can't hit this object again yet (features.h behaviour_look_pass), as the query
//      itself will; nothing but those touching: the query runs without any lock, since no handler will be asked
//      (B-fork-hit-look-waits-in-repeat-window: each frame of a lasting contact waited, and used the allowance up);
//   2. keep the locks of the mods that hear those events (tries only). One busy: all go back, this worker waits for that
//      one with nothing held, keeps it and tries the others again;
//   3. the query itself: its handlers re-enter the kept locks. Then the locks go back.
// Order: mod locks, then the collision lock; under the collision lock nobody waits for a mod lock, so no cycle.
// The waits of a worker share one allowance a frame (bh_modlock.h g_answer_wait_ms); used up, the query runs as it is and a
// busy mod's handler is skipped, which the log says with the mod's name.
#pragma once
#include "bh_loader.h"
#include "bh_repeat.h"

namespace bh {

static const uint8_t kQueryEvents[] = {EV_HURT, EV_MP_GAIN, EV_MASTERY};
static std::atomic<uint32_t> g_query_waits{0};    // (queries that waited for a busy mod: tests, measures)
static std::atomic<uint32_t> g_query_misses{0};   // (queries that ran without a busy mod's lock)
// (HOD_BH_TIMING, bh_tiertime.h: what the looks cost; found: queries that touched something)
static std::atomic<uint32_t> g_look_n{0}, g_look_found{0}, g_look_repeat{0};   // (repeat: only attacks passed over)
static std::atomic<int64_t> g_look_qpc{0}, g_look_wait_qpc{0};

// Whether a mod that is on hears any of them
static bool query_heard() {
  for (uint8_t ev : kQueryEvents)
    for (int i = heard_next(ev, -1); i >= 0; i = heard_next(ev, i))
      if (!g_mods[i]->mod.off.load(std::memory_order_relaxed)) return true;
  return false;
}
// Keeps every lock the query may need; the first mod that is busy, or null: all kept
static LoadedMod* query_try_all(ThreadState* t) {
  for (uint8_t ev : kQueryEvents)
    for (int i = heard_next(ev, -1); i >= 0; i = heard_next(ev, i)) {
      LoadedMod* m = g_mods[i];
      if (!m->mod.off.load(std::memory_order_relaxed) && !modlock_keep(m->mod.lock, t)) return m;
    }
  return nullptr;
}
// Waits for m alone and keeps it (or m went off: nothing kept). false: not before `end`
static bool query_wait(ThreadState* t, LoadedMod* m, int64_t end) {
  for (int spin = 0; !m->mod.off.load(std::memory_order_relaxed) && !modlock_keep(m->mod.lock, t); spin++) {
    if (qpc_now() >= end) return false;
    if (spin < 64) _mm_pause();
    else SwitchToThread();
  }
  return qpc_now() < end;
}
static void query_missed(LoadedMod* m) {
  const uint32_t n = g_query_misses.fetch_add(1, std::memory_order_relaxed) + 1;
  if ((n > 8 && (n & (n - 1))) || !m->mod.sink) return;   // (the first 8, then every power of two)
  char line[200];
  snprintf(line, sizeof line, "behaviour: %s was busy too long at a hit: its hurt, mp_gain and mastery handlers may be "
           "missing for it (%u so far this start)", m->mod.id, n);
  m->mod.sink(line);
}

// HOD_BH_TIMING's line for the queries of the last `frames` frames; the counters start again
static void query_report(uint32_t frames, void (*sink)(const char*)) {
  const uint32_t n = g_look_n.exchange(0), found = g_look_found.exchange(0), repeat = g_look_repeat.exchange(0);
  const double ms = qpc_to_ms(g_look_qpc.exchange(0)), lock_ms = qpc_to_ms(g_look_wait_qpc.exchange(0));
  if (!sink || !frames) return;
  char line[300];
  snprintf(line, sizeof line, "timing: collision looks: %.1f a frame, %.2f of them touched; %.4f ms a frame for the looks, "
           "%.4f ms for the locks (all workers together); %u waited, %u gave up since the start; %.2f a frame touched only attacks that can't hit again yet", (double)n / frames,
           (double)found / frames, ms / frames, lock_ms / frames, g_query_waits.load(), g_query_misses.load(),
           (double)repeat / frames);
  sink(line);
}

// One collision query. look(): the query that tells nobody, whether it found something that can hit (the caller's
// registers and result as before when it did, or when t->look_passed says it passed something over); run(): the query
template <class Look, class Run>
static void query_run(Look look, Run run) {
  ThreadState* t = ts();
  if (t->broken) return run();
  struct Scope {
    ThreadState* t;
    explicit Scope(ThreadState* x) : t(x) { t->query++; }
    ~Scope() {
      if (--t->query == 0) modlock_give_back(t);
    }
  } scope(t);
  if (t->query > 1 || t->held_mod || t->collision_lock > 0) return run();   // (inside another query, a handler or the
                                                                             //  collision lock: no wait there)
  const bool timed = g_timing_every != 0;
  const int64_t q0 = timed ? qpc_now() : 0;
  t->look_passed = false;
  t->looking = true;
  const bool found = look();
  t->looking = false;
  const int64_t q1 = timed ? qpc_now() : 0;
  if (timed) {
    g_look_n.fetch_add(1, std::memory_order_relaxed);
    if (found) g_look_found.fetch_add(1, std::memory_order_relaxed);
    if (!found && t->look_passed) g_look_repeat.fetch_add(1, std::memory_order_relaxed);
    g_look_qpc.fetch_add(q1 - q0, std::memory_order_relaxed);
  }
  // (only passed over: the game's own refusal has its side effects, so the query still runs, without the locks)
  if (!found) return t->look_passed ? run() : void();   // (nothing touched, nobody to tell: that is the query's answer)
  if (LoadedMod* busy = query_try_all(t)) {
    // (all rounds together stay within what is left of the frame's allowance, so they end)
    const int64_t w0 = qpc_now(), end = w0 + (int64_t)(answer_left_ms(t) * g_clock.qpc_per_ms);
    do {
      modlock_give_back(t);
      if (!query_wait(t, busy, end)) {
        modlock_give_back(t);
        query_missed(busy);
        break;
      }
      busy = query_try_all(t);
    } while (busy);
    t->answer_wait_ms += qpc_to_ms(qpc_now() - w0);
    g_query_waits.fetch_add(1, std::memory_order_relaxed);
  }
  if (timed) g_look_wait_qpc.fetch_add(qpc_now() - q1, std::memory_order_relaxed);
  run();
}

}  // namespace bh
