// bh_modlock.h: one recursive lock per mod (spec v0.5, v0.6 A, v0.8-v0.12). Every handler of a mod runs under its
// lock on whatever worker fires the event. Rules:
//   - a worker runs handlers of at most one mod at a time: asking for another mod's while holding one answers OTHER (that mod gives
//     its declared answer and its handler is queued, v0.7 E);
//   - re-entry on the same thread is allowed to depth 4;
//   - a collision query keeps the locks of every mod that may answer in it (bh_hitlocks.h): taken by tries only, each
//     only when it was free; its handlers re-enter them (depth and held_mod count from there);
//   - waits are bounded by the hook's class: a handler whose answer a hit needs (hurt, attack, mastery, mp_gain) 4 ms
//     in total per worker and frame (g_answer_wait_ms), 2 ms elsewhere, and inside the
//     owner's own update up to 50 ms in total per update (v0.10/v0.12); a script enemy's think waits its turn, up to
//     50 ms (WAIT_THINK, bh_enemyscript.h: the enemies of one kind share a script and think on several workers);
//     while this worker holds a game critical section
//     or the collision lock, or runs a collision query, only a try-lock is made (v0.6 A, v0.9).
// No dynamic initialisation (a zeroed ModLock is free). Waits spin briefly, then yield.
#pragma once
#include <windows.h>
#include <atomic>
#include <intrin.h>
#include "bh_clock.h"
#include "bh_thread.h"

namespace bh {

enum WaitClass { WAIT_HIT = 0, WAIT_OTHER = 1, WAIT_OWNER_UPDATE = 2, WAIT_TRY = 3, WAIT_THINK = 4, WAIT_ANSWER = 5 };
enum LockResult { LOCK_OK = 0, LOCK_BUSY, LOCK_DEPTH, LOCK_OTHER };

struct ModLock {
  std::atomic<DWORD> owner;   // thread id, 0 = free
  int depth;                  // touched only by the owner
  bool kept;                  // held for a collision query, below its handlers (owner only)
  ModLock* next_kept;         // the worker's next kept lock (owner only)
};

static const int kMaxModDepth = 4;
static const double kWaitHitMs = 0.25, kWaitOtherMs = 2.0, kWaitUpdateTotalMs = 50.0, kWaitThinkMs = 50.0;
// A worker's waits for answers in one frame, together: half a frame at 120 FPS. Handlers were busy 0.66 ms on average and
// 1.04 ms at most in a logged game (run charbuild_fields_20261220-042258). Not const: test_bh_query measures others
static double g_answer_wait_ms = 4.0;
static std::atomic<uint32_t> g_wait_frame{1};   // (the stage's frame mark moves it: ev_frame_mark)

// What is left of this worker's waits for answers in this frame
static double answer_left_ms(ThreadState* t) {
  const uint32_t f = g_wait_frame.load(std::memory_order_relaxed);
  if (t->answer_frame != f) t->answer_frame = f, t->answer_wait_ms = 0;
  return g_answer_wait_ms - t->answer_wait_ms;
}

// How long this worker may wait right now for a hook of class c
static double wait_budget_ms(ThreadState* t, WaitClass c) {
  if (t->broken || t->collision_lock > 0 || t->query > 0 || c == WAIT_TRY) return 0;   // (game critical sections: not counted,
                                                                       //  spec "Native critical sections")
  if (c == WAIT_HIT) return kWaitHitMs;
  if (c == WAIT_THINK) return kWaitThinkMs;
  if (c == WAIT_ANSWER) return answer_left_ms(t);
  if (c == WAIT_OWNER_UPDATE && t->in_owner_update) {
    double left = kWaitUpdateTotalMs - t->update_wait_ms;
    return left > 0 ? left : 0;
  }
  return kWaitOtherMs;
}

// Takes mod m's lock (self: the Mod it belongs to, recorded as this worker's held mod)
static LockResult modlock_acquire(ModLock& k, Mod* self, WaitClass c) {
  ThreadState* t = ts();
  DWORD me = GetCurrentThreadId();
  if (k.owner.load(std::memory_order_acquire) == me) {
    if (k.depth - (k.kept ? 1 : 0) >= kMaxModDepth) return LOCK_DEPTH;
    if (k.kept && k.depth == 1) {   // (kept for the query, no handler of it runs yet)
      if (t->held_mod && t->held_mod != self) return LOCK_OTHER;
      t->held_mod = self;
    }
    k.depth++;
    return LOCK_OK;
  }
  if (t->held_mod && t->held_mod != self) return LOCK_OTHER;
  DWORD free_ = 0;
  if (k.owner.compare_exchange_strong(free_, me, std::memory_order_acquire)) {
    k.depth = 1;
    t->held_mod = self;
    return LOCK_OK;
  }
  double budget = wait_budget_ms(t, c);
  if (budget <= 0) return LOCK_BUSY;
  int64_t q0 = qpc_now();
  int64_t end = q0 + (int64_t)(budget * g_clock.qpc_per_ms);
  LockResult r = LOCK_BUSY;
  for (int spin = 0;; spin++) {
    if (k.owner.load(std::memory_order_relaxed) == 0) {
      free_ = 0;
      if (k.owner.compare_exchange_weak(free_, me, std::memory_order_acquire)) {
        k.depth = 1;
        t->held_mod = self;
        r = LOCK_OK;
        break;
      }
    }
    if (qpc_now() >= end) break;
    if (spin < 64)
      _mm_pause();
    else
      SwitchToThread();
  }
  if (c == WAIT_OWNER_UPDATE && t->in_owner_update) t->update_wait_ms += qpc_to_ms(qpc_now() - q0);
  if (c == WAIT_ANSWER) t->answer_wait_ms += qpc_to_ms(qpc_now() - q0);
  return r;
}

static void modlock_release(ModLock& k) {
  if (--k.depth > (k.kept ? 1 : 0)) return;
  ThreadState* t = ts();
  t->held_mod = nullptr;
  if (k.kept) return;   // (the query's: modlock_give_back)
  k.owner.store(0, std::memory_order_release);
}

// Keeps k for this worker's collision query if it is free: one try. true: this worker has it (kept now or before, or a
// handler of it runs here: that one stays the handler's)
static bool modlock_keep(ModLock& k, ThreadState* t) {
  const DWORD me = GetCurrentThreadId();
  DWORD free_ = 0;
  if (k.owner.load(std::memory_order_relaxed) == me) return true;
  if (!k.owner.compare_exchange_strong(free_, me, std::memory_order_acquire)) return false;
  k.depth = 1, k.kept = true;
  k.next_kept = t->kept;
  t->kept = &k;
  return true;
}
// Every kept lock is free again (no handler runs here any more)
static void modlock_give_back(ThreadState* t) {
  while (ModLock* k = t->kept) {
    t->kept = k->next_kept;
    k->next_kept = nullptr, k->kept = false, k->depth = 0;
    k->owner.store(0, std::memory_order_release);
  }
}

static bool modlock_held_here(const ModLock& k) {
  return k.owner.load(std::memory_order_acquire) == GetCurrentThreadId();
}

}  // namespace bh
