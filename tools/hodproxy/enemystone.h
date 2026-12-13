// enemystone.h: hod.strike's status_seconds, a timed enemy stone (BEHAVIOUR_API_SPEC.md v0.73). The game never ends
// an enemy's stone by itself (it lasts until death or the cure-all 82257160), so the proxy keeps one timer per stoned
// enemy and ends the stone itself when it is due (features.h behaviour_stone_end, the stone part of 82257160 copied).
// Online, every machine holds its own copy of the enemy, stoned by the attacker's send mask (+560 bit 4 -> the
// receiver's +580 -> its 82241300), and no "stone ended" message exists: so the attacker's proxy sends a record
// {net id, tenths of a second} on the spawn-event channel (kind 11 / sub 1, the carrier of bh_net.h and enemysync.h:
// r4 = net id, r7 / r8 = the tenths low / high byte, r9 = 0, r10 = kRecordTag) and each receiver arms its own copy
// once that copy is stoned (or drops the record after kPendingMs). This file holds the game-free parts (the table, the
// packing, the send queue, the tick's decisions) so test_enemysync.cpp can run them offline; features.h does the game
// reads, writes and calls.
#pragma once
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <windows.h>

namespace estone {

constexpr uint32_t kRecordTag = 0x0E04;   // r10 (r9 = 0): beside enemysync's 0x0E01, the stream's 0x0E02 and the wide
                                          // maps hint's 0x0E03 (widemap.h); never a mod message (r9 a mod tag), a state
                                          // record (r10 0) or a held one (bit 15)
constexpr uint32_t kMaxTenths = 36000;    // 3600 s
constexpr int kMaxArms = 128;             // timers held at once (all mods; a stage seldom has 100 enemies)
constexpr int kMaxOut = 64;               // records waiting to be sent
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
static inline Packed pack(uint32_t id, uint32_t ds) { return {id & 0x0FFF, ds & 0xFF, (ds >> 8) & 0xFF}; }
// False: not a sane record (payloads are untrusted)
static inline bool unpack(uint32_t r4, uint32_t r7, uint32_t r8, uint32_t* id, uint32_t* ds) {
  r4 &= 0xFFFF;   // (the wire's u16)
  uint32_t t = (r7 & 0xFF) | (r8 & 0xFF) << 8;
  if ((r4 & 0xF000) || !t || t > kMaxTenths) return false;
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
static Arm g_arms[kMaxArms];
static Out g_out[kMaxOut];
static int g_nout = 0;                   // (under g_lk)
static SRWLOCK g_lk = SRWLOCK_INIT;
static std::atomic<int> g_n{0};          // armed or pending (the tick's quick skip)
static std::atomic<int> g_nout_any{0};   // records waiting (the same)

static void count_locked() {
  int n = 0;
  for (const Arm& a : g_arms) n += a.gen != 0;
  g_n.store(n, std::memory_order_relaxed);
}
// A free slot (the lock held): unused, or of another stage; -1 none
static int free_locked(uint32_t gen) {
  for (int i = 0; i < kMaxArms; i++)
    if (!g_arms[i].gen || g_arms[i].gen != gen) return i;
  return -1;
}

// The attacker's machine: a timed strike took obj to stone (take) or hit it while its timer runs (!take): armed, or the
// timer extended to the later end. False: not armed (an extension of an enemy no timer holds, or the table is full)
static bool arm_local(uint32_t gen, uint32_t obj, uint32_t handle, uint32_t id, const void* mod, uint64_t end, bool take) {
  bool ok = false;
  AcquireSRWLockExclusive(&g_lk);
  for (Arm& a : g_arms)
    if (a.gen == gen && a.obj == obj && a.handle == handle) {
      if (end > a.end) a.end = end;
      ok = true;
      break;
    }
  if (!ok && take) {
    int s = free_locked(gen);
    if (s >= 0) g_arms[s] = {gen, obj, handle, id & 0xFFFF, mod, end, 0}, ok = true;
  }
  count_locked();
  ReleaseSRWLockExclusive(&g_lk);
  return ok;
}
// Whether a timer holds obj now (the take hook's extension test, before it asks the strike)
static bool armed(uint32_t gen, uint32_t obj, uint32_t handle) {
  if (!g_n.load(std::memory_order_relaxed)) return false;
  bool yes = false;
  AcquireSRWLockShared(&g_lk);
  for (const Arm& a : g_arms) yes = yes || (a.gen == gen && a.obj == obj && a.handle == handle);
  ReleaseSRWLockShared(&g_lk);
  return yes;
}
// The attacker's machine, online: a record to send (the same id waiting: the longer kept). False: the queue is full
static bool queue(uint32_t gen, uint32_t id, uint32_t ds) {
  bool ok = false;
  AcquireSRWLockExclusive(&g_lk);
  for (int i = 0; i < g_nout && !ok; i++)
    if (g_out[i].id == (id & 0x0FFF) && g_out[i].gen == gen) {
      if (ds > g_out[i].ds) g_out[i].ds = ds;
      ok = true;
    }
  if (!ok && g_nout < kMaxOut) g_out[g_nout++] = {id & 0x0FFF, ds, gen}, ok = true;
  g_nout_any.store(g_nout, std::memory_order_relaxed);
  ReleaseSRWLockExclusive(&g_lk);
  return ok;
}
// The records of stage generation gen to send now (oldest first, at most cap); taken off the queue, with those of
// other stages (dropped: net ids are handed out again each stage)
static int take_out(uint32_t gen, Out* out, int cap) {
  if (!g_nout_any.load(std::memory_order_relaxed)) return 0;
  AcquireSRWLockExclusive(&g_lk);
  int n = 0, k = 0, i = 0;
  for (; i < g_nout && n < cap; i++)
    if (g_out[i].gen == gen) out[n++] = g_out[i];
  for (; i < g_nout; i++) g_out[k++] = g_out[i];   // (the rest stay queued, in order)
  g_nout = k;
  g_nout_any.store(g_nout, std::memory_order_relaxed);
  ReleaseSRWLockExclusive(&g_lk);
  return n;
}
// A receiver: another machine's record. Its timer for that net id (found or not yet) gets the later end; else a new one
// waits for this machine's copy to be stoned
static void receive(uint32_t gen, uint32_t id, uint32_t ds, uint64_t now) {
  uint64_t end = now + (uint64_t)ds * 100;
  bool done = false;
  AcquireSRWLockExclusive(&g_lk);
  for (Arm& a : g_arms)
    if (a.gen == gen && a.id == id) {   // (this machine's own timer of that enemy too: one timer, the later end)
      if (end > a.end) a.end = end;
      if (!a.obj) a.until = now + kPendingMs;
      done = true;
      break;
    }
  if (!done) {
    int s = free_locked(gen);
    if (s >= 0) g_arms[s] = {gen, 0, 0, id, nullptr, end, now + kPendingMs};
  }
  count_locked();
  ReleaseSRWLockExclusive(&g_lk);
}
// stage start / end, a test's reset: every timer and record goes
static void clear() {
  AcquireSRWLockExclusive(&g_lk);
  memset(g_arms, 0, sizeof g_arms);
  g_nout = 0;
  g_nout_any.store(0);
  count_locked();
  ReleaseSRWLockExclusive(&g_lk);
}

// The tick (a local player's update, features.h): each timer's decision, made with the game reads of `ops`, no lock held
// across them:
//   ops.find(id, &obj, &handle) -> bool: this machine's enemy with net id `id` that is stoned now (a receiver's timer)
//   ops.state(obj, handle) -> 1 still stoned and alive, 0 not (gone, another object there, dying, its stone ended)
//   ops.mod_on(mod) -> bool: the arming mod (its Mod record) is on
//   ops.end(obj) -> bool: the stone ended (the game call made); false: try again at the next tick
// Returns how many stones it ended.
template <class Ops> static int tick(uint32_t gen, uint64_t now, Ops& ops) {
  if (!g_n.load(std::memory_order_relaxed)) return 0;
  Arm snap[kMaxArms];
  int idx[kMaxArms], n = 0, ended = 0;
  AcquireSRWLockExclusive(&g_lk);
  for (int i = 0; i < kMaxArms; i++) {
    Arm& a = g_arms[i];
    if (!a.gen) continue;
    if (a.gen != gen) {
      a = {};
      continue;
    }
    snap[n] = a, idx[n++] = i;
  }
  count_locked();
  ReleaseSRWLockExclusive(&g_lk);
  enum { KEEP, DROP, FOUND };
  int what[kMaxArms];
  for (int k = 0; k < n; k++) {
    Arm& a = snap[k];
    what[k] = KEEP;
    if (!a.obj) {
      uint32_t obj = 0, handle = 0;
      if (ops.find(a.id, &obj, &handle) && obj) a.obj = obj, a.handle = handle, what[k] = FOUND;
      if (!a.obj) {
        if (now > a.until) what[k] = DROP;   // (its copy never stoned in time: the record goes)
        continue;
      }
    }
    if (ops.state(a.obj, a.handle) != 1 || (a.mod && !ops.mod_on(a.mod))) {
      what[k] = DROP;
      continue;
    }
    if (now >= a.end) {
      if (ops.end(a.obj)) what[k] = DROP, ended++;
    }
  }
  AcquireSRWLockExclusive(&g_lk);
  for (int k = 0; k < n; k++) {
    Arm& a = g_arms[idx[k]];
    const Arm& s = snap[k];
    // (only if the slot still holds that timer: a record or a take meanwhile may have extended it, never re-used it
    //  since only this tick frees slots of the current stage)
    if (a.gen != s.gen || a.id != s.id || a.mod != s.mod) continue;
    if (what[k] == DROP) a = {};
    else if (what[k] == FOUND && !a.obj) a.obj = s.obj, a.handle = s.handle;
  }
  count_locked();
  ReleaseSRWLockExclusive(&g_lk);
  return ended;
}

}  // namespace estone
