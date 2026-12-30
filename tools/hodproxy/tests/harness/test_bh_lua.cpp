// Tests of the Lua front end's VM layer (tools/hodproxy/behaviour/bh_lua.h) and the patched Lua 5.4.9: budgets that a
// script pcall can't catch, memory cap, time guard, nested entries, the reserve inside engine functions, curated
// libraries, the VM patches (weak tables, <close>, __gc, string cap, pattern limits, tag loops, __call chains).
#include <windows.h>
#include <cstdio>
#include <string>
#include "../../../../tools/hodproxy/behaviour/bh_thread.h"
#include "../../../../tools/hodproxy/behaviour/bh_lua.h"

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

struct T {
  Mod mod;
  LuaMod* lm;
  ScriptSrc src[4];
  std::string text[4];
};

static T* mk(const char* id, const char* script = "", const char* id2 = nullptr, const char* script2 = nullptr) {
  T* t = new T();
  mod_init(t->mod, id, 0, sink);
  t->lm = lm_new(&t->mod);
  t->text[0] = script;
  t->src[0] = {"main", t->text[0].c_str(), t->text[0].size()};
  int n = 1;
  if (id2) {
    t->text[1] = script2;
    t->src[1] = {id2, t->text[1].c_str(), t->text[1].size()};
    n = 2;
  }
  // the entry script last: require order is the entry script's business (here: load each in order)
  if (!lm_load(t->lm, t->src, n)) t->mod.off = true;
  return t;
}
static void rm(T* t) {
  lm_close(t->lm);
  delete t;
}

// Runs global function `fn` (no args, 1 result) as a handler
static EntryResult run(T* t, const char* fn, int64_t budget = kHandlerBudget, double cpu = kHandlerCpuMs) {
  return lm_call_global(t->lm, fn, 0, 1, budget, cpu);   // (the lookup runs inside the protected call)
}
static long long top_int(T* t) {
  long long v = lua_tointeger(t->lm->L, -1);
  lua_pop(t->lm->L, 1);
  return v;
}
static std::string top_str(T* t) {
  size_t n = 0;
  const char* s = lua_tolstring(t->lm->L, -1, &n);
  std::string r = s ? std::string(s, n) : std::string("<nil>");
  lua_pop(t->lm->L, 1);
  return r;
}
static bool logged(const char* s) { return g_log.find(s) != std::string::npos; }

// An engine function for the tests: calls fn (arg 1) as a nested same-mod entry
static int t_nest(lua_State* L) {
  luaL_checktype(L, 1, LUA_TFUNCTION);
  LuaMod* lm = lm_of(L);
  lua_pushvalue(L, 1);
  EntryResult r = lm_call(lm, 0, 1, kHandlerBudget, kHandlerCpuMs);
  if (r != ENTRY_OK) {
    lua_pushnil(L);
    return 1;
  }
  return 1;
}
// An engine function that allocates `n` bytes in phase 3 (a userdata)
static int t_bigalloc(lua_State* L) {
  lua_Integer n = luaL_checkinteger(L, 1);
  bh_engine_enter(L);
  if (bh_engine_dropped(L)) {
    bh_engine_leave(L);
    lua_pushnil(L);
    return 1;
  }
  void* p = lua_newuserdatauv(L, (size_t)n, 0);
  if (p) memset(p, 1, (size_t)n);
  bh_engine_leave(L);
  return 1;
}

static void test_basics() {
  T* t = mk("basic", "function f() return 1 + 41 end");
  CHECK(!t->mod.off && run(t, "f") == ENTRY_OK && top_int(t) == 42, "a handler runs");
  CHECK(t->lm->budget_left > kHandlerBudget - 1000 && t->lm->budget_left < kHandlerBudget, "a short call is charged");
  rm(t);
  t = mk("syntax", "function f( return end");
  CHECK(t->mod.off.load(), "a syntax error at load turns the mod off");
  rm(t);
  t = mk("loadloop", "while true do end");
  CHECK(t->mod.off.load() && logged("loadloop: stopped: instruction budget spent"), "load budget (x10) stops");
  rm(t);
}

