// Tests of hod.data (tools/hodproxy/behaviour/bh_data.h and its parts in bh_api.h / bh_loader.h): the JSON parser's
// rules and refusals, lookups and JSON pointers, the memory count, the Lua views, the WASM imports and their gas, the
// loader's `data` lines. Run from tools\hodproxy\tests\harness (it opens out\datamod.wasm and writes out\data_tmp).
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
static bool logged(const char* s) { return g_log.find(s) != std::string::npos; }

static char g_why[256];

// Parses text as data "t" into a fresh set; returns it (null on a refusal, g_why says why)
static DataSet* parse(Mod& m, const std::string& text, const char* name = "t") {
  DataSet* ds = data_new(&m);
  g_why[0] = 0;
  if (!data_add(ds, name, (const uint8_t*)text.data(), text.size(), g_why, sizeof g_why)) {
    data_free(ds);
    return nullptr;
  }
  return ds;
}
static std::string json_of(DataSet* ds, uint32_t x) {
  size_t n = 0;
  if (!ds_json(ds, x, nullptr, &n, nullptr, nullptr)) return "<refused>";
  std::string s(n, '\0');
  ds_json(ds, x, &s[0], &n, nullptr, nullptr);
  return s;
}
static bool refused(const std::string& text, const char* why) {
  if (getenv("TRACE")) printf("  refused? %.30s\n", text.c_str());
  Mod m;
  mod_init(m, "p", 0, sink);
  DataSet* ds = parse(m, text);
  bool ok = !ds && strstr(g_why, why);
  if (!ok) printf("  (for %.40s: %s)\n", text.c_str(), ds ? "accepted" : g_why);
  data_free(ds);
  return ok && m.mem.total.load() == 0;
}

static const char kCfg[] =
    "\xEF\xBB\xBF{ \"b\": [true, false, null], \"a\": 1, \"c\": \"x\\u00e9\\ud83d\\ude00\\n\", \"d\": -0, \"e\": 1.5e3,"
    " \"f\": 9223372036854775807, \"g\": 9223372036854775808, \"h\": -9223372036854775808, \"x/y\": 2, \"~\": 3,"
    " \"n\": {\"deep\": [{\"k\": 7}]}, \"s\": \"q\\\"\\\\\\/\\b\\f\\r\\t\\u0001\", \"z\": 0.1, \"empty\": {}, \"ea\": []}\r\n";

