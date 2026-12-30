// bh_engine.h: the HoD behaviour engine (spec v0.2 + v0.3-v0.17), included by hodproxy.cpp in builds with
// -DHOD_FEATURE_BEHAVIOUR=1. Build step 1 of the spec's "Next": the runtimes and the engine's core (handles, mod locks,
// snapshots, draw lists, the CPU time guard, the memory and stop rules) and step 2's mod loading (bh_loader.h); no
// game hook and no script API yet.
// It does nothing unless the Mod Loader's Start sets HOD_BEHAVIOUR (the mods to load, written by the loader with the
// .hodmod `behaviour` blocks: the plan session's part). With it set, boot() checks both runtimes inside the game
// process (one Lua script, one WebAssembly call) and logs the result.
#pragma once
#include "bh_thread.h"
#include "bh_clock.h"
#include "bh_handles.h"
#include "bh_modlock.h"
#include "bh_snapshot.h"
#include "bh_drawlist.h"
#include "bh_timeguard.h"
#include "bh_memory.h"
#include "bh_mod.h"
#include "bh_lua.h"
#include "bh_wasm.h"
#include "bh_api.h"
#include "bh_loader.h"
#include "bh_events.h"
#include "bh_afterimage.h"   // (what a body last showed, for its after-images)
#include "bh_move.h"
#include "bh_character.h"

namespace bh {

static void (*g_sink)(const char*) = nullptr;
static bool g_ready;

static void sinkf(const char* fmt, ...) {
  if (!g_sink) return;
  char line[512];
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(line, sizeof line, fmt, ap);
  va_end(ap);
  g_sink(line);
}

// add(i32, i32) -> i32, exported as "add" (the smallest module the self-check can run)
static const uint8_t kSelfCheckWasm[] = {0x00, 0x61, 0x73, 0x6d, 0x01, 0x00, 0x00, 0x00, 0x01, 0x07, 0x01, 0x60,
                                         0x02, 0x7f, 0x7f, 0x01, 0x7f, 0x03, 0x02, 0x01, 0x00, 0x07, 0x07, 0x01,
                                         0x03, 0x61, 0x64, 0x64, 0x00, 0x00, 0x0a, 0x09, 0x01, 0x07, 0x00, 0x20,
                                         0x00, 0x20, 0x01, 0x6a, 0x0b};

static bool self_check() {
  Mod m;
  mod_init(m, "behaviour self-check", 0, g_sink);
  bool lua_ok = false, wasm_ok = false;
  LuaMod* lm = lm_new(&m);
  if (lm) {
    static const char kScript[] = "function f(a) local t = {} for i = 1, 10 do t[i] = i * a end return t[10] end";
    ScriptSrc s = {"self", kScript, sizeof kScript - 1};
    if (lm_load(lm, &s, 1)) {
      lua_pushinteger(lm->L, 4);   // (the unprotected-raise rule: only the integer here; the lookup is protected)
      if (lm_call_global(lm, "f", 1, 1, kHandlerBudget, kHandlerCpuMs) == ENTRY_OK) {
        lua_ok = lua_tointeger(lm->L, -1) == 40;
        lua_pop(lm->L, 1);
      }
    }
    lm_close(lm);
  }
  WasmMod* wm = wm_load(&m, kSelfCheckWasm, sizeof kSelfCheckWasm, nullptr, nullptr);
  if (wm && !m.off) {
    int32_t a = 2, b = 40, r = 0;
    const void* av[2] = {&a, &b};
    IM3Function f = nullptr;
    if (wm_call(wm, "add", 2, av, kWasmHandlerUnits, kHandlerCpuMs, &f) == WCALL_OK) {
      const void* rv[1] = {&r};
      wasm_ok = !wm_get_results(wm, f, 1, rv) && r == 42;
    }
  }
  wm_close(wm);
  sinkf("behaviour: self-check %s (Lua %s, WebAssembly %s)", lua_ok && wasm_ok ? "passed" : "FAILED",
        lua_ok ? "ok" : "failed", wasm_ok ? "ok" : "failed");
  return lua_ok && wasm_ok;
}

// From the proxy's first-game-call boot (not DllMain). sink: the proxy's log (one line per call).
static void boot(void (*sink)(const char*)) {
  g_sink = sink;
  if (mods_value().empty()) return;   // (no behaviour mods this start: nothing runs)
  if (!thread_init() || !clock_calibrate() || !handles_init(g_handles, kHandlesCap)) {
    sinkf("behaviour: off (no TLS slot, clock or handle table)");
    return;
  }
  sinkf("behaviour: engine api %d (Lua 5.4.9, wasm3 28ecb9af), %.0f cycles/ms", kApiVersion, g_clock.cycles_per_ms);
  g_ready = self_check();
  if (!g_ready) return sinkf("behaviour: off (the self-check failed)");
  load_mods(kApiVersion, sink);   // (HOD_BEHAVIOUR's mods from HOD_FEATURE_DATA/behaviour, bh_loader.h)
}

}  // namespace bh
