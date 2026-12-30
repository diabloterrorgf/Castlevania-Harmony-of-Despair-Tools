// bh_events.h: the first game events (spec §2, §5.1, v0.5, v0.6 C, v0.17): stage_start, stage_end, and the global
// frame and tick (player nil), driven by the proxy's hooks (hodproxy.cpp):
//   - stage_start: the stage task's enter (H5, sub_82479490, stage vtable 0x821E9E34 +16), after the game's own
//     enter (the stage loads in the task's next updates, so handlers registered here see its spawns);
//   - stage_end: the stage task's leave (sub_82479568, the same vtable: FAST_PLAY.md §1), before the game's own leave;
//   - a frame mark: the stage task's update (sub_82479620): only bumps a counter, no script runs there;
//   - per player (filter={player=h}, or player=true for every player: an extension until mods can get handles),
//     after the global work below: frame (player, dt) then tick (player, 1/60) x n in each player's own update, on
//     its worker, under the owner scope (v0.10: the long lock wait applies); handlers with a player filter run only
//     here, those without it only in the global frame. Player handles (K_PLAYER, the guest object's address as ref,
//     owner = the player index at +0x938) are made at a player's first update and released at stage_end, so a
//     handle never outlives its stage. Lua only for now (WASM `on` has no filter);
//   - frame (nil, dt) then tick (nil, 1/60) x n and the timers (timers_run, after each tick): in the first player
//     update (sub_8244FFF8) of each marked frame, after the game's own update, on that worker (one per frame, an
//     atomic exchange, v0.6 C); dt is that update's f1 (seconds; clamped to 0..0.25). Ticks are 60 Hz from the
//     frames' time, at most 4 per frame (the rest dropped). A frame without a player update (menus, loading, a
//     paused game if the game skips player updates then: to check in game) runs no frame, tick or timer.
// One chain per event across all mods (§2): every mod's handlers of the event, Lua and WASM, sorted by (order, load
// order, registration), each its own entry under its mod's lock (WAIT_OTHER: 2 ms; a busy lock skips that handler
// this time and counts it; stage events wait up to 100 ms, then the mod fails closed: a stage without its
// stage_start would be worse, v0.17). stage_start entries get the load budgets (v0.17); hod.on / WASM `on` are open
// only inside them (and at load). The stage clear (stage-scoped handlers and timers) runs for every mod before
// stage_start's chain and after stage_end's.
// Deferred work (item 6, bh_deferred.h): a non-blocking event's handler that can't run now (its mod's lock is busy, or
// this worker holds another mod's) is queued for its owner instead of skipped (v0.7 E): the player's own events for
// that player, the rest for the global owner; the queues drain at the end of each player's update (its own), at the
// end of the global frame and at the menu frame point (the global one), each entry under its mod's lock in queue
// order (a still-busy lock leaves the rest for the next drain); actions run there with no mod lock held. Stage start
// and end drop every queue.
#pragma once
#include <atomic>
#include <memory>
#include <string>
#include "bh_loader.h"
#include "bh_hitlocks.h"   // (a collision query and its handlers' locks)

namespace bh {

static const double kTickSeconds = 1.0 / 60.0;
static const int kMaxTicksPerFrame = 4;

struct ChainEntry {
  int32_t order;
  uint16_t mod;     // load order
  uint32_t seq;     // the mod's registration order
  int32_t wasm;     // -1: the mod's Lua state; else its WASM module's index
  int32_t slot;     // WASM: the handler's slot in the module
  uint8_t miss;     // Lua: the handler's declared answer when it can't run (cast)
  int32_t fkind, findex;   // Lua: its filter's cast kind / index (-1: any; item events: the item type / index)
  bool miss_only;           // a busy mod's declared miss (cast, item_use, pickup): applied, never run
  uint8_t result;           // Lua: the handler's result= (item_use / pickup: a run that returns no answer)
#ifdef HOD_FORK_HOST
  const bhfork::Owners* who = nullptr;   // (api 2: whose players the handler hears, for its declared miss)
#endif
};

// A chain of handlers being run, in a buffer of its own for as long as the scope lives: one buffer per thread and
// nesting depth (a handler's game call may fire another event on the same thread), kept for that thread's next chain.
// It grows while the chain is built; nobody keeps a pointer to an entry.
struct ChainBuf {
  ChainEntry* e;
  int cap;
  uint16_t* left;   // the mods ev_chain left out (their indexes)
  int left_cap;
  ChainBuf* next;   // the thread's free buffers
};
static volatile LONG g_chain_tls = (LONG)TLS_OUT_OF_INDEXES;   // (no function-local static: its guard needs TLS)
static std::atomic<bool> g_chain_lost{false};
template <class T>
static bool chain_grow(T*& p, int& cap, int first) {
  int want = cap ? cap * 2 : first;
  size_t bytes = sizeof(T) * (size_t)want;
  void* q = p ? HeapReAlloc(GetProcessHeap(), 0, p, bytes) : HeapAlloc(GetProcessHeap(), 0, bytes);
  if (!q) return g_chain_lost.store(true), false;   // (no memory: said at the stage's end)
  p = (T*)q, cap = want;
  return true;
}
class ChainScope {
 public:
  explicit ChainScope(bool want = true) {
    if (!want) return;
    DWORD err = GetLastError();   // (TlsGetValue clears it: game code may be between a call and its check)
    if ((DWORD)g_chain_tls == TLS_OUT_OF_INDEXES) {
      DWORD t = TlsAlloc();
      if (t != TLS_OUT_OF_INDEXES && InterlockedCompareExchange(&g_chain_tls, (LONG)t, (LONG)TLS_OUT_OF_INDEXES) !=
                                         (LONG)TLS_OUT_OF_INDEXES)
        TlsFree(t);
    }
    slot_ = (DWORD)g_chain_tls;
    if (slot_ != TLS_OUT_OF_INDEXES) b_ = (ChainBuf*)TlsGetValue(slot_);
    if (b_) TlsSetValue(slot_, b_->next);
    else b_ = (ChainBuf*)HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, sizeof(ChainBuf));
    SetLastError(err);
  }
  ~ChainScope() {
    if (!b_) return;
    DWORD err = GetLastError();
    if (slot_ != TLS_OUT_OF_INDEXES) {
      b_->next = (ChainBuf*)TlsGetValue(slot_);
      TlsSetValue(slot_, b_);
    } else {
      if (b_->e) HeapFree(GetProcessHeap(), 0, b_->e);
      if (b_->left) HeapFree(GetProcessHeap(), 0, b_->left);
      HeapFree(GetProcessHeap(), 0, b_);
    }
    SetLastError(err);
  }
  ChainScope(const ChainScope&) = delete;
  ChainScope& operator=(const ChainScope&) = delete;
  explicit operator bool() const { return b_ != nullptr; }
  ChainEntry& operator[](int i) const { return b_->e[i]; }
  void clear() { n = nleft = 0; }
  void push(const ChainEntry& x) {
    if (b_ && (n < b_->cap || chain_grow(b_->e, b_->cap, 64))) b_->e[n++] = x;
  }
  void leave_out(int mod) {
    if (b_ && (nleft < b_->left_cap || chain_grow(b_->left, b_->left_cap, 64))) b_->left[nleft++] = (uint16_t)mod;
  }
  int left(int i) const { return b_->left[i]; }
  int n = 0, nleft = 0;

 private:
  ChainBuf* b_ = nullptr;
  DWORD slot_ = TLS_OUT_OF_INDEXES;
};

// The players seen this stage: their handles and their own tick time (each touched by its own update only)
static const int kMaxPlayers = 16;
static_assert(kMaxPlayers == kOwnerGlobal && kDrawOwners == kOwnerGlobal && kMaxNetOwners == kOwnerGlobal &&
                  kBudgetOwners == kDeferOwners,
              "every table by owner has owner_of_number's slots");
struct PlayerSlot {
  uint32_t guest;   // the player object's guest address (0: free)
  uint64_t h;
  double tick_acc;
  float hp;         // its HP after its last update (NaN: not read yet): death and revive are its changes
  uint32_t last_held;   // the held buttons its last update saw (after any input handler): replaced edges' base
  bool equip_seen, anim_seen;   // (the first reading of each only sets the baseline)
  uint32_t equip[15];   // the equipment words its last update saw (equip: their changes)
  uint32_t clip, anim_count;   // the body sprite's clip and frame-change counter its last update saw (anim)
};

// What the player update hook read after the game's update (features.h): the equipment and the body sprite
static const int kEquipSlots = 15;
struct PlayerReads {
  bool has_equip, has_anim;
  uint32_t equip[kEquipSlots];   // the equipment object's slot words (item ids)
  uint32_t clip, anim_count;     // body sprite +100 (clip), +88 (frame changes)
  int32_t frame, motion;         // body sprite +86 (the drawn frame, -1 after a restart), player +56 (the motion)
};
static PlayerSlot g_players[kMaxPlayers];
static SRWLOCK g_players_lk = SRWLOCK_INIT;

// The handle of the player object at guest (made at its first update this stage), or 0 when the table is full
static PlayerSlot* ev_player(uint32_t guest, int32_t index) {
  if (!guest) return nullptr;
  PlayerSlot* found = nullptr;
  AcquireSRWLockShared(&g_players_lk);
  for (int i = 0; i < kMaxPlayers && !found; i++)
    if (g_players[i].guest == guest) found = &g_players[i];
  ReleaseSRWLockShared(&g_players_lk);
  if (found) {   // (its object was removed and made again meanwhile: the registry's handle is the one that counts)
    uint64_t h = obj_find(guest);
    if (h != found->h) {
      AcquireSRWLockExclusive(&g_players_lk);
      if (found->guest == guest) *found = {guest, obj_get(guest, K_PLAYER, index), 0, std::nanf(""), 0};
      ReleaseSRWLockExclusive(&g_players_lk);
      hist_clear(guest);   // (G6: another object at that address: not its history)
      wclip_clear(guest);   // (nor its weapon clip)
      anchor_clear(guest);   // (nor its anchor)
      hurtbox_clear(guest);   // (nor its hurt boxes)
      isup_clear(guest);   // (nor its input mask)
    }
    return found->h ? found : nullptr;
  }
  AcquireSRWLockExclusive(&g_players_lk);
  for (int i = 0; i < kMaxPlayers && !found; i++)
    if (g_players[i].guest == guest) found = &g_players[i];
  for (int i = 0; i < kMaxPlayers && !found; i++)
    if (!g_players[i].guest) {
      uint64_t h = obj_get(guest, K_PLAYER, index);   // (the object registry's handle: the same one spawn gives)
      if (h) {
        g_players[i] = {guest, h, 0, std::nanf(""), 0};
        found = &g_players[i];
      }
      break;
    }
  ReleaseSRWLockExclusive(&g_players_lk);
  return found;
}

// stage_start / stage_end: the players, every object handle and the queued object events of the stage go
static void ev_players_release() {
  AcquireSRWLockExclusive(&g_players_lk);
  for (int i = 0; i < kMaxPlayers; i++) g_players[i] = {};
  ReleaseSRWLockExclusive(&g_players_lk);
  owners_release();
  obj_release_all();
  obj_queue_clear();
  body_art_clear();
}

static std::atomic<uint32_t> g_frame_done{0};   // (g_frame_no: bh_game.h)
static SRWLOCK g_global_lk = SRWLOCK_INIT;   // (one global frame at a time: the tick time below)
static double g_tick_acc;
static std::atomic<uint32_t> g_lock_skips{0};

static bool ev_ready() { return g_nmods > 0; }
static void ev_undo_all();   // (the fail-closed undo at the drain points, below)
static void char_fallen_note(Mod& m);   // (bh_character.h)

// (g_stage_gen, the stage generation: bh_game.h)

// A queued notification's class (v0.10): lossy ones are evicted first from a full queue
static uint8_t ev_note_class(uint8_t ev) {
  switch (ev) {
    case EV_SPAWN: case EV_REMOVE: case EV_DEATH: case EV_REVIVE: case EV_EQUIP: case EV_CAST: case EV_CAST_PRELOAD:
    case EV_CAST_FIRE: case EV_NET: case EV_HURTBOX_TOUCH:
    case EV_ROOM_CHANGED: case EV_BOSS_DEFEATED: case EV_STAGE_CLEARED: case EV_GIMMICK:   // (level events: once per change / run)
    case EV_BOSS_ROOM: case EV_SWITCHED:
    case EV_GRABBED: case EV_THROWN: case EV_THROW_LAND: case EV_THROW_HIT: case EV_GRAB_END:   // (once per moment)
      return DC_NOTE;
    default: return DC_LOSSY;   // (frame, tick, hit, anim, before/after_update, menu)
  }
}

// Queues one handler run of mod m for owner (seq: the handler, kSeqAll / kSeqFiltered; wasm: -1 Lua, >= 0 that
// module, -2 every handler); mud: the filter test's value (a kind byte, a handle, a screen code)
static void ev_queue(LoadedMod* m, int owner, uint8_t ev, const EmitArg* a, int nargs, uint32_t seq, int32_t wasm,
                     int32_t slot, EmitMatchFn match, uint64_t mud) {
  if (m->mod.off.load()) return;
  defer_notify(m->mod.defer, owner, ev_note_class(ev), ev, a, nargs, seq, wasm, slot, match, mud, g_stage_gen.load());
}
// hod.hurtbox's touch (bh_hurtbox.h hurtbox_touch_scan, outside every lock): hurtbox_touch(h, attacker, kind) queued
// for the owning mod's handlers at its owner's drain (the same update's end). attacker: the player or enemy behind the
// touching record (nil: a hazard, or none known); kind: its name (kEmitStrings; WASM gets 0-7)
static void touch_deliver(const TouchHit& t) {
  if (!ev_ready() || t.owner < 0 || t.owner >= kMaxPlayers) return;
  EmitArg a[3];
  a[0] = {EmitArg::HANDLE, {}};
  a[0].h = t.h;
  a[1] = {EmitArg::HANDLE, {}};
  a[1].h = !t.who ? 0 : t.who_kind == 1 ? obj_find(t.who) : t.who_kind == 2 ? obj_get(t.who, K_ENEMY) : 0;
  a[2] = {EmitArg::STR, {}};
  a[2].i = kTouchKindStr0 + t.kind;
  for (int i = 0; i < g_nmods; i++) {
    LoadedMod* m = g_mods[i];
    if (&m->mod != t.mod) continue;
    bool has = m->lua && (m->lua->event_mask & (1ull << EV_HURTBOX_TOUCH));
    for (int w = 0; w < m->nwasm && !has; w++) has = m->wasm[w] && (m->wasm[w]->event_mask & (1ull << EV_HURTBOX_TOUCH));
    if (has) ev_queue(m, t.owner, EV_HURTBOX_TOUCH, a, 3, kSeqAll, -2, 0, nullptr, 0);
  }
}
// The mods ev_chain left out of this chain (busy locks): each gets its whole handler set queued
static void ev_queue_left(const ChainScope& chain, int owner, uint8_t ev, const EmitArg* a, int nargs, uint32_t seq,
                          EmitMatchFn match, uint64_t mud) {
  for (int i = 0; i < chain.nleft; i++)
    ev_queue(g_mods[chain.left(i)], owner, ev, a, nargs, seq, seq == kSeqFiltered ? -1 : -2, 0, match, mud);
}

// Takes a mod's lock for an event: stage events wait up to 100 ms, then fail the mod closed. wc: the hook's wait
// class (the owner's own update: WAIT_OWNER_UPDATE)
static bool ev_lock(LoadedMod* m, uint8_t ev, WaitClass wc = WAIT_OTHER) {
  bool stage = ev == EV_STAGE_START || ev == EV_STAGE_END;
  int64_t end = qpc_now() + (int64_t)(100.0 * g_clock.qpc_per_ms);
  for (;;) {   // (a worker that may not wait now, e.g. inside a game critical section, gets BUSY at once: yield)
    LockResult r = modlock_acquire(m->mod.lock, &m->mod, wc);
    if (r == LOCK_OK) return true;
    if (!stage || r != LOCK_BUSY || qpc_now() >= end) break;
    SwitchToThread();
  }
  if (stage) {
    if (!m->mod.off.exchange(true))
      mod_log_must(m->mod, "turned off for the rest of this start: its lock was busy for 100 ms at %s", kEventNames[ev]);
  } else {
    g_lock_skips.fetch_add(1, std::memory_order_relaxed);
  }
  return false;
}

// The stage clear of one mod (under its lock): its stage-scoped Lua handlers and timers (lm_stage_clear), its WASM
// modules' stage handlers, and the WASM stage timers of a mod without Lua
static void ev_draws_clear(Mod& m);
static void ev_stage_clear(LoadedMod* m) {
  ev_draws_clear(m->mod);   // (a stage's draws never show in the next)
  rules_stage_clear(m->mod.rules);   // (stage rules and claims, body overrides)
  sound_find(m->mod, 0);   // (the last stage's sound handles go stale: bh_sound.h; g_stage_gen has moved on)
  if (m->lua) lm_stage_clear(m->lua), lm_vars_clear(m->lua);
  else timers_stage_clear(m->mod.timers);
  for (int w = 0; w < m->nwasm; w++) wm_stage_clear(m->wasm[w], m->mod);
}

// The chain of event ev now: every live mod's handlers, sorted by (order, load order, registration). Each mod's
// arrays are read under its lock (another worker may be registering or stage-clearing them); a mod whose lock is busy
// is left out of this chain (counted). per_player: only the Lua handlers with a filter (the per-player frame/tick).
// A cast / item_use / pickup chain also gets, for a mod whose lock is busy, its declared misses (lock-free, miss_only). out's left-out list:
// the mods left out that have handlers of ev, for their notifications to be queued (ev_queue_left).
static int ev_chain(uint8_t ev, ChainScope& out, bool per_player = false, WaitClass wc = WAIT_OTHER) {
  out.clear();
  for (int i = heard_next(ev, -1); i >= 0; i = heard_next(ev, i)) {   // (only the mods that hear it: bh_loader.h)
    LoadedMod* m = g_mods[i];
    if (m->mod.off.load() || (per_player && !m->lua)) continue;
    if (!ev_lock(m, ev, wc)) {
      bool has = (m->lua && (m->lua->event_mask & (1ull << ev)));
      for (int w = 0; w < m->nwasm && !has && !per_player; w++) has = m->wasm[w] && (m->wasm[w]->event_mask & (1ull << ev));
      if (has) out.leave_out(i);
      if ((ev == EV_CAST || ev == EV_ITEM_USE || ev == EV_PICKUP) && m->lua)
        for (LONG d = 0, nd = InterlockedCompareExchange(&m->lua->ncast_misses, 0, 0); d < nd; d++) {
          const CastMissDecl& c = m->lua->cast_misses[d];
          if (c.event != ev) continue;
          ChainEntry x = {c.order, (uint16_t)i, c.seq, -1, 0, c.miss, c.fkind, c.findex, true, c.miss};
#ifdef HOD_FORK_HOST
          x.who = c.who;
#endif
          out.push(x);
        }
      if (ev == EV_CAST || ev == EV_ITEM_USE || ev == EV_PICKUP)   // (WASM on_miss, parity 2d: the same, no filter)
        for (int w = 0; w < m->nwasm; w++)
          if (WasmMod* wm = m->wasm[w])
            for (LONG d = 0, nd = InterlockedCompareExchange(&wm->nmisses, 0, 0); d < nd; d++) {
              const WasmMissDecl& c = wm->misses[d];
              if (c.event != ev) continue;
              ChainEntry x = {c.order, (uint16_t)i, c.seq, -1, 0, c.miss, -1, -1, true, c.miss};
#ifdef HOD_FORK_HOST
              x.who = wm->who;
#endif
              out.push(x);
            }
      continue;
    }
    if (LuaMod* lm = m->lua)
      for (int h = 0; h < lm->nhandlers; h++)
        if (lm->handlers[h].event == ev && (!per_player || lm->handlers[h].filter_ref != LUA_NOREF)) {
          ChainEntry x = {lm->handlers[h].order, (uint16_t)i, lm->handlers[h].seq, -1, 0, lm->handlers[h].miss,
                      lm->handlers[h].fkind, lm->handlers[h].findex, false, lm->handlers[h].result};
#ifdef HOD_FORK_HOST
          x.who = lm->handlers[h].who;
#endif
          out.push(x);
        }
    for (int w = 0; w < m->nwasm && !per_player; w++) {
      WasmMod* wm = m->wasm[w];
      for (int h = 0; wm && h < wm->nhandlers; h++)
        if (wm->handlers[h].event == ev) {
          ChainEntry x = {wm->handlers[h].order, (uint16_t)i, wm->handlers[h].seq, w, h, wm->handlers[h].miss,
                      -1, -1, false, 0};
#ifdef HOD_FORK_HOST
          x.who = wm->who;
#endif
          out.push(x);
        }
    }
    modlock_release(m->mod.lock);
  }
  // (an insertion sort: the mods come in load order, so only a handler with an order of its own moves; keys are unique)
  int n = out.n;
  if (n > 256) {   // (many out of order would take the square of their number)
    std::sort(&out[0], &out[0] + n, [](const ChainEntry& a, const ChainEntry& b) {
      return a.order != b.order ? a.order < b.order : a.mod != b.mod ? a.mod < b.mod : a.seq < b.seq;
    });
    return n;
  }
  for (int i = 1; i < n; i++) {
    ChainEntry e = out[i];
    int j = i;
    while (j > 0 && (out[j - 1].order > e.order || (out[j - 1].order == e.order &&
                     (out[j - 1].mod > e.mod || (out[j - 1].mod == e.mod && out[j - 1].seq > e.seq))))) {
      out[j] = out[j - 1];
      j--;
    }
    out[j] = e;
  }
  return n;
}

