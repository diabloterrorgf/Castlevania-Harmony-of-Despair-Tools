// bh_wasm_aot.h: the compiled (AOT) tier (WASM_LOADTIME_COMPILE.md C2/C3), WAMR 2.4.6's AOT runtime behind two flags:
//   - compile time: HOD_WASM_AOT=1 (tools\hodproxy\build.cmd, so the release proxy has it; the dev build
//     work\behaviour_dev\build_proxy_aot.cmd);
//   - run time: HOD_WASM_AOT_DIR, a folder of .aot files (the Mod Loader's aotcache, hodlib\aotcache.py; in dev
//     wamr\make_aot.py). Unset, or a path too long for its buffer (logged once): wasm3 only.
// wasm3 stays the default and the fallback. A module still goes through wasm3 as before (precheck, parse, link with
// the same import binder, compile: the same validator, and the handlers' signature checks read wasm3's types). Then,
// with the run-time flag, the module's gas copy (bh_wasminject.h) is keyed (FNV-1a 64); when
// HOD_WASM_AOT_DIR\<key>.aot exists and its FNV-1a 64 matches <key>.aot.fnv, WAMR loads and instantiates it, and
// every later entry of the module runs there. Any failure leaves the module on wasm3, with one log line.
//   - imports: every hod.* import is the same wasm3 raw function. One WAMR raw native (wm_aot_tramp) per import name,
//     its attachment the wasm3 body; it lays WAMR's arguments out as wasm3's stack ([return slot] then one 64-bit
//     slot per argument) and calls the body with the module's wasm3 runtime (so m3_GetUserData, the tables and the
//     functions' types answer as on wasm3) and WAMR's memory base; a trap string becomes WAMR's exception, and
//     m3ApiCheckMem reads the AOT memory's size (bh_wasm_mem_size);
//   - gas: the injected `__hod_gas` global (set to the entry's units before a call, host work subtracted from it);
//     the time guard runs at host calls only (the gas ends every loop);
//   - memory: memory.grow's ceiling moves with the mod's 16 MB as on wasm3 (hod_aot_mem_cap);
//   - stack: WAMR's software native-stack check, its boundary 128 KB below the entry (the engine already asks for
//     256 KB of headroom), so host calls from the deepest frame keep 128 KB;
//   - threads: one exec_env per module, used under the mod's lock by whichever worker holds it (W2: no TLS).
// Dev only: the wasm3 copy's memory stays allocated beside the AOT one (not booked twice: the AOT size is booked).
#pragma once
#if HOD_WASM_AOT

