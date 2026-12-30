// Stage P and C4 (WASM_LOADTIME_COMPILE.md §14): pure functions (bh_pure.h, bh_wasmpure.h). Built twice:
// build_pure.cmd (wasm3) and build_aot.cmd pure (-DHOD_WASM_AOT=1); run_aot.sh pure runs both, the AOT one without and
// with HOD_WASM_AOT_DIR (the dump pass writes the pure copy's <key>.wasm, make_aot.py compiles it). With a made .aot the
// AOT build checks the pool really runs compiled, gives wasm3's answers, gas and depth stops, and that a tampered .aot
// falls back to wasm3 as a whole pool.
//   test_bh_pure.exe [stress calls per thread]   (default 20000; 1000000 for the full stress)
#include <windows.h>
#include <cmath>
#include <cstdio>
#include <string>
#include <thread>
#include <vector>
#include "../../../../tools/hodproxy/behaviour/bh_thread.h"
#include "../../../../tools/hodproxy/behaviour/bh_engine.h"
#include "../../../../tools/hodproxy/collshapes.h"   // (cell_height: the kind file's pure: shapes, test_cell)
#include <algorithm>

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
static std::vector<uint8_t> g_good, g_bad;

// Hand-made modules (review round 1): a module from its sections {id, bytes}
static std::vector<uint8_t> mk(std::vector<std::pair<uint8_t, std::vector<uint8_t>>> secs) {
  std::vector<uint8_t> m = {0, 'a', 's', 'm', 1, 0, 0, 0};
  for (auto& s : secs) {
    m.push_back(s.first);
    m.push_back((uint8_t)s.second.size());   // (all under 128 bytes)
    m.insert(m.end(), s.second.begin(), s.second.end());
  }
  return m;
}
static const std::vector<uint8_t> kTypeDmg = {0x60, 3, 0x7C, 0x7F, 0x7F, 1, 0x7C};
// state: its first global is a mutable i32 starting at 0 (no stack pointer) that the function counts in
static std::vector<uint8_t> g_state = mk({{1, {1, 0x60, 3, 0x7C, 0x7F, 0x7F, 1, 0x7C}}, {3, {1, 0}}, {5, {1, 1, 1, 1}},
                                           {6, {1, 0x7F, 1, 0x41, 0, 0x0B}}, {7, {1, 1, 'f', 0, 0}},
                                           {10, {1, 11, 0, 0x23, 0, 0x41, 1, 0x6A, 0x24, 0, 0x20, 0, 0x0B}}});
// bigframe: 70 i32 locals
static std::vector<uint8_t> g_big = mk({{1, {1, 0x60, 3, 0x7C, 0x7F, 0x7F, 1, 0x7C}}, {3, {1, 0}}, {5, {1, 1, 1, 1}},
                                         {7, {1, 1, 'f', 0, 0}}, {10, {1, 6, 1, 70, 0x7F, 0x20, 0, 0x0B}}});
// start: a start function
static std::vector<uint8_t> g_start = mk({{1, {2, 0x60, 3, 0x7C, 0x7F, 0x7F, 1, 0x7C, 0x60, 0, 0}}, {3, {2, 0, 1}},
                                           {5, {1, 1, 1, 1}}, {7, {1, 1, 'f', 0, 0}}, {8, {1}},
                                           {10, {2, 4, 0, 0x20, 0, 0x0B, 2, 0, 0x0B}}});
// deep60: f(a, n, s) = a + rec(n); rec has 1 param + 59 locals and recurses n times (n=62: 64 frames, the cap)
static std::vector<uint8_t> g_deep = mk(
    {{1, {2, 0x60, 3, 0x7C, 0x7F, 0x7F, 1, 0x7C, 0x60, 1, 0x7F, 1, 0x7F}}, {3, {2, 0, 1}}, {5, {1, 1, 1, 1}},
     {7, {1, 1, 'f', 0, 0}},
     {10, {2, 10, 0, 0x20, 0, 0x20, 1, 0x10, 1, 0xB7, 0xA0, 0x0B,
           23, 1, 59, 0x7F, 0x20, 0, 0x45, 0x04, 0x7F, 0x41, 0, 0x05, 0x20, 0, 0x41, 1, 0x6B, 0x10, 1, 0x41, 1, 0x6A,
           0x0B, 0x0B}}});


static std::vector<uint8_t> read_all(const char* p) {
  std::vector<uint8_t> v;
  FILE* f = fopen(p, "rb");
  if (!f) return v;
  fseek(f, 0, SEEK_END);
  v.resize((size_t)ftell(f));
  fseek(f, 0, SEEK_SET);
  if (fread(v.data(), 1, v.size(), f) != v.size()) v.clear();
  fclose(f);
  return v;
}

static const double kScale[8] = {1.0, 1.25, 0.5, 2.0, 0.75, 1.5, 3.0, 0.1};
static double ref_mix(volatile double* buf, int n) {
  double s = 0;
  for (int i = 0; i < n; i++) s = s * 0.5 + buf[i];
  return s;
}
static double ref_dmg(double a, int el, int st) {   // puremod.c dmg, natively
  volatile double buf[16];
  unsigned x = (unsigned)el * 2654435761u ^ (unsigned)st;
  for (int i = 0; i < 16; i++) {
    x = x * 1103515245u + 12345u;
    buf[i] = (double)(x >> 16 & 255) * 0.01;
  }
  double r = a * kScale[(el ^ st) & 7] + ref_mix(buf, 16);
  if (st & 0x40) r = -r;
  return r < 0 ? 0 : r > 1e9 ? 1e9 : r;
}

struct T {
  Mod mod;
  PureSet* ps = nullptr;
  bool ok = false;
  char why[256] = "";
};
// decls: {id, script, kind, export}; scripts: good (may compile), good_w3 (nocompile), bad
struct D {
  const char* id;
  const char* script;
  const char* kind;
  const char* exp;
};
static T* load(std::vector<D> ds, bool test_kinds = false) {
  T* t = new T();
  mod_init(t->mod, "t", 0, sink);
  g_log.clear();
  t->ps = new PureSet();
  PureDecl decls[kMaxPure];
  for (size_t i = 0; i < ds.size(); i++) {
    PureDecl& d = decls[i];
    memset(&d, 0, sizeof d);
    snprintf(d.id, sizeof d.id, "%s", ds[i].id);
    snprintf(d.script, sizeof d.script, "%s", ds[i].script);
    snprintf(d.exp, sizeof d.exp, "%s", ds[i].exp);
    d.kind = pure_kind(ds[i].kind);
    d.native = true;
  }
  PureScript sc[7] = {{"good", g_good.data(), (uint32_t)g_good.size(), true},
                      {"good_w3", g_good.data(), (uint32_t)g_good.size(), false},
                      {"bad", g_bad.data(), (uint32_t)g_bad.size(), true},
                      {"state", g_state.data(), (uint32_t)g_state.size(), true},
                      {"bigframe", g_big.data(), (uint32_t)g_big.size(), true},
                      {"start", g_start.data(), (uint32_t)g_start.size(), true},
                      {"deep60", g_deep.data(), (uint32_t)g_deep.size(), true}};
  t->ok = pure_load(t->mod, *t->ps, decls, (int)ds.size(), sc, 7, test_kinds, t->why, sizeof t->why);
  return t;
}
static void drop(T* t) {
  pure_close(t->ps);
  delete t;
}
static bool call(T* t, int fi, double a, int el, int st, double* out, bool debug = false) {
  PureVal v[3];
  v[0].d = a, v[1].I = 0, v[1].i = el, v[2].I = 0, v[2].i = st;
  return pure_call(*t->ps, fi, v, out, debug);
}
static bool compiled(T* t, int fi) { return t->ps->mod[t->ps->fn[fi].module].aot; }

