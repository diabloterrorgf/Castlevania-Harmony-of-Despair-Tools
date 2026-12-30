// bh_handles.h: the engine's handle table (spec v0.16/v0.17). Scripts see handles as Lua light userdata (or WASM i32,
// later) whose bits are kind | index | generation, so they compare and hash by value with no per-object cache and no
// weak tables. A stale handle (its slot freed or reused) or one of the wrong kind makes the call a no-op.
//   value (64 bits): bits 0-7 kind (never 0), 8-31 slot index (never 0), 32-63 generation (never 0)
// The generation is 32 bits (spec: >= 16) and a freed slot is reused only after 1 s (spec: >= 1 s), so a stale handle
// can't match a reused slot. Everything here is plain C under a short SRW leaf lock: no Lua call is ever made while
// it is held (v0.15 rule 1: callers copy what they need out, release, then build Lua values).
#pragma once
#include <windows.h>
#include <cstdint>
#include "bh_livemap.h"
#include "bh_stable.h"
#ifdef HOD_FORK_HOST
#include "../../../bh_values.h"   // (the WebAssembly tags of item and character values: handle_next_gen)
#endif

namespace bh {

enum Kind : uint8_t {
  K_NONE = 0,
  K_PLAYER,
  K_ENEMY,
  K_ACTOR,
  K_SHOT,
  K_STRIKE,
  K_HURTBOX,
  K_MODIFIER,
  K_RULE,
  K_CLAIM,
  K_TIMER,
  K_SOUND,
  K_HAZARD,
  K_RESULT,   // spend_mp's deferred result (v0.8)
  K_DATA,     // a hod.data view (v0.17: read directly by phase 1)
#ifdef HOD_FORK_HOST   // (OpenHoD's script values, src/hod/behaviour/bh_values.h: no slot in the table, so every look-up
  K_ITEM,     //  here refuses them)
  K_CHARACTER,
  K_TEXT,     //  (what hod.text gives: bh_values_api.h)
#endif
  K_MAX
};

static inline uint64_t handle_pack(Kind k, uint32_t index, uint32_t gen) {
  return (uint64_t)k | ((uint64_t)(index & 0xFFFFFF) << 8) | ((uint64_t)gen << 32);
}
static inline Kind handle_kind(uint64_t h) { return (Kind)(h & 0xFF); }
static inline uint32_t handle_index(uint64_t h) { return (uint32_t)(h >> 8) & 0xFFFFFF; }
#ifdef HOD_FORK_HOST
static const uint32_t kModTextTag = 0xFFFE0000u;   // (src/hod/textkeys.h kBase: what hod.text gives)
#endif
// The generation after g (never 0). OpenHoD: WebAssembly sees its low 16 bits as the high half of the handle's i32, where
// an api 2 module's item and character values, its texts and its shots have their tags, and where the names of handles past
// slot 65535 lie (kWasmWideTag): those generations are left out, so no handle reads as another value
static const uint32_t kWasmWideTag = 0x70000000u, kWasmWideMask = 0x0FFFFFFFu;
static inline uint32_t handle_next_gen(uint32_t g) {
  do {
    if (++g == 0) g = 1;
#ifdef HOD_FORK_HOST
  } while (bhfork::wasm_is_item((int32_t)(g << 16 | 1)) || bhfork::wasm_is_char((int32_t)(g << 16 | 1)) ||
           bhfork::wasm_is_shot((int32_t)(g << 16 | 1)) || (g << 16 & ~kWasmWideMask) == kWasmWideTag ||
           (g & 0xFFFF) == kModTextTag >> 16);
#else
  } while (0);
#endif
  return g;
}
static inline uint32_t handle_gen(uint64_t h) { return (uint32_t)(h >> 32); }

struct HandleSlot {
  uint32_t gen;       // current generation (bumped on release)
  uint8_t kind;       // K_NONE while free
  uint8_t pad;
  uint16_t mod;       // owning mod index (0xFFFF: the engine's own, e.g. players)
  uint64_t freed_ms;  // when it was released (reuse delay)
  uint64_t ref;       // engine payload: a game handle, a guest address or an engine index
  int32_t owner;      // owning player index (-1 none): limits count per owner (v0.3 B)
  uint32_t link;      // free: the slot freed after this one (0: the newest); live: its name in WebAssembly past slot 65535 (0: none given)
};
// A WebAssembly name of a handle past slot 65535 and the slot it was given for (wasm_handle_in)
struct WasmName {
  uint32_t name, index;
};

