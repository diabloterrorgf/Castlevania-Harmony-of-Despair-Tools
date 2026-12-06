// C2 (dev AOT tier): the stops and traps that fail a mod closed, on whichever tier runs the module, and a checksum
// both tiers must agree on (the same algorithm in native C is the golden value). Built twice: build_aottest.cmd
// (wasm3) and build_aot.cmd aottest (-DHOD_WASM_AOT=1); run_aot.sh aottest runs both, the AOT one without and with
// HOD_WASM_AOT_DIR. With the flag and a made .aot it also checks the module really runs compiled, and that a
// tampered .aot (one byte flipped, its .fnv kept) falls back to wasm3 with the same results.
#include <windows.h>
#include <cstdio>
#include <string>
#include <vector>
#include "../../../../tools/hodproxy/behaviour/bh_thread.h"
#include "../../../../tools/hodproxy/behaviour/bh_loader.h"

using namespace bh;
static int g_fail = 0, g_ok = 0;
#define CHECK(c, what)                                \
  do {                                                \
    if (c) {                                          \
      g_ok++;                                         \
    } else {                                          \
      g_fail++;                                       \
      printf("FAIL %s (line %d)\n", what, __LINE__); \
    }                                                 \
  } while (0)

static std::string g_log;
static void sink(const char* line) {
  g_log += line;
  g_log += "\n";
}
static std::vector<uint8_t> g_mod;

static int32_t g_gold1, g_gold2;   // sum(20000) on a fresh module, then sum(3000) on the same memory
static int32_t golden_sum(int n, bool fresh) {   // aotmod.c sum(), natively (its buffer persists like the module's)
  static unsigned buf[4096];
  if (fresh) memset(buf, 0, sizeof buf);
  unsigned x = 12345u;
  double f = 0.5;
  for (int i = 0; i < n; i++) {
    x = x * 1103515245u + 12345u;
    x ^= x >> 13;
    buf[i & 4095] = x;
    f = f * 0.999 + (double)(x & 1023) * 0.001;
  }
  for (int i = 1; i < 64; i++) {
    unsigned v = buf[i];
    int j = i - 1;
    while (j >= 0 && buf[j] > v) buf[j + 1] = buf[j], j--;
    buf[j + 1] = v;
  }
  unsigned s = 0;
  for (int i = 0; i < 4096; i++) s += buf[i] * (unsigned)(i + 1);
  return (int32_t)(s ^ (unsigned)(f * 1000.0));
}

struct M {
  Mod mod;
  WasmMod* wm;
};
static M* load() {
  M* m = new M();
  mod_init(m->mod, "t", 0, sink);
  g_log.clear();
  m->wm = wm_load(&m->mod, g_mod.data(), (uint32_t)g_mod.size(), api_link_wasm, nullptr);
  return m;
}
static void drop(M* m) {
  wm_close(m->wm);
  delete m;
}
static bool compiled(M* m) {
#if HOD_WASM_AOT
  return m->wm && m->wm->aot_inst;
#else
  (void)m;
  return false;
#endif
}
// calls fn(args) at the handler budget; *out its i32 result
static WasmCallResult call(M* m, const char* fn, std::vector<int32_t> a, int32_t* out) {
  const void* av[4];
  for (size_t i = 0; i < a.size(); i++) av[i] = &a[i];
  IM3Function f = nullptr;
  WasmCallResult r = wm_call(m->wm, fn, (uint32_t)a.size(), av, kWasmHandlerUnits, 200, &f);
  if (r == WCALL_OK && out) {
    const void* rv[1] = {out};
    wm_get_results(m->wm, f, 1, rv);
  }
  return r;
}

