// hubcore.h: handlers several ported features share (hub builds, -DHOD_FEATURE_HUB=1, only). A feature that
// registers its own collision areas from a player update (Shield Rod, later Familiars) lists these in features.h; the
// hub runs a handler two features list once (hub.h add_handler).
//   - the collision lock: DanaCrysalis's core hub serialises shape registration 823C4C40 and the collision list
//     traversal 823C5098 with one recursive lock (core/runtime/hod_overrides.cpp), because the features register
//     areas from the owner update while other game threads walk the lists. Chain order 90: innermost on 823C4C40, so
//     a feature's handler with a lower order runs outside the lock and one with a higher order inside it;
//   - the request guard: 823C4EC8 (collision filtering) with an argument that is not a guest object (a stale list
//     entry) returns 0 instead of reading it (Dana: "a Medusa Shield cast faulted on candidate 0x21").
// Lock order: a feature's own state lock first, then this one (inside it only a leaf lock that calls nothing). As in
// Dana's hub, this rests on what runs under it: 823C4C40 and 823C5098 call shape methods, alloc/free and 823C4EC8, none
// of the hooks that take a state lock (collider methods, damage, stat getters). Not proven deadlock-free (release
// review, 2026-11-25): 823C5098 also calls the owning entity's virtual method (vtable +0x28, events 1/2, near
// 0x823C5470 / 0x823C54F0) under the lock, so game code runs inside it; and 82388720 calls 823C5098 holding a game
// critical section (obj+0xB0, entered at 0x82388AB4 when obj+0xCC is set). A callback taking such a section while
// another thread holds it in 82388720 would deadlock; none was found, and Dana's core runs this lock for every mod.
// Since 2026-11-30 (COLLISION_LOCK_ANALYSIS.md §6) the wait for this lock itself is bounded (collision_locked: 20 ms,
// then the fallback lock), so no cycle through it can hang the game. The state locks taken inside it are plain SRW
// acquires, safe only because each is a leaf (memory only, no game call, no other lock: work/collision_lock_1206/
// FINDINGS.md 2026-12-06). A lock taken inside it must stay a leaf, or be a try or bounded wait (lock_for is here for
// one that isn't). The four SRW locks held across game calls (art, voice language, roster, mcost) are bounded waits
// since 2026-12-06 (srwwait.h), except the roster's table build and save sites, which run with no game section held.
#pragma once

#include "sehmem.h"    // (HOD_MEM_TRY / HOD_MEM_FAULT: guest memory that may not be there)
#include "srwwait.h"   // (bounded waits on the SRW locks held across game calls: art, voice language, roster, mcost)