// Runs one WASM handler with the event's arguments (handles as WASM handles, nil 0, integers i32, numbers f64: the
// signature `on` checked) and, for a blocking event, its i32 result into *ret. Returns whether it ended cleanly.
static bool ev_wasm_run(LoadedMod* m, WasmMod* wm, int slot, uint32_t seq, uint8_t ev, const EmitArg* args, int nargs,
                        int32_t* ret = nullptr, bool* failed = nullptr) {
  if (slot >= wm->nhandlers || wm->handlers[slot].seq != seq)   // (a registration since the chain was built shifted
    for (slot = 0; slot < wm->nhandlers && wm->handlers[slot].seq != seq; slot++) {}   //  it: found again by seq)
  if (slot >= wm->nhandlers || nargs > 8) return false;   // (dropped since: a stage clear)
  if (ev == EV_NET) {   // (net_on's filter, stage 5: (sender, value, tags) -> (sender, value) when the mod's tag and the
    if (nargs < 3) return false;                       //  handler's name tag match; else not this handler's: skipped)
    uint32_t tags = (uint32_t)args[2].i;
    if ((tags >> 16) != net_mod_tag(m->mod) || (tags & 0xFFFF) != wm->handlers[slot].net_tag) return true;
    nargs = 2;
  }
  const EmitArg* const given = args;   // (arg_type and the rest: the whole values)
#ifdef HOD_FORK_HOST
  if (!owners_hear(wm->who, ev, args, nargs, m->mod.index)) return false;   // (api 2: another character's player)
  const EmitArg* raw = args;
  EmitArg vals[kEvArgs];
  if (m->mod.api >= 2) args = api2_emit_args(ev, args, nargs, vals);   // (values in the numbers' places)
#endif
  IM3Function f = (IM3Function)wm->handlers[slot].fn;
  if (ev == EV_HIT && nargs > (int)m3_GetArgCount(f))   // (a hit handler is v(iiFi) or v(iiFii): the 5th, the strike
    nargs = (int)m3_GetArgCount(f);                       //  or 0, only for the 5-argument form; parity 2a)
  int32_t iv[8];
  double dv[8];
  const void* av[8];
  for (int i = 0; i < nargs; i++) {
    switch (args[i].t) {
      case EmitArg::NUM:
        if (i < (int)m3_GetArgCount(f) && m3_GetArgType(f, i) == c_m3Type_i32) {   // (a value of any kind: arg_num has it)
          iv[i] = 0;
          break;
        }
        dv[i] = args[i].d, av[i] = &dv[i];
        continue;
#ifdef HOD_FORK_HOST
      case EmitArg::HANDLE: iv[i] = value_kind(handle_kind(args[i].h)) ? value_to_wasm(args[i].h) : wasm_handle(args[i].h); break;
#else
      case EmitArg::HANDLE: iv[i] = wasm_handle(args[i].h); break;
#endif
      case EmitArg::INT: iv[i] = (int32_t)args[i].i; break;
      case EmitArg::STR:   // (the string's index: store's reason 0 "loaded"; a touch's kind 0-7)
        iv[i] = (int32_t)args[i].i - (ev == EV_HURTBOX_TOUCH ? kTouchKindStr0 : ev == EV_STAGE_CLEARED ? kClearHowStr0
                                      : ev == EV_GIMMICK ? kGimmickMsgStr0 : ev == EV_BOSS_ROOM ? kBossRoomStr0
                                      : ev == EV_THROW_LAND ? kThrowLandStr0 : ev == EV_GRAB_END ? kGrabEndStr0 : 0);
        break;
      case EmitArg::BOOL: iv[i] = args[i].b ? 1 : 0; break;
      default: iv[i] = 0; break;
    }
    av[i] = &iv[i];
  }
  bool stage_start = ev == EV_STAGE_START;
  wm->reg_open = stage_start;
  uint8_t prev_ev = wm->cur_event;
  wm->cur_event = ev;
#ifdef HOD_FORK_HOST
  args = raw;   // (the recorder makes its own values)
#endif
  rec_event(m->mod, ev, args, nargs);   // (hod.debug.record: bh_record.h)
  uint32_t module = 0, rank = 0;   // (hod.debug.stats: the handler's row, as bh_lua.h's)
  while ((int)module < m->nwasm && m->wasm[module] != wm) module++;
  for (int j = 0; j < slot; j++) rank += wm->handlers[j].event == ev;
  uint64_t prev_key = wm->stat_key;
  wm->stat_key = stat_key_of(module, ev, rank);
  const void* prev_vals = wm->val_args;
  const int prev_n = wm->val_nargs, prev_first = wm->val_first;
  const bool any_kind = ev == EV_NET || ev == EV_DISPLAY;   // (what arg_type, arg_num and arg_str read: bh_net.h)
  wm->val_args = any_kind ? given : nullptr, wm->val_first = 0, wm->val_nargs = any_kind ? nargs : 0;
  WasmCallResult r = wm_call_fn(wm, f, kEventNames[ev], (uint32_t)nargs, av, stage_start ? kWasmLoadUnits : kWasmHandlerUnits,
                                stage_start ? kLoadCpuMs : kHandlerCpuMs);
  wm->val_args = prev_vals, wm->val_nargs = prev_n, wm->val_first = prev_first;
  wm->stat_key = prev_key;
  rec_event_end(m->mod);
  wm->reg_open = false;
  wm->cur_event = prev_ev;
  (void)m;   // (a trap already failed the mod closed)
  if (r != WCALL_OK) {
    if (failed) *failed = true;
    return false;
  }
  if (ret) {
    int32_t v = 0;
    const void* rv[1] = {&v};
    if (m3_GetRetCount(f) == 1 && !wm_get_results(wm, f, 1, rv)) *ret = v;
  }
  return true;
}

// The first time each event fires (one line each, for the in-game checks), and the busy-lock skips at stage_end
static void ev_note(uint8_t ev) {
  static std::atomic<uint64_t> s_seen{0};   // (64 bits: EV_COUNT is over 32 since the host characters' events)
  if (s_seen.fetch_or(1ull << ev) & (1ull << ev) || !g_nmods || !g_mods[0]->mod.sink) return;
  char line[160];
  snprintf(line, sizeof line, "behaviour: first %s (thread %lu)", kEventNames[ev], (unsigned long)GetCurrentThreadId());
  g_mods[0]->mod.sink(line);
}

// One event's chain across all mods. args/nargs: the Lua arguments; dt: the WASM frame/tick argument; match/ud: the
// filter test for handlers with a filter (none: they're skipped).
static void ev_run(uint8_t ev, const EmitArg* args, int nargs, double dt, EmitMatchFn match = nullptr,
                   void* ud = nullptr, uint64_t mud = 0) {
  ev_note(ev);
  ChainScope chain;
  bool stage = ev == EV_STAGE_START || ev == EV_STAGE_END;
  if (ev == EV_STAGE_START) ev_players_release();   // (a stage that ended without stage_end leaves no players behind)
  if (stage) strikes_clear(), hist_clear(), wclip_clear(), anchor_clear(), isup_clear(), solid_clear(), hurtbox_clear(), fill_clear();   // (the last stage's strikes: their colliders die at their next
                                                             //  prepare; G6: the body histories; the weapon clips)
  if (ev == EV_STAGE_START)
    for (int i = 0; i < g_nmods; i++) {
      defer_clear(g_mods[i]->mod, g_mods[i]->mod.defer);   // (the last stage's queued work)
      if (!g_mods[i]->mod.off.load() && ev_lock(g_mods[i], ev)) {
        ev_stage_clear(g_mods[i]);
        modlock_release(g_mods[i]->mod.lock);
      }
    }
  int n = ev_chain(ev, chain);
  if (!stage) ev_queue_left(chain, kOwnerGlobal, ev, args, nargs, kSeqAll, match, mud);
  for (int k = 0; k < n; k++) {
    LoadedMod* m = g_mods[chain[k].mod];
    if (m->mod.off.load()) continue;
    if (!ev_lock(m, ev)) {
      if (!stage) ev_queue(m, kOwnerGlobal, ev, args, nargs, chain[k].seq, chain[k].wasm, chain[k].slot, match, mud);
      continue;
    }
    if (chain[k].wasm < 0) {
      if (m->lua) lm_emit_seq(m->lua, ev, args, ev == EV_NET && nargs > 2 ? 2 : nargs, chain[k].seq, match, nullptr, ud);
    } else if (chain[k].wasm < m->nwasm) {
      ev_wasm_run(m, m->wasm[chain[k].wasm], chain[k].slot, chain[k].seq, ev, args, nargs);
    }
    modlock_release(m->mod.lock);
  }
  if (ev == EV_STAGE_END) {
    solid_clear();   // (bh_solid.h: again after the handlers, which may have made cells)
    ev_undo_all();
    if (uint32_t none = g_owner_refused.exchange(0); none && g_mods[0]->mod.sink) {
      char line[160];
      snprintf(line, sizeof line, "behaviour: a player had no owner slot %u times this stage: its mods' work was left out", none);
      g_mods[0]->mod.sink(line);
    }
    uint32_t refused = g_engine_refused.exchange(0);
    if (refused && g_mods[0]->mod.sink) {
      char line[160];
      snprintf(line, sizeof line, "behaviour: %u handler entries skipped this stage (the engine-wide frame cap)", refused);
      g_mods[0]->mod.sink(line);
    }
    ev_players_release();
    for (int i = 0; i < g_nmods; i++) {
      Mod& md = g_mods[i]->mod;
      md.budget.char_owners.store(0, std::memory_order_relaxed);   // (the slots go to other players next stage: char_spawn)
      int left_over = defer_clear(md, md.defer);
      AcquireSRWLockExclusive(&md.defer.lk);
      uint32_t ev_n = md.defer.evicted, dr = md.defer.dropped, rf = md.defer.refused;
      md.defer.evicted = md.defer.dropped = md.defer.refused = 0;
      ReleaseSRWLockExclusive(&md.defer.lk);
      if (left_over || ev_n || dr || rf)
        mod_log(md, "deferred queues this stage: %d left at its end, %u evicted, %u dropped, %u actions refused (full)",
                left_over, ev_n, dr, rf);
      solid_report(md);   // (bh_solid.h: its solid cells this stage)
      if (modlock_acquire(md.lock, &md, WAIT_OTHER) == LOCK_OK) {   // (the Mod Loader's budget meter reads these
        mod_budget_report(md);                                       //  lines; a busy lock keeps them for the next)
        dx_stage_report(md);                                         // (debug mode: measures and stats, bh_debugx.h)
        mod_sound_report(md);  // (the game's sound calls' cost this stage: bh_sound.h SoundExcl)
        mod_log_dropped(md);   // ("N log lines dropped this start": past the script and engine caps)
        modlock_release(md.lock);
      }
      if (!md.off.load() && ev_lock(g_mods[i], ev)) {
        ev_stage_clear(g_mods[i]);
        modlock_release(md.lock);
      }
    }
    if (g_chain_lost.exchange(false) && g_mods[0]->mod.sink)
      g_mods[0]->mod.sink("behaviour: handler runs lost this stage: no memory for an event's list of handlers");
    uint32_t skips = g_lock_skips.exchange(0);
    if (skips && g_mods[0]->mod.sink) {
      char line[160];
      snprintf(line, sizeof line, "behaviour: %u handler runs queued this stage (a mod's lock was busy)", skips);
      g_mods[0]->mod.sink(line);
    }
    LONG dropped = InterlockedExchange(&g_objq.dropped, 0);
    if (dropped && g_mods[0]->mod.sink) {
      char line[160];
      snprintf(line, sizeof line, "behaviour: %ld object events dropped this stage (no memory left for the queue)", (long)dropped);
      g_mods[0]->mod.sink(line);
    }
  }
}

// --- the proxy's hook points ------------------------------------------------------------------------------------------

static void ev_store_deliver();
static void reload_stage_start();   // (bh_reload.h)
static void reload_frame();
#ifdef HOD_FORK_HOST
// OpenHoD level scripts (src/hod/behaviour/bh_levelscript.h, included at the end of this file): the host writes the
// stage's chapter here (-1: not in the stage list) before ev_stage_start
static std::atomic<int32_t> g_level_enter{-1};
static void level_stage_start(int32_t chapter);
static void level_stage_end();
#endif
// The stage task's enter: a new stage generation. OpenHoD calls it there and ev_stage_start later, where the game has
// picked the stage's chapter (bh_stagestart.h): until then no handler of the stage runs. The proxy does both at the enter.
static std::atomic<bool> g_stage_started{false};   // (stage_start was raised and its stage_end was not yet)
static void ev_stage_enter() {
  g_stage_no.fetch_add(1);
  g_stage_gen.fetch_add(1);
  g_stage_live.store(true);
  g_stage_started.store(false);
}
static void ev_stage_start() {
#ifdef HOD_FORK_HOST
  if (!g_stage_live.load() || g_stage_started.load()) return;   // (once a stage)
#else
  ev_stage_enter();
#endif
  g_stage_started.store(true);
  if (!ev_ready()) return;
  reload_stage_start();   // (reload requests: before the store event and stage_start's handlers)
#ifdef HOD_FORK_HOST
  level_stage_start(g_level_enter.load());   // (this chapter's level scripts load, before the store event and handlers)
#endif
  ev_store_deliver();   // (a store loaded since the last menu frame: its event comes before the stage's, v0.22 D)
  ev_run(EV_STAGE_START, nullptr, 0, 0);
}

static void ev_stage_end() {
  g_stage_gen.fetch_add(1);
  g_stage_live.store(false);
  if (!g_stage_started.exchange(false)) return;   // (left before its stage_start: the scripts never heard of it)
  if (!ev_ready()) return;
  ev_run(EV_STAGE_END, nullptr, 0, 0);
#ifdef HOD_FORK_HOST
  level_stage_end();   // (after the handlers: the level scripts of the stage sleep)
#endif
}

static void ev_obj_drain();

// The stage task's update (before the game's): a new frame, and a drain of the object events, which keeps the queue
// short while the stage loads (objects spawn for seconds before any player update runs)
static void ev_frame_mark() {
  uint32_t now = g_frame_no.fetch_add(1, std::memory_order_relaxed) + 1;
  g_wait_frame.fetch_add(1, std::memory_order_relaxed);   // (bh_modlock.h: a new allowance for answers)
  budget_new_frame();
  solid_sweep(now);   // (bh_solid.h: cells whose time is used, owner gone or mod off)
  if (timing_due(now) && ev_ready()) {   // (HOD_BH_TIMING: every N frames, one line per mod and tier, bh_tiertime.h)
    for (int i = 0; i < g_nmods; i++) timing_report(g_mods[i]->mod.timing, g_mods[i]->mod.id, g_mods[i]->mod.sink, now);
    query_report(now - g_timing_from, g_mods[0]->mod.sink);   // (bh_hitlocks.h: the second list walk's cost)
    timing_window_done(now);
  }
  if (g_stage_live.load() && !g_stage_started.load()) return;   // (no handler runs before stage_start: they wait)
  if (!ev_ready() || !TryAcquireSRWLockExclusive(&g_global_lk)) return;
  DWORD err = GetLastError();
  ev_obj_drain();
  SetLastError(err);
  ReleaseSRWLockExclusive(&g_global_lk);
}

// One player's frame and ticks (its own update, its worker): the Lua handlers with a player filter, each under its mod's
// lock with the owner's long wait (v0.10)
// --- store (v0.22 D): the mods whose store just loaded (bh_store.h store_on_loaded, a save worker) get
// store("loaded") at the next game-thread point: a menu frame, or before stage_start's chain. Each is ready from here
// on. A handler whose mod's lock is busy is queued for the global owner (it runs at the next drain, still after its
// store became ready).
static bool ev_has(uint8_t ev);
static void ev_store_deliver() {
  if (!ev_ready() || !g_store.pending) return;
  std::unique_ptr<bool[]> which(new bool[g_store_nmods + 1]()), now(new bool[g_nmods]());
  if (!store_take_pending(which.get(), g_store_nmods) || !ev_has(EV_STORE)) return;
  ChainScope chain;
  if (!chain) return;
  DWORD err = GetLastError();
  for (int s = 0; s < g_store_nmods; s++)   // (now: the g_mods indexes of the mods that just became ready)
    if (which[s] && g_store_mods[s]->index < g_nmods) now[g_store_mods[s]->index] = true;
  EmitArg a[1] = {{EmitArg::STR, {}}};
  a[0].i = 0;   // ("loaded")
  int n = ev_chain(EV_STORE, chain);
  for (int i = 0; i < chain.nleft; i++)
    if (now[chain.left(i)]) ev_queue(g_mods[chain.left(i)], kOwnerGlobal, EV_STORE, a, 1, kSeqAll, -2, 0, nullptr, 0);
  for (int k = 0; k < n; k++) {
    LoadedMod* m = g_mods[chain[k].mod];
    if (!now[chain[k].mod] || m->mod.off.load() || (chain[k].wasm < 0 ? !m->lua : chain[k].wasm >= m->nwasm))
      continue;
    if (!ev_lock(m, EV_STORE)) {
      ev_queue(m, kOwnerGlobal, EV_STORE, a, 1, chain[k].seq, chain[k].wasm, chain[k].slot, nullptr, 0);
      continue;
    }
    ev_note(EV_STORE);
    if (chain[k].wasm < 0) lm_emit_seq(m->lua, EV_STORE, a, 1, chain[k].seq, nullptr, nullptr, nullptr);
    else ev_wasm_run(m, m->wasm[chain[k].wasm], chain[k].slot, chain[k].seq, EV_STORE, a, 1);
    modlock_release(m->mod.lock);
  }
  SetLastError(err);
}

static void ev_player_events(PlayerSlot* ps, int32_t index, double dt) {
  ChainScope chain;
  if (!chain) return;
  OwnerScope scope(index, 1, true);
  uint64_t h = ps->h;
  auto run = [&](uint8_t ev, double d) {
    EmitArg a[2] = {{EmitArg::HANDLE, {}}, {EmitArg::NUM, {}}};
    a[0].h = h;
    a[1].d = d;
    int n = ev_chain(ev, chain, true, WAIT_OWNER_UPDATE);
    ev_queue_left(chain, index, ev, a, 2, kSeqFiltered, player_match, h);
    for (int k = 0; k < n; k++) {
      LoadedMod* m = g_mods[chain[k].mod];
      if (m->mod.off.load() || !m->lua) continue;
      if (!ev_lock(m, ev, WAIT_OWNER_UPDATE)) {
        ev_queue(m, index, ev, a, 2, chain[k].seq, -1, 0, player_match, h);
        continue;
      }
      lm_emit_seq(m->lua, ev, a, 2, chain[k].seq, player_match, nullptr, &h);
      modlock_release(m->mod.lock);
    }
  };
  ev_note(EV_FRAME);
  run(EV_FRAME, dt);
  ps->tick_acc += dt;
  int ticks = 0;
  while (ps->tick_acc >= kTickSeconds - 1e-9 && ticks < kMaxTicksPerFrame) {
    ps->tick_acc -= kTickSeconds;
    ticks++;
    run(EV_TICK, kTickSeconds);
  }
  if (ticks == kMaxTicksPerFrame) ps->tick_acc = 0;
}