static void run_all(const char* tag, bool expect_compiled) {
  char w[160];
  // the checksum, twice (the second entry: a fresh gas budget, the same memory)
  {
    M* m = load();
    CHECK(m->wm && !m->mod.off.load(), "loads");
    snprintf(w, sizeof w, "%s: runs on the %s tier", tag, expect_compiled ? "compiled" : "wasm3");
    CHECK(compiled(m) == expect_compiled, w);
    int32_t v = 0, v2 = 0;
    snprintf(w, sizeof w, "%s: sum(20000) is the golden value", tag);
    WasmCallResult r0 = call(m, "sum", {20000}, &v);
    if (getenv("AOT_DBG")) printf("  (sum r=%d v=%d golden=%d log: %s)\n", (int)r0, v, g_gold1, g_log.c_str());
    CHECK(r0 == WCALL_OK && v == g_gold1, w);
    snprintf(w, sizeof w, "%s: sum(3000) again, golden", tag);
    CHECK(call(m, "sum", {3000}, &v2) == WCALL_OK && v2 == g_gold2, w);
    drop(m);
  }
  struct Stop {
    const char* fn;
    std::vector<int32_t> a;
    const char* logged;   // in the mod's log
  } stops[] = {{"spin", {1}, "gas budget spent"},
               {"oob", {}, ""},
               {"deep", {1000000}, ""},
               {"deep2", {10000000, 3}, ""},
               {"log_bad", {}, ""},
               {"host_spin", {}, "gas budget spent"},
               {"div0", {0}, ""}};
  for (auto& s : stops) {
    M* m = load();
    int32_t v = 0;
    WasmCallResult r = call(m, s.fn, s.a, &v);
    snprintf(w, sizeof w, "%s: %s fails the mod closed", tag, s.fn);
    CHECK(r == WCALL_FATAL && m->mod.off.load() && g_log.find("turned off for the rest of this start") != std::string::npos, w);
    if (s.logged[0]) {
      snprintf(w, sizeof w, "%s: %s logs \"%s\"", tag, s.fn, s.logged);
      CHECK(g_log.find(s.logged) != std::string::npos, w);
    }
    snprintf(w, sizeof w, "%s: %s, then the mod takes no more entries", tag, s.fn);
    CHECK(call(m, "sum", {10}, &v) == WCALL_DECLARED, w);
    if (getenv("AOT_DBG")) printf("  (%s log: %s)\n", s.fn, g_log.c_str());
    drop(m);
  }
}

int main() {
  setvbuf(stdout, nullptr, _IONBF, 0);
  thread_init();
  if (!clock_calibrate()) return 2;
  g_gold1 = golden_sum(20000, true);
  g_gold2 = golden_sum(3000, false);
  FILE* f = fopen("out\\aotmod.wasm", "rb");
  if (!f) {
    printf("no out\\aotmod.wasm (run from tools\\hodproxy\\tests\\harness)\n");
    return 1;
  }
  uint8_t tmp[65536];
  size_t n = fread(tmp, 1, sizeof tmp, f);
  fclose(f);
  g_mod.assign(tmp, tmp + n);
  char dir[MAX_PATH] = "";
  GetEnvironmentVariableA("HOD_WASM_AOT_DIR", dir, MAX_PATH);
  bool have_aot = false;
#if HOD_WASM_AOT
  std::string aot;
  if (dir[0]) {
    uint32_t pl = 0;
    const char* why = nullptr;
    uint8_t* p = wasm_inject_gas(g_mod.data(), (uint32_t)g_mod.size(), &pl, &why);
    char k[24];
    snprintf(k, sizeof k, "%016llx", (unsigned long long)wi_fnv64(p, pl));
    free(p);
    aot = std::string(dir) + "\\" + k + ".aot";
    have_aot = GetFileAttributesA(aot.c_str()) != INVALID_FILE_ATTRIBUTES;
  }
#endif
  {   // boot's self-check first: a module loaded with no import binder must not turn the tier off (review r1)
    static const uint8_t kEmpty[8] = {0x00, 0x61, 0x73, 0x6D, 0x01, 0x00, 0x00, 0x00};
    Mod sm;
    mod_init(sm, "selfcheck", 0, sink);
    WasmMod* w0 = wm_load(&sm, kEmpty, sizeof kEmpty, nullptr, nullptr);
    CHECK(w0 && !sm.off.load(), "a binder-less module (the self-check) loads");
    wm_close(w0);
  }
  run_all(have_aot ? "compiled" : "wasm3", have_aot);
#if HOD_WASM_AOT
  if (have_aot) {   // compile never (a nocompile line, §13): wasm3 although the .aot is there, logged once
    M* m = new M();
    mod_init(m->mod, "t", 0, sink);
    g_log.clear();
    m->wm = wm_load(&m->mod, g_mod.data(), (uint32_t)g_mod.size(), api_link_wasm, nullptr, false);
    int32_t v = 0;
    CHECK(m->wm && !compiled(m) && g_log.find("compile never") != std::string::npos &&
              g_log.find("compiled tier") == std::string::npos,
          "compile never: wasm3 with a matching .aot there, logged");
    CHECK(call(m, "sum", {20000}, &v) == WCALL_OK && v == g_gold1, "compile never: sum(20000) golden on wasm3");
    drop(m);
  }
  if (have_aot) {   // a tampered .aot: wasm3, the same results, one log line
    FILE* a = fopen(aot.c_str(), "r+b");
    int c = 0;
    if (a) fseek(a, 200, SEEK_SET), c = fgetc(a), fseek(a, 200, SEEK_SET), fputc(c ^ 0x5A, a), fclose(a);
    M* m = load();
    CHECK(m->wm && !compiled(m) && g_log.find("doesn't match its .fnv") != std::string::npos,
          "tampered .aot: wasm3, logged");
    drop(m);
    run_all("tampered", false);
    if ((a = fopen(aot.c_str(), "r+b"))) fseek(a, 200, SEEK_SET), fputc(c, a), fclose(a);
  }
#endif
  printf("%d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
