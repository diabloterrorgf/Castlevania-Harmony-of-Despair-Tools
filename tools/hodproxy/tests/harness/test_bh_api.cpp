// Tests of the hod.* API's first part (tools/hodproxy/behaviour/bh_api.h): hod.log/print formatting and metering,
// hod.on registration rules, lm_emit order/filters/results/stops, rand and math, the WASM imports.
#include <windows.h>
#include <cstdio>
#include <string>
#include <vector>
#include <algorithm>
#include "../../../../tools/hodproxy/behaviour/bh_thread.h"
#include "../../../../tools/hodproxy/behaviour/bh_api.h"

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
static T* mk(const char* script, const char* id = "t") {
  T* t = new T();
  mod_init(t->mod, id, 0, sink);
  t->lm = lm_new(&t->mod);
  ScriptSrc s = {"main", script, strlen(script)};
  t->ok = t->lm && lm_load(t->lm, &s, 1);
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
static bool load_fails(const char* script, const char* msg) {
  g_log.clear();
  T* t = mk(script);
  bool r = !t->ok && t->mod.off.load() && (!msg || logged(msg));
  rm(t);
  return r;
}

static void test_log() {
  g_log.clear();
  T* t = mk("hod.log('info', 'hi', 1, 2.5, true, nil, {})\n"
            "hod.log('debug', 'hidden')\n"
            "print('p', 3)\n"
            "hod.log('warn', 'a\\nb\\0c')\n"
            "local mt = {__tostring = function() seen = 1 return 'x' end}\n"
            "hod.log('error', setmetatable({}, mt))\n");
  CHECK(t->ok, "log script loads");
  CHECK(logged("t: [info] ") && logged(" - main:1: hi\t1\t2.5\ttrue\tnil\t<table>"), "log: prefix and values");
  CHECK(logged(" t=") && logged(" - - main:1: hi"), "log: the tick and owner columns (t=<frame>, - outside a player's update)");
  CHECK(!logged("hidden"), "log: debug lines dropped outside debug mode");
  CHECK(logged("- main:3: p\t3"), "print = hod.log('info')");
  CHECK(logged("[warn]") && logged("main:4: a b c"), "log: control characters become spaces");
  CHECK(logged("[error]") && logged("main:6: <table>") && gint(t, "seen") == 0, "log: no __tostring");
  CHECK(lua_getglobal(t->lm->L, "hod") == LUA_TTABLE, "hod table");
  lua_getfield(t->lm->L, -1, "api");
  CHECK(lua_tointeger(t->lm->L, -1) == 1, "hod.api = 1");
  lua_pop(t->lm->L, 2);
  rm(t);
  CHECK(load_fails("hod.log('loud', 'x')", "invalid option 'loud'"), "log: bad level raises");
  CHECK(load_fails("hod.log()", nullptr), "log: no level raises");
  g_log.clear();
  t = mk("hod.log('info', string.rep('x', 5000))\nlocal a = {} for i = 1, 300 do a[i] = 'y' end\n"
         "hod.log('info', table.unpack(a))");
  CHECK(t->ok, "long log loads");
  size_t p = g_log.find(": xxx"), e = g_log.find('\n', p);
  CHECK(p != std::string::npos && e - p - 2 == 4096 + 3 && g_log.compare(e - 3, 3, "...") == 0,
        "log: 4 KB then ...");
  size_t p2 = g_log.find(": y\t"), e2 = g_log.find('\n', p2);
  size_t ys = 0;
  for (size_t k = p2; k < e2; k++) ys += g_log[k] == 'y';
  CHECK(p2 != std::string::npos && ys == 256 && g_log.compare(e2 - 3, 3, "...") == 0, "log: 256 values then ...");
  rm(t);
  // metering: a handler logging 4 KB lines stops far sooner than one logging short lines (64 KB log cap or not)
  // (the string is made once at load: the loop's cost is the log call; 8 + 4099/16 = 264 per 4 KB line)
  auto iters = [](const char* what) {
    std::string s = std::string("n = 0\nS = string.rep('z', 4096)\nfunction h() for i = 1, 1e9 do n = i "
                                "hod.log('info', ") + what + ") end end";
    T* t = mk(s.c_str());
    lm_call_global(t->lm, "h", 0, 0, kHandlerBudget, 1000.0);
    lua_Integer n = gint(t, "n");
    rm(t);
    return n;
  };
  lua_Integer big = iters("S"), little = iters("'z'");
  printf("  log metering: %lld calls of 4 KB, %lld of 1 byte in one handler budget\n", (long long)big,
         (long long)little);
  CHECK(big > 400 && big < 900 && little > big * 8, "log: output bytes are charged (~264 per 4 KB line)");
}

static void test_on() {
  CHECK(load_fails("hod.on('nope', function() end)", "unknown event 'nope'"), "on: unknown event");
  CHECK(load_fails("hod.on('frame')", nullptr), "on: no function");
  CHECK(load_fails("hod.on('frame', function() end, {ordr = 1})", "unknown option 'ordr'"), "on: option typo");
  CHECK(load_fails("hod.on('frame', function() end, {order = 1.5})", "order must be an integer"), "on: order");
  CHECK(load_fails("hod.on('frame', function() end, {order = 2000000})", "order must be"), "on: order range");
  CHECK(load_fails("hod.on('frame', function() end, {filter = {kind = 1}})", "filter key 'kind'"),
        "on: filter key the event doesn't read");
  CHECK(load_fails("hod.on('frame', function() end, {filter = 3})", "filter must be a table"), "on: filter type");
  CHECK(load_fails("hod.on('net:ping', function() end)", "use hod.net.on(name, fn)"), "on: net events go through hod.net.on");
  CHECK(load_fails("hod.on('state_enter', function() end)", "for a mod's host characters only"), "on: state hooks need a host character");
  CHECK(load_fails("for i = 1, 65 do hod.on('frame', function() end) end", "more than 64 handlers"), "on: 64 cap");
  g_log.clear();
  T* t = mk("for i = 1, 64 do hod.on('tick', function() end) end");
  CHECK(t->ok && t->lm->nhandlers == 64, "on: 64 handlers fit");
  rm(t);

  // order: by order, then registration; results; filters; registration closed outside load / stage_start
  g_log.clear();
  t = mk("seq = ''\n"
         "hod.on('frame', function(p, dt) seq = seq .. 'a' return 1 end, {order = 5})\n"
         "hod.on('frame', function(p, dt) seq = seq .. 'b' return 2 end, {order = -1})\n"
         "hod.on('frame', function(p, dt) seq = seq .. 'c' return 3 end, {order = 5})\n"
         "hod.on('frame', function(p, dt) seq = seq .. 'd' .. tostring(dt) return 4 end)\n"
         "hod.on('frame', function(p, dt) seq = seq .. 'f' end, {filter = {player = true}})\n"
         "hod.on('tick', function() hod.on('frame', function() end) end)\n"
         "hod.on('stage_start', function() hod.on('stage_end', function() seq = seq .. 'E' end) end)\n");
  CHECK(t->ok, "on: script loads");
  EmitArg args[2];
  args[0].t = EmitArg::NIL;
  args[1].t = EmitArg::INT;
  args[1].i = 7;
  lua_Integer sum = 0;
  auto add = [](lua_State* L, void* ud) {
    int isnum = 0;
    lua_Integer v = lua_tointegerx(L, -1, &isnum);
    if (isnum) *(lua_Integer*)ud += v;
  };
  int ran = lm_emit(t->lm, EV_FRAME, args, 2, nullptr, add, &sum);
  CHECK(ran == 4 && gstr(t, "seq") == "bd7ac" && sum == 10,
        "emit: by order then registration, args, results; a filtered handler skipped");
  auto yes = [](lua_State* L, void*) {
    lua_getfield(L, -1, "player");
    bool r = lua_toboolean(L, -1);
    lua_pop(L, 1);
    return r;
  };
  lua_getglobal(t->lm->L, "seq");   // (reset seq inside a call: use the Lua API directly here, test only)
  lua_pop(t->lm->L, 1);
  ran = lm_emit(t->lm, EV_FRAME, args, 2, yes, nullptr, nullptr);
  CHECK(ran == 5 && gstr(t, "seq") == "bd7acbd7fac", "emit: a matching filter runs the handler");
  CHECK(lm_emit(t->lm, EV_DEATH, nullptr, 0, nullptr, nullptr, nullptr) == 0, "emit: an event without handlers");
  g_log.clear();
  ran = lm_emit(t->lm, EV_TICK, nullptr, 0, nullptr, nullptr, nullptr);
  CHECK(ran == 0 && t->mod.off.load() && logged("only while the mod loads or in stage_start"),
        "emit: hod.on in a tick handler raises (the mod off)");
  CHECK(lm_emit(t->lm, EV_FRAME, args, 2, nullptr, nullptr, nullptr) == 0, "emit: an off mod runs nothing");
  rm(t);

  t = mk("seq = ''\nhod.on('stage_start', function() hod.on('stage_end', function() seq = seq .. 'E' end) end)");
  CHECK(lm_emit(t->lm, EV_STAGE_START, nullptr, 0, nullptr, nullptr, nullptr) == 1 &&
            lm_emit(t->lm, EV_STAGE_END, nullptr, 0, nullptr, nullptr, nullptr) == 1 && gstr(t, "seq") == "E",
        "emit: hod.on is open during stage_start");
  CHECK(!t->lm->reg_open, "emit: closed again after stage_start");
  CHECK(t->lm->nhandlers == 1, "emit: stage_start registrations dropped after stage_end");
  for (int st = 0; st < 100; st++) lm_emit(t->lm, EV_STAGE_START, nullptr, 0, nullptr, nullptr, nullptr),
                                   lm_emit(t->lm, EV_STAGE_END, nullptr, 0, nullptr, nullptr, nullptr);
  CHECK(!t->mod.off.load() && t->lm->nhandlers == 1 && gstr(t, "seq").size() == 101,
        "emit: 100 stages, each registering again, stay under the cap");
  rm(t);

  // stage registrations go without a stage_end handler too, and a stage without stage_end is cleared at the next start
  t = mk("n = 0\nhod.on('stage_start', function() hod.on('frame', function() n = n + 1 end) end)");
  for (int st = 0; st < 70; st++) {
    lm_emit(t->lm, EV_STAGE_START, nullptr, 0, nullptr, nullptr, nullptr);
    lm_emit(t->lm, EV_FRAME, nullptr, 0, nullptr, nullptr, nullptr);
    if (st % 2) lm_emit(t->lm, EV_STAGE_END, nullptr, 0, nullptr, nullptr, nullptr);
  }
  CHECK(!t->mod.off.load() && t->lm->nhandlers <= 2 && gint(t, "n") == 70,
        "70 stages without stage_end handlers: one frame handler per stage, no pile-up");
  rm(t);

  // a nested emit whose handler is filtered out doesn't hide the outer handler's result (review round 1)
  t = mk("hod.on('frame', function() nest() return 5 end)\n"
         "hod.on('tick', function() end, {filter = {player = true}})");
  static LuaMod* s_lm;
  s_lm = t->lm;
  lua_pushcfunction(t->lm->L, [](lua_State*) -> int {
    lm_emit(s_lm, EV_TICK, nullptr, 0, [](lua_State*, void*) { return false; }, nullptr, nullptr);
    return 0;
  });
  lua_setglobal(t->lm->L, "nest");
  lua_Integer got = 0;
  ran = lm_emit(t->lm, EV_FRAME, nullptr, 0, nullptr, add, &got);
  CHECK(ran == 1 && got == 5, "emit: a nested emit with a skipped handler keeps the outer result");
  rm(t);

  // hod.on inside a frame handler emitted from stage_start is refused (open for stage_start's own handlers only)
  g_log.clear();
  t = mk("hod.on('stage_start', function() nest2() end)\nhod.on('frame', function() hod.on('tick', print) end)");
  s_lm = t->lm;
  lua_pushcfunction(t->lm->L, [](lua_State*) -> int {
    lm_emit(s_lm, EV_FRAME, nullptr, 0, nullptr, nullptr, nullptr);
    return 0;
  });
  lua_setglobal(t->lm->L, "nest2");
  lm_emit(t->lm, EV_STAGE_START, nullptr, 0, nullptr, nullptr, nullptr);
  CHECK(logged("only while the mod loads or in stage_start"), "emit: hod.on closed in events nested in stage_start");
  rm(t);

  g_log.clear();
  t = mk("hod.on('stage_start', function() local t0 = os and 0 or 0 while true do end end)");
  CHECK(lm_emit(t->lm, EV_STAGE_START, nullptr, 0, nullptr, nullptr, nullptr) == 0 && t->mod.off.load(),
        "emit: a stopped stage_start turns the mod off");
  rm(t);

  // a survivable time stop in stage_start is fatal too (v0.17)
  g_log.clear();
  t = mk("function slow() local x = 0 for i = 1, 1e12 do x = x + 1 end end\n"
         "hod.on('stage_start', slow)");
  t->lm->budget_left = 0;
  {
    // a 1 ms CPU guard so the time stop comes before the budget
    lua_pushcfunction(t->lm->L, lm_tramp_handler);
    t->lm->call_handler = 0;
    t->lm->emit_ctx = nullptr;
    t->lm->reg_open = true;
    t->lm->cur_event = EV_STAGE_START;
    EntryResult r = lm_call(t->lm, 0, 1, 1ll << 40, 1.0);
    CHECK(r == ENTRY_STOP_TIME, "a 1 ms guard gives a time stop (setup)");
  }
  rm(t);

  g_log.clear();
  t = mk("hod.on('frame', function() error('boom') end)\nhod.on('frame', function() ran2 = 1 end, {order = 1})");
  CHECK(lm_emit(t->lm, EV_FRAME, nullptr, 0, nullptr, nullptr, nullptr) == 0 && t->mod.off.load() &&
            logged("boom") && gint(t, "ran2") == 0,
        "emit: an error turns the mod off and stops the rest");
  rm(t);
}

static void test_rand_math() {
  g_log.clear();
  T* t = mk("lo, hi, seen = 1, 0, {}\n"
            "for i = 1, 2000 do local r = hod.rand() if r < lo then lo = r end if r > hi then hi = r end end\n"
            "for i = 1, 600 do seen[hod.rand_int(1, 6)] = true end\n"
            "nseen = 0 for k, v in pairs(seen) do if k >= 1 and k <= 6 then nseen = nseen + 1 else nseen = -99 end end\n"
            "big = hod.rand_int(-2^51, 2^51)\n"
            "same = hod.rand_int(4, 4)\n"
            "l = hod.lerp(10, 20, 0.25) c = hod.clamp(5, 0, 3) d = hod.dist(0, 0, 3, 4)\n"
            "df = hod.deferred()");
  CHECK(t->ok, "rand script loads");
  lua_State* L = t->lm->L;
  lua_getglobal(L, "lo");
  lua_getglobal(L, "hi");
  CHECK(lua_tonumber(L, -2) >= 0 && lua_tonumber(L, -2) < 0.01 && lua_tonumber(L, -1) < 1 &&
            lua_tonumber(L, -1) > 0.99,
        "rand: [0, 1)");
  lua_pop(L, 2);
  CHECK(gint(t, "nseen") == 6 && gint(t, "same") == 4, "rand_int: every value of 1-6, a = b");
  lua_getglobal(L, "l");
  lua_getglobal(L, "c");
  lua_getglobal(L, "d");
  CHECK(lua_tonumber(L, -3) == 12.5 && lua_tonumber(L, -2) == 3 && lua_tonumber(L, -1) == 5, "lerp, clamp, dist");
  lua_pop(L, 3);
  lua_getglobal(L, "df");
  CHECK(lua_isboolean(L, -1) && lua_toboolean(L, -1), "deferred() is true at load (outside an owner's update)");
  lua_pop(L, 1);
  rm(t);
  CHECK(load_fails("hod.rand_int(5, 1)", "a > b"), "rand_int: a > b");
  CHECK(load_fails("hod.rand_int(math.mininteger, math.maxinteger)", "over 2^53"), "rand_int: range");
  CHECK(load_fails("hod.rand_int(1.5, 3)", nullptr), "rand_int: integers only");
  CHECK(load_fails("hod.clamp(1, 3, 2)", "lo > hi"), "clamp: lo > hi");
  CHECK(load_fails("hod.clamp(1, 0/0, 2)", "lo > hi"), "clamp: NaN bound");
  CHECK(load_fails("math.random()", nullptr), "math.random is gone");
}

// --- WASM ---------------------------------------------------------------------------------------------------------
typedef std::vector<uint8_t> Bytes;
static void leb(Bytes& b, uint32_t v) {
  do {
    uint8_t c = v & 0x7f;
    v >>= 7;
    b.push_back(c | (v ? 0x80 : 0));
  } while (v);
}
static void sec(Bytes& m, uint8_t id, const Bytes& body) {
  m.push_back(id);
  leb(m, (uint32_t)body.size());
  m.insert(m.end(), body.begin(), body.end());
}
static void name(Bytes& b, const char* s) {
  leb(b, (uint32_t)strlen(s));
  b.insert(b.end(), s, s + strlen(s));
}
// imports hod.<imp> with type `imp_type`, hod_init calls it with `call` (instructions before the call)
static Bytes wasm_with_import(const char* imp, const Bytes& imp_type, const Bytes& call, bool drop_result) {
  Bytes m = {0x00, 0x61, 0x73, 0x6D, 0x01, 0x00, 0x00, 0x00}, b;
  b.push_back(0x02);
  b.insert(b.end(), imp_type.begin(), imp_type.end());
  b.insert(b.end(), {0x60, 0x00, 0x00});
  sec(m, 1, b);
  b.clear();
  b.push_back(0x01);
  name(b, "hod");
  name(b, imp);
  b.insert(b.end(), {0x00, 0x00});
  sec(m, 2, b);
  sec(m, 3, Bytes{0x01, 0x01});
  sec(m, 5, Bytes{0x01, 0x01, 0x01, 0x01});
  b.clear();
  b.push_back(0x01);
  name(b, "hod_init");
  b.insert(b.end(), {0x00, 0x01});
  sec(m, 7, b);
  Bytes body = {0x00};
  body.insert(body.end(), call.begin(), call.end());
  body.insert(body.end(), {0x10, 0x00});
  if (drop_result) body.push_back(0x1A);
  body.push_back(0x0B);
  b.clear();
  b.push_back(0x01);
  leb(b, (uint32_t)body.size());
  b.insert(b.end(), body.begin(), body.end());
  sec(m, 10, b);
  b.clear();
  b.insert(b.end(), {0x01, 0x00, 0x41, 0x00, 0x0B});
  name(b, "hello");
  sec(m, 11, b);
  return m;
}
static Bytes f64c(double d) {
  Bytes b = {0x44};
  uint8_t x[8];
  memcpy(x, &d, 8);
  b.insert(b.end(), x, x + 8);
  return b;
}
static bool wasm_init(const Bytes& m, const char* expect_log, bool expect_ok) {
  g_log.clear();
  Mod mod;
  mod_init(mod, "w", 0, sink);
  WasmMod* wm = wm_load(&mod, m.data(), (uint32_t)m.size(), api_link_wasm, nullptr);
  bool ok = wm && !mod.off.load() && wm_call(wm, "hod_init", 0, nullptr, kWasmLoadUnits, 200, nullptr) == WCALL_OK;
  wm_close(wm);
  if (ok != expect_ok) printf("  (wasm log: %s)\n", g_log.c_str());
  return ok == expect_ok && (!expect_log || logged(expect_log));
}

static void test_wasm() {
  Bytes logt = {0x60, 0x03, 0x7F, 0x7F, 0x7F, 0x00};
  CHECK(wasm_init(wasm_with_import("log", logt, {0x41, 0x01, 0x41, 0x00, 0x41, 0x05}, false), "[info]", true) &&
            logged("wasm: hello"),
        "wasm: hod.log");
  CHECK(wasm_init(wasm_with_import("log", logt, {0x41, 0x00, 0x41, 0x00, 0x41, 0x05}, false), nullptr, true) &&
            !logged("hello"),
        "wasm: debug lines dropped");
  CHECK(wasm_init(wasm_with_import("log", logt, {0x41, 0x07, 0x41, 0x00, 0x41, 0x05}, false), "level is 0-3", false),
        "wasm: bad level traps");
  CHECK(wasm_init(wasm_with_import("log", logt, {0x41, 0x01, 0x41, 0xF0, 0xFF, 0x03, 0x41, 0x20}, false), nullptr,
                  false),
        "wasm: log past memory traps");
  CHECK(wasm_init(wasm_with_import("log", logt, {0x41, 0x01, 0x41, 0x00, 0x41, 0x7F}, false), nullptr, false),
        "wasm: negative length traps");
  Bytes randt = {0x60, 0x00, 0x01, 0x7C};
  CHECK(wasm_init(wasm_with_import("rand", randt, {}, true), nullptr, true), "wasm: hod.rand");
  Bytes rit = {0x60, 0x02, 0x7C, 0x7C, 0x01, 0x7C};
  Bytes ok_args = f64c(1), bad_args = f64c(5);
  Bytes six = f64c(6), one = f64c(1), half = f64c(1.5);
  ok_args.insert(ok_args.end(), six.begin(), six.end());
  bad_args.insert(bad_args.end(), one.begin(), one.end());
  Bytes frac = half;
  frac.insert(frac.end(), six.begin(), six.end());
  CHECK(wasm_init(wasm_with_import("rand_int", rit, ok_args, true), nullptr, true), "wasm: hod.rand_int");
  CHECK(wasm_init(wasm_with_import("rand_int", rit, bad_args, true), "a <= b", false), "wasm: rand_int a > b traps");
  CHECK(wasm_init(wasm_with_import("rand_int", rit, frac, true), nullptr, false), "wasm: rand_int 1.5 traps");
  CHECK(wasm_init(wasm_with_import("nosuch", randt, {}, true), nullptr, false), "wasm: unknown hod import refused");
  CHECK(wasm_init(wasm_with_import("rand", rit, ok_args, true), "could not be linked", false),
        "wasm: wrong import signature refused");
}

// The names under the global `hod` (two levels) with their Lua types, one "name type" a line, sorted: written to
// out/hod_names.txt for tools/hodlib/gen_hod_names.py (the static name check's list, hod_names.json)
static void test_debug_draws() {
  g_log.clear();
  T* t = mk("a = hod.debug.box(1, 2, 3, 4)\n"
            "b = hod.debug.text(0, 0, 'hi', {space = 'screen'})\n"
            "c = hod.debug.line(0, 0, 1, 1, 0xFF0000)\n"
            "d = hod.debug.point(5, 5)\n"
            "e = hod.debug.watch('n', 3)\n"
            "f = hod.debug.box({x0 = 1, y0 = 1, x1 = 2, y1 = 2}, 0x80FFFFFF, {fill = 64, width = 2})\n"
            "r = (a or b or c or d or e or f) and 1 or 0\n");
  CHECK(t->ok && gint(t, "r") == 0, "debug draws: false outside debug mode (no-ops that never raise)");
  rm(t);
  T* u = new T();   // (debug mode, but no player's update here: still false, never an error)
  mod_init(u->mod, "dbg", 0, sink);
  u->mod.debug = true;
  u->lm = lm_new(&u->mod);
  const char* src = "a = hod.debug.box(1, 2, 3, 4)\nb = hod.debug.watch('x', true)\nr = (a or b) and 1 or 0\n";
  ScriptSrc s = {"main", src, strlen(src)};
  u->ok = u->lm && lm_load(u->lm, &s, 1);
  CHECK(u->ok && gint(u, "r") == 0, "debug draws: false outside a player's update, in debug mode too");
  rm(u);
}

// follow-up B: hod.input.history / inject (bh_inputsup.h) and hod.trace (bh_trace.h)
static bool stub_field(uint8_t*, uint32_t p, int field, double* out) {
  if (p != 0x2000) return false;
  if (field == PF_HP) return *out = 50, true;
  if (field == PF_LOCAL) return *out = 1, true;
  return false;
}
static int g_stub_grounded = 1;
static bool stub_tmpl(uint8_t*, uint32_t p, const char* name, size_t n, double* out, int* type) {
  if (p != 0x2000) return false;
  if (n == 5 && !memcmp(name, "state", 5)) return *out = 11, *type = 2, true;
  if (n == 8 && !memcmp(name, "grounded", 8)) return *out = g_stub_grounded, *type = 1, true;
  return false;
}
static void test_input_trace() {
  isup_clear();
  uint32_t g = 0x1000, hd = 0x10, pr = 0x10, rl = 0, H[16], P[16];
  CHECK(!iinj_apply_record(g, &hd, &pr, &rl) && hd == 0x10 && pr == 0x10, "input: a read with no injection is unchanged");
  CHECK(ihist_get(g, 16, H, P) == 1 && H[0] == 0x10 && P[0] == 0x10, "history: the read recorded");
  static Mod md;
  mod_init(md, "inj", 0, sink);
  CHECK(iinj_set(g, &md, 0x8, 2), "inject: set");
  hd = 0x10, pr = 0, rl = 0;
  CHECK(iinj_apply_record(g, &hd, &pr, &rl) && hd == 0x18 && pr == 0x8, "inject: held and pressed on its first read");
  hd = 0x10, pr = 0, rl = 0;
  iinj_apply_record(g, &hd, &pr, &rl);
  CHECK(hd == 0x18 && pr == 0 && rl == 0, "inject: held, not pressed, on its second read");
  hd = 0x10, pr = 0, rl = 0;
  CHECK(iinj_apply_record(g, &hd, &pr, &rl) && hd == 0x10 && rl == 0x8, "inject: released on the read after its last");
  CHECK(ihist_get(g, 3, H, P) == 3 && H[0] == 0x10 && H[1] == 0x18 && H[2] == 0x18 && P[2] == 0x8,
        "history: newest first, as the game read them");
  hd = 0x8, pr = 0x8, rl = 0;   // (the player holds it on the read before)
  iinj_apply_record(g, &hd, &pr, &rl);
  hd = 0x8, pr = 0, rl = 0;
  iinj_set(g, &md, 0x8, 1);
  iinj_apply_record(g, &hd, &pr, &rl);
  CHECK(hd == 0x8 && pr == 0, "inject: a button already held gets no new press");
  for (int i = 0; i < 20; i++) hd = (uint32_t)i, pr = 0, rl = 0, iinj_apply_record(g, &hd, &pr, &rl);
  CHECK(ihist_get(g, 16, H, P) == 16 && H[0] == 19 && H[15] == 4, "history: the last 16 reads kept");
  iinj_set(g, &md, 0x2, 10);
  md.off.store(true);
  hd = 0, pr = 0, rl = 0;
  iinj_apply_record(g, &hd, &pr, &rl);
  CHECK(hd == 0 && pr == 0, "inject: a mod that is off injects nothing");
  md.off.store(false);
  iinj_set(g, &md, 0x2, 10);
  isup_clear(0, &md);
  hd = 0, pr = 0, rl = 0;
  iinj_apply_record(g, &hd, &pr, &rl);
  CHECK(hd == 0 && ihist_get(g, 16, H, P) == 16, "inject: the mod's end takes its injection, the history stays");
  isup_clear();
  CHECK(ihist_get(g, 16, H, P) == 0, "history: the stage's end empties it");
  {   // (review: a call each update holds the button: never released between; the mod's end releases it)
    bool both = false;
    for (int i = 0; i < 5; i++) {
      iinj_set(g, &md, 0x4, 1);
      hd = 0, pr = 0, rl = 0;
      iinj_apply_record(g, &hd, &pr, &rl);
      both = both || (hd & rl & 0x4) || (i && (pr & 0x4));
    }
    CHECK(!both && hd == 0x4, "inject: re-injected each read stays held, no release or new press between");
    iinj_set(g, &md, 0x4, 3);
    hd = 0, pr = 0, rl = 0;
    iinj_apply_record(g, &hd, &pr, &rl);
    isup_clear(0, &md);
    hd = 0, pr = 0, rl = 0;
    iinj_apply_record(g, &hd, &pr, &rl);
    CHECK(hd == 0 && rl == 0x4, "inject: the mod's end releases what it held");
    hd = 0, pr = 0, rl = 0;
    iinj_apply_record(g, &hd, &pr, &rl);
    CHECK(rl == 0, "inject: released once");
    iinj_set(g, &md, 0x4, 3);
    md.off.store(true);
    hd = 0, pr = 0, rl = 0;
    iinj_apply_record(g, &hd, &pr, &rl);
    CHECK(rl == 0, "inject: never held, never released");
    md.off.store(false);
    iinj_set(g, &md, 0x4, 5);
    hd = 0, pr = 0, rl = 0;
    iinj_apply_record(g, &hd, &pr, &rl);
    iinj_set(g, &md, 0x4, 0);
    hd = 0, pr = 0, rl = 0;
    iinj_apply_record(g, &hd, &pr, &rl);
    CHECK(hd == 0 && rl == 0x4, "inject: reads 0 ends it with its release (review round 2)");
    md.off.store(false);
    isup_clear();
  }

  // hod.trace's lines, with stub game reads (hp from the player fields, state and grounded from the module template)
  GameBridge saved = g_game;
  static uint8_t fake_base[16];
  g_game_base.store(fake_base);
  g_game.field = stub_field;
  g_game.player_tmpl = stub_tmpl;
  g_log.clear();
  static Mod tm;
  mod_init(tm, "trc", 0, sink);
  char f[kTraceFields][kTraceNameMax];
  int nf = 0;
  CHECK(!*trace_add(f, &nf, "hp", 2) && !*trace_add(f, &nf, "state", 5) && !*trace_add(f, &nf, "grounded", 8) &&
            !*trace_add(f, &nf, "nothere", 7) && !*trace_add(f, &nf, "hp", 2) && nf == 4,
        "trace: four fields (a repeat once)");
  CHECK(*trace_add(f, &nf, "int", 3) && *trace_add(f, &nf, "Bad", 3), "trace: game calls and bad names refused");
  CHECK(*trace_add(f, &nf, "str", 3) && *trace_add(f, &nf, "lck", 3), "trace: the v0.55 stat getters are game calls too");
  CHECK(*trace_add(f, &nf, "con", 3) && *trace_add(f, &nf, "mnd", 3) && nf == 4, "trace: v0.60 con and mnd too");
  CHECK(trace_set(&tm, 0, 0x2000, 2, f, nf), "trace: set for 2 updates");
  trace_tick(0x2000, 0);
  trace_tick(0x2000, 0);
  trace_tick(0x2000, 0);
  size_t c = 0;
  for (size_t at = 0; (at = g_log.find("trace -: hp=50 state=11 grounded=true nothere=nil", at)) != std::string::npos; at++) c++;
  CHECK(c == 2 && logged(" p1 trace -: "), "trace: one line per update, 2 updates, then it ends");
  printf("  trace line: %s", g_log.substr(0, g_log.find('\n') + 1).c_str());
  CHECK(trace_set(&tm, 0, 0x2000, 5, f, nf), "trace: set again");
  isup_clear(0, &tm);
  g_log.clear();
  trace_tick(0x2000, 0);
  CHECK(g_log.empty(), "trace: the mod's end ends it");

  // hod.input.hold_for: Jump held back while airborne until Down comes (window 2), delivered with it
  {
    static Mod hm;
    mod_init(hm, "hold", 0, sink);
    uint32_t pg = 0x2000;
    auto rd = [&](uint32_t h0, uint32_t p0, uint32_t* H0, uint32_t* P0, uint32_t* R0) {
      uint32_t h1 = h0, p1 = p0, r1 = 0;
      iinj_apply_record(pg, &h1, &p1, &r1);
      *H0 = h1, *P0 = p1, *R0 = r1;
    };
    InputHold in = {};
    in.guest = pg, in.mod = &hm, in.first = 0x10, in.with = 0x8, in.window = 2, in.airborne = true;
    int32_t id = ihold_add(in);
    uint32_t H0, P0, R0;
    g_stub_grounded = 0;
    rd(0x10, 0x10, &H0, &P0, &R0);
    CHECK(id && H0 == 0 && P0 == 0, "hold_for: an air Jump without Down is held back");
    rd(0x18, 0x08, &H0, &P0, &R0);
    CHECK(H0 == 0x18 && (P0 & 0x10) && (P0 & 0x8), "hold_for: Down on the next read: the game gets both on it");
    rd(0x18, 0, &H0, &P0, &R0);
    CHECK(H0 == 0x18 && P0 == 0, "hold_for: no second press (never doubled)");
    rd(0, 0, &H0, &P0, &R0);
    rd(0x10, 0x10, &H0, &P0, &R0);
    CHECK(H0 == 0 && P0 == 0, "hold_for: a later press held back again");
    rd(0x10, 0, &H0, &P0, &R0);
    CHECK(H0 == 0 && P0 == 0, "hold_for: still held back on the window's second read");
    rd(0x10, 0, &H0, &P0, &R0);
    CHECK(H0 == 0x10 && P0 == 0x10, "hold_for: no Down in the window: the press comes after it (delayed, not lost)");
    g_stub_grounded = 1;
    rd(0, 0, &H0, &P0, &R0);
    rd(0x10, 0x10, &H0, &P0, &R0);
    CHECK(H0 == 0x10 && P0 == 0x10, "hold_for: a ground Jump is never delayed");
    g_stub_grounded = 0;
    rd(0, 0, &H0, &P0, &R0);
    rd(0x10, 0x10, &H0, &P0, &R0);
    CHECK(H0 == 0 && ihold_release(&hm, id), "hold_for: held back, then released");
    rd(0, 0, &H0, &P0, &R0);
    CHECK(H0 == 0x10 && P0 == 0x10, "hold_for: the release delivers the held-back press at the next read");
    rd(0, 0, &H0, &P0, &R0);
    CHECK(H0 == 0 && R0 == 0x10 && g_ihold_n.load() == 0, "hold_for: then its release word; the hold is gone");
    CHECK(!ihold_release(&hm, id), "hold_for: a released handle can't be released again");
    id = ihold_add(in);
    rd(0, 0, &H0, &P0, &R0);
    rd(0x10, 0x10, &H0, &P0, &R0);
    hm.off.store(true);
    rd(0, 0, &H0, &P0, &R0);
    CHECK(H0 == 0x10 && P0 == 0x10, "hold_for: a mod that fails closed delivers its held-back press");
    rd(0, 0, &H0, &P0, &R0);
    CHECK(g_ihold_n.load() == 0, "hold_for: and the hold is gone");
    hm.off.store(false);
    id = ihold_add(in);   // (review: the mod's record freed after its end: never read again)
    rd(0, 0, &H0, &P0, &R0);
    rd(0x10, 0x10, &H0, &P0, &R0);
    isup_clear(0, &hm);
    hm.off.store(true);   // (stands for the freed record: a read of it would see "off" only by chance)
    bool gone_mod = true;
    for (InputHold& h : g_ihold) gone_mod = gone_mod && (!h.guest || !h.mod);
    rd(0, 0, &H0, &P0, &R0);
    CHECK(gone_mod && H0 == 0x10 && P0 == 0x10, "hold_for: the mod's end forgets the mod and delivers the press");
    rd(0, 0, &H0, &P0, &R0);
    CHECK(g_ihold_n.load() == 0 && !ihold_release(&hm, id), "hold_for: then the hold is gone");
    hm.off.store(false);
    isup_clear();
  }
  g_game = saved;
  g_game_base.store(nullptr);

  // the Lua calls' argument checks
  T* t = mk("a = pcall(hod.trace, {player = 1, fields = {'hp'}})\n"
            "b = select(2, pcall(hod.trace, {nope = 1}))\n"
            "c = pcall(hod.input.history, 3)\n"
            "d = pcall(hod.input.inject, 3, 1, 1)\n"
            "e = type(hod.input.history) == 'function' and type(hod.input.inject) == 'function' and type(hod.trace) == 'function'\n");
  CHECK(t->ok, "trace / history / inject: the script ran");
  lua_State* L = t->lm->L;
  lua_getglobal(L, "a");
  bool a = lua_toboolean(L, -1);
  lua_getglobal(L, "b");
  std::string b = lua_tostring(L, -1) ? lua_tostring(L, -1) : "";
  lua_getglobal(L, "c");
  bool cc = lua_toboolean(L, -1);
  lua_getglobal(L, "d");
  bool d = lua_toboolean(L, -1);
  lua_getglobal(L, "e");
  bool e = lua_toboolean(L, -1);
  lua_pop(L, 5);
  CHECK(!a && b.find("unknown key 'nope'") != std::string::npos && !cc && !d && e,
        "trace / history / inject: a non-player and a typo raise; the calls exist");
  rm(t);
}

static void dump_hod_names() {
  T* t = mk("x = 1");
  lua_State* L = t->lm->L;
  std::vector<std::string> out;
  lua_getglobal(L, "hod");
  lua_pushnil(L);
  while (lua_next(L, -2)) {
    if (lua_type(L, -2) == LUA_TSTRING) {
      std::string k = lua_tostring(L, -2);
      out.push_back(k + " " + luaL_typename(L, -1));
      if (lua_type(L, -1) == LUA_TTABLE) {
        lua_pushnil(L);
        while (lua_next(L, -2)) {
          if (lua_type(L, -2) == LUA_TSTRING) out.push_back(k + "." + lua_tostring(L, -2) + " " + luaL_typename(L, -1));
          lua_pop(L, 1);
        }
      }
    }
    lua_pop(L, 1);
  }
  lua_pop(L, 1);
  std::sort(out.begin(), out.end());
  FILE* f = fopen("out/hod_names.txt", "wb");
  if (f) {
    for (auto& s : out) fprintf(f, "%s\n", s.c_str());
    fclose(f);
  }
  CHECK(f && out.size() > 100, "hod names dumped (out/hod_names.txt)");
  rm(t);
}

int main() {
  thread_init();
  if (!clock_calibrate()) return printf("no clock\n"), 2;
  g_lm_open_api = api_open_lua;
  test_log();
  test_on();
  test_rand_math();
  test_wasm();
  test_debug_draws();
  test_input_trace();
  dump_hod_names();
  printf("%d ok, %d failed\n", g_ok, g_fail);
  if (g_fail) printf("--- log ---\n%s", g_log.c_str());
  return g_fail ? 1 : 0;
}
