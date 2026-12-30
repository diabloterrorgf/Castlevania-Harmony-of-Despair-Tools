// bh_objects.h: the game objects scripts can name (spec §4, §5.1, v0.16/v0.17 handles, v0.3 C queues): a registry
// from an object's guest address to its handle, and the queue of object events (spawn, remove, death) that the
// proxy's hooks push from any worker, inside game locks too, and the engine drains at its next global frame point.
//   - one handle per live object: K_PLAYER, K_ENEMY, K_ACTOR or K_SHOT (the hook says which), made at its first
//     sighting (a spawn, a death, a player's update); an address seen again with another kind is a new object (the
//     old handle is released first); a remove releases it (every copy of the handle goes stale at once);
//   - stage_start and stage_end release every handle: none outlives its stage;
//   - an open-addressing table on the heap under one SRW lock, nothing called under it but the handle table's leaf
//     lock and the heap: 8192 slots at first, doubled when it would pass 3/4 full (up to 131072 slots), so the bound
//     is the engine's handle table (65,536 handles, the WASM 16-bit index), not this table;
//   - the queue grows (bh_evqueue.h; it held 1024 before, v0.3 C, and dropped the newest): the drain runs the events
//     in order while the frame's script budget lasts and keeps the rest for the next frame; only an event that finds no
//     memory is dropped, counted and logged at stage_end. Hooks only push: no script runs inside a game lock (v0.5).
#pragma once
#include <windows.h>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include "bh_handles.h"
#include "bh_clock.h"
#include "bh_evqueue.h"

