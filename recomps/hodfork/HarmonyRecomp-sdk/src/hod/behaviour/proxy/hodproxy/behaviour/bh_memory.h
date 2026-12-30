// bh_memory.h: a mod's memory and the allocator's decisions (spec v0.13-v0.17), apart from Lua so it can be tested:
//   - 16 MB per mod in total, Lua heap + WASM pages (v0.15); growing requests past it, past a spent budget or past the
//     time guard are refused, and the refusal is an uncatchable stop (hook count 1, pending flag), never a catchable
//     memory error (v0.13);
//   - shrinks and frees always succeed (v0.14);
//   - inside an engine API function (in_engine > 0) nothing is refused: a request that would trip the cap or the budget
//     is served from a 256 KB per-mod reserve and sets the stop for after the function returns; if the reserve is also
//     spent, the request fails and the engine function drops its result (v0.15 rule 2); a time trigger in the
//     allocator only sets the stop and takes nothing from the reserve (v0.16); the hard ceiling is cap + what is left
//     of the reserve;
//   - the allocator charges bytes to the instruction budget (v0.10; kBytesPerInstr is a first figure, to measure).
// Lua's emergency collection is patched out of the VM (tryagain), so a refusal here never runs the collector.
#pragma once
#include <atomic>
#include <cstddef>
#include <cstdint>

namespace bh {

static const size_t kModMemCap = 16u << 20, kModReserve = 256u << 10;
static const size_t kBytesPerInstr = 16;   // allocator charge: 1 instruction per 16 bytes grown (to measure)

struct ModMem {
  std::atomic<size_t> total;   // Lua heap + WASM linear memory, bytes
  size_t cap;                  // kModMemCap
  size_t reserve_left;         // kModReserve, spent only inside engine functions
  size_t lua_heap;             // the Lua state's own share (the 75% collection measures this, v0.17)
};

static void mem_init(ModMem& m) {
  m.total.store(0);
  m.cap = kModMemCap;
  m.reserve_left = kModReserve;
  m.lua_heap = 0;
}

enum StopWhy { STOP_NONE = 0, STOP_ERROR, STOP_BUDGET, STOP_MEMORY, STOP_TIME, STOP_OFF };

enum AllocVerdict {
  ALLOC_OK = 0,           // grant it
  ALLOC_OK_STOP,          // grant it (from the reserve, inside an engine function) and stop after that function
  ALLOC_OK_TIME,          // grant it and stop for time (allocator time trigger: no reserve used)
  ALLOC_REFUSE_STOP,      // refuse it and stop now (outside engine functions: only Lua's own library code is here)
  ALLOC_REFUSE_DROP,      // refuse it inside an engine function (the reserve is spent): the function drops its result
};

struct AllocCtx {
  int in_engine;          // depth (v0.16)
  bool budget_spent;      // the handler's instruction budget is spent
  bool time_up;           // the time guard says stop (checked by the caller before asking)
  bool active;            // a handler is running (at load and drains the same rules apply with their own budgets)
};

// The decision for a request that changes a block from osize to nsize bytes (Lua's lua_Alloc convention)
static AllocVerdict mem_decide(ModMem& m, const AllocCtx& c, size_t osize, size_t nsize, StopWhy* why) {
  *why = STOP_NONE;
  if (nsize <= osize) return ALLOC_OK;   // shrink or free
  size_t grow = nsize - osize;
  size_t total = m.total.load();
  bool over_cap = total + grow > m.cap;
  bool over_budget = c.active && c.budget_spent;
  if (c.in_engine > 0) {
    if (over_cap || over_budget) {
      if (grow > m.reserve_left || total + grow > m.cap + m.reserve_left) return ALLOC_REFUSE_DROP;
      m.reserve_left -= grow;
      *why = over_cap ? STOP_MEMORY : STOP_BUDGET;
      return ALLOC_OK_STOP;
    }
    if (c.active && c.time_up) {
      *why = STOP_TIME;
      return ALLOC_OK_TIME;
    }
    return ALLOC_OK;
  }
  if (over_cap) {
    *why = STOP_MEMORY;
    return ALLOC_REFUSE_STOP;
  }
  if (over_budget) {
    *why = STOP_BUDGET;
    return ALLOC_REFUSE_STOP;
  }
  if (c.active && c.time_up) {
    *why = STOP_TIME;
    return ALLOC_OK_TIME;   // (a time trigger takes the time-stop path, not the memory one: the request is served)
  }
  return ALLOC_OK;
}

// Book a granted change
static void mem_book(ModMem& m, size_t osize, size_t nsize, bool lua) {
  if (nsize >= osize) {
    m.total.fetch_add(nsize - osize);
    if (lua) m.lua_heap += nsize - osize;
  } else {
    m.total.fetch_sub(osize - nsize);
    if (lua) m.lua_heap -= osize - nsize;
  }
}

// Whether the engine may take grow bytes more for one of the mod's lists (timers, rules, hod.shared): it says no a little
// before the cap, so that the script that is told "no" still has room to act on it (at the cap itself its next string turns
// the mod off)
static const size_t kModListMargin = 256u << 10;
static bool mem_list_room(const ModMem& m, size_t grow) { return m.total.load() + grow + kModListMargin <= m.cap; }
// What a list with room for cap elements counts: nothing up to the free ones (the count the older proxy has at most), so a
// mod whose memory is full, a WebAssembly module of 256 pages say, still has the timers and rules it always had. In a
// WebAssembly import a list grows inside wm_keep (bh_wasm.h)
static size_t mem_list_bytes(size_t element, int cap, int free_ones) {
  return cap > free_ones ? element * (size_t)(cap - free_ones) : 0;
}

// WASM memory.grow / instantiation: pages of 64 KB against the same total (v0.15/v0.16)
static bool mem_wasm_grow(ModMem& m, size_t old_pages, size_t new_pages) {
  if (new_pages <= old_pages) return true;
  size_t grow = (new_pages - old_pages) << 16;
  size_t total = m.total.load();
  for (;;) {
    if (total + grow > m.cap) return false;
    if (m.total.compare_exchange_weak(total, total + grow)) return true;
  }
}

// The 75% collection's trigger (v0.15-v0.17): the Lua heap is at least 1 MB, the total is >= 75% of the cap, and the
// Lua heap grew by >= min(2 MB, a quarter of the room left) since the last completed cycle
static bool mem_wants_collect(const ModMem& m, size_t lua_heap_at_last_cycle) {
  size_t total = m.total.load();
  if (m.lua_heap < (1u << 20) || total * 4 < m.cap * 3) return false;
  size_t room = total < m.cap ? m.cap - total : 0;
  size_t step = room / 4 < (2u << 20) ? room / 4 : (2u << 20);
  return m.lua_heap >= lua_heap_at_last_cycle + step;
}

}  // namespace bh