static void test_parse() {
  Mod m;
  mod_init(m, "p", 0, sink);
  DataSet* ds = parse(m, kCfg, "cfg");
  CHECK(ds != nullptr, "parse: the sample is accepted");
  if (!ds) {
    printf("  (%s)\n", g_why);
    return;
  }
  uint32_t r = ds->files[0].root;
  CHECK(dn_type(ds->nodes[r]) == DT_OBJ && ds->nodes[r].u.b == 15, "parse: an object of 15 members");
  CHECK(json_of(ds, r) ==
            "{\"b\":[true,false,null],\"a\":1,\"c\":\"x\xC3\xA9\xF0\x9F\x98\x80\\n\",\"d\":0,\"e\":1500.0,"
            "\"f\":9223372036854775807,\"g\":9.223372036854776e+18,\"h\":-9223372036854775808,\"x/y\":2,\"~\":3,"
            "\"n\":{\"deep\":[{\"k\":7}]},\"s\":\"q\\\"\\\\/\\b\\f\\r\\t\\u0001\",\"z\":0.1,\"empty\":{},\"ea\":[]}",
        "parse: JSON out in file order, numbers and escapes");
  uint32_t f = ds_pointer(ds, r, "/f", 2), g = ds_pointer(ds, r, "/g", 2), h = ds_pointer(ds, r, "/h", 2);
  CHECK(dn_type(ds->nodes[f]) == DT_INT && ds->nodes[f].i == INT64_MAX, "parse: int64 max is an integer");
  CHECK(dn_type(ds->nodes[g]) == DT_NUM, "parse: past int64 is a double");
  CHECK(dn_type(ds->nodes[h]) == DT_INT && ds->nodes[h].i == INT64_MIN, "parse: int64 min is an integer");
  CHECK(dn_type(ds->nodes[ds_pointer(ds, r, "/e", 2)]) == DT_NUM, "parse: an exponent makes a double");
  CHECK(ds_pointer(ds, r, "", 0) == r, "pointer: '' is the top");
  CHECK(dn_type(ds->nodes[ds_pointer(ds, r, "/b/0", 4)]) == DT_TRUE, "pointer: /b/0");
  CHECK(ds_pointer(ds, r, "/b/3", 4) == kNoNode && ds_pointer(ds, r, "/b/01", 5) == kNoNode &&
            ds_pointer(ds, r, "/b/-1", 5) == kNoNode && ds_pointer(ds, r, "/b/", 3) == kNoNode,
        "pointer: bad indexes");
  CHECK(ds->nodes[ds_pointer(ds, r, "/x~1y", 5)].i == 2 && ds->nodes[ds_pointer(ds, r, "/~0", 3)].i == 3,
        "pointer: ~1 and ~0");
  CHECK(ds_pointer(ds, r, "/~2", 3) == kNoNode && ds_pointer(ds, r, "a", 1) == kNoNode, "pointer: bad syntax");
  CHECK(ds->nodes[ds_pointer(ds, r, "/n/deep/0/k", 11)].i == 7, "pointer: deep");
  CHECK(ds_pointer(ds, r, "/a/x", 4) == kNoNode, "pointer: into a number");
  // keys sorted for lookups
  bool sorted = true;
  for (uint32_t i = 1; i < ds->nodes[r].u.b; i++) {
    uint32_t an, bn;
    const char* as = ds_str(ds, ds->nodes[ds->kids[ds->nodes[r].u.a + i - 1]].key, &an);
    const char* bs = ds_str(ds, ds->nodes[ds->kids[ds->nodes[r].u.a + i]].key, &bn);
    sorted = sorted && key_cmp(as, an, bs, bn) < 0;
  }
  CHECK(sorted, "parse: object kids sorted by key");
  size_t booked = m.mem.total.load();
  CHECK(booked > 0 && booked == ds->booked, "memory: the data is counted in the mod's 16 MB");
  data_free(ds);
  CHECK(m.mem.total.load() == 0, "memory: freed data goes back");

  // tops other than objects; whitespace
  ds = parse(m, " 42 ");
  CHECK(ds && dn_type(ds->nodes[ds->files[0].root]) == DT_INT, "parse: a number at the top");
  data_free(ds);
  ds = parse(m, "\"s\"");
  CHECK(ds && dn_type(ds->nodes[ds->files[0].root]) == DT_STR, "parse: a string at the top");
  data_free(ds);
  // depth: 32 ok, 33 refused
  std::string d32(32, '['), d33(33, '[');
  d32 += std::string(32, ']');
  d33 += std::string(33, ']');
  ds = parse(m, d32);
  CHECK(ds != nullptr, "parse: depth 32");
  data_free(ds);
  CHECK(refused(d33, "deeper than 32"), "parse: depth 33 refused");
  CHECK(refused(std::string(100000, '['), "deeper than 32"), "parse: depth 100000 refused (no recursion)");

  CHECK(refused("", "ends early"), "refuse: empty");
  CHECK(refused("   ", "ends early"), "refuse: blank");
  CHECK(refused("[1,]", "unexpected character"), "refuse: trailing comma in an array");
  CHECK(refused("{\"a\":1,}", "expected a key"), "refuse: trailing comma in an object");
  CHECK(refused("01", "bad number"), "refuse: leading zero");
  CHECK(refused("1.", "bad number"), "refuse: 1.");
  CHECK(refused(".5", "unexpected character"), "refuse: .5");
  CHECK(refused("-", "bad number"), "refuse: -");
  CHECK(refused("+1", "unexpected character"), "refuse: +1");
  CHECK(refused("1e", "bad number"), "refuse: 1e");
  CHECK(refused("[1 2]", "expected ','"), "refuse: missing comma");
  CHECK(refused("{\"a\" 1}", "expected ':'"), "refuse: missing colon");
  CHECK(refused("{a:1}", "expected a key"), "refuse: bare key");
  CHECK(refused("\"\x01\"", "control character"), "refuse: control character");
  CHECK(refused("\"\\x\"", "bad escape"), "refuse: \\x");
  CHECK(refused("\"\\u12\"", "escape") && refused("\"\\u12xy\"", "bad \\u"), "refuse: short or bad \\u");
  CHECK(refused("\"\\ud800\"", "lone surrogate"), "refuse: lone high surrogate");
  CHECK(refused("\"\\udc00\"", "lone surrogate"), "refuse: lone low surrogate");
  CHECK(refused("\"\\ud800\\u0041\"", "lone surrogate"), "refuse: high + non-low");
  CHECK(refused("\"\xC0\xAF\"", "not UTF-8"), "refuse: overlong UTF-8");
  CHECK(refused("\"\xED\xA0\x80\"", "not UTF-8"), "refuse: UTF-8 surrogate");
  CHECK(refused("\"\xF4\x90\x80\x80\"", "not UTF-8"), "refuse: past U+10FFFF");
  CHECK(refused("\"\xE2\x82\"", "not UTF-8"), "refuse: cut UTF-8");
  CHECK(refused("\"abc", "not closed"), "refuse: open string");
  CHECK(refused("1e400", "out of range"), "refuse: 1e400");
  CHECK(refused("[1] x", "text after"), "refuse: trailing text");
  CHECK(refused("{\"a\":1,\"a\":2}", "used twice"), "refuse: duplicate keys");
  CHECK(refused("NaN", "unexpected"), "refuse: NaN");
  CHECK(refused("tru", "unexpected"), "refuse: tru");
  CHECK(refused("[", "ends early"), "refuse: [");
  CHECK(refused("{\"a\":", "ends early"), "refuse: {\"a\":");
  CHECK(refused("[1,2", "expected ','"), "refuse: unclosed array");
  CHECK(refused("// c\n1", "unexpected"), "refuse: comments");
  CHECK(refused(std::string(65, '1'), "longer than 64"), "refuse: a 65-character number");
  CHECK(refused("[\n1,\n  x]", "line 3 col 3"), "refuse: line and column");
  ds = parse(m, "[1e-400, 1E+2, -1.25]");
  CHECK(ds && json_of(ds, ds->files[0].root) == "[0.0,100.0,-1.25]", "parse: underflow to 0, E+, negative");
  data_free(ds);

  // the memory count: a mod with 1 MB left can't hold 400 KB of zeros (200k nodes)
  Mod smallm;
  mod_init(smallm, "s", 0, sink);
  smallm.mem.cap = 1u << 20;
  std::string zeros = "[0";
  for (int i = 0; i < 200000; i++) zeros += ",0";
  zeros += "]";
  ds = parse(smallm, zeros);
  CHECK(!ds && strstr(g_why, "16 MB"), "memory: data past the mod's room is refused");
  CHECK(smallm.mem.total.load() == 0, "memory: a refused file goes back");
  // the 4 MB total
  ds = data_new(&m);
  std::string a = "\"" + std::string(3u << 20, 'a') + "\"", b = "\"" + std::string(1u << 20, 'b') + "\"";
  CHECK(data_add(ds, "a", (const uint8_t*)a.data(), a.size(), g_why, sizeof g_why), "4 MB: 3 MB accepted");
  CHECK(!data_add(ds, "b", (const uint8_t*)b.data(), b.size(), g_why, sizeof g_why) && strstr(g_why, "4 MB"),
        "4 MB: past 4 MB in all refused");
  CHECK(ds_file(ds, "a", 1) == 0 && ds_file(ds, "b", 1) == -1, "4 MB: the refused file isn't listed");
  data_free(ds);

  // timing: ~3.9 MB of rows
  std::string rows = "[";
  for (int i = 0; rows.size() < (3900u << 10); i++) {
    char row[160];
    snprintf(row, sizeof row, "%s{\"id\":%d,\"name\":\"row %d\",\"hp\":%d.5,\"tags\":[\"a\",\"b\"],\"on\":true}",
             i ? "," : "", i, i, i * 3);
    rows += row;
  }
  rows += "]";
  int64_t t0 = qpc_now();
  ds = parse(m, rows);
  double ms = qpc_to_ms(qpc_now() - t0);
  CHECK(ds != nullptr, "timing: 3.9 MB of rows parse");
  if (ds) {
    printf("  3.9 MB of rows: %.1f ms, %zu nodes, %.1f MB counted\n", ms, ds->nnodes, ds->booked / 1048576.0);
    t0 = qpc_now();
    std::string out = json_of(ds, ds->files[0].root);
    printf("  its JSON out: %.1f ms (%zu bytes)\n", qpc_to_ms(qpc_now() - t0), out.size());
    CHECK(out == rows, "timing: the rows come back the same");
  }
  data_free(ds);
  // the worst nodes per byte within 16 MB: [0,0,...] of 1.6 MB
  std::string z2 = "[0";
  while (z2.size() < (1600u << 10)) z2 += ",0";
  z2 += "]";
  t0 = qpc_now();
  ds = parse(m, z2);
  printf("  1.6 MB of zeros: %.1f ms, %s\n", qpc_to_ms(qpc_now() - t0), ds ? "accepted" : g_why);
  data_free(ds);
  CHECK(m.mem.total.load() == 0, "memory: all back");
}