static void test_budget() {
  g_log.clear();
  T* t = mk("loop", "x = 0\nfunction f() while true do end end\n"
                    "function g() local ok = pcall(function() while true do end end); x = 1; return 7 end");
  CHECK(run(t, "f") == ENTRY_FATAL && t->mod.off.load(), "an endless loop is a fatal stop");
  CHECK(logged("loop: stopped: instruction budget spent") && logged("turned off for the rest"), "logged");
  rm(t);
  t = mk("pcallloop", "x = 0\nfunction g() local ok = pcall(function() while true do end end); x = 1; return 7 end");
  CHECK(run(t, "g") == ENTRY_FATAL, "a script pcall can't catch a budget stop");
  lua_getglobal(t->lm->L, "x");
  CHECK(top_int(t) == 0, "no instruction ran after the caught stop");
  rm(t);
  t = mk("off", "function f() return 1 end");
  t->mod.off = true;
  CHECK(run(t, "f") == ENTRY_DECLARED, "an off mod answers as declared");
  rm(t);
}

static void test_memory() {
  g_log.clear();
  T* t = mk("mem", "function f() local s = string.rep('x', 60000); local t = {}\n"
                   "for i = 1, 1000 do t[i] = s .. i end return 1 end\n"
                   "function g() local ok = pcall(f); return 5 end");
  CHECK(run(t, "f", 1000000000LL, 10000) == ENTRY_FATAL && logged("memory cap"), "16 MB cap: a fatal stop");
  rm(t);
  g_log.clear();
  t = mk("mem2", "function f() local s = string.rep('x', 60000); local t = {}\n"
                 "for i = 1, 1000 do t[i] = s .. i end return 1 end\n"
                 "function g() local ok = pcall(f); y = 1; return 5 end");
  CHECK(run(t, "g", 1000000000LL, 10000) == ENTRY_FATAL, "the cap can't be caught by pcall");
  lua_getglobal(t->lm->L, "y");
  CHECK(lua_isnil(t->lm->L, -1), "nothing ran after it");
  lua_pop(t->lm->L, 1);
  rm(t);
  g_log.clear();
  t = mk("budgetmem", "function f() local s = string.rep('x', 60000); local t = {}\n"
                      "for i = 1, 1000 do t[i] = s .. i end return 1 end");
  CHECK(run(t, "f") == ENTRY_FATAL && logged("instruction budget"), "bytes grown are charged to the budget");
  rm(t);
}

static void test_reserve() {
  g_log.clear();
  T* t = mk("reserve", "x = 0 function f() local u = big(100000); x = 1; return u ~= nil end\n"
                       "function g() local u = big(300000); x = 2; return u == nil end");
  lua_register(t->lm->L, "big", t_bigalloc);
  t->mod.mem.total = t->mod.mem.cap - 1000;   // (as if the heap were nearly full)
  CHECK(run(t, "f") == ENTRY_FATAL && logged("memory cap"), "engine alloc over the cap: served from the reserve, then stops");
  lua_getglobal(t->lm->L, "x");
  CHECK(top_int(t) == 0, "the stop comes at the next instruction after the engine function");
  CHECK(t->mod.mem.reserve_left == kModReserve - (100000 + 1000 + 64) || t->mod.mem.reserve_left < kModReserve, "reserve used");
  rm(t);
}

