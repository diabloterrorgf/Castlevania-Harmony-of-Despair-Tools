// srwwait.h: bounded waits on the proxy's SRW locks that are held across game calls (bounded waits plan,
// work/proxy_followups_1206/BOUNDED_WAITS_PLAN.md; why: work/collision_lock_1206/FINDINGS.md §4.1). A lock held across a
// game call could, through an indirect call nobody has resolved, be wanted by a thread that holds a game critical
// section the holder's game call needs: a plain acquire would then hang the game. These waits give up after a budget,
// and each site does something safe instead (draw a frame without the mod's art, queue a voice bank in the game's own
// language, skip one roster tick), so no such cycle can hang. No timeout is expected in normal play: a log line here
// means a holder was stuck (or the indirect-call case is real) and is worth reporting.
// Needs <windows.h> and a logf(const char*, ...) declared before it (hodproxy.cpp's; the tests define their own).
// No thread_local and no dynamic initialisation (constant-initialised statics only: safe before the CRT's own init).
#pragma once

#include <cstdint>

namespace srwwait {

// Budgets: a frame is 16.7 ms, so one skipped frame of mod art or text is invisible; roster and network paths are rare
// (not per frame) and get more. Never 0 (a plain try): a normal holder (an art load, a bank queue) takes a few ms.
constexpr double kDrawMs = 20.0;
constexpr double kRosterMs = 50.0;

// One lock's (or one site group's) waits: its log name, budget and the timeouts so far
struct Wait {
  const char* name;
  double ms;
  volatile LONG timeouts;
};

// the lock (shared or exclusive) if this thread gets it within w.ms. Spins, then yields (as hubcore::lock_for), with a
// QPC deadline. true: held (release as usual). false: another thread kept it that long; counted and logged (the first
// 8, then every 1000th), skip: what the caller does instead (for the log line)
static bool srw_for(SRWLOCK* l, bool shared, Wait& w, const char* skip) {
  if (shared ? TryAcquireSRWLockShared(l) : TryAcquireSRWLockExclusive(l)) return true;
  LARGE_INTEGER f, t0, t;
  QueryPerformanceFrequency(&f);
  QueryPerformanceCounter(&t0);
  const LONGLONG end = t0.QuadPart + (LONGLONG)(w.ms * (double)f.QuadPart / 1000.0);
  for (int spin = 0;; spin++) {
    if (shared ? TryAcquireSRWLockShared(l) : TryAcquireSRWLockExclusive(l)) return true;
    QueryPerformanceCounter(&t);
    if (t.QuadPart >= end) break;
    if (spin < 64) YieldProcessor();
    else SwitchToThread();
  }
  LONG n = InterlockedIncrement(&w.timeouts);
  if (n <= 8 || n % 1000 == 0)
    logf("%s: the lock was held %.0f ms by another thread (this thread %lu): %s (timeout %ld)", w.name, w.ms,
         (unsigned long)GetCurrentThreadId(), skip, (long)n);
  return false;
}

}  // namespace srwwait