static void test_profile() {
  struct R {
    D d;
    bool test_kinds;
    const char* says;
  } refuse[] = {
      {{"f", "bad", "damage_formula", "imp"}, false, "import"},
      {{"f", "bad", "damage_formula", "grow"}, false, "memory"},
      {{"f", "good", "damage_formula", "badsig"}, false, "signature"},
      {{"f", "good", "damage_formula", "nosuch"}, false, "export"},
      {{"f", "good", "nosuch", "hitf"}, false, "unknown"},
      {{"f", "good", "cell_height", "dmg"}, false, "signature"},
      {{"f", "good", "shot_path", "dmg"}, true, ""},
      {{"f", "nosuch", "damage_formula", "dmg"}, false, "no wasm script"},
  };
  for (auto& r : refuse) {
    T* t = load({r.d}, r.test_kinds);
    char w[200];
    snprintf(w, sizeof w, "refused: %s.%s as %s (%s)", r.d.script, r.d.exp, r.d.kind, t->why);
    CHECK(!t->ok && strstr(t->why, r.says), w);
    drop(t);
  }
  T* t = load({{"f", "bad", "damage_formula", "ok"}});
  char w[300];
  snprintf(w, sizeof w, "an export that reaches no import loads, beside ones that do (%s)", t->why);
  CHECK(t->ok, w);
  double o = 0;
  CHECK(t->ok && call(t, 0, 1, 2, 3, &o) && o == 6, "bad.ok answers");
  drop(t);
  size_t before = 0;
  {
    Mod m;
    mod_init(m, "x", 0, sink);
    before = m.mem.total.load();
  }
  t = load({{"f", "good", "damage_formula", "dmg"}, {"g", "good", "damage_formula", "spin"}});
  CHECK(t->ok && t->ps->nmod == 1 && t->ps->nfn == 2, "two functions of one script share one pool");
  CHECK(t->mod.mem.total.load() - before == (size_t)kPureInstances * (t->ps->mod[0].pages << 16) &&
            t->ps->mod[0].pages >= 1,
        "16 instances' memory booked in the mod's 16 MB");
  CHECK(g_pure_damage.load() == 2, "two live damage_formula functions counted");
  drop(t);
  CHECK(g_pure_damage.load() == 0, "closed: none counted");
}

static void test_review1() {   // (review round 1: state, big frames, start; deep frames answer on either tier)
  char w[300];
  struct R {
    const char* script;
    const char* says;
  } refuse[] = {{"state", "global other than the stack pointer"}, {"bigframe", "more than 64"}, {"start", "start function"}};
  for (auto& r : refuse) {
    char why[160] = "";
    const std::vector<uint8_t>& b = !strcmp(r.script, "state") ? g_state : !strcmp(r.script, "bigframe") ? g_big : g_start;
    bool pre = wasm_precheck(b.data(), (uint32_t)b.size(), why, sizeof why);
    snprintf(w, sizeof w, "%s prechecks (%s)", r.script, why);
    CHECK(pre, w);
    T* t = load({{"f", r.script, "damage_formula", "f"}});
    snprintf(w, sizeof w, "refused: %s (%s)", r.script, t->why);
    CHECK(!t->ok && strstr(t->why, r.says), w);
    drop(t);
  }
  {   // (review round 2: a NUL-padded export name, two exports of one name, memory over 8 pages, SP past memory)
    std::vector<uint8_t> ty = {1, 0x60, 3, 0x7C, 0x7F, 0x7F, 1, 0x7C}, code = {1, 4, 0, 0x20, 0, 0x0B};
    struct C {
      std::vector<uint8_t> m;
      const char* says;
    } cs[] = {
        {mk({{1, ty}, {3, {1, 0}}, {5, {1, 1, 1, 1}}, {7, {2, 3, 'f', 0, 'x', 0, 0, 1, 'f', 0, 0}}, {10, code}}), "NUL"},
        {mk({{1, ty}, {3, {2, 0, 0}}, {5, {1, 1, 1, 1}}, {7, {1, 1, 'f', 0, 0}}, {10, {2, 4, 0, 0x20, 0, 0x0B, 4, 0, 0x20, 0, 0x0B}}}),
         nullptr},
        {mk({{1, ty}, {3, {1, 0}}, {5, {1, 1, 9, 9}}, {7, {1, 1, 'f', 0, 0}}, {10, code}}), "over 8 pages"},
        {mk({{1, ty}, {3, {1, 0}}, {5, {1, 1, 1, 1}}, {6, {1, 0x7F, 1, 0x41, 0x80, 0x82, 0x04, 0x0B}},
             {7, {1, 1, 'f', 0, 0}}, {10, code}}), "past its initial memory"},
    };
    for (auto& c : cs) {
      char wy[160] = "";
      bool ok = wasm_pure_check(c.m.data(), (uint32_t)c.m.size(), "f", *kPureDamage, wy, sizeof wy);
      snprintf(w, sizeof w, "profile: %s (%s)", c.says ? c.says : "one export f", wy);
      CHECK(c.says ? !ok && strstr(wy, c.says) : ok, w);
    }
  }
  char why[160] = "";
  snprintf(w, sizeof w, "deep60 prechecks (%s)", why);
  CHECK(wasm_precheck(g_deep.data(), (uint32_t)g_deep.size(), why, sizeof why), w);
  T* t = load({{"f", "deep60", "damage_formula", "f"}});
  snprintf(w, sizeof w, "deep60 loads (%s)", t->why);
  CHECK(t->ok, w);
  double o = 0;
  bool deep_ok = t->ok && call(t, 0, 1.5, 62, 0, &o) && o == 63.5;
  printf("  deep60 on the %s tier: n=62 %s (%g)\n", t->ok && compiled(t, 0) ? "compiled" : "wasm3",
         deep_ok ? "answers" : "fails", o);
  CHECK(deep_ok, "60 params + locals per frame, 64 frames: an answer, not a stack overflow");
  CHECK(t->ok && !call(t, 0, 1.5, 63, 0, &o) && t->ps->fn[0].fail.load() == PF_TRAP, "n=63: past the depth cap");
  drop(t);
}