static void ev_global_frame(double dt);

// --- input (spec §5.1: local players only, before the native update; research 2026-11-29) ------------------------------
// From the hook after the player's input builder (sub_824495E8, which writes this frame's game-button masks into the
// character's input block; the player update reads them later): the chain of `input` handlers, in order, each with
// (player, held, pressed, released) as they stand after the handlers before it. A handler answers nothing (no change),
// {consume = true} (the update sees no buttons; the chain stops), or {buttons = held [, pressed =, released =]} (the
// new masks; pressed/released left out are the edges against the last update's held). A miss (a busy lock, a stopped
// handler) changes nothing (v0.7 A). Runs on the player's worker under its owner scope; returns whether to write.
struct InputState {
  uint32_t held, pressed, released;
  uint32_t last_held;
  bool consume, changed;
  uint64_t h;   // the player (the filter's {player =, character =}; DSS gaps 2)
};
static bool input_match(lua_State* L, void* ud) { return player_filter(L, ((const InputState*)ud)->h); }
// hod.answer's key test and its number forms (stage 5): a mask is a whole number 0..2^32-1 (else 0), a boolean nonzero
static bool ans_key(const char* k, size_t n, const char* name) { return strlen(name) == n && !memcmp(k, name, n); }
static uint32_t ans_mask(double v) { return v >= 0 && v < 4294967296.0 ? (uint32_t)v : 0; }

// Whether one of m's WASM modules has a handler of ev (a racy read, as ev_has)
static bool ev_wasm_has(LoadedMod* m, uint8_t ev) {
  for (int w = 0; w < m->nwasm; w++)
    if (m->wasm[w] && (m->wasm[w]->event_mask & (1ull << ev))) return true;
  return false;
}
// A WASM input handler's hod.answer calls (stage 5), applied as input_read applies the Lua table when it ends cleanly
struct InputAnswer {
  bool consume, has_buttons, has_pressed, has_released;
  uint32_t buttons, pressed, released;
};
static int input_answer(void* s, const char* k, size_t n, double v, int) {
  InputAnswer* a = (InputAnswer*)s;
  uint32_t m = ans_mask(v) & 0xFFFF;
  if (ans_key(k, n, "consume")) return a->consume = v != 0, 1;
  if (ans_key(k, n, "buttons")) return a->has_buttons = true, a->buttons = m, 1;
  if (ans_key(k, n, "pressed")) return a->has_pressed = true, a->pressed = m, 1;
  if (ans_key(k, n, "released")) return a->has_released = true, a->released = m, 1;
  return -1;
}
static void input_apply(InputState* st, const InputAnswer& a) {
  if (a.consume) {
    st->consume = st->changed = true;
    st->held = st->pressed = st->released = 0;
    return;
  }
  if (!a.has_buttons) return;   // (as Lua: pressed / released only with buttons)
  st->held = a.buttons;
  st->pressed = a.has_pressed ? a.pressed : a.buttons & ~st->last_held;
  st->released = a.has_released ? a.released : st->last_held & ~a.buttons;
  st->changed = true;
}

static void input_read(lua_State* L, void* ud) {
  InputState* st = (InputState*)ud;
  if (lua_type(L, -1) != LUA_TTABLE) return;
  lua_getfield(L, -1, "consume");
  bool consume = lua_toboolean(L, -1);
  lua_pop(L, 1);
  if (consume) {
    st->consume = st->changed = true;
    st->held = st->pressed = st->released = 0;
    return;
  }
  int isint = 0;
  lua_getfield(L, -1, "buttons");
  lua_Integer held = lua_tointegerx(L, -1, &isint);
  lua_pop(L, 1);
  if (!isint) return;
  uint32_t h = (uint32_t)held & 0xFFFF, p = h & ~st->last_held, r = st->last_held & ~h;   // (the game masks: 13 bits used)
  lua_getfield(L, -1, "pressed");
  lua_Integer v = lua_tointegerx(L, -1, &isint);
  if (isint) p = (uint32_t)v & 0xFFFF;
  lua_pop(L, 1);
  lua_getfield(L, -1, "released");
  v = lua_tointegerx(L, -1, &isint);
  if (isint) r = (uint32_t)v & 0xFFFF;
  lua_pop(L, 1);
  st->held = h;
  st->pressed = p;
  st->released = r;
  st->changed = true;
}

static bool ev_input(uint32_t guest, int32_t index, uint32_t* held, uint32_t* pressed, uint32_t* released,
                     bool* consume) {
  if (!ev_ready()) return false;
  DWORD err = GetLastError();
  PlayerSlot* ps = ev_player(guest, index);
  ChainScope chain(ps != nullptr);
  InputState st = {*held, *pressed, *released, ps ? ps->last_held : 0, false, false, ps ? ps->h : 0};
  if (chain) {
    OwnerScope scope(index, 1, true);
    int n = ev_chain(EV_INPUT, chain, false, WAIT_OWNER_UPDATE);
    for (int k = 0; k < n && !st.consume; k++) {
      LoadedMod* m = g_mods[chain[k].mod];
      bool wasm = chain[k].wasm >= 0;
      if ((wasm ? chain[k].wasm >= m->nwasm : !m->lua) || m->mod.off.load() || !ev_lock(m, EV_INPUT, WAIT_OWNER_UPDATE))
        continue;
      EmitArg a[4] = {{EmitArg::HANDLE, {}}, {EmitArg::INT, {}}, {EmitArg::INT, {}}, {EmitArg::INT, {}}};
      a[0].h = ps->h;
      a[1].i = st.held;
      a[2].i = st.pressed;
      a[3].i = st.released;
      ev_note(EV_INPUT);
      if (wasm) {   // (stage 5: hod.answer calls, applied when the handler ends cleanly)
        WasmMod* wm = m->wasm[chain[k].wasm];
        InputAnswer ans = {};
        auto prev_fn = wm->ans_fn;
        void* prev_st = wm->ans_st;
        wm->ans_fn = input_answer, wm->ans_st = &ans;
        bool ok = ev_wasm_run(m, wm, chain[k].slot, chain[k].seq, EV_INPUT, a, 4);
        wm->ans_fn = prev_fn, wm->ans_st = prev_st;
        if (ok) input_apply(&st, ans);
        modlock_release(m->mod.lock);
        continue;
      }
      InputState before = st;   // (a handler whose entry didn't end cleanly changes nothing: its answer is dropped)
      if (!lm_emit_seq(m->lua, EV_INPUT, a, 4, chain[k].seq, input_match, nullptr, &st, input_read)) st = before;
      modlock_release(m->mod.lock);
    }
  }
  if (ps) ps->last_held = st.held;
  if (ps && g_rec_n.load(std::memory_order_relaxed)) {   // (hod.debug.record: the answer the game gets)
    char j[128];
    snprintf(j, sizeof j, "{\"held\": %u, \"pressed\": %u, \"released\": %u, \"consume\": %s}", st.held, st.pressed,
             st.released, st.consume ? "true" : "false");
    rec_answer(ps->h, EV_INPUT, j);
  }
  *held = st.held;
  *pressed = st.pressed;
  *released = st.released;
  *consume = st.consume;
  SetLastError(err);
  return st.changed;
}

// --- blocking events (spec §5.1, v0.7 A): a chain whose handlers each see the answer so far --------------------------------
// Whether any live mod has a handler for ev now (a racy read: a hot hook's fast path; the chain itself is built under
// each mod's lock)
static bool ev_has(uint8_t ev) {
  for (int i = heard_next(ev, -1); i >= 0; i = heard_next(ev, i))
    if (!g_mods[i]->mod.off.load(std::memory_order_relaxed)) return true;
  return false;
}
// Whether the sets of mods per event say what a walk over every mod's handlers says (the tests ask after each change)
static bool heard_check(std::string* why) {
  for (int i = 0; i < g_nmods; i++)
    for (int ev = 0; ev < EV_COUNT; ev++) {
      bool want = heard_mask(g_mods[i]) >> ev & 1, have = g_heard[ev][i >> 6].load() >> (i & 63) & 1;
      if (want != have)
        return *why = std::string(g_mods[i]->mod.id) + (want ? " is missing for " : " is still there for ") + kEventNames[ev], false;
    }
  return true;
}

// --- the declared tables (bh_rules.h, item 7): read lock-free on the hook's worker, before any handler ----------------
// Whether a hook has anything to do for ev: live handlers, or a table that answers it (claims of off mods too: their
// added rows still answer their default)
static bool ev_wants(uint8_t ev) {
  RuleTable t = RT_COUNT;
  switch (ev) {
    case EV_CAST: case EV_CAST_PRELOAD: t = RT_CLAIM; break;
    case EV_HURT: t = RT_DAMAGE; break;
    case EV_ATTACK: t = RT_ATTACK; break;
    case EV_MP_GAIN: case EV_SUBWEAPON_COST: t = RT_MODIFIER; break;
    case EV_DRAW_BODY: t = RT_BODY; break;
    default: break;
  }
  if (t != RT_COUNT && g_rules_live[t].load(std::memory_order_relaxed) > 0) return true;
  if (ev == EV_HURT && g_pure_damage.load(std::memory_order_relaxed) > 0) return true;   // (pure damage_formula, §14)
  return ev_has(ev);
}

// One matching table entry, for the chain order across mods: (order, load order, id)
struct RuleHit {
  int32_t order;
  uint16_t mod;
  uint32_t id;
  uint8_t op;        // (modifiers: the round mode)
  int32_t slot;      // damage: its counter
  double a, b;      // claims: mp cost; damage: value; modifiers: add, scale
  uint32_t bits;    // damage: strip
  uint8_t lim;      // modifiers: at_least (bit 0, lo) / at_most (bit 1, hi)
  double lo, hi;
};
// The entries that match one question: a few on the stack, more on the heap
struct RuleHits {
  RuleHits() {}
  ~RuleHits() {
    if (p != few) free(p);
  }
  RuleHits(const RuleHits&) = delete;
  RuleHits& operator=(const RuleHits&) = delete;
  void add(const RuleHit& h) {
    if (n == cap) {
      RuleHit* q = (RuleHit*)malloc(sizeof(RuleHit) * (size_t)cap * 2);
      if (!q) return;   // (no memory: this one is left out)
      memcpy(q, p, sizeof(RuleHit) * (size_t)n);
      if (p != few) free(p);
      p = q, cap *= 2;
    }
    p[n++] = h;
  }
  RuleHit few[32];
  RuleHit* p = few;
  int n = 0, cap = 32;
};
static void rule_hits_sort(RuleHit* h, int n) {
  if (n > 256)   // (many out of order would take the square of their number)
    return std::sort(h, h + n, [](const RuleHit& a, const RuleHit& b) {
      return a.order != b.order ? a.order < b.order : a.mod != b.mod ? a.mod < b.mod : a.id < b.id;
    });
  for (int i = 1; i < n; i++) {
    RuleHit e = h[i];
    int j = i;
    while (j > 0 && (h[j - 1].order > e.order || (h[j - 1].order == e.order &&
                     (h[j - 1].mod > e.mod || (h[j - 1].mod == e.mod && h[j - 1].id > e.id))))) {
      h[j] = h[j - 1];
      j--;
    }
    h[j] = e;
  }
}
static inline bool rule_live(uint64_t expires_ms, uint64_t now) { return !expires_ms || now < expires_ms; }

// The claims on a cast or preload of (kind, index) by player: true when any matched (then its answer is final, v0.8):
// *ans the first non-native answer in chain order (native when all are), *mp that claim's MP cost. An off mod's added
// rows answer their default at no cost; its other claims are gone (v0.10).
// A mod with host characters (`character` lines, v0.23 B) has its claims reach only players whose character id is one
// of its seats; an id that can't be read reaches none of them (fail closed). Its added rows still answer their default
// for every other player (the game can't build a row it doesn't have, v0.10: never "skip the mod").
// A claim with `character` (v0.47) reaches only players whose character id is that one; an unreadable id matches none.
static int ev_character_of(uint64_t player) {
  HandleSlot hs;
  double v;
  if (!player || !handle_get(g_handles, player, K_PLAYER, &hs) || !game_field((uint32_t)hs.ref, PF_CHARACTER, &v)) return -1;
#ifdef HOD_FORK_HOST   // (OpenHoD: a mod character's id is its run id)
  return v >= 0 && v < bhfork::kRunEnd ? (int)v : -1;
#else
  return v >= 0 && v < 16 ? (int)v : -1;
#endif
}
static bool ev_claims(int32_t kind, int32_t index, uint64_t player, uint8_t* ans, float* mp) {
  *ans = CR_NATIVE;
  *mp = 0;
  if (g_rules_live[RT_CLAIM].load(std::memory_order_relaxed) <= 0) return false;
  RuleHits hits;
  int character = -2;   // (read once, at the first scoped mod)
#ifdef HOD_FORK_HOST
  char_uuid_sync();   // (OpenHoD: the seats follow the run ids before g_seat_mod is read: bh_loader.h)
#endif
  for (int i = 0; i < g_nmods; i++) {
    bool outside = false;   // (a scoped mod and a player not of its seats: its added rows' defaults only, as if off)
#ifdef HOD_FORK_HOST
    // (OpenHoD: a mod with host characters is scoped even while none has a seat (a UUID character not loaded, a seat
    //  line displaced by a UUID character's run id): then its claims reach no player. A mod without characters stays
    //  global.)
    if (bhfork::claims_scoped(g_mods[i]->mod.nchars)) {
      if (character == -2) character = ev_character_of(player);
      outside = bhfork::claims_outside(g_seat_mod, kHostSeats, i, character);
    }
#else
    if (uint16_t seats = g_mods[i]->mod.char_seats) {
      if (character == -2) character = ev_character_of(player);
      outside = character < 0 || !(seats >> character & 1);
    }
#endif
    bool off = g_mods[i]->mod.off.load() || outside;
    rules_read(g_mods[i]->mod.rules.t_claims, [&](const ClaimSnap* s) {
      for (int k = 0; k < s->n; k++) {
        const Claim& c = s->r[k];
        if (c.kind != kind || c.index != index || (!outside && c.player && c.player != player) || (off && !c.added_row))
          continue;
        if (c.char1 && !off) {   // (character, v0.47: the mod's host character c.char1 - 1, by its seat now, which the
          //  roster may have changed; an off or outside mod's rows answer their default anyway)
          if (character == -2) character = ev_character_of(player);
          int ci = c.char1 - 1;
          if (character < 0 || ci >= g_mods[i]->mod.nchars || g_mods[i]->mod.chars[ci].seat != character) continue;
        }
        hits.add({c.order, (uint16_t)i, c.id, off ? c.row_default : c.result, 0, off ? 0.0 : (double)c.mp_cost, 0, 0});
      }
    });
  }
  RuleHit* hit = hits.p;
  int n = hits.n;
  if (!n) return false;
  rule_hits_sort(hit, n);
  for (int k = 0; k < n; k++)
    if (hit[k].op != CR_NATIVE) {
      *ans = hit[k].op;
      *mp = (float)hit[k].a;
      break;
    }
  return true;
}

// Damage rules on player target's incoming hit (v0.6 A, v0.9): in chain order, strip_status, then cancel (stops the
// rest) / set / scale / absorb (v0.47: stops the rest as cancel does, *absorb set: the caller heals by the amount
// reached); counted per rule. A rule with after_hit_seconds applies only within that time after the target's last hit
// that took HP (rules_note_hurt, v0.47). heal (v0.47): *amount is a heal's size and only rules with heals act on it
// (a damage hit: only rules without heals = "only"). only_mod >= 0 (an enemy target, v0.47): only that mod's rules.
// Returns whether anything changed.
struct HurtState;
static bool ev_damage_rules(uint64_t target, double* amount, uint32_t elements, uint32_t* status, bool* cancel,
                            bool* absorb = nullptr, bool heal = false, int only_mod = -1) {
  if (g_rules_live[RT_DAMAGE].load(std::memory_order_relaxed) <= 0) return false;
  RuleHits hits;
  uint64_t now = now_ms(), last_hurt = 0;
  for (int i = 0; i < g_nmods; i++) {
    if (g_mods[i]->mod.off.load() || (only_mod >= 0 && i != only_mod)) continue;
    rules_read(g_mods[i]->mod.rules.t_damage, [&](const DamageSnap* s) {
      for (int k = 0; k < s->n; k++) {
        const DamageRule& r = s->r[k];
        if (r.target != target || !rule_live(r.expires_ms, now) || (heal ? r.heals == DH_DAMAGE : r.heals == DH_ONLY) ||
            (r.elements && !(elements & r.elements)) || (r.status && !(*status & r.status)))
          continue;
        if (r.after_hit_ms) {   // (after_hit_seconds, v0.47: only inside the window after a hit that took HP)
          if (!last_hurt) last_hurt = rules_last_hurt(target) + 1;   // (+1: read once; 1 = none known)
          if (last_hurt == 1 || now - (last_hurt - 1) >= r.after_hit_ms) continue;
        }
        hits.add({r.order, (uint16_t)i, r.id, r.op, r.slot, r.value, 0, r.strip});
      }
    });
  }
  RuleHit* hit = hits.p;
  int n = hits.n;
  if (!n) return false;
  rule_hits_sort(hit, n);
  bool changed = false;
  for (int k = 0; k < n && !*cancel; k++) {
    const RuleHit& h = hit[k];
    if (h.bits && (*status & h.bits)) *status &= ~h.bits, changed = true;
    if (h.op == DO_CANCEL) *cancel = true;
    else if (h.op == DO_ABSORB) {   // (no absorb asked for: a cancel)
      *cancel = true;
      if (absorb) *absorb = true;
    }
    else if (h.op == DO_SET) *amount = h.a;
    else if (h.op == DO_SCALE) *amount *= h.a;
    changed |= h.op != DO_NONE;
    g_mods[h.mod]->mod.rules.ctr_damage.c[h.slot].uses.fetch_add(1, std::memory_order_relaxed);
  }
  if (*amount > 1e9) *amount = 1e9;
  return changed;
}

// Attack rules on player's attack build (v0.8, v0.10): a new weapon object starts a swing; a rule live at the swing's
// start (time left, swings left) covers the whole swing; an off mod's rules stop at once. Returns the bits to add;
// *scale (when given) the covered rules' damage factors multiplied (1: none; v0.47).
static uint32_t ev_attack_rules(uint64_t player, uint32_t weapon, double* scale = nullptr) {
  if (scale) *scale = 1;
  if (g_rules_live[RT_ATTACK].load(std::memory_order_relaxed) <= 0 || !weapon) return 0;
  uint32_t add = 0;
  uint64_t now = now_ms(), w = weapon;
  for (int i = 0; i < g_nmods; i++) {
    ModRules& mr = g_mods[i]->mod.rules;
    if (g_mods[i]->mod.off.load()) continue;
    rules_read(mr.t_attack, [&](const AttackSnap* s) {
      for (int k = 0; k < s->n; k++) {
        const AttackRule& r = s->r[k];
        if (r.player != player) continue;
        RuleCounter& c = mr.ctr_attack.c[r.slot];
        if (c.last_weapon.exchange(w) != w) {   // (a new swing: covered if the rule is live now)
          bool live = rule_live(r.expires_ms, now) && (!r.hits || c.uses.load() < (uint32_t)r.hits);
          if (live) c.uses.fetch_add(1);
          c.covered.store(live ? w : 0);
        }
        if (c.covered.load() == w) {
          add |= r.add;
          if (scale && r.scale != 1 && r.scale >= 0) *scale *= r.scale;
        }
      }
    });
  }
  if (scale && !(*scale <= 1e6)) *scale = 1e6;
  return add;
}

