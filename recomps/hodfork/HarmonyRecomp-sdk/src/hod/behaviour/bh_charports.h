// OpenHoD only: the behaviour engine's host-character answers as source ports, not vtable words (HoD Tools row
// T-recomp-fork-charhost-vtable-ports; docs/research/OPENHOD_CHAR_MODULES.md §6 "Existing debt"). Not part of the
// vendored proxy copy (sync_behaviour.py never writes it).
//
// On the proxy the engine points words of a module image at its thunks: the ctrl vtable's setState (86), martial query,
// voice cue and id (144) words, and its script slots' state objects get a vtable copy whose enter / update / exit (and
// accept) words are thunks (a borrowed move's object a copy of its donor's vtable). On OpenHoD no such word is
// written. Instead the function a word holds gets a source answer (guestfn::Set, as
// src/hod/chars/modules_game.cpp does for 143/144/152/274/276): every call of that guest function comes to one host
// answer (bh_host.cpp openhod_charport_answer), which reads the called address (ctx.ctr: the game's bctrl sets it) and
// runs the engine's thunk for the calls the engine owns (`ours`: a host seat's ctrl, or a state object the engine
// claimed), else the function's own code. So:
//   - route(fn, alt, ours) stands for "the word holding fn points at the thunk alt"; unroute(fn) for "the word holds
//     its stock function again" (the answer stays in the table, SetFunction is never reverted: it runs the original);
//   - the engine's own guest calls of fn (hub::call: bh_host.cpp bh_get) take the original through unwrap(), as a call
//     of the stock address did on the proxy, so a thunk's "run the stock function" never comes back to itself;
//   - an answer already in the table (e.g. modules_game's voice cue answer) becomes the original under ours, and
//     modules_game unwraps ours (unwrap) when it installs over it.
// The slot and borrow objects the engine makes or takes keep the module's own vtable (state 37's / the donor state's,
// as the game's own init sets it); which objects are the engine's is the claim list below, since nothing in the object
// says so any more.
//
// Plain C++ on guest addresses and opaque host function pointers (no engine or SDK headers), so
// src/hod/tests/test_charports.cpp runs it natively. bh_host.cpp sets the resolvers at boot.
#pragma once
#include <atomic>
#include <cstdint>
#include <mutex>
#include <shared_mutex>

