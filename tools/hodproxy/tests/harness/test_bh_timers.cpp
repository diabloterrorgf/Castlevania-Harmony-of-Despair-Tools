// Tests of the timers (tools/hodproxy/behaviour/bh_timers.h and their parts in bh_api.h / bh_lua.h): hod.after,
// hod.every, hod.cancel, ticks and order, the 256 cap, the registrations rule (a stopped entry's timers are
// discarded), stage timers, a failing timer, the WASM imports. Run from tools\hodproxy\tests\harness (opens out\timermod.wasm).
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
static bool logged(const char* s) { return g_log.find(s) != std::string::npos; }

struct T {
  Mod mod;
  LuaMod* lm;
  bool ok;
};
static T* mk(const char* script) {
  T* t = new T();
  mod_init(t->mod, "t", 0, sink);
  g_lm_open_api = api_open_lua;
  t->lm = lm_new(&t->mod);
  ScriptSrc s = {"main", script, strlen(script)};
  g_log.clear();
  t->mod.loading = true;
  t->ok = t->lm && lm_load(t->lm, &s, 1);
  t->mod.loading = false;
  if (!t->ok) printf("  (lua: %s %s)\n", t->lm ? t->lm->last_error : "", g_log.c_str());
  return t;
}
static void rm(T* t) {
  lm_close(t->lm);
  delete t;
}
static lua_Integer gint(T* t, const char* name) {
  lua_getglobal(t->lm->L, name);
  lua_Integer v = lua_tointeger(t->lm->L, -1);
  lua_pop(t->lm->L, 1);
  return v;
}
static std::string gstr(T* t, const char* name) {
  lua_getglobal(t->lm->L, name);
  const char* s = lua_tostring(t->lm->L, -1);
  std::string r = s ? s : "";
  lua_pop(t->lm->L, 1);
  return r;
}
static void ticks(T* t, int n) {
  for (int i = 0; i < n; i++) timers_run(t->mod, t->lm);
}
static int used_slots(const Mod& m) {
  int n = 0;
  for (int i = 0; i < m.timers.cap; i++) n += m.timers.t[i].kind != TK_FREE;
  return n;
}
static EntryResult emit(T* t, uint8_t ev) {
  lm_emit(t->lm, ev, nullptr, 0, nullptr, nullptr, nullptr);
  return ENTRY_OK;
}