// Modifiers of stat on player's value (v0.7 A/E): in chain order, value * scale + add; source: the value's source
// weapon: the global weapon index an atk getter reads (-1: none known; then only weapon-less modifiers apply)
static bool ev_modifiers(uint8_t stat, uint64_t player, int32_t source, double* value, int32_t weapon = -1) {
  if (g_rules_live[RT_MODIFIER].load(std::memory_order_relaxed) <= 0) return false;
  RuleHits hits;
  uint64_t now = now_ms();
  for (int i = 0; i < g_nmods; i++) {
    if (g_mods[i]->mod.off.load()) continue;
    rules_read(g_mods[i]->mod.rules.t_mods, [&](const ModifierSnap* s) {
      for (int k = 0; k < s->n; k++) {
        const Modifier& x = s->r[k];
        if (x.stat != stat || (x.player && x.player != player) || (x.source != kAnySource && x.source != source) ||
            (x.weapon1 && x.weapon1 != weapon + 1) || !rule_live(x.expires_ms, now))
          continue;
        hits.add({x.order, (uint16_t)i, x.id, x.round, 0, x.add, x.scale, 0, x.lim, x.lo, x.hi});
      }
    });
  }
  RuleHit* hit = hits.p;
  int n = hits.n;
  if (!n) return false;
  rule_hits_sort(hit, n);
  for (int k = 0; k < n; k++) {
    *value = *value * hit[k].b + hit[k].a;
    if (hit[k].op) *value = rule_round(*value, hit[k].op);   // (round, v0.47: before the limits)
    if ((hit[k].lim & 1) && !(*value >= hit[k].lo)) *value = hit[k].lo;   // (at_least, at_most: DSS gaps 2)
    if ((hit[k].lim & 2) && !(*value <= hit[k].hi)) *value = hit[k].hi;
  }
  if (!(*value > -1e9)) *value = -1e9;
  if (*value > 1e9) *value = 1e9;
  return true;
}

// Player h's granted equipment abilities (modifier stat "ability", bh_ability.h): v[id] the chain of that id's live
// modifiers from 0, for each id set in the returned mask (0: none). One scan finds the ids, then each id's chain.
static uint64_t ev_ability_grants(uint64_t player, double v[kAbilities]) {
  if (!player || g_rules_live[RT_MODIFIER].load(std::memory_order_relaxed) <= 0) return 0;
  uint64_t ids = 0, now = now_ms();
  for (int i = 0; i < g_nmods; i++) {
    if (g_mods[i]->mod.off.load()) continue;
    rules_read(g_mods[i]->mod.rules.t_mods, [&](const ModifierSnap* s) {
      for (int k = 0; k < s->n; k++) {
        const Modifier& x = s->r[k];
        if (x.stat == MS_ABILITY && x.source > 0 && x.source < kAbilities && (!x.player || x.player == player) &&
            rule_live(x.expires_ms, now))
          ids |= 1ull << x.source;
      }
    });
  }
  uint64_t mask = 0;
  for (int id = 1; id < kAbilities; id++) {
    if (!(ids >> id & 1)) continue;
    double x = 0;
    if (ev_modifiers(MS_ABILITY, player, id, &x) && std::isfinite(x) && x != 0) v[id] = x, mask |= 1ull << id;
  }
  return mask;
}

// Player h's body override: the first live mod in load order that has one (v0.7 A). *pal_of (when given): its
// palette_of when frame_map names this frame (its palette then row 0 unless it sets one), else 0. *tint (when given):
// its tint at the PC's clock now (body_tint_at), 0xFFFFFF none
static bool ev_body_override(uint64_t h, int32_t* frame, int32_t* palette, bool* hide, uint32_t* pal_of = nullptr,
                             uint32_t* tint = nullptr) {
  if (pal_of) *pal_of = 0;
  if (tint) *tint = 0xFFFFFF;
  if (g_rules_live[RT_BODY].load(std::memory_order_relaxed) <= 0) return false;
  bool found = false;
  for (int i = 0; i < g_nmods && !found; i++) {
    if (g_mods[i]->mod.off.load()) continue;
    rules_read(g_mods[i]->mod.rules.t_body, [&](const BodySnap* s) {
      for (int k = 0; k < s->n && !found; k++) {
        const BodyOverride& b = s->r[k];
        if (b.player != h) continue;
        found = true;
        bool mapped = false;
        const uint32_t* w = s->w + b.words;
        for (int j = 0; j < b.nmap; j++)
          if (w[2 * j] == (uint32_t)*frame) {
            *frame = (int32_t)w[2 * j + 1];
            mapped = true;
            break;
          }
        if (mapped && b.palette_of && pal_of) {
          *pal_of = b.palette_of;
          *palette = 0;
        }
        if (b.palette >= 0) *palette = b.palette;
        if (b.hide) *hide = true;
        if (tint) *tint = body_tint_at(b, w + 2 * (size_t)b.nmap, now_ms());
      }
    });
  }
  return found;
}

// A blocking event's chain, inline on the hook's worker: for each Lua handler in order, args() builds its arguments from
// the state (the answer so far), read() takes its answer (inside its protected call), stop() ends the chain (a cancel);
// a handler whose entry didn't end cleanly leaves the state as it was (a miss changes nothing, v0.7 A). A WASM handler
// answers with its i32 result (wasm_read) or hod.answer calls (wasm_answer). The state must be a plain struct of at most
// 128 bytes. Returns whether a handler answered.
struct BlockSpec {
  uint8_t ev;
  WaitClass wc;
  int nargs;
  void (*args)(const void* st, EmitArg* a);
  EmitReadFn read;
  bool (*stop)(const void* st);
  EmitMatchFn match = nullptr;                     // the filter test (ud: the state); none: filtered handlers skip
  void (*miss)(void* st, const ChainEntry& e) = nullptr;   // a handler that couldn't run: its declared answer
  void (*wasm_read)(void* st, int32_t r) = nullptr;   // a WASM handler's i32 answer (none: WASM handlers skipped)
  void (*begin)(void* st, const ChainEntry& e) = nullptr;   // before each chain step (the step's mod and declarations)
  // a WASM handler's hod.answer calls (stage 5), on a copy of the state taken when it ends cleanly (WasmMod::ans_fn)
  int (*wasm_answer)(void* st, const char* key, size_t n, double v, int mod) = nullptr;
};
static bool ev_block(const BlockSpec& b, void* st, size_t size) {
  if (!ev_ready() || !ev_has(b.ev) || size > 128) return false;
  DWORD err = GetLastError();
  ChainScope chain;
  bool answered = false;
  int n = chain ? ev_chain(b.ev, chain, false, b.wc) : 0;
  for (int k = 0; k < n && !(b.stop && b.stop(st)); k++) {
    LoadedMod* m = g_mods[chain[k].mod];
    if (b.begin) b.begin(st, chain[k]);
    if (chain[k].miss_only) {   // (its mod's lock was busy when the chain was built)
      if (b.miss && !m->mod.off.load()) b.miss(st, chain[k]), answered = true;
      continue;
    }
    if (chain[k].wasm >= 0) {   // (WebAssembly: no filter; its answer an i32 or hod.answer calls; on_miss's declared miss
      if ((!b.wasm_read && !b.wasm_answer) || chain[k].wasm >= m->nwasm || m->mod.off.load()) continue;   //  as Lua's)
      if (!ev_lock(m, b.ev, b.wc)) {
        if (b.miss && chain[k].miss != CAST_NATIVE) b.miss(st, chain[k]), answered = true;
        continue;
      }
      EmitArg a[8];
      b.args(st, a);
      int32_t r = 0;
      ev_note(b.ev);
      WasmMod* wm = m->wasm[chain[k].wasm];
      if (b.wasm_answer) {
        alignas(8) uint8_t scratch[128];
        memcpy(scratch, st, size);
        auto prev_fn = wm->ans_fn;
        void* prev_st = wm->ans_st;
        wm->ans_fn = b.wasm_answer, wm->ans_st = scratch;
        bool ok = ev_wasm_run(m, wm, chain[k].slot, chain[k].seq, b.ev, a, b.nargs, &r);
        wm->ans_fn = prev_fn, wm->ans_st = prev_st;
        if (ok) memcpy(st, scratch, size), answered = true;
      } else {
        bool failed = false;   // (the handler ran and didn't end cleanly: a trap or a stop, Lua's emit_failed)
        if (ev_wasm_run(m, wm, chain[k].slot, chain[k].seq, b.ev, a, b.nargs, &r, &failed)) {
          b.wasm_read(st, r);
          answered = true;
        } else if (failed && b.miss && chain[k].miss != CAST_NATIVE) {
          b.miss(st, chain[k]), answered = true;
        }
      }
      modlock_release(m->mod.lock);
      continue;
    }
    if (m->mod.off.load() || !m->lua) continue;
    if (!ev_lock(m, b.ev, b.wc)) {
      if (b.miss) b.miss(st, chain[k]), answered = true;
      continue;
    }
    EmitArg a[8];
    b.args(st, a);
    alignas(8) uint8_t before[128];
    memcpy(before, st, size);
    ev_note(b.ev);
    if (lm_emit_seq(m->lua, b.ev, a, b.nargs, chain[k].seq, b.match, nullptr, st, b.read)) {
      answered = true;
    } else {
      memcpy(st, before, size);
      if (m->lua->emit_failed && b.miss) b.miss(st, chain[k]), answered = true;
    }
    modlock_release(m->mod.lock);
  }
  SetLastError(err);
  return answered;
}

// hurt (before damage lands; research 2026-11-29): (target, source or nil, amount, elements, status, by or nil) ->
// {amount = n (≥ 0)}, {cancel = true} (no damage, no hit reaction: players only; for an enemy it's amount 0),
// {strip_status = mask or {"poison", ...}} (players only), {absorb = true} (the declaring mod's own enemy with a template
// whose hit flag is known, plan part B: the damage lands, the template's hit reaction doesn't start; other mods' absorb
// is ignored). Each handler sees the amount so far. by (Dana's request 7a): the player behind the source: the source
// itself when it is a player, else the player whose game handle a shot or hit object holds as its owner (+0xA4: a
// native sub-weapon's, a whip hit's), else nil.
struct HurtState {
  uint64_t target, source, by;
  double amount;
  uint32_t elements, status;
  bool cancel;
  bool absorb;       // (part B: the target is one of own_mod's declared enemies; no hit reaction, damage still lands)
  int32_t own_mod;   // the declaring mod of the target enemy (-1: not a declared enemy)
};
static void hurt_args(const void* s, EmitArg* a) {
  const HurtState* st = (const HurtState*)s;
  a[0] = {EmitArg::HANDLE, {}};
  a[0].h = st->target;
  a[1] = {st->source ? EmitArg::HANDLE : EmitArg::NIL, {}};
  a[1].h = st->source;
  a[2] = {EmitArg::NUM, {}};
  a[2].d = st->amount;
  a[3] = {EmitArg::INT, {}};
  a[3].i = st->elements;
  a[4] = {EmitArg::INT, {}};
  a[4].i = st->status;
  a[5] = {st->by ? EmitArg::HANDLE : EmitArg::NIL, {}};
  a[5].h = st->by;
}
static void hurt_read(lua_State* L, void* ud) {
  HurtState* st = (HurtState*)ud;
  if (lua_type(L, -1) != LUA_TTABLE) return;
  HurtState n = *st;
  lua_getfield(L, -1, "cancel");
  n.cancel = lua_toboolean(L, -1);
  lua_pop(L, 1);
  int isnum = 0;
  lua_getfield(L, -1, "amount");
  lua_Number v = lua_tonumberx(L, -1, &isnum);
  lua_pop(L, 1);
  if (isnum && v == v) n.amount = v < 0 ? 0 : v > 1e9 ? 1e9 : v;
  lua_getfield(L, -1, "strip_status");
  n.status &= ~bits_of(L, -1);
  lua_pop(L, 1);
  if (n.own_mod >= 0 && lm_of(L)->mod->index == (uint16_t)n.own_mod) {   // (absorb: the declaring mod's answer only)
    lua_getfield(L, -1, "absorb");
    if (!lua_isnil(L, -1)) n.absorb = lua_toboolean(L, -1);
    lua_pop(L, 1);
  }
  *st = n;   // (one step at the end: a raise above leaves the state as it was)
}
static bool hurt_stop(const void* s) { return ((const HurtState*)s)->cancel; }
static int hurt_answer(void* s, const char* k, size_t n, double v, int mod) {   // (WASM: hurt_read's fields)
  HurtState* st = (HurtState*)s;
  if (ans_key(k, n, "amount")) {
    if (v != v) return 0;
    st->amount = v < 0 ? 0 : v > 1e9 ? 1e9 : v;
    return 1;
  }
  if (ans_key(k, n, "cancel")) return st->cancel = v != 0, 1;
  if (ans_key(k, n, "strip_status")) return st->status &= ~ans_mask(v), 1;
  if (ans_key(k, n, "absorb")) {   // (the declaring mod's answer only)
    if (st->own_mod < 0 || st->own_mod != mod) return 0;
    return st->absorb = v != 0, 1;
  }
  return -1;
}
static bool hurt_match(lua_State* L, void* ud) { return player_filter(L, ((const HurtState*)ud)->target); }

// Pure damage_formula functions (bh_pure.h, WASM_LOADTIME_COMPILE.md §14): every mod's that is on, in load order, each
// on the amount so far: (amount, element bits, status bits) -> the new amount. No lock (the pool's own claim); a
// failed or skipped call answers the function's default (native: the amount unchanged).
static bool ev_pure_damage(double* amount, uint32_t elements, uint32_t status) {
  bool changed = false;
  for (int i = 0; i < g_nmods; i++) {
    LoadedMod* m = g_mods[i];
    PureSet* ps = m->pure;
    if (!ps || m->mod.off.load(std::memory_order_relaxed)) continue;
    for (int f = 0; f < ps->nfn; f++) {
      const PureFn& fn = ps->fn[f];
      if (fn.module < 0 || fn.d.kind != kPureDamage) continue;
      PureVal a[3];
      a[0].d = *amount;
      a[1].I = 0, a[1].i = (int32_t)elements;
      a[2].I = 0, a[2].i = (int32_t)status;
      double out = *amount;
      if (!pure_call(*ps, f, a, &out, m->mod.debug) && !fn.d.native) out = fn.d.def;
      if (out != *amount) *amount = out, changed = true;
    }
  }
  return changed;
}

// Pure stat_curve functions (bh_pure.h, WASM_LOADTIME_COMPILE.md §15): every mod's that is on, in load order, each on
// the total so far. Baked over (stat 0-15, whole total 0-1023): a total between two whole ones is interpolated (the
// game's totals are floats); a total outside 0..1023 (or NaN) is left as it is. A table read: no call, no lock, so any
// thread may ask, inside game locks too (DEF and LCK run under the collision lock).
static bool ev_pure_curve(uint8_t stat, double* total) {
  bool changed = false;
  for (int i = 0; i < g_nmods; i++) {
    LoadedMod* m = g_mods[i];
    PureSet* ps = m->pure;
    if (!ps || m->mod.off.load(std::memory_order_relaxed)) continue;
    for (int f = 0; f < ps->nfn; f++) {
      const PureFn& fn = ps->fn[f];
      double x = *total, out;
      if (fn.d.kind != kPureCurve || !(x >= 0 && x < 1024)) continue;
      int32_t n = (int32_t)x, at[2] = {stat, n}, next[2] = {stat, n + 1};
      if (!pure_baked(fn, at, &out)) continue;
      double up, frac = x - n;
      if (frac > 0 && n < 1023 && pure_baked(fn, next, &up)) out += (up - out) * frac;
      if (out != x) *total = out, changed = true;
    }
  }
  return changed;
}
// cell_height (WASM_LOADTIME_COMPILE.md §17): the 16 column tops (0-16) of mod `mod_id`'s baked cell_height function
// `pure_id`, for the kind file's pure: shapes (hodproxy.cpp, once after load_mods, before the collision ports go in).
// nullptr, or why there is no answer.
static const char* pure_cell_tops(const char* mod_id, const char* pure_id, int tops[16]) {
  for (int i = 0; i < g_nmods; i++) {
    LoadedMod* m = g_mods[i];
    if (strcmp(m->mod.id, mod_id)) continue;
    if (m->mod.off.load(std::memory_order_relaxed)) return "its mod is off (see its behaviour lines)";
    PureSet* ps = m->pure;
    for (int f = 0; ps && f < ps->nfn; f++) {
      const PureFn& fn = ps->fn[f];
      if (strcmp(fn.d.id, pure_id)) continue;
      if (fn.d.kind != kPureCell) return "that pure function is not of kind cell_height";
      for (int32_t x = 0; x < 16; x++) {
        double v;
        if (!pure_baked(fn, &x, &v)) return "the function has no baked answers (it failed)";
        tops[x] = v < 0 ? 0 : v > 16 ? 16 : (int)v;
      }
      return nullptr;
    }
    return "its mod has no such pure function";
  }
  return "its mod is not loaded (not on, or not a behaviour mod of this start)";
}
// hit_filter (bh_pure.h, WASM_LOADTIME_COMPILE.md §18). 823C4EC8 (r3 the querying request, r4 a listed entry, r5 the
// mode) runs both ways; the mode says which record attacks (the census of 2026-12-03): the entry in 0x01, 0x15,
// 0x40000015 and 0x40000001; the query in 0x0C, 0x03 and 0x40000002. 0 query, 1 entry, -1 any other mode (0x40000008,
// the body push, and modes not seen): never filtered.
static int hit_attacker_side(uint32_t mode) {
  switch (mode) {
    case 0x01: case 0x15: case 0x40000015u: case 0x40000001u: return 1;
    case 0x0C: case 0x03: case 0x40000002u: return 0;
    default: return -1;
  }
}
// A request's class from its source object (+16 through the handle table, that object's +8 word): 0 no handle, 1 a
// stage object, 2 a player, 3 an enemy, 4 a player's sub-weapon (+8 0x08), 5 an enemy shot, 6 a player's main weapon
// hit (+8 0x20: Simon's whip, game check H2c 2026-12-03; others not checked), 7 anything else (an unknown word, or a handle the table
// doesn't hold)
static int hit_class(bool has_handle, bool found, uint32_t w8) {
  if (!has_handle) return 0;
  if (!found) return 7;
  switch (w8) {
    case 0x1: return 1;
    case 0x2: return 2;
    case 0x4: return 3;
    case 0x8: return 4;
    case 0x10: return 5;
    case 0x20: return 6;
    default: return 7;
  }
}
// how: 0 the attacker's record has the attack bit 0x2, 1 it doesn't (contact: 0x1; the whip's 800200C1 too)
static int hit_how(uint32_t attacker_flags) { return (attacker_flags & 0x2) ? 0 : 1; }
// Whether a hit the game found stands: false when some on mod's baked hit_filter answers 0 for (attacker, target,
// how). A table read, no call, no lock: from inside the collision lock.
static bool ev_pure_hit_keep(int attacker, int target, int how) {
  const int32_t at[3] = {attacker, target, how};
  for (int i = 0; i < g_nmods; i++) {
    LoadedMod* m = g_mods[i];
    PureSet* ps = m->pure;
    if (!ps || m->mod.off.load(std::memory_order_relaxed)) continue;
    for (int f = 0; f < ps->nfn; f++) {
      const PureFn& fn = ps->fn[f];
      double v;
      if (fn.d.kind == kPureHit && pure_baked(fn, at, &v) && v < 0.5) return false;
    }
  }
  return true;
}
// A declared shot's shot_path function (bh_pure.h, WASM_LOADTIME_COMPILE.md §15.4): its offset from where it started at
// age t (seconds) with its shot line's path_args, as two calls (axis 0 x, 1 y). False: no answer this frame (the mod or
// the function is off, or a call failed with the default "native"): the shot keeps its own path. A failed call with a
// number default answers that number for both axes. No lock (the pool's own claim), on the shot's update worker.
static bool ev_pure_path(int decl, double t, double* dx, double* dy) {
  if (decl < 0 || decl >= g_nenemy_decls) return false;
  const EnemyDecl& d = g_enemy_decls[decl];
  if (!d.shot || !d.o.path[0] || d.o.path_fn < 0 || d.mod >= g_nmods) return false;
  LoadedMod* m = g_mods[d.mod];
  PureSet* ps = m->pure;
  if (!ps || m->mod.off.load(std::memory_order_relaxed) || d.o.path_fn >= ps->nfn) return false;
  const PureFn& fn = ps->fn[d.o.path_fn];
  if (fn.module < 0 || fn.d.kind != kPurePath) return false;   // (off: pure_call fails, and the default answers)
  PureVal a[5];
  a[0].d = t;
  for (int i = 0; i < 3; i++) a[1 + i].d = d.o.has_args ? d.o.path_args[i] : 0.0;
  a[4].I = 0, a[4].i = 0;
  double x = 0, y = 0;
  bool ok = pure_call(*ps, d.o.path_fn, a, &x, m->mod.debug);
  if (ok) {
    a[4].i = 1;
    ok = pure_call(*ps, d.o.path_fn, a, &y, m->mod.debug);
  }
  if (!ok) {
    if (fn.d.native) return false;
    x = y = fn.d.def;
  }
  *dx = x, *dy = y;
  return true;
}

