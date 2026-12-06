// bh_modlock.h: one recursive lock per mod (spec v0.5, v0.6 A, v0.8-v0.12). Every handler of a mod runs under its
// lock on whatever worker fires the event. Rules:
//   - a worker holds at most one mod's lock: asking for another mod's while holding one answers OTHER (that mod gives
//     its declared answer and its handler is queued, v0.7 E);
//   - re-entry on the same thread is allowed to depth 4;
//   - waits are bounded by the hook's class: 0.25 ms on enemy/collider/hit paths, 2 ms elsewhere, and inside the
//     owner's own update up to 50 ms in total per update (v0.10/v0.12); while this worker holds a game critical section
//     or the collision lock only a try-lock is made (v0.6 A, v0.9).
// No dynamic initialisation (a zeroed ModLock is free). Waits spin briefly, then yield.
#pragma once
#include <windows.h>
#include <atomic>
#include <intrin.h>
#include "bh_clock.h"
#include "bh_thread.h"

namespace bh {

enum WaitClass { WAIT_HIT = 0, WAIT_OTHER = 1, WAIT_OWNER_UPDATE = 2, WAIT_TRY = 3 };
enum LockResult { LOCK_OK = 0, LOCK_BUSY, LOCK_DEPTH, LOCK_OTHER };

struct ModLock {
  std::atomic<DWORD> owner;   // thread id, 0 = free
  int depth;                  // touched only by the owner
};

static const int kMaxModDepth = 4;
static const double kWaitHitMs = 0.25, kWaitOtherMs = 2.0, kWaitUpdateTotalMs = 50.0;

// How long this worker may wait right now for a hook of class c
static double wait_budget_ms(ThreadState* t, WaitClass c) {
  if (t->broken || t->collision_lock > 0 || c == WAIT_TRY) return 0;   // (game critical sections: not counted,
                                                                       //  spec "Native critical sections")
  if (c == WAIT_HIT) return kWaitHitMs;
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
    if (k.depth >= kMaxModDepth) return LOCK_DEPTH;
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
  return r;
}

static void modlock_release(ModLock& k) {
  if (--k.depth > 0) return;
  ThreadState* t = ts();
  t->held_mod = nullptr;
  k.owner.store(0, std::memory_order_release);
}

static bool modlock_held_here(const ModLock& k) {
  return k.owner.load(std::memory_order_acquire) == GetCurrentThreadId();
}

}  // namespace bh
