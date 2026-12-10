// roomscope.h: the lock and the write stack behind hodproxy.cpp's RoomScope (boss copies' stock room words mapped to
// the copy's own room for the length of one wrapped call: BOSS_STAGE_DEPENDENCIES.md §6.2; review F1 of 2026-12-07).
// - A group is the set of tables that share a word. Each group has one recursive lock: the owner's thread id plus a
//   nesting count that only the owner touches, taken with a bounded wait (srwwait.h). A call that can't get it within
//   the wait runs without its own values. While another thread's scope is live that means that scope's values, else
//   the stock ones. srwwait counts and logs it.
// - Only a scope that wrote puts values back. The outermost writer on a thread writes the stock values; a nested
//   writer (another copy, or another table of the group) writes back the values it found.
// - reset() is the stage start and end safety net: every checked word back to stock when no call holds the group.
// - Each group counts its calls in flight and how often one overlapped another thread's call (BEHAVIOUR_API_SPEC.md,
//   "To measure before v1: overlap (an in-flight counter per hook)"); report() logs it.
// Needs <windows.h> and a logf(const char*, ...) declared before it. No thread_local; constant-initialised statics only.
#pragma once

#include <atomic>
#include <cstdint>
#include <cstring>

#include "srwwait.h"

namespace roomx {

struct Group;
// One word of a boss's stock room (a scalar or a 4-lane vector), its stock value and how it maps: x or y, from the
// room's left / centre / right ('L' 'C' 'R') or top / centre / bottom ('T' 'C' 'B')
struct Word { uint32_t a; float v; uint8_t lanes; char axis; char anchor; };
struct Table {
  const char* who;
  Group* g;           // the group (the lock) of every table that shares a word with this one
  float l, t, r, b;   // the stock fight room (px)
  const Word* w;
  int n;
  int ok = 0;         // 0 unchecked, 1 every word reads its stock value and is writable, -1 off (under g's lock)
  bool logged = false;
  float sl = 0, sr = 0;   // span tables only (Gergoth): the stock floor span between his walls; 0 0 = room anchors
  bool follow = false;    // Gergoth: his attack window (words 0 and 1) is centred on his own body x at each think
  int follow_logs = 0;
  bool home = false;      // Brauner: a copy keeps the room it was first found in (hodproxy.cpp copy_home)
};

constexpr int kMaxPut = 72;       // word lanes one scope can write (Menace: 38)
constexpr double kWaitMs = 4.0;   // the bounded wait (a wrapped boss call takes well under 1 ms)

struct Group {
  const char* name;
  srwwait::Wait wait;
  SRWLOCK lk = SRWLOCK_INIT;
  std::atomic<DWORD> owner{0};   // (the holder's thread id, 0: free)
  int rec = 0;                   // (the holder's nesting; only the holder reads or writes it)
  const Table* cur_tab = nullptr;   // (the mapping in place: table and object; holder only; null = stock)
  uint32_t cur_obj = 0;
  std::atomic<int> inflight{0}, peak{0};
  std::atomic<long> calls{0}, overlaps{0}, timeouts_seen{0};
  std::atomic<long> overlap_logs{0};
};

// One wrapped call's hold on its group
struct Lease {
  Group* g = nullptr;    // (set by open: close undoes the call count)
  bool held = false;     // the call holds g (its own acquire, or nested in this thread's hold)
  bool outer = false;    // it took the lock (the outermost hold on this thread)
  bool wrote = false;    // it wrote words: only then it puts values back
  const Table* prev_tab = nullptr;
  uint32_t prev_obj = 0;
  int n = 0;
  uint32_t a[kMaxPut], old[kMaxPut], stock[kMaxPut];
};

inline uint32_t be_ld(uint8_t* b, uint32_t a) { return _byteswap_ulong(*(uint32_t*)(b + a)); }
inline void be_st(uint8_t* b, uint32_t a, uint32_t v) { *(uint32_t*)(b + a) = _byteswap_ulong(v); }
inline uint32_t fbits(float f) {
  uint32_t v;
  memcpy(&v, &f, 4);
  return v;
}

// Counts the call and holds g within the bounded wait. false: another thread kept it (srwwait counted and logged it);
// the call then runs without values of its own.
inline bool open(Lease& L, Group& g) {
  L.g = &g;
  const int before = g.inflight.fetch_add(1);
  g.calls.fetch_add(1);
  const DWORD me = GetCurrentThreadId();
  const bool mine = g.owner.load() == me;
  int pk = g.peak.load();
  while (before + 1 > pk && !g.peak.compare_exchange_weak(pk, before + 1)) {
  }
  // (overlap: a call of this group in flight on another thread; this thread's own outer calls are g.rec deep)
  if (before > (mine ? g.rec : 0)) {
    g.overlaps.fetch_add(1);
    if (g.overlap_logs.fetch_add(1) < 4)
      logf("bcx: %s room values: a call overlapped another thread's (%d in flight, thread %lu)", g.name, before + 1,
           (unsigned long)me);
  }
  if (mine) {
    g.rec++;
    L.held = true;
    return true;
  }
  if (!srwwait::srw_for(&g.lk, false, g.wait, "a boss copy's call runs without its own room values")) return false;
  g.owner.store(me);
  g.rec = 1;
  L.held = L.outer = true;
  return true;
}

// The group's words already hold table t's values for object obj (a nested call of the same copy: nothing to write)
inline bool in_place(const Lease& L, const Table* t, uint32_t obj) {
  return L.held && L.g->cur_tab == t && L.g->cur_obj == obj;
}

// One word lane for the length of the call (held calls only). The first put of an address records what was there.
inline bool put(Lease& L, uint8_t* b, uint32_t a, float v, float stock) {
  if (!L.held) return false;
  for (int i = 0; i < L.n; i++)
    if (L.a[i] == a) {
      be_st(b, a, fbits(v));
      return true;
    }
  if (L.n >= kMaxPut) return false;
  if (!L.wrote) {
    L.prev_tab = L.g->cur_tab;
    L.prev_obj = L.g->cur_obj;
    L.wrote = true;
  }
  L.a[L.n] = a;
  L.old[L.n] = be_ld(b, a);
  L.stock[L.n] = fbits(stock);
  L.n++;
  be_st(b, a, fbits(v));
  return true;
}

// The words written so far are table t's values for object obj
inline void mark(Lease& L, const Table* t, uint32_t obj) {
  if (!L.held || !L.wrote) return;
  L.g->cur_tab = t;
  L.g->cur_obj = obj;
}

// Ends the call: a writer puts its words back (the outermost the stock values, a nested one what it found), and the
// outermost lets the lock go.
inline void close(Lease& L, uint8_t* b) {
  if (!L.g) return;
  Group& g = *L.g;
  if (L.held) {
    if (L.wrote) {
      for (int i = L.n - 1; i >= 0; i--) be_st(b, L.a[i], L.outer ? L.stock[i] : L.old[i]);
      g.cur_tab = L.outer ? nullptr : L.prev_tab;
      g.cur_obj = L.outer ? 0 : L.prev_obj;
    }
    if (--g.rec == 0) {
      g.owner.store(0);
      ReleaseSRWLockExclusive(&g.lk);
    }
  }
  g.inflight.fetch_sub(1);
  L.held = L.outer = L.wrote = false;
  L.n = 0;
  L.g = nullptr;
}

// The stage start / end safety net: every word of the group's checked tables (ok 1) back to its stock value, when no
// call holds the group. The words written; -1: this thread holds it (its scope restores at its end); -2: another thread
// kept it past the wait (that scope restores at its end; srwwait logged it).
inline int reset(Group& g, uint8_t* b, Table* const* tabs, int nt) {
  if (g.owner.load() == GetCurrentThreadId()) return -1;
  if (!srwwait::srw_for(&g.lk, false, g.wait, "the stage's reset of the room values skipped (that call restores them)"))
    return -2;
  int n = 0;
  for (int i = 0; i < nt; i++) {
    const Table* t = tabs[i];
    if (!t || t->ok <= 0) continue;
    for (int k = 0; k < t->n; k++)
      for (int j = 0; j < t->w[k].lanes; j++, n++) be_st(b, t->w[k].a + 4 * j, fbits(t->w[k].v));
  }
  g.cur_tab = nullptr;
  g.cur_obj = 0;
  ReleaseSRWLockExclusive(&g.lk);
  return n;
}

// The group's calls since the last report (one log line, only when any ran)
inline void report(Group& g, const char* when) {
  const long c = g.calls.exchange(0), o = g.overlaps.exchange(0);
  const int pk = g.peak.exchange(0);
  const long to = (long)g.wait.timeouts, dto = to - g.timeouts_seen.exchange(to);
  if (c)
    logf("bcx: %s room values, %s: %ld wrapped calls, %ld overlapped another thread's (at most %d in flight), %ld waits "
         "timed out",
         g.name, when, c, o, pk, dto);
}

}  // namespace roomx