static long long g_stops[2][3];   // per test_calls run: the gas limit, spin(500)'s gas left, the depth limit
static int g_nstops = 0;
static void test_calls(const char* script, bool expect_compiled) {
  long long* stops = g_stops[g_nstops++ & 1];
  char w[200];
  T* t = load({{"dmg", script, "damage_formula", "dmg"},
               {"spin", script, "damage_formula", "spin"},
               {"deep", script, "damage_formula", "deep"},
               {"trap", script, "damage_formula", "trap"},
               {"nan", script, "damage_formula", "nan"},
               {"count", script, "damage_formula", "count"},
               {"ind", script, "damage_formula", "indirect"}});
  if (getenv("PURE_DBG")) printf("  (%s log: %s)\n", script, g_log.c_str());
  snprintf(w, sizeof w, "%s: loads (%s)", script, t->why);
  CHECK(t->ok, w);
  if (!t->ok) return drop(t);
  snprintf(w, sizeof w, "%s: the pool runs on the %s tier", script, expect_compiled ? "compiled" : "wasm3");
  CHECK(compiled(t, 0) == expect_compiled, w);
  bool same = true;
  for (int i = 0; i < 2000 && same; i++) {
    double a = (i * 37) % 5000 + 0.25 * (i & 3), o = -1;
    int el = i * 7919, st = i * 104729;
    double r = ref_dmg(a, el, st);
    same = call(t, 0, a, el, st, &o, i & 1) && memcmp(&o, &r, 8) == 0;
    if (!same) printf("  dmg(%g, %d, %d) = %.17g, native %.17g\n", a, el, st, o, ref_dmg(a, el, st));
  }
  snprintf(w, sizeof w, "%s: dmg gives the native bits (2000 calls, half with the debug check)", script);
  CHECK(same, w);
  CHECK(!t->ps->pending.load() && !t->ps->fn[0].off.load(), "no failure after them");
  // the shadow stack is zeroed after each call
  {
    PureModule& pm = t->ps->mod[0];
    uint8_t* base = nullptr;
    size_t size = 0;
#if HOD_WASM_AOT
    if (pm.aot) {
      wasm_memory_inst_t m = wasm_runtime_get_default_memory((wasm_module_inst_t)pm.inst[0].inst);
      base = (uint8_t*)wasm_memory_get_base_address(m);
      size = (size_t)wasm_memory_get_cur_page_count(m) * 65536;
    } else
#endif
      base = m3_GetMemory(pm.inst[0].mod, &size, 0);
    bool zero = base && pm.has_sp && pm.hi <= size && pm.hi - pm.lo == kPureStackBytes;
    for (uint32_t x = pm.lo; zero && x < pm.hi; x++) zero = base[x] == 0;
    snprintf(w, sizeof w, "%s: the 4 KB shadow stack is zero after calls (window %u..%u)", script, pm.lo, pm.hi);
    CHECK(zero, w);
  }
  double o = 0;
  CHECK(call(t, 1, 5, 100, 3, &o) && o >= 5, "spin(100) answers");
  CHECK(call(t, 6, 3, 0, 0, &o) && o == 6 && call(t, 6, 3, 1, 0, &o) && o == 1003, "call_indirect inside the table");
  // the gas cap: the largest n that answers is the same on both tiers (printed; run_aot.sh compares)
  int lo = 100, hi = 1000000;
  while (lo + 1 < hi) {
    int mid = (lo + hi) / 2;
    PureVal v[3];
    v[0].d = 1, v[1].I = 0, v[1].i = mid, v[2].I = 0;
    PureModule& pm = t->ps->mod[0];
    int i = pure_claim(pm, 0);
    PureOut r = pure_run(pm, pm.inst[i], 1, *t->ps->fn[1].d.kind, v);
    pure_release(pm, i);
    (r.ok ? lo : hi) = mid;
  }
  printf("  %s: spin answers up to n=%d under the gas cap\n", script, lo);
  CHECK(lo > 1000 && lo < 100000, "the gas cap stops spin between 1000 and 100000 rounds");
  stops[0] = lo;
  {
    PureVal v[3];
    v[0].d = 1, v[1].I = 0, v[1].i = 500, v[2].I = 0;
    PureModule& pm = t->ps->mod[0];
    int i = pure_claim(pm, 0);
    PureOut r = pure_run(pm, pm.inst[i], 1, *t->ps->fn[1].d.kind, v);
    pure_release(pm, i);
    stops[1] = r.gas_left;
    printf("  %s: spin(500) leaves %lld gas\n", script, (long long)r.gas_left);
  }
  // depth
  int dl = 0;
  for (int n = 50; n < 70; n++)
    if (call(t, 2, 1, n, 0, &o)) dl = n;
  printf("  %s: deep answers up to n=%d under the depth cap\n", script, dl);
  CHECK(dl >= 55 && dl < 64, "the depth cap stops deep near 64 calls");
  stops[2] = dl;
  CHECK(t->ps->fn[2].off.load() && t->ps->fn[2].fail.load() == PF_TRAP && t->ps->pending.load(),
        "past the depth cap: off, a trap, pending");
  // a failure: the default, off, pending, the mod off at the drain
  CHECK(call(t, 3, 2, 1, 0, &o) && o == 2, "trap: answers when it doesn't trap");
  CHECK(!call(t, 3, 2, 7, 0, &o) && t->ps->fn[3].off.load(), "trap: the default, and off");
  CHECK(!call(t, 3, 2, 1, 0, &o), "trap: off stays off");
  CHECK(!call(t, 4, 2, 1, 0, &o) && t->ps->fn[4].fail.load() == PF_NAN, "a NaN answer is a failure");
  CHECK(!call(t, 5, 2, 1, 0, &o) && t->ps->fn[5].fail.load() == PF_TRAP, "a store to a static traps");
  CHECK(call(t, 0, 10, 0, 0x40, &o) && o == 0, "a negative answer is clamped to 0");
  CHECK(!t->mod.off.load(), "the mod is still on before the drain");
  pure_drain(t->mod, *t->ps);
  CHECK(t->mod.off.load() && !t->ps->pending.load(), "the drain turns the mod off");
  CHECK(g_log.find("pure function trap (damage_formula)") != std::string::npos &&
            g_log.find("turned off for the rest of this start") != std::string::npos,
        "the drain logs the failure");
  size_t n = g_log.size();
  pure_drain(t->mod, *t->ps);
  CHECK(g_log.size() == n, "a second drain logs nothing");
  CHECK(call(t, 0, 10, 0, 0, &o), "the other functions still answer (the mod's off decides the hook)");
  drop(t);
  // the debug gas warning
  t = load({{"spin", script, "damage_formula", "spin"}});
  CHECK(t->ok && call(t, 0, 1, lo - 10, 0, &o, true) && t->ps->pending.load(), "debug: 75% of the gas noted");
  pure_drain(t->mod, *t->ps);
  CHECK(g_log.find("over 75%") != std::string::npos && !t->mod.off.load(), "logged, the mod stays on");
  drop(t);
}

