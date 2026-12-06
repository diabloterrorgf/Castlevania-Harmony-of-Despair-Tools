// Tests of hod.vars and hod.shared (bh_api.h, bh_shared.h): per-object tables and their 64-key cap, handle kinds and
// generations, the purge; shared copies in and out, the value rules and caps, memory counted and given back, and
// the WASM shared imports. Run from tools\hodproxy\tests\harness (opens out\sharedmod.wasm).
#include <windows.h>
#include <cmath>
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
  g_log.clear();
  ScriptSrc s = {"main", script, strlen(script)};
  t->ok = false;
  if (t->lm) t->ok = lm_load(t->lm, &s, 1);   // (handles are set as globals after: P1, P1b, E, M)
  if (!t->ok) printf("  (lua: %s %s)\n", t->lm ? t->lm->last_error : "", g_log.c_str());
  return t;
}
static void rm(T* t) {
  lm_close(t->lm);
  shared_free(t->mod.shared, t->mod);
  delete t;
}
static void setg_handle(T* t, const char* name, uint64_t h) {
  lua_pushlightuserdata(t->lm->L, (void*)(uintptr_t)h);
  lua_setglobal(t->lm->L, name);
}
static std::string gstr(T* t, const char* name) {
  lua_getglobal(t->lm->L, name);
  const char* s = lua_tostring(t->lm->L, -1);
  std::string r = s ? s : "";
  lua_pop(t->lm->L, 1);
  return r;
}
static EntryResult call(T* t, const char* fn) { return lm_call_global(t->lm, fn, 0, 0, kHandlerBudget, kHandlerCpuMs); }

static uint64_t hp1, hp1b, he, hm;

