// enemystone.h: hod.strike's status_seconds, a timed enemy stone (BEHAVIOUR_API_SPEC.md v0.73). The game never ends
// an enemy's stone by itself (it lasts until death or the cure-all 82257160), so the proxy keeps one timer per stoned
// enemy and ends the stone itself when it is due (features.h behaviour_stone_end, the stone part of 82257160 copied).
// Online, every machine holds its own copy of the enemy, stoned by the attacker's send mask (+560 bit 4 -> the
// receiver's +580 -> its 82241300), and no "stone ended" message exists: so the attacker's proxy sends a record
// {net id, tenths of a second} on the spawn-event channel (kind 11 / sub 1, the carrier of bh_net.h and enemysync.h:
// r4 = net id, all 16 bits on OpenHoD, 12 on the proxy (esync::id_ok); r7 / r8 = the tenths low / high byte, r9 = 0,
// r10 = kRecordTag) and each receiver arms its own copy
// once that copy is stoned (or drops the record after kPendingMs). This file holds the game-free parts (the table, the
// packing, the send queue, the tick's decisions) so test_enemysync.cpp can run them offline; features.h does the game
// reads, writes and calls.
#pragma once
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <windows.h>
#include "enemysync.h"   // (id_ok, kWide: the net ids a record holds)