// A player's stat total (the stat getters, the status summary): the pure stat_curve functions, then the modifiers
static bool ev_stat_chain(uint8_t stat, uint64_t player, double* value, int32_t weapon = -1) {
  bool curved = g_pure_curve.load(std::memory_order_relaxed) > 0 && ev_pure_curve(stat, value);
  return ev_modifiers(stat, player, -1, value, weapon) || curved;
}
// Whether the stat getters have anything to do (a live modifier or a stat_curve)
static bool ev_stats_live() {
  return g_rules_live[RT_MODIFIER].load(std::memory_order_relaxed) > 0 || g_pure_curve.load(std::memory_order_relaxed) > 0;
}

// From the incoming-damage hooks: target / source are guest objects (source 0: unknown), by the player behind the
// source (0: none known); returns whether to change
// rule_absorb (players, v0.47): a damage rule's absorb: *cancel false, *amount the heal; without it an absorb is a
// cancel, and so is an absorb whose amount reached is 0 (a set = 0 / scale = 0 rule before it)
static bool ev_hurt(uint32_t target, Kind tk, uint32_t source, Kind sk, double* amount, uint32_t* bits, bool* cancel,
                    bool* absorb = nullptr, uint32_t by = 0, bool* rule_absorb = nullptr) {
  if (!ev_ready() || !ev_wants(EV_HURT)) return false;
  int decl = tk == K_ENEMY && absorb ? game_enemy_decl(target) : -1;
  HurtState st = {obj_get(target, tk), source && sk != K_NONE ? obj_get(source, sk) : 0, by ? obj_get(by, K_PLAYER) : 0,
                  *amount, *bits & kElementMask,
                  *bits & kStatusMask, false, false,
                  decl >= 0 && decl < g_nenemy_decls ? (int32_t)g_enemy_decls[decl].mod : -1};
  if (!st.target) return false;
  // damage rules first (players, and a mod's own enemies with that mod's rules only, v0.47: base-game enemies are
  // read-only), then the chain unless a rule cancelled or absorbed
  bool rabs = false, changed = false;
  if (tk == K_PLAYER) {
    changed = ev_damage_rules(st.target, &st.amount, st.elements, &st.status, &st.cancel, rule_absorb ? &rabs : nullptr);
    if (rabs && !(st.amount > 0)) rabs = false;   // (nothing reached: a set = 0 / scale = 0 rule first; a cancel, never
                                                   //  a heal of 0: f1 = -0 would reach the game's damage branch)
  }
  else if (tk == K_ENEMY && st.own_mod >= 0)
    changed = ev_damage_rules(st.target, &st.amount, st.elements, &st.status, &st.cancel, nullptr, false, st.own_mod);
  if (!st.cancel && tk == K_PLAYER && g_pure_damage.load(std::memory_order_relaxed) > 0)   // (then pure functions)
    changed |= ev_pure_damage(&st.amount, st.elements, st.status);
  static const BlockSpec kSpec = {EV_HURT, WAIT_ANSWER, 6, hurt_args, hurt_read, hurt_stop, hurt_match, nullptr, nullptr,
                                  nullptr, hurt_answer};
  if (!st.cancel && ev_has(EV_HURT)) changed |= ev_block(kSpec, &st, sizeof st);
  if (tk == K_PLAYER && g_rec_n.load(std::memory_order_relaxed)) {   // (hod.debug.record: the answer the game gets)
    char j[96];
    snprintf(j, sizeof j, "{\"amount\": %.17g, \"cancel\": %s%s}", std::isfinite(st.amount) ? st.amount : 0.0,
             st.cancel && !rabs ? "true" : "false", rabs ? ", \"absorb\": true" : "");
    rec_answer(st.target, EV_HURT, j);
  }
  if (!changed) return false;
  *amount = st.amount;
  *bits = (*bits & ~kStatusMask) | st.status;
  *cancel = st.cancel && !rabs;
  if (absorb) *absorb = st.absorb;
  if (rule_absorb) *rule_absorb = rabs;
  return true;
}

// A heal reaching the player damage hook (8244BF10 with a negative power: heal colliders, ally strikes, an absorb;
// v0.47): the damage rules with heals on its size (positive). Returns whether it changed; *cancel: no heal
static bool ev_heal_rules(uint32_t target, double* amount, bool* cancel) {
  *cancel = false;
  if (!ev_ready() || g_rules_live[RT_DAMAGE].load(std::memory_order_relaxed) <= 0) return false;
  Kind have = K_NONE;
  uint64_t h = obj_find(target, &have);
  if (!h || have != K_PLAYER) return false;
  uint32_t status = 0;
  bool changed = ev_damage_rules(h, amount, 0, &status, cancel, nullptr, true);
  if (!(*amount >= 0)) *amount = 0;
  return changed;
}

// mp_gain (before MP is added): (player, amount, source code: hod.mp_sources) -> a number, the new amount
struct MpState {
  uint64_t player;
  double amount;
  int32_t source;
};
static void mp_args(const void* s, EmitArg* a) {
  const MpState* st = (const MpState*)s;
  a[0] = {EmitArg::HANDLE, {}};
  a[0].h = st->player;
  a[1] = {EmitArg::NUM, {}};
  a[1].d = st->amount;
  a[2] = {EmitArg::INT, {}};
  a[2].i = st->source;
}
static void mp_read(lua_State* L, void* ud) {
  int isnum = 0;
  lua_Number v = lua_tonumberx(L, -1, &isnum);
  if (isnum && v == v && v > -1e9 && v < 1e9) ((MpState*)ud)->amount = v;
}
static int mp_answer(void* s, const char* k, size_t n, double v, int) {   // (WASM: answer("amount", n))
  if (!ans_key(k, n, "amount")) return -1;
  if (!(v == v && v > -1e9 && v < 1e9)) return 0;
  ((MpState*)s)->amount = v;
  return 1;
}
static bool ev_mp_gain(uint32_t player, int32_t index, int source, double* amount) {
  if (!ev_ready() || !ev_wants(EV_MP_GAIN)) return false;
  MpState st = {obj_get(player, K_PLAYER, index), *amount, source};
  if (!st.player) return false;
  bool changed = ev_modifiers(MS_MP_GAIN, st.player, source, &st.amount);   // (modifiers first, then the chain)
  static const BlockSpec kSpec = {EV_MP_GAIN, WAIT_ANSWER, 3, mp_args, mp_read, nullptr, nullptr, nullptr, nullptr,
                                  nullptr, mp_answer};
  if (ev_has(EV_MP_GAIN)) changed |= ev_block(kSpec, &st, sizeof st);
  if (!changed) return false;
  *amount = st.amount;
  return true;
}

// subweapon_cost (v0.35; the throw's cost read, 823CA298 at the 82450C88 call): (player, item, cost) -> a number, the new
// cost. item is the global item id thrown (a sub-weapon, a bullet soul or a B-slot glyph); cost the native row value so
// far. Modifiers first (stat "subweapon_cost", their `item` key = this item), then the handler chain; the result is
// floor(x + 0.5) within 0-65535 (the game's cost is a u16). Filter {player =, character =}.
struct SubCostState {
  uint64_t player;   // (first: player_match's ud)
  int32_t item;
  double cost;
};
static void subcost_args(const void* s, EmitArg* a) {
  const SubCostState* st = (const SubCostState*)s;
  a[0] = {EmitArg::HANDLE, {}};
  a[0].h = st->player;
  a[1] = {EmitArg::INT, {}};
  a[1].i = st->item;
  a[2] = {EmitArg::NUM, {}};
  a[2].d = st->cost;
}
static void subcost_read(lua_State* L, void* ud) {
  int isnum = 0;
  lua_Number v = lua_tonumberx(L, -1, &isnum);
  if (isnum && v == v && v > -1e9 && v < 1e9) ((SubCostState*)ud)->cost = v;
}
static int subcost_answer(void* s, const char* k, size_t n, double v, int) {   // (WASM: answer("cost", n))
  if (!ans_key(k, n, "cost")) return -1;
  if (!(v == v && v > -1e9 && v < 1e9)) return 0;
  ((SubCostState*)s)->cost = v;
  return 1;
}
static uint32_t subcost_round(double v) {
  v = std::floor(v + 0.5);
  return !(v > 0) ? 0 : v > 65535 ? 65535 : (uint32_t)v;
}
// From the hook: player the guest entity, item the global item id, *cost the game's cost (in and out). true: changed.
static bool ev_subweapon_cost(uint32_t player, int32_t owner_index, int32_t item, uint32_t* cost) {
  if (!ev_ready() || !ev_wants(EV_SUBWEAPON_COST)) return false;
  SubCostState st = {obj_get(player, K_PLAYER, owner_index), item, (double)*cost};
  if (!st.player) return false;
  bool changed = ev_modifiers(MS_SUBWEAPON_COST, st.player, -1, &st.cost, item);   // (modifiers first, then the chain)
  static const BlockSpec kSpec = {EV_SUBWEAPON_COST, WAIT_OWNER_UPDATE, 3, subcost_args, subcost_read, nullptr,
                                  player_match, nullptr, nullptr, nullptr, subcost_answer};
  if (ev_has(EV_SUBWEAPON_COST)) changed |= ev_block(kSpec, &st, sizeof st);
  if (!changed) return false;
  uint32_t out = subcost_round(st.cost);
  if (out == *cost) return false;
  *cost = out;
  return true;
}

// attack (the player's own hit built: research 2026-11-29): (player, hit or nil) -> {add_elements = mask or names,
// scale = n}. scale (0-1000; DSS gaps 2) multiplies the hit's damage, each handler's on the product so far: features.h
// applies it at the two callers of the flags function (the whip hit setup 8246F5C0: the hit's float +0x110, stored
// just before; the weapon collision query 82469D18: the integer damage in r8 for the shape it registers next), as
// floor(damage x scale), at least 1 (the compiled nathan-dss RefreshWhip's rule). Filter {player =, character =}.
// cancel = true (Dana's request 7a) ends the chain: this hit deals nothing (features.h: the weapon collision query's
// shape is not registered; the whip hit's damage to an enemy is 0, as the hurt event's enemy cancel).
struct AttackState {
  uint64_t player, hit;   // (player first: player_match's ud)
  uint32_t add;
  double scale;
  bool cancel;
};
static void attack_args(const void* s, EmitArg* a) {
  const AttackState* st = (const AttackState*)s;
  a[0] = {EmitArg::HANDLE, {}};
  a[0].h = st->player;
  a[1] = {st->hit ? EmitArg::HANDLE : EmitArg::NIL, {}};
  a[1].h = st->hit;
}
static void attack_read(lua_State* L, void* ud) {
  if (lua_type(L, -1) != LUA_TTABLE) return;
  AttackState* st = (AttackState*)ud;
  lua_getfield(L, -1, "add_elements");
  uint32_t bits = bits_of(L, -1);
  lua_pop(L, 1);
  int isnum = 0;
  lua_getfield(L, -1, "scale");
  lua_Number k = lua_tonumberx(L, -1, &isnum);
  lua_pop(L, 1);
  st->add |= bits;
  if (isnum && k >= 0 && k <= 1000) st->scale *= k;   // (out of range or NaN: ignored)
  lua_getfield(L, -1, "cancel");
  st->cancel = lua_toboolean(L, -1);
  lua_pop(L, 1);
}
static bool attack_stop(const void* s) { return ((const AttackState*)s)->cancel; }
static int attack_answer(void* s, const char* k, size_t n, double v, int) {   // (WASM: attack_read's fields)
  AttackState* st = (AttackState*)s;
  if (ans_key(k, n, "add_elements")) return st->add |= ans_mask(v), 1;
  if (ans_key(k, n, "scale")) {
    if (!(v >= 0 && v <= 1000)) return 0;   // (out of range or NaN: ignored)
    return st->scale *= v, 1;
  }
  if (ans_key(k, n, "cancel")) return st->cancel = v != 0, 1;
  return -1;
}
// Returns whether anything changes: *add the element bits to add, *scale (when given) the damage factor (1: none),
// *cancel (when given) whether a handler cancelled the hit (the chain stops there; the caller drops the hit)
static bool ev_attack(uint32_t player, uint32_t weapon, uint32_t* add, double* scale = nullptr, bool* cancel = nullptr) {
  if (scale) *scale = 1;
  if (cancel) *cancel = false;
  if (!ev_ready() || !ev_wants(EV_ATTACK)) return false;
  AttackState st = {obj_get(player, K_PLAYER), obj_find(weapon), 0, 1.0, false};
  if (!st.player) return false;
  st.add = ev_attack_rules(st.player, weapon, &st.scale);   // (attack rules first, then the chain adds to them and
  //  multiplies their scale, v0.47)
  static const BlockSpec kSpec = {EV_ATTACK, WAIT_ANSWER, 2, attack_args, attack_read, attack_stop, player_match, nullptr,
                                  nullptr, nullptr, attack_answer};
  if (ev_has(EV_ATTACK)) ev_block(kSpec, &st, sizeof st);
  *add = st.add;
  if (scale) *scale = st.scale;
  if (cancel) *cancel = st.cancel;
  return st.add != 0 || (scale && st.scale != 1) || st.cancel;
}

// The damage after an attack scale k: floor(damage x k), at least 1 (a damage of 0 or less, or a bad value, is kept)
static double ev_attack_scaled(double damage, double k) {
  if (!(damage > 0) || !(damage < 1e9) || k == 1 || !(k >= 0)) return damage;
  double v = std::floor(damage * k);
  return v < 1 ? 1 : v > 1e9 ? 1e9 : v;   // (a chain of large scales stays within an int)
}

// mastery (8245D008, a sub-weapon / glyph / spirit / beast mastery award to this machine's player; DSS gaps 2):
// (player, kind, index, points) -> a number, the points instead (floored, 0-99999). kind: the cast kind (2 subweapon,
// 6 glyph, 7 spirit, 8 beast), index the skill's index as the cast event's; points what the game added (less at the
// save's 99999 cap). Each handler sees the points so far. Filter {player =, character =}.
struct MasteryState {
  uint64_t player;   // (first: player_match's ud)
  int32_t kind, index;
  double points;
};
static void mastery_args(const void* s, EmitArg* a) {
  const MasteryState* st = (const MasteryState*)s;
  a[0] = {EmitArg::HANDLE, {}};
  a[0].h = st->player;
  a[1] = {EmitArg::INT, {}};
  a[1].i = st->kind;
  a[2] = {EmitArg::INT, {}};
  a[2].i = st->index;
  a[3] = {EmitArg::INT, {}};
  a[3].i = (int64_t)st->points;
}
static void mastery_read(lua_State* L, void* ud) {
  int isnum = 0;
  lua_Number v = lua_tonumberx(L, -1, &isnum);
  if (!isnum || v != v) return;
  v = std::floor(v);
  ((MasteryState*)ud)->points = v < 0 ? 0 : v > 99999 ? 99999 : v;
}
static int mastery_answer(void* s, const char* k, size_t n, double v, int) {   // (WASM: answer("points", n))
  if (!ans_key(k, n, "points")) return -1;
  if (v != v) return 0;
  v = std::floor(v);
  ((MasteryState*)s)->points = v < 0 ? 0 : v > 99999 ? 99999 : v;
  return 1;
}
// The cast kind of the mastery call's game kind (1, 3, 6, 7; game_skill_kind's inverse), 0 for another
static int ev_mastery_cast_kind(int game_kind) {
  return game_kind == 1 ? 2 : game_kind == 3 ? 6 : game_kind == 6 ? 7 : game_kind == 7 ? 8 : 0;
}
static bool ev_mastery_wanted() { return ev_ready() && ev_has(EV_MASTERY); }
// From the hook: player the guest entity, game_kind / index the call's r4 / r5, *points the game's (in and out)
static bool ev_mastery(uint32_t player, int game_kind, int32_t index, int32_t* points) {
  if (!ev_mastery_wanted()) return false;
  MasteryState st = {obj_get(player, K_PLAYER), ev_mastery_cast_kind(game_kind), index, (double)*points};
  if (!st.player || !st.kind) return false;
  static const BlockSpec kSpec = {EV_MASTERY, WAIT_ANSWER, 4, mastery_args, mastery_read, nullptr, player_match, nullptr,
                                  nullptr, nullptr, mastery_answer};
  if (!ev_block(kSpec, &st, sizeof st) || (int32_t)st.points == *points) return false;
  *points = (int32_t)st.points;
  return true;
}

// --- cast / cast_preload (research 2026-11-29, CAST_EQUIP_ANIM_DRAW_MENU_RESEARCH in the session notes) ---------------
// cast: (player, kind, index, level) -> "native" (no change), "handled" (no native object; the cast succeeds) or
// "refuse" (nothing happens; the MP the character spent is given back). The first non-native answer decides (v0.8);
// a handler that can't run (busy lock, error, stop) gives its declared miss (hod.on's miss=, default "native").
// cast_preload: (player, kind, index) when the game preloads an equipped skill -> "handled" or "refuse" (load
// nothing: only for skills the game has no preload of its own, i.e. mod rows) or "native".
struct CastState {
  int32_t kind, index;   // (first: cast_match's ud is the state)
  uint64_t player;
  int32_t level;
  uint8_t answer;
  bool preload;
};
static void cast_args(const void* s, EmitArg* a) {
  const CastState* st = (const CastState*)s;
  a[0] = {EmitArg::HANDLE, {}};
  a[0].h = st->player;
  a[1] = {EmitArg::INT, {}};
  a[1].i = st->kind;
  a[2] = {EmitArg::INT, {}};
  a[2].i = st->index;
  a[3] = {EmitArg::INT, {}};
  a[3].i = st->level;
}
static void cast_read(lua_State* L, void* ud) {
  int v = cast_answer_of(L, -1);
  if (v > 0) ((CastState*)ud)->answer = (uint8_t)v;
}
static bool cast_stop(const void* s) { return ((const CastState*)s)->answer != CAST_NATIVE; }
static void cast_wasm(void* s, int32_t r) {   // (WASM: 0 native, 1 handled, 2 refuse)
  if (r == CAST_HANDLED || r == CAST_REFUSE) ((CastState*)s)->answer = (uint8_t)r;
}
// (only for a cast its filter's kind and index would match: a busy mod's miss never answers another skill)
static void cast_miss(void* s, const ChainEntry& e) {
  CastState* st = (CastState*)s;
#ifdef HOD_FORK_HOST
  if (!miss_hears(e.who, EV_CAST, e.mod, st->player, st->kind, st->index)) return;
#endif
  if ((e.fkind >= 0 && e.fkind != st->kind) || (e.findex >= 0 && e.findex != st->index)) return;
  if (st->answer == CAST_NATIVE && e.miss <= CAST_REFUSE) st->answer = e.miss;
}

// From the cast hook (the player's worker; guest: the player object): the answer (CastAnswer)
// A claim decided the cast: the cast handlers of every mod are notified at the player's drain instead (v0.8: declared
// answers are final); keep: the claim charged MP (never evicted, v0.10)
static void ev_cast_notify(uint8_t ev, const CastState& st, int32_t pindex, bool keep) {
  if (!ev_has(ev)) return;
  EmitArg a[4];
  cast_args(&st, a);
  int nargs = ev == EV_CAST ? 4 : 3;
  int owner = pindex >= 0 && pindex < kMaxPlayers ? pindex : kOwnerGlobal;
  uint64_t mud = 0;
  int32_t ki[2] = {st.kind, st.index};
  memcpy(&mud, ki, sizeof mud);
  for (int i = 0; i < g_nmods; i++) {
    LoadedMod* m = g_mods[i];
    if (m->mod.off.load()) continue;
    bool has = m->lua && (m->lua->event_mask & (1ull << ev));
    for (int w = 0; w < m->nwasm && !has; w++) has = m->wasm[w] && (m->wasm[w]->event_mask & (1ull << ev));
    if (!has) continue;
    if (!defer_notify(m->mod.defer, owner, keep ? DC_KEEP : DC_NOTE, ev, a, nargs, kSeqAll, -2, 0, cast_match, mud,
                      g_stage_gen.load()) &&
        keep && !m->mod.off.exchange(true))
      mod_log_must(m->mod, "turned off for the rest of this start: its queue of paid cast notices is full");
  }
}