static void test_time() {
  g_log.clear();
  T* t = mk("time", "function f() while true do end end");
  EntryResult r1 = run(t, "f", 1000000000000LL, 20);
  CHECK(r1 == ENTRY_STOP_TIME && !t->mod.off, "time stop 1 is survivable");
  EntryResult r2 = run(t, "f", 1000000000000LL, 20);
  CHECK(r2 == ENTRY_STOP_TIME && !t->mod.off, "time stop 2 is survivable");
  EntryResult r3 = run(t, "f", 1000000000000LL, 20);
  CHECK(r3 == ENTRY_FATAL && t->mod.off, "time stop 3 within 10 s is fatal");
  rm(t);
  t = mk("timepcall", "y = 0 function f() pcall(function() while true do end end); y = 1; return 1 end");
  CHECK(run(t, "f", 1000000000000LL, 20) == ENTRY_STOP_TIME, "time stops repeat past a script pcall");
  lua_getglobal(t->lm->L, "y");
  CHECK(top_int(t) == 0, "nothing ran after it");
  rm(t);
  {   // an xpcall handler never runs inside the count hook, where no limit holds (it hung the game for good)
    T* x = mk("timexp", "x = 0 function f() xpcall(function() while true do x = x + 1 end end, function() while true do end end) end");
    CHECK(run(x, "f", 1000000000000LL, 20) == ENTRY_STOP_TIME, "a time stop ends an xpcall whose handler never returns");
    CHECK(run(x, "f", 1000000000000LL, 20) == ENTRY_STOP_TIME, "and again");
    rm(x);
    T* y = mk("xperr", "r = '' function f() local ok, m = xpcall(function() error('boom') end, function(e) return 'H:' .. e end) r = m end");
    CHECK(run(y, "f") == ENTRY_OK, "a script's own error still reaches its xpcall handler (setup)");
    lua_getglobal(y->lm->L, "r");
    CHECK(strstr(lua_tostring(y->lm->L, -1), "H:") && strstr(lua_tostring(y->lm->L, -1), "boom"), "with its message");
    rm(y);
  }
}

// hod.last_stop / hod.clear_stop (spec v0.49): the record of the latest survivable time stop
static void test_last_stop() {
  g_log.clear();
  T* t = mk("laststop", "function spin() while true do end end\n"
                        "function none() return last_stop() == nil and 1 or 0 end\n"
                        "function rd() local s = last_stop(); return string.format('%s|%s|%s|%d|%d|%s|%s', s.why, s.handler,"
                        " tostring(s.nth), s.count, s.recent, tostring(s.cpu_ms >= 0), tostring(s.ago >= 0)) end\n"
                        "function clr() return clear_stop() and 1 or 0 end\n"
                        "function inner() return nest(function() while true do end end) end");
  lua_register(t->lm->L, "last_stop", lm_api_last_stop);
  lua_register(t->lm->L, "clear_stop", lm_api_clear_stop);
  lua_register(t->lm->L, "nest", t_nest);
  CHECK(run(t, "none") == ENTRY_OK && top_int(t) == 1, "no stop yet: nil");
  CHECK(run(t, "clr") == ENTRY_OK && top_int(t) == 0, "clear_stop with nothing: false");
  CHECK(run(t, "spin", 1000000000000LL, 20) == ENTRY_STOP_TIME, "a survivable stop");
  CHECK(run(t, "rd") == ENTRY_OK && top_str(t) == "time|spin|nil|1|1|true|true", "the record: why, handler, count, recent");
  CHECK(logged("laststop: handler stopped by the CPU time guard (1 of 3 within 10 s): spin, script CPU ") &&
            logged(", game sound calls 0 (0.0 ms, not counted)"),
        "the stop line names the entry, its CPU and the sound calls (Gunner feedback)");
  CHECK(run(t, "rd") == ENTRY_OK && top_str(t) == "time|spin|nil|1|1|true|true", "kept until cleared (read twice)");
  CHECK(run(t, "clr") == ENTRY_OK && top_int(t) == 1, "clear_stop: true");
  CHECK(run(t, "none") == ENTRY_OK && top_int(t) == 1, "nil after clear");
  CHECK(run(t, "inner", 1000000000000LL, 20) == ENTRY_STOP_TIME, "a nested stop carries up");
  CHECK(run(t, "rd") == ENTRY_OK && top_str(t) == "time|inner|nil|1|2|true|true", "a nested stop: the outer entry, counted once");
  CHECK(!t->mod.off, "two stops: still on");
  rm(t);
  // a hod.on-style handler's number among its event's handlers (the stat row's rank)
  t = mk("laststop2", "function spin() while true do end end\n"
                      "function rd() local s = last_stop(); return s.handler .. '#' .. tostring(s.nth) end");
  lua_register(t->lm->L, "last_stop", lm_api_last_stop);
  t->lm->nhandlers = 3;
  CHECK(array_room(t->lm->handlers, t->lm->handlers_cap, 3), "room for three handlers");
  t->lm->handlers[0].event = 5;
  t->lm->handlers[1].event = 7;
  t->lm->handlers[2].event = 5;
  t->lm->call_handler = 2;
  CHECK(run(t, "spin", 1000000000000LL, 20) == ENTRY_STOP_TIME, "a handler's stop");
  t->lm->call_handler = -1;
  t->lm->nhandlers = 0;
  CHECK(run(t, "rd") == ENTRY_OK && top_str(t) == std::string(kEventNames[5]) + "#2", "handler: the event and its number");
  CHECK(logged((std::string("within 10 s): ") + kEventNames[5] + " #2, script CPU").c_str()),
        "the stop line: the handler's event and number");
  rm(t);
}