static void test_bake(const char* script) {
  T* t = load({{"c", script, "cell_height", "cell"}, {"s", script, "stat_curve", "curve"},
               {"h", script, "hit_filter", "hitf"}},
              true);
  char w[300];
  snprintf(w, sizeof w, "%s: bake kinds load with test_kinds (%s)", script, t->why);
  CHECK(t->ok, w);
  if (!t->ok) return drop(t);
  bool same = t->ps->fn[0].ntable == 16;
  for (int32_t x = 0; x <= 15 && same; x++) {
    double o = -1;
    same = pure_baked(t->ps->fn[0], &x, &o) && o == (x < 8 ? 3 + (x & 1) : 10 + (x & 1));
  }
  CHECK(same, "cell_height: the table is every answer (16 columns)");
  int32_t out_of[2] = {16, 0};
  double o;
  CHECK(!pure_baked(t->ps->fn[0], out_of, &o), "outside the domain: no answer");
  int32_t s[2] = {3, 50};
  CHECK(pure_baked(t->ps->fn[1], s, &o) && o == 40 + 1250, "stat_curve baked");
  CHECK(t->ps->fn[1].ntable == 16 * 1024, "stat_curve: 16384 inputs baked");
  int32_t s_out[2] = {3, 1024};
  CHECK(!pure_baked(t->ps->fn[1], s_out, &o), "stat_curve: a total past 1023 has no answer");
  CHECK(t->ps->fn[2].ntable == 8 * 8 * 4, "hit_filter: 256 inputs baked");
  int32_t h_out[3] = {8, 0, 0};
  CHECK(!pure_baked(t->ps->fn[2], h_out, &o), "hit_filter: class 8 has no answer");
  int32_t h[3] = {5, 3, 1};
  CHECK(pure_baked(t->ps->fn[2], h, &o) && o == (((5 ^ 3) + 1) & 1), "hit_filter answer");
  drop(t);
}

static void test_stress(const char* script, int per_thread) {
  T* t = load({{"dmg", script, "damage_formula", "dmg"}});
  if (!t->ok) return drop(t);
  const int nthreads = 32;
  std::vector<int> bad(nthreads, 0);
  std::vector<std::thread> th;
  DWORD t0 = GetTickCount();
  for (int k = 0; k < nthreads; k++)
    th.emplace_back([&, k] {
      unsigned x = 777u + k;
      for (int i = 0; i < per_thread; i++) {
        x = x * 1664525u + 1013904223u;
        double a = (double)(x >> 8 & 0xFFFF) * 0.5, o = -1;
        int el = (int)(x >> 3), st = (int)(x * 31u);
        double r = ref_dmg(a, el, st);
        if (!call(t, 0, a, el, st, &o, (i & 7) == 0) || memcmp(&o, &r, 8)) bad[k]++;
      }
    });
  for (auto& x : th) x.join();
  int nb = 0;
  for (int b : bad) nb += b;
  printf("  %s: %d threads x %d calls in %lu ms, %d wrong\n", script, nthreads, per_thread,
         (unsigned long)(GetTickCount() - t0), nb);
  char w[200];
  snprintf(w, sizeof w, "%s: 32 threads, every answer the single-threaded reference's", script);
  CHECK(nb == 0 && !t->ps->fn[0].off.load(), w);
  CHECK(t->ps->fn[0].calls.load() == (uint64_t)nthreads * per_thread, "every live call counted");
  drop(t);
}

// The loader's pure lines and ev_hurt: a mod's damage_formula runs after the damage rules, before the hurt chain
static std::string g_root;
static void write_file(const std::string& path, const void* d, size_t n) {
  FILE* f = fopen(path.c_str(), "wb");
  if (f) fwrite(d, 1, n, f), fclose(f);
}
static std::string mod_dir(const char* id) {
  std::string d = g_root + "\\behaviour\\" + id;
  CreateDirectoryA(g_root.c_str(), nullptr);
  CreateDirectoryA((g_root + "\\behaviour").c_str(), nullptr);
  CreateDirectoryA(d.c_str(), nullptr);
  return d;
}
static void reset_mods() {
  for (int i = 0; i < g_nmods; i++) loaded_free(g_mods[i]);
  g_nmods = 0;
  g_log.clear();
}
static int run_mods(const char* list) {
  reset_mods();
  SetEnvironmentVariableA("HOD_BEHAVIOUR", list);
  SetEnvironmentVariableA("HOD_FEATURE_DATA", g_root.c_str());
  return load_mods(1, sink);
}
static void test_manifest() {
  const char* base = "api 1\nwasm good\nwasm other\n";
  struct C {
    const char* lines;
    const char* says;   // null: parses
  } cs[] = {
      {"pure dmg good damage_formula native dmg\n", nullptr},
      {"pure dmg good damage_formula 12.5 dmg\npure d2 other damage_formula 0 _x9\n", nullptr},
      {"pure dmg good damage_formula native\n", "five words"},
      {"pure dmg good damage_formula native dmg extra\n", "five words"},
      {"pure Dmg good damage_formula native dmg\n", "bad id"},
      {"pure dmg good damage_formula native dmg\npure dmg good damage_formula native dmg\n", "twice"},
      {"pure dmg nosuch damage_formula native dmg\n", "no wasm line"},
      {"pure dmg good nosuch native dmg\n", "unknown kind"},
      {"pure dmg good damage_formula -1 dmg\n", "range"},
      {"pure dmg good damage_formula 1x dmg\n", "native"},
      {"pure dmg good damage_formula nan dmg\n", "native"},
      {"pure dmg good damage_formula native 9dmg\n", "export"},
      {"pure dmg good damage_formula native a-b\n", "export"},
      {"pure dmg good hit_filter native hitf\n", nullptr},
  };
  for (auto& c : cs) {
    std::string t = std::string(base) + c.lines;
    Manifest m;
    char why[200] = "";
    bool ok = manifest_parse(t.c_str(), t.size(), 1, &m, why, sizeof why);
    char w[300];
    snprintf(w, sizeof w, "manifest: %s-> %s (%s)", c.lines, c.says ? c.says : "parses", why);
    CHECK(c.says ? !ok && strstr(why, c.says) : ok, w);
  }
  std::string t = std::string(base);
  for (int i = 0; i < 9; i++) t += "pure p" + std::to_string(i) + " good damage_formula native dmg\n";
  Manifest m;
  char why[200] = "";
  CHECK(!manifest_parse(t.c_str(), t.size(), 1, &m, why, sizeof why) && strstr(why, "more than 8"), "manifest: 9 pure lines");
  t = std::string(base) + "pure a good damage_formula 3 dmg\n";
  CHECK(manifest_parse(t.c_str(), t.size(), 1, &m, why, sizeof why) && m.npure == 1 && !m.pure[0].native &&
            m.pure[0].def == 3 && !strcmp(m.pure[0].exp, "dmg") && m.pure[0].kind == kPureDamage,
        "manifest: a pure line's fields");
}

