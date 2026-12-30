// bh_wasm.h: the WebAssembly front end's runtime layer (spec §8, v0.4, v0.6 E, v0.7 E, v0.13-v0.16) on wasm3:
//   - one runtime per module, gas armed before the module is compiled (wasm3 instruments only code compiled after
//     arming), every function compiled at load (m3_CompileModule: no lazy compile, and the validator runs on every
//     body then);
//   - gas: one budget per handler entry (m3_SetResourceLimit starts a fresh budget); wasm3 counts gas in units of
//     1/10,000 (M3_GAS_UNITS_PER_GAS) and charges an ALU op about 45 units, so the budget is set in units:
//     kWasmHandlerUnits ~ 2,000,000 typical ops (to measure);
//   - the CPU time guard at every 64th gas check (the patched op_UseGas calls bh_wasm_time_check);
//   - any trap (gas, time, memory bounds, stack, unreachable) fails the mod closed: a stop inside a WASM handler can
//     leave the module's own state broken (v0.14), so WASM has no survivable stops;
//   - memory.grow is limited to what is left of the mod's 16 MB (Lua heap + WASM pages, v0.15); initial pages count;
//   - no nested entry into the same runtime (v0.7 E): a re-entrant event answers as declared.
// wasm3 is built without guarded memory (software bounds checks, no __try), without thread-locals and without the
// post-MVP proposals (PATCHES.md); the stack check uses the calling worker's own stack at each top-level call.
#pragma once
#include <windows.h>
#include <cstdint>
#include <cstring>
#include "wasm3/wasm3.h"
#include "bh_mod.h"
#include "bh_stable.h"
#include "bh_store.h"
#include "bh_timeguard.h"
#include "bh_wasmcheck.h"
#if HOD_WASM_AOT   // (the dev AOT tier, bh_wasm_aot.h: the import bodies' memory check reads the tier's memory size)
#define WASM_RUNTIME_API_EXTERN   // (linked in statically: never dllimport, and the proxy exports nothing of WAMR)
#include "wasm_export.h"
#include "bh_wasminject.h"
namespace bh {
static size_t bh_wasm_mem_size(IM3Runtime rt, const void* mem);
extern "C" {
uint32_t hod_m3_func_index(IM3Function f);   // (wamr/hod_m3_glue.c)
uint32_t hod_m3_func_count(IM3Module m);
void* hod_aot_func(wasm_module_inst_t inst, uint32_t idx);   // (wamr/hod_wamr_glue.c)
void hod_aot_mem_cap(wasm_module_inst_t inst, uint32_t pages, uint32_t cap0);
}
}
#undef m3ApiCheckMem
#define m3ApiCheckMem(addr, len)                                                                                   \
  {                                                                                                                \
    uintptr_t _m3_base = (uintptr_t)(_mem);                                                                        \
    uintptr_t _m3_addr = (uintptr_t)(void*)(addr);                                                                 \
    size_t _m3_size = bh::bh_wasm_mem_size(runtime, _mem);                                                         \
    if (M3_UNLIKELY(_m3_addr < _m3_base || (size_t)(_m3_addr - _m3_base) > _m3_size ||                             \
                    (uint64_t)(len) > (uint64_t)(_m3_size - (size_t)(_m3_addr - _m3_base))))                       \
      m3ApiTrap(m3Err_trapOutOfBoundsMemoryAccess);                                                                \
  }
#endif

