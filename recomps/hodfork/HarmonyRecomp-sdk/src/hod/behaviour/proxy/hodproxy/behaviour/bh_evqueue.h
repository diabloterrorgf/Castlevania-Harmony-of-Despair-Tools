// bh_evqueue.h: a queue of events that grows, pushed from any worker and drained in parts by one thread at a time
// (T-recomp-fork-nolimit-script-tables, OPENHOD_LIMITS.md 6.2 no. 6). Used for the object events (bh_objects.h) and, in
// OpenHoD, the level events (src/hod/behaviour/bh_levelevents.h).
//
// Before: fixed arrays (1,024 object events, 256 level events) between two drains; a full queue dropped the newest. Now:
//   - push copies the event behind the others under the queue's own lock (a leaf lock: nothing else is taken under it),
//     growing the buffer when it is full (realloc, so the bound is memory; an event that finds no memory is counted in
//     `dropped`, as a full queue was);
//   - take hands the drainer every pushed event behind those it has not run yet, in order: by swapping the two
//     buffers when it has run them all (the common case: no copy), else by appending;
//   - next gives the drainer one event at a time; the drainer stops when the frame's script budget is spent and runs the
//     rest at its next drain, so no event is lost and a burst of thousands is spread over frames;
//   - clear (a stage's end) drops what was pushed and, at the drainer's next take, what it had not run yet.
// Threads: push and clear from any thread; take and next only by the drainer, which its caller's lock makes one at a
// time (the engine's g_global_lk). The drainer's buffer is never touched by push, so an event from next stays good
// while handlers push new ones.
#pragma once
#include <windows.h>
#include <cstdint>
#include <cstdlib>
#include <cstring>

namespace bh {

template <class T>  // (trivially copyable)
struct EvQueue {
  SRWLOCK lk = SRWLOCK_INIT;
  T* in = nullptr;   // pushed, not taken yet (under lk)
  uint32_t n_in = 0, cap_in = 0;
  uint32_t gen = 0;   // clears so far (under lk)
  uint32_t rest = 0;  // what the drainer left at its last settle (under lk)
  T* out = nullptr;   // taken: the drainer's (out[at..n_out) not run yet)
  uint32_t n_out = 0, cap_out = 0, at = 0, seen_gen = 0;
  volatile LONG dropped = 0;   // events that found no memory

  static bool fit(T*& buf, uint32_t& cap, uint64_t need) {
    if (need <= cap) return true;
    uint64_t c = cap ? cap : 256;
    while (c < need) c *= 2;
    if (c > 0xFFFFFFFFull / sizeof(T) || c > 0xFFFFFFFFull) return false;
    T* n = static_cast<T*>(realloc(buf, (size_t)c * sizeof(T)));
    if (!n) return false;
    buf = n, cap = (uint32_t)c;
    return true;
  }
  bool push(const T& e) {
    AcquireSRWLockExclusive(&lk);
    bool ok = fit(in, cap_in, (uint64_t)n_in + 1);
    if (ok) in[n_in++] = e;
    ReleaseSRWLockExclusive(&lk);
    if (!ok) InterlockedIncrement(&dropped);
    return ok;
  }
  // (the drainer) every pushed event behind the ones not run yet; returns how many of those it still had (they come
  // first from next)
  uint32_t take() {
    AcquireSRWLockExclusive(&lk);
    if (seen_gen != gen) seen_gen = gen, n_out = at = 0;   // (a clear since the last take: the old stage's rest goes)
    const uint32_t carried = n_out - at;
    if (at == n_out) {   // (all run: the buffers trade places)
      T* t = out;
      uint32_t c = cap_out;
      out = in, cap_out = cap_in, n_out = n_in;
      in = t, cap_in = c, n_in = 0, at = 0;
    } else if (n_in) {
      uint32_t rest = n_out - at;
      if (at) memmove(out, out + at, (size_t)rest * sizeof(T));
      n_out = rest, at = 0;
      if (fit(out, cap_out, (uint64_t)rest + n_in)) {   // (else they stay pushed: taken at a later drain)
        memcpy(out + rest, in, (size_t)n_in * sizeof(T));
        n_out += n_in, n_in = 0;
      }
    }
    ReleaseSRWLockExclusive(&lk);
    return carried;
  }
  // (the drainer) the next event not run yet, or nullptr
  const T* next() { return at < n_out ? &out[at++] : nullptr; }
  uint32_t left() const { return n_out - at; }   // (the drainer)
  // (the drainer, at the end of a drain) publishes what it left, for any()
  void settle() {
    AcquireSRWLockExclusive(&lk);
    rest = seen_gen == gen ? n_out - at : 0;
    ReleaseSRWLockExclusive(&lk);
  }
  // (any thread) whether a drain has anything to run: pushed events, or a rest the drainer left
  bool any() {
    AcquireSRWLockShared(&lk);
    bool r = n_in || rest;
    ReleaseSRWLockShared(&lk);
    return r;
  }
  // (any thread) pushed events, and the drainer's rest at its next take, are dropped
  void clear() {
    AcquireSRWLockExclusive(&lk);
    n_in = 0, rest = 0;
    gen++;
    ReleaseSRWLockExclusive(&lk);
  }
  uint32_t queued() {   // (any thread; tests) pushed and not yet taken
    AcquireSRWLockShared(&lk);
    uint32_t n = n_in;
    ReleaseSRWLockShared(&lk);
    return n;
  }
};

}  // namespace bh