static void test_lua() {
  // after: fires once at its tick
  T* t = mk("n = 0 id = hod.after(0.5, function(i) n = n + 1 got = i end)");
  CHECK(t->ok && gint(t, "id") > 0, "after: returns an id");
  ticks(t, 29);
  CHECK(gint(t, "n") == 0, "after: not before its tick (29 of 30)");
  ticks(t, 1);
  CHECK(gint(t, "n") == 1 && gint(t, "got") == gint(t, "id"), "after: fires at tick 30 with its id");
  ticks(t, 100);
  CHECK(gint(t, "n") == 1, "after: once");
  CHECK(used_slots(t->mod) == 0, "after: its slot is released (swept)");
  rm(t);
  // every: each period
  t = mk("n = 0 m = 0 hod.every(0.1, function() n = n + 1 end) hod.every(1/60, function() m = m + 1 end)");
  ticks(t, 18);
  CHECK(gint(t, "n") == 3 && gint(t, "m") == 18, "every: at 6, 12, 18; 1/60 each tick");
  rm(t);
  // rounding: 0.05 s = 3 ticks; 0.051 s rounds up to 4
  t = mk("a = 0 b = 0 hod.after(0.05, function() a = 1 end) hod.after(0.051, function() b = 1 end)");
  ticks(t, 3);
  CHECK(gint(t, "a") == 1 && gint(t, "b") == 0, "ticks: 0.05 s is 3 ticks, 0.051 s more");
  ticks(t, 1);
  CHECK(gint(t, "b") == 1, "ticks: 0.051 s is 4 ticks");
  rm(t);
  // order: (due, id)
  t = mk("s = '' hod.after(2/60, function() s = s .. 'c' end) hod.after(1/60, function() s = s .. 'a' end)"
         " hod.after(1/60, function() s = s .. 'b' end)");
  ticks(t, 2);
  CHECK(gint(t, "s") == 0 && gstr(t, "s") == "abc", "order: by due tick, then by id");
  rm(t);
  // cancel
  t = mk("n = 0 id = hod.after(1/60, function() n = n + 1 end) c1 = hod.cancel(id) c2 = hod.cancel(id)"
         " c3 = hod.cancel(12345)");
  ticks(t, 5);
  lua_State* L = t->lm->L;
  lua_getglobal(L, "c1");
  lua_getglobal(L, "c2");
  lua_getglobal(L, "c3");
  CHECK(lua_toboolean(L, -3) && !lua_toboolean(L, -2) && !lua_toboolean(L, -1), "cancel: true once, then false");
  lua_pop(L, 3);
  CHECK(gint(t, "n") == 0 && used_slots(t->mod) == 0, "cancel: never fires, slot released at once");
  rm(t);
  // an every that cancels itself; a timer that makes a timer
  t = mk("n = 0 k = 0 hod.every(1/60, function(id) n = n + 1 if n == 3 then hod.cancel(id) end end)"
         " hod.after(1/60, function() hod.after(1/60, function() k = k + 1 end) end)");
  ticks(t, 1);
  CHECK(gint(t, "k") == 0, "nested: a timer made in a timer waits for a later tick");
  ticks(t, 9);
  CHECK(gint(t, "n") == 3 && gint(t, "k") == 1, "self-cancel stops at 3; the nested timer fired");
  rm(t);
  // ranges and arguments
  t = mk(R"(
    local function bad(f, ...) local ok, e = pcall(f, ...) return not ok and e or "accepted" end
    e1 = bad(hod.after, 0, print) e2 = bad(hod.after, 1/120, print) e3 = bad(hod.after, 0/0, print)
    e4 = bad(hod.every, 1e9, print) e5 = bad(hod.after, 1, 5) e6 = bad(hod.after, "x", print)
    ok7 = bad(hod.after, 1/60, print) e8 = bad(hod.cancel, "x")
  )");
  CHECK(gstr(t, "e1").find("from 1/60") != std::string::npos && gstr(t, "e2").find("from 1/60") != std::string::npos &&
            gstr(t, "e3").find("from 1/60") != std::string::npos && gstr(t, "e4").find("from 1/60") != std::string::npos,
        "range: 0, 1/120, NaN, 1e9 s refused");
  CHECK(gstr(t, "e5").find("function expected") != std::string::npos &&
            gstr(t, "e6").find("number expected") != std::string::npos && gstr(t, "ok7") == "accepted" &&
            gstr(t, "e8").find("number expected") != std::string::npos,
        "arguments: function and number checked; 1/60 accepted");
  rm(t);
  // the cap: 256 per mod
  t = mk("ids = {} for i = 1, 256 do ids[i] = hod.after(10, print) end"
         " ok1, e1 = pcall(hod.after, 10, print) hod.cancel(ids[1]) ok2 = pcall(hod.after, 10, print)");
  lua_getglobal(t->lm->L, "ok1");
  lua_getglobal(t->lm->L, "ok2");
  CHECK(t->ok && !lua_toboolean(t->lm->L, -2) && lua_toboolean(t->lm->L, -1) &&
            gstr(t, "e1").find("more than 256") != std::string::npos,
        "cap: the 257th refused; a cancel makes room");
  lua_pop(t->lm->L, 2);
  rm(t);
  // the registrations rule: a timer made in an entry stopped by the time guard is discarded (a huge instruction
  // budget so the 5 ms CPU guard stops it first: a survivable stop)
  t = mk("n = 0 function f() hod.after(1/60, function() n = n + 1 end) if spin then"
         " local x = 0 while true do x = x + 1 end end end");
  lua_pushboolean(t->lm->L, 1);
  lua_setglobal(t->lm->L, "spin");
  g_log.clear();
  EntryResult r = lm_call_global(t->lm, "f", 0, 0, 1000000000000LL, 5);
  CHECK(r == ENTRY_STOP_TIME && !t->mod.off.load(), "stop: the entry was time-stopped (survivable)");
  ticks(t, 3);
  CHECK(gint(t, "n") == 0 && used_slots(t->mod) == 0, "stop: its timer is discarded and released");
  lua_pushboolean(t->lm->L, 0);
  lua_setglobal(t->lm->L, "spin");
  CHECK(lm_call_global(t->lm, "f", 0, 0, kHandlerBudget, kHandlerCpuMs) == ENTRY_OK, "stop: then a clean entry");
  ticks(t, 1);
  CHECK(gint(t, "n") == 1, "stop: an entry that returns keeps its timer");
  rm(t);
  // a handler's timer is settled when its entry ends
  t = mk("n = 0 hod.on('frame', function() hod.after(1/60, function() n = n + 1 end) end)"
         " function g() hod.after(1/60, function() n = n + 10 end) end");
  lm_emit(t->lm, EV_FRAME, nullptr, 0, nullptr, nullptr, nullptr);
  CHECK(t->mod.timers.npending == 0, "stop: no timer left pending after the entry");
  ticks(t, 1);
  CHECK(gint(t, "n") == 1, "stop: a handler's timer fires");
  // stage timers: made outside the load, dropped at stage_end; load timers stay
  rm(t);
  t = mk("a = 0 b = 0 hod.every(1/60, function() a = a + 1 end)"
         " hod.on('stage_start', function() end)"
         " hod.on('frame', function() if not made then made = true hod.every(1/60, function() b = b + 1 end) end end)");
  emit(t, EV_STAGE_START);
  emit(t, EV_FRAME);
  ticks(t, 2);
  emit(t, EV_STAGE_END);
  ticks(t, 2);
  CHECK(gint(t, "a") == 4 && gint(t, "b") == 2, "stage: a frame's timer stops at stage_end, the load's goes on");
  CHECK(used_slots(t->mod) == 1, "stage: the stage timer's slot is released");
  rm(t);
  // a stage timer from a stage without stage_end is dropped at the next stage_start
  t = mk("b = 0 hod.on('stage_start', function() if not made then made = true"
         " hod.every(1/60, function() b = b + 1 end) end end)");
  emit(t, EV_STAGE_START);
  ticks(t, 2);
  emit(t, EV_STAGE_START);
  ticks(t, 2);
  CHECK(gint(t, "b") == 2, "stage: a new stage_start drops the last stage's timers");
  rm(t);
  // a failing timer turns the mod off; nothing fires after
  t = mk("n = 0 hod.after(1/60, function() error('boom') end) hod.every(1/60, function() n = n + 1 end)");
  g_log.clear();
  ticks(t, 3);
  CHECK(t->mod.off.load() && logged("boom") && gint(t, "n") <= 1, "error: a timer's error turns the mod off");
  rm(t);
  // an off mod's timers don't run
  t = mk("n = 0 hod.every(1/60, function() n = n + 1 end)");
  t->mod.off.store(true);
  ticks(t, 3);
  CHECK(gint(t, "n") == 0, "off: nothing fires");
  rm(t);
  // a load that fails keeps no timers (the mod is off anyway); a load timer from a good script stays
  t = mk("hod.after(1/60, print) error('x')");
  CHECK(!t->ok && t->mod.off.load(), "load: a failing load");
  rm(t);
}