static void test_nested() {
  g_log.clear();
  T* t = mk("nest", "function f() return nest(function() return 5 end) end\n"
                    "z = 0 function g() local r = nest(function() while true do end end); z = 1; return 1 end");
  lua_register(t->lm->L, "nest", t_nest);
  CHECK(run(t, "f") == ENTRY_OK && top_int(t) == 5, "a nested same-mod entry returns");
  CHECK(run(t, "g") == ENTRY_FATAL && t->mod.off, "a fatal stop in a nested entry stops the outer one too");
  lua_getglobal(t->lm->L, "z");
  CHECK(top_int(t) == 0, "the outer entry ran nothing after it");
  rm(t);

  // the nested calls' instructions are part of the outer budget (v0.17)
  g_log.clear();
  t = mk("nestbudget", "function g() nest(function() for j = 1, 120000 do end end) for i = 1, 120000 do end return 1 end\n"
                       "function h() local s = 0 for i = 1, 50 do s = s + nest(function() return 1 end) end return s end");
  lua_register(t->lm->L, "nest", t_nest);
  CHECK(run(t, "h") == ENTRY_OK && top_int(t) == 50, "short nested calls fit");
  printf("  50 short nested calls: %lld instructions charged\n", (long long)(kHandlerBudget - t->lm->budget_left));
  CHECK(t->lm->budget_left < kHandlerBudget - 150 && t->lm->budget_left > kHandlerBudget - 5000, "short nested calls are charged");
  CHECK(run(t, "g") == ENTRY_FATAL && logged("instruction budget"), "nested + outer work past the budget: a budget stop");
  rm(t);
  g_log.clear();
  t = mk("nestunder", "function g() nest(function() for j = 1, 90000 do end end) for i = 1, 90000 do end return 1 end");
  lua_register(t->lm->L, "nest", t_nest);
  CHECK(run(t, "g") == ENTRY_OK && top_int(t) == 1, "nested + outer work under the budget: runs");
  int64_t spent = kHandlerBudget - t->lm->budget_left;
  printf("  90k nested + 90k outer: %lld instructions charged\n", (long long)spent);
  CHECK(spent > 180000 && spent < 190000, "nested + outer charged once each");
  rm(t);
  g_log.clear();
  t = mk("nestbudget2", "function f() for i = 1, 1000000 do nest(function() for j = 1, 190000 do end end) end return 1 end");
  lua_register(t->lm->L, "nest", t_nest);
  CHECK(run(t, "f") == ENTRY_FATAL && t->mod.off && logged("instruction budget"), "many nested calls: a fatal budget stop");
  rm(t);
}

// An engine function for the tests: leaves the mod no memory room (the next Lua allocation is refused)
static int t_fillcap(lua_State* L) {
  LuaMod* lm = lm_of(L);
  lm->mod->mem.total.store(lm->mod->mem.cap);
  return 0;
}