// --- Lua --------------------------------------------------------------------------------------------------------------

struct T {
  Mod mod;
  LuaMod* lm;
  bool ok;
};
static T* mk(const char* script, const char* cfg = kCfg) {
  T* t = new T();
  mod_init(t->mod, "t", 0, sink);
  if (cfg) {
    t->mod.data = data_new(&t->mod);
    if (!data_add(t->mod.data, "cfg", (const uint8_t*)cfg, strlen(cfg), g_why, sizeof g_why)) printf("  (%s)\n", g_why);
    data_add(t->mod.data, "num", (const uint8_t*)"42", 2, g_why, sizeof g_why);
  }
  g_lm_open_api = api_open_lua;
  t->lm = lm_new(&t->mod);
  ScriptSrc s = {"main", script, strlen(script)};
  g_log.clear();
  t->ok = t->lm && lm_load(t->lm, &s, 1);
  if (!t->ok) printf("  (lua: %s %s)\n", t->lm ? t->lm->last_error : "", g_log.c_str());
  return t;
}
static void rm(T* t) {
  lm_close(t->lm);
  data_free(t->mod.data);
  delete t;
}
static std::string gstr(T* t, const char* name) {
  lua_getglobal(t->lm->L, name);
  const char* s = lua_tostring(t->lm->L, -1);
  std::string r = s ? s : "";
  lua_pop(t->lm->L, 1);
  return r;
}

