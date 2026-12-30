// bh_budget.h: per-frame budgets (spec §2, v0.3 B; item 8). On top of each entry's own budget (Lua 200,000
// instructions, WASM 2,000,000 ops):
//   - per (mod, owner) per frame: Lua ≤1,000,000 instructions (§2), WASM ≤4,000,000 ops (v0.3 B: 4,000,000 gas);
//     owners as bh_deferred.h's (the player whose update runs the entry, else the global owner). Spending past it
//     fails the mod closed (a budget stop, §2);
//   - engine-wide per frame, across every mod and owner: ≤2,000,000 Lua-instruction equivalents (a WASM op counts a
//     tenth: the per-entry budgets give the two runtimes the same CPU time). Past it, further handler entries this
//     frame answer as declared (blocking events) or are skipped (notifications), counted and logged at stage_end; no
//     mod is turned off for it (it isn't one mod's fault). A first figure, to measure in game;
//   - load budgets (the load, hod_init, stage_start) are exempt from both: a stage must start.
// A frame is the stage task's frame mark or a menu frame point (g_budget_frame). The (mod, owner) counters are touched
// only under the mod's lock; the engine-wide one is atomic.
// Reporting (for the Mod Loader's budget meter; one stable line format, the mod's id first as every mod line):
//   "<mod>: budget peak: owner=<global|player N> pct=<P> lua=<n>/1000000 wasm=<n>/4000000 top=<label>"
//     at stage_end, one line per owner that spent anything this stage: its costliest frame (P = the larger of the two
//     shares, rounded down) and the label of that frame's costliest single entry (an event name, or "timer");
//   "<mod>: budget warning: owner=<...> pct=<P> top=<label>" the first time this stage a frame passes 75%;
//   "<mod>: budget over: owner=<...> pct=<P> top=<label>" when a frame passes 100% (the mod is then turned off).
#pragma once
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include "bh_thread.h"