// Calls that can raise never run outside a protected call (a Lua panic would abort the process)
static void test_unprotected() {
  // loading the second script makes its id string: with no room left that allocation is refused inside the
  // protected load, so the mod fails closed and the process lives
  g_log.clear();
  T* t = new T();
  mod_init(t->mod, "unprot", 0, sink);
  t->lm = lm_new(&t->mod);
  lua_register(t->lm->L, "fillcap", t_fillcap);   // (test set-up only: the state is fresh, nothing is near the cap)
  t->text[0] = "fillcap()";
  t->text[1] = "return 1";
  t->src[0] = {"main", t->text[0].c_str(), t->text[0].size()};
  t->src[1] = {"a_second_script_id_never_interned_before_this_point", t->text[1].c_str(), t->text[1].size()};
  CHECK(!lm_load(t->lm, t->src, 2) && t->mod.off && logged("memory cap"), "a refusal while loading: fails closed, no panic");
  rm(t);

  // a new Lua state with no room left (a WebAssembly module of the same mod took it): refused, no crash
  {
    Mod m;
    mod_init(m, "unprot0", 0, sink);
    m.mem.total.store(m.mem.cap);
    LuaMod* lm0 = lm_new(&m);
    CHECK(lm0 == nullptr, "lm_new at the cap returns null");
    lm_close(lm0);
  }

  // a handler lookup by a new name with no room left: refused inside the protected call
  g_log.clear();
  t = mk("unprot2", "function f() return 1 end");
  CHECK(!t->mod.off, "loads");
  t->lm->mod->mem.total.store(t->lm->mod->mem.cap);
  CHECK(lm_call_global(t->lm, "a_handler_name_never_interned_before_this_point", 0, 1, kHandlerBudget, kHandlerCpuMs) ==
            ENTRY_FATAL && t->mod.off,
        "a refused lookup: fails closed, no panic");
  rm(t);

  // a script __index on _G runs (and raises) inside the protected lookup
  g_log.clear();
  t = mk("unprot3", "setmetatable(_G, {__index = function(_, k) error('no global ' .. k) end})");
  CHECK(!t->mod.off, "loads");
  CHECK(run(t, "missing") == ENTRY_FATAL && logged("no global missing"), "an __index raise in the lookup is caught");
  rm(t);
}

static void test_libs() {
  T* t = mk("libs",
            "function f() return (load == nil and loadfile == nil and dofile == nil and io == nil and os == nil and\n"
            "  debug == nil and package == nil and coroutine == nil and string.dump == nil and math.random == nil\n"
            "  and math.randomseed == nil) and 1 or 0 end\n"
            "function g() return select(2, pcall(collectgarbage, 'collect')) end\n"
            "function h() return collectgarbage('count') > 0 and 1 or 0 end\n"
            "function p() print('hi', 3, 2.5, true, nil, {}, print) return 1 end\n"
            "function s() return getmetatable('').__index == nil and 1 or 0 end");
  CHECK(run(t, "f") == ENTRY_OK && top_int(t) == 1, "removed libraries and functions are gone");
  CHECK(run(t, "g") == ENTRY_OK && top_str(t).find("only \"count\"") != std::string::npos, "collectgarbage: count only");
  CHECK(run(t, "h") == ENTRY_OK && top_int(t) == 1, "collectgarbage('count') works");
  g_log.clear();
  CHECK(run(t, "p") == ENTRY_OK && logged("libs: [info] ") && logged(": hi\t3\t2.5\ttrue\tnil\t<table>\t<function>"),
        "print: values, others by type (the hod.log line)");
  CHECK(run(t, "s") == ENTRY_OK && top_int(t) == 1, "the string metatable is locked");
  rm(t);
}

static void test_require() {
  T* t = mk("req", "util = require('util') function f() return util.k end\n"
                   "function g() return select(2, pcall(require, 'nope')) end",
            "util", "return {k = 9}");
  CHECK(!t->mod.off, "require at load");
  CHECK(run(t, "f") == ENTRY_OK && top_int(t) == 9, "the required module");
  CHECK(run(t, "g") == ENTRY_OK && top_str(t).find("only at the mod's start") != std::string::npos,
        "require inside a handler: loaded modules only");
  rm(t);
}