static void test_lua() {
  T* t = mk(R"(
    local d = hod.data("cfg")
    local r = {}
    local function put(x) r[#r + 1] = tostring(x) end
    put(type(d)); put(d.a); put(math.type(d.a)); put(d.b[1]); put(d.b[2]); put(d.b[3]); put(#d.b); put(#d)
    put(d.c == "x\u{e9}\u{1F600}\n"); put(d.missing); put(d.b.x); put(d[1]); put(d.b["1"]); put(d.b[1.0]); put(d.b[1.5])
    put(d.n.deep[1].k); put(d.e); put(math.type(d.e)); put(d["x/y"]); put(d.g == 2^63)
    put(getmetatable(d)); put(d.b == d.b); put(d == d.b); put(d.n == hod.data("cfg").n)
    put(hod.data("num")); put(math.type(hod.data("num")))
    local ok, e = pcall(function() d.a = 2 end); put(ok); put(e:find("read%-only") ~= nil)
    ok, e = pcall(hod.data, "nope"); put(ok); put(e:find("no data 'nope'") ~= nil)
    ok = pcall(setmetatable, d, {}); put(ok)
    ok = pcall(rawget, d, "a"); put(ok)
    local keys = {}
    for k, v in pairs(d) do keys[#keys + 1] = k end
    put(table.concat(keys, ","))
    local n, arr = 0, {}
    for i, v in ipairs(d.b) do n = n + 1 end
    put(n)
    for k, v in pairs(d.b) do arr[#arr + 1] = k .. "=" .. tostring(v) end
    put(table.concat(arr, ","))
    local f = pairs(d)
    ok, e = pcall(f, d, "zzz"); put(ok)
    put(tostring(d):sub(1, 9))
    local cnt = 0
    for k in pairs(d.empty) do cnt = cnt + 1 end
    for k in pairs(d.ea) do cnt = cnt + 1 end
    put(cnt)
    print(d)
    out = table.concat(r, " ")
  )");
  CHECK(t->ok, "lua: the view script runs at load");
  std::string out = gstr(t, "out");
  const char* want =
      "userdata 1 integer true false nil 3 0 true nil nil nil nil true nil 7 1500.0 float 2 true locked true false true "
      "42 integer false true false true false false "
      "a,b,c,d,e,ea,empty,f,g,h,n,s,x/y,z,~ 2 1=true,2=false,3=nil false hod.data: 0";
  CHECK(out == want, "lua: views read, compare and iterate");
  if (out != want) printf("  got:  %s\n  want: %s\n", out.c_str(), want);
  CHECK(logged("<userdata>"), "lua: print shows a view by type");
  rm(t);
  t = mk("ok, e = pcall(hod.data, 'cfg')", nullptr);
  CHECK(t->ok && gstr(t, "e").find("no data 'cfg'") != std::string::npos, "lua: a mod without data");
  rm(t);
  t = mk("local d = hod.data('cfg') x = 0 for i = 1, 1000000 do x = x + d.n.deep[1].k end");
  CHECK(!t->ok && logged("instruction budget"), "lua: view reads are metered (the load budget runs out)");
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
  w->mod.data = data_new(&w->mod);
  data_add(w->mod.data, "cfg", (const uint8_t*)kCfg, strlen(kCfg), g_why, sizeof g_why);
  std::string big = "[0";
  for (int i = 0; i < 100000; i++) big += ",0";
  big += "]";
  data_add(w->mod.data, "big", (const uint8_t*)big.data(), big.size(), g_why, sizeof g_why);
  g_log.clear();
  w->wm = wm_load(&w->mod, g_mod.data(), (uint32_t)g_mod.size(), api_link_wasm, nullptr);
  if (!w->wm || w->mod.off.load()) printf("  (wasm load: %s)\n", g_log.c_str());
  return w;
}
static void wrm(W* w) {
  wm_close(w->wm);
  data_free(w->mod.data);
  delete w;
}
// Calls export fn with i32 args; returns its i32 result (or INT32_MIN on a trap)
static int32_t wi(W* w, const char* fn, std::vector<int32_t> a = {}, uint64_t units = kWasmHandlerUnits) {
  const void* av[4];
  for (size_t i = 0; i < a.size(); i++) av[i] = &a[i];
  IM3Function f = nullptr;
  if (wm_call(w->wm, fn, (uint32_t)a.size(), av, units, 200, &f) != WCALL_OK) return INT32_MIN;
  int32_t r = 0;
  const void* rv[1] = {&r};
  if (m3_GetRetCount(f) == 1) wm_get_results(w->wm, f, 1, rv);
  return r;
}
static double wd(W* w, const char* fn, int32_t a) {
  const void* av[1] = {&a};
  IM3Function f = nullptr;
  if (wm_call(w->wm, fn, 1, av, kWasmHandlerUnits, 200, &f) != WCALL_OK) return -12345;
  double r = 0;
  const void* rv[1] = {&r};
  wm_get_results(w->wm, f, 1, rv);
  return r;
}
static std::string wbuf(W* w, int32_t n) {
  size_t size = 0;
  uint8_t* mem = wm_memory(w->wm, &size);
  int32_t p = wi(w, "bufptr");
  return mem && p > 0 && n >= 0 && (size_t)(p + n) <= size ? std::string((const char*)mem + p, (size_t)n) : "<bad>";
}
static void wfill(W* w) {
  size_t size = 0;
  uint8_t* mem = wm_memory(w->wm, &size);
  int32_t p = wi(w, "bufptr");
  if (mem && p > 0) memset(mem + p, 'Z', 512);
}

static void test_wasm() {
  FILE* f = fopen("out\\datamod.wasm", "rb");
  if (!f) {
    CHECK(false, "wasm: out\\datamod.wasm (run from tools\\hodproxy\\tests\\harness)");
    return;
  }
  uint8_t tmp[65536];
  size_t n = fread(tmp, 1, sizeof tmp, f);
  fclose(f);
  g_mod.assign(tmp, tmp + n);
  W* w = wmk();
  CHECK(w->wm && !w->mod.off.load(), "wasm: the data module loads (all five data imports link)");
  // paths: 0 "", 1 /a, 2 /b, 3 /b/0, 4 /c, 5 /e, 6 /zz, 7 /b/01, 8 /x~1y, 9 /n/deep/0/k
  int32_t r = wi(w, "json", {2, 512});
  CHECK(r == 17 && wbuf(w, 17) == "[true,false,null]", "wasm: data writes the JSON text");
  wfill(w);
  CHECK(wi(w, "json", {2, 16}) == 17 && wbuf(w, 4) == "ZZZZ", "wasm: data too small: the size, nothing written");
  CHECK(wi(w, "json", {6, 512}) == -1 && wi(w, "json", {7, 512}) == -1, "wasm: data -1 for no such path");
  CHECK(wi(w, "json", {0, 512}) > 100, "wasm: data of the top");
  CHECK(wd(w, "num", 1) == 1 && wd(w, "num", 5) == 1500 && wd(w, "num", 3) == 1 && wd(w, "num", 8) == 2 &&
            wd(w, "num", 9) == 7,
        "wasm: data_num");
  CHECK(std::isnan(wd(w, "num", 4)) && std::isnan(wd(w, "num", 6)) && std::isnan(wd(w, "num", 2)),
        "wasm: data_num NaN for a string, nothing, an array");
  CHECK(wi(w, "len", {2}) == 3 && wi(w, "len", {0}) == 15 && wi(w, "len", {1}) == -1 && wi(w, "len", {6}) == -1,
        "wasm: data_len");
  r = wi(w, "str", {4, 512});
  CHECK(r == 8 && wbuf(w, 8) == "x\xC3\xA9\xF0\x9F\x98\x80\n", "wasm: data_str");
  CHECK(wi(w, "str", {1, 512}) == -1 && wi(w, "str", {4, 2}) == 8, "wasm: data_str -1 / too small");
  CHECK(wi(w, "key", {0, 0, 512}) == 1 && wbuf(w, 1) == "a", "wasm: data_key 0 (key order)");
  CHECK(wi(w, "key", {0, 14, 512}) == 1 && wbuf(w, 1) == "~", "wasm: data_key last");
  CHECK(wi(w, "key", {0, 15, 512}) == -1 && wi(w, "key", {0, -1, 512}) == -1 && wi(w, "key", {2, 0, 512}) == -1,
        "wasm: data_key -1 out of range or not an object");
  CHECK(wi(w, "noname") == -1, "wasm: data -1 for an unknown name");
  CHECK(!w->mod.off.load(), "wasm: still on");
  CHECK(wi(w, "bigjson") == 200003, "wasm: the size of 100k zeros");
  CHECK(wi(w, "bigjson", {}, 50000) == INT32_MIN && logged("gas budget spent") && w->mod.off.load(),
        "wasm: a long walk runs out of gas (the mod off)");
  wrm(w);
  w = wmk();
  CHECK(wi(w, "badname") == INT32_MIN && logged("name over 40") && w->mod.off.load(), "wasm: a long name traps");
  wrm(w);
  w = wmk();
  CHECK(wi(w, "oob") == INT32_MIN && w->mod.off.load(), "wasm: a buffer past memory traps");
  wrm(w);
  w = wmk();
  int32_t lr = wi(w, "logmany", {}, 2000000);
  CHECK(lr == INT32_MIN && logged("gas budget spent"), "wasm: hod.log pays gas");
  if (lr != INT32_MIN || !logged("gas budget spent")) printf("  (r %d, log tail: %s)\n", lr, g_log.substr(g_log.size() > 300 ? g_log.size() - 300 : 0).c_str());
  wrm(w);
  w = wmk();
  CHECK(wi(w, "logmany") != INT32_MIN, "wasm: 1000 log calls of 4 KB fit a handler's gas");
  wrm(w);
}

// --- the loader -------------------------------------------------------------------------------------------------------

static std::string g_root;
static void write_text(const std::string& path, const std::string& s) {
  FILE* f = fopen(path.c_str(), "wb");
  if (!f) {
    printf("cannot write %s\n", path.c_str());
    exit(2);
  }
  fwrite(s.data(), 1, s.size(), f);
  fclose(f);
}
static std::string mod_dir(const char* id) {
  std::string d = g_root + "\\behaviour\\" + id;
  CreateDirectoryA((g_root + "\\behaviour").c_str(), nullptr);
  CreateDirectoryA(d.c_str(), nullptr);
  return d;
}
static void reset() {
  for (int i = 0; i < g_nmods; i++) {
    loaded_free(g_mods[i]);
  }
  g_nmods = 0;
  g_log.clear();
}
static int run(const char* list) {
  reset();
  SetEnvironmentVariableA("HOD_BEHAVIOUR", list);
  SetEnvironmentVariableA("HOD_FEATURE_DATA", g_root.c_str());
  return load_mods(1, sink);
}
static LoadedMod* find(const char* id) {
  for (int i = 0; i < g_nmods; i++)
    if (!strcmp(g_mods[i]->mod.id, id)) return g_mods[i];
  return nullptr;
}

static void test_loader() {
  char cwd[MAX_PATH];
  GetCurrentDirectoryA(MAX_PATH, cwd);
  g_root = std::string(cwd) + "\\out\\data_tmp";
  CreateDirectoryA(g_root.c_str(), nullptr);
  std::string d = mod_dir("dm");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata cfg\ndata more\n");
  write_text(d + "\\main.lua", "got = hod.data('cfg').a + hod.data('more')[2]");
  write_text(d + "\\cfg.json", "{\"a\": 40}");
  write_text(d + "\\more.json", "[1, 2]");
  CHECK(run("dm") == 1 && logged("dm loaded (Lua yes, 0 WebAssembly, 2 data)"), "loader: two data files");
  LoadedMod* lm = find("dm");
  if (lm && lm->lua) {
    lua_getglobal(lm->lua->L, "got");
    CHECK(lua_tointeger(lm->lua->L, -1) == 42, "loader: scripts read the data at load");
    lua_pop(lm->lua->L, 1);
  }
  if (lm) {
    loaded_close(lm);
    CHECK(lm->mod.mem.total.load() == 0, "loader: closing frees the Lua state and the data");
  }
  write_text(d + "\\more.json", "[1, 2,]");
  CHECK(run("dm") == 0 && logged("not loaded: more.json line 1 col 7: an unexpected character"),
        "loader: a bad file turns the mod off");
  DeleteFileA((d + "\\more.json").c_str());
  CHECK(run("dm") == 0 && logged("more.json missing"), "loader: a missing file");
  write_text(d + "\\more.json", "\"" + std::string(3u << 20, 'm') + "\"");
  write_text(d + "\\cfg.json", "\"" + std::string(1u << 20, 'c') + "\"");
  CHECK(run("dm") == 0 && logged("more.json: the data is over 4 MB in all"), "loader: over 4 MB in all");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata Cfg\n");
  CHECK(run("dm") == 0 && logged("bad data name"), "loader: a bad data name");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata cfg\ndata cfg\n");
  CHECK(run("dm") == 0 && logged("data name used twice"), "loader: a data name twice");
  write_text(d + "\\behaviour.txt", "api 1\ndata cfg\n");
  CHECK(run("dm") == 0 && logged("no scripts"), "loader: data without scripts");
  std::string many = "api 1\nlua main\n";
  for (int i = 0; i < 33; i++) many += "data d" + std::to_string(i) + "\n";
  write_text(d + "\\behaviour.txt", many);
  CHECK(run("dm") == 0 && logged("more than 32 data files"), "loader: 33 data files");
  reset();
}

// hod.bytes (bh_bytes.h): bin lines, the Lua views and their unpack, the WASM imports, the limits
static void write_bytes(const std::string& path, const std::string& s) { write_text(path, s); }
static void test_bytes() {
  std::string d = mod_dir("bm");
  // sp.bin: i8 -2, u8 250, i16 -300, u16 65000, i32 -70000, u32 3000000000, f32 1.5, then "AB"
  std::string bin;
  auto put = [&](const void* p, size_t n) { bin.append((const char*)p, n); };
  int8_t a = -2;
  uint8_t b = 250;
  int16_t c = -300;
  uint16_t e = 65000;
  int32_t f = -70000;
  uint32_t g = 3000000000u;
  float h = 1.5f;
  put(&a, 1), put(&b, 1), put(&c, 2), put(&e, 2), put(&f, 4), put(&g, 4), put(&h, 4), bin += "AB";
  write_text(d + "\\behaviour.txt", "api 1\nlua main\nbin sp\nbin two\n");
  write_bytes(d + "\\sp.bin", bin);
  write_bytes(d + "\\two.bin", std::string("\x01\x02", 2));
  write_text(d + "\\main.lua", R"(
    local v = hod.bytes("sp")
    local r = {}
    local function put(...) for _, x in ipairs({...}) do r[#r + 1] = tostring(x) end end
    put(#v, v:len(), type(v), getmetatable(v))
    put(v:unpack("bBhHiIf", 0))
    put(math.type((v:unpack("i", 6))), math.type((v:unpack("f", 14))))
    put((v:unpack("x2H", 2)))
    put(v:unpack("B2", 18))
    put(v:unpack("b B", 0))
    put(select("#", v:unpack("B20", 0)), v == hod.bytes("sp"), v == hod.bytes("two"))
    local function err(f) local ok, m = pcall(f) return ok and "ok" or (m:gsub("^.-unpack: ", ""):gsub("^.-hod%.bytes: ", "")) end
    put(err(function() return v:unpack("I", 17) end), err(function() return v:unpack("B", 20) end))
    put(err(function() return v:unpack("B", 21) end), err(function() return v:unpack("q", 0) end))
    put(err(function() return v:unpack("B33", 0) end), err(function() return v:unpack("B", -1) end))
    put(err(function() return v:unpack("B", 1.5) end), err(function() return v:unpack("B0", 0) end))
    put(err(function() return hod.bytes("nope") end), err(function() v.x = 1 end))
    put(err(function() return v:unpack(string.rep("B", 33), 0) end))
    out = table.concat(r, "|")
  )");
  CHECK(run("bm") == 1 && logged("bm loaded (Lua yes, 0 WebAssembly, 0 data, 2 binary: 0 KB)"),
        "bytes: two bin files load");
  LoadedMod* lm = find("bm");
  std::string out;
  if (lm && lm->lua) {
    lua_getglobal(lm->lua->L, "out");
    if (const char* s = lua_tostring(lm->lua->L, -1)) out = s;
    lua_pop(lm->lua->L, 1);
  }
  const char* want =
      "20|20|userdata|locked|-2|250|-300|65000|-70000|3000000000|1.5|integer|float|65000|65|66|-2|250|20|true|false|"
      "4 bytes at 17 are past the end (20 bytes)|1 bytes at 20 are past the end (20 bytes)|"
      "1 bytes at 21 are past the end (20 bytes)|a format code is not one of b B h H i I f x|a count must be 1-32|"
      "the offset must be a whole number from 0|the offset must be a whole number from 0|a count must be 1-32|"
      "this mod has no binary data 'nope' (a \"bin nope\" line)|main:17: hod.bytes is read-only|more than 32 values";
  CHECK(out == want, "bytes: Lua views unpack and refuse");
  if (out != want) printf("  got:  %s\n  want: %s\n%s", out.c_str(), want, g_log.c_str());
  if (lm) CHECK(lm->mod.mem.total.load() < 1000000, "bytes: the files are not counted in the mod's 16 MB");
  // WASM: the imports over the same file
  FILE* wf = fopen("out\\datamod.wasm", "rb");
  CHECK(wf != nullptr, "bytes: out\\datamod.wasm");
  if (wf) {
    std::string wb(65536, '\0');
    wb.resize(fread(&wb[0], 1, wb.size(), wf));
    fclose(wf);
    write_bytes(d + "\\dmw.wasm", wb);
    write_text(d + "\\behaviour.txt", "api 1\nwasm dmw\nbin sp\n");
    CHECK(run("bm") == 1, "bytes: a WASM mod with a bin file loads");
    lm = find("bm");
    if (lm && lm->nwasm == 1) {
      W w;
      w.wm = lm->wasm[0];
      CHECK(wi(&w, "blen", {0}) == 20 && wi(&w, "blen", {1}) == -1, "bytes: wasm bytes_len (-1 unknown)");
      CHECK(wi(&w, "bread", {18, 8}) == 2 && wi(&w, "bread", {20, 8}) == 0 && wi(&w, "bread", {99, 8}) == 0 &&
                wi(&w, "bread", {0, 3}) == 3,
            "bytes: wasm bytes_read copies what is there");
      int32_t bp = wi(&w, "bufptr");
      size_t msz = 0;
      uint8_t* mem = wm_memory(lm->wasm[0], &msz);
      wi(&w, "bread", {14, 6});
      CHECK(mem && bp > 0 && (uint32_t)bp + 6 <= msz && !memcmp(mem + bp + 4, "AB", 2),
            "bytes: wasm bytes_read's bytes");
      CHECK(wi(&w, "bneg") == INT32_MIN && lm->mod.off.load(), "bytes: wasm a negative offset traps");
    } else {
      CHECK(false, "bytes: the WASM mod's module");
    }
  }
  // limits
  write_text(d + "\\behaviour.txt", "api 1\nlua main\nbin Sp\n");
  CHECK(run("bm") == 0 && logged("bad bin name"), "bytes: a bad bin name");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\nbin sp\nbin sp\n");
  CHECK(run("bm") == 0 && logged("bin name used twice"), "bytes: a bin name twice");
  std::string many = "api 1\nlua main\n";
  for (int i = 0; i < 9; i++) many += "bin b" + std::to_string(i) + "\n";
  write_text(d + "\\behaviour.txt", many);
  CHECK(run("bm") == 0 && logged("more than 8 bin files"), "bytes: 9 bin files");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\nbin sp\nbin gone\n");
  CHECK(run("bm") == 0 && logged("gone.bin missing"), "bytes: a missing bin file");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\nbin sp\nbin big\n");
  write_bytes(d + "\\big.bin", std::string((32u << 20) - 10, 'z'));
  CHECK(run("bm") == 0 && logged("big.bin: the binary data is over 32 MB in all"), "bytes: over 32 MB in all");
  write_bytes(d + "\\big.bin", std::string((32u << 20) - 20, 'z'));
  write_text(d + "\\main.lua", "n = #hod.bytes('big')");
  CHECK(run("bm") == 1, "bytes: exactly 32 MB in all loads");
  DeleteFileA((d + "\\big.bin").c_str());
  reset();
}

int main() {
  setvbuf(stdout, nullptr, _IONBF, 0);
  thread_init();
  clock_calibrate();
  printf("parse\n");
  test_parse();
  printf("lua\n");
  test_lua();
  printf("wasm\n");
  test_wasm();
  printf("loader\n");
  test_loader();
  printf("bytes\n");
  test_bytes();
  printf("%d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