static void test_hurt() {
  std::string a = mod_dir("pa");
  write_file(a + "\\good.wasm", g_good.data(), g_good.size());
  std::string txt = "api 1\nwasm good\npure dmg good damage_formula native dmg\n";
  write_file(a + "\\behaviour.txt", txt.data(), txt.size());
  std::string b = mod_dir("pb");
  write_file(b + "\\good.wasm", g_good.data(), g_good.size());
  txt = "api 1\nwasm good\nnocompile good\npure t good damage_formula 5 trap\n";
  write_file(b + "\\behaviour.txt", txt.data(), txt.size());
  std::string c = mod_dir("pc");
  write_file(c + "\\good.wasm", g_good.data(), g_good.size());
  txt = "api 1\nwasm good\npure c good nosuch native hitf\n";
  write_file(c + "\\behaviour.txt", txt.data(), txt.size());
  char w[400];
  int n = run_mods("pa,pb,pc");
  snprintf(w, sizeof w, "hurt: two mods with pure functions load, the unknown kind is refused (%d; %s)", n,
           g_log.c_str());
  CHECK(n == 2 && g_log.find("unknown kind") != std::string::npos, w);
  CHECK(ev_wants(EV_HURT), "ev_wants(hurt) with only pure functions");
  ev_stage_start();
  double amt;
  uint32_t bits;
  bool cancel;
  auto hurt = [&](double x, uint32_t b0, Kind tk = K_PLAYER) {
    amt = x, bits = b0, cancel = false;
    return ev_hurt(0x1000, tk, 0x6000, K_ENEMY, &amt, &bits, &cancel);
  };
  // pa: dmg(amount, elements, status) then pb: trap (the amount unless elements == 7: then its default 5)
  double r = ref_dmg(40, 0x100, 0x2000);   // (bits: elements 0x1FE0, status 0xE000)
  CHECK(hurt(40, 0x100 | 0x2000) && amt == r && bits == (0x100 | 0x2000) && !cancel,
        "hurt: dmg on (amount, elements, status), then trap, in load order");
  CHECK(!hurt(40, 0x100 | 0x2000, K_ENEMY), "hurt: never on an enemy target");
  LoadedMod* pb = g_nmods > 1 ? g_mods[1] : nullptr;
  CHECK(pb && pb->pure && !pb->pure->mod[0].aot, "hurt: nocompile keeps the pool on wasm3");
  uint32_t el7 = 0xE0;   // (trap traps on element bits 0xE0)
  CHECK(hurt(40, el7) && amt == 5, "hurt: a trap answers the constant default");
  CHECK(pb && pb->pure->pending.load() && !pb->mod.off.load(), "hurt: pending, the mod on until the drain");
  ev_drain(0, WAIT_TRY);
  CHECK(pb && pb->mod.off.load() && g_log.find("pure function t (damage_formula)") != std::string::npos,
        "hurt: the drain turns pb off, logged");
  CHECK(hurt(40, el7) && amt == ref_dmg(40, (int)el7, 0), "hurt: pb off: only pa's dmg");
  reset_mods();
  CHECK(g_pure_damage.load() == 0 && !ev_wants(EV_HURT), "hurt: mods closed, nothing wants hurt");
}

// stat_curve live (§15): two mods' curves through ev_stat_chain, in load order; interpolation, the domain's edges, a
// mod off, and the count
static void test_curve() {
  CHECK(!strcmp(kPureCurve->name, "stat_curve") && kPureCurve->available && kPureCurve->bake, "kPureCurve is stat_curve");
  std::string a = mod_dir("ca");
  write_file(a + "\\good.wasm", g_good.data(), g_good.size());
  std::string txt = "api 1\nwasm good\npure half good stat_curve native half\n";
  write_file(a + "\\behaviour.txt", txt.data(), txt.size());
  std::string b = mod_dir("cb");
  write_file(b + "\\good.wasm", g_good.data(), g_good.size());
  txt = "api 1\nwasm good\nnocompile good\npure sq good stat_curve native curve\n";
  write_file(b + "\\behaviour.txt", txt.data(), txt.size());
  char w[400];
  int n = run_mods("ca,cb");
  snprintf(w, sizeof w, "curve: two mods with stat_curve load (%d; %s)", n, g_log.c_str());
  CHECK(n == 2 && g_pure_curve.load() == 2 && ev_stats_live(), w);
  auto chain = [](uint8_t stat, double v) {
    ev_stat_chain(stat, 0x77, &v);
    return v;
  };
  auto sq = [](int stat, double t) { return (stat + 1) * 10.0 + t * t * 0.5; };
  // ca halves STR (stat 2) and keeps the rest; then cb's curve on that
  CHECK(chain(MS_STR, 40) == sq(MS_STR, 20), "curve: STR 40 -> half 20 -> cb's curve");
  CHECK(chain(MS_INT, 7) == sq(MS_INT, 7), "curve: INT: ca keeps it, cb curves it");
  // 7.5 between whole totals: ca's line is exact (3.75), cb interpolates between 3 and 4
  double lo = sq(MS_STR, 3), hi = sq(MS_STR, 4);
  CHECK(chain(MS_STR, 7.5) == lo + (hi - lo) * 0.75, "curve: interpolated between whole totals");
  CHECK(chain(MS_DEF, 1023) == sq(MS_DEF, 1023), "curve: 1023, the last whole total");
  CHECK(chain(MS_DEF, 1023.5) == sq(MS_DEF, 1023), "curve: past 1023 within the last step: the last answer");
  CHECK(chain(MS_DEF, 1024) == 1024 && chain(MS_DEF, -1) == -1, "curve: outside 0..1023 unchanged");
  double nan = std::nan("");
  CHECK(std::isnan(chain(MS_LCK, nan)), "curve: NaN unchanged");
  LoadedMod* cb = g_nmods > 1 ? g_mods[1] : nullptr;
  if (cb) cb->mod.off.store(true);
  CHECK(chain(MS_STR, 40) == 20, "curve: cb off: only ca's");
  reset_mods();
  CHECK(g_pure_curve.load() == 0 && !ev_stats_live(), "curve: mods closed, none counted");
  double v = 9;
  CHECK(!ev_stat_chain(MS_STR, 0x77, &v) && v == 9, "curve: nothing live: unchanged, false");
}