namespace bh {

static HandleTable g_handles;   // (the engine's handle table: handles_init at boot)
static uint64_t handle_of_wasm(int32_t w) { return handle_of_wasm_in(g_handles, w); }
static int32_t wasm_handle(uint64_t h) { return wasm_handle_in(g_handles, h); }

static const uint32_t kObjSlots0 = 8192;          // (the first table)
static const uint32_t kObjSlotsMax = 1u << 17;     // (3/4 of it is past the 65,535 objects the game can have at once)
static const uint32_t kObjTomb = 1;   // (a removed slot: guest addresses are 4-aligned, never 1)

struct ObjSlot {
  uint32_t guest;   // 0 free, kObjTomb removed
  uint8_t kind;
  uint64_t h;
  uint8_t early;    // 1: made by a script call before the object's spawn event was drained (that event adopts it);
                    // 2: a script call's handle of an object that gets no events (hod.exists drops it once gone)
};
static ObjSlot* g_objs;               // (g_nslots slots, a power of two; null until the first object)
static uint32_t g_nslots, g_slot_shift;   // slots; 32 - log2(slots), for the hash
static uint32_t g_nobjs, g_ntombs;   // live entries; removed slots (a lookup of an unknown address probes past them)
static SRWLOCK g_objs_lk = SRWLOCK_INIT;

static inline uint32_t obj_hash(uint32_t guest) { return ((guest >> 2) * 2654435761u) >> g_slot_shift; }   // (top bits)

// Under g_objs_lk (exclusive): the live entries put into a clean table of n slots (n a power of two, at least 4/3 of
// the live entries); false (the table unchanged) when the heap refuses it
static bool obj_rehash(uint32_t n) {
  ObjSlot* t = (ObjSlot*)calloc(n, sizeof(ObjSlot));
  if (!t) return false;
  uint32_t shift = 32;
  for (uint32_t v = n; v > 1; v >>= 1) shift--;
  for (uint32_t k = 0; k < g_nslots; k++) {
    if (g_objs[k].guest <= kObjTomb) continue;
    uint32_t i = ((g_objs[k].guest >> 2) * 2654435761u) >> shift;
    while (t[i].guest) i = (i + 1) & (n - 1);
    t[i] = g_objs[k];
  }
  free(g_objs);
  g_objs = t;
  g_nslots = n;
  g_slot_shift = shift;
  g_ntombs = 0;
  return true;
}

// Under g_objs_lk (exclusive): marks slot s removed; past an eighth of the table in removed slots, the live entries
// are put back into a clean table (a long stage of many shots would otherwise make every miss probe the whole table)
static void obj_tomb(int s) {
  g_objs[s].guest = kObjTomb;
  g_nobjs--;
  if (++g_ntombs > g_nslots / 8) obj_rehash(g_nslots);   // (refused: the tombs stay, lookups still right)
}

static inline bool obj_kind_ok(Kind k) { return k == K_PLAYER || k == K_ENEMY || k == K_ACTOR || k == K_SHOT; }

static const char* obj_kind_name(Kind k) {
  switch (k) {
    case K_PLAYER: return "player";
    case K_ENEMY: return "enemy";
    case K_ACTOR: return "actor";
    case K_SHOT: return "shot";
    default: return "";
  }
}

static Kind obj_kind_of_name(const char* s) {
  for (Kind k : {K_PLAYER, K_ENEMY, K_ACTOR, K_SHOT})
    if (!strcmp(s, obj_kind_name(k))) return k;
  return K_NONE;
}

// The slot of guest, or -1 (under g_objs_lk)
static int obj_slot(uint32_t guest) {
  if (!g_objs) return -1;
  for (uint32_t i = obj_hash(guest), n = 0; n < g_nslots; i = (i + 1) & (g_nslots - 1), n++) {
    if (g_objs[i].guest == guest) return (int)i;
    if (!g_objs[i].guest) return -1;
  }
  return -1;
}

// The live handle of the object at guest (any kind), or 0
static uint64_t obj_find(uint32_t guest, Kind* kind = nullptr) {
  if (guest <= kObjTomb) return 0;
  AcquireSRWLockShared(&g_objs_lk);
  int s = obj_slot(guest);
  uint64_t h = s >= 0 ? g_objs[s].h : 0;
  if (s >= 0 && kind) *kind = (Kind)g_objs[s].kind;
  ReleaseSRWLockShared(&g_objs_lk);
  return h;
}

// The handle of the object at guest as kind k, made when it has none (or had one of another kind: released first).
// owner: the player index for K_PLAYER (-1 otherwise). 0 when the handle table is full (or the heap refuses a bigger
// table).
static uint64_t obj_get(uint32_t guest, Kind k, int32_t owner = -1, uint8_t early = 0) {
  if (guest <= kObjTomb || !obj_kind_ok(k)) return 0;
  Kind have = K_NONE;
  uint64_t h = obj_find(guest, &have);
  if (h && have == k) {
    // (a player's handle made by its spawn event has no player index yet: its update names it, which hod.heal,
    //  hod.add_mastery and draw_body's owner need; game test 2026-11-29: heals were refused)
    HandleSlot hs;
    if (owner >= 0 && handle_get(g_handles, h, k, &hs) && hs.owner != owner) handle_set_owner(g_handles, h, owner);
    return h;
  }
  AcquireSRWLockExclusive(&g_objs_lk);
  int s = obj_slot(guest);
  if (s >= 0 && g_objs[s].kind == k) {   // (made by another worker meanwhile)
    h = g_objs[s].h;
    ReleaseSRWLockExclusive(&g_objs_lk);
    return h;
  }
  if (s >= 0) {   // (the address now holds another kind of object: the old one is gone)
    handle_release(g_handles, g_objs[s].h, now_ms());
    obj_tomb(s);
  }
  h = 0;
  // (room: at most 3/4 of the slots live; a fuller table doubles)
  bool room = g_objs && g_nobjs + 1 <= g_nslots / 4 * 3;
  if (!room) {
    uint32_t n = g_objs ? g_nslots * 2 : kObjSlots0;
    room = n <= kObjSlotsMax && obj_rehash(n);
  }
  if (room && (h = handle_make(g_handles, k, 0xFFFF, owner, guest, now_ms()))) {
    uint32_t i = obj_hash(guest);
    while (g_objs[i].guest > kObjTomb) i = (i + 1) & (g_nslots - 1);
    if (g_objs[i].guest == kObjTomb) g_ntombs--;
    g_objs[i] = {guest, (uint8_t)k, h, early};   // (the mark only on a handle made here, under the same lock)
    g_nobjs++;
  }
  ReleaseSRWLockExclusive(&g_objs_lk);
  return h;
}

// A handle a script call makes for an object it just made (hod.spawn_shot, hod.cast_skill, hod.soul_orb): the object's
// spawn event, queued during the game call and drained at the next frame point, adopts it (obj_adopt_early) instead of
// taking it for a lost remove's. Only for objects that get spawn events (their kind's flags), else the mark would let a
// later object at the same address adopt a dead one's handle.
static uint64_t obj_get_early(uint32_t guest, Kind k) { return obj_get(guest, k, -1, 1); }
// Whether the live handle h at guest carries the early mark (cleared: one spawn event adopts it)
static bool obj_adopt_early(uint32_t guest, uint64_t h) {
  AcquireSRWLockExclusive(&g_objs_lk);
  int s = obj_slot(guest);
  bool yes = s >= 0 && g_objs[s].h == h && g_objs[s].early == 1;
  if (yes) g_objs[s].early = 0;
  ReleaseSRWLockExclusive(&g_objs_lk);
  return yes;
}

// A handle of an object that gets no events (early mark 2), taken out of the registry when it is still h's: true then
static bool obj_forget_eventless(uint32_t guest, uint64_t h) {
  AcquireSRWLockExclusive(&g_objs_lk);
  int s = obj_slot(guest);
  bool yes = s >= 0 && g_objs[s].h == h && g_objs[s].early == 2;
  if (yes) obj_tomb(s);
  ReleaseSRWLockExclusive(&g_objs_lk);
  return yes;
}

// Takes the object at guest out of the registry: its handle (still live: the caller releases it after the remove
// event), or 0
static uint64_t obj_forget(uint32_t guest) {
  if (guest <= kObjTomb) return 0;
  AcquireSRWLockExclusive(&g_objs_lk);
  int s = obj_slot(guest);
  uint64_t h = 0;
  if (s >= 0) {
    h = g_objs[s].h;
    obj_tomb(s);
  }
  ReleaseSRWLockExclusive(&g_objs_lk);
  return h;
}

// stage_start / stage_end: every object handle goes stale; the table starts empty (tombstones cleared)
static void obj_release_all() {
  AcquireSRWLockExclusive(&g_objs_lk);
  uint64_t t = now_ms();
  for (uint32_t i = 0; i < g_nslots; i++) {   // (the table keeps its size: a stage's peak is likely the next one's)
    if (g_objs[i].guest > kObjTomb) handle_release(g_handles, g_objs[i].h, t);
    g_objs[i] = {};
  }
  g_nobjs = 0;
  g_ntombs = 0;
  ReleaseSRWLockExclusive(&g_objs_lk);
}

// --- the queue of object events ---------------------------------------------------------------------------------------

struct ObjEvent {
  uint8_t ev;     // EV_SPAWN, EV_REMOVE, EV_DEATH, EV_REVIVE, EV_HIT (bh_lua.h)
  uint8_t kind;
  uint8_t kind2;  // EV_HIT: the attacker's kind (K_NONE: none known)
  uint32_t guest;
  uint32_t guest2;   // EV_HIT: the attacker (0: none known)
  float amount;      // EV_HIT: HP lost
  uint32_t bits;     // EV_HIT: the attack's element and status bits; EV_NET: mod tag << 16 | name tag
  uint32_t strike;   // EV_HIT: the strike's tag (slot << 20 | generation; 0: not a strike's hit, bh_strike.h)
};
static EvQueue<ObjEvent> g_objq;   // (drained by ev_obj_drain under g_global_lk)

// From a hook (any worker, any lock held): queues the event (dropped, and counted, only when no memory is left)
static void obj_push(uint8_t ev, uint32_t guest, Kind k, uint32_t guest2 = 0, Kind k2 = K_NONE, float amount = 0,
                     uint32_t bits = 0, uint32_t strike = 0) {
  if (guest <= kObjTomb) return;
  g_objq.push({ev, (uint8_t)k, (uint8_t)k2, guest, guest2, amount, bits, strike});
}

static void obj_queue_clear() { g_objq.clear(); }

}  // namespace bh