// From the cast hook (the player's worker; guest: the player object): the answer (CastAnswer). *mp_cost: the MP the
// deciding claim costs (the hook checks and spends it on the owner's machine only, v0.9). A claim's cast handlers are
// notified only for a cast that goes ahead: at once when it costs nothing, else by ev_cast_paid after the hook's MP
// check (a refused cast notifies nobody: a short-of-MP cast must never look like a cast to the mod).
static uint8_t ev_cast(uint32_t guest, int32_t pindex, int32_t kind, int32_t index, int32_t level,
                       float* mp_cost = nullptr) {
  if (mp_cost) *mp_cost = 0;
  if (!ev_ready() || !ev_wants(EV_CAST)) return CAST_NATIVE;
  CastState st = {kind, index, obj_get(guest, K_PLAYER, pindex), level, CAST_NATIVE, false};
  if (!st.player) return CAST_NATIVE;
  DWORD err = GetLastError();
  uint8_t ans = CR_NATIVE;
  float mp = 0;
  if (ev_claims(kind, index, st.player, &ans, &mp)) {
    if (mp_cost) *mp_cost = mp;
    st.answer = ans;
    if (ans != CR_REFUSE && !(mp > 0)) ev_cast_notify(EV_CAST, st, pindex, false);
    SetLastError(err);
    return ans;
  }
  if (!ev_has(EV_CAST)) {
    SetLastError(err);
    return CAST_NATIVE;
  }
  OwnerScope scope(pindex, 1, true);
  static const BlockSpec kSpec = {EV_CAST, WAIT_OWNER_UPDATE, 4, cast_args, cast_read, cast_stop, cast_match, cast_miss,
                                  cast_wasm};
  ev_block(kSpec, &st, sizeof st);
  SetLastError(err);
  return st.answer;
}

// After the cast hook's MP check of a claim that costs MP and went ahead: its cast handlers are notified (paid: MP was
// spent on this machine, a keep-class notice that is never evicted, v0.10)
static void ev_cast_paid(uint32_t guest, int32_t pindex, int32_t kind, int32_t index, int32_t level, bool paid) {
  if (!ev_ready()) return;
  DWORD err = GetLastError();
  CastState st = {kind, index, obj_find(guest), level, CAST_HANDLED, false};
  if (st.player) ev_cast_notify(EV_CAST, st, pindex, paid);
  SetLastError(err);
}

// cast_fire (Dana's request 9, Lua sub-weapons): (player, kind, index, level, x, y, dir), a notification queued when a
// "handled" cast's launcher reaches its skill-factory call, the call the factory hook skips: the moment and the place
// (the launcher's own point, launcher +0x48, stage pixels) and facing (1 / -1) the game would have made the native
// object with. Every machine that ran the cast (a remote copy's replay too) gets it; none when the launcher went
// before firing (the cast was cut short). kind / index the launcher's cast kind and index (+0x8C / +0x88, as the cast
// event's); level 0-based (the factory's r9). Filter kind / index as cast's.
static void ev_cast_fire(uint32_t guest, int32_t pindex, int32_t kind, int32_t index, int32_t level, double x, double y,
                         int32_t dir) {
  if (!ev_ready() || !ev_has(EV_CAST_FIRE)) return;
  DWORD err = GetLastError();
  uint64_t player = obj_find(guest);
  if (player && std::isfinite(x) && std::isfinite(y)) {
    EmitArg a[7];
    a[0] = {EmitArg::HANDLE, {}};
    a[0].h = player;
    a[1] = {EmitArg::INT, {}};
    a[1].i = kind;
    a[2] = {EmitArg::INT, {}};
    a[2].i = index;
    a[3] = {EmitArg::INT, {}};
    a[3].i = level;
    a[4] = {EmitArg::NUM, {}};
    a[4].d = x;
    a[5] = {EmitArg::NUM, {}};
    a[5].d = y;
    a[6] = {EmitArg::INT, {}};
    a[6].i = dir < 0 ? -1 : 1;
    int owner = pindex >= 0 && pindex < kMaxPlayers ? pindex : kOwnerGlobal;
    uint64_t mud = 0;
    int32_t ki[2] = {kind, index};
    memcpy(&mud, ki, sizeof mud);
    for (int i = 0; i < g_nmods; i++) {
      LoadedMod* m = g_mods[i];
      if (m->mod.off.load()) continue;
      bool has = m->lua && (m->lua->event_mask & (1ull << EV_CAST_FIRE));
      for (int w = 0; w < m->nwasm && !has; w++) has = m->wasm[w] && (m->wasm[w]->event_mask & (1ull << EV_CAST_FIRE));
      if (has)
        defer_notify(m->mod.defer, owner, DC_NOTE, EV_CAST_FIRE, a, 7, kSeqAll, -2, 0, cast_match, mud,
                     g_stage_gen.load());
    }
  }
  SetLastError(err);
}

// From the equip setter (any thread: the stage-start reload, the equip screen, remote equipment): true = load nothing
static bool ev_cast_preload(uint32_t guest, int32_t pindex, int32_t kind, int32_t index) {
  if (!ev_ready() || !ev_wants(EV_CAST_PRELOAD)) return false;
  CastState st = {kind, index, obj_get(guest, K_PLAYER, pindex), 0, CAST_NATIVE, true};
  if (!st.player) return false;
  DWORD err = GetLastError();
  uint8_t ans = CR_NATIVE;
  float mp = 0;
  if (ev_claims(kind, index, st.player, &ans, &mp)) {   // (the claim table answers the preload too, v0.8)
    st.answer = ans;
    ev_cast_notify(EV_CAST_PRELOAD, st, pindex, false);
    SetLastError(err);
    return ans != CR_NATIVE;
  }
  if (!ev_has(EV_CAST_PRELOAD)) {
    SetLastError(err);
    return false;
  }
  static const BlockSpec kSpec = {EV_CAST_PRELOAD, WAIT_OTHER, 3, cast_args, cast_read, cast_stop, cast_match, nullptr,
                                  cast_wasm};
  ev_block(kSpec, &st, sizeof st);
  SetLastError(err);
  return st.answer != CAST_NATIVE;
}

// --- item_use / pickup (ITEM_EVENTS_RE.md §5) ---------------------------------------------------------------------------
// item_use: (player, kind, index, how) when the owner's game applies a consumable (8245B100; how "button" from the item
// button, "pickup" an instant field pickup); pickup: (player, kind, index, x, y, src) before the owner's game gives an
// item it was sent (82460F40, message 260; x, y the player's position in this build, src the source object's handle
// when it is one the engine knows, else nil). Answers "native" / "handled" / "refuse" (features.h does them); the first
// non-native answer decides. A handler that returns no answer gives its result= (default "native"); one that can't run
// (busy lock, error) gives its miss= (default its result=), only for an item its filter's kind and index would match.
// No claim table (no replay, §5.4). An added item row of a mod (behaviour.txt `item`) answers "refuse" unless that
// mod's own registrations answered it (a run, or a miss): its row data never runs natively without its script.
struct ItemState {
  ItemKey key;     // (first: item_match's ud is the state)
  double x, y;
  uint64_t src;
  int32_t row_mod;   // the mod whose added item row this is (-1: none)
  int32_t cur_mod;   // the chain step's mod (begin)
  uint8_t answer;    // CastAnswer
  uint8_t cur_result;   // the chain step's result= (begin)
  bool decided;      // row_mod's own registrations answered
};
static void item_args(const void* s, EmitArg* a) {
  const ItemState* st = (const ItemState*)s;
  a[0] = {EmitArg::HANDLE, {}};
  a[0].h = st->key.player;
  a[1] = {EmitArg::INT, {}};
  a[1].i = st->key.kind;
  a[2] = {EmitArg::INT, {}};
  a[2].i = st->key.index;
  if (st->key.how != HOW_NONE) {   // (item_use)
    a[3] = {EmitArg::STR, {}};
    a[3].i = st->key.how;
    return;
  }
  a[3] = {EmitArg::NUM, {}};
  a[3].d = st->x;
  a[4] = {EmitArg::NUM, {}};
  a[4].d = st->y;
  a[5] = {st->src ? EmitArg::HANDLE : EmitArg::NIL, {}};
  a[5].h = st->src;
}
static void item_note(ItemState* st, uint8_t ans) {
  if (st->answer == CAST_NATIVE) st->answer = ans;
  if (st->cur_mod == st->row_mod) st->decided = true;
}
static void item_read(lua_State* L, void* ud) {
  ItemState* st = (ItemState*)ud;
  int v = cast_answer_of(L, -1);
  item_note(st, (uint8_t)(v >= 0 ? v : st->cur_result));
}
static bool item_stop(const void* s) { return ((const ItemState*)s)->answer != CAST_NATIVE; }
static void item_wasm(void* s, int32_t r) {   // (WASM: 0 native, 1 handled, 2 refuse; anything else: no answer)
  if (r >= CAST_NATIVE && r <= CAST_REFUSE) item_note((ItemState*)s, (uint8_t)r);
}
static void item_begin(void* s, const ChainEntry& e) {
  ItemState* st = (ItemState*)s;
  st->cur_mod = e.mod;
  st->cur_result = e.result <= CAST_REFUSE ? e.result : CAST_NATIVE;
}
static void item_miss(void* s, const ChainEntry& e) {
  ItemState* st = (ItemState*)s;
#ifdef HOD_FORK_HOST
  if (!miss_hears(e.who, EV_PICKUP, e.mod, st->key.player, st->key.kind, st->key.index)) return;   // (item_use: the same rows)
#endif
  if ((e.fkind >= 0 && e.fkind != st->key.kind) || (e.findex >= 0 && e.findex != st->key.index)) return;
  if (e.miss > CAST_REFUSE) return;
  if (st->answer == CAST_NATIVE) st->answer = e.miss;
  if (e.miss != CAST_NATIVE && st->cur_mod == st->row_mod) st->decided = true;   // (a native miss is no answer: a
}                                                                                  //  row still refuses)
static bool ev_item_wanted(uint8_t ev) { return ev_has(ev) || !g_item_rows.empty(); }
static uint8_t ev_item_run(uint8_t ev, ItemState& st, const BlockSpec& spec) {
  DWORD err = GetLastError();
  st.row_mod = item_row_owner(st.key.kind, st.key.index);
  if (ev_has(ev)) ev_block(spec, &st, sizeof st);
  if (st.row_mod >= 0 && !st.decided && st.answer == CAST_NATIVE) st.answer = CAST_REFUSE;
  SetLastError(err);
  return st.answer;
}

// From the item-apply hook (8245B100 before; guest: the player object, local and able): the answer (CastAnswer).
// button: from the item button (the player's own update), else an instant pickup (the message drain)
static uint8_t ev_item_use(uint32_t guest, int32_t pindex, int32_t kind, int32_t index, bool button) {
  if (!ev_ready() || !ev_item_wanted(EV_ITEM_USE)) return CAST_NATIVE;
  ItemState st = {{kind, index, obj_get(guest, K_PLAYER, pindex), button ? HOW_BUTTON : HOW_PICKUP}, 0, 0, 0, -1, -1,
                  CAST_NATIVE, CAST_NATIVE, false};
  if (!st.key.player) return item_row_owner(kind, index) >= 0 ? CAST_REFUSE : CAST_NATIVE;
  if (button) {
    OwnerScope scope(pindex, 1, true);
    static const BlockSpec kSpec = {EV_ITEM_USE, WAIT_OWNER_UPDATE, 4, item_args, item_read, item_stop, item_match,
                                    item_miss, item_wasm, item_begin};
    return ev_item_run(EV_ITEM_USE, st, kSpec);
  }
  static const BlockSpec kSpec = {EV_ITEM_USE, WAIT_OTHER, 4, item_args, item_read, item_stop, item_match, item_miss,
                                  item_wasm, item_begin};
  return ev_item_run(EV_ITEM_USE, st, kSpec);
}

// From the pickup hook (82460F40 before, message 260, on the owner's machine; guest: the player object): the answer.
// src: the source object (msg +8's object), 0 when none
static uint8_t ev_pickup(uint32_t guest, int32_t pindex, int32_t kind, int32_t index, double x, double y, uint32_t src) {
  if (!ev_ready() || !ev_item_wanted(EV_PICKUP)) return CAST_NATIVE;
  ItemState st = {{kind, index, obj_get(guest, K_PLAYER, pindex), HOW_NONE}, x, y, src ? obj_find(src) : 0, -1, -1,
                  CAST_NATIVE, CAST_NATIVE, false};
  if (!st.key.player) return item_row_owner(kind, index) >= 0 ? CAST_REFUSE : CAST_NATIVE;
  static const BlockSpec kSpec = {EV_PICKUP, WAIT_OTHER, 6, item_args, item_read, item_stop, item_match, item_miss,
                                  item_wasm, item_begin};
  return ev_item_run(EV_PICKUP, st, kSpec);
}

// --- draw_body (research 2026-11-29; v0.7 A): the body override table answers, the handlers are notified --------------
// The body draw reads player h's override (bh_rules.h: a frame map, a palette, hide) lock-free; the hook checks the
// numbers against the body resource's own frame count (823D1660's check; empty frames refused) and palette rows
// 0-255. draw_body handlers (player, frame, palette: the game's own) only update the override: each draw queues
// them a lossy notification at the player's drain (their return value is not used).
struct BodyState {
  uint64_t player;
  int32_t frame, palette;
};
static void body_args(const void* s, EmitArg* a) {
  const BodyState* st = (const BodyState*)s;
  a[0] = {EmitArg::HANDLE, {}};
  a[0].h = st->player;
  a[1] = {EmitArg::INT, {}};
  a[1].i = st->frame;
  a[2] = {EmitArg::INT, {}};
  a[2].i = st->palette;
}

// Whether any mod registered draw_body at load (asked once at boot: the draw hooks are installed only then)
static bool ev_draw_body_wanted() {
  for (int i = 0; i < g_nmods; i++)
    if ((g_mods[i]->lua && (g_mods[i]->lua->event_mask & (1ull << EV_DRAW_BODY))) || g_mods[i]->mod.rules.wants_body ||
        ev_wasm_has(g_mods[i], EV_DRAW_BODY))
      return true;
  return false;
}
// (*pal_of, *tint: as ev_body_override's)
static bool ev_draw_body(uint32_t guest, int32_t* frame, int32_t* palette, bool* hide, uint32_t* pal_of = nullptr,
                         uint32_t* tint = nullptr) {
  if (pal_of) *pal_of = 0;
  if (tint) *tint = 0xFFFFFF;
  if (!ev_ready() || !ev_wants(EV_DRAW_BODY)) return false;
  Kind k = K_NONE;
  uint64_t h = obj_find(guest, &k);
  if (!h || k != K_PLAYER) return false;   // (only players this stage has seen: no handle is made here)
  DWORD err = GetLastError();
  BodyState st = {h, *frame, *palette};
  bool any = ev_body_override(h, frame, palette, hide, pal_of, tint);
  if (ev_has(EV_DRAW_BODY)) {
    HandleSlot hs;
    int owner = handle_get(g_handles, h, K_PLAYER, &hs) && hs.owner >= 0 && hs.owner < kMaxPlayers ? hs.owner : kOwnerGlobal;
    EmitArg a[3];
    body_args(&st, a);
    for (int i = 0; i < g_nmods; i++) {   // (one entry per mod: -1 its Lua handlers; -2 (stage 5) also every WASM
      bool lua = g_mods[i]->lua && (g_mods[i]->lua->event_mask & (1ull << EV_DRAW_BODY));   //  handler, unfiltered)
      bool wasm = ev_wasm_has(g_mods[i], EV_DRAW_BODY);
      if (lua || wasm) ev_queue(g_mods[i], owner, EV_DRAW_BODY, a, 3, kSeqAll, wasm ? -2 : -1, 0, player_match, h);
    }
  }
  SetLastError(err);
  return any;
}
// A palette_of body draw's frame and palette row (the proxy's frame draw, features.h): with that resource's palette
// (copy found: the override's frame and row, a row past 0-255 row 0), or while it isn't loaded the override's frame
// still with the body's own palette and the game's row (the transform stays, only its palette waits)
struct BodyPalPick { int32_t frame, row; bool use_copy; };
static BodyPalPick body_pal_pick(int32_t mapped_frame, int32_t row, int32_t game_row, bool have_copy) {
  if (!have_copy) return {mapped_frame, game_row, false};
  return {mapped_frame, row >= 0 && row <= 255 ? row : 0, true};
}
// A palette_of hod.draw / draw_quads's palette (the proxy's mods' sprites pass, features.h): with that resource's
// palette (copy found) the draw's own row (-1: row 0), or while it isn't loaded the sprite's own palette at row 0 (a
// row meant for the other table may be past this one's): the draw is never skipped, only its palette waits
struct DrawPalPick { int32_t row; bool use_copy; };
static DrawPalPick draw_pal_pick(int32_t row, bool have_copy) {
  if (!have_copy) return {-1, false};
  return {row >= 0 && row <= 255 ? row : -1, true};
}

// --- menu (research 2026-11-29): (screen, character) once per menu frame, a notification (nothing to answer yet) ------
// On the menu's own draw path with a try-lock. character: on "select" the character under the cursor, on
// "select-confirm" the one confirmed (the game's character number: 1-11 the base characters, 12-15 the host seats);
// -1 (nil): unknown or another screen. features.h opens a game scope around it (hod.sound plays there).
static void ev_drain(int owner, WaitClass wc);
static void ev_menu(uint8_t screen, int32_t character) {
  if (!ev_ready()) return;
  ev_store_deliver();   // (the game-thread point after the save's load, v0.22 D)
  if (TryAcquireSRWLockExclusive(&g_global_lk)) {   // (the menu frame point drains the global queue too, v0.7 C)
    DWORD e = GetLastError();
    budget_new_frame();   // (a menu frame is a frame for the budgets: no stage frame mark runs in menus)
    ev_drain(kOwnerGlobal, WAIT_TRY);
    ev_undo_all();
    SetLastError(e);
    ReleaseSRWLockExclusive(&g_global_lk);
  }
  if (!ev_has(EV_MENU) || screen >= MS_COUNT) return;
  DWORD err = GetLastError();
  ChainScope chain;
  EmitArg a[2] = {{EmitArg::INT, {}}, {character >= 0 ? EmitArg::INT : EmitArg::NIL, {}}};
  a[0].i = screen;
  a[1].i = character;
  uint8_t sc = screen;
  int n = chain ? ev_chain(EV_MENU, chain, false, WAIT_TRY) : 0;
  ev_queue_left(chain, kOwnerGlobal, EV_MENU, a, 2, kSeqAll, menu_match, sc);
  for (int k = 0; k < n; k++) {
    LoadedMod* m = g_mods[chain[k].mod];
    if (m->mod.off.load() || (chain[k].wasm < 0 ? !m->lua : chain[k].wasm >= m->nwasm)) continue;
    if (!ev_lock(m, EV_MENU, WAIT_TRY)) {
      ev_queue(m, kOwnerGlobal, EV_MENU, a, 2, chain[k].seq, chain[k].wasm, chain[k].slot, menu_match, sc);
      continue;
    }
    ev_note(EV_MENU);
    if (chain[k].wasm < 0) lm_emit_seq(m->lua, EV_MENU, a, 2, chain[k].seq, menu_match, nullptr, &sc);
    else ev_wasm_run(m, m->wasm[chain[k].wasm], chain[k].slot, chain[k].seq, EV_MENU, a, 2);
    modlock_release(m->mod.lock);
  }
  SetLastError(err);
}

