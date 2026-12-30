// bh_deferred.h: deferred actions and queued notifications per (mod, owner) (spec v0.6 C, v0.7 E, v0.8, v0.9, v0.10).
//   - owners: the stage's players (slots 0..15, owner_of_number below) and the global owner (16: global handlers, menus);
//   - deferred actions (spawns, strikes, heals... and engine work such as the undo's steps): a C function and a
//     payload, run at a drain point with no mod lock held, in queue order; 256 per (mod, owner) (v0.3 B); a full queue
//     refuses the action (a soft limit: the call returns nil/false);
//   - queued notifications: a non-blocking event handler that couldn't run (its mod's lock was busy, or the worker
//     already held another mod's, v0.7 E) is delivered at the owner's drain instead; 256 per (mod, owner). A full queue
//     evicts by class (v0.10): lossy ones (frame, tick, hit, anim, update/menu notifications) first, then the oldest
//     plain one; "keep" ones (correctness: a paid claim's notice, a mod enemy's death) are never evicted, and a keep
//     that finds no room is refused (the caller fails the mod closed, v0.10);
//   - drain points (v0.6 C, v0.7 E, v0.8): a player's queue at the end of its update hook (after its frame/tick: what
//     its hooks queued during the update runs at its end), the global queue at the end of the global frame and at the
//     menu frame point; never in a hit-path hook;
//   - a Lua entry's actions are pending until its outermost entry ends: kept if it ended cleanly, discarded on a stop
//     (v0.14/v0.15, as its timers); a pending entry is never drained;
//   - stage_start and stage_end drop every queue (their handles and objects are the stage's).
// Everything here is plain C under one SRW leaf lock per mod (no Lua, no game call, no other lock under it); a dropped
// action's function is called with run = false outside the lock (to release what its payload holds).
#pragma once
#include <windows.h>
#include <algorithm>
#include <atomic>
#include <cstdint>
#include <cstring>

struct lua_State;