static void test_vm_patches() {
  T* t = mk("vm",
            "function weak() local t = setmetatable({}, {__mode = 'k'}); t[{}] = 1; return t end\n"
            "function gc1() return select(2, pcall(setmetatable, {}, {__gc = function() end})) end\n"
            "function gc2() return select(2, pcall(setmetatable, {}, {__gc = false})) end\n"
            "function cap1() return select(2, pcall(string.rep, 'x', 70000)) end\n"
            "function cap2() local s = string.rep('x', 40000); return select(2, pcall(function() return s .. s end)) end\n"
            "function pat1() return select(2, pcall(string.find, string.rep('a', 5000), 'a', 1, true)) end\n"
            "function pat2() return select(2, pcall(string.find, 'abc', string.rep('a', 200))) end\n"
            "function pat3() return string.find(string.rep('a', 4000), '.-.-.-.-.-.-.-b') end\n"
            "function fmt() return select(2, pcall(string.format, '%s%s', string.rep('x', 3000), string.rep('y', 3000))) end\n"
            "function tag() local t = {} for i = 1, 20 do t = setmetatable({}, {__index = t}) end\n"
            "  return select(2, pcall(function() return t.x end)) end\n"
            "function call() local f = function() return 1 end for i = 1, 20 do f = setmetatable({}, {__call = f}) end\n"
            "  return select(2, pcall(f)) end\n"
            "function cstack() local function r(n) return (string.gsub('x', 'x', function() return r(n + 1) end)) end\n"
            "  return select(2, pcall(r, 0)) end\n"
            "function sortbig() local t = {} for i = 1, 3000 do t[i] = (i * 7919) % 3001 end table.sort(t) return t[1] end\n"
            "function ins() local t = {} for i = 1, 2000 do table.insert(t, 1, i) end return #t end\n"
            "function rep() return #string.rep('ab', 1000, ',') end");
  CHECK(!t->mod.off, "loads");
  CHECK(run(t, "weak") == ENTRY_OK, "weak table made");
  lua_gc(t->lm->L, LUA_GCCOLLECT);
  lua_pushnil(t->lm->L);
  int n = 0;
  while (lua_next(t->lm->L, -2)) {
    n++;
    lua_pop(t->lm->L, 1);
  }
  lua_pop(t->lm->L, 1);
  CHECK(n == 1, "__mode is ignored: the key survives a full collection");
  T* c = mk("close", "local x <close> = nil");
  CHECK(c->mod.off.load(), "<close> refused by the parser");
  rm(c);
  CHECK(run(t, "gc1") == ENTRY_OK && top_str(t).find("__gc") != std::string::npos, "__gc refused");
  CHECK(run(t, "gc2") == ENTRY_OK && top_str(t).find("__gc") != std::string::npos, "__gc = false refused");
  CHECK(run(t, "cap1") == ENTRY_OK && top_str(t).find("64 KB") != std::string::npos, "string.rep over 64 KB refused");
  CHECK(run(t, "cap2") == ENTRY_OK && top_str(t).find("64 KB") != std::string::npos, "concatenation over 64 KB refused");
  CHECK(run(t, "pat1") == ENTRY_OK && top_str(t).find("4 KB") != std::string::npos, "pattern subject over 4 KB refused");
  CHECK(run(t, "pat2") == ENTRY_OK && top_str(t).find("128") != std::string::npos, "pattern over 128 refused");
  CHECK(run(t, "fmt") == ENTRY_OK && top_str(t).find("4 KB") != std::string::npos, "format over 4 KB refused");
  CHECK(run(t, "tag") == ENTRY_OK && top_str(t).find("loop") != std::string::npos, "__index chain over 16 refused");
  CHECK(run(t, "call") == ENTRY_OK && top_str(t).find("__call") != std::string::npos, "__call chain over 16 refused");
  CHECK(run(t, "cstack") == ENTRY_OK && top_str(t).find("stack overflow") != std::string::npos, "C stack capped (64)");
  CHECK(run(t, "rep") == ENTRY_OK && top_int(t) == 2999, "string.rep within the cap");
  int64_t before = t->lm->charged_total;
  CHECK(run(t, "sortbig") == ENTRY_OK && top_int(t) == 1, "sort");
  int64_t sortcost = t->lm->charged_total - before;
  printf("  charged: sort(3000) %lld\n", (long long)sortcost);
  CHECK(sortcost > 30000, "sort charged per partition");
  CHECK(!t->mod.off, "still on");
  g_log.clear();
  CHECK(run(t, "pat3") == ENTRY_FATAL && logged("instruction budget"), "backtracking pattern charged: budget stop");
  rm(t);
}