// --- before_update / after_update (spec §5.1): around a player's native update -------------------------------------------
// (player, dt) on the player's worker under its owner scope (the owner's long wait, v0.10), every Lua handler of the
// event: without a filter for every player, with {player = h} for that player only ({player = true}: every player).
// before_update runs before the game's update (and before this frame's global frame); after_update right after it,
// after the global frame and before the player's own frame/tick. WASM handlers get every player (no filter).
// One player event on its own update (the Lua handlers of ev in chain order; {player = h} filters): a[0] is the
// player's handle
static void ev_player_emit(uint8_t ev, PlayerSlot* ps, int32_t index, const EmitArg* a, int nargs) {
  if (!ev_has(ev)) return;
  ChainScope chain;
  if (!chain) return;
  OwnerScope scope(index, 1, true);
  uint64_t h = ps->h;
  int n = ev_chain(ev, chain, false, WAIT_OWNER_UPDATE);
  ev_queue_left(chain, index, ev, a, nargs, kSeqAll, player_match, h);
  for (int k = 0; k < n; k++) {
    LoadedMod* m = g_mods[chain[k].mod];
    if (m->mod.off.load() || (chain[k].wasm < 0 ? !m->lua : chain[k].wasm >= m->nwasm)) continue;
    if (!ev_lock(m, ev, WAIT_OWNER_UPDATE)) {
      ev_queue(m, index, ev, a, nargs, chain[k].seq, chain[k].wasm, chain[k].slot, player_match, h);
      continue;
    }
    ev_note(ev);
    if (chain[k].wasm < 0) lm_emit_seq(m->lua, ev, a, nargs, chain[k].seq, player_match, nullptr, &h);
    else ev_wasm_run(m, m->wasm[chain[k].wasm], chain[k].slot, chain[k].seq, ev, a, nargs);
    modlock_release(m->mod.lock);
  }
}
// think (enemy, dt) for a declared enemy (bh_enemies.h; plan part A), on the enemy's update worker (features.h's think
// thunk, inside a game scope): only the declaring mod's handlers (Lua with {enemy = id} filters, WASM unfiltered),
// in chain order. A busy mod
// lock skips this frame's think (counted with the queued runs, never queued: a later think with a stale dt is worse
// than none). Returns whether a handler ran. While its handlers run, the worker's `thinking` names the enemy (part C:
// hod.enemy_shot on it is allowed only then).
// One mod's handlers of a declared enemy's or shot's event (think, dying, shot_think), in chain order: its Lua
// handlers whose filter is any declaration or this one (decl), and its WASM handlers (no filter: every declaration of
// the mod; decl_id names it). The caller holds the mod lock.
static bool ev_mod_has(LoadedMod* m, uint8_t ev) {
  if (m->lua && (m->lua->event_mask & (1ull << ev))) return true;
  for (int w = 0; w < m->nwasm; w++)
    if (m->wasm[w] && (m->wasm[w]->event_mask & (1ull << ev))) return true;
  return false;
}
static int ev_decl_chain(LoadedMod* m, uint16_t mi, uint8_t ev, int decl, ChainScope& chain) {
  chain.clear();
  if (LuaMod* lm = m->lua)
    for (int i = 0; i < lm->nhandlers; i++)
      if (lm->handlers[i].event == ev && (lm->handlers[i].findex < 0 || lm->handlers[i].findex == decl))
        chain.push({lm->handlers[i].order, mi, lm->handlers[i].seq, -1, 0, 0, -1, -1, false, 0});
  for (int w = 0; w < m->nwasm; w++) {   // (Lua/WASM parity, 2026-12-03)
    WasmMod* wm = m->wasm[w];
    for (int h = 0; wm && h < wm->nhandlers; h++)
      if (wm->handlers[h].event == ev)
        chain.push({wm->handlers[h].order, mi, wm->handlers[h].seq, w, h, 0, -1, -1, false, 0});
  }
  int n = chain.n;
  for (int i = 1; i < n; i++) {   // (by (order, seq): one mod, so seq breaks every tie)
    ChainEntry e = chain[i];
    int j = i;
    while (j > 0 && (chain[j - 1].order > e.order || (chain[j - 1].order == e.order && chain[j - 1].seq > e.seq))) {
      chain[j] = chain[j - 1];
      j--;
    }
    chain[j] = e;
  }
  return n;
}
struct ThinkingScope {
  ThreadState* t;
  uint32_t prev;
  explicit ThinkingScope(uint32_t standin) : t(ts()), prev(t->thinking) {
    if (!t->broken) t->thinking = standin;
  }
  ~ThinkingScope() {
    if (!t->broken) t->thinking = prev;
  }
  ThinkingScope(const ThinkingScope&) = delete;
  ThinkingScope& operator=(const ThinkingScope&) = delete;
};
static bool ev_enemy_think(uint32_t standin, int decl, double dt) {
  if (!ev_ready() || decl < 0 || decl >= g_nenemy_decls || !ev_has(EV_THINK)) return false;
  const EnemyDecl* d = &g_enemy_decls[decl];
  if (d->mod >= g_nmods) return false;
  LoadedMod* m = g_mods[d->mod];
  if (m->mod.off.load() || !ev_mod_has(m, EV_THINK)) return false;
  ChainScope chain;
  if (!chain) return false;
  uint64_t h = obj_get(standin, K_ENEMY);
  if (!h) return false;
  if (!ev_lock(m, EV_THINK)) return false;
  int n = ev_decl_chain(m, d->mod, EV_THINK, decl, chain);
  modlock_release(m->mod.lock);
  EmitArg a[2] = {{EmitArg::HANDLE, {}}, {EmitArg::NUM, {}}};
  a[0].h = h;
  a[1].d = dt;
  bool ran = false;
  ThinkingScope thinking(standin);
  for (int k = 0; k < n; k++) {   // (the handlers array is kept sorted by (order, seq): already in chain order)
    if (m->mod.off.load()) break;
    if (!ev_lock(m, EV_THINK)) continue;
    ev_note(EV_THINK);
    if (chain[k].wasm < 0) ran |= m->lua && lm_emit_seq(m->lua, EV_THINK, a, 2, chain[k].seq, enemy_match, nullptr, (void*)d);
    else if (chain[k].wasm < m->nwasm) ran |= ev_wasm_run(m, m->wasm[chain[k].wasm], chain[k].slot, chain[k].seq, EV_THINK, a, 2);
    modlock_release(m->mod.lock);
  }
  return ran;
}
// dying (enemy) for a declared enemy (plan part B), once, at the first think after its death started (the stand-in's
// +466 or the module's +64), on the enemy's update worker inside a game scope: only the declaring mod's handlers (Lua
// with {enemy = id} filters, WASM unfiltered: its i32 answer, dying_answer), in chain order. Each may answer {sequence_ticks = n} (a whole number 0..1800; a later answer
// replaces an earlier one): for n ticks (1/60 s each) the template's think doesn't run, the mod's think handlers do (the
// enemy is not alive, e.death_ticks counts down, hod.enemy_move still moves it), then the template's death runs. With
// {template = "beside"} (part E, B1) the template's think (its death: gauge, chest, clear) runs each of those frames
// too, before the mod's, with its death_beside field lines (spec v0.30) and own_shots_only applied around it. A
// busy mod lock skips that handler (its answer: none). Returns the ticks (0: the template's death at once).
struct DyingState {
  const EnemyDecl* d;
  int ticks;
  bool beside;   // (part E, B1) template = "beside": the template's think runs during the sequence too (before the mod's)
};
static bool dying_match(lua_State* L, void* ud) { return enemy_match(L, (void*)((DyingState*)ud)->d); }
static void dying_read(lua_State* L, void* ud) {
  DyingState* st = (DyingState*)ud;
  if (lua_type(L, -1) != LUA_TTABLE) return;
  lua_getfield(L, -1, "sequence_ticks");
  int isint = 0;
  lua_Integer v = lua_tointegerx(L, -1, &isint);
  lua_pop(L, 1);
  if (isint && v >= 0 && v <= kMaxDeathTicks) st->ticks = (int)v;
  lua_getfield(L, -1, "template");
  const char* t = lua_type(L, -1) == LUA_TSTRING ? lua_tostring(L, -1) : nullptr;
  if (t && !strcmp(t, "beside")) st->beside = true;
  else if (t && !strcmp(t, "instead")) st->beside = false;
  lua_pop(L, 1);
}
// A WASM dying handler's i32 answer, as dying_read takes Lua's table
static void dying_answer(DyingState* st, int32_t r) {
  int32_t ticks = r & 0xFFFF;
  if (ticks <= kMaxDeathTicks) st->ticks = ticks;
  if (r & 0x10000) st->beside = true;
  else if (r & 0x20000) st->beside = false;
}
static int ev_enemy_dying(uint32_t standin, int decl, bool* beside = nullptr) {
  if (beside) *beside = false;
  if (!ev_ready() || decl < 0 || decl >= g_nenemy_decls || !ev_has(EV_DYING)) return 0;
  const EnemyDecl* d = &g_enemy_decls[decl];
  if (d->mod >= g_nmods) return 0;
  LoadedMod* m = g_mods[d->mod];
  if (m->mod.off.load() || !ev_mod_has(m, EV_DYING)) return 0;
  ChainScope chain;
  if (!chain) return 0;
  uint64_t h = obj_get(standin, K_ENEMY);
  if (!h) return 0;
  if (!ev_lock(m, EV_DYING)) return 0;
  int n = ev_decl_chain(m, d->mod, EV_DYING, decl, chain);
  modlock_release(m->mod.lock);
  EmitArg a[1] = {{EmitArg::HANDLE, {}}};
  a[0].h = h;
  DyingState st = {d, 0, false};
  ThinkingScope thinking(standin);
  for (int k = 0; k < n; k++) {
    if (m->mod.off.load()) return 0;
    if (!ev_lock(m, EV_DYING)) continue;
    ev_note(EV_DYING);
    DyingState before = st;
    if (chain[k].wasm < 0) {
      if (!m->lua || !lm_emit_seq(m->lua, EV_DYING, a, 1, chain[k].seq, dying_match, nullptr, &st, dying_read)) st = before;
    } else if (chain[k].wasm < m->nwasm) {   // (WASM: -1 no answer; else ticks | 0x10000 beside | 0x20000 instead)
      int32_t r = -1;
      if (ev_wasm_run(m, m->wasm[chain[k].wasm], chain[k].slot, chain[k].seq, EV_DYING, a, 1, &r) && r >= 0)
        dying_answer(&st, r);
    }
    modlock_release(m->mod.lock);
  }
  if (m->mod.off.load()) return 0;
  if (beside) *beside = st.beside && st.ticks > 0;
  return st.ticks;
}

// shot_think (shot, dt) for a declared shot (bh_enemies.h shot lines; plan part D), on the shot's update worker
// (features.h's shot think thunk, inside a game scope): only the declaring mod's handlers (Lua with {shot = id}
// filters, WASM unfiltered), in chain order; a busy mod lock skips the frame, as think. The shot's owner enemy is not `thinking` here (its requests
// are written from its own think only). Returns whether a handler ran.
static bool ev_shot_think(uint32_t wrapper, int decl, double dt) {
  if (!ev_ready() || decl < 0 || decl >= g_nenemy_decls || !g_enemy_decls[decl].shot || !ev_has(EV_SHOT_THINK)) return false;
  const EnemyDecl* d = &g_enemy_decls[decl];
  if (d->mod >= g_nmods) return false;
  LoadedMod* m = g_mods[d->mod];
  if (m->mod.off.load() || !ev_mod_has(m, EV_SHOT_THINK)) return false;
  ChainScope chain;
  if (!chain) return false;
  uint64_t h = obj_get(wrapper, K_SHOT);
  if (!h) return false;
  if (!ev_lock(m, EV_SHOT_THINK)) return false;
  int n = ev_decl_chain(m, d->mod, EV_SHOT_THINK, decl, chain);
  modlock_release(m->mod.lock);
  EmitArg a[2] = {{EmitArg::HANDLE, {}}, {EmitArg::NUM, {}}};
  a[0].h = h;
  a[1].d = dt;
  bool ran = false;
  ThinkingScope thinking(0);
  ThreadState* t = ts();   // (this shot's handlers may hod.spawn_shot: part D2)
  uint32_t prev_shot = t->shot_thinking;
  if (!t->broken) t->shot_thinking = wrapper;
  for (int k = 0; k < n; k++) {
    if (m->mod.off.load()) break;
    if (!ev_lock(m, EV_SHOT_THINK)) continue;
    ev_note(EV_SHOT_THINK);
    if (chain[k].wasm < 0) ran |= m->lua && lm_emit_seq(m->lua, EV_SHOT_THINK, a, 2, chain[k].seq, shot_match, nullptr, (void*)d);
    else if (chain[k].wasm < m->nwasm)
      ran |= ev_wasm_run(m, m->wasm[chain[k].wasm], chain[k].slot, chain[k].seq, EV_SHOT_THINK, a, 2);
    modlock_release(m->mod.lock);
  }
  if (!t->broken) t->shot_thinking = prev_shot;
  return ran;
}

static void ev_update_around(uint8_t ev, PlayerSlot* ps, int32_t index, double dt) {
  EmitArg a[2] = {{EmitArg::HANDLE, {}}, {EmitArg::NUM, {}}};
  a[0].h = ps->h;
  a[1].d = dt;
  ev_player_emit(ev, ps, index, a, 2);
}

// --- equip / anim (research 2026-11-29): changes of what the player update hook read, after the game's update --------
// equip (player, slot 0..14, item id) per changed equipment word; anim (player, clip, frame, motion) when the body
// sprite's clip changes or its drawn frame does (its frame-change counter). The first reading of a player this stage
// only sets the baseline. Players only (the hook reads their body sprite and equipment).
static void ev_player_changes(PlayerSlot* ps, int32_t index, const PlayerReads* rd) {
  if (!rd) return;
  if (rd->has_equip) {
    bool seen = ps->equip_seen;
    for (int s = 0; s < kEquipSlots; s++) {
      if (seen && ps->equip[s] != rd->equip[s]) {
        ps->equip[s] = rd->equip[s];
        EmitArg a[3] = {{EmitArg::HANDLE, {}}, {EmitArg::INT, {}}, {EmitArg::INT, {}}};
        a[0].h = ps->h;
        a[1].i = s;
        a[2].i = (int32_t)rd->equip[s];
        ev_player_emit(EV_EQUIP, ps, index, a, 3);
      }
      ps->equip[s] = rd->equip[s];
    }
    ps->equip_seen = true;
  }
  if (rd->has_anim) {
    bool changed = ps->anim_seen && (ps->clip != rd->clip || ps->anim_count != rd->anim_count);
    ps->clip = rd->clip, ps->anim_count = rd->anim_count, ps->anim_seen = true;
    if (changed) {
      EmitArg a[4] = {{EmitArg::HANDLE, {}}, {EmitArg::INT, {}}, {EmitArg::INT, {}}, {EmitArg::INT, {}}};
      a[0].h = ps->h;
      a[1].i = (int32_t)rd->clip;
      a[2].i = rd->frame;
      a[3].i = rd->motion;
      ev_player_emit(EV_ANIM, ps, index, a, 4);
    }
  }
}

// From the player update hook, before the game's update (guest: the player object, index its player number)
static void ev_before_update(double dt, uint32_t guest, int32_t index) {
  if (!ev_ready() || !ev_has(EV_BEFORE_UPDATE)) return;
  DWORD err = GetLastError();
  if (!(dt >= 0)) dt = 0;
  if (dt > 0.25) dt = 0.25;
  if (PlayerSlot* ps = ev_player(guest, index)) ev_update_around(EV_BEFORE_UPDATE, ps, index, dt);
  SetLastError(err);
}

// --- object events: spawn / remove / death (bh_objects.h) ---------------------------------------------------------------
// The hooks push (any worker, any lock); the first player update of each frame drains the queue before its frame
// event, under g_global_lk: spawn and death make the object's handle if it has none; remove runs its handlers, then
// drops the object's hod.vars in every mod (lm_vars_purge) and releases the handle. Each handler gets (h); a handler
// with filter {kind = "enemy"} runs only for that kind.
static void ev_obj_spawn(uint32_t guest, Kind k) { obj_push(EV_SPAWN, guest, k); }
// hit: after an attack landed (attacker 0 when unknown); queued like the object events (it fires inside collision)
// A hit took HP from target (the damage hooks, after the game applied it): its stamp for damage rules'
// after_hit_seconds (v0.47). Only a handle that exists already (players get theirs at their first update)
static void ev_note_hurt(uint32_t target, Kind tk) {
  if (!ev_ready() || !target) return;
  Kind have = K_NONE;
  uint64_t h = obj_find(target, &have);
  if (h && have == tk) rules_note_hurt(h, now_ms());
}
static void ev_obj_hit(uint32_t attacker, Kind ak, uint32_t target, Kind tk, float hp_lost, uint32_t bits,
                       uint32_t strike = 0) {
  obj_push(EV_HIT, target, tk, attacker, ak, hp_lost, bits, strike);
}
// net: the spawn-event hook saw a mod message (kind 11 / sub 1, bh_net.h): sender, value, the two tags
static void ev_net_seen(uint32_t sender, uint32_t value, uint32_t mod_tag, uint32_t name_tag) {
  if (!(mod_tag & 0x8000) || !name_tag) return;   // (not the engine's: a compiled port's ASCII pair)
  obj_push(EV_NET, sender, K_PLAYER, 0, K_NONE, (float)(value & 0xFFFF), (mod_tag & 0xFFFF) << 16 | (name_tag & 0xFFFF));
}
#ifdef HOD_FORK_HOST
// OpenHoD: a message of any size (data: one packed value, checked), from this PC's player (bh_net.h) or another PC's
static void ev_net_push(uint32_t sender, uint32_t mod_tag, uint32_t name_tag, NvBytes&& data) {
  const NetVal v = nv_keep(std::move(data));   // (also a number: the queue's entry has room for its place in the store only)
  obj_push(EV_NET, sender, K_PLAYER, (uint32_t)v.i, K_NONE, 0, (mod_tag & 0xFFFF) << 16 | (name_tag & 0xFFFF), 1);
}
// A message that came from another PC (bh_host.cpp, in ev_obj_drain): sender the remote copy of its player, mod_tag this
// PC's number of the mod. False: damaged. A name nobody here listens to is no error
static bool ev_net_data(uint32_t sender, uint32_t mod_tag, const char* name, size_t n, NvBytes&& data) {
  if (!net_name_ok(name, n) || !nv_check(data.data(), data.size(), 1)) return false;
  if (const uint32_t tag = net_name_tag(name, n, false)) ev_net_push(sender, mod_tag, tag, std::move(data));
  return true;
}
#endif
static void ev_obj_revive(uint32_t guest) { obj_push(EV_REVIVE, guest, K_PLAYER); }
static void ev_obj_remove(uint32_t guest) { obj_push(EV_REMOVE, guest, K_NONE); }
static void ev_obj_death(uint32_t guest, Kind k) { obj_push(EV_DEATH, guest, k); }

// Drops object h's hod.vars in every mod (each under its lock)
static void ev_vars_purge_all(uint64_t h) {
  for (int m = 0; m < g_nmods; m++) {
    LoadedMod* lm = g_mods[m];
    if (!lm->lua || !lm->lua->has_vars.load(std::memory_order_relaxed) || lm->mod.off.load() || !ev_lock(lm, EV_REMOVE))
      continue;
    lm_vars_purge(lm->lua, h);
    modlock_release(lm->mod.lock);
  }
}