// --- WASM -------------------------------------------------------------------------------------------------------------

static std::vector<uint8_t> g_mod;
struct W {
  Mod mod;
  WasmMod* wm;
};
static W* wmk() {
  W* w = new W();
  mod_init(w->mod, "w", 0, sink);
  g_log.clear();
  w->mod.loading = true;
  w->wm = wm_load(&w->mod, g_mod.data(), (uint32_t)g_mod.size(), api_link_wasm, nullptr);
  if (w->wm && !w->mod.off.load()) wm_call(w->wm, "hod_init", 0, nullptr, kWasmLoadUnits, 200, nullptr);
  w->mod.loading = false;
  if (!w->wm || w->mod.off.load()) printf("  (wasm load: %s)\n", g_log.c_str());
  return w;
}
static void wrm(W* w) {
  wm_close(w->wm);
  delete w;
}
static int32_t wi(W* w, const char* fn, std::vector<int32_t> a = {}) {
  const void* av[4];
  for (size_t i = 0; i < a.size(); i++) av[i] = &a[i];
  IM3Function f = nullptr;
  if (wm_call(w->wm, fn, (uint32_t)a.size(), av, kWasmHandlerUnits, 200, &f) != WCALL_OK) return INT32_MIN;
  int32_t r = 0;
  const void* rv[1] = {&r};
  if (m3_GetRetCount(f) == 1) wm_get_results(w->wm, f, 1, rv);
  return r;
}
static void wticks(W* w, int n) {
  for (int i = 0; i < n; i++) timers_run(w->mod, nullptr);
}