namespace estone {

constexpr uint32_t kRecordTag = 0x0E04;   // r10 (r9 = 0): beside enemysync's 0x0E01, the stream's 0x0E02 and the wide
                                          // maps hint's 0x0E03 (widemap.h); never a mod message (r9 a mod tag), a state
                                          // record (r10 0) or a held one (bit 15)
constexpr uint32_t kMaxTenths = 36000;    // 3600 s
constexpr int kSendPerUpdate = 4;         // sent per local player update
constexpr uint64_t kPendingMs = 3000;     // a receiver waits this long for its copy to be stoned

// tenths of a second for s seconds (1..kMaxTenths)
static inline uint32_t tenths(double s) {
  double t = std::floor(s * 10 + 0.5);
  return t < 1 ? 1 : t > kMaxTenths ? kMaxTenths : (uint32_t)t;
}
struct Packed {
  uint32_t r4, r7, r8;
};
constexpr uint32_t kIdBits = esync::kWide ? 0xFFFF : 0x0FFF;   // (the id's bits in r4)
static inline Packed pack(uint32_t id, uint32_t ds) { return {id & kIdBits, ds & 0xFF, (ds >> 8) & 0xFF}; }
// False: not a sane record (payloads are untrusted)
static inline bool unpack(uint32_t r4, uint32_t r7, uint32_t r8, uint32_t* id, uint32_t* ds) {
  r4 &= 0xFFFF;   // (the wire's u16)
  uint32_t t = (r7 & 0xFF) | (r8 & 0xFF) << 8;
  if (!esync::id_ok(r4) || !t || t > kMaxTenths) return false;
  *id = r4, *ds = t;
  return true;
}

struct Arm {
  uint32_t gen;      // the stage generation it was armed in (0: free)
  uint32_t obj;      // the enemy object (0: a receiver's, not found yet)
  uint32_t handle;   // its game handle (obj +4): a later object at the same address is not it
  uint32_t id;       // its net id (+552, u16)
  const void* mod;   // the arming mod (nullptr: armed by another machine's record)
  uint64_t end;      // ms: the stone ends then
  uint64_t until;    // a receiver's, not found yet: dropped after this
};
struct Out {
  uint32_t id, ds, gen;   // (gen: the stage generation it was queued in; a record of another stage is never sent)
};
// No count of timers or waiting records (T-recomp-fork-nolimit-script-tables; before: 128 timers, 64 records, the
// rest not armed or not sent): both are arrays that grow (doubling, realloc) under g_lk, holding only live entries in
// order: a timer is appended by a take or a record and removed only by the tick (which compacts) or clear(); a record
// is appended by queue and removed by take_out.
// Real bound: memory.
static Arm* g_arms = nullptr;
static uint32_t g_narms = 0, g_caparms = 0;   // (under g_lk)
static Out* g_out = nullptr;
static uint32_t g_nout = 0, g_capout = 0;     // (under g_lk)
static SRWLOCK g_lk = SRWLOCK_INIT;
static SRWLOCK g_tick_lk = SRWLOCK_INIT;      // (one tick at a time; a second one meanwhile skips: the next comes)
static uint32_t g_clears = 0;                 // (under g_lk: clear() calls, so a tick never writes back across one)
static std::atomic<int> g_n{0};          // armed or pending (the tick's quick skip)
static std::atomic<int> g_nout_any{0};   // records waiting (the same)

// (the lock held) room for one more in an array that doubles; false: no memory
template <class T>
static bool grow_locked(T*& a, uint32_t n, uint32_t& cap) {
  if (n < cap) return true;
  if (cap >= 0x40000000u) return false;
  uint32_t want = cap ? cap * 2 : 64;
  T* b = static_cast<T*>(realloc(a, (size_t)want * sizeof(T)));
  if (!b) return false;
  a = b, cap = want;
  return true;
}
static void count_locked() { g_n.store((int)g_narms, std::memory_order_relaxed); }

// The attacker's machine: a timed strike took obj to stone (take) or hit it while its timer runs (!take): armed, or the
// timer extended to the later end. False: not armed (an extension of an enemy no timer holds, or no memory)
static bool arm_local(uint32_t gen, uint32_t obj, uint32_t handle, uint32_t id, const void* mod, uint64_t end, bool take) {
  bool ok = false;
  AcquireSRWLockExclusive(&g_lk);
  for (uint32_t i = 0; i < g_narms; i++) {
    Arm& a = g_arms[i];
    if (a.gen == gen && a.obj == obj && a.handle == handle) {
      if (end > a.end) a.end = end;
      ok = true;
      break;
    }
  }
  if (!ok && take && grow_locked(g_arms, g_narms, g_caparms)) g_arms[g_narms++] = {gen, obj, handle, id & 0xFFFF, mod, end, 0}, ok = true;
  count_locked();
  ReleaseSRWLockExclusive(&g_lk);
  return ok;
}
// Whether a timer holds obj now (the take hook's extension test, before it asks the strike)
static bool armed(uint32_t gen, uint32_t obj, uint32_t handle) {
  if (!g_n.load(std::memory_order_relaxed)) return false;
  bool yes = false;
  AcquireSRWLockShared(&g_lk);
  for (uint32_t i = 0; i < g_narms && !yes; i++) yes = g_arms[i].gen == gen && g_arms[i].obj == obj && g_arms[i].handle == handle;
  ReleaseSRWLockShared(&g_lk);
  return yes;
}
// The attacker's machine, online: a record to send (the same id waiting: the longer kept). False: no memory
static bool queue(uint32_t gen, uint32_t id, uint32_t ds) {
  bool ok = false;
  AcquireSRWLockExclusive(&g_lk);
  for (uint32_t i = 0; i < g_nout && !ok; i++)
    if (g_out[i].id == (id & kIdBits) && g_out[i].gen == gen) {
      if (ds > g_out[i].ds) g_out[i].ds = ds;
      ok = true;
    }
  if (!ok && grow_locked(g_out, g_nout, g_capout)) g_out[g_nout++] = {id & kIdBits, ds, gen}, ok = true;
  g_nout_any.store((int)g_nout, std::memory_order_relaxed);
  ReleaseSRWLockExclusive(&g_lk);
  return ok;
}
// The records of stage generation gen to send now (oldest first, at most cap); taken off the queue, with those of
// other stages (dropped: net ids are handed out again each stage)
static int take_out(uint32_t gen, Out* out, int cap) {
  if (!g_nout_any.load(std::memory_order_relaxed)) return 0;
  AcquireSRWLockExclusive(&g_lk);
  int n = 0;
  uint32_t k = 0, i = 0;
  for (; i < g_nout && n < cap; i++)
    if (g_out[i].gen == gen) out[n++] = g_out[i];
  for (; i < g_nout; i++) g_out[k++] = g_out[i];   // (the rest stay queued, in order)
  g_nout = k;
  g_nout_any.store((int)g_nout, std::memory_order_relaxed);
  ReleaseSRWLockExclusive(&g_lk);
  return n;
}
// A receiver: another machine's record. Its timer for that net id (found or not yet) gets the later end; else a new one
// waits for this machine's copy to be stoned
static void receive(uint32_t gen, uint32_t id, uint32_t ds, uint64_t now) {
  uint64_t end = now + (uint64_t)ds * 100;
  bool done = false;
  AcquireSRWLockExclusive(&g_lk);
  for (uint32_t i = 0; i < g_narms; i++) {
    Arm& a = g_arms[i];
    if (a.gen == gen && a.id == id) {   // (this machine's own timer of that enemy too: one timer, the later end)
      if (end > a.end) a.end = end;
      if (!a.obj) a.until = now + kPendingMs;
      done = true;
      break;
    }
  }
  if (!done && grow_locked(g_arms, g_narms, g_caparms)) g_arms[g_narms++] = {gen, 0, 0, id, nullptr, end, now + kPendingMs};
  count_locked();
  ReleaseSRWLockExclusive(&g_lk);
}
// stage start / end, a test's reset: every timer and record goes
static void clear() {
  AcquireSRWLockExclusive(&g_lk);
  g_narms = 0, g_nout = 0;   // (the arrays stay for the next stage)
  g_clears++;
  g_nout_any.store(0);
  count_locked();
  ReleaseSRWLockExclusive(&g_lk);
}

// The tick (a local player's update, features.h): each timer's decision, made with the game reads of `ops`, no lock held
// across them:
//   ops.each_stoned(fn): fn(id, obj, handle) -> bool for this machine's stoned enemies in turn (id its net id), until it
//     returns false; one walk per tick, only while a receiver's timer waits for its copy
//   ops.state(obj, handle) -> 1 still stoned and alive, 0 not (gone, another object there, dying, its stone ended)
//   ops.mod_on(mod) -> bool: the arming mod (its Mod record) is on
//   ops.end(obj) -> bool: the stone ended (the game call made); false: try again at the next tick
// Returns how many stones it ended.
template <class Ops> static int tick(uint32_t gen, uint64_t now, Ops& ops) {
  if (!g_n.load(std::memory_order_relaxed)) return 0;
  if (!TryAcquireSRWLockExclusive(&g_tick_lk)) return 0;
  // the timers copied out (the tick's own arrays, kept between ticks under g_tick_lk: nothing large on the stack)
  enum { KEEP, DROP, FOUND };
  struct Snap {
    Arm a;
    int what;
  };
  static Snap* s_snap = nullptr;
  static uint32_t s_cap = 0;
  uint32_t n = 0;
  int ended = 0;
  bool room = true;
  AcquireSRWLockExclusive(&g_lk);
  const uint32_t clears = g_clears;
  uint32_t k = 0;
  for (uint32_t i = 0; i < g_narms; i++)
    if (g_arms[i].gen == gen) g_arms[k++] = g_arms[i];   // (another stage's timer goes)
  g_narms = k;
  if (g_narms > s_cap) {
    uint32_t want = s_cap ? s_cap : 64;
    while (want < g_narms) want *= 2;
    Snap* b = static_cast<Snap*>(realloc(s_snap, (size_t)want * sizeof(Snap)));
    if (b) s_snap = b, s_cap = want;
    else room = false;
  }
  if (room)
    for (; n < g_narms; n++) s_snap[n] = {g_arms[n], KEEP};
  count_locked();
  ReleaseSRWLockExclusive(&g_lk);
  // the waiting timers looked up in one walk of the enemies: by net id, the snapshot's place + 1 (all 0 between ticks)
  static uint32_t s_at[0x10000];
  uint32_t waiting = 0;
  for (uint32_t j = 0; j < n; j++)
    if (const Arm& a = s_snap[j].a; !a.obj && !s_at[a.id & 0xFFFF]) s_at[a.id & 0xFFFF] = j + 1, waiting++;
  if (waiting) {
    uint32_t left = waiting;
    ops.each_stoned([&](uint32_t id, uint32_t obj, uint32_t handle) {
      const uint32_t at = s_at[id & 0xFFFF];
      if (at && obj && !s_snap[at - 1].a.obj) {
        s_snap[at - 1].a.obj = obj, s_snap[at - 1].a.handle = handle, s_snap[at - 1].what = FOUND;
        left--;
      }
      return left != 0;
    });
    for (uint32_t j = 0; j < n; j++) s_at[s_snap[j].a.id & 0xFFFF] = 0;
  }
  for (uint32_t j = 0; j < n; j++) {
    Arm& a = s_snap[j].a;
    int& what = s_snap[j].what;
    if (!a.obj) {
      if (now > a.until) what = DROP;   // (its copy never stoned in time: the record goes)
      continue;
    }
    if (ops.state(a.obj, a.handle) != 1 || (a.mod && !ops.mod_on(a.mod))) {
      what = DROP;
      continue;
    }
    if (now >= a.end) {
      if (ops.end(a.obj)) what = DROP, ended++;
    }
  }
  AcquireSRWLockExclusive(&g_lk);
  // the first n timers are the snapshot's, in order (only the tick removes timers; takes and records meanwhile
  // extended them or were appended after them; after a clear() meanwhile there is nothing to write back)
  if (g_clears == clears && g_narms >= n) {
    uint32_t w = 0;
    for (uint32_t j = 0; j < g_narms; j++) {
      Arm a = g_arms[j];
      if (j < n) {
        const Arm& s = s_snap[j].a;
        if (a.gen == s.gen && a.id == s.id && a.mod == s.mod) {
          if (s_snap[j].what == DROP) continue;
          if (s_snap[j].what == FOUND && !a.obj) a.obj = s.obj, a.handle = s.handle;
        }
      }
      g_arms[w++] = a;
    }
    g_narms = w;
  }
  count_locked();
  ReleaseSRWLockExclusive(&g_lk);
  ReleaseSRWLockExclusive(&g_tick_lk);
  return ended;
}

}  // namespace estone