namespace bh {

static const uint32_t kAotStackBytes = 64u << 10;        // WAMR's exec_env stack (AOT frames live on the native stack)
static const size_t kAotNativeBytes = 128u << 10;        // native stack the AOT code may use per entry
static const size_t kAotMaxBytes = 16u << 20;            // a dev .aot file

struct AotImp {
  M3RawCall fn;
  uint8_t nargs;
  bool ret;
};
typedef char AotSig[40];   // (a signature as WAMR writes it: wm_aot_sig refuses a longer one)
// One entry per import of g_wasm_imps, made once by wm_aot_init_locked and kept: WAMR holds pointers into them
static AotImp* g_aot_imps;
static NativeSymbol* g_aot_syms;
static AotSig* g_aot_sigs;
static SRWLOCK g_aot_lock = SRWLOCK_INIT;
static int g_aot_state;   // 0 not tried, 1 ready, -1 failed (under g_aot_lock)
static wchar_t g_aot_dir[1100];

static size_t bh_wasm_mem_size(IM3Runtime rt, const void* mem) {
  WasmMod* wm = (WasmMod*)m3_GetUserData(rt);
  if (wm && wm->aot_inst) {
    wasm_memory_inst_t m = wasm_runtime_get_default_memory((wasm_module_inst_t)wm->aot_inst);
    return m ? (size_t)wasm_memory_get_cur_page_count(m) * wasm_memory_get_bytes_per_page(m) : 0;
  }
  return m3_GetMemorySizeAt(mem);
}

// One hod.* import on WAMR: wasm3's stack layout, the wasm3 body, its trap as WAMR's exception
static void wm_aot_tramp(wasm_exec_env_t env, uint64_t* args) {
  const AotImp* d = (const AotImp*)wasm_runtime_get_function_attachment(env);
  WasmMod* wm = (WasmMod*)wasm_runtime_get_user_data(env);
  wasm_module_inst_t inst = wasm_runtime_get_module_inst(env);
  if (!wm) {   // (a pure instance, bh_pure.h: the profile keeps it from any import; never a host call)
    wasm_runtime_set_exception(inst, "pure: an import");
    return;
  }
  uint64_t sp[1 + 64];
  uint32_t k = 0;
  if (d->ret) sp[k++] = 0;
  for (uint32_t i = 0; i < d->nargs; i++) sp[k++] = args[i];
  wasm_memory_inst_t m = wasm_runtime_get_default_memory(inst);
  void* base = m ? wasm_memory_get_base_address(m) : nullptr;
  const void* r = d->fn(wm->rt, nullptr, sp, base);
  if (r) {
    wm->aot_trap = (const char*)r;
    wasm_runtime_set_exception(inst, (const char*)r);
    return;
  }
  if (d->ret) args[0] = sp[0];
}

// wasm3's "i(i*F)" as WAMR's "(iiF)i" ('*' stays a plain i32: the bodies check their own pointers)
static bool wm_aot_sig(const char* s, char* out, size_t cap, uint8_t* nargs, bool* ret) {
  size_t n = strlen(s);
  if (n < 3 || s[1] != '(' || s[n - 1] != ')' || n + 2 > cap) return false;
  size_t k = 0;
  out[k++] = '(';
  for (size_t i = 2; i + 1 < n; i++) out[k++] = s[i] == '*' ? 'i' : s[i];
  out[k++] = ')';
  *ret = s[0] != 'v';
  if (*ret) out[k++] = s[0];
  out[k] = 0;
  *nargs = (uint8_t)(n - 3);
  return n - 3 <= 64;
}

// The runtime, once per process (under g_aot_lock): WAMR with the system allocator and the hod.* imports
static bool wm_aot_init_locked() {
  if (g_aot_state) return g_aot_state > 0;
  if (!g_wasm_imps) return false;   // (no import table published yet: not a failure, try again at the next load)
  g_aot_state = -1;
  if (g_wasm_nimps <= 0) return false;
  g_aot_imps = (AotImp*)calloc((size_t)g_wasm_nimps, sizeof *g_aot_imps);
  g_aot_syms = (NativeSymbol*)calloc((size_t)g_wasm_nimps, sizeof *g_aot_syms);
  g_aot_sigs = (AotSig*)calloc((size_t)g_wasm_nimps, sizeof *g_aot_sigs);
  if (!g_aot_imps || !g_aot_syms || !g_aot_sigs) return false;
  for (int i = 0; i < g_wasm_nimps; i++) {
    AotImp& a = g_aot_imps[i];
    a.fn = g_wasm_imps[i].fn;
    if (!wm_aot_sig(g_wasm_imps[i].sig, g_aot_sigs[i], sizeof g_aot_sigs[i], &a.nargs, &a.ret)) return false;
    g_aot_syms[i].symbol = g_wasm_imps[i].name;
    g_aot_syms[i].func_ptr = (void*)&wm_aot_tramp;
    g_aot_syms[i].signature = g_aot_sigs[i];
    g_aot_syms[i].attachment = &a;
  }
  RuntimeInitArgs args;
  memset(&args, 0, sizeof args);
  args.mem_alloc_type = Alloc_With_System_Allocator;
  if (!wasm_runtime_full_init(&args)) return false;
  if (!wasm_runtime_register_natives_raw("hod", g_aot_syms, (uint32_t)g_wasm_nimps)) return false;
  g_aot_state = 1;
  return true;
}

static uint8_t* wm_aot_read(const wchar_t* path, size_t cap, size_t* len) {
  HANDLE h = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
  if (h == INVALID_HANDLE_VALUE) return nullptr;
  LARGE_INTEGER sz;
  uint8_t* buf = nullptr;
  if (GetFileSizeEx(h, &sz) && sz.QuadPart > 0 && (uint64_t)sz.QuadPart <= cap && (buf = (uint8_t*)malloc((size_t)sz.QuadPart + 1))) {
    size_t got = 0;
    DWORD n = 0;
    while (got < (size_t)sz.QuadPart && ReadFile(h, buf + got, (DWORD)((size_t)sz.QuadPart - got), &n, nullptr) && n) got += n;
    if (got != (size_t)sz.QuadPart) free(buf), buf = nullptr;
    else *len = got, buf[got] = 0;
  }
  CloseHandle(h);
  return buf;
}

static void wm_aot_release(WasmMod* wm) {
  if (wm->aot_env) wasm_runtime_destroy_exec_env((wasm_exec_env_t)wm->aot_env);
  if (wm->aot_inst) wasm_runtime_deinstantiate((wasm_module_inst_t)wm->aot_inst);
  if (wm->aot_module) wasm_runtime_unload((wasm_module_t)wm->aot_module);
  free(wm->aot_bytes);
  free(wm->aot_fns);
  wm->aot_env = wm->aot_inst = wm->aot_module = nullptr;
  wm->aot_bytes = nullptr, wm->aot_fns = nullptr, wm->aot_gas = nullptr;
}

// The tier is on: the run-time flag read once (logged to m when it is too long), the runtime started
static bool aot_tier_ready(Mod& m) {
  AcquireSRWLockExclusive(&g_aot_lock);
  if (!g_aot_dir[0] && g_aot_state == 0) {
    DWORD n = GetEnvironmentVariableW(L"HOD_WASM_AOT_DIR", g_aot_dir, _countof(g_aot_dir));
    if (n >= _countof(g_aot_dir) - 40)   // (its files' names need 40 more characters: the tier off, said once)
      mod_log(m, "AOT: HOD_WASM_AOT_DIR is %lu characters, longer than %d: the compiled tier is off, mods run on "
              "wasm3", (unsigned long)n, (int)_countof(g_aot_dir) - 41);
    if (!n || n >= _countof(g_aot_dir) - 40) g_aot_dir[0] = 0;
    if (!g_aot_dir[0]) g_aot_state = -1;   // (no flag: never again)
  }
  bool ready = g_aot_dir[0] && wm_aot_init_locked();
  ReleaseSRWLockExclusive(&g_aot_lock);
  return ready;
}

// HOD_WASM_AOT_DIR\<key>.aot when <key>.aot.fnv matches it: malloc'd bytes (*alen), or null with *why. No .aot yet:
// the injected copy (prepped) goes beside it as <key>.wasm, for wamr\make_aot.py.
static uint8_t* aot_read_key(uint64_t key, const uint8_t* prepped, uint32_t plen, size_t* alen, const char** why) {
  wchar_t path[1300], hpath[1300];
  _snwprintf_s(path, _countof(path), _TRUNCATE, L"%s\\%016llx.aot", g_aot_dir, (unsigned long long)key);
  _snwprintf_s(hpath, _countof(hpath), _TRUNCATE, L"%s\\%016llx.aot.fnv", g_aot_dir, (unsigned long long)key);
  size_t hlen = 0;
  *alen = 0;
  uint8_t* hs = wm_aot_read(hpath, 64, &hlen);
  uint8_t* aot = hs ? wm_aot_read(path, kAotMaxBytes, alen) : nullptr;
  if (!aot) {
    wchar_t wpath[1300];
    _snwprintf_s(wpath, _countof(wpath), _TRUNCATE, L"%s\\%016llx.wasm", g_aot_dir, (unsigned long long)key);
    HANDLE h = CreateFileW(wpath, GENERIC_WRITE, 0, nullptr, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h != INVALID_HANDLE_VALUE) {
      DWORD n = 0;
      bool ok = WriteFile(h, prepped, plen, &n, nullptr) && n == plen;
      CloseHandle(h);
      if (!ok) DeleteFileW(wpath);
    }
  }
  char want[24];
  snprintf(want, sizeof want, "%016llx", aot ? (unsigned long long)wi_fnv64(aot, *alen) : 0ull);
  if (!hs || !aot) *why = "no .aot for this module";
  else if (hlen < 16 || memcmp(hs, want, 16)) *why = "the .aot doesn't match its .fnv";
  free(hs);
  if (*why) free(aot), aot = nullptr;
  return aot;
}

// After wasm3 loaded the module: moves it to its dev .aot when the run-time flag names one that matches (else
// nothing changes). Run under the mod's lock at load, before hod_init.
static void wm_aot_attach(WasmMod* wm, const uint8_t* bytes, uint32_t len) {
  if (!aot_tier_ready(*wm->mod)) return;
  const char* why = nullptr;
  uint32_t plen = 0;
  uint8_t* prepped = wasm_inject_gas(bytes, len, &plen, &why);
  if (!prepped) {
    mod_log(*wm->mod, "AOT: %s; runs on wasm3", why);
    return;
  }
  uint64_t key = wi_fnv64(prepped, plen);
  size_t alen = 0;
  wm->aot_bytes = aot_read_key(key, prepped, plen, &alen, &why);
  free(prepped);
  char err[128] = "";
  if (!why && !(wm->aot_module = wasm_runtime_load(wm->aot_bytes, (uint32_t)alen, err, sizeof err))) why = err;
  if (!why && !(wm->aot_inst = wasm_runtime_instantiate((wasm_module_t)wm->aot_module, kAotStackBytes, 0, err, sizeof err)))
    why = err;
  if (!why && !(wm->aot_env = wasm_runtime_create_exec_env((wasm_module_inst_t)wm->aot_inst, kAotStackBytes)))
    why = "no exec env";
  if (!why) {
    wasm_global_inst_t gi;
    memset(&gi, 0, sizeof gi);
    if (!wasm_runtime_get_export_global_inst((wasm_module_inst_t)wm->aot_inst, kInjectGasExport, &gi) ||
        gi.kind != WASM_I64 || !gi.is_mutable || !gi.global_data)
      why = "no __hod_gas global";
    else
      wm->aot_gas = (int64_t*)gi.global_data;
  }
  if (!why) {
    wm->aot_nfns = hod_m3_func_count(wm->module);
    if (!(wm->aot_fns = (void**)calloc(wm->aot_nfns ? wm->aot_nfns : 1, sizeof(void*)))) why = "no memory";
  }
  if (!why) {
    wasm_memory_inst_t m = wasm_runtime_get_default_memory((wasm_module_inst_t)wm->aot_inst);
    wm->aot_cap0 = m ? (uint32_t)wasm_memory_get_max_page_count(m) : 0;
    wasm_runtime_set_user_data((wasm_exec_env_t)wm->aot_env, wm);
  }
  if (why) {
    mod_log(*wm->mod, "AOT: %s (key %016llx); runs on wasm3", why, (unsigned long long)key);
    fprintf(stderr, "[aot] %016llx: %s; runs on wasm3\n", (unsigned long long)key, why);   // (dev: the tests' view)
    wm_aot_release(wm);
    return;
  }
  mod_log(*wm->mod, "AOT: compiled tier (key %016llx)", (unsigned long long)key);
  fprintf(stderr, "[aot] %016llx: compiled tier\n", (unsigned long long)key);
}

static wasm_function_inst_t wm_aot_fn(WasmMod* wm, IM3Function f) {
  uint32_t i = hod_m3_func_index(f);
  if (i >= wm->aot_nfns) return nullptr;
  if (!wm->aot_fns[i]) wm->aot_fns[i] = hod_aot_func((wasm_module_inst_t)wm->aot_inst, i);
  return (wasm_function_inst_t)wm->aot_fns[i];
}

// One entry on the AOT tier: m3_Call's contract (argv: pointers to the values; a trap string or null)
static M3Result wm_aot_call(WasmMod* wm, IM3Function f, uint32_t argc, const void* argv[], uint64_t units) {
  wasm_function_inst_t fn = wm_aot_fn(wm, f);
  if (!fn) return "AOT: no such function";
  wasm_val_t a[16], res[1];
  if (argc > 16 || argc != m3_GetArgCount(f) || m3_GetRetCount(f) > 1) return "AOT: unsupported signature";
  for (uint32_t i = 0; i < argc; i++) {
    switch (m3_GetArgType(f, i)) {
      case c_m3Type_i32: a[i].kind = WASM_I32, a[i].of.i32 = *(const int32_t*)argv[i]; break;
      case c_m3Type_i64: a[i].kind = WASM_I64, a[i].of.i64 = *(const int64_t*)argv[i]; break;
      case c_m3Type_f32: a[i].kind = WASM_F32, a[i].of.f32 = *(const float*)argv[i]; break;
      case c_m3Type_f64: a[i].kind = WASM_F64, a[i].of.f64 = *(const double*)argv[i]; break;
      default: return "AOT: unsupported argument type";
    }
  }
  uint32_t nres = m3_GetRetCount(f);
  wasm_module_inst_t inst = (wasm_module_inst_t)wm->aot_inst;
  wasm_exec_env_t env = (wasm_exec_env_t)wm->aot_env;
  volatile uint8_t here = 0;
  wasm_runtime_set_native_stack_boundary(env, (uint8_t*)&here - kAotNativeBytes);
  wasm_runtime_clear_exception(inst);
  *wm->aot_gas = (int64_t)(units < (uint64_t)INT64_MAX ? units : (uint64_t)INT64_MAX);
  wm->aot_trap = nullptr;
  wm->aot_has_ret = false;
  bool ok = wasm_runtime_call_wasm_a(env, fn, nres, res, argc, a);
  if (!ok) {
    if (wm->aot_trap) return wm->aot_trap;   // (a host function's trap: gas, time, or its own)
    if (*wm->aot_gas < 0) return m3Err_trapOutOfGas;
    const char* e = wasm_runtime_get_exception(inst);
    snprintf(wm->aot_err, sizeof wm->aot_err, "%s", e && *e ? e : "AOT trap");
    return wm->aot_err;
  }
  if (nres) {
    wm->aot_has_ret = true;
    switch (res[0].kind) {
      case WASM_I32: wm->aot_ret = (uint64_t)(uint32_t)res[0].of.i32; break;
      case WASM_I64: wm->aot_ret = (uint64_t)res[0].of.i64; break;
      case WASM_F32: memcpy(&wm->aot_ret, &res[0].of.f32, 4); break;
      case WASM_F64: memcpy(&wm->aot_ret, &res[0].of.f64, 8); break;
      default: wm->aot_has_ret = false;
    }
  }
  return m3Err_none;
}

}  // namespace bh

#endif  // HOD_WASM_AOT