static void test_wasm() {
  FILE* f = fopen("out\\timermod.wasm", "rb");
  if (!f) {
    CHECK(false, "wasm: out\\timermod.wasm (run from tools\\hodproxy\\tests\\harness)");
    return;
  }
  uint8_t tmp[65536];
  size_t n = fread(tmp, 1, sizeof tmp, f);
  fclose(f);
  g_mod.assign(tmp, tmp + n);
  W* w = wmk();
  CHECK(w->wm && !w->mod.off.load() && wi(w, "init_id") > 0, "wasm: hod_init registers a timer");
  wticks(w, 59);
  CHECK(wi(w, "count") == 0, "wasm: the init timer waits 60 ticks");
  wticks(w, 1);
  CHECK(wi(w, "count") == 1 && wi(w, "last") == wi(w, "init_id"), "wasm: it fires with its id");
  wi(w, "reset");
  int32_t id = wi(w, "every_cb", {2});
  wticks(w, 6);
  CHECK(id > 0 && wi(w, "count") == 3, "wasm: every 2 ticks");
  CHECK(wi(w, "cancel", {id}) == 1 && wi(w, "cancel", {id}) == 0, "wasm: cancel 1 then 0");
  wticks(w, 6);
  CHECK(wi(w, "count") == 3, "wasm: cancelled");
  wi(w, "reset");
  wi(w, "every_self");
  wticks(w, 10);
  CHECK(wi(w, "count") == 3, "wasm: an every that cancels itself");
  CHECK(used_slots(w->mod) == 0, "wasm: no slots left in use");
  wrm(w);
  w = wmk();
  CHECK(wi(w, "after_bad_sig") == INT32_MIN && logged("void(i32)") && w->mod.off.load(), "wasm: a wrong signature traps");
  wrm(w);
  w = wmk();
  CHECK(wi(w, "after_bad_index") == INT32_MIN && logged("table") && w->mod.off.load(), "wasm: a bad index traps");
  wrm(w);
  w = wmk();
  CHECK(wi(w, "after_too_soon") == INT32_MIN && logged("from 1/60") && w->mod.off.load(), "wasm: under 1/60 s traps");
  wrm(w);
  w = wmk();
  wi(w, "after_boom");
  wticks(w, 2);
  CHECK(w->mod.off.load() && logged("WebAssembly trap"), "wasm: a trapping timer turns the mod off");
  wrm(w);
  w = wmk();
  int k = 0;
  while (k < 300 && wi(w, "after_cb", {600}) != INT32_MIN) k++;
  CHECK(k == 255 && logged("more than 256"), "wasm: 256 timers per mod (the init timer is one)");
  wrm(w);
}

int main() {
  setvbuf(stdout, nullptr, _IONBF, 0);
  thread_init();
  clock_calibrate();
  test_lua();
  test_wasm();
  printf("%d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