// hit_filter (§18): the mode table, the classes, how; two mods' baked answers through ev_pure_hit_keep, a mod off, the
// count (features.h behaviour_hit_filter reads the guest words and asks these)
static void test_hit() {
  CHECK(!strcmp(kPureHit->name, "hit_filter") && kPureHit->available && kPureHit->bake && kPureHit->nd == 3 &&
            kPureHit->dhi[0] == 7 && kPureHit->dhi[1] == 7 && kPureHit->dhi[2] == 3,
        "kPureHit is hit_filter: 8 x 8 x 4, available");
  const uint32_t entry[] = {0x01, 0x15, 0x40000015u, 0x40000001u}, query[] = {0x0C, 0x03, 0x40000002u},
                 never[] = {0x40000008u, 0, 0x02, 0x04, 0x08, 0x10, 0x40000003u, 0x80000001u, 0x0D};
  bool ok = true;
  for (uint32_t m : entry) ok = ok && hit_attacker_side(m) == 1;
  for (uint32_t m : query) ok = ok && hit_attacker_side(m) == 0;
  for (uint32_t m : never) ok = ok && hit_attacker_side(m) == -1;
  CHECK(ok, "hit: the mode table (entry attacks 01 15 40000015 40000001, query 0C 03 40000002, else never)");
  CHECK(hit_class(false, false, 4) == 0 && hit_class(true, false, 4) == 7 && hit_class(true, true, 1) == 1 &&
            hit_class(true, true, 2) == 2 && hit_class(true, true, 4) == 3 && hit_class(true, true, 8) == 4 &&
            hit_class(true, true, 0x10) == 5 && hit_class(true, true, 0x20) == 6 && hit_class(true, true, 0) == 7 &&
            hit_class(true, true, 3) == 7 && hit_class(true, true, 0x40) == 7 && hit_class(true, true, 0x102) == 7,
        "hit: classes (none 0, +8 1/2/4/8/10/20 -> 1-6, else 7)");
  CHECK(hit_how(0x80000802u) == 0 && hit_how(0x40020102u) == 0 && hit_how(0x40000011u) == 1 &&
            hit_how(0x800200C1u) == 1 && hit_how(0x00000008u) == 1,
        "hit: how (0x2 attack 0, else 1)");
  CHECK(ev_pure_hit_keep(5, 2, 0) && g_pure_hit.load() == 0, "hit: no mods: every hit stands");
  std::string a = mod_dir("fa");
  write_file(a + "\\good.wasm", g_good.data(), g_good.size());
  std::string txt = "api 1\nwasm good\npure ns good hit_filter native noshot\npure big good hit_filter native hitbig\n";
  write_file(a + "\\behaviour.txt", txt.data(), txt.size());
  std::string b = mod_dir("fb");
  write_file(b + "\\good.wasm", g_good.data(), g_good.size());
  txt = "api 1\nwasm good\nnocompile good\npure sub good hit_filter native nosub\n";
  write_file(b + "\\behaviour.txt", txt.data(), txt.size());
  char w[400];
  int n = run_mods("fa,fb");
  snprintf(w, sizeof w, "hit: two mods with hit_filter load (%d; %s)", n, g_log.c_str());
  CHECK(n == 2 && g_pure_hit.load() == 3, w);
  CHECK(!ev_pure_hit_keep(5, 2, 0) && !ev_pure_hit_keep(5, 2, 1), "hit: an enemy shot on a player: removed (fa)");
  CHECK(!ev_pure_hit_keep(4, 3, 0), "hit: a sub-weapon on an enemy: removed (fb)");
  CHECK(ev_pure_hit_keep(3, 2, 1) && ev_pure_hit_keep(6, 3, 1) && ev_pure_hit_keep(2, 5, 0) &&
            ev_pure_hit_keep(6, 5, 1) && ev_pure_hit_keep(0, 2, 0),
        "hit: other pairs stand (hitbig's 7 clamps to 1)");
  CHECK(ev_pure_hit_keep(8, 2, 0) && ev_pure_hit_keep(5, 2, 4) && ev_pure_hit_keep(-1, 0, 0),
        "hit: outside the domain: no answer, the hit stands");
  LoadedMod* fb = g_nmods > 1 ? g_mods[1] : nullptr;
  if (fb) fb->mod.off.store(true);
  CHECK(ev_pure_hit_keep(4, 3, 0) && !ev_pure_hit_keep(5, 2, 0), "hit: fb off: only fa's");
  reset_mods();
  CHECK(g_pure_hit.load() == 0 && ev_pure_hit_keep(5, 2, 0), "hit: mods closed, none counted");
}

