// bh_snapshot.h: lock-free tables read on any worker (spec v0.8: claims, damage/attack rules, modifiers, body overrides,
// menu tables are each one immutable snapshot; v0.9: a publish never drops, it stays pending until it can go out).
// Readers never wait and never see a freed snapshot:
//   reader: e = epoch; readers[e&1]++; if epoch still e, use cur; readers[e&1]--   (else undo and retry)
//   publish (one at a time, short leaf lock): if the previously retired snapshot's readers are gone, free it; then swap
//     the pending one in, flip the epoch's parity and retire the old one under the old parity. Readers that could hold
//     the old snapshot all counted themselves in that parity before the flip; later readers see the new one. A second
//     publish while the retired one is still read keeps waiting (pending, newest wins) and goes out at a later flush.
// T is any type made with new; snapshots are const once published.
#pragma once
#include <windows.h>
#include <atomic>
#include <cstdint>

namespace bh {

template <class T>
struct SnapTable {
  std::atomic<const T*> cur;
  std::atomic<uint64_t> epoch;
  std::atomic<int> readers[2];
  SRWLOCK wlk;          // publishers only (a leaf: nothing is called under it but delete of a retired snapshot)
  const T* retired;     // the snapshot cur replaced last, still possibly read
  int retired_parity;
  T* pending;           // the newest snapshot not yet published
};

template <class T>
static void snap_init(SnapTable<T>& s, const T* first) {
  s.cur.store(first);
  s.epoch.store(0);
  s.readers[0].store(0);
  s.readers[1].store(0);
  s.wlk = SRWLOCK_INIT;
  s.retired = nullptr;
  s.retired_parity = 0;
  s.pending = nullptr;
}

template <class T>
struct SnapRead {
  SnapTable<T>* s;
  int parity;
  const T* p;
};

// Enter a read (returns the current snapshot, possibly null); pair with snap_read_end
template <class T>
static const T* snap_read_begin(SnapTable<T>& s, SnapRead<T>& r) {
  for (;;) {
    uint64_t e = s.epoch.load();
    int par = (int)(e & 1);
    s.readers[par].fetch_add(1);
    if (s.epoch.load() == e) {
      r.s = &s;
      r.parity = par;
      r.p = s.cur.load();
      return r.p;
    }
    s.readers[par].fetch_sub(1);
  }
}
template <class T>
static void snap_read_end(SnapRead<T>& r) {
  r.s->readers[r.parity].fetch_sub(1);
}

// Under wlk: frees the retired snapshot if nobody can read it, then publishes the pending one if it can
template <class T>
static bool snap_flush_locked(SnapTable<T>& s) {
  if (s.retired) {
    if (s.readers[s.retired_parity].load() != 0) return s.pending == nullptr;
    delete s.retired;
    s.retired = nullptr;
  }
  if (s.pending) {
    const T* old = s.cur.exchange(s.pending);
    s.pending = nullptr;
    uint64_t e = s.epoch.fetch_add(1);
    s.retired = old;
    s.retired_parity = (int)(e & 1);
    if (old && s.readers[s.retired_parity].load() == 0) {
      delete old;
      s.retired = nullptr;
    } else if (!old) {
      s.retired = nullptr;
    }
  }
  return s.pending == nullptr;
}

// Publishes next (ownership passes to the table). Returns true if it is current now, false if it is pending.
template <class T>
static bool snap_publish(SnapTable<T>& s, T* next) {
  AcquireSRWLockExclusive(&s.wlk);
  if (s.pending) delete s.pending;   // (never published: nobody read it)
  s.pending = next;
  bool out = snap_flush_locked(s);
  ReleaseSRWLockExclusive(&s.wlk);
  return out;
}

// At each drain point: retries a pending publish. Returns true when nothing is pending.
template <class T>
static bool snap_flush(SnapTable<T>& s) {
  AcquireSRWLockExclusive(&s.wlk);
  bool out = snap_flush_locked(s);
  ReleaseSRWLockExclusive(&s.wlk);
  return out;
}

template <class T>
static bool snap_has_pending(SnapTable<T>& s) {
  AcquireSRWLockShared(&s.wlk);
  bool p = s.pending != nullptr;
  ReleaseSRWLockShared(&s.wlk);
  return p;
}

}  // namespace bh