namespace bh {

struct Mod;

// One argument of an event (Lua: pushed by emit_push; WASM: by its fixed signature)
struct EmitArg {
  enum Type : uint8_t { NIL, INT, NUM, BOOL, HANDLE, STR, REF, VAL } t;   // (STR: i indexes kEmitStrings; REF: i is a
                                                                    //  registry reference of a string the mod made
                                                                    //  at load: a script state's id, bh_character.h;
                                                                    //  VAL: i is a text's or table's number, bh_netval.h)
  union {
    int64_t i;
    double d;
    bool b;
    uint64_t h;
  };
};
typedef bool (*EmitMatchFn)(lua_State* L, void* ud);
// The strings an event argument may be (EmitArg::STR, i = the index): kept in each Lua state's registry from its start,
// keyed by these pointers, so pushing one allocates nothing (bh_api.h emit_push); WASM gets the index
static const char* const kEmitStrings[] = {"loaded", "button", "pickup",   // (store's reason, v0.22 D; item_use's how)
                                           "weapon", "subweapon", "strike", "shot", "enemy", "player", "hazard",
                                           "other",    // (hurtbox_touch's kind, bh_hurtbox.h: from index 3)
                                           "boss", "rules", "script",   // (stage_cleared's how: from index 11)
                                           "trigger", "on", "off",      // (gimmick's message: from index 14)
                                           "fight", "done",             // (boss_room's state: from index 17)
                                           "floor", "wall", "ceiling",  // (throw_land's surface: from index 19)
                                           // (grab_end's reason: from index 22, OpenHoD's grab::End in its order)
                                           "released", "landed", "wall", "hit", "time", "hurt", "player_died",
                                           "enemy_died", "taken", "stage_end", "mod_off", "left"};
static const int kClearHowStr0 = 11, kGimmickMsgStr0 = 14;   // (WASM gets the index from these: 0, 1, 2)
static const int kBossRoomStr0 = 17;                         // (WASM: 0 fight, 1 done)
static const int kThrowLandStr0 = 19, kGrabEndStr0 = 22;     // (WASM: 0-2, 0-11)
static const int kGrabEndStrs = 12;

// Per (mod, owner). OpenHoD: as many as the game can have objects at once, so one hit on every enemy there is still tells
// every handler; the memory is taken as it is needed. It is a guard: more than that waits only when nothing empties the queue
#ifdef HOD_FORK_HOST
static const int kDeferCap = 65536, kNotifyCap = 65536;
#else
static const int kDeferCap = 256, kNotifyCap = 256;
#endif
static const int kOwnerGlobal = 16, kDeferOwners = 17;
// The owner slot (0-15) of a game player number (+0x938), -1 for none (a negative number). The number is no index: offline
// the game numbers players 0-3, online it is the member id, from 32 up, and a member who leaves the lobby and joins again
// gets a new one (65 seen, B-fork-behaviour-rejoined-owner). So a number takes a slot when it is first asked for in a
// stage and keeps it until the stage ends (owners_release, with the players' handles, which hold the slot too): its home
// slot, or the next free one when another player has that. The homes keep what scripts and logs saw before: 0-15 -> 0-15,
// 32-39 -> 8-15. Not the player's place in the game's list of 6: 8245CBF0 moves the players behind a leaver one place up
// in mid-stage. The slots are enough: only the stage loader makes players (82479998 -> 8245C990, which refuses a 7th), so
// a stage never has more than 6 numbers. hod.get(p, "index") stays the game's number.
static std::atomic<int64_t> g_owner_number[kOwnerGlobal];   // the slot's number + 1 (0: free)
static std::atomic<uint32_t> g_owner_refused{0};            // asks that found every slot taken (logged at stage_end)
static int owner_of_number(int32_t n) {
  if (n < 0) return -1;
  const int64_t want = (int64_t)n + 1;
  for (uint32_t k = 0; k < (uint32_t)kOwnerGlobal; k++) {
    const int o = (int)((n < kOwnerGlobal ? (uint32_t)n + k : (uint32_t)n + 8 + k) % (uint32_t)kOwnerGlobal);
    int64_t has = g_owner_number[o].load(std::memory_order_acquire);
    // (players update on several workers: a lost exchange leaves the winner's number in `has`. Two asks for one number
    //  walk the same slots in the same order, and slots are freed only all together, so it never gets two)
    if (!has && g_owner_number[o].compare_exchange_strong(has, want, std::memory_order_acq_rel)) return o;
    if (has == want) return o;
  }
  g_owner_refused.fetch_add(1, std::memory_order_relaxed);
  return -1;
}
static void owners_release() {
  for (auto& s : g_owner_number) s.store(0, std::memory_order_release);
}
static const int kDeferArgs = 7;   // (cast_fire's seven; ev_wasm_run takes up to 8)
static const size_t kDeferPayload = 48;
static const uint32_t kSeqAll = 0xFFFFFFFFu;        // every handler of the event (the mod was left out of a chain)
static const uint32_t kSeqFiltered = 0xFFFFFFFEu;   // every Lua handler with a filter (the per-player chain)

enum DeferClass : uint8_t { DC_ACTION = 0, DC_LOSSY, DC_NOTE, DC_KEEP };

// A deferred action: run at the drain (run = true, no mod lock held) or dropped (run = false: a stop, a stage's end,
// the mod off, a full queue at the push never calls it)
typedef void (*DeferFn)(Mod& m, int owner, void* payload, bool run);

struct Deferred {
  uint64_t order;        // queue order (both kinds of one owner)
  uint32_t stage;        // the stage generation it was queued in
  uint8_t cls;           // DeferClass
  bool pending;          // queued by the running Lua entry
  // notification
  uint8_t ev, nargs;
  int32_t wasm;          // -1 the mod's Lua; >= 0 that WASM module (slot below); -2 every handler (Lua and WASM)
  int32_t slot;
  uint32_t seq;          // the handler (its registration number), kSeqAll or kSeqFiltered
  EmitMatchFn match;     // the filter test at delivery (ud: &match_ud), or null
  uint64_t match_ud;
  EmitArg args[kDeferArgs];
  // action
  DeferFn fn;
  alignas(8) uint8_t payload[kDeferPayload];
};

struct DeferRing {
  Deferred* q;   // [cap], allocated at the first push, doubled when it is full (kept in queue order: at, at + 1, ..)
  int at, n, cap;
  Deferred& operator[](int i) { return q[at + i]; }
};

struct DeferSet {
  SRWLOCK lk;
  DeferRing act[kDeferOwners], note[kDeferOwners];
  uint64_t next_order;
  int npending;
  std::atomic<int> nqueued;   // entries queued (a drain's fast path)
  uint32_t evicted, refused, dropped;   // this stage (logged at stage_end)
};

static void defer_init(DeferSet& s) {
  s.lk = SRWLOCK_INIT;
  for (int o = 0; o < kDeferOwners; o++) s.act[o] = {}, s.note[o] = {};
  s.next_order = 1;
  s.npending = 0;
  s.nqueued.store(0);
  s.evicted = s.refused = s.dropped = 0;
}

static inline bool defer_owner_ok(int owner) { return owner >= 0 && owner < kDeferOwners; }

// (under lk) removes entry i of r, keeping the order
static void defer_remove_at(DeferSet& s, DeferRing& r, int i) {
  if (!i) r.at++;   // (the usual one: nothing moves)
  else memmove(&r[i], &r[i + 1], sizeof(Deferred) * (size_t)(r.n - i - 1));
  if (!--r.n) r.at = 0;
  s.nqueued.fetch_sub(1, std::memory_order_relaxed);
}

// (under lk) room behind the last entry; most: the queue's cap. False: no memory (or n is most already)
static bool defer_ring_ready(DeferRing& r, int most) {
  if (r.at + r.n < r.cap) return true;
  if (r.n >= most) return false;
  if (r.at && r.n <= r.cap / 2) {   // (half of it is empty in front: moved there, so a push still costs O(1) on average)
    memmove(r.q, r.q + r.at, sizeof(Deferred) * (size_t)r.n);
    r.at = 0;
    return true;
  }
  const int cap = r.cap ? r.cap * 2 : 256;
  Deferred* q = (Deferred*)HeapAlloc(GetProcessHeap(), 0, sizeof(Deferred) * (size_t)cap);
  if (!q) return false;
  if (r.q) {
    memcpy(q, r.q + r.at, sizeof(Deferred) * (size_t)r.n);
    HeapFree(GetProcessHeap(), 0, r.q);
  }
  r.q = q, r.at = 0, r.cap = cap;
  return true;
}

// Queues an action for owner (payload: n ≤ kDeferPayload bytes, copied). pending: queued by the running Lua entry.
// stage: the current stage generation. Returns false when the queue is full (or can't be made): fn isn't called.
static bool defer_action(DeferSet& s, int owner, DeferFn fn, const void* payload, size_t n, bool pending,
                         uint32_t stage) {
  if (!defer_owner_ok(owner) || !fn || n > kDeferPayload) return false;
  AcquireSRWLockExclusive(&s.lk);
  DeferRing& r = s.act[owner];
  bool ok = r.n < kDeferCap && defer_ring_ready(r, kDeferCap);
  if (ok) {
    Deferred& d = r[r.n++];
    memset(&d, 0, sizeof d);
    d.order = s.next_order++;
    d.stage = stage;
    d.cls = DC_ACTION;
    d.pending = pending;
    d.wasm = -1;
    d.fn = fn;
    if (n) memcpy(d.payload, payload, n);
    if (pending) s.npending++;
    s.nqueued.fetch_add(1, std::memory_order_relaxed);
  } else {
    s.refused++;
  }
  ReleaseSRWLockExclusive(&s.lk);
  return ok;
}

// Queues a notification for owner. Returns false only when it couldn't be queued at all: a lossy or plain one with no
// room left after the eviction rule (dropped, counted), or a keep one with no lossy or plain entry to evict.
static bool defer_notify(DeferSet& s, int owner, uint8_t cls, uint8_t ev, const EmitArg* args, int nargs,
                         uint32_t seq, int32_t wasm, int32_t slot, EmitMatchFn match, uint64_t match_ud,
                         uint32_t stage) {
  if (!defer_owner_ok(owner) || cls == DC_ACTION || nargs < 0 || nargs > kDeferArgs) return false;
  AcquireSRWLockExclusive(&s.lk);
  DeferRing& r = s.note[owner];
  bool ok = true;
  if (r.n >= kNotifyCap) {   // (full: evict the oldest lossy, then, for a plain or keep one, the oldest plain)
    int victim = -1;
    for (int i = 0; i < r.n && victim < 0; i++)
      if (r[i].cls == DC_LOSSY && !r[i].pending) victim = i;
    for (int i = 0; i < r.n && victim < 0 && cls != DC_LOSSY; i++)
      if (r[i].cls == DC_NOTE && !r[i].pending) victim = i;
    if (victim >= 0) {
      defer_remove_at(s, r, victim);
      s.evicted++;
    } else {
      ok = false;
      s.dropped++;
    }
  }
  if (ok && !defer_ring_ready(r, kNotifyCap)) ok = false, s.dropped++;   // (out of memory)
  if (ok) {
    Deferred& d = r[r.n++];
    memset(&d, 0, sizeof d);
    d.order = s.next_order++;
    d.stage = stage;
    d.cls = cls;
    d.ev = ev;
    d.nargs = (uint8_t)nargs;
    d.wasm = wasm;
    d.slot = slot;
    d.seq = seq;
    d.match = match;
    d.match_ud = match_ud;
    for (int i = 0; i < nargs; i++) d.args[i] = args[i];
    s.nqueued.fetch_add(1, std::memory_order_relaxed);
  }
  ReleaseSRWLockExclusive(&s.lk);
  return ok;
}

// Calls fn(run = false) for the dropped actions collected in out (outside the lock)
static void defer_release(Mod& m, Deferred* out, int n, int* owners) {
  for (int i = 0; i < n; i++)
    if (out[i].fn) out[i].fn(m, owners[i], out[i].payload, false);
}

// The outermost Lua entry ended: its pending actions are kept (ok) or discarded (a stop, v0.14). Discarded actions'
// functions get run = false.
static void defer_settle(Mod& m, DeferSet& s, bool ok) {
  if (!s.npending) return;   // (only the mod's own entry, under its lock, makes pending entries)
  Deferred drop[16];
  int owners[16];
  for (;;) {
    int nd = 0;
    AcquireSRWLockExclusive(&s.lk);
    for (int o = 0; o < kDeferOwners && s.npending; o++) {
      DeferRing& r = s.act[o];
      for (int i = 0; i < r.n && s.npending;) {
        if (!r[i].pending) {
          i++;
          continue;
        }
        if (ok) {
          r[i].pending = false;
          s.npending--;
          i++;
          continue;
        }
        if (nd == 16) break;
        drop[nd] = r[i];
        owners[nd++] = o;
        defer_remove_at(s, r, i);
        s.npending--;
      }
    }
    bool more = s.npending > 0;
    ReleaseSRWLockExclusive(&s.lk);
    defer_release(m, drop, nd, owners);
    if (!more) return;
  }
}

// The first entry of owner that may run now (not pending; the lowest order of both rings), copied into *out; false
// when none. Entries of another stage are dropped on the way (their actions: run = false).
static bool defer_peek(Mod& m, DeferSet& s, int owner, uint32_t stage, Deferred* out) {
  if (!defer_owner_ok(owner) || s.nqueued.load(std::memory_order_relaxed) == 0) return false;
  for (;;) {
    Deferred stale;
    bool have_stale = false, found = false;
    AcquireSRWLockExclusive(&s.lk);
    DeferRing* best = nullptr;
    int bi = -1;
    DeferRing* rings[2] = {&s.act[owner], &s.note[owner]};
    for (DeferRing* r : rings)
      for (int i = 0; i < r->n; i++) {
        if ((*r)[i].pending) continue;
        if (!best || (*r)[i].order < (*best)[bi].order) best = r, bi = i;
        break;   // (each ring is in order: its first non-pending entry is its earliest)
      }
    if (best) {
      if ((*best)[bi].stage != stage) {
        stale = (*best)[bi];
        have_stale = true;
        defer_remove_at(s, *best, bi);
        s.dropped++;
      } else {
        *out = (*best)[bi];
        found = true;
      }
    }
    ReleaseSRWLockExclusive(&s.lk);
    if (have_stale) {
      int o = owner;
      defer_release(m, &stale, 1, &o);
      continue;
    }
    return found;
  }
}

// Removes the entry defer_peek gave (by its order). False when it is gone already (evicted, or a clear on another
// worker released it): the caller must then not run or deliver its copy.
static bool defer_pop(DeferSet& s, int owner, uint64_t order) {
  AcquireSRWLockExclusive(&s.lk);
  DeferRing* rings[2] = {&s.act[owner], &s.note[owner]};
  for (int pass = 0; pass < 2; pass++)   // (first only the front of both, where it nearly always is)
    for (DeferRing* r : rings)
     for (int i = 0; i < (pass ? r->n : (std::min)(r->n, 1)); i++)
      if ((*r)[i].order == order) {
        defer_remove_at(s, *r, i);
        ReleaseSRWLockExclusive(&s.lk);
        return true;
      }
  ReleaseSRWLockExclusive(&s.lk);
  return false;
}

// Drops every entry of owner (all owners: -1): a stage's start or end, an owner leaving, the mod off. Dropped actions'
// functions get run = false. Returns how many entries went.
static int defer_clear(Mod& m, DeferSet& s, int owner = -1) {
  int total = 0;
  for (int o = owner < 0 ? 0 : owner; o < (owner < 0 ? kDeferOwners : owner + 1); o++) {
    for (;;) {
      Deferred drop[16];
      int owners[16], nd = 0;
      AcquireSRWLockExclusive(&s.lk);
      DeferRing& a = s.act[o];
      while (a.n && nd < 16) {
        if (a[a.n - 1].pending) s.npending--;
        drop[nd] = a[a.n - 1];
        owners[nd++] = o;
        a.n--;
        s.nqueued.fetch_sub(1, std::memory_order_relaxed);
      }
      bool more = a.n > 0;
      if (!more) {
        total += s.note[o].n;
        s.nqueued.fetch_sub(s.note[o].n, std::memory_order_relaxed);
        s.note[o].n = s.note[o].at = a.at = 0;
      }
      ReleaseSRWLockExclusive(&s.lk);
      total += nd;
      defer_release(m, drop, nd, owners);
      if (!more) break;
    }
  }
  return total;
}

// The mod's queues go for good (its close): every action is dropped, the rings freed
static void defer_free(Mod& m, DeferSet& s) {
  defer_clear(m, s);
  for (int o = 0; o < kDeferOwners; o++) {
    if (s.act[o].q) HeapFree(GetProcessHeap(), 0, s.act[o].q);
    if (s.note[o].q) HeapFree(GetProcessHeap(), 0, s.note[o].q);
    s.act[o] = {};
    s.note[o] = {};
  }
}

// How many of owner's entries wait
static int defer_count(DeferSet& s, int owner) {
  if (!defer_owner_ok(owner)) return 0;
  AcquireSRWLockShared(&s.lk);
  const int n = s.act[owner].n + s.note[owner].n;
  ReleaseSRWLockShared(&s.lk);
  return n;
}

}  // namespace bh
