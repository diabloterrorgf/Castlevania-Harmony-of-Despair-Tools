// bh_pure.h: pure functions (WASM_LOADTIME_COMPILE.md §4, P2-P4 and C4; §14).
//
// A mod's behaviour.txt declares them (`pure <id> <script> <kind> <default> <export>`, bh_loader.h); each names an
// export of one of the mod's WASM scripts and a kind from the engine's list (bh_wasmpure.h kPureKinds). At load:
//   - the export passes the pure profile (wasm_pure_check), and the script gets its pure copy (bh_wasminject.h pure
//     mode: the injected gas, a depth count capped at 64, stores only inside the 4 KB shadow stack);
//   - a fixed pool of 16 instances of that copy is made, all at once (too little memory for them: the mod is refused).
//     C4: when the compiled tier is on and the script may compile, the Mod Loader's <key>.aot of the pure copy is
//     loaded ONCE and instantiated 16 times (the code shared, each instance its own memory and globals); anything
//     short of all 16 puts the whole pool on wasm3 (one log line): never a mixed pool. wasm3 runs the same pure copy
//     with its own gas never armed, so the injected gas and depth decide every stop on both tiers alike;
//   - a baked kind is called at load for every input of its domain and kept as a table (P3).
// A live call (any worker, no lock, never under a mod lock) claims a free instance by CAS over the 16 (all busy:
// SwitchToThread and again; no TLS, no thread-id keying), resets the stack pointer, the gas (kPureGas) and the depth,
// calls, zeroes the shadow stack and releases the instance. So an answer depends only on the arguments.
// A trap, the gas cap or a NaN / infinite answer -> that call answers the default, the function is off for the start
// (an atomic byte the hot path reads) and the whole mod fails closed at its next queued point (ev_drain ->
// pure_drain, under the mod's lock: logged there, since mod_log is the lock holder's). A finite answer outside the
// kind's range is clamped. Debug mods: every 64th call is run again on another instance and must give the same bits
// (else: off, as a failure); a call past 75% of the gas cap is logged once. Counts of live calls per function.
#pragma once
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <new>
#include "bh_wasm.h"
#include "bh_wasmpure.h"