static void test_shift_charge() {
  T* t = mk("shift", "function ins() local t = {} for i = 1, 2000 do table.insert(t, 1, i) end return #t end");
  // 2000 front inserts shift ~2M elements: charged per shift, so the 200k budget stops it
  CHECK(run(t, "ins") == ENTRY_FATAL, "table.insert shifts are charged");
  rm(t);
}

static HandleTable g_ht;
static int t_mkh(lua_State* L) {
  lua_Integer ref = luaL_checkinteger(L, 1);
  bh_engine_enter(L);
  uint64_t h = handle_make(g_ht, K_ACTOR, 0, 0, (uint64_t)ref, now_ms());
  bh_engine_leave(L);
  lm_push_handle(L, h);
  return 1;
}
static int t_freeh(lua_State* L) {
  uint64_t h = lm_to_handle(L, 1, K_ACTOR);
  bh_engine_enter(L);
  bool ok = h && handle_release(g_ht, h, now_ms());
  bh_engine_leave(L);
  lua_pushboolean(L, ok);
  return 1;
}
static int t_hget(lua_State* L, uint64_t h, const char* key, size_t n, int) {
  HandleSlot s;
  bool live = n == 3 && !memcmp(key, "ref", 3) && handle_get(g_ht, h, K_NONE, &s);   // (phase 2, then 3)
  if (live)
    lua_pushinteger(L, (lua_Integer)s.ref);
  else
    lua_pushnil(L);
  return 1;
}

static void test_handles() {
  handles_init(g_ht, 64);
  g_handle_get = t_hget;
  T* t = mk("handles",
            "function f() local a = mkh(7); local b = a; local t = {}; t[a] = 1\n"
            "  return (a == b and t[b] == 1 and a.ref == 7 and type(a) == 'userdata' and getmetatable(a) == 'locked') and 1 or 0 end\n"
            "function g() local a = mkh(8); freeh(a); return a.ref == nil and 1 or 0 end\n"
            "function w() local a = mkh(9); return select(2, pcall(function() a.ref = 3 end)) end\n"
            "function m() local a = mkh(9); return select(2, pcall(setmetatable, a, {})) end");
  CHECK(!t->mod.off, "loads");
  lua_register(t->lm->L, "mkh", t_mkh);
  lua_register(t->lm->L, "freeh", t_freeh);
  CHECK(run(t, "f") == ENTRY_OK && top_int(t) == 1, "handles compare and hash by value; fields; locked metatable");
  CHECK(run(t, "g") == ENTRY_OK && top_int(t) == 1, "a stale handle reads nil");
  CHECK(run(t, "w") == ENTRY_OK && top_str(t).find("can't be written") != std::string::npos, "writes refused without a resolver");
  CHECK(run(t, "m") == ENTRY_OK && top_str(t).find("table expected") != std::string::npos, "setmetatable can't touch a handle");
  rm(t);
  g_handle_get = nullptr;
}

int main() {
  thread_init();
  if (!clock_calibrate()) return printf("no clock\n"), 2;
  test_basics();
  test_budget();
  test_memory();
  test_reserve();
  test_time();
  test_last_stop();
  test_nested();
  test_unprotected();
  test_libs();
  test_require();
  test_vm_patches();
  test_shift_charge();
  test_handles();
  printf("%d ok, %d failed\n", g_ok, g_fail);
  if (g_fail) printf("--- log ---\n%s", g_log.c_str());
  return g_fail ? 1 : 0;
}