static void test_vars() {
  hp1 = handle_pack(K_PLAYER, 5, 1);
  hp1b = handle_pack(K_PLAYER, 5, 2);
  he = handle_pack(K_ENEMY, 9, 1);
  hm = handle_pack(K_MODIFIER, 3, 1);
  T* t = mk(R"(
    function a()
      local v = hod.vars(P1)
      v.hp = 10 v[1] = "one" v.t = {x = 1}
      local r = {}
      local function put(x) r[#r + 1] = tostring(x) end
      put(hod.vars(P1).hp) put(hod.vars(P1)[1]) put(hod.vars(P1).t.x) put(#v) put(hod.vars(P1) == v)
      put(hod.vars(P1b).hp) put(hod.vars(E).hp) put(hod.vars(P1) == hod.vars(E))
      local keys = 0 for k, x in pairs(v) do keys = keys + 1 end put(keys)
      v.hp = nil put(v.hp)
      put(getmetatable(v)) put(type(v))
      local ok, e = pcall(hod.vars, M) put(ok) put(e:find("player, enemy") ~= nil)
      ok, e = pcall(hod.vars, 5) put(ok)
      ok, e = pcall(function() v[nil] = 1 end) put(ok)
      ok, e = pcall(function() v[0/0] = 1 end) put(ok)
      out = table.concat(r, " ")
    end
    function cap()
      local v = hod.vars(E)
      for i = 1, 64 do v["k" .. i] = i end
      ok1, e1 = pcall(function() v.k65 = 1 end)
      v.k1 = 2
      v.k1 = nil
      ok2 = pcall(function() v.k65 = 1 end)
      ok3 = pcall(function() v.k66 = 1 end)
      n = 0 for _ in pairs(v) do n = n + 1 end
    end
    function after_purge() gone = tostring(hod.vars(P1)[1] == nil and hod.vars(E).k65 ~= nil) end
  )");
  setg_handle(t, "P1", hp1);
  setg_handle(t, "P1b", hp1b);
  setg_handle(t, "E", he);
  setg_handle(t, "M", hm);
  CHECK(call(t, "a") == ENTRY_OK, "vars: the script runs");
  const char* want = "10 one 1 1 true nil nil false 3 nil locked userdata false true false false false";
  CHECK(gstr(t, "out") == want, "vars: per object, per generation, read and write");
  if (gstr(t, "out") != want) printf("  got:  %s\n  want: %s\n", gstr(t, "out").c_str(), want);
  CHECK(call(t, "cap") == ENTRY_OK, "vars: the cap script runs");
  lua_State* L = t->lm->L;
  lua_getglobal(L, "ok1");
  lua_getglobal(L, "ok2");
  lua_getglobal(L, "ok3");
  CHECK(!lua_toboolean(L, -3) && lua_toboolean(L, -2) && !lua_toboolean(L, -1) &&
            gstr(t, "e1").find("more than 64") != std::string::npos,
        "vars: 64 keys per object; a cleared key makes room");
  lua_pop(L, 3);
  CHECK(gstr(t, "n") == "64", "vars: pairs sees the 64");
  lm_vars_purge(t->lm, hp1);
  CHECK(call(t, "after_purge") == ENTRY_OK && gstr(t, "gone") == "true", "vars: a purge drops one object's vars");
  rm(t);
}

static void test_shared() {
  T* t = mk(R"(
    function a()
      hod.shared.set("n", 42) hod.shared.set("f", 1.5) hod.shared.set("b", true) hod.shared.set("s", "hi\0there")
      local src = {x = 1, y = "two", [3] = true, z = 0.25}
      hod.shared.set("t", src)
      src.x = 99
      local r = {}
      local function put(x) r[#r + 1] = tostring(x) end
      put(hod.shared.get("n")) put(math.type(hod.shared.get("n"))) put(hod.shared.get("f")) put(hod.shared.get("b"))
      put(#hod.shared.get("s")) local g = hod.shared.get("t") put(g.x) put(g.y) put(g[3]) put(g.z)
      put(hod.shared.get("t") ~= hod.shared.get("t")) put(hod.shared.get("none"))
      hod.shared.set("n", nil) put(hod.shared.get("n"))
      local function bad(...) local ok, e = pcall(hod.shared.set, ...) return ok and "accepted" or e end
      e1 = bad("x", {a = {}}) e2 = bad("x", print) e3 = bad("", 1) e4 = bad(string.rep("k", 65), 1)
      e5 = bad("x", string.rep("s", 4097)) e6 = bad("x", {[1.5] = 1}) e7 = bad("x", setmetatable({}, {}))
      local big = {} for i = 1, 257 do big[i] = i end e8 = bad("x", big)
      e9 = bad("x", {[true] = 1})
      out = table.concat(r, " ")
    end
    function fill()
      local n = 0
      for i = 1, 300 do if pcall(hod.shared.set, "k" .. i, i) then n = n + 1 end end
      filled = n
      ok, e = pcall(hod.shared.set, "k1", string.rep("v", 4000))
    end
    function bytes()
      for i = 1, 300 do hod.shared.set("k" .. i, nil) end
      local s = string.rep("v", 4096) local n = 0
      for i = 1, 100 do if pcall(hod.shared.set, "b" .. i, s) then n = n + 1 end end
      stored = n
    end
  )");
  CHECK(call(t, "a") == ENTRY_OK, "shared: the script runs");
  const char* want = "42 integer 1.5 true 8 1 two true 0.25 true nil nil";
  CHECK(gstr(t, "out") == want, "shared: copies in and out");
  if (gstr(t, "out") != want) printf("  got:  %s\n  want: %s\n", gstr(t, "out").c_str(), want);
  CHECK(gstr(t, "e1").find("flat table") != std::string::npos && gstr(t, "e2").find("values are") != std::string::npos &&
            gstr(t, "e3").find("1-64") != std::string::npos && gstr(t, "e4").find("1-64") != std::string::npos &&
            gstr(t, "e5").find("4 KB") != std::string::npos && gstr(t, "e6").find("strings or integers") != std::string::npos &&
            gstr(t, "e7") == "accepted" && gstr(t, "e8").find("256 entries") != std::string::npos &&
            gstr(t, "e9").find("strings or integers") != std::string::npos,
        "shared: value rules (nested, functions, keys, 4 KB, float and boolean keys, 256 entries)");
  if (gstr(t, "e7") != "accepted") printf("  e7: %s\n", gstr(t, "e7").c_str());
  size_t before = t->mod.mem.total.load();
  CHECK(call(t, "fill") == ENTRY_OK, "shared: fill runs");
  CHECK(gstr(t, "filled") == "251", "shared: 256 keys per mod (5 were set before)");
  CHECK(t->mod.shared.nkeys == 256, "shared: the store holds 256");
  CHECK(call(t, "bytes") == ENTRY_OK, "shared: bytes runs");
  int stored = atoi(gstr(t, "stored").c_str());
  CHECK(stored >= 60 && stored <= 63 && t->mod.shared.bytes <= kSharedMaxBytes, "shared: 256 KB per mod");
  CHECK(t->mod.mem.total.load() > before, "shared: the store is counted in the mod's memory");
  shared_free(t->mod.shared, t->mod);
  CHECK(t->mod.shared.nkeys == 0 && t->mod.shared.bytes == 0, "shared: freed");
  rm(t);
}

// --- WASM -------------------------------------------------------------------------------------------------------------

static std::vector<uint8_t> g_mod;
static int32_t wi(WasmMod* wm, const char* fn, std::vector<int32_t> a = {}) {
  const void* av[4];
  for (size_t i = 0; i < a.size(); i++) av[i] = &a[i];
  IM3Function f = nullptr;
  if (wm_call(wm, fn, (uint32_t)a.size(), av, kWasmHandlerUnits, 200, &f) != WCALL_OK) return INT32_MIN;
  int32_t r = 0;
  const void* rv[1] = {&r};
  if (m3_GetRetCount(f) == 1) wm_get_results(wm, f, 1, rv);
  return r;
}
static double wd(WasmMod* wm, const char* fn) {
  IM3Function f = nullptr;
  if (wm_call(wm, fn, 0, nullptr, kWasmHandlerUnits, 200, &f) != WCALL_OK) return -12345;
  double r = 0;
  const void* rv[1] = {&r};
  wm_get_results(wm, f, 1, rv);
  return r;
}

static void test_wasm() {
  FILE* f = fopen("out\\sharedmod.wasm", "rb");
  if (!f) {
    CHECK(false, "wasm: out\\sharedmod.wasm (run from tools\\hodproxy\\tests\\harness)");
    return;
  }
  uint8_t tmp[65536];
  size_t n = fread(tmp, 1, sizeof tmp, f);
  fclose(f);
  g_mod.assign(tmp, tmp + n);
  // one mod: a Lua state and a WASM module share its store
  T* t = mk("function put() hod.shared.set('n', 7) hod.shared.set('s', 'lua text') end"
            " function look() w = hod.shared.get('w') ws = hod.shared.get('ws') end");
  WasmMod* wm = wm_load(&t->mod, g_mod.data(), (uint32_t)g_mod.size(), api_link_wasm, nullptr);
  CHECK(wm && !t->mod.off.load(), "wasm: the shared module loads");
  CHECK(call(t, "put") == ENTRY_OK, "wasm: Lua puts");
  CHECK(wd(wm, "get_num") == 7, "wasm: shared_num reads Lua's number");
  CHECK(std::isnan(wd(wm, "num_of_str")), "wasm: shared_num NaN for a string");
  int32_t r = wi(wm, "get_str", {64});
  uint32_t bp = (uint32_t)wi(wm, "bufptr");
  size_t msize = 0;
  uint8_t* mem = wm_memory(wm, &msize);
  CHECK(r == 8 && mem && std::string((const char*)mem + bp, 8) == "lua text", "wasm: shared_str reads Lua's string");
  CHECK(wi(wm, "get_str", {4}) == 8, "wasm: shared_str too small: the size");
  CHECK(wi(wm, "set_num", {3}) == 1 && wi(wm, "set_str") == 1, "wasm: sets");
  CHECK(call(t, "look") == ENTRY_OK && gstr(t, "w") == "3.5" && gstr(t, "ws") == "from wasm", "wasm: Lua reads WASM's values");
  CHECK(wi(wm, "set_big") == 0, "wasm: a string over 4 KB is refused (0)");
  CHECK(wi(wm, "del") == 1 && wi(wm, "del") == 0, "wasm: shared_del 1 then 0");
  CHECK(wi(wm, "fill") == 256 - 3, "wasm: 256 keys per mod");
  CHECK(!t->mod.off.load(), "wasm: still on");
  CHECK(wi(wm, "bad_key") == INT32_MIN && t->mod.off.load(), "wasm: an empty key traps");
  wm_close(wm);
  rm(t);
}

int main() {
  setvbuf(stdout, nullptr, _IONBF, 0);
  thread_init();
  clock_calibrate();
  test_vars();
  test_shared();
  test_wasm();
  printf("%d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