// (under g_global_lk) the queued object events, in order, while this frame's script budget lasts: the rest wait for the
// next frame's drain (bh_evqueue.h), so a burst of spawns is spread over frames and none is lost. Events put off in an
// earlier frame run at this drain whatever the budget (their handlers then answer as the budget says, as before): an
// event waits at most one frame, and the queue holds at most two frames' pushes, also when every frame's budget is spent.
static void ev_obj_drain() {
  static uint32_t s_off_frame;   // (under g_global_lk) the budget frame in which the last drain stopped for the budget
  const uint32_t f = g_budget_frame.load(std::memory_order_relaxed);
#ifdef HOD_FORK_HOST
  if (g_net_tick) g_net_tick();
#endif
  uint32_t carried = g_objq.take();   // (the ones put off come first)
  if (s_off_frame == f) carried = 0;   // (put off in this very frame: they wait for the next one)
  for (uint32_t ran = 0;; ran++) {
    if (ran >= carried && budget_drain_stop()) {
      if (g_objq.left()) s_off_frame = f;
      break;
    }
    const ObjEvent* q = g_objq.next();
#ifdef HOD_FORK_HOST
    if (!q && g_net_next && !budget_drain_stop() && g_net_next()) {   // (then one by one what came from the other PCs, while
      g_objq.take();                                                  //  the frame's budget lasts)
      continue;
    }
#endif
    if (!q) break;
    const ObjEvent e = *q;
    uint8_t kind = e.kind;
    uint64_t h = 0;
    if (e.ev == EV_REMOVE) {
      Kind have = K_NONE;
      h = obj_find(e.guest, &have);
      kind = (uint8_t)have;
    } else {
      if (e.ev == EV_SPAWN) {   // (a tree insert is a new object: a handle still at its address is a lost remove's)
        Kind ok = K_NONE;
        uint64_t old = obj_find(e.guest, &ok);
        // (a player's handle may come from its update first; a script call's handle for the object it made, hod.cast_skill
        //  and the like, is adopted)
        if (old && !(ok == K_PLAYER && e.kind == K_PLAYER) && !(ok == e.kind && obj_adopt_early(e.guest, old))) {
          ev_vars_purge_all(old);
          if (obj_forget(e.guest) == old) handle_release(g_handles, old, now_ms());
        }
      }
      h = obj_get(e.guest, (Kind)e.kind);
    }
    if (!h) continue;   // (a remove of an object never seen, or a full table)
    if (e.ev == EV_HIT) {   // (attacker or nil, target, hp_lost, elements, strike or nil)
      EmitArg a[5] = {{EmitArg::NIL, {}}, {EmitArg::HANDLE, {}}, {EmitArg::NUM, {}}, {EmitArg::INT, {}}, {EmitArg::NIL, {}}};
      uint64_t ah = e.guest2 && e.kind2 != K_NONE ? obj_get(e.guest2, (Kind)e.kind2) : 0;
      if (ah) {
        a[0].t = EmitArg::HANDLE;
        a[0].h = ah;
      }
      a[1].h = h;
      a[2].d = e.amount;
      a[3].i = e.bits;
      if (uint64_t sh = e.strike ? strike_handle_of(e.strike) : 0) a[4].t = EmitArg::HANDLE, a[4].h = sh;
      ev_run(EV_HIT, a, 5, 0);
      continue;
    }
    if (e.ev == EV_NET) {   // (sender, value): only the mod with that id tag, only the handlers of that name
      EmitArg a[3] = {{EmitArg::HANDLE, {}}, {EmitArg::INT, {}}, {EmitArg::INT, {}}};   // (a[2] the tags: WASM's filter,
      a[0].h = h;                                                                       //  Lua handlers get 2)
      a[1].i = (int64_t)e.amount;
      NetVal v = nv_int(a[1].i);
      size_t size = 2;
#ifdef HOD_FORK_HOST
      if (e.strike) {
        NetVal kept = {};
        kept.t = NV_BLOB, kept.i = e.guest2, v = NetVal{};
        size_t at = 0;
        if (NvRef r = nv_ref(kept)) size = r->size(), v = nv_unpack(r->data(), size, &at);
        a[1] = nv_arg(v);
      }
#endif
      a[2].i = (int64_t)e.bits;
      uint64_t tags = e.bits;
      for (int i = 0; i < g_nmods; i++) {   // (hod.debug.net: the mod's receive, logged on this machine only)
        Mod& md = g_mods[i]->mod;
        if (!md.debug || !md.dstats.net_on || md.off.load() || net_mod_tag(md) != ((tags >> 16) & 0xFFFF)) continue;
        HandleSlot hs;
        int from = handle_get(g_handles, h, K_PLAYER, &hs) ? hs.owner : -1;
        double local = 0;
        bool loc = game_field(e.guest, PF_LOCAL, &local) && local == 1;
        char nm[48];
        dnet_name_of(md, (uint32_t)tags, nm, sizeof nm);
        bool locked = modlock_acquire(md.lock, &md, WAIT_OTHER) == LOCK_OK;   // (logged either way: no line lost)
        char text[64];
        dnet_log(md, "recv: name=%s value=%s size=%u from=p%d (%s)", nm, nv_text(v, text, sizeof text), (unsigned)size, from + 1,
                 loc ? "local" : "remote");
        if (locked) modlock_release(md.lock);
      }
      ev_run(EV_NET, a, 3, 0, net_match, &tags, tags);
      continue;
    }
    EmitArg a[1] = {{EmitArg::HANDLE, {}}};
    a[0].h = h;
    ev_run(e.ev, a, 1, 0, kind_match, &kind, kind);
    if (e.ev == EV_REMOVE) {
      HandleSlot hs;   // (a player's object going: its owner's queued work goes too, v0.9)
      if (kind == K_PLAYER && handle_get(g_handles, h, K_PLAYER, &hs) && hs.owner >= 0 && hs.owner < kMaxPlayers)
        for (int i = 0; i < g_nmods; i++) defer_clear(g_mods[i]->mod, g_mods[i]->mod.defer, hs.owner);
      ev_vars_purge_all(h);
      if (obj_forget(e.guest) == h) handle_release(g_handles, h, now_ms());
    }
  }
}

// --- the cast art's lists (bh_draw_api.h) -----------------------------------------------------------------------------
// Whether any mod made a sprite while loading or names hod.body_sprite (the owner-draw hook is installed only then)
static bool ev_draws_wanted() {
  return g_nsprites.load(std::memory_order_relaxed) > 0 || g_wants_body_art.load(std::memory_order_relaxed);
}
#include "bh_panel.h"   // (the script debug panel, spec v0.71: its frame step and snapshot publish)
// The end of player index's update: each mod's list of this frame becomes the one drawn (an empty one when nothing was
// queued: nothing drawn), under the mod's lock (a busy lock keeps last frame's; the next draw restarts the buffer)
static void ev_draws_publish(int index) {
  if (index < 0 || index >= kDrawOwners) return;
  uint32_t frame = g_frame_no.load(std::memory_order_relaxed);
  panel_publish(index, frame);   // (the script debug panel's snapshot: two relaxed loads while it is closed)
  ovl::publish(frame);   // (hod.overlay's list of this frame becomes the drawn one: one relaxed load when empty)
  if (!ev_draws_wanted()) return;
  uint64_t now = 0;
  for (int i = 0; i < g_nmods; i++) {
    Mod& md = g_mods[i]->mod;
    DrawList& d = md.draws[index];
    bool note = md.debug && md.stop_note_until && dd_art(md) >= 0;   // (an unlocked peek; dd_stop_note checks again)
    if ((!d.buf[0] && !note) || md.off.load(std::memory_order_relaxed)) continue;
    if (modlock_acquire(md.lock, &md, WAIT_TRY) != LOCK_OK) continue;
    // (the buffer being filled is published as it is: the frame mark may have moved on since its handlers ran, on
    //  another worker; only one left from frames ago starts again, empty)
    DrawBuf* w = d.writing >= 0 ? d.buf[d.writing] : nullptr;
    if (w && frame - w->frame > 1) w->ncmd = w->nvert = 0, w->frame = frame;
    if (note && dd_stop_note(md, d, frame, now ? now : (now = now_ms())))   // (a time stop's line, debug mode: 5 s)
      w = d.buf[d.writing];
    if (w || (d.buf[0] && drawlist_back(d, frame))) drawlist_publish(d);
    modlock_release(md.lock);
  }
}
// Every list of mod m withdrawn (its lock held, or the mod off and its lists no longer written)
static void ev_draws_clear(Mod& m) {
  for (DrawList& d : m.draws) drawlist_clear(d);
}
// The proxy's owner draw of player index (any worker, no mod lock): each live mod's published draws for it, in load
// order and queue order; pass 0 the before_body ones, pass 1 the rest. fn draws one (asset: the engine sprite index).
// pace (null: none): at = the list's pictures before this one, counted on by fn within a quads command; low set by fn when
// the game has no memory for this list's next one. The list ends there and its mod gets fewer next frame (its hod.draw
// answers false past them, with a line in the log); the other mods' lists go on.
struct DrawPace {
  uint32_t at;
  bool low;
};
typedef void (*DrawSink)(void* ud, const DrawCmd& c, const QuadVert* verts);
static void ev_owner_draws(int index, int pass, DrawSink fn, void* ud, DrawPace* pace = nullptr) {
  if (index < 0 || index >= kDrawOwners || !ev_ready()) return;
  for (int i = 0; i < g_nmods; i++) {
    Mod& md = g_mods[i]->mod;
    DrawList& d = md.draws[index];
    if (md.off.load(std::memory_order_relaxed) || d.cur.load(std::memory_order_relaxed) < 0) continue;
    const DrawBuf* b = drawlist_read_begin(d);
    if (!b) continue;
    uint32_t at = 0;
    if (pace) pace->low = false;
    for (uint32_t k = 0; k < b->ncmd; k++) {
      const DrawCmd& c = b->cmd[k];
      if (pace) pace->at = at;
      at += drawcmd_pictures(c);
      if ((c.relative == 1) != (pass == 0)) continue;
      if (c.kind == 1 && (c.quad_first > b->nvert || c.quad_count > b->nvert - c.quad_first)) continue;
      fn(ud, c, c.kind == 1 ? &b->vert[c.quad_first] : nullptr);
      if (pace && pace->low) {
        drawlist_low(d, pace->at);
        mod_limit(md, LIM_DRAWS, kDrawsLow);
        break;
      }
    }
    drawlist_read_end(b);
  }
}

// After the game's own player update (any worker; guest: the player object, index its player number, hp its HP
// after the update or NaN): the first one of each marked frame runs the global frame, then every update runs its
// player's own frame and ticks. HP going from above 0 to 0 or below queues the player's death, back above 0 its
// revive (drained at the next frame point, like the object events); the first reading only sets the baseline.
static void ev_player_update(double dt, uint32_t guest = 0, int32_t index = -1, float hp = std::nanf(""),
                             const PlayerReads* rd = nullptr) {
  if (!ev_ready()) return;
  DWORD err = GetLastError();   // (the game's own last error stays as it was: this runs after every player update)
  if (!(dt >= 0)) dt = 0;
  if (dt > 0.25) dt = 0.25;
  ev_global_frame(dt);
  if (PlayerSlot* ps = ev_player(guest, index)) {
    if (index >= 0 && index < kDrawOwners)   // (G1: hod.sprite_ready of its body sprite value)
      g_body_live[index].store(rd && rd->has_anim, std::memory_order_relaxed);
    if (hp == hp) {
      float was = ps->hp;
      ps->hp = hp;
      if (was == was && was > 0 && hp <= 0) ev_obj_death(guest, K_PLAYER);
      else if (was == was && was <= 0 && hp > 0) ev_obj_revive(guest);
    }
    if (g_wants_history.load(std::memory_order_relaxed)) {   // (G6: before its after_update, so n = 0 is this update)
      double x = NAN, y = NAN, f = 1;
      game_field(guest, PF_X, &x), game_field(guest, PF_Y, &y), game_field(guest, PF_FACING, &f);
      hist_record(guest, x, y, rd && rd->has_anim ? rd->frame : -1, f < 0 ? -1 : 1);
    }
    ev_update_around(EV_AFTER_UPDATE, ps, index, dt);
    trace_tick(guest, index);   // (hod.trace: after its after_update handlers, bh_trace.h)
    ev_player_changes(ps, index, rd);
    ev_player_events(ps, index, dt);
    hurtbox_touch_scan(guest, index, g_frame_no.load(std::memory_order_relaxed));   // (hod.hurtbox touch boxes)
    if (index >= 0 && index < kMaxPlayers) {   // (its drain point: the end of its update, v0.7 E)
      OwnerScope scope(index, 1, true);
      ev_drain(index, WAIT_OWNER_UPDATE);
      stone_end_tick(index, guest);   // (hod.add_status(p, "stone", n): the stone's end, bh_game_api.h)
      ev_draws_publish(index);
    }
    rec_tick(guest);   // (hod.debug.record: the update's last step written, one update counted, bh_record.h)
  }
  SetLastError(err);
}

// One queued notification of mod m (its lock held by the caller)
static void ev_deliver(LoadedMod* m, const Deferred& d) {
  uint64_t mud = d.match_ud;
  uint8_t mb = (uint8_t)mud;   // (kind_match / menu_match read one byte; player_match the whole handle)
  void* ud = d.match == player_match || d.match == cast_match || d.match == net_match ? (void*)&mud : (void*)&mb;
  // (cast: {kind, index}; net: the tags)
  ev_note(d.ev);
  if (d.wasm < 0 && m->lua) {
    int64_t only = d.seq == kSeqAll ? -1 : d.seq == kSeqFiltered ? -2 : (int64_t)d.seq;
    lm_emit_run(m->lua, d.ev, d.args, d.ev == EV_NET && d.nargs > 2 ? 2 : d.nargs, d.match, nullptr, ud, only);   // (net:
    //  the third argument, the tags, is WASM's filter only)
  }
  if (d.wasm == -2) {   // (every WASM handler of the event: the mod was left out of the chain)
    for (int w = 0; w < m->nwasm && !m->mod.off.load(); w++) {
      WasmMod* wm = m->wasm[w];
      for (int h = 0; wm && h < wm->nhandlers && !m->mod.off.load(); h++)   // (a queued event never registers: `on`
        if (wm->handlers[h].event == d.ev)                                   //  is open in stage_start only)
          ev_wasm_run(m, wm, h, wm->handlers[h].seq, d.ev, d.args, d.nargs);
    }
  } else if (d.wasm >= 0 && d.wasm < m->nwasm) {
    ev_wasm_run(m, m->wasm[d.wasm], d.slot, d.seq, d.ev, d.args, d.nargs);
  }
}

// A drain point: owner's queued work in every mod, in queue order; actions with no mod lock held (off mods': dropped)
static void ev_drain(int owner, WaitClass wc) {
  if (ts()->held_mod || ts()->kept) return;   // (a drain reached from inside a handler: actions never run under a mod lock)
  uint32_t stage = g_stage_gen.load();
  for (int i = 0; i < g_nmods; i++) {
    LoadedMod* m = g_mods[i];
    DeferSet& s = m->mod.defer;
    if (m->mod.rules.needs_flush.load(std::memory_order_relaxed) && !m->mod.off.load() &&
        modlock_acquire(m->mod.lock, &m->mod, WAIT_TRY) == LOCK_OK) {   // (a table publish that had to wait, v0.9)
      rules_flush(m->mod.rules);
      modlock_release(m->mod.lock);
    }
    if (m->pure && m->pure->pending.load(std::memory_order_relaxed) &&
        modlock_acquire(m->mod.lock, &m->mod, WAIT_TRY) == LOCK_OK) {   // (a pure function failed: logged, mod off)
      pure_drain(m->mod, *m->pure);
      modlock_release(m->mod.lock);
    }
    if (!s.nqueued.load(std::memory_order_relaxed)) continue;
    if (m->mod.off.load()) {
      defer_clear(m->mod, s, owner);
      continue;
    }
    for (int k = 0, most = defer_count(s, owner) + 512; k < most; k++) {   // (what waits now; what the drain itself queues waits past this bound)
      Deferred d;
      if (!defer_peek(m->mod, s, owner, stage, &d)) break;
      if (d.cls == DC_ACTION) {   // (only the worker whose pop removed it runs it: a clear may have released it)
        if (defer_pop(s, owner, d.order)) d.fn(m->mod, owner, d.payload, !m->mod.off.load());
        continue;
      }
      if (m->mod.off.load()) break;
      if (modlock_acquire(m->mod.lock, &m->mod, wc) != LOCK_OK) break;   // (busy: the rest waits, in order)
      if (defer_pop(s, owner, d.order)) ev_deliver(m, d);   // (popped first: a nested drain can't deliver it again)
      modlock_release(m->mod.lock);
    }
  }
}

static void ev_global_frame(double dt) {
  uint32_t f = g_frame_no.load(std::memory_order_relaxed);
  if (!f || g_frame_done.load(std::memory_order_relaxed) == f) return;
  if (!TryAcquireSRWLockExclusive(&g_global_lk)) return;   // (the last frame's global work still runs elsewhere: a
                                                           //  later player update of this frame tries again)
  if (g_frame_done.exchange(f) == f) {   // (another worker took this frame meanwhile)
    ReleaseSRWLockExclusive(&g_global_lk);
    return;
  }
  panel_frame_step();   // (the script debug panel's keys: one relaxed load in a start with no Debug mod)
  ev_obj_drain();
  EmitArg fa[2] = {{EmitArg::NIL, {}}, {EmitArg::NUM, {}}};
  fa[1].d = dt;
  ev_run(EV_FRAME, fa, 2, dt);
  g_tick_acc += dt;
  strike_clock_add(dt);
  int ticks = 0;
  while (g_tick_acc >= kTickSeconds - 1e-9 && ticks < kMaxTicksPerFrame) {
    g_tick_acc -= kTickSeconds;
    ticks++;
    EmitArg ta[2] = {{EmitArg::NIL, {}}, {EmitArg::NUM, {}}};
    ta[1].d = kTickSeconds;
    ev_run(EV_TICK, ta, 2, kTickSeconds);
    for (int i = 0; i < g_nmods; i++) {
      LoadedMod* m = g_mods[i];
      if (!m->mod.timers.any.load(std::memory_order_relaxed) || m->mod.off.load() || !ev_lock(m, EV_TICK)) continue;
      timers_run(m->mod, m->lua);
      modlock_release(m->mod.lock);
    }
  }
  if (ticks == kMaxTicksPerFrame) g_tick_acc = 0;   // (a long frame: the rest of its ticks are dropped)
  ev_drain(kOwnerGlobal, WAIT_OTHER);   // (the global owner's drain point, v0.6 C)
  reload_frame();   // (bh_reload.h: "now" reload requests, no mod lock held)
  ev_undo_all();
  ReleaseSRWLockExclusive(&g_global_lk);
}

// The fail-closed undo (§2, v0.3 C, v0.7 E, v0.9, v0.10): what a mod that went off owns is taken back, once, at a
// drain point with no other mod lock held, under its own lock (an entry still running elsewhere finishes first: a busy
// lock retries at the next point). Its lock-free tables already answered as withdrawn from the moment the off flag
// was set (readers check it); here they are emptied but its added rows (kept at their default), its queues are
// dropped (actions released), its timers killed and every handle it owns released. Its Lua state and WASM instances
// stay allocated (nothing runs in them) until the start ends. Its live sound cues (hod.sound handles) are stopped at the
// next player update (bh_sound.h sound_stops_queue). Not undone yet (no API makes them): actors, shots, strikes,
// overrides, input masks.
static void ev_undo(LoadedMod* m) {
  Mod& md = m->mod;
  if (!md.off.load() || md.undone || ts()->held_mod || ts()->kept) return;
  if (modlock_acquire(md.lock, &md, WAIT_TRY) != LOCK_OK) return;
  if (md.undone) {   // (another drain point undid it meanwhile: stage_end runs outside g_global_lk)
    modlock_release(md.lock);
    return;
  }
  md.undone = true;
  ev_draws_clear(md);
  if (md.nchars) char_fallen_note(md);   // (CH-2: its host characters play on as the bare host, bh_character.h)
  int nr = rules_undo(md.rules);
  int nq = defer_clear(md, md.defer);
  int nt = 0;
  for (int i = 0; i < md.timers.cap; i++)
    if (md.timers.t[i].kind != TK_FREE && !md.timers.t[i].dead) timer_kill(md.timers, i), nt++;
  int ns = sound_stops_queue(md);   // (its live cues: stopped at the next player update, bh_sound.h)
  if (ns) mod_log(md, "undone: %d playing sounds to be stopped", ns);
  int nh = handle_release_mod(g_handles, md.index, now_ms(), [](const HandleSlot&, uint64_t) {});
  modlock_release(md.lock);
  mod_log(md, "undone: %d rules and claims withdrawn (added rows kept), %d queued entries dropped, %d timers "
              "killed, %d handles released", nr, nq, nt, nh);
}
static void ev_undo_all() {
  for (int i = 0; i < g_nmods; i++)
    if (g_mods[i]->mod.off.load(std::memory_order_relaxed) && !g_mods[i]->mod.undone) ev_undo(g_mods[i]);
}

}  // namespace bh

#include "bh_reload.h"   // (reload without restarting the game: its stage-start and frame steps above)
#ifdef HOD_FORK_HOST
#include "../../../bh_levelscript.h"   // (OpenHoD level scripts: their stage-start and stage-end steps above)
#endif