// Free slots are reused in the order they were freed, once 1 s old; until then the table goes on into never-used slots.
// Their memory is made as they are reached and never moves (bh_stable.h), so a table with every place there can be
// (kHandlesMost) costs what is used of it. A make() fails (the caller returns nil: a soft limit, v0.3 B) without memory,
// or with every place taken.
static const uint32_t kHandlesMost = 0xFFFFFF;   // (a handle names its slot in 24 bits)
#ifdef HOD_FORK_HOST
static const uint32_t kHandlesCap = kHandlesMost;
#else
static const uint32_t kHandlesCap = 1u << 16;   // (the older proxy)
#endif
struct HandleTable {
  SRWLOCK lk;
  Stable<HandleSlot> slots;   // slot 0 is never used
  uint32_t cap, used;   // cap 0: not made yet. used: slots ever handed out (1..used-1)
  uint32_t first, last, count;   // the freed slots, oldest first (HandleSlot::link), and how many
  uint32_t script;      // live handles of what scripts make (handle_of_script)
  uint64_t reuse_ms;    // 1000
  LiveMap<WasmName, &WasmName::name> wide;   // the names given past slot 65535
  uint32_t wide_n;      // the last of them
};

static bool handles_init(HandleTable& t, uint32_t cap) {
  if (cap < 2 || cap > kHandlesMost) return false;
  t.lk = SRWLOCK_INIT;
  t.slots.reset();
  t.wide.clear();
  t.cap = cap;
  t.used = 1;
  t.first = t.last = t.count = 0;
  t.script = 0;
  t.wide_n = 0;
  t.reuse_ms = 1000;
  return t.slots.at(0) != nullptr;
}
// (t.lk held exclusively) A live slot set free, behind the others
static void handle_free_locked(HandleTable& t, uint32_t i, uint64_t now_ms) {
  HandleSlot& s = t.slots[i];
  s.kind = K_NONE;
  s.gen = handle_next_gen(s.gen);
  s.freed_ms = now_ms;
  s.ref = 0;
  s.link = 0;
  if (t.count++) t.slots[t.last].link = i;
  else t.first = i;
  t.last = i;
}

// The table is one for all mods. What scripts make in any number on OpenHoD (rules, claims, strikes, sounds, boxes) never
// takes its last quarter, which stays for the game's objects: a mod that makes rules without end is told nil, and the
// others still get the enemies and shots that appear
static bool handle_of_script(Kind k) { return k != K_PLAYER && k != K_ENEMY && k != K_ACTOR && k != K_SHOT; }
static uint32_t handle_most(const HandleTable& t, Kind k) {
#ifdef HOD_FORK_HOST
  return handle_of_script(k) ? t.cap / 4 * 3 : t.cap;
#else
  (void)k;
  return t.cap;   // (the older proxy: its counts end far below)
#endif
}

// A new handle of kind k, or 0 when none can be given (full, or every free slot freed less than 1 s ago)
static uint64_t handle_make(HandleTable& t, Kind k, uint16_t mod, int32_t owner, uint64_t ref, uint64_t now_ms) {
  if (k == K_NONE || k >= K_MAX || !t.cap) return 0;
  AcquireSRWLockExclusive(&t.lk);
  uint32_t i = 0;
  const uint32_t most = handle_most(t, k);
  if (handle_of_script(k) && t.script >= most) {
    ReleaseSRWLockExclusive(&t.lk);
    return 0;
  }
  if (t.count && now_ms - t.slots[t.first].freed_ms >= t.reuse_ms) {
    i = t.first;
    t.first = t.slots[i].link;
    t.count--;
  } else if (t.used < most && t.slots.at(t.used)) {
    i = t.used++;
    t.slots[i].gen = 0;
  }
  uint64_t h = 0;
  if (i) {
    HandleSlot& s = t.slots[i];
    s.gen = handle_next_gen(s.gen);
    s.kind = k;
    s.mod = mod;
    s.owner = owner;
    s.ref = ref;
    s.link = 0;
    t.script += handle_of_script(k);
    h = handle_pack(k, i, s.gen);
  }
  ReleaseSRWLockExclusive(&t.lk);
  return h;
}

// Looks a handle up: true (and its slot copied out) only if it is live, of kind want (K_NONE: any) and current
static bool handle_get(HandleTable& t, uint64_t h, Kind want, HandleSlot* out) {
  uint32_t i = handle_index(h);
  Kind k = handle_kind(h);
  if (!i || i >= t.cap || k == K_NONE || k >= K_MAX || (want != K_NONE && k != want)) return false;
  AcquireSRWLockShared(&t.lk);
  bool ok = false;
  if (i < t.used) {
    const HandleSlot& s = t.slots[i];
    ok = s.kind == k && s.gen == handle_gen(h);
    if (ok && out) *out = s;
  }
  ReleaseSRWLockShared(&t.lk);
  return ok;
}

// Sets a live handle's owning player (a player's handle made by its spawn before its update named its index)
static bool handle_set_owner(HandleTable& t, uint64_t h, int32_t owner) {
  uint32_t i = handle_index(h);
  Kind k = handle_kind(h);
  if (!i || i >= t.cap || k == K_NONE || k >= K_MAX) return false;
  AcquireSRWLockExclusive(&t.lk);
  bool ok = i < t.used && t.slots[i].kind == k && t.slots[i].gen == handle_gen(h);
  if (ok) t.slots[i].owner = owner;
  ReleaseSRWLockExclusive(&t.lk);
  return ok;
}