// cell_height (§17): a kind file's pure: shapes built from the mods' baked tables (bh pure_cell_tops ->
// collshapes::fill_pure); refused bodies, a missing function / mod, a mod off act like their stock code
static void test_cell() {
  CHECK(!strcmp(kPureCell->name, "cell_height") && kPureCell->available && kPureCell->bake && kPureCell->np == 1,
        "kPureCell is cell_height (x) -> top, available");
  std::string a = mod_dir("hc");
  write_file(a + "\\good.wasm", g_good.data(), g_good.size());
  std::string txt = "api 1\nwasm good\npure ch good cell_height native cell\npure bad good cell_height native cellbad\n"
                    "pure mix good cell_height native cellmix\npure dmg good damage_formula native dmg\n";
  write_file(a + "\\behaviour.txt", txt.data(), txt.size());
  std::string b = mod_dir("hd");
  write_file(b + "\\good.wasm", g_good.data(), g_good.size());
  txt = "api 1\nwasm good\npure ch good cell_height native cell\n";
  write_file(b + "\\behaviour.txt", txt.data(), txt.size());
  char w[600];
  int n = run_mods("hc,hd");
  snprintf(w, sizeof w, "cell: two mods with cell_height load (%d; %s)", n, g_log.c_str());
  CHECK(n == 2, w);
  int tops[16];
  CHECK(!pure_cell_tops("hc", "ch", tops) && tops[0] == 3 && tops[1] == 4 && tops[8] == 10 && tops[15] == 11,
        "cell: pure_cell_tops reads the baked table");
  CHECK(pure_cell_tops("hc", "dmg", tops) && strstr(pure_cell_tops("hc", "dmg", tops), "not of kind"), "cell: wrong kind");
  CHECK(strstr(pure_cell_tops("hc", "nosuch", tops), "no such"), "cell: no such function");
  CHECK(strstr(pure_cell_tops("zz", "ch", tops), "not loaded"), "cell: no such mod");
  const char* kf =
      "kinds 3\n"
      "shape 1 hc a solid 0 pure:ch\n"
      "shape 2 hc b platform 1 pure:bad\n"
      "shape 3 hc c solid 0 pure:mix\n"
      "shape 4 hc d solid 0 pure:nosuch\n"
      "shape 5 zz e solid 0 pure:ch\n"
      "shape 6 hc f solid 0 ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00\n"
      "shape 7 hd g hazard 0 pure:ch\n"
      "stage S\nrow 1 11=1 12=2 13=3 14=4 15=5 16=6 17=7\ndefault_row 1\nend\n";
  collshapes::Set set;
  char why[300] = "";
  CHECK(collshapes::parse_kinds(kf, strlen(kf), set, why, sizeof why) && set.pure.size() == 6, why);
  if (set.stages.empty()) return reset_mods();
  const collshapes::Table* t = set.find("S");
  const collshapes::Shape* f6 = &set.shapes[5];
  std::string logs;
  LoadedMod* hd = g_nmods > 1 ? g_mods[1] : nullptr;
  if (hd) hd->mod.off.store(true);   // (hd off: its shape g acts like its stock code)
  int built = collshapes::fill_pure(set, [](const char* m, const char* p, int* tp) { return pure_cell_tops(m, p, tp); },
                                    [&](const char* line) { logs += line, logs += "\n"; });
  snprintf(w, sizeof w, "cell: one shape built, five act like their stock code (%d; %s)", built, logs.c_str());
  CHECK(built == 1 && std::count(logs.begin(), logs.end(), '\n') == 5, w);
  const collshapes::Shape* s = collshapes::shape_at(t, 0x11, 0);
  CHECK(s == &set.shapes[0] && s->mode[2 * 16 + 0] == 0 && s->mode[3 * 16 + 0] == 1 && s->mode[3 * 16 + 1] == 0 &&
            s->mode[4 * 16 + 1] == 1 && s->mode[9 * 16 + 8] == 0 && s->mode[10 * 16 + 8] == 1 &&
            s->mode[11 * 16 + 9] == 1 && s->mode[10 * 16 + 9] == 0 && s->top[15 * 16 + 0] == 3 && s->floor,
        "cell: shape a's body is the function's columns (rows top..15)");
  uint16_t m[16];
  for (int y = 0; y < 16; y++) {
    m[y] = 0;
    for (int x = 0; x < 16; x++)
      if (y >= (x < 8 ? 3 + (x & 1) : 10 + (x & 1))) m[y] |= (uint16_t)(0x8000u >> x);
  }
  collshapes::Shape ref;
  char bw[120];
  CHECK(collshapes::build_shape(ref, m, collshapes::kSolid, false, bw, sizeof bw) && !memcmp(&ref, s, sizeof ref),
        "cell: byte-identical to the same body given as a mask");
  CHECK(!collshapes::shape_at(t, 0x12, 0) && !collshapes::shape_at(t, 0x13, 0) && !collshapes::shape_at(t, 0x14, 0) &&
            !collshapes::shape_at(t, 0x15, 0) && !collshapes::shape_at(t, 0x17, 0),
        "cell: refused, missing, off: their slots read stock");
  CHECK(collshapes::shape_at(t, 0x16, 0) == f6, "cell: a mask shape beside them is untouched");
  CHECK(logs.find("shape b of hc (made by bad)") != std::string::npos &&
            logs.find("shape g of hd (made by ch) acts like its stock code: its mod is off") != std::string::npos &&
            logs.find("columns 0-7") != std::string::npos,
        logs.c_str());
  // the file's own rules for pure: shapes
  struct R {
    const char* text;
    const char* says;
  } rs[] = {
      {"kinds 2\nshape 1 hc a solid 0 pure:ch\nstage S\nrow 1 11=1\ndefault_row 1\nend\n", "needs \"kinds 3\""},
      {"kinds 3\nshape 1 hc a solid 0 pure:Ch\nstage S\nrow 1 11=1\ndefault_row 1\nend\n", "bad pure function id"},
      {"kinds 3\nshape 1 hc a hazard 1 pure:ch\nstage S\nrow 1 11=1\ndefault_row 1\nend\n", "water with hazard needs OpenHoD"},
      {"kinds 5\n", "\"kinds 4\""},   // (a version newer than the proxy's; kinds 4 is one-way collision's, valid)
  };
  for (auto& r : rs) {
    collshapes::Set x;
    char y[300] = "";
    bool ok = collshapes::parse_kinds(r.text, strlen(r.text), x, y, sizeof y);
    snprintf(w, sizeof w, "cell: kind file refused: %s (%s)", r.says, y);
    CHECK(!ok && strstr(y, r.says), w);
  }
  reset_mods();
}

// shot_path live (§15.4): the shot lines' path / path_args options, the manifest's check, and ev_pure_path's two calls
// (axis 0 / 1), a failure's number default for both axes, a "native" failure (no answer), a mod off
static void test_path() {
  CHECK(!strcmp(kPurePath->name, "shot_path") && kPurePath->available && !kPurePath->bake, "kPurePath is shot_path");
  const char* base = "api 1\nwasm good\npure pp good shot_path native path\npure dmg good damage_formula native dmg\n"
                     "shot s1 86000000 beside\n";
  struct C {
    const char* lines;
    const char* says;
  } cs[] = {
      {"option s1 path pp\n", nullptr},
      {"option s1 path pp\noption s1 path_args 2,-3.5,1e3\n", nullptr},
      {"option s1 path_args 1,2,3\n", "needs an option path"},
      {"option s1 path dmg\n", "kind shot_path"},
      {"option s1 path nosuch\n", "kind shot_path"},
      {"option s1 path pp\noption s1 path pp\n", "twice"},
      {"option s1 path Pp\n", "pure function's id"},
      {"option s1 path pp\noption s1 path_args 1,2\n", "three numbers"},
      {"option s1 path pp\noption s1 path_args 1,2,3,4\n", "three numbers"},
      {"option s1 path pp\noption s1 path_args 1,nan,3\n", "three numbers"},
      {"option s1 path pp\noption s1 path_args 1,2e9,3\n", "three numbers"},
      {"option s1 path pp\noption s1 bank x\n", "shots take only"},
      {"enemy e1 86100000 beside\noption e1 path pp\n", "for shot lines"},
  };
  for (auto& c : cs) {
    std::string t = std::string(base) + c.lines;
    Manifest m;
    char why[200] = "";
    bool ok = manifest_parse(t.c_str(), t.size(), 1, &m, why, sizeof why);
    char w[300];
    snprintf(w, sizeof w, "path manifest: %s-> %s (%s)", c.lines, c.says ? c.says : "parses", why);
    CHECK(c.says ? !ok && strstr(why, c.says) : ok, w);
  }
  {
    std::string t = std::string(base) + "option s1 path pp\noption s1 path_args 2,-3.5,1e3\n";
    Manifest m;
    char why[200] = "";
    CHECK(manifest_parse(t.c_str(), t.size(), 1, &m, why, sizeof why) && m.nenemies == 1 && m.enemies[0].o.path_fn == 0 &&
              m.enemies[0].o.has_args && m.enemies[0].o.path_args[1] == -3.5 && m.enemies[0].o.path_args[2] == 1000,
          "path manifest: the option's fields");
  }
  std::string a = mod_dir("sa");
  write_file(a + "\\good.wasm", g_good.data(), g_good.size());
  std::string txt = "api 1\nwasm good\npure pp good shot_path native path\nshot s1 86000000 beside\noption s1 path pp\n"
                    "option s1 path_args 2,3,1\nshot s2 86100000 beside\noption s2 path pp\n";
  write_file(a + "\\behaviour.txt", txt.data(), txt.size());
  std::string b = mod_dir("sb");
  write_file(b + "\\good.wasm", g_good.data(), g_good.size());
  txt = "api 1\nwasm good\nnocompile good\npure pt good shot_path 7 pathtrap\npure pn good shot_path native pathtrap\n"
        "shot t1 86200000 instead\noption t1 path pt\nshot t2 86300000 instead\noption t2 path pn\n"
        "shot t3 86400000 instead\n";
  write_file(b + "\\behaviour.txt", txt.data(), txt.size());
  char w[400];
  int n = run_mods("sa,sb");
  snprintf(w, sizeof w, "path: two mods with shot_path load (%d; %s)", n, g_log.c_str());
  CHECK(n == 2 && g_nenemy_decls == 5, w);
  double dx = -1, dy = -1;
  CHECK(ev_pure_path(0, 0.5, &dx, &dy) && dx == 2 * 0.5 + 1 && dy == 3 * 0.5, "path: s1 (p 2,3,1): x = 2t + 1, y = 3t");
  CHECK(ev_pure_path(1, 4, &dx, &dy) && dx == 0 && dy == 0, "path: s2 without path_args: p 0,0,0");
  CHECK(!ev_pure_path(4, 0.5, &dx, &dy) && !ev_pure_path(-1, 0.5, &dx, &dy) && !ev_pure_path(99, 0.5, &dx, &dy),
        "path: a shot without path, or no shot: no answer");
  CHECK(ev_pure_path(2, 0.5, &dx, &dy) && dx == 0.5 && dy == -0.5, "path: t1 before its trap");
  CHECK(ev_pure_path(2, 2, &dx, &dy) && dx == 7 && dy == 7, "path: t1 traps: its default 7 for both axes");
  CHECK(ev_pure_path(2, 0.5, &dx, &dy) && dx == 7 && dy == 7, "path: t1's function off: its default until the drain");
  dx = dy = -1;
  CHECK(!ev_pure_path(3, 2, &dx, &dy) && dx == -1 && dy == -1, "path: t2 (native) traps: no answer, the shot's own path");
  LoadedMod* sb = g_nmods > 1 ? g_mods[1] : nullptr;
  ev_drain(0, WAIT_TRY);
  CHECK(sb && sb->mod.off.load() && g_log.find("pure function pt (shot_path)") != std::string::npos,
        "path: the drain turns sb off, logged");
  CHECK(!ev_pure_path(2, 0.5, &dx, &dy), "path: sb off: no answer");
  CHECK(ev_pure_path(0, 1, &dx, &dy) && dx == 3 && dy == 3, "path: sa still answers");
  reset_mods();
}