namespace hubcore {

// A recursive lock over an SRW lock (no dynamic initialisation: safe to use from the first game call)
struct RLock {
  SRWLOCK l;
  volatile DWORD owner;
  int depth;
};
static void lock(RLock& k) {
  DWORD me = GetCurrentThreadId();
  if (k.owner == me) {
    k.depth++;
    return;
  }
  AcquireSRWLockExclusive(&k.l);
  k.owner = me;
  k.depth = 1;
}
static void unlock(RLock& k) {
  if (--k.depth) return;
  k.owner = 0;
  ReleaseSRWLockExclusive(&k.l);
}
struct Guard {
  RLock& k;
  explicit Guard(RLock& x) : k(x) { lock(k); }
  ~Guard() { unlock(k); }
};

// the lock if it is free (or already this thread's): false when another thread holds it
static bool try_lock(RLock& k) {
  DWORD me = GetCurrentThreadId();
  if (k.owner == me) {
    k.depth++;
    return true;
  }
  if (!TryAcquireSRWLockExclusive(&k.l)) return false;
  k.owner = me;
  k.depth = 1;
  return true;
}
// the lock if this thread gets it within ms (or already holds it): false when another thread kept it that long. Spins,
// then yields. For a handler that may run inside the collision lock and must never wait unbounded
// (docs/research/proxy_notes/COLLISION_LOCK_ANALYSIS.md); on true, release with unlock()
static bool lock_for(RLock& k, double ms) {
  if (try_lock(k)) return true;
  LARGE_INTEGER f, t0, t;
  QueryPerformanceFrequency(&f);
  QueryPerformanceCounter(&t0);
  const LONGLONG end = t0.QuadPart + (LONGLONG)(ms * (double)f.QuadPart / 1000.0);
  for (int spin = 0;; spin++) {
    if (try_lock(k)) return true;
    QueryPerformanceCounter(&t);
    if (t.QuadPart >= end) return false;
    if (spin < 64) YieldProcessor();
    else SwitchToThread();
  }
}

// Guest memory, read and written raw under SEH (Shield Rod, Familiars): a spell makes hundreds of colliders a frame and
// every one walks the owner states, so a VirtualQuery per access (gok) would cost milliseconds. An address the game has not committed reads
// as 0 and is not written. (noinline: clang's SEH without -fasync-exceptions catches a fault only across a call, so
// the access itself must be a call inside the __try; collshapes.h does the same.)
__declspec(noinline) static uint32_t raw_ld32(const uint8_t* p) { return *(const volatile uint32_t*)p; }
__declspec(noinline) static uint16_t raw_ld16(const uint8_t* p) { return *(const volatile uint16_t*)p; }
__declspec(noinline) static uint8_t raw_ld8(const uint8_t* p) { return *(const volatile uint8_t*)p; }
__declspec(noinline) static void raw_st32(uint8_t* p, uint32_t v) { *(volatile uint32_t*)p = v; }
__declspec(noinline) static void raw_st16(uint8_t* p, uint16_t v) { *(volatile uint16_t*)p = v; }
__declspec(noinline) static void raw_st8(uint8_t* p, uint8_t v) { *(volatile uint8_t*)p = v; }
// addresses never touched: the first 64 KB (no-access in this runtime: a null pointer plus an offset) and
// 0x7F000000-0x7FFFFFFF (no allocator returns it: the GPU and XMA register windows, where a 32-bit access is emulated
// as a register access rather than caught, and a write-back alias of physical memory), n bytes from a
static bool off_limits(uint32_t a, uint32_t n) {
  uint64_t end = (uint64_t)a + n;
  return a < 0x10000u || end > 0x100000000ull || (end > 0x7F000000ull && a < 0x80000000u);
}
// true when the 4 bytes at a can be read (one SEH read): for a block a feature is about to walk, so a bad pointer costs
// one caught fault, not one per access (every caught fault also goes through the runtime's own handlers)
static bool readable4(uint8_t* b, uint32_t a) {
  if (off_limits(a, 4)) return false;
  HOD_MEM_TRY(b + a, 4) {
    (void)raw_ld32(b + a);
  } HOD_MEM_FAULT {
    return false;
  }
  return true;
}
// n bytes (at most 4096: two pages at most) readable from a: its first and last 4 bytes probed (one SEH read each),
// in place of a VirtualQuery for a block a handler is about to walk with the helpers below
static bool block_ok(uint8_t* b, uint32_t a, uint32_t n) {
  return n >= 4 && n <= 4096 && !off_limits(a, n) && readable4(b, a) && readable4(b, a + n - 4);
}
// n bytes of guest memory copied (a sprite instance), under SEH: false when the source or the destination faults
__declspec(noinline) static void raw_copy(uint8_t* d, const uint8_t* s, uint32_t n) {
  if (!(((uintptr_t)d | (uintptr_t)s | n) & 3)) {   // (aligned: whole words, as memcpy copies a field another thread writes)
    for (uint32_t i = 0; i < n; i += 4) *(volatile uint32_t*)(d + i) = *(const volatile uint32_t*)(s + i);
    return;
  }
  for (uint32_t i = 0; i < n; i++) ((volatile uint8_t*)d)[i] = ((const volatile uint8_t*)s)[i];
}
static bool gcopy(uint8_t* b, uint32_t dst, uint32_t src, uint32_t n) {
  if (off_limits(dst, n) || off_limits(src, n)) return false;
  HOD_MEM_TRY2(b + dst, b + src, n) {
    raw_copy(b + dst, b + src, n);
  } HOD_MEM_FAULT {
    return false;
  }
  return true;
}
// n bytes of guest memory read into the host's own (as they lie there: big-endian), under SEH: false when they fault
static bool gread(uint8_t* b, void* dst, uint32_t a, uint32_t n) {
  if (off_limits(a, n)) return false;
  HOD_MEM_TRY(b + a, n) {
    raw_copy((uint8_t*)dst, b + a, n);
  } HOD_MEM_FAULT {
    return false;
  }
  return true;
}
// n bytes of guest memory zeroed, under SEH: false when it faults
__declspec(noinline) static void raw_zero(uint8_t* d, uint32_t n) {
  if (!(((uintptr_t)d | n) & 3)) {
    for (uint32_t i = 0; i < n; i += 4) *(volatile uint32_t*)(d + i) = 0;
    return;
  }
  for (uint32_t i = 0; i < n; i++) ((volatile uint8_t*)d)[i] = 0;
}
static bool gzero(uint8_t* b, uint32_t a, uint32_t n) {
  if (off_limits(a, n)) return false;
  HOD_MEM_TRY(b + a, n) {
    raw_zero(b + a, n);
  } HOD_MEM_FAULT {
    return false;
  }
  return true;
}
static uint32_t rd(uint8_t* b, uint32_t a) {
  uint32_t v = 0;
  if (off_limits(a, 4)) return 0;
  HOD_MEM_TRY(b + a, 4) {
    v = raw_ld32(b + a);
  } HOD_MEM_FAULT {
    v = 0;
  }
  return _byteswap_ulong(v);
}
static uint16_t rd16(uint8_t* b, uint32_t a) {
  uint16_t v = 0;
  if (off_limits(a, 2)) return 0;
  HOD_MEM_TRY(b + a, 2) {
    v = raw_ld16(b + a);
  } HOD_MEM_FAULT {
    v = 0;
  }
  return _byteswap_ushort(v);
}
static uint8_t rd8(uint8_t* b, uint32_t a) {
  uint8_t v = 0;
  if (off_limits(a, 1)) return 0;
  HOD_MEM_TRY(b + a, 1) {
    v = raw_ld8(b + a);
  } HOD_MEM_FAULT {
    v = 0;
  }
  return v;
}
static void wr(uint8_t* b, uint32_t a, uint32_t v) {
  if (off_limits(a, 4)) return;
  HOD_MEM_TRY(b + a, 4) {
    raw_st32(b + a, _byteswap_ulong(v));
  } HOD_MEM_FAULT {
  }
}
static void wr16(uint8_t* b, uint32_t a, uint16_t v) {
  if (off_limits(a, 2)) return;
  HOD_MEM_TRY(b + a, 2) {
    raw_st16(b + a, _byteswap_ushort(v));
  } HOD_MEM_FAULT {
  }
}
static void wr8(uint8_t* b, uint32_t a, uint8_t v) {
  if (off_limits(a, 1)) return;
  HOD_MEM_TRY(b + a, 1) {
    raw_st8(b + a, v);
  } HOD_MEM_FAULT {
  }
}
// A word inside a loaded module's image (a vtable entry the proxy points at a thunk): the runtime maps those pages
// READ-ONLY, so wr above faults there and swallows it (runner 7, 2026-12-01: the host setState word never changed;
// old protect 2 = PAGE_READONLY). The page is asked first (VirtualQuery): a writable page takes a plain store; any
// other committed page is made writable for this one store (execute kept if the page had it) and its protection put
// back. Never a store that faults: the game's vectored crash logger writes a crash_*.txt for every first-chance access
// violation, even one wr swallows (r12's diagnosis 2026-12-01: three such reports per host start, "AV at
// dxgi+0x20E10", from the earlier try-plain-first). True when the word reads v afterwards; the caller logs the outcome.
// (Only for the rare words a set-up or a check changes: a VirtualQuery, and two VirtualProtect calls on a read-only page.)
static bool wr_image(uint8_t* b, uint32_t a, uint32_t v) {
  if ((a & 3) || off_limits(a, 4)) return false;
  static SRWLOCK lk = SRWLOCK_INIT;   // (two threads on one page: neither puts the protection back under the other's store)
  void* p = b + a;
  MEMORY_BASIC_INFORMATION mi = {};
  AcquireSRWLockExclusive(&lk);
  bool ok = false;
  if (VirtualQuery(p, &mi, sizeof mi) && mi.State == MEM_COMMIT && !(mi.Protect & (PAGE_GUARD | PAGE_NOACCESS))) {
    const DWORD writable = PAGE_READWRITE | PAGE_WRITECOPY | PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY;
    const DWORD exec = PAGE_EXECUTE | PAGE_EXECUTE_READ | PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY;
    DWORD old = 0, back = 0;
    if (rd(b, a) == v) {   // (readable here: nothing to write)
      ok = true;
    } else if (mi.Protect & writable) {
      wr(b, a, v);
      ok = rd(b, a) == v;
    } else if (VirtualProtect(p, 4, (mi.Protect & exec) ? PAGE_EXECUTE_READWRITE : PAGE_READWRITE, &old)) {
      wr(b, a, v);
      VirtualProtect(p, 4, old, &back);   // (put back even when the store failed)
      ok = rd(b, a) == v;
    }
  }
  ReleaseSRWLockExclusive(&lk);
  return ok;
}
static float rdf(uint8_t* b, uint32_t a) {
  uint32_t v = rd(b, a);
  float f;
  memcpy(&f, &v, 4);
  return f;
}
static void wrf(uint8_t* b, uint32_t a, float f) {
  uint32_t v;
  memcpy(&v, &f, 4);
  wr(b, a, v);
}
static uint32_t entity_of(uint8_t* b, uint32_t handle) {   // handle -> object (the entity manager's table)
  uint32_t m = rd(b, 0x8291D9F0);
  if (!m || !handle) return 0;
  uint32_t table = rd(b, m + 0xAC), end = rd(b, m + 0xB0), off = (handle & 0xFFFF) << 4;
  if (!table || end < table || end - table > 65536 * 16 || end - table < 16 || off > end - table - 16) return 0;
  return rd(b, table + off) == handle ? rd(b, table + off + 4) : 0;
}

static RLock g_collision = {SRWLOCK_INIT, 0, 0};
constexpr bool guest_object(uint32_t p) { return p >= 0x10000 && p < 0xE0000000u && !(p & 3); }

// 823C4C40 shape registration and 823C5098 list traversal, under the collision lock (order 90). The wait is bounded
// (20 ms; the list walk itself takes microseconds): a holder stuck that long is stuck in a hit callback (a deadlock
// path COLLISION_LOCK_ANALYSIS.md §5 could not exclude), and 823C5098 does not read the shared lists again after a
// callback, so this thread goes on without it, serialised with the other threads that gave up by a fallback lock
// (itself bounded the same way). The log line is the detector: both thread ids.
static RLock g_collision_fallback = {SRWLOCK_INIT, 0, 0};
static constexpr double kCollisionWaitMs = 20.0;
static void collision_next(const hub::Next& next, void* ctx, uint8_t* b) {
#ifdef HOD_FEATURE_BEHAVIOUR
  bh::ThreadState* t = bh::ts();   // (spec v0.6 A: a mod-lock wait under the collision lock is try-only)
  if (t->broken) t = nullptr;      // (the shared fallback state is never written)
  struct Count {
    bh::ThreadState* t;
    ~Count() { if (t) t->collision_lock--; }
  } c{t};
  if (t) t->collision_lock++;
  next(ctx, b);
#else
  next(ctx, b);
#endif
}
static void collision_locked(const hub::Next& next, void* ctx, uint8_t* b) {
  struct Held {
    RLock* k;
    ~Held() { if (k) unlock(*k); }
  } h{nullptr};
  if (lock_for(g_collision, kCollisionWaitMs)) {
    h.k = &g_collision;
    return collision_next(next, ctx, b);
  }
  static volatile LONG n;
  if (InterlockedIncrement(&n) <= 8)
    logf("hubcore: the collision lock was held 20 ms by thread %lu (this thread %lu); going on without it",
         (unsigned long)g_collision.owner, (unsigned long)GetCurrentThreadId());
  if (lock_for(g_collision_fallback, kCollisionWaitMs)) {
    h.k = &g_collision_fallback;
    return collision_next(next, ctx, b);
  }
  static volatile LONG m;
  if (InterlockedIncrement(&m) <= 8)
    logf("hubcore: the collision fallback lock was held 20 ms by thread %lu (this thread %lu); going on unlocked",
         (unsigned long)g_collision_fallback.owner, (unsigned long)GetCurrentThreadId());
  collision_next(next, ctx, b);
}
// 823C4EC8 (first, second): collision filtering of two requests; a non-object is no request (order 10). Dana's check is
// the address range (a sentinel); the port also probes the 24 bytes it reads first (+4, +16, +20 of each), so a stale
// request pointer into memory that is gone is turned away instead of faulting (release test 2026-11-24: a Nathan-only
// game crashed in 823C4EC8 reading guest 0x0D370D4C).
static void request_guard(const hub::Next& next, void* ctx, uint8_t* b) {
  uint32_t first = (uint32_t)reg(ctx, 3), second = (uint32_t)reg(ctx, 4);
  if (!guest_object(first) || !guest_object(second) || !block_ok(b, first, 24) || !block_ok(b, second, 24)) {
    static volatile LONG rejected;
    if (InterlockedIncrement(&rejected) <= 8) logf("hubcore: rejected an invalid collision request %08X, %08X", first, second);
    reg(ctx, 3) = 0;
    return;
  }
  next(ctx, b);
}

}  // namespace hubcore
