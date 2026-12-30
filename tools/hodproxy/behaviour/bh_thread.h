// bh_thread.h: per-worker state for the behaviour engine (spec v0.5: there is no single game thread; every hook runs
// on 4+ workers of one pool). Kept in a dynamic TLS slot (TlsAlloc), never thread_local: a static TLS directory in the
// proxy crashed the game at boot (memory: proxy-no-thread-local). One small block per worker, allocated on first use
// and never freed (the pool's threads live as long as the game).
#pragma once
#include <windows.h>
#include <new>
#include <cstdint>

namespace bh {

struct Mod;
struct ModLock;

struct ThreadState {
  Mod* held_mod;          // the one mod lock this worker holds (v0.6 A: at most one at a time)
  int collision_lock;     // the hub's collision lock depth (hubcore)
  int engine_held;        // engine leaf locks / reader counts held right now (v0.16 rule 1; debug asserts)
  int owner_scope;        // player index of the update running on this worker (v0.9/v0.10), -1 = none
  int scope_source;       // 0 none, 1 player update, 2 menu frame point, 3 heart pickup (source="hearts")
  bool in_owner_update;   // the owner's own update (v0.8: the long wait applies only here)
  double update_wait_ms;  // mod-lock waits in this update so far (v0.12: 50 ms total per update)
  bool broken;            // no block could be allocated: every blocking event answers as declared
  void* game_ctx;         // the game scope of the hook running here (bh_game.h): its register context, or null
  uint8_t* game_base;     // and its guest base
  void* sound_ctx;        // the same of a hook whose handlers may only play sounds (bh_game.h SoundScope), or null
  uint32_t thinking;      // the declared enemy (its stand-in) whose think / dying handlers run here, or 0 (CotM plan
                          //  part C: hod.enemy_shot writes that enemy's request list only from its own update)
  uint32_t shot_thinking; // the declared shot (its exe wrapper) whose shot_think handlers run here, or 0 (part D2:
                          //  hod.spawn_shot only from there)
  bool spawning;          // a hod.spawn_shot game call is running on this worker (its shots' updates run no handlers)
  // (a collision query and the mod locks kept for it: bh_hitlocks.h)
  ModLock* kept;          // the locks kept for the query running here, a list; null: none
  int query;              // collision queries running on this worker (inside one a mod lock is only tried)
  bool looking;           // the running query only looks (its mask bit 0x40000000 is ours, not the game's)
  bool look_passed;       // that look passed over an attack that can't hit again yet (features.h behaviour_look_pass)
  uint32_t answer_frame;  // the frame answer_wait_ms counts
  double answer_wait_ms;  // waits for handlers with an answer in that frame so far
  uint32_t weapon[3];     // the weapon whose frame runs here (features.h BehaviourWeaponScope); all 0: none
};

static DWORD g_tls = TLS_OUT_OF_INDEXES;
// (designated: a field added or removed above can't shift the others)
static ThreadState g_broken_ts = {.held_mod = nullptr, .owner_scope = -1, .broken = true};

// Once, at boot, before any worker can reach the engine (the proxy's own start is single-threaded)
static bool thread_init() {
  if (g_tls == TLS_OUT_OF_INDEXES) g_tls = TlsAlloc();
  return g_tls != TLS_OUT_OF_INDEXES;
}

static ThreadState* ts() {
  if (g_tls == TLS_OUT_OF_INDEXES) return &g_broken_ts;
  DWORD err = GetLastError();   // (TlsGetValue clears it; game code may be between a failing call and its check)
  ThreadState* t = (ThreadState*)TlsGetValue(g_tls);
  if (!t) {
    void* p = HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, sizeof(ThreadState));
    if (!p) {
      SetLastError(err);
      return &g_broken_ts;
    }
    t = new (p) ThreadState{.held_mod = nullptr, .owner_scope = -1};
    TlsSetValue(g_tls, t);
  }
  SetLastError(err);
  return t;
}

// The owner scope around a player's update (v0.10: also the menu frame point and a fixed list of base functions)
struct OwnerScope {
  ThreadState* t;
  int prev_owner, prev_source;
  bool prev_update;
  double prev_wait;
  OwnerScope(int player, int source, bool owner_update) : t(ts()) {
    prev_owner = t->owner_scope;
    prev_source = t->scope_source;
    prev_update = t->in_owner_update;
    prev_wait = t->update_wait_ms;
    t->owner_scope = player;
    t->scope_source = source;
    t->in_owner_update = owner_update;
    if (owner_update) t->update_wait_ms = 0;
  }
  ~OwnerScope() {
    t->owner_scope = prev_owner;
    t->scope_source = prev_source;
    t->in_owner_update = prev_update;
    t->update_wait_ms = prev_wait;
  }
};

}  // namespace bh