namespace bhports {

// Whether a call of guest function fn whose r3 is r3 is the engine's (its thunk runs), else fn's own code.
using Ours = bool (*)(uint8_t* base, uint32_t r3, uint32_t fn);

// ---- the resolvers (bh_host.cpp: the title runtime's function table; a test: its fakes) ----
inline void* (*g_find)(uint32_t fn) = nullptr;        // the function the table holds for fn (nullptr: none)
inline bool (*g_set)(uint32_t fn, void* f) = nullptr;  // put f there (SetFunction)
inline void (*g_on_forget)(uint32_t lo, uint32_t hi) = nullptr;   // forget() tells charhost (its word records)
inline void* g_answer = nullptr;                       // the one host answer every routed address gets

// ---- routes ----
// (per image: 4 ctrl words + 4 slot words, and 6 cast functions with cast groups; donors: 2 per borrowed state. While a
// module is loaded its routes stay: the table keeps our answer at fn and the answer needs fn's route for its original.
// The unload of a player module frees them (forget), so a module that runs elsewhere at each load never makes the table
// longer. Only donors' functions, whose unload nobody tells us, stay for the session (B-fork-charports-route-table-full).
// The table grows by blocks that are never moved or freed, so the answer reads it with no lock; find_route scans only
// the slots ever used.)
struct Route {
  std::atomic<uint32_t> fn{0};
  std::atomic<void*> orig{nullptr};  // what the table held before our answer (the module's code, or another answer)
  std::atomic<void*> alt{nullptr};   // the thunk the engine's calls go to (nullptr: off, every call runs orig)
  std::atomic<Ours> ours{nullptr};
};
struct RouteBlock {
  static const int kSlots = 256;
  Route r[kSlots];
  std::atomic<RouteBlock*> next{nullptr};
};
inline RouteBlock g_routes;            // (the first block)
inline std::atomic<int> g_nroutes{0};  // (slots ever used; a route off keeps its slot and its original, forget() frees it)
inline std::mutex g_routes_mu;         // (writers only; the answer reads lock-free)

// The first of the used slots that `is` says yes to (nullptr: none)
template <class Is>
Route* route_where(Is is) {
  RouteBlock* b = &g_routes;
  for (int i = 0, n = g_nroutes.load(std::memory_order_acquire); b && i < n; i++) {
    Route& r = b->r[i % RouteBlock::kSlots];
    if (is(r)) return &r;
    if ((i + 1) % RouteBlock::kSlots == 0) b = b->next.load(std::memory_order_acquire);
  }
  return nullptr;
}
inline Route* find_route(uint32_t fn) {
  return fn ? route_where([fn](const Route& r) { return r.fn.load(std::memory_order_acquire) == fn; }) : nullptr;
}
// The slot after the used ones, its block made when it is the first of one (under g_routes_mu; g_nroutes then says it
// is used)
inline Route* next_slot() {
  int at = g_nroutes.load(std::memory_order_relaxed);
  RouteBlock* b = &g_routes;
  for (; at >= RouteBlock::kSlots; at -= RouteBlock::kSlots) {
    RouteBlock* n = b->next.load(std::memory_order_relaxed);
    if (!n) b->next.store(n = new RouteBlock, std::memory_order_release);
    b = n;
  }
  return &b->r[at];
}

// What runs under our answer at fn when the table holds `found` there: found itself unless it is our answer, then
// the original we saw at fn (nullptr: not known).
inline void* unwrap(uint32_t fn, void* found) {
  if (!found || found != g_answer) return found;
  Route* r = find_route(fn);
  return r ? r->orig.load() : nullptr;
}

enum class Result { kOk, kNoTable, kNoFunction, kOtherAlt };
inline const char* result_text(Result r) {
  switch (r) {
    case Result::kOk: return "ok";
    case Result::kNoTable: return "no function table";
    case Result::kNoFunction: return "no recompiled function there";
    case Result::kOtherAlt: return "another answer of the engine has it";
  }
  return "?";
}

// Calls of guest function fn go to alt when ours says so, else to fn's own code. Idempotent; re-installs our answer
// when the table lost it (a module image registered again puts its own function back), taking what is there now as
// the original.
inline Result route(uint32_t fn, void* alt, Ours ours) {
  if (!g_find || !g_set || !g_answer || !alt || !ours || !fn) return Result::kNoTable;
  std::lock_guard<std::mutex> lk(g_routes_mu);
  void* found = g_find(fn);
  if (!found) return Result::kNoFunction;
  Route* r = find_route(fn);
  void* had = r ? r->alt.load() : nullptr;
  if (had && had != alt) return Result::kOtherAlt;
  if (found == g_answer) {   // (ours already: only the switch changes)
    if (!r || !r->orig.load()) return Result::kNoFunction;
    r->ours.store(ours);
    r->alt.store(alt);
    return Result::kOk;
  }
  if (!r) {
    r = route_where([](const Route& x) { return !x.fn.load(std::memory_order_relaxed); });   // (one forget() freed)
    const bool fresh = !r;
    if (fresh) r = next_slot();
    r->alt.store(nullptr);
    r->orig.store(found);
    r->fn.store(fn, std::memory_order_release);   // (last: a reader that finds fn finds its original)
    if (fresh) g_nroutes.fetch_add(1, std::memory_order_release);
  } else {
    r->orig.store(found);
  }
  r->ours.store(ours);
  r->alt.store(alt);
  if (!g_set(fn, g_answer)) {
    r->alt.store(nullptr);
    return Result::kNoTable;
  }
  return Result::kOk;
}

// The word holds its stock function again: every call of fn runs its own code.
inline void unroute(uint32_t fn) {
  std::lock_guard<std::mutex> lk(g_routes_mu);
  if (Route* r = find_route(fn)) r->alt.store(nullptr);
}

// The module at [lo, hi) is about to be unloaded: the table gets each routed function's own code back and the route's
// slot is free. Another module may lie at these addresses next, and this one elsewhere. Returns how many.
inline int forget(uint32_t lo, uint32_t hi) {
  if (g_on_forget) g_on_forget(lo, hi);   // (before our lock: charhost holds its own around route())
  std::lock_guard<std::mutex> lk(g_routes_mu);
  int k = 0;
  route_where([&](Route& r) {   // (every used slot: never yes)
    const uint32_t fn = r.fn.load(std::memory_order_relaxed);
    if (!fn || fn < lo || fn >= hi) return false;
    if (void* orig = r.orig.load(); orig && g_find && g_set && g_find(fn) == g_answer) g_set(fn, orig);
    r.alt.store(nullptr);
    r.fn.store(0);   // (after the table: a call of fn still finds its route while our answer is there)
    k++;
    return false;
  });
  return k;
}

// fn's calls go to alt now (the route is on and our answer is still in the table).
inline bool routed(uint32_t fn, void* alt) {
  Route* r = alt ? find_route(fn) : nullptr;
  return r && r->alt.load() == alt && g_find && g_find(fn) == g_answer;
}

// The answer's pick for a call of fn with r3: the thunk for the engine's calls, else the original (nullptr: fn is not
// one of ours: the caller logs it).
inline void* pick(uint8_t* base, uint32_t fn, uint32_t r3) {
  Route* r = find_route(fn);
  if (!r) return nullptr;
  void* alt = r->alt.load();
  Ours o = r->ours.load();
  if (alt && o && o(base, r3, fn)) return alt;
  return r->orig.load();
}

// ---- claims: the state objects the engine made or took for a host seat's script slots and borrowed moves ----
// (On the proxy the object's vtable pointer said so: the seat's copy. Here it keeps the module's own vtable.)
struct Claim {
  uint32_t obj;    // the state object (0: free entry)
  uint32_t ctrl;   // the host player's ctrl it was made or taken for (the object's +4)
  int seat;        // the host seat (12-15, or a mod character's run id)
  int state;       // the ctrl state whose slot holds it (ctrl+kStatesAt + 4 * state)
  int borrow;      // -1: a script slot; else the seat's borrowed move index
  uint32_t dvt;    // a borrowed move: the donor state's own vtable (0: a script slot)
};
static const int kMaxClaims = 512;   // (16 players x 16 slots, twice)
struct Claims {
  Claim c[kMaxClaims] = {};
  std::atomic<int> n{0};   // (entries in use, a read with no lock while there are none)
  std::shared_mutex mu;
};
inline Claims g_claims;

// Adds (or renews) the claim on c.obj. False: the list is full.
inline bool claim_add(const Claim& c) {
  std::unique_lock<std::shared_mutex> lk(g_claims.mu);
  Claim* free_one = nullptr;
  for (auto& e : g_claims.c) {
    if (e.obj == c.obj) {
      e = c;
      return true;
    }
    if (!e.obj && !free_one) free_one = &e;
  }
  if (!free_one) return false;
  *free_one = c;
  g_claims.n.fetch_add(1);
  return true;
}
// The claim on obj, copied into *out. False: none.
inline bool claim_find(uint32_t obj, Claim* out) {
  if (!obj || !g_claims.n.load(std::memory_order_acquire)) return false;
  std::shared_lock<std::shared_mutex> lk(g_claims.mu);
  for (const auto& e : g_claims.c)
    if (e.obj == obj) return *out = e, true;
  return false;
}
// Drops every claim made for ctrl (a new player object's set-up: its old objects are gone). Returns how many.
inline int claim_drop_ctrl(uint32_t ctrl) {
  if (!ctrl || !g_claims.n.load(std::memory_order_acquire)) return 0;
  std::unique_lock<std::shared_mutex> lk(g_claims.mu);
  int k = 0;
  for (auto& e : g_claims.c)
    if (e.obj && e.ctrl == ctrl) e = Claim{}, k++;
  g_claims.n.fetch_sub(k);
  return k;
}
// Drops the claim on obj (it failed its check: a reused address). Returns whether there was one.
inline bool claim_drop(uint32_t obj) {
  if (!obj || !g_claims.n.load(std::memory_order_acquire)) return false;
  std::unique_lock<std::shared_mutex> lk(g_claims.mu);
  for (auto& e : g_claims.c)
    if (e.obj == obj) {
      e = Claim{};
      g_claims.n.fetch_sub(1);
      return true;
    }
  return false;
}
// A claim still stands when the object still sits in its ctrl's slot for its state, holds that ctrl, and the ctrl's
// character is still the claim's seat (rd: a guest word, ok false when unreadable; character: the ctrl's id, -1 none).
inline bool claim_live(const Claim& c, uint8_t* base, uint32_t states_at, uint32_t (*rd)(uint8_t*, uint32_t, bool*),
                       int (*character)(uint8_t*, uint32_t)) {
  bool ok1 = false, ok2 = false;
  uint32_t holder = rd(base, c.obj + 4, &ok1);
  uint32_t in_slot = rd(base, c.ctrl + states_at + 4u * (uint32_t)c.state, &ok2);
  return ok1 && ok2 && holder == c.ctrl && in_slot == c.obj && character(base, c.ctrl) == c.seat;
}
// Drops every claim that no longer stands (claim_live): the set-ups sweep, so gone players' objects never fill the
// list. Returns how many were dropped.
inline int claim_sweep(uint8_t* base, uint32_t states_at, uint32_t (*rd)(uint8_t*, uint32_t, bool*),
                       int (*character)(uint8_t*, uint32_t)) {
  if (!g_claims.n.load(std::memory_order_acquire)) return 0;
  std::unique_lock<std::shared_mutex> lk(g_claims.mu);
  int k = 0;
  for (auto& e : g_claims.c)
    if (e.obj && !claim_live(e, base, states_at, rd, character)) e = Claim{}, k++;
  g_claims.n.fetch_sub(k);
  return k;
}

// ---- the ctrl vtable words: one function per word ----
// A ctrl vtable word may only be routed when no other word of the same vtable holds its function (the answer knows the
// called address, not which word led there). shareable: the id stub, which entries 143/144 may share (both ask the
// character id, which the id thunk answers the same at every site but 144's base_id sites).
inline int vtable_uses(const uint32_t* words, int n, uint32_t fn) {
  int k = 0;
  for (int i = 0; i < n; i++) k += words[i] == fn;
  return k;
}

}  // namespace bhports