namespace bh {

static const int64_t kOwnerFrameLua = 1000000, kOwnerFrameWasmOps = 4000000;
static const int64_t kEngineFrameCost = 2000000;   // Lua instructions; a WASM op is 1/10
static const int kBudgetOwners = 17;               // players 0-15, global 16 (bh_deferred.h's owners)

static std::atomic<uint32_t> g_budget_frame{1};
// The engine-wide spending of one frame: (frame << 32) | used (saturating), one word, so a frame's rollover and the
// first charge of the new frame can't be seen apart (two words let one entry read the old frame's total after another
// thread had moved the frame on but not yet cleared it: a spurious refusal)
static std::atomic<uint64_t> g_engine_state{0};
static inline uint64_t budget_engine_used(uint32_t frame) {
  uint64_t v = g_engine_state.load(std::memory_order_relaxed);
  return (uint32_t)(v >> 32) == frame ? (v & 0xFFFFFFFFu) : 0;
}
static inline void budget_engine_set(uint32_t frame, uint64_t used) {   // (tests)
  g_engine_state.store((uint64_t)frame << 32 | (used > 0xFFFFFFFFu ? 0xFFFFFFFFu : used));
}
static inline void budget_engine_add(uint32_t frame, int64_t cost) {
  if (cost <= 0) return;
  uint64_t v = g_engine_state.load(std::memory_order_relaxed), n;
  do {
    if ((int32_t)((uint32_t)(v >> 32) - frame) > 0) return;   // (a late charge of a frame already over: dropped)
    uint64_t used = (uint32_t)(v >> 32) == frame ? (v & 0xFFFFFFFFu) : 0;
    used = used + (uint64_t)cost > 0xFFFFFFFFu ? 0xFFFFFFFFu : used + (uint64_t)cost;
    n = (uint64_t)frame << 32 | used;
  } while (!g_engine_state.compare_exchange_weak(v, n, std::memory_order_relaxed));
}
static std::atomic<uint32_t> g_engine_refused{0};
// The frame in which a mod last passed kBudgetWarnPct of its own global budget (budget_charge, budget_drain_stop)
static std::atomic<uint32_t> g_mod_near_frame{0};

static const int kBudgetWarnPct = 75;

struct FrameUse {
  uint32_t frame;
  int64_t lua, wasm_ops;
  int64_t top;           // this frame's costliest entry (Lua instructions or WASM ops)
  char top_what[16];     // its label (copied: the caller's string may not outlive the stage)
};
struct OwnerPeak {       // this stage's costliest frame of one owner
  int pct;
  int64_t lua, wasm_ops;
  char what[16];
};
struct ModBudget {
  FrameUse use[kBudgetOwners];
  OwnerPeak peak[kBudgetOwners];
  bool warned;           // the warning line was logged this stage
  int last_owner;        // the owner budget_charge charged last (for the caller's log line)
  // v0.23 G, the character owner class: players (bit = owner) that are one of the mod's host characters' local
  // players get twice the per-owner frame budget (2,000,000 Lua instructions / 8,000,000 WASM ops); remote copies
  // and other players the normal one. Set at character_spawn (bh_character.h), read under the mod's lock.
  std::atomic<uint32_t> char_owners;
};
enum BudgetVerdict { BV_OK = 0, BV_WARN, BV_OVER };

static void budget_init(ModBudget& b) {
  for (int i = 0; i < kBudgetOwners; i++) b.use[i] = {}, b.peak[i] = {};
  b.warned = false;
  b.last_owner = kBudgetOwners - 1;
  b.char_owners.store(0, std::memory_order_relaxed);
}
static const int kCharOwnerScale = 2;   // (v0.23 G: the character owner class's budget, in owner budgets)
static int budget_scale(const ModBudget& b, int o) {
  return o >= 0 && o < 32 && (b.char_owners.load(std::memory_order_relaxed) >> o & 1) ? kCharOwnerScale : 1;
}
static int budget_pct(int64_t lua, int64_t wasm_ops, int scale = 1) {
  int64_t a = lua * 100 / (kOwnerFrameLua * scale), w = wasm_ops * 100 / (kOwnerFrameWasmOps * scale);
  int64_t p = a > w ? a : w;
  return p > 100000 ? 100000 : (int)p;
}

// A new frame (the frame mark, a menu frame point)
static void budget_new_frame() { g_budget_frame.fetch_add(1, std::memory_order_relaxed); }

static int budget_owner() {
  int o = ts()->owner_scope;
  return o >= 0 && o < kBudgetOwners - 1 ? o : kBudgetOwners - 1;
}

// Before a handler entry: false when this frame's engine-wide cost is spent (the entry then answers as declared)
static bool budget_engine_ok() {
  uint32_t f = g_budget_frame.load(std::memory_order_relaxed);
  if (budget_engine_used(f) < (uint64_t)kEngineFrameCost) return true;   // (another frame's total counts as 0)
  g_engine_refused.fetch_add(1, std::memory_order_relaxed);
  return false;
}

// Whether a queue drained in parts stops for this frame (no refusal counted): the engine-wide cost is spent, or one
// mod's global budget nearly is. A mod's own budget (1,000,000) ends before the engine-wide one (2,000,000), so without
// the second test a burst of events turned a mod off instead of being spread (B-bh-event-burst-mod-off)
static bool budget_drain_stop() {
  uint32_t f = g_budget_frame.load(std::memory_order_relaxed);
  return budget_engine_used(f) >= (uint64_t)kEngineFrameCost || g_mod_near_frame.load(std::memory_order_relaxed) == f;
}

// After a handler entry (under the mod's lock): charges what it spent (what: the entry's label). BV_OVER when its
// (mod, owner) went past this frame's budget (the caller logs it and fails the mod closed); BV_WARN the first time
// this stage a frame passes 75% (the caller logs it).
static BudgetVerdict budget_charge(ModBudget& b, bool wasm, int64_t spent, const char* what = nullptr) {
  if (spent <= 0) return BV_OK;
  uint32_t f = g_budget_frame.load(std::memory_order_relaxed);
  int o = budget_owner();
  b.last_owner = o;
  FrameUse& u = b.use[o];
  if (u.frame != f) u = {}, u.frame = f;
  budget_engine_add(f, wasm ? spent / 10 : spent);
  (wasm ? u.wasm_ops : u.lua) += spent;
  if (spent > u.top) {
    u.top = spent;
    snprintf(u.top_what, sizeof u.top_what, "%s", what ? what : "-");
  }
  int scale = budget_scale(b, o);
  int pct = budget_pct(u.lua, u.wasm_ops, scale);
  OwnerPeak& pk = b.peak[o];
  if (pct >= pk.pct) {
    pk.pct = pct, pk.lua = u.lua, pk.wasm_ops = u.wasm_ops;
    memcpy(pk.what, u.top_what, sizeof pk.what);
  }
  if (u.lua > kOwnerFrameLua * scale || u.wasm_ops > kOwnerFrameWasmOps * scale) return BV_OVER;
  if (o == kBudgetOwners - 1 && pct >= kBudgetWarnPct) g_mod_near_frame.store(f, std::memory_order_relaxed);
  if (pct > kBudgetWarnPct && !b.warned) {
    b.warned = true;
    return BV_WARN;
  }
  return BV_OK;
}

// "global" or "player N"
static void budget_owner_name(int o, char* out, size_t n) {
  if (o >= kBudgetOwners - 1) snprintf(out, n, "global");
  else snprintf(out, n, "player %d", o);
}

}  // namespace bh