namespace bh {

static const int kPureInstances = 16;
#ifdef HOD_FORK_HOST   // (OpenHoD: no count of its own)
static const int kMaxPure = INT32_MAX;                 // pure functions per mod
#else
static const int kMaxPure = 8;
#endif
static const int64_t kPureGas = 1000000;       // gas units per call (~20,000 ops at 50 units an op)
static const uint32_t kPureW3Stack = 256u << 10;   // (64 frames of at most 64 params + locals and their temps)
static const uint32_t kPureMaxBake = 1u << 20; // inputs in a baked domain

struct PureDecl {   // a pure line of behaviour.txt
  char id[41], script[41], exp[65];
  const PureKind* kind;
  bool native;      // default "native": the game's own value
  double def;       // else this constant
};

struct PureInst {
  std::atomic<uint8_t> busy{0};
  IM3Environment env = nullptr;
  IM3Runtime rt = nullptr;
  IM3Module mod = nullptr;
  IM3Global g_gas = nullptr, g_depth = nullptr, g_sp = nullptr;
  IM3Function* fn = nullptr;   // [the mod's pure functions]: its own exports
#if HOD_WASM_AOT
  void* inst = nullptr;    // wasm_module_inst_t
  void* xenv = nullptr;    // wasm_exec_env_t
  int64_t* gas = nullptr;
  int32_t* depth = nullptr;
  int32_t* sp = nullptr;
  void** afn = nullptr;        // (the same on the compiled tier)
#endif
};

struct PureModule {
  char script[41];
  uint8_t* bytes = nullptr;   // the pure copy (wasm3 reads it for the module's life)
  uint32_t len = 0;
  bool has_sp = false;
  int32_t sp_start = 0;
  uint32_t lo = 0, hi = 0;    // the shadow stack window
  uint32_t pages = 0;         // initial memory per instance
  size_t booked = 0;          // bytes counted in the mod's 16 MB
  bool aot = false;           // C4: the pool runs on the compiled tier
#if HOD_WASM_AOT
  void* aot_module = nullptr;
  uint8_t* aot_bytes = nullptr;
#endif
  PureInst inst[kPureInstances];
};

enum PureFail : uint8_t { PF_NONE = 0, PF_TRAP, PF_GAS, PF_NAN, PF_CHECK };

struct PureFn {
  PureDecl d;
  int module = -1;
  std::atomic<uint8_t> off{0};
  std::atomic<uint8_t> fail{0};       // PureFail, the first one (logged at the drain)
  std::atomic<uint8_t> warned{0};     // 1: past 75% of the gas, to log; 2: logged
  std::atomic<uint64_t> calls{0};     // live calls (informational: the debug overlay)
  char fail_text[96] = "";            // (written by the thread that set fail)
  double* table = nullptr;            // a baked kind's answers
  uint32_t ntable = 0;
  bool counted = false;               // (a stat_curve counted in g_pure_curve, a hit_filter in g_pure_hit)
};

struct PureSet {
  int nfn = 0, nmod = 0;
  PureFn* fn = nullptr;       // [as many as the manifest's pure lines], made by pure_load before any is used
  PureModule* mod = nullptr;  // (the same: at most a pool a function)
  std::atomic<uint8_t> pending{0};    // something waits for the drain
  Mod* owner = nullptr;
};

static std::atomic<int> g_pure_damage{0};   // live damage_formula functions (ev_wants(EV_HURT), ev_hurt)
static const PureKind* const kPureDamage = &kPureKinds[0];
static std::atomic<int> g_pure_curve{0};    // baked stat_curve functions (the stat getters: ev_stat_chain)
static const PureKind* const kPureCell = &kPureKinds[1];    // (cell_height: the kind file's pure: shapes, §17)
static const PureKind* const kPureCurve = &kPureKinds[2];
static const PureKind* const kPurePath = &kPureKinds[4];   // (shot_path: the declared shots' think, 15.4)
static std::atomic<int> g_pure_hit{0};      // baked hit_filter functions (features.h behaviour_hit_filter, §18)
static const PureKind* const kPureHit = &kPureKinds[3];

union PureVal {
  int32_t i;
  int64_t I;
  float f;
  double d;
};

static const void* pure_stub(IM3Runtime, IM3ImportContext, uint64_t*, void*) { return "pure: an import"; }

// wasm3's signature string for a WebAssembly function type at t (after its 0x60): "r(args)"
static bool pure_w3_sig(WasmReader t, char* out, size_t cap) {
  uint32_t np, nr;
  uint8_t v;
  auto ch = [](uint8_t x) { return x == 0x7F ? 'i' : x == 0x7E ? 'I' : x == 0x7D ? 'f' : x == 0x7C ? 'F' : '?'; };
  if (!wr_uleb(t, &np) || np + 4 > cap) return false;
  char args[80];
  for (uint32_t i = 0; i < np; i++) {
    if (!wr_byte(t, &v)) return false;
    args[i] = ch(v);
  }
  args[np] = 0;
  if (!wr_uleb(t, &nr) || nr > 1) return false;
  char r = 'v';
  if (nr && (!wr_byte(t, &v) || (r = ch(v)) == '?')) return false;
  snprintf(out, cap, "%c(%s)", r, args);
  return !strchr(args, '?');
}

// Links every function import of the pure copy to the trapping stub (the profile keeps calls from them)
static const char* pure_w3_link(IM3Module mod, const uint8_t* b, uint32_t len) {
  WasmReader s{b + 8, b + len, nullptr};
  const uint8_t* types[kWasmMaxTypes / 8];
  uint32_t ntypes = 0;
  while (s.p < s.end) {
    uint8_t id;
    uint32_t size, n;
    if (!wr_byte(s, &id) || !wr_uleb(s, &size)) return "bad section";
    WasmReader r{s.p, s.p + size, nullptr};
    if (id == 1) {
      wr_uleb(r, &n);
      for (uint32_t i = 0; i < n; i++) {
        uint8_t f, t;
        uint32_t np, nr;
        wr_byte(r, &f);
        if (ntypes < kWasmMaxTypes / 8) types[ntypes] = r.p;
        ntypes++;
        wr_uleb(r, &np);
        for (uint32_t k = 0; k < np; k++) wr_byte(r, &t);
        wr_uleb(r, &nr);
        for (uint32_t k = 0; k < nr; k++) wr_byte(r, &t);
      }
    } else if (id == 2) {
      wr_uleb(r, &n);
      for (uint32_t i = 0; i < n; i++) {
        const uint8_t *mn, *fnm;
        uint32_t ml, fl, ti;
        uint8_t kind;
        wr_name(r, &mn, &ml), wr_name(r, &fnm, &fl), wr_byte(r, &kind);
        if (kind != 0) return "an import other than a function";
        wr_uleb(r, &ti);
        char mnm[80], nm[80], sig[80];
        if (fl >= sizeof nm || ml >= sizeof mnm || ti >= ntypes || ti >= kWasmMaxTypes / 8)
          return "an import pure can't stub";
        memcpy(mnm, mn, ml), mnm[ml] = 0;
        memcpy(nm, fnm, fl), nm[fl] = 0;
        if (!pure_w3_sig(WasmReader{types[ti], b + len, nullptr}, sig, sizeof sig)) return "an import's type";
        M3Result e = m3_LinkRawFunction(mod, mnm, nm, sig, &pure_stub);
        if (e && e != m3Err_functionLookupFailed) return e;
      }
    }
    if (r.why) return r.why;
    s.p += size;
  }
  return nullptr;
}

// Reads the pure copy's facts the pool needs: the stack pointer start, the initial memory pages
static const char* pure_facts(PureModule& pm) {
  WasmReader s{pm.bytes + 8, pm.bytes + pm.len, nullptr};
  while (s.p < s.end) {
    uint8_t id;
    uint32_t size, n;
    if (!wr_byte(s, &id) || !wr_uleb(s, &size)) return "bad section";
    WasmReader r{s.p, s.p + size, nullptr};
    if (id == 5) {
      uint32_t mn = 0, mx = 0;
      bool hm = false;
      wr_uleb(r, &n);
      if (n && wr_limits(r, &mn, &mx, &hm)) pm.pages = mn;
    } else if (id == 6) {
      uint8_t t, mut, op;
      wr_uleb(r, &n);
      if (n && wr_byte(r, &t) && wr_byte(r, &mut) && wr_byte(r, &op) && t == 0x7F && mut == 1 && op == 0x41) {
        uint32_t v = 0;
        int shift = 0;
        uint8_t c = 0x80;
        while (r.p < r.end && (c & 0x80) && shift < 35) c = *r.p++, v |= (uint32_t)(c & 0x7F) << shift, shift += 7;
        int32_t sv = (int32_t)v;
        if (shift < 32 && (c & 0x40)) sv = (int32_t)(v | (~0u << shift));
        if (!(c & 0x80) && sv > 0) pm.has_sp = true, pm.sp_start = sv;
      }
    }
    s.p += size;
  }
  if (pm.has_sp) pm.hi = (uint32_t)pm.sp_start, pm.lo = pm.hi > kPureStackBytes ? pm.hi - kPureStackBytes : 0;
  if (pm.pages > kPureMaxPages) return "its initial memory is over 8 pages (512 KB; a pure pool holds 16 copies)";
  return nullptr;
}

static void pure_inst_free(PureModule& pm, PureInst& in) {
#if HOD_WASM_AOT
  if (in.xenv) wasm_runtime_destroy_exec_env((wasm_exec_env_t)in.xenv);
  if (in.inst) wasm_runtime_deinstantiate((wasm_module_inst_t)in.inst);
  in.xenv = in.inst = nullptr;
#endif
  (void)pm;
  if (in.rt) m3_FreeRuntime(in.rt);
  else if (in.mod) m3_FreeModule(in.mod);
  if (in.env) m3_FreeEnvironment(in.env);
  in.rt = nullptr, in.mod = nullptr, in.env = nullptr;
}

static void pure_close(PureSet* ps) {
  if (!ps) return;
  for (int i = 0; i < ps->nfn; i++) {
    if (ps->fn[i].d.kind == kPureDamage && ps->fn[i].module >= 0) g_pure_damage.fetch_sub(1);
    if (ps->fn[i].d.kind == kPureCurve && ps->fn[i].counted) g_pure_curve.fetch_sub(1);
    if (ps->fn[i].d.kind == kPureHit && ps->fn[i].counted) g_pure_hit.fetch_sub(1);
    free(ps->fn[i].table);
  }
  for (int m = 0; m < ps->nmod; m++) {
    PureModule& pm = ps->mod[m];
    for (auto& in : pm.inst) {
      pure_inst_free(pm, in);
      free(in.fn);
#if HOD_WASM_AOT
      free(in.afn);
#endif
    }
#if HOD_WASM_AOT
    if (pm.aot_module) wasm_runtime_unload((wasm_module_t)pm.aot_module);
    free(pm.aot_bytes);
#endif
    free(pm.bytes);
    if (pm.booked && ps->owner) ps->owner->mem.total.fetch_sub(pm.booked);
  }
  delete[] ps->fn;
  delete[] ps->mod;
  delete ps;
}

// One wasm3 instance of the pure copy (no gas armed: the injected gas counts)
static const char* pure_w3_inst(PureModule& pm, PureInst& in) {
  M3Result r;
  if (!(in.env = m3_NewEnvironment())) return "no memory for a pure instance";
  if (!(in.rt = m3_NewRuntime(in.env, kPureW3Stack, nullptr))) return "no memory for a pure instance";
  if ((r = m3_SetResourceLimit(in.rt, c_m3Limit_MemoryBytes, pm.pages ? (uint64_t)pm.pages << 16 : 1))) return r;
  if ((r = m3_ParseModule(in.env, &in.mod, pm.bytes, pm.len))) return r;
  if ((r = m3_LoadModule(in.rt, in.mod))) {
    in.mod = nullptr;   // (the vendored wasm3 keeps a module whose load failed: m3_FreeRuntime frees it)
    return r;
  }
  if (const char* e = pure_w3_link(in.mod, pm.bytes, pm.len)) return e;
  if ((r = m3_CompileModule(in.mod))) return r;
  in.g_gas = m3_FindGlobal(in.mod, kInjectGasExport);
  in.g_depth = m3_FindGlobal(in.mod, kInjectDepthExport);
  in.g_sp = pm.has_sp ? m3_FindGlobal(in.mod, kInjectSpExport) : nullptr;
  if (!in.g_gas || !in.g_depth || (pm.has_sp && !in.g_sp)) return "the pure copy's globals";
  return nullptr;
}

#if HOD_WASM_AOT
// C4: the pool on the compiled tier: one loaded module, 16 instances; all or nothing
static const char* pure_aot_pool(Mod& m, PureModule& pm) {
  if (!aot_tier_ready(m)) return "";   // (the tier is off: quietly wasm3)
  const char* why = nullptr;
  size_t alen = 0;
  uint64_t key = wi_fnv64(pm.bytes, pm.len);
  pm.aot_bytes = aot_read_key(key, pm.bytes, pm.len, &alen, &why);
  if (!pm.aot_bytes) return why;
  char err[128] = "";
  static char last[160];
  if (!(pm.aot_module = wasm_runtime_load(pm.aot_bytes, (uint32_t)alen, err, sizeof err))) {
    snprintf(last, sizeof last, "%s", err);
    return last;
  }
  for (auto& in : pm.inst) {
    if (!(in.inst = wasm_runtime_instantiate((wasm_module_t)pm.aot_module, kAotStackBytes, 0, err, sizeof err))) {
      snprintf(last, sizeof last, "%s", err);
      return last;
    }
    if (!(in.xenv = wasm_runtime_create_exec_env((wasm_module_inst_t)in.inst, kAotStackBytes))) return "no exec env";
    wasm_runtime_set_user_data((wasm_exec_env_t)in.xenv, nullptr);   // (wm_aot_tramp: a pure instance)
    wasm_global_inst_t gi;
    const char* names[3] = {kInjectGasExport, kInjectDepthExport, kInjectSpExport};
    for (int k = 0; k < (pm.has_sp ? 3 : 2); k++) {
      memset(&gi, 0, sizeof gi);
      if (!wasm_runtime_get_export_global_inst((wasm_module_inst_t)in.inst, names[k], &gi) || !gi.is_mutable ||
          !gi.global_data || gi.kind != (k ? WASM_I32 : WASM_I64))
        return "the pure copy's globals";
      if (k == 0) in.gas = (int64_t*)gi.global_data;
      else if (k == 1) in.depth = (int32_t*)gi.global_data;
      else in.sp = (int32_t*)gi.global_data;
    }
  }
  return nullptr;
}
#endif

// Copies a's raw values into the call's shape for kind k
struct PureOut {
  bool ok;
  double v;
  int64_t gas_left;
  const char* why;
};

static void pure_zero_stack(PureModule& pm, PureInst& in) {
  if (pm.hi <= pm.lo) return;
  uint8_t* base = nullptr;
  size_t size = 0;
#if HOD_WASM_AOT
  if (pm.aot) {
    wasm_memory_inst_t m = wasm_runtime_get_default_memory((wasm_module_inst_t)in.inst);
    if (m) base = (uint8_t*)wasm_memory_get_base_address(m),
           size = (size_t)wasm_memory_get_cur_page_count(m) * wasm_memory_get_bytes_per_page(m);
  } else
#endif
  base = m3_GetMemory(in.mod, &size, 0);
  size_t e = pm.hi < size ? pm.hi : size;   // (the profile keeps hi within the initial memory; clamped anyway)
  if (base && pm.lo < e) memset(base + pm.lo, 0, e - pm.lo);
}

static double pure_as_double(uint8_t t, const void* p) {
  switch (t) {
    case 0x7F: return (double)*(const int32_t*)p;
    case 0x7E: return (double)*(const int64_t*)p;
    case 0x7D: return (double)*(const float*)p;
    default: return *(const double*)p;
  }
}

// One call on one claimed instance
static PureOut pure_run(PureModule& pm, PureInst& in, int fi, const PureKind& k, const PureVal* a) {
  PureOut o{false, 0, 0, nullptr};
#if HOD_WASM_AOT
  if (pm.aot) {
    wasm_function_inst_t f = (wasm_function_inst_t)in.afn[fi];
    wasm_val_t av[8], rv[2];
    for (int i = 0; i < k.np; i++) {
      uint8_t t = k.params[i];
      av[i].kind = t == 0x7F ? WASM_I32 : t == 0x7E ? WASM_I64 : t == 0x7D ? WASM_F32 : WASM_F64;
      if (t == 0x7F) av[i].of.i32 = a[i].i;
      else if (t == 0x7E) av[i].of.i64 = a[i].I;
      else if (t == 0x7D) av[i].of.f32 = a[i].f;
      else av[i].of.f64 = a[i].d;
    }
    wasm_module_inst_t inst = (wasm_module_inst_t)in.inst;
    wasm_exec_env_t env = (wasm_exec_env_t)in.xenv;
    volatile uint8_t here = 0;
    wasm_runtime_set_native_stack_boundary(env, (uint8_t*)&here - kAotNativeBytes);
    wasm_runtime_clear_exception(inst);
    *in.gas = kPureGas, *in.depth = 0;
    if (in.sp) *in.sp = pm.sp_start;
    bool ok = f && wasm_runtime_call_wasm_a(env, f, k.nr, rv, k.np, av);
    o.gas_left = *in.gas;
    if (!ok) {
      o.why = o.gas_left < 0 ? "the gas cap" : "a trap";
      wasm_runtime_clear_exception(inst);
    } else {
      o.ok = true;
      o.v = rv[0].kind == WASM_I32 ? (double)rv[0].of.i32 : rv[0].kind == WASM_I64 ? (double)rv[0].of.i64
          : rv[0].kind == WASM_F32 ? (double)rv[0].of.f32 : rv[0].of.f64;
    }
    pure_zero_stack(pm, in);
    return o;
  }
#endif
  M3TaggedValue tv;
  tv.type = c_m3Type_i64, tv.value.i64 = (uint64_t)kPureGas;
  m3_SetGlobal(in.g_gas, &tv);
  tv.type = c_m3Type_i32, tv.value.i32 = 0;
  m3_SetGlobal(in.g_depth, &tv);
  if (in.g_sp) tv.value.i32 = (uint32_t)pm.sp_start, m3_SetGlobal(in.g_sp, &tv);
  const void* argv[8];
  for (int i = 0; i < k.np; i++) argv[i] = &a[i];
  M3Result r = in.fn[fi] ? m3_Call(in.fn[fi], k.np, argv) : "no function";
  M3TaggedValue g;
  g.type = c_m3Type_i64;
  o.gas_left = m3_GetGlobal(in.g_gas, &g) == m3Err_none ? (int64_t)g.value.i64 : -1;
  if (r) {
    o.why = o.gas_left < 0 ? "the gas cap" : r;
  } else {
    PureVal rv;
    const void* rp[1] = {&rv};
    if (m3_GetResults(in.fn[fi], 1, rp)) o.why = "no result";
    else o.ok = true, o.v = pure_as_double(k.results[0], &rv);
  }
  pure_zero_stack(pm, in);
  return o;
}

// Claims a free instance other than `not` (CAS over the 16; all busy: yield and again)
static int pure_claim(PureModule& pm, uint32_t from, int not_this = -1) {
  for (;;) {
    for (int k = 0; k < kPureInstances; k++) {
      int i = (int)((from + (uint32_t)k) % kPureInstances);
      if (i == not_this) continue;
      uint8_t z = 0;
      if (pm.inst[i].busy.compare_exchange_strong(z, 1, std::memory_order_acquire)) return i;
    }
    SwitchToThread();
  }
}
static void pure_release(PureModule& pm, int i) { pm.inst[i].busy.store(0, std::memory_order_release); }

static void pure_failed(PureSet& ps, PureFn& f, PureFail why, const char* text) {
  uint8_t z = 0;   // (only the first failure: its text written before off and pending say so; a later one changes nothing)
  if (!f.fail.compare_exchange_strong(z, (uint8_t)why)) return;
  snprintf(f.fail_text, sizeof f.fail_text, "%s", text);
  f.off.store(1);
  ps.pending.store(1);
}

// A live call of pure function fi: true with *out (clamped to the kind's range), false: the caller uses the default
static bool pure_call(PureSet& ps, int fi, const PureVal* a, double* out, bool debug) {
  PureFn& f = ps.fn[fi];
  if (f.off.load(std::memory_order_relaxed) || f.module < 0) return false;
  ULONG_PTR slo = 0, shi = 0;
  GetCurrentThreadStackLimits(&slo, &shi);
  volatile char here = 0;
  if (!slo || (ULONG_PTR)&here - slo < (192u << 10)) return false;   // (headroom: the default, not a failure)
  PureModule& pm = ps.mod[f.module];
  const PureKind& k = *f.d.kind;
  uint64_t n = f.calls.fetch_add(1, std::memory_order_relaxed);
  int i = pure_claim(pm, (uint32_t)n);
  PureOut o = pure_run(pm, pm.inst[i], fi, k, a);
  pure_release(pm, i);
  if (o.ok && debug && n % 64 == 63) {   // (the pure check: another instance, the same bits; one held at a time)
    int j = pure_claim(pm, (uint32_t)n + 1, i);
    PureOut o2 = pure_run(pm, pm.inst[j], fi, k, a);
    pure_release(pm, j);
    if (!o2.ok || memcmp(&o.v, &o2.v, sizeof o.v)) {
      pure_failed(ps, f, PF_CHECK, "the pure check found two answers for the same arguments");
      return false;
    }
  }
  if (!o.ok) {
    pure_failed(ps, f, o.gas_left < 0 ? PF_GAS : PF_TRAP, o.why ? o.why : "a trap");
    return false;
  }
  if (!std::isfinite(o.v)) {
    pure_failed(ps, f, PF_NAN, "a NaN or infinite answer");
    return false;
  }
  if (debug && o.gas_left < kPureGas / 4) {
    uint8_t z = 0;
    if (f.warned.compare_exchange_strong(z, 1)) ps.pending.store(1);
  }
  *out = o.v < k.lo ? k.lo : o.v > k.hi ? k.hi : o.v;
  return true;
}

// The drain point (ev_drain, under the mod's lock): a failure turns the mod off; warnings are logged
static void pure_drain(Mod& m, PureSet& ps) {
  if (!ps.pending.exchange(0)) return;
  for (int i = 0; i < ps.nfn; i++) {
    PureFn& f = ps.fn[i];
    uint8_t w = 1;
    if (f.warned.compare_exchange_strong(w, 2))
      mod_log(m, "pure function %s: a call used over 75%% of its gas cap (%lld units)", f.d.id, (long long)kPureGas);
    if (f.fail.load() && f.off.load() == 1) {
      f.off.store(2);   // (logged)
      mod_log(m, "pure function %s (%s): %s", f.d.id, f.d.kind->name, f.fail_text);
      if (!m.off.exchange(true)) mod_log_must(m, "turned off for the rest of this start: pure function %s failed", f.d.id);
    }
  }
}

// P3: a baked kind's table, at load (instance 0, synchronously): every input of the kind's domain
static bool pure_bake(PureSet& ps, int fi, char* why, size_t whyn) {
  PureFn& f = ps.fn[fi];
  const PureKind& k = *f.d.kind;
  uint64_t total = 1;
  for (int d = 0; d < k.nd; d++) total *= (uint64_t)(k.dhi[d] - k.dlo[d] + 1);
  if (!k.nd || total > kPureMaxBake) return snprintf(why, whyn, "kind %s: no bakeable domain", k.name), false;
  if (!(f.table = (double*)malloc((size_t)total * sizeof(double)))) return snprintf(why, whyn, "no memory to bake"), false;
  f.ntable = (uint32_t)total;
  PureModule& pm = ps.mod[f.module];
  for (uint32_t x = 0; x < total; x++) {
    PureVal a[8];
    uint32_t r = x;
    for (int d = k.nd - 1; d >= 0; d--) {   // (the first dimension varies slowest)
      uint32_t span = (uint32_t)(k.dhi[d] - k.dlo[d] + 1);
      a[d].I = 0;
      a[d].i = k.dlo[d] + (int32_t)(r % span);
      r /= span;
    }
    for (int p = k.nd; p < k.np; p++) a[p].d = 1.0;   // (an f64 scale after the dimensions: baked at 1)
    PureOut o = pure_run(pm, pm.inst[0], fi, k, a);
    if (!o.ok || !std::isfinite(o.v))
      return snprintf(why, whyn, "pure function %s: baking failed at input %u: %s", f.d.id, x,
                      o.ok ? "a NaN or infinite answer" : o.why ? o.why : "a trap"), false;
    f.table[x] = o.v < k.lo ? k.lo : o.v > k.hi ? k.hi : o.v;
  }
  return true;
}
// A baked answer (idx: one per dimension); false outside the domain or when off
static bool pure_baked(const PureFn& f, const int32_t* idx, double* out) {
  if (!f.table || f.off.load(std::memory_order_relaxed)) return false;
  const PureKind& k = *f.d.kind;
  uint32_t x = 0;
  for (int d = 0; d < k.nd; d++) {
    if (idx[d] < k.dlo[d] || idx[d] > k.dhi[d]) return false;
    x = x * (uint32_t)(k.dhi[d] - k.dlo[d] + 1) + (uint32_t)(idx[d] - k.dlo[d]);
  }
  *out = f.table[x];
  return true;
}

// Script bytes by id, for pure_load (the mod's loaded WASM scripts)
struct PureScript {
  const char* id;
  const uint8_t* bytes;
  uint32_t len;
  bool may_compile;   // no nocompile line
};

// At load (the loader, under the mod's lock, after the scripts loaded): the pools, the profile checks, the bakes.
// false with *why: the mod is refused.
static bool pure_load(Mod& m, PureSet& ps, const PureDecl* decls, int n, const PureScript* scripts, int nscripts,
                      bool test_kinds, char* why, size_t whyn) {
  ps.owner = &m;
  ps.fn = new (std::nothrow) PureFn[(size_t)n];
  ps.mod = new (std::nothrow) PureModule[(size_t)n];
  if (!ps.fn || !ps.mod) return snprintf(why, whyn, "no memory for its pure functions"), false;
  for (int i = 0; i < n; i++) {
    const PureDecl& d = decls[i];
    if (!d.kind || (!d.kind->available && !test_kinds))
      return snprintf(why, whyn, "pure function %s: kind %s is %s", d.id, d.kind ? d.kind->name : "?",
                      d.kind ? d.kind->site : "unknown"), false;
    const PureScript* sc = nullptr;
    for (int s = 0; s < nscripts; s++)
      if (!strcmp(scripts[s].id, d.script)) sc = &scripts[s];
    if (!sc) return snprintf(why, whyn, "pure function %s: no wasm script %s", d.id, d.script), false;
    char w[160];
    if (!wasm_pure_check(sc->bytes, sc->len, d.exp, *d.kind, w, sizeof w))
      return snprintf(why, whyn, "pure function %s: %s", d.id, w), false;
    int mi = -1;
    for (int k = 0; k < ps.nmod; k++)
      if (!strcmp(ps.mod[k].script, d.script)) mi = k;
    if (mi < 0) {   // (a new pool: the pure copy, its facts, 16 instances)
      mi = ps.nmod++;
      PureModule& pm = ps.mod[mi];
      for (auto& in : pm.inst) {
        in.fn = (IM3Function*)calloc((size_t)n, sizeof(IM3Function));
        bool room = in.fn != nullptr;
#if HOD_WASM_AOT
        room = (in.afn = (void**)calloc((size_t)n, sizeof(void*))) && room;
#endif
        if (!room) return snprintf(why, whyn, "no memory for its pure functions"), false;
      }
      snprintf(pm.script, sizeof pm.script, "%s", d.script);
      const char* e = nullptr;
      if (!(pm.bytes = wasm_inject_pure(sc->bytes, sc->len, &pm.len, &e)))
        return snprintf(why, whyn, "pure function %s: %s", d.id, e), false;
      if ((e = pure_facts(pm))) return snprintf(why, whyn, "pure function %s: %s", d.id, e), false;
      size_t need = (size_t)kPureInstances * ((size_t)pm.pages << 16);
      size_t total = m.mem.total.fetch_add(need);
      pm.booked = need;
      if (total + need > m.mem.cap)
        return snprintf(why, whyn, "pure function %s: too little of the mod's 16 MB left for 16 instances", d.id), false;
#if HOD_WASM_AOT
      if (sc->may_compile) {
        const char* ae = pure_aot_pool(m, pm);
        if (!ae) {
          pm.aot = true;
        } else {
          if (*ae) mod_log(m, "AOT (pure pool %s): %s; runs on wasm3", pm.script, ae);
          for (auto& in : pm.inst) pure_inst_free(pm, in);
          if (pm.aot_module) wasm_runtime_unload((wasm_module_t)pm.aot_module);
          free(pm.aot_bytes);
          pm.aot_module = nullptr, pm.aot_bytes = nullptr;
        }
      }
      if (pm.aot) mod_log(m, "AOT: pure pool %s on the compiled tier (16 instances)", pm.script);
#endif
      for (int k = 0; !pm.aot && k < kPureInstances; k++)
        if ((e = pure_w3_inst(pm, pm.inst[k])))
          return snprintf(why, whyn, "pure function %s: instance %d: %s", d.id, k, e), false;
    }
    int fi = ps.nfn++;
    PureFn& f = ps.fn[fi];
    f.d = d;
    PureModule& pm = ps.mod[mi];
    for (auto& in : pm.inst) {
#if HOD_WASM_AOT
      if (pm.aot) {
        if (!(in.afn[fi] = wasm_runtime_lookup_function((wasm_module_inst_t)in.inst, d.exp)))
          return snprintf(why, whyn, "pure function %s: no export %s on the compiled tier", d.id, d.exp), false;
        continue;
      }
#endif
      if (m3_FindFunction(&in.fn[fi], in.rt, d.exp))
        return snprintf(why, whyn, "pure function %s: no export %s", d.id, d.exp), false;
    }
    f.module = mi;
    if (d.kind->bake && !pure_bake(ps, fi, why, whyn)) return false;
    if (d.kind == kPureDamage) g_pure_damage.fetch_add(1);
    if (d.kind == kPureCurve) g_pure_curve.fetch_add(1), f.counted = true;   // (only once its table is baked)
    if (d.kind == kPureHit) g_pure_hit.fetch_add(1), f.counted = true;
  }
  return true;
}

}  // namespace bh