int main(int argc, char** argv) {
  int per_thread = argc > 1 ? atoi(argv[1]) : 20000;
  setvbuf(stdout, nullptr, _IONBF, 0);
  thread_init();
  clock_calibrate();
  handles_init(g_handles, 1u << 16);
  char dir[MAX_PATH];
  GetModuleFileNameA(nullptr, dir, MAX_PATH);
  *strrchr(dir, '\\') = 0;
  g_good = read_all((std::string(dir) + "\\puremod.wasm").c_str());
  g_bad = read_all((std::string(dir) + "\\purebad.wasm").c_str());
  char why[160];
  CHECK(!g_good.empty() && wasm_precheck(g_good.data(), (uint32_t)g_good.size(), why, sizeof why), "puremod prechecks");
  CHECK(!g_bad.empty() && wasm_precheck(g_bad.data(), (uint32_t)g_bad.size(), why, sizeof why), "purebad prechecks");
  if (g_good.empty() || g_bad.empty()) return 1;
  {   // (as in the game: the mod's scripts load first, which publishes the import table the compiled tier links)
    Mod m;
    mod_init(m, "pub", 0, sink);
    WasmMod* wm = wm_load(&m, g_bad.data(), (uint32_t)g_bad.size(), api_link_wasm, nullptr, false);
    CHECK(wm, "purebad loads as a script");
    wm_close(wm);
  }
  test_profile();
  test_review1();
  bool want_aot = false;
#if HOD_WASM_AOT
  {   // compiled when the flag is set and the dump pass's .wasm was compiled (an .aot exists for the pure copy)
    uint32_t pl = 0;
    const char* e = nullptr;
    uint8_t* pc = wasm_inject_pure(g_good.data(), (uint32_t)g_good.size(), &pl, &e);
    wchar_t d[MAX_PATH], p[MAX_PATH + 48];
    if (pc && GetEnvironmentVariableW(L"HOD_WASM_AOT_DIR", d, MAX_PATH)) {
      _snwprintf_s(p, _countof(p), _TRUNCATE, L"%s\\%016llx.aot", d, (unsigned long long)wi_fnv64(pc, pl));
      want_aot = GetFileAttributesW(p) != INVALID_FILE_ATTRIBUTES;
    }
    free(pc);
  }
#endif
  test_calls("good", want_aot);
  test_calls("good_w3", false);
  CHECK(!memcmp(g_stops[0], g_stops[1], sizeof g_stops[0]), "both pools stop at the same gas and depth points");
  test_bake("good");
  test_stress("good", per_thread);
  g_root = std::string(dir) + "\\pure_tmp";
  test_manifest();
  test_hurt();
  test_curve();
  test_path();
  test_hit();
  test_cell();
#if HOD_WASM_AOT
  if (want_aot) {
    T* t = load({{"dmg", "good", "damage_formula", "dmg"}});
    CHECK(g_log.find("AOT: pure pool good on the compiled tier (16 instances)") != std::string::npos,
          "the compiled pool says so in the log");
    drop(t);
    // a tampered .aot (one byte flipped, its .fnv kept): the whole pool on wasm3, the same answers
    uint32_t pl = 0;
    const char* e = nullptr;
    uint8_t* pc = wasm_inject_pure(g_good.data(), (uint32_t)g_good.size(), &pl, &e);
    wchar_t d[MAX_PATH], p[MAX_PATH + 48];
    GetEnvironmentVariableW(L"HOD_WASM_AOT_DIR", d, MAX_PATH);
    _snwprintf_s(p, _countof(p), _TRUNCATE, L"%s\\%016llx.aot", d, (unsigned long long)wi_fnv64(pc, pl));
    free(pc);
    FILE* f = _wfopen(p, L"r+b");
    int c = f ? (fseek(f, 200, SEEK_SET), fgetc(f)) : -1;
    if (f) fseek(f, 200, SEEK_SET), fputc(c ^ 0x5A, f), fclose(f);
    t = load({{"dmg", "good", "damage_formula", "dmg"}});
    CHECK(t->ok && !compiled(t, 0) && g_log.find("pure pool good") != std::string::npos &&
              g_log.find("runs on wasm3") != std::string::npos,
          "a tampered .aot: the whole pool on wasm3, logged");
    double o = 0, r = ref_dmg(12.5, 3, 4);
    CHECK(t->ok && call(t, 0, 12.5, 3, 4, &o) && !memcmp(&o, &r, 8), "the fallback pool answers the same");
    drop(t);
    if ((f = _wfopen(p, L"r+b"))) fseek(f, 200, SEEK_SET), fputc(c, f), fclose(f);
  }
#endif
  CHECK(g_pure_damage.load() == 0, "every pool closed");
  printf("%d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