// A handle as WebAssembly sees it (spec §8.3: i32 with generation): its slot index (16 bits) and the low 16 bits of its
// generation; never 0 (slot 0 is never used). A slot past 65535 (OpenHoD) doesn't fit: a live handle there gets a name
// when a module is first given it, a number of 28 bits under kWasmWideTag that no other handle gets before all of them
// were given. 0: the handle is no longer live, or no memory (nil, as for a handle that never was)
static int32_t wasm_handle_in(HandleTable& t, uint64_t h) {
  const uint32_t i = handle_index(h);
  if (i <= 0xFFFF) return (int32_t)(i | (handle_gen(h) & 0xFFFF) << 16);
#ifdef HOD_FORK_HOST
  uint32_t name = 0;
  AcquireSRWLockExclusive(&t.lk);
  if (i < t.used && t.slots[i].kind == handle_kind(h) && t.slots[i].gen == handle_gen(h)) {
    HandleSlot& s = t.slots[i];
    const auto live = [&t](const WasmName& e) { return t.slots[e.index].kind != K_NONE && t.slots[e.index].link == e.name; };
    while (!s.link) {
      const uint32_t n = kWasmWideTag | (++t.wide_n & kWasmWideMask);
      WasmName* e = t.wide.find(n);
      if (e && live(*e)) continue;   // (after 268 million: a handle that kept its name all along)
      if (!e) e = t.wide.put(n, live);
      if (!e) break;
      e->index = i, s.link = n;
    }
    name = s.link;
  }
  ReleaseSRWLockExclusive(&t.lk);
  return (int32_t)name;
#else
  (void)t;
  return 0;   // (the older proxy: its table ends there)
#endif
}
// The live handle a WASM i32 names (wasm_handle_in's inverse: the slot's current handle when its generation's low 16 bits
// match, or the one that name was given), or 0
static uint64_t handle_of_wasm_in(HandleTable& t, int32_t w) {
  uint32_t i = (uint32_t)w & 0xFFFF;
  const uint32_t g = (uint32_t)w >> 16;
  uint64_t h = 0;
  AcquireSRWLockShared(&t.lk);
#ifdef HOD_FORK_HOST
  if (((uint32_t)w & ~kWasmWideMask) == kWasmWideTag) {
    if (const WasmName* e = t.wide.find((uint32_t)w); e && t.slots[e->index].kind != K_NONE && t.slots[e->index].link == e->name)
      h = handle_pack((Kind)t.slots[e->index].kind, e->index, t.slots[e->index].gen);
    i = 0;
  }
#endif
  if (i && i < t.used && t.slots[i].kind != K_NONE && (t.slots[i].gen & 0xFFFF) == g)
    h = handle_pack((Kind)t.slots[i].kind, i, t.slots[i].gen);
  ReleaseSRWLockShared(&t.lk);
  return h;
}

// Frees a live handle's slot (its generation moves on: every copy of the handle goes stale at once)
static bool handle_release(HandleTable& t, uint64_t h, uint64_t now_ms) {
  uint32_t i = handle_index(h);
  if (!i || i >= t.cap) return false;
  AcquireSRWLockExclusive(&t.lk);
  bool ok = i < t.used && t.slots[i].kind != K_NONE && t.slots[i].kind == handle_kind(h) && t.slots[i].gen == handle_gen(h);
  if (ok) {
    t.script -= handle_of_script((Kind)t.slots[i].kind);
    handle_free_locked(t, i, now_ms);
  }
  ReleaseSRWLockExclusive(&t.lk);
  return ok;
}

// Frees every handle a mod owns (its fail-closed undo, v0.2 §2); calls fn(slot copy) for each first, outside the lock
// is the caller's job: fn here must not call Lua or take locks (it only records what to undo).
template <class F>
static int handle_release_mod(HandleTable& t, uint16_t mod, uint64_t now_ms, F fn) {
  int n = 0;
  if (!t.cap) return 0;
  AcquireSRWLockExclusive(&t.lk);
  for (uint32_t i = 1; i < t.used; i++) {
    HandleSlot& s = t.slots[i];
    if (s.kind == K_NONE || s.mod != mod) continue;
    fn(s, handle_pack((Kind)s.kind, i, s.gen));
    t.script -= handle_of_script((Kind)s.kind);
    handle_free_locked(t, i, now_ms);
    n++;
  }
  ReleaseSRWLockExclusive(&t.lk);
  return n;
}

// Live handles of one kind a mod's owner holds (limits per owner, v0.3 B)
static int handle_count(HandleTable& t, uint16_t mod, int32_t owner, Kind k) {
  int n = 0;
  if (!t.cap) return 0;
  AcquireSRWLockShared(&t.lk);
  for (uint32_t i = 1; i < t.used; i++) {
    const HandleSlot& s = t.slots[i];
    n += s.kind == k && s.mod == mod && s.owner == owner;
  }
  ReleaseSRWLockShared(&t.lk);
  return n;
}

}  // namespace bh