namespace bh {

// The hod.* imports (bh_api.h api_link_wasm's table, published at the first link: the AOT tier registers the same
// bodies with WAMR)
struct WasmImport {
  const char* name;
  const char* sig;
  M3RawCall fn;
};
static const WasmImport* g_wasm_imps;
static int g_wasm_nimps;

static const uint64_t kWasmHandlerUnits = 2000000ull * 50;   // ~2M typical ops (an ALU op is 45 units)
static const uint64_t kWasmLoadUnits = kWasmHandlerUnits * 10;
static const uint32_t kWasmStackBytes = 64u << 10;          // wasm3's value stack per runtime
static const size_t kWasmMaxBytes = 4u << 20;                // a .wasm file (spec §1)
static const uint64_t kWasmUnitsPerInstr = 50;               // host work in gas units per Lua-equivalent instruction (v0.21 C, H)


#ifdef HOD_FORK_HOST   // (OpenHoD: no count of its own)
static const int kMaxWasmHandlers = INT32_MAX;
#else
static const int kMaxWasmHandlers = 64;
#endif

struct WasmHandler {   // one `on` registration (bh_api.h): sorted by (order, seq)
  uint8_t event;
  bool stage;          // made in stage_start: dropped at the stage clear
  int32_t order;
  uint32_t seq;        // the mod's registration order (Mod::reg_seq)
  void* fn;            // IM3Function from the module's table
  uint16_t net_tag;    // net (net_on): the message name's tag; 0 other events
  uint8_t miss;        // cast / item_use / pickup (on_miss): the answer when it can't run (0 native, 1 handled, 2 refuse)
};

// A cast / item_use / pickup handler's declared miss (on_miss, hod_init only; parity 2d): as Lua's CastMissDecl
// (bh_lua.h), append-only so a hook reads it without the mod's lock; no filter (WASM handlers have none)
struct WasmMissDecl {
  int32_t order;
  uint32_t seq;
  uint8_t miss;
  uint8_t event;
};

struct WasmMod {
  Mod* mod;
  void* enemy;        // the EnemyScript this module belongs to (bh_enemyscript.h), or null
#ifdef HOD_FORK_HOST
  const bhfork::Owners* who;   // (api 2: the characters that list the module, null: everyone hears; bh_values_events.h)
#endif
  IM3Environment env;
  IM3Runtime rt;
  IM3Module module;   // owned by rt once loaded
  TimeGuard guard;
  bool active;        // an entry is running (no nested entry)
  bool timed_out;     // the time guard stopped the current entry
  size_t pages_booked;   // linear memory bytes counted in mod->mem
  char last_error[160];
  WasmHandler* handlers;   // [handlers_cap]: grows (and moves) at a registration, read under the mod's lock only
  int handlers_cap, nhandlers;
  Stable<WasmMissDecl> misses;   // (entries never move: hooks read them with no lock; written before nmisses publishes them; never changed after)
  volatile LONG nmisses;
  bool reg_open;         // a stage_start handler of this module runs: `on` is open
  uint64_t event_mask;   // the events it has handlers for (a racy read: hooks' fast path)
  uint8_t cur_event;     // the event whose handler runs (bh_events.h ev_wasm_run), 0 none (hod.store_flush)
  const void* val_args;  // the running handler's arguments that may be texts, tables or fractions (EmitArg; bh_net.h arg_*)
  int val_nargs, val_first;   // (their count, and the handler's argument the first one is)
  bool replay;           // (v0.68) a remote copy's `input` replay runs (bh_character.h char_input_replay): is_replay
  // an answered event's handler runs (bh_events.h ev_block / ev_input): hod.answer's target, a copy of the event's
  // state taken only when the handler ends cleanly. ans_fn: -1 not a key of the event, 0 ignored, 1 taken
  int (*ans_fn)(void* st, const char* key, size_t n, double v, int mod);
  void* ans_st;
  struct WasmSrcMap* srcmap;   // the module's source map for tracebacks (bh_wasmtrace.h), or null
  uint64_t stat_key;     // hod.debug.stats: the running handler's row (bh_dbgstats.h stat_key_of; 0: not a
                         //  handler, the entry's name is its label), set by bh_events.h ev_wasm_run around its call
#if HOD_WASM_AOT         // (the dev AOT tier, bh_wasm_aot.h: set when this module runs there)
  void* aot_module;      // wasm_module_t
  void* aot_inst;        // wasm_module_inst_t
  void* aot_env;         // wasm_exec_env_t
  uint8_t* aot_bytes;    // the .aot file (WAMR keeps pointers into it)
  int64_t* aot_gas;      // the injected __hod_gas global's storage
  void** aot_fns;        // function instances by function index (filled on first call)
  uint32_t aot_nfns;
  uint32_t aot_cap0;     // the module's own memory maximum in pages
  const char* aot_trap;  // a host function's trap in the current entry
  bool aot_has_ret;
  uint64_t aot_ret;      // the last entry's result
  char aot_err[128];
#endif
};

// Drops the module's stage handlers (the stage clear, under the mod's lock)
static void wm_stage_clear(WasmMod* wm, Mod& m) {
  if (!wm) return;
  int k = 0;
  for (int i = 0; i < wm->nhandlers; i++) {
    if (wm->handlers[i].stage) {
      m.nhandlers--;
      continue;
    }
    wm->handlers[k++] = wm->handlers[i];
  }
  wm->nhandlers = k;
  uint64_t mask = 0;
  for (int i = 0; i < k; i++) mask |= 1ull << wm->handlers[i].event;
  wm->event_mask = mask;
  heard_changed(&m);
}

static int wm_time_check(IM3Runtime rt) {
  WasmMod* wm = (WasmMod*)m3_GetUserData(rt);
  if (!wm || !wm->active) return 0;
  if (wm->mod->off.load(std::memory_order_relaxed)) return 1;
  if (guard_check(wm->guard)) {
    wm->timed_out = true;
    return 1;
  }
  return 0;
}

// Host functions pay for their work (v0.21 C) and check the CPU time guard (it doesn't fire inside an import): false
// when the entry's gas is spent or its time is up; the import then returns wm_pay_trap(rt), which fails the mod closed
// like any gas or time trap
static bool wm_pay(IM3Runtime rt, uint64_t instr) {
#if HOD_WASM_AOT
  WasmMod* am = (WasmMod*)m3_GetUserData(rt);
  if (am && am->aot_gas) {   // (the AOT tier: the injected global)
    uint64_t u = instr < (uint64_t)INT64_MAX / 2 / kWasmUnitsPerInstr ? instr * kWasmUnitsPerInstr : (uint64_t)INT64_MAX / 2;
    *am->aot_gas -= (int64_t)u;
    if (*am->aot_gas < 0) return false;
    return !wm_time_check(rt);
  }
#endif
  if (bh_wasm_spend_gas(rt, instr * kWasmUnitsPerInstr)) return false;
  return !wm_time_check(rt);
}

// Gas units left in the current entry (either tier)
static uint64_t wm_gas_left(WasmMod* wm) {
#if HOD_WASM_AOT
  if (wm->aot_gas) return *wm->aot_gas > 0 ? (uint64_t)*wm->aot_gas : 0;
#endif
  return bh_wasm_gas_left(wm->rt);
}
static M3Result wm_pay_trap(IM3Runtime rt) {
  WasmMod* wm = (WasmMod*)m3_GetUserData(rt);
  return wm && (wm->timed_out || wm->mod->off.load()) ? m3Err_trapTimeGuard : m3Err_trapOutOfGas;
}

// Sets wasm3's memory limit. wasm3 reads a limit of 0 as "no limit" (m3_env.c ResizeMemory), so a limit that would
// be 0 (no room left and no pages yet) is passed as 1 byte: every memory.grow then needs at least a 64 KB page and is
// refused (-1). A refused setting (below what the runtime already uses) is a failure, never ignored.
static bool wm_set_mem_limit(IM3Runtime rt, uint64_t bytes) {
  if (bytes == 0) bytes = 1;
  return m3_SetResourceLimit(rt, c_m3Limit_MemoryBytes, bytes) == m3Err_none;
}

// Brings mod->mem in line with the module's linear memory, and limits memory.grow to what the mod has left
static bool wm_sync_memory(WasmMod* wm) {
  size_t now = wm->module ? m3_GetMemorySize(wm->module, 0) : 0;
#if HOD_WASM_AOT
  if (wm->aot_inst) {   // (the AOT tier: its memory is the module's; memory.grow's ceiling moves the same way)
    wasm_memory_inst_t am = wasm_runtime_get_default_memory((wasm_module_inst_t)wm->aot_inst);
    now = am ? (size_t)wasm_memory_get_cur_page_count(am) << 16 : 0;
    ModMem& mm = wm->mod->mem;
    if (now > wm->pages_booked) {
      if (!mem_wasm_grow(mm, wm->pages_booked >> 16, now >> 16)) return false;
    } else if (now < wm->pages_booked) {
      mm.total.fetch_sub(wm->pages_booked - now);
    }
    wm->pages_booked = now;
    size_t total = mm.total.load();
    size_t room = total < mm.cap ? mm.cap - total : 0;
    hod_aot_mem_cap((wasm_module_inst_t)wm->aot_inst, (uint32_t)((now + room) >> 16), wm->aot_cap0);
    return true;
  }
#endif
  ModMem& m = wm->mod->mem;
  if (now > wm->pages_booked) {
    if (!mem_wasm_grow(m, wm->pages_booked >> 16, now >> 16)) return false;
  } else if (now < wm->pages_booked) {
    m.total.fetch_sub(wm->pages_booked - now);
  }
  wm->pages_booked = now;
  size_t total = m.total.load();
  size_t room = total < m.cap ? m.cap - total : 0;
  return wm_set_mem_limit(wm->rt, (uint64_t)(now + room));
}

// Around a host call that keeps bytes for the mod outside its linear memory (hod.shared, item texts): what memory.grow
// took since the entry is booked first, and its ceiling comes down after, so a later grow answers -1 instead of
// passing the 16 MB (which turns the mod off). keep: bool()
template <class F>
static bool wm_keep(WasmMod* wm, F keep) {
  const bool ok = wm_sync_memory(wm) && keep();
  wm_sync_memory(wm);
  return ok;
}

static void wm_fail_closed(WasmMod* wm, const char* why) {
  if (!wm->mod->off.exchange(true)) mod_log_must(*wm->mod, "turned off for the rest of this start: %s", why);
}

}  // namespace bh
#include "bh_wasm_aot.h"
#include "bh_wasmtrace.h"
namespace bh {

// Parses, links (link: the caller's import binder, run before compiling), compiles every function and instantiates.
// The initial pages count toward the mod's 16 MB; a module past it is refused (v0.16).
// aot: false keeps the module on wasm3 (its manifest's "compile": "never", a nocompile line: WASM_LOADTIME_COMPILE.md §13)
static WasmMod* wm_load(Mod* mod, const uint8_t* bytes, uint32_t len, bool (*link)(WasmMod*, void*), void* ud,
                        bool aot = true) {
  bh_wasm_time_check = wm_time_check;
  WasmMod* wm = (WasmMod*)calloc(1, sizeof(WasmMod));
  if (!wm) return nullptr;
  wm->mod = mod;
  const char* why = nullptr;
  M3Result r = m3Err_none;
  char pre[96];
  if (len > kWasmMaxBytes) why = "module over 4 MB";
  if (!why && !wasm_precheck(bytes, len, pre, sizeof pre)) why = pre;   // (MVP, "hod" imports, ≤256 pages: bh_wasmcheck.h)
  if (!why && !(wm->env = m3_NewEnvironment())) why = "no memory for the runtime";
  if (!why && !(wm->rt = m3_NewRuntime(wm->env, kWasmStackBytes, wm))) why = "no memory for the runtime";
  if (!why && (r = m3_SetResourceLimit(wm->rt, c_m3Limit_GasUnits, kWasmLoadUnits))) why = r;   // (armed first)
  if (!why) {
    size_t total = mod->mem.total.load();
    size_t room = total < mod->mem.cap ? mod->mem.cap - total : 0;
    if (!wm_set_mem_limit(wm->rt, room)) why = "memory limit refused";
  }
  if (!why && (r = m3_ParseModule(wm->env, &wm->module, bytes, len))) why = r;
  if (!why) {
    IM3Module m = wm->module;
    if ((r = m3_LoadModule(wm->rt, m))) {
      why = r;
      wm->module = nullptr;   // (owned by the runtime whether or not it loaded)
    }
  }
  if (!why && link && !link(wm, ud)) why = "an import could not be linked";
  if (!why && (r = m3_CompileModule(wm->module))) why = r;
  if (!why && !wm_sync_memory(wm)) why = "initial memory past the mod's 16 MB";
  if (why) {
    snprintf(wm->last_error, sizeof wm->last_error, "%s", why);
    mod_log(*mod, "WebAssembly module refused: %s", why);
    wm_fail_closed(wm, "WebAssembly module refused");
  }
#if HOD_WASM_AOT
  if (!why && link && !aot) mod_log(*mod, "AOT: compile never (its manifest): runs on wasm3");
  else if (!why && link && mod->debug) mod_log(*mod, "AOT: off in debug mode: runs on wasm3 (tracebacks)");
  else if (!why && link) wm_aot_attach(wm, bytes, len);   // (the dev AOT tier when its flag names a matching .aot; never
                                                      //  the engine's self-check module, loaded with no binder)
#else
  (void)aot;
#endif
  return wm;
}

// An entry's results, read after wm_call/wm_call_fn returned WCALL_OK (m3_GetResults' contract, either tier)
static M3Result wm_get_results(WasmMod* wm, IM3Function f, uint32_t n, const void* rv[]) {
#if HOD_WASM_AOT
  if (wm->aot_inst) {
    if (n != 1 || !wm->aot_has_ret || m3_GetRetCount(f) != 1) return "no result";
    switch (m3_GetRetType(f, 0)) {
      case c_m3Type_i32: *(int32_t*)rv[0] = (int32_t)(uint32_t)wm->aot_ret; break;
      case c_m3Type_i64: *(int64_t*)rv[0] = (int64_t)wm->aot_ret; break;
      case c_m3Type_f32: memcpy((void*)rv[0], &wm->aot_ret, 4); break;
      case c_m3Type_f64: memcpy((void*)rv[0], &wm->aot_ret, 8); break;
      default: return "no result";
    }
    return m3Err_none;
  }
#endif
  (void)wm;
  return m3_GetResults(f, n, rv);
}

// The module's linear memory (either tier): its base and size in bytes, null when it has none
static uint8_t* wm_memory(WasmMod* wm, size_t* size) {
  *size = 0;
#if HOD_WASM_AOT
  if (wm->aot_inst) {
    wasm_memory_inst_t m = wasm_runtime_get_default_memory((wasm_module_inst_t)wm->aot_inst);
    if (!m) return nullptr;
    *size = (size_t)wasm_memory_get_cur_page_count(m) * wasm_memory_get_bytes_per_page(m);
    return (uint8_t*)wasm_memory_get_base_address(m);
  }
#endif
  return wm->module ? m3_GetMemory(wm->module, size, 0) : nullptr;
}

enum WasmCallResult { WCALL_OK = 0, WCALL_DECLARED, WCALL_FATAL };

static WasmCallResult wm_call_fn(WasmMod* wm, IM3Function f, const char* name, uint32_t argc, const void* argv[],
                                 uint64_t units, double cpu_ms);

// Calls an exported function with i32/i64/f64 arguments as wasm3 expects (argptrs); results via m3_GetResults
static WasmCallResult wm_call(WasmMod* wm, const char* name, uint32_t argc, const void* argv[], uint64_t units,
                              double cpu_ms, IM3Function* out_fn) {
  if (wm->mod->off.load() || !wm->module) return WCALL_DECLARED;
  if (wm->active) return WCALL_DECLARED;   // (no nested entry into the same runtime)
  IM3Function f = nullptr;
  M3Result r = m3_FindFunction(&f, wm->rt, name);
  if (r) {
    snprintf(wm->last_error, sizeof wm->last_error, "no function %s", name);
    mod_log(*wm->mod, "WebAssembly: %s", wm->last_error);
    wm_fail_closed(wm, "missing export");
    return WCALL_FATAL;
  }
  if (out_fn) *out_fn = f;
  return wm_call_fn(wm, f, name, argc, argv, units, cpu_ms);
}

// Calls f (a function of this module: an export, or a callback from its table); name: for the log
static WasmCallResult wm_call_fn(WasmMod* wm, IM3Function f, const char* name, uint32_t argc, const void* argv[],
                                 uint64_t units, double cpu_ms) {
  if (wm->mod->off.load() || !wm->module || !f) return WCALL_DECLARED;
  if (wm->active) return WCALL_DECLARED;   // (no nested entry into the same runtime)
  ULONG_PTR lo = 0, hi = 0;
  GetCurrentThreadStackLimits(&lo, &hi);
  volatile char here = 0;
  if (!lo || (ULONG_PTR)&here - lo < (256u << 10)) return WCALL_DECLARED;   // (stack headroom, v0.14)
  if (units == kWasmHandlerUnits && !budget_engine_ok()) return WCALL_DECLARED;   // (the frame's engine-wide cap)
  M3Result r = m3Err_none;
  if (!wm_sync_memory(wm)) {
    wm_fail_closed(wm, "memory cap (16 MB)");
    return WCALL_FATAL;
  }
  m3_SetResourceLimit(wm->rt, c_m3Limit_GasUnits, units);
  wm->mod->dstats.entry_no++;   // (hod.debug.mark / measure pair inside one entry)
  guard_start(wm->guard, cpu_ms);
  wm->mod->entry_snd_n = 0, wm->mod->entry_snd_qpc = 0;   // (the game's sound calls: excluded, bh_sound.h SoundExcl)
  wm->timed_out = false;
  wm->active = true;
  store_tx_begin(*wm->mod);   // (the entry's store changes: one transaction, v0.22 D)
  uint32_t note = entry_note_begin('W', wm->mod->id, name);   // (the host's crash log, bh_dbgstats.h)
#if HOD_WASM_AOT
  if (wm->aot_inst) r = wm_aot_call(wm, f, argc, argv, units);
  else
#endif
  r = m3_Call(f, argc, argv);
  entry_note_end(note);
  double stat_cpu = dstats_cpu_ms(wm->guard.entry_cycles, wm->guard.excluded_cycles);
  {   // (hod.debug.stats: what the entry spent, in ops as the budget counts them; a trapped entry too)
    uint64_t left = wm_gas_left(wm), used = left < units ? units - left : 0;
    const char* label = wm->stat_key ? name : !strcmp(name, "a timer") ? "timer" : name;
    dstats_entry(wm->mod->dstats, wm->stat_key ? wm->stat_key : kStatNoKey, 1, label,
                 (int64_t)(used / kWasmUnitsPerInstr), stat_cpu);
  }
  if (g_timing_every && units == kWasmHandlerUnits) {   // (B5 in game: the handler's own CPU per tier, bh_tiertime.h)
    int tier = TT_WASM3;
#if HOD_WASM_AOT
    if (wm->aot_inst) tier = TT_AOT;
#endif
    timing_add(wm->mod->timing, tier, wm->guard.entry_cycles, wm->guard.entry_qpc, wm->guard.excluded_cycles);
  }
  store_tx_end(*wm->mod, r == m3Err_none);
  wm->active = false;
  if (r) {
    const char* why = r == m3Err_trapTimeGuard ? (wm->timed_out ? "CPU time guard (20 ms)" : "the mod was turned off")
                    : r == m3Err_trapOutOfGas  ? "gas budget spent"
                                               : r;
    snprintf(wm->last_error, sizeof wm->last_error, "%s: %s", name, why);
    mod_log_must(*wm->mod, "WebAssembly trap in %s", wm->last_error);
    char tb[2048];   // (the frames wasm3 recorded as the trap unwound, bh_wasmtrace.h)
#if HOD_WASM_AOT
    if (wm->aot_inst)
      mod_log(*wm->mod, "(no traceback on the compiled tier: with the mod's Debug option on it runs on wasm3, which "
                        "gives one)");
    else
#endif
    if (wm_traceback(wm->rt, wm->module, wm->srcmap, tb, sizeof tb)) mod_log(*wm->mod, "traceback:\n%s", tb);
    wm_fail_closed(wm, why);
    return WCALL_FATAL;
  }
  if (!wm_sync_memory(wm)) {
    wm_fail_closed(wm, "memory cap (16 MB)");
    return WCALL_FATAL;
  }
  mod_mem_check(*wm->mod);   // (the 75% memory warning, once a start)
  if (units == kWasmHandlerUnits) {   // (an op is about 50 gas units: the per-frame budget counts ops, bh_budget.h)
    uint64_t left = wm_gas_left(wm), used = left < units ? units - left : 0;
    const char* what = !strcmp(name, "a timer") ? "timer" : name;   // (the event's name, or a timer)
    if (!mod_budget(*wm->mod, budget_charge(wm->mod->budget, true, (int64_t)(used / kWasmUnitsPerInstr), what)))
      wm_fail_closed(wm, "the per-frame budget (4,000,000 WebAssembly ops for one owner)");
  }
  return WCALL_OK;
}

static void wm_close(WasmMod* wm) {
  if (!wm) return;
  if (wm->pages_booked) wm->mod->mem.total.fetch_sub(wm->pages_booked);
#if HOD_WASM_AOT
  wm_aot_release(wm);
#endif
  wm_srcmap_free(wm->srcmap);
  if (wm->rt) m3_FreeRuntime(wm->rt);   // (frees the loaded module)
  else if (wm->module) m3_FreeModule(wm->module);
  if (wm->env) m3_FreeEnvironment(wm->env);
  free(wm->handlers);
  wm->misses.reset();
  free(wm);
}

}  // namespace bh
