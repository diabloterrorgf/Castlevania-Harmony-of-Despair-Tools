// Tests of mod save data (tools/hodproxy/behaviour/bh_store.h, bh_store_api.h; spec v0.22): the file format (the
// CRC test vector, a file made by hodlib/modstores.encode), loading (ok / backup / new / lost / newer, store_from),
// writing (tmp + replace, .bak, save_id.json), transactions, the hooks' entry points (request + write, a new save,
// the title), the root and profile checks, stores.txt, the lock, the behaviour.txt lines, Lua hod.store and the WASM
// imports. Run from tools\hodproxy\tests\harness (it opens out\storemod.wasm and writes out\store_tmp).
#include <windows.h>
#include <cstdio>
#include <string>
#include <vector>
#include "../../../../tools/hodproxy/behaviour/bh_thread.h"
#include "../../../../tools/hodproxy/behaviour/bh_loader.h"
#include "../../../../tools/hodproxy/behaviour/bh_events.h"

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
  if (getenv("TRACE")) printf("  log: %s\n", line);
}
static bool logged(const char* s) { return g_log.find(s) != std::string::npos; }

static const char kU1[] = "0123456789abcdef0123456789abcdef";
static const char kU2[] = "fedcba9876543210fedcba9876543210";
static wchar_t g_root[MAX_PATH];

static std::wstring W(const std::string& s) {
  wchar_t b[1200];
  MultiByteToWideChar(CP_UTF8, 0, s.c_str(), -1, b, 1200);
  return b;
}
static std::string rd(const std::wstring& p) {
  uint8_t* b;
  size_t n;
  bool miss;
  if (!store_read_file(p.c_str(), &b, &n, &miss)) return "<none>";
  std::string s((char*)b, n);
  free(b);
  return s;
}
static void wr(const std::wstring& p, const std::string& s) {
  HANDLE h = CreateFileW(p.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, 0, nullptr);
  DWORD put;
  WriteFile(h, s.data(), (DWORD)s.size(), &put, nullptr);
  CloseHandle(h);
}
static void rmtree(const std::wstring& d) {
  WIN32_FIND_DATAW fd;
  HANDLE f = FindFirstFileW((d + L"\\*").c_str(), &fd);
  if (f != INVALID_HANDLE_VALUE) {
    do {
      std::wstring n = fd.cFileName;
      if (n == L"." || n == L"..") continue;
      std::wstring p = d + L"\\" + n;
      if (fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) rmtree(p);
      else DeleteFileW(p.c_str());
    } while (FindNextFileW(f, &fd));
    FindClose(f);
  }
  RemoveDirectoryW(d.c_str());
}
static std::wstring sdir(const char* u, bool debug = false) {
  return std::wstring(g_root) + L"\\hodmods\\" + W(u) + L"-SAVES" + (debug ? L"\\debug" : L"") + L"\\B13EBABEBABEBABE";
}
static int count_prefix(const std::wstring& dir, const std::wstring& prefix) {
  WIN32_FIND_DATAW fd;
  int n = 0;
  HANDLE f = FindFirstFileW((dir + L"\\" + prefix + L"*").c_str(), &fd);
  if (f != INVALID_HANDLE_VALUE) {
    do n++;
    while (FindNextFileW(f, &fd));
    FindClose(f);
  }
  return n;
}

// A fresh content root with the SDK profile's save, and the globals as after a good boot with the lock held
static void fresh_root() {
  GetFullPathNameW(L"out\\store_tmp\\root", MAX_PATH, g_root, nullptr);
  rmtree(g_root);
  CreateDirectoryW(L"out\\store_tmp", nullptr);
  CreateDirectoryW(g_root, nullptr);
  std::wstring p = g_root;
  for (const wchar_t* part : {L"\\B13EBABEBABEBABE", L"\\58410A7A", L"\\00000001", L"\\dchd_savedata"}) {
    p += part;
    CreateDirectoryW(p.c_str(), nullptr);
  }
  wr(p + L"\\savedata.dat", std::string(15104, 'S'));
  g_store = {};
  InitializeSRWLock(&g_store.io);
  g_store.sink = sink;
  wcscpy_s(g_store.root, g_root);
  store_w2u(g_root, g_store.root8, sizeof g_store.root8);
  snprintf(g_store.tools, sizeof g_store.tools, "test-tools");
  g_store.on = true;
  g_store.lock_state = 1;
  g_store.test_save_root = g_root;
  CreateDirectoryW((std::wstring(g_root) + L"\\hodmods").c_str(), nullptr);
}

struct T {
  Mod mod;
  LuaMod* lm;
  bool ok;
};
static T* mk(const char* uuid, const char* script, std::vector<std::string> from = {}, bool debug_store = false) {
  T* t = new T();
  mod_init(t->mod, "shield-rod", 0, sink);
  char fr[4][33] = {};
  for (size_t i = 0; i < from.size(); i++) memcpy(fr[i], from[i].c_str(), 33);
  t->mod.store = store_new(uuid, fr, (int)from.size(), debug_store);
  g_lm_open_api = api_open_lua;
  t->lm = lm_new(&t->mod);
  ScriptSrc s = {"main", script, strlen(script)};
  t->ok = t->lm && lm_load(t->lm, &s, 1);
  if (!t->ok) printf("  (lua: %s %s)\n", t->lm ? t->lm->last_error : "", g_log.c_str());
  return t;
}
static void rm(T* t) {
  lm_close(t->lm);
  store_free(t->mod.store);
  delete t;
}
static void use(std::vector<T*> ts) {
  g_store_nmods = 0;
  for (T* t : ts) g_store_mods[g_store_nmods++] = &t->mod;
}
static bool call(T* t, const char* fn, uint8_t ev = 0) {
  t->lm->cur_event = ev;
  bool ok = lm_call_global(t->lm, fn, 0, 0, kHandlerBudget, kHandlerCpuMs) == ENTRY_OK;
  t->lm->cur_event = 0;
  return ok;
}
static std::string gstr(T* t, const char* name) {
  lua_getglobal(t->lm->L, name);
  const char* s = lua_tostring(t->lm->L, -1);
  std::string r = s ? s : "<nil>";
  lua_pop(t->lm->L, 1);
  return r;
}
// The load hook, then the delivery (as a menu frame would)
static void load_and_deliver() {
  store_on_loaded();
  bool which[64];
  store_take_pending(which, 64);
}

static void test_format() {
  const char* d = "{\"rod_level\":4,\"seen_intro\":true,\"kills\":{\"bone_pillar\":12}}";
  CHECK(strlen(d) == 60 && store_file_crc(1, 2, (const uint8_t*)d, 60) == 0xfe0e7dbbu, "crc: the spec's test vector");
  // a file from hodlib/modstores.encode (2026-11-30)
  std::string py =
      "{\"format\":1,\"mod\":\"shield-rod\",\"mod_version\":3,\"data_version\":2,\"written\":\"2026-11-29T21:04:11Z\","
      "\"tools\":\"0.5.6-SUPERALPHA\",\"data_bytes\":134,\"crc32\":\"7b83085c\"}\n"
      "{\"rod_level\":4,\"seen_intro\":true,\"kills\":{\"bone_pillar\":12},\"name\":\"Ren\xc3\xa9 \\\"x\\\"\\n\",\"f\":1.5,"
      "\"arr\":[1,2.25,\"z\"],\"big\":-9007199254740992}\n";
  StoreMap m = {};
  char why[200] = "";
  CHECK(store_decode((const uint8_t*)py.data(), py.size(), m, why, sizeof why) == SD_OK, "decode: modstores.encode's file");
  if (why[0]) printf("  (%s)\n", why);
  CHECK(m.n == 7 && m.version == 2, "decode: 7 keys, data_version 2");
  int i = smap_find(m, "kills", 5);
  CHECK(i >= 0 && std::string(m.e[i].v->b) == "{\"bone_pillar\":12}", "decode: a table value");
  i = smap_find(m, "name", 4);
  CHECK(i >= 0 && std::string(m.e[i].v->b) == "\"Ren\xc3\xa9 \\\"x\\\"\\n\"", "decode: a string (UTF-8 kept, escapes)");
  char* line = (char*)malloc(m.bytes);
  smap_serialize(m, line);
  std::string ser(line, m.bytes);
  free(line);
  CHECK(ser == "{\"arr\":[1,2.25,\"z\"],\"big\":-9007199254740992,\"f\":1.5,\"kills\":{\"bone_pillar\":12},\"name\":\"Ren\xc3\xa9 "
               "\\\"x\\\"\\n\",\"rod_level\":4,\"seen_intro\":true}",
        "serialize: sorted keys, the size kept");
  uint32_t fn = 0;
  uint8_t* f = store_encode("shield-rod", 0, 2, ser.data(), (uint32_t)ser.size(), &fn);
  StoreMap m2 = {};
  CHECK(f && store_decode(f, fn, m2, why, sizeof why) == SD_OK && m2.n == 7 && m2.bytes == m.bytes, "encode -> decode");
  std::string fs((char*)f, fn);
  CHECK(fs.find("\"mod\":\"shield-rod\",\"mod_version\":0,\"data_version\":2,\"written\":\"") != std::string::npos &&
            fs.find("\"tools\":\"test-tools\"") != std::string::npos || fs.find("\"tools\":\"\"") != std::string::npos,
        "encode: modstores' header keys in order");
  FILE* o = fopen("out\\store_tmp\\interop.json", "wb");   // (checked by hodlib/modstores.decode after the run)
  if (o) fwrite(f, 1, fn, o), fclose(o);
  free(f);
  smap_free(m);
  smap_free(m2);
  auto bad = [&](std::string s, const char* want) {
    StoreMap x = {};
    why[0] = 0;
    StoreDecode r = store_decode((const uint8_t*)s.data(), s.size(), x, why, sizeof why);
    smap_free(x);
    bool ok = r == SD_BAD && strstr(why, want);
    if (!ok) printf("  (for %.60s: %d %s)\n", s.c_str(), (int)r, why);
    return ok;
  };
  std::string hdr = "{\"format\":1,\"mod\":\"m\",\"mod_version\":0,\"data_version\":0,\"written\":\"x\",\"data_bytes\":";
  auto file = [&](const std::string& data, int extra_crc = 0, const std::string& tail = "\n") {
    char c[16];
    snprintf(c, sizeof c, "%08x", store_file_crc(1, 0, (const uint8_t*)data.data(), data.size()) ^ extra_crc);
    return hdr + std::to_string(data.size()) + ",\"crc32\":\"" + c + "\"}\n" + data + tail;
  };
  StoreMap x = {};
  CHECK(store_decode((const uint8_t*)file("{}").data(), file("{}").size(), x, why, sizeof why) == SD_OK && x.n == 0,
        "decode: an empty store");
  std::string nt = file("{\"a\":1}", 0, "");
  CHECK(store_decode((const uint8_t*)nt.data(), nt.size(), x, why, sizeof why) == SD_OK, "decode: no final LF");
  smap_free(x);
  CHECK(bad(file("{\"a\":1}", 1), "CRC"), "decode: a wrong CRC");
  CHECK(bad(file("{\"a\":1}", 0, "\nx"), "not 7 bytes"), "decode: bytes after the data");
  CHECK(bad(file("[1]"), "not an object"), "decode: an array");
  CHECK(bad(file("{\"a\":{\"b\":{}}}"), "flat"), "decode: a nested table");
  CHECK(bad(file("{\"A\":1}"), "key"), "decode: a bad key");
  CHECK(bad(file("{\"a\":null}"), "null"), "decode: null");
  CHECK(bad(file("{\"a\":9007199254740993}"), "2^53"), "decode: an integer past 2^53");
  CHECK(bad("garbage", "no header"), "decode: no header line");
  CHECK(bad("{\"format\":true}\n{}", "format"), "decode: a bad format");
  std::string newer = "{\"format\":2}\nanything";
  CHECK(store_decode((const uint8_t*)newer.data(), newer.size(), x, why, sizeof why) == SD_NEWER, "decode: format 2 is newer");
  // one flipped bit in the format digit of a good file: still that file (its check is format 1's); a newer file's is its own's
  for (char digit : {'3', '5', '9'}) {
    std::string flip = file("{\"a\":1}");
    flip[10] = digit;
    CHECK(store_decode((const uint8_t*)flip.data(), flip.size(), x, why, sizeof why) == SD_OK && x.n == 1, "decode: a damaged format digit");
    smap_free(x);
    x = {};
    flip[flip.size() - 3] = '2';
    CHECK(store_decode((const uint8_t*)flip.data(), flip.size(), x, why, sizeof why) == SD_NEWER && x.n == 0, "decode: not good as format 1: newer");
  }
}

static void test_lua_and_transactions() {
  fresh_root();
  T* t = mk(kU1, R"(
    function before() ok0, why0 = hod.store.set("a", 1); st0 = hod.store.status(); rd0 = tostring(hod.store.ready()) end
    function fill()
      r = {}
      local function p(...) for _, v in ipairs({...}) do r[#r + 1] = tostring(v) end end
      p(hod.store.ready(), hod.store.status())
      p(hod.store.set("a", 1), hod.store.set("b.c", "x\n\"y"), hod.store.set("t", {k = 2, j = "s", z = true}))
      p(hod.store.set("arr", {1, 2.5, "q"}), hod.store.set("f", 0.1), hod.store.set("e", {}))
      p(hod.store.set("Bad", 1)); p(hod.store.set("n", {x = {1}})); p(hod.store.set("m", {1, x = 2}))
      p(hod.store.set("g", {[1] = 1, [3] = 3})); p(hod.store.set("h", 0/0)); p(hod.store.set("i", 1 << 60))
      p(hod.store.set("u", "\xff")); p(hod.store.set("fn", print))
      p(hod.store.set_version(3), hod.store.version())
      local used, allowed = hod.store.size(); p(used, allowed)
      local t = hod.store.get("t"); p(t.k, t.j, t.z, math.type(t.k))
      local a = hod.store.get("arr"); p(#a, a[2], a[3], math.type(a[1]))
      p(hod.store.get("b.c") == "x\n\"y", math.type(hod.store.get("f")), hod.store.get("missing"))
      p(table.concat(hod.store.keys(), ","))
      out = table.concat(r, " ")
    end
    function fail() hod.store.set("a", 99); hod.store.set("new", 1); error("boom") end
    function after() a_after = hod.store.get("a"); new_after = tostring(hod.store.get("new")) end
    function full() local s = string.rep("x", 4000); for i = 1, 300 do ok_full, why_full = hod.store.set("k" .. i, s) end end
    function flushit() fl = tostring(hod.store.flush()) end
    function del() hod.store.set("e", nil); hod.store.set("k1", nil) end
  )");
  use({t});
  CHECK(t->ok, "lua: loads");
  call(t, "before");
  CHECK(gstr(t, "why0") == "not ready (before the store event)" && gstr(t, "rd0") == "false", "set before the store event: refused");
  load_and_deliver();
  CHECK(t->mod.store->ready && t->mod.store->status == SS_NEW, "load: no files is new, ready after the delivery");
  CHECK(call(t, "fill"), "lua: fill runs");
  std::string out = gstr(t, "out");
  if (getenv("TRACE")) printf("  got: %s\n", out.c_str());
  CHECK(out.rfind("true new true true true true true true", 0) == 0, "lua: ready, new, six good sets");
  CHECK(out.find("false keys are 1-64 of a-z 0-9 _ . - false a table inside a table (tables are flat) false a table "
                 "mixes string keys and 1..n false array keys must be 1..n false NaN or an infinity false an integer past "
                 "2^53 false a string that is not UTF-8 false values are booleans, numbers, strings or flat tables true 3 ") !=
            std::string::npos,
        "lua: eight refused sets with their reasons (bad key, nested, mixed, gap, NaN, 2^60, not UTF-8, a function)");
  CHECK(out.find(" 2 s true integer 3 2.5 q integer true float a,arr,b.c,e,f,t") != std::string::npos,
        "lua: get copies tables and keeps integer/float, keys sorted");
  CHECK(t->mod.store->gen == 1, "a handler's changes commit once");
  call(t, "full");
  CHECK(gstr(t, "why_full") == "store full", "1 MB: set refused (store full)");
  CHECK(t->mod.store->live.bytes <= kStoreMaxBytes, "1 MB: the store stays under it");
  call(t, "flushit");
  CHECK(gstr(t, "fl") == "false", "flush outside stage_end / menu: false");
  call(t, "flushit", EV_STAGE_END);
  CHECK(gstr(t, "fl") == "true", "flush in stage_end: written");
  std::string f1 = rd(sdir(kU1) + L"\\store.json");
  StoreMap m = {};
  char why[200];
  CHECK(store_decode((const uint8_t*)f1.data(), f1.size(), m, why, sizeof why) == SD_OK && m.version == 3 &&
            smap_find(m, "k1", 2) >= 0,
        "flush: store.json decodes, version 3");
  smap_free(m);
  CHECK(rd(sdir(kU1) + L"\\save_id.json").find("\"xuid\":\"B13EBABEBABEBABE\"") != std::string::npos,
        "flush: save_id.json written");
  call(t, "del");
  call(t, "flushit", EV_MENU);
  CHECK(gstr(t, "fl") == "false", "flush: at most one per 10 s");
  t->mod.store->last_flush = 0;
  call(t, "flushit", EV_MENU);
  CHECK(gstr(t, "fl") == "true" && rd(sdir(kU1) + L"\\store.json.bak") == f1, "flush again: the old store becomes .bak");
  call(t, "flushit", EV_MENU);
  t->mod.store->last_flush = 0;
  call(t, "flushit", EV_MENU);
  CHECK(gstr(t, "fl") == "false", "flush with nothing changed: false");
  // the game's commit: request (snapshot) then the worker's write
  lua_State* L = t->lm->L;
  luaL_dostring(L, "function setz() hod.store.set('z', 'commit') end");
  call(t, "setz");
  std::string before = rd(sdir(kU1) + L"\\store.json");
  store_on_request();
  luaL_dostring(L, "function setq() hod.store.set('q', 'later') end");
  call(t, "setq");   // (after the request: not in this commit)
  store_on_written(false, false);
  CHECK(rd(sdir(kU1) + L"\\store.json") == before && !t->mod.store->snap, "a failed game write: nothing written");
  store_on_request();
  store_on_written(true, false);
  std::string after = rd(sdir(kU1) + L"\\store.json");
  CHECK(after.find("\"z\":\"commit\"") != std::string::npos && after.find("\"q\":\"later\"") != std::string::npos,
        "the game's commit writes the committed state at its request");
  CHECK(t->mod.store->disk_gen == t->mod.store->gen, "the commit is on disk");
  // a snapshot during an open transaction takes the state before it
  luaL_dostring(L, "function mid() hod.store.set('mid', 1); probe() end");
  lua_pushcfunction(L, [](lua_State*) -> int {
    store_on_request();
    return 0;
  });
  lua_setglobal(L, "probe");
  luaL_dostring(L, "function pre() hod.store.set('pre', 1) end");
  call(t, "pre");   // (a committed change, so the request has something to take)
  call(t, "mid");
  std::string snap(t->mod.store->snap ? (char*)t->mod.store->snap : "", t->mod.store->snap_len);
  CHECK(t->mod.store->snap && snap.find("\"mid\"") == std::string::npos && snap.find("\"pre\"") != std::string::npos,
        "a snapshot mid-transaction: the committed state");
  CHECK(smap_find(t->mod.store->live, "mid", 3) >= 0, "...the transaction itself committed after it");
  store_on_written(true, false);
  CHECK(rd(sdir(kU1) + L"\\store.json").find("\"mid\"") == std::string::npos, "...and that is what was written");
  // the title: unwritten changes go
  store_on_title();
  luaL_dostring(L, "function g2() g2v = tostring(hod.store.get('mid')); g2r = tostring(hod.store.ready()) end");
  call(t, "g2");
  CHECK(gstr(t, "g2v") == "nil" && gstr(t, "g2r") == "false", "title: not ready, nothing to read");
  load_and_deliver();
  call(t, "g2");
  CHECK(gstr(t, "g2r") == "true" && gstr(t, "g2v") == "nil" && t->mod.store->status == SS_OK, "reload: ok, the unwritten key gone");
  luaL_dostring(L, "function gz() gzv = hod.store.get('z') end");
  call(t, "gz");
  CHECK(gstr(t, "gzv") == "commit", "reload: the committed key");
  // read-only after fail-closed
  t->mod.off.store(true);
  CHECK(!store_writable(t->mod), "a mod that went off: read-only");
  t->mod.off.store(false);
  // (last: a script error turns the mod off)
  uint64_t g0 = t->mod.store->gen;
  CHECK(!call(t, "fail"), "lua: fail raises");
  CHECK(smap_find(t->mod.store->live, "new", 3) < 0 && t->mod.store->gen == g0, "a failed handler's store changes are rolled back");
  int ia = smap_find(t->mod.store->live, "a", 1);
  CHECK(ia >= 0 && std::string(t->mod.store->live.e[ia].v->b) == "1", "...the old value back");
  CHECK(!store_writable(t->mod), "...and the mod, now off, is read-only");
  rm(t);
}

static void test_load_states() {
  fresh_root();
  T* t = mk(kU1, "");
  use({t});
  CreateDirectoryW((std::wstring(g_root) + L"\\hodmods\\" + W(kU1) + L"-SAVES").c_str(), nullptr);
  CreateDirectoryW(sdir(kU1).c_str(), nullptr);
  std::string data = "{\"a\":1}";
  uint32_t n;
  uint8_t* good = store_encode("m", 0, 5, data.data(), (uint32_t)data.size(), &n);
  std::string gs((char*)good, n);
  free(good);
  wr(sdir(kU1) + L"\\store.json", "broken");
  wr(sdir(kU1) + L"\\store.json.bak", gs);
  g_log.clear();
  load_and_deliver();
  CHECK(t->mod.store->status == SS_BACKUP && t->mod.store->live.version == 5 && logged("loaded store.json.bak"),
        "a bad store.json with a good .bak: backup");
  wr(sdir(kU1) + L"\\store.json.bak", "also broken");
  store_on_title();
  load_and_deliver();
  CHECK(t->mod.store->status == SS_LOST && t->mod.store->live.n == 0, "both bad: lost, empty");
  CHECK(count_prefix(sdir(kU1), L"store.json.bad-") == 1 && count_prefix(sdir(kU1), L"store.json.bak.bad-") == 1 &&
            !store_exists((sdir(kU1) + L"\\store.json").c_str()),
        "lost: the bad files set aside");
  // held by another program (a sync client) while the game loads: neither damaged nor replaced
  std::string newer_data = "{\"a\":2}";
  good = store_encode("m", 0, 5, newer_data.data(), (uint32_t)newer_data.size(), &n);
  std::string gs2((char*)good, n);
  free(good);
  const std::wstring sj = sdir(kU1) + L"\\store.json", sb = sj + L".bak";
  for (int held = 0; held < 2; held++) {   // (store.json held; store.json broken and the .bak held)
    wr(sj, held ? "broken" : gs2);
    wr(sb, gs);
    HANDLE hold = CreateFileW((held ? sb : sj).c_str(), GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE,
                              nullptr, OPEN_EXISTING, 0, nullptr);
    CHECK(hold != INVALID_HANDLE_VALUE, "held: the file is open for writing");
    store_on_title();
    g_log.clear();
    load_and_deliver();
    CloseHandle(hold);
    CHECK(store_status_of(t->mod) == SS_IN_USE && !store_writable(t->mod) && logged("held by another program"),
          "held: in_use, read-only");
    store_on_request();
    store_on_written(true, false);
    CHECK(rd(sj) == (held ? "broken" : gs2) && rd(sb) == gs && count_prefix(sdir(kU1), L"store.json.bad-") == 1,
          "held: both files as they were");
    store_on_title();
    load_and_deliver();
    CHECK(t->mod.store->status == (held ? SS_BACKUP : SS_OK) && store_writable(t->mod), "held: the next load reads it");
  }
  DeleteFileW(sb.c_str());
  wr(sdir(kU1) + L"\\store.json", "{\"format\":2,\"x\":1}\nnewer data");
  store_on_title();
  load_and_deliver();
  CHECK(store_status_of(t->mod) == SS_NEWER && !store_writable(t->mod), "format 2: newer, read-only");
  CHECK(rd(sdir(kU1) + L"\\store.json") == "{\"format\":2,\"x\":1}\nnewer data", "newer: the file left alone");
  // store_from: a second mod without files starts from the first's
  DeleteFileW((sdir(kU1) + L"\\store.json").c_str());
  wr(sdir(kU1) + L"\\store.json", gs);
  T* t2 = mk(kU2, "function s() hod.store.set('b', 2) end function s2() hod.store.set('c', 3) end", {kU1});
  use({t, t2});
  store_on_title();
  load_and_deliver();
  CHECK(t2->mod.store->status == SS_OK && smap_find(t2->mod.store->live, "a", 1) >= 0 && t2->mod.store->live.version == 5,
        "store_from: the source's data");
  CHECK(!store_exists(sdir(kU2).c_str()), "store_from: nothing written at load");
  call(t2, "s");
  store_on_request();
  store_on_written(true, false);
  CHECK(rd(sdir(kU2) + L"\\store.json.bak") == gs && rd(sdir(kU1) + L"\\store.json") == gs,
        "store_from: copied byte for byte at the first write (now its .bak), the source stays");
  // a write of the loaded save fails while its file is made: the game forgets the save (+0xE8 0), so the next write looks like
  // a new one. It is not (B-fork-store-lost-after-failed-save): the stores stay, and the change made meanwhile is written
  call(t2, "s2");
  store_on_request();
  store_on_written(false, false);
  store_on_request();
  store_on_written(false, true);   // (fails again, now with no save known)
  store_on_request();
  store_on_written(true, true);
  CHECK(count_prefix(std::wstring(g_root) + L"\\hodmods\\" + W(kU1) + L"-SAVES", L"B13EBABEBABEBABE.old-") == 0 &&
            rd(sdir(kU1) + L"\\store.json") == gs && t->mod.store->live.n > 0,
        "a failed write of a known save: the next good one sets no store aside");
  CHECK(rd(sdir(kU2) + L"\\store.json").find("\"c\":3") != std::string::npos, "...and writes the change made meanwhile");
  // failed, then the title and no save there any more: the next write does make a new one
  // (the cases below: the title and a load forget the failure)
  store_on_request();
  store_on_written(false, false);
  store_on_title();
  CHECK(!g_store.write_failed, "the title forgets a failed write");
  load_and_deliver();
  // a new game save: the live folders set aside, empty stores; its first write fails, and the game knows the save already
  // at the next one, which is then the one that makes it
  store_on_written(false, true);
  CHECK(store_exists((sdir(kU1) + L"\\store.json").c_str()), "new save: a failed write sets nothing aside");
  store_on_written(true, false);
  CHECK(count_prefix(std::wstring(g_root) + L"\\hodmods\\" + W(kU1) + L"-SAVES", L"B13EBABEBABEBABE.old-") == 1 &&
            !store_exists(sdir(kU1).c_str()),
        "new save: the old store set aside");
  CHECK(t->mod.store->status == SS_NEW && t->mod.store->live.n == 0 && t2->mod.store->live.n == 0, "new save: empty, new");
  // a debug store
  T* t3 = mk(kU1, "function s() hod.store.set('dbg', 1); st3 = hod.store.status() end", {}, true);
  use({t3});
  store_on_title();
  load_and_deliver();
  call(t3, "s");
  CHECK(gstr(t3, "st3") == "debug", "debug store: status debug");
  t3->lm->cur_event = EV_MENU;
  luaL_dostring(t3->lm->L, "fl3 = tostring(hod.store.flush())");
  t3->lm->cur_event = 0;
  CHECK(rd(sdir(kU1, true) + L"\\store.json").find("\"dbg\":1") != std::string::npos, "debug store: its own folder");
  rm(t3);
  rm(t2);
  rm(t);
}

static void test_root_and_txt() {
  fresh_root();
  T* t = mk(kU1, "");
  use({t});
  wchar_t other[MAX_PATH];
  GetFullPathNameW(L"out\\store_tmp", MAX_PATH, other, nullptr);
  g_store.test_save_root = other;
  g_log.clear();
  load_and_deliver();
  CHECK(g_store.late_off && store_status_of(t->mod) == SS_OFF && !t->mod.store->ready, "another save root: off");
  CHECK(logged("is not the save's root"), "another save root: logged");
  fresh_root();
  std::wstring prof = std::wstring(g_root) + L"\\B13EBABEBABEBABE";
  MoveFileExW(prof.c_str(), (std::wstring(g_root) + L"\\00000000000000AB").c_str(), 0);
  g_store.resolved = false;
  load_and_deliver();
  CHECK(!g_store.late_off && !wcscmp(g_store.xuid, L"00000000000000AB"), "one other profile with a save: that one");
  fresh_root();
  CreateDirectoryW((std::wstring(g_root) + L"\\0000000000000000").c_str(), nullptr);
  g_store.resolved = false;
  CHECK(store_resolve() && !wcscmp(g_store.xuid, L"B13EBABEBABEBABE"), "the SDK profile wins; all-zero never a profile");
  // stores.txt
  char why[600];
  std::string r8;
  {
    char b[1200];
    WideCharToMultiByte(CP_UTF8, 0, g_root, -1, b, sizeof b, nullptr, nullptr);
    r8 = b;
  }
  auto txt = [&](const std::string& s) { return store_parse_txt((const uint8_t*)s.data(), s.size(), why, sizeof why); };
  CHECK(txt("format 1\nroot " + r8 + "\ntools 0.5.6\n") && !strcmp(g_store.tools, "0.5.6"), "stores.txt: good");
  CHECK(!txt("format 2\nroot " + r8 + "\ntools x\n") && strstr(why, "format 2"), "stores.txt: format 2 refused");
  CHECK(!txt("format 1\ntools x\nroot " + r8 + "\n"), "stores.txt: lines out of order refused");
  CHECK(!txt("format 1\nroot relative\\path\ntools x\n") && strstr(why, "not a full path"), "stores.txt: a relative root");
  CHECK(!txt("format 1\nroot " + r8 + "\\..\\x\ntools x\n") && strstr(why, ".."), "stores.txt: .. refused");
  CHECK(!txt("format 1\nroot C:\\no\\such\\folder\\here\ntools x\n") && strstr(why, "does not exist"), "stores.txt: missing root");
  CHECK(!txt("format 1\nroot " + r8 + "\ntools x\nextra 1\n"), "stores.txt: a fourth line refused");
  CHECK(!txt("format 1\nroot \xff\xfe\ntools x\n") && strstr(why, "UTF-8"), "stores.txt: a root that is not UTF-8");
  wchar_t exe[MAX_PATH];
  GetModuleFileNameW(nullptr, exe, MAX_PATH);
  *wcsrchr(exe, L'\\') = 0;
  char e8[1200];
  WideCharToMultiByte(CP_UTF8, 0, exe, -1, e8, sizeof e8, nullptr, nullptr);
  CHECK(!txt(std::string("format 1\nroot ") + e8 + "\ntools x\n") && strstr(why, "own folder"), "stores.txt: the game's folder");
  CHECK(!txt("format 1\nroot " + r8 + std::string(1100, 'x') + "\ntools x\n") && strstr(why, "1,024"), "stores.txt: a long line");
  rm(t);
}

static void test_boot_and_lock() {
  fresh_root();
  std::wstring fd = std::wstring(g_root) + L"\\..\\feature";
  wchar_t fdf[MAX_PATH];
  GetFullPathNameW(fd.c_str(), MAX_PATH, fdf, nullptr);
  CreateDirectoryW(fdf, nullptr);
  CreateDirectoryW((std::wstring(fdf) + L"\\behaviour").c_str(), nullptr);
  char r8[1200];
  WideCharToMultiByte(CP_UTF8, 0, g_root, -1, r8, sizeof r8, nullptr, nullptr);
  wr(std::wstring(fdf) + L"\\behaviour\\stores.txt", std::string("format 1\nroot ") + r8 + "\ntools t1\n");
  g_store = {};
  g_log.clear();
  store_boot(fdf, sink);
  CHECK(g_store.on && logged("store: on (hodstores 1, hodstores 2, hodstores 3;"), "boot: on, the three marks logged");
  CHECK(store_lock_held(), "boot: the lock is held");
  std::string info = rd(std::wstring(g_root) + L"\\hodmods\\store.lock.info");
  CHECK(info.rfind("exe ", 0) == 0 && info.find("\npid ") != std::string::npos && info.find("\ntime ") != std::string::npos &&
            info.find("\ntools t1\n") != std::string::npos,
        "boot: store.lock.info's four lines");
  HANDLE h = CreateFileW((std::wstring(g_root) + L"\\hodmods\\store.lock").c_str(), GENERIC_READ | GENERIC_WRITE, 0,
                         nullptr, OPEN_ALWAYS, 0, nullptr);
  DWORD e = GetLastError();
  CHECK(h == INVALID_HANDLE_VALUE && e == ERROR_SHARING_VIOLATION, "the Mod Loader sees the lock held (sharing violation)");
  HANDLE first = g_store.lock;
  // a second game on the same root: in_use after 5 s
  g_store = {};
  g_log.clear();
  store_boot(fdf, sink);
  T* t = mk(kU1, "");
  use({t});
  CHECK(!store_lock_held() && g_store.lock_state == 2 && store_status_of(t->mod) == SS_IN_USE, "a second game: in_use");
  CHECK(logged("store.lock is held (") && logged("test_bh_store.exe"), "in_use: logged with the holder's exe");
  load_and_deliver();
  CHECK(!t->mod.store->ready, "in_use: never ready");
  CloseHandle(first);
  rm(t);
  // no stores.txt
  DeleteFileW((std::wstring(fdf) + L"\\behaviour\\stores.txt").c_str());
  g_store = {};
  g_log.clear();
  store_boot(fdf, sink);
  CHECK(!g_store.on && logged("no stores.txt: mod save data off"), "no stores.txt: off");
}

static void test_manifest() {
  Manifest m;
  char why[200];
  std::string base = "api 1\nlua main\n";
  std::string good = base + "uuid " + kU1 + "\nstore_from " + kU2 + "\ndebug_store 1\n";
  CHECK(manifest_parse(good.c_str(), good.size(), 1, &m, why, sizeof why) &&
            !strcmp(m.uuid, kU1) && m.nfrom == 1 && !strcmp(m.from[0], kU2) && m.debug_store == 1,
        "manifest: uuid, store_from, debug_store");
  auto refused = [&](const std::string& s, const char* w) {
    bool r = !manifest_parse(s.c_str(), s.size(), 1, &m, why, sizeof why) && strstr(why, w);
    if (!r) printf("  (%s)\n", why);
    return r;
  };
  CHECK(refused(base + "uuid " + kU1 + "\nuuid " + kU1 + "\n", "twice"), "manifest: uuid twice");
  CHECK(refused(base + "uuid ABCDEF\n", "32 lower-case"), "manifest: a bad uuid");
  CHECK(refused(base + "uuid " + std::string(kU1).substr(0, 31) + "G\n", "32 lower-case"), "manifest: a non-hex uuid");
  CHECK(refused(base + "store_from " + kU2 + "\nstore_from " + kU2 + "\n", "twice"), "manifest: store_from twice");
  CHECK(refused(base + "uuid " + kU1 + "\nstore_from " + kU1 + "\n", "own uuid"), "manifest: store_from its own");
  std::string five = base;
  for (int i = 0; i < 5; i++) five += "store_from " + std::string(31, 'a') + (char)('0' + i) + "\n";
  CHECK(refused(five, "more than 4"), "manifest: five store_from");
  CHECK(refused(base + "debug_store 2\n", "0 or 1"), "manifest: debug_store 2");
  std::string mv = base + "mod_version 1000000\n";
  CHECK(manifest_parse(mv.c_str(), mv.size(), 1, &m, why, sizeof why) && m.mod_version == 1000000, "manifest: mod_version");
  mv = base;
  CHECK(manifest_parse(mv.c_str(), mv.size(), 1, &m, why, sizeof why) && m.mod_version == -1, "manifest: no mod_version");
  CHECK(refused(base + "mod_version 0\n", "1-1000000"), "manifest: mod_version 0");
  CHECK(refused(base + "mod_version 1000001\n", "1-1000000"), "manifest: mod_version above 1,000,000");
  CHECK(refused(base + "mod_version 07\n", "1-1000000"), "manifest: mod_version with a leading 0");
  CHECK(refused(base + "mod_version x\n", "1-1000000"), "manifest: mod_version not a number");
  CHECK(refused(base + "mod_version 2\nmod_version 2\n", "twice"), "manifest: mod_version twice");
}

static std::vector<uint8_t> g_wasm;
struct WT {
  Mod mod;
  WasmMod* wm;
};
static int32_t wi(WT* w, const char* fn, std::vector<int32_t> a = {}, uint8_t ev = 0) {
  const void* av[4];
  for (size_t i = 0; i < a.size(); i++) av[i] = &a[i];
  IM3Function f = nullptr;
  w->wm->cur_event = ev;
  WasmCallResult r = wm_call(w->wm, fn, (uint32_t)a.size(), av, kWasmHandlerUnits, 200, &f);
  w->wm->cur_event = 0;
  if (r != WCALL_OK) return INT32_MIN;
  int32_t v = 0;
  const void* rv[1] = {&v};
  if (m3_GetRetCount(f) == 1) wm_get_results(w->wm, f, 1, rv);
  return v;
}
static std::string wbuf(WT* w, int n) {
  size_t mem = 0;
  uint8_t* base = wm_memory(w->wm, &mem);
  int p = wi(w, "bufptr");
  return std::string((char*)base + p, (size_t)n);
}

static void test_wasm() {
  FILE* f = fopen("out\\storemod.wasm", "rb");
  CHECK(f != nullptr, "wasm: out\\storemod.wasm (run from tools\\hodproxy\\tests\\harness)");
  if (!f) return;
  uint8_t b[65536];
  size_t n = fread(b, 1, sizeof b, f);
  fclose(f);
  g_wasm.assign(b, b + n);
  fresh_root();
  WT* w = new WT();
  mod_init(w->mod, "wmod", 0, sink);
  w->mod.store = store_new(kU2, nullptr, 0, false);
  w->wm = wm_load(&w->mod, g_wasm.data(), (uint32_t)g_wasm.size(), api_link_wasm, nullptr);
  CHECK(w->wm && !w->mod.off.load(), "wasm: loads with the store imports");
  if (!w->wm || w->mod.off.load()) {
    printf("  (%s)\n", g_log.c_str());
    return;
  }
  g_store_nmods = 1;
  g_store_mods[0] = &w->mod;
  CHECK(wi(w, "ready") == 0 && wi(w, "set", {3}) == 0, "wasm: not ready before the event");
  load_and_deliver();
  CHECK(wi(w, "ready") == 1 && wi(w, "status") == 1, "wasm: ready, status 1 (new)");
  CHECK(wi(w, "set", {0}) == 1, "wasm: set a JSON object");
  int len = wi(w, "get", {1024});
  CHECK(len > 0 && wbuf(w, len) == "{\"a\":\"x\",\"b\":2.5}", "wasm: get, canonical (sorted keys)");
  CHECK(wi(w, "set", {1}) == 0 && wi(w, "set", {2}) == 0 && wi(w, "set", {4}) == 0, "wasm: nested, not JSON, null refused");
  CHECK(wi(w, "set", {0}) == 1 && wi(w, "badkey") == 0, "wasm: a bad key refused");
  CHECK(wi(w, "get", {3}) == len, "wasm: a small buffer gets the size, nothing written");
  CHECK(wi(w, "set", {5}) == 1 && wi(w, "get", {1024}) == 5 && wbuf(w, 5) == "[1,2]", "wasm: an array");
  CHECK(wi(w, "keys", {1024}) == 5 && wbuf(w, 5) == "[\"w\"]", "wasm: keys");
  CHECK(wi(w, "setver", {7}) == 1 && wi(w, "ver") == 7 && wi(w, "setver", {-1}) == 0, "wasm: versions");
  int sz = wi(w, "size");
  CHECK(sz / 100000 == 11 && sz % 100000 == 1024, "wasm: size (used, allowed)");
  if (sz / 100000 != 11) printf("  (size %d)\n", sz);
  CHECK(wi(w, "set_then_trap") == INT32_MIN, "wasm: a trap");
  // (the trap fails the mod closed: its transaction rolled back)
  CHECK(w->mod.store->live.n == 1 && std::string(w->mod.store->live.e[0].v->b) == "[1,2]", "wasm: a trapped entry rolled back");
  w->mod.off.store(false);
  CHECK(wi(w, "flush") == 0 && wi(w, "flush", {}, EV_STAGE_END) == 1, "wasm: flush only in stage_end / menu");
  CHECK(wi(w, "oob") == INT32_MIN, "wasm: an out-of-bounds buffer traps");
  w->mod.off.store(false);
  CHECK(wi(w, "del") == 1 && wi(w, "get", {1024}) == 0 && wi(w, "clear") == 1, "wasm: delete, nil, clear");
  wm_close(w->wm);
  store_free(w->mod.store);
  delete w;
}

static void test_event() {
  // the store event through the engine: a Lua mod's store("loaded") handler at the menu frame point
  fresh_root();
  g_lm_open_api = api_open_lua;
  LoadedMod* lm = (LoadedMod*)calloc(1, sizeof(LoadedMod));
  mod_init(lm->mod, "evmod", 0, sink);
  lm->mod.store = store_new(kU1, nullptr, 0, false);
  lm->lua = lm_new(&lm->mod);
  const char* src = "hod.on('store', function(why) got = why; rdy = hod.store.ready(); hod.store.set('seen', true) end)";
  ScriptSrc s = {"main", src, strlen(src)};
  CHECK(lm_load(lm->lua, &s, 1), "event: the mod loads");
  lm->mod.loading = false;
  g_mods[0] = lm;
  g_nmods = 1;
  heard_publish(lm);
  g_store_mods[0] = &lm->mod;
  g_store_nmods = 1;
  store_on_loaded();
  CHECK(!lm->mod.store->ready && g_store.pending, "event: pending after the load");
  ev_menu(0, -1);
  lua_getglobal(lm->lua->L, "got");
  std::string got = lua_tostring(lm->lua->L, -1) ? lua_tostring(lm->lua->L, -1) : "<nil>";
  lua_pop(lm->lua->L, 1);
  lua_getglobal(lm->lua->L, "rdy");
  bool rdy = lua_toboolean(lm->lua->L, -1);
  lua_pop(lm->lua->L, 1);
  CHECK(got == "loaded" && rdy, "event: store(\"loaded\") at the menu frame, ready inside it");
  CHECK(smap_find(lm->mod.store->live, "seen", 4) >= 0 && lm->mod.store->gen == 1, "event: the handler's set committed");
  g_nmods = 0;
  g_store_nmods = 0;
  loaded_free(lm);
}

// --- the version guard (spec v0.24) ------------------------------------------------------------------------------------
static int count_of(const char* s) {
  int n = 0;
  for (size_t at = g_log.find(s); at != std::string::npos; at = g_log.find(s, at + 1)) n++;
  return n;
}
static std::string stamped(int mod_version, const char* data) {
  uint32_t n;
  uint8_t* f = store_encode("shield-rod", mod_version, 1, data, (uint32_t)strlen(data), &n);
  std::string s((char*)f, n);
  free(f);
  return s;
}
static void place(const char* u, const std::string& file, const wchar_t* name = L"store.json", bool debug = false) {
  CreateDirectoryW((std::wstring(g_root) + L"\\hodmods\\" + W(u) + L"-SAVES").c_str(), nullptr);
  if (debug) CreateDirectoryW((std::wstring(g_root) + L"\\hodmods\\" + W(u) + L"-SAVES\\debug").c_str(), nullptr);
  CreateDirectoryW(sdir(u, debug).c_str(), nullptr);
  wr(sdir(u, debug) + L"\\" + name, file);
}
static const char kGuardLua[] = R"(
function w()
  local function two(a, b) return tostring(a) .. "," .. tostring(b) end
  r_set = two(hod.store.set("a", 2))
  r_del = two(hod.store.set("a", nil))
  r_clear = two(hod.store.clear())
  r_ver = two(hod.store.set_version(3))
  r_writable = tostring(hod.store.writable())
  r_status = hod.store.status()
  r_get = tostring(hod.store.get("a"))
  r_version = tostring(hod.store.version())
end
function s() r_set = tostring(hod.store.set("b", 9)) r_writable = tostring(hod.store.writable()) r_status = hod.store.status() end
)";
static void test_version_guard() {
  fresh_root();
  T* t = mk(kU1, kGuardLua);
  t->mod.store->mod_r = 3;   // (R: behaviour.txt's mod_version 3)
  use({t});
  std::string v5 = stamped(5, "{\"a\":1}");
  place(kU1, v5);
  g_log.clear();
  load_and_deliver();
  ModStore* st = t->mod.store;
  CHECK(st->status == SS_OK && st->stamp == 5 && st->newer_mod && store_status_of(t->mod) == SS_NEWER_MOD &&
            !store_writable(t->mod),
        "guard: stamp 5 > R 3: read-only, status newer_mod");
  CHECK(logged("store: written by version 5 of this mod, this is version 3: store read-only"), "guard: the load line");
  CHECK(call(t, "w"), "guard: the calls run");
  CHECK(gstr(t, "r_set") == "false,newer mod version" && gstr(t, "r_del") == "false,newer mod version" &&
            gstr(t, "r_clear") == "false,newer mod version" && gstr(t, "r_ver") == "false,newer mod version",
        "guard: set, set(nil), clear, set_version -> false, \"newer mod version\"");
  CHECK(gstr(t, "r_writable") == "false" && gstr(t, "r_status") == "newer_mod", "guard: writable() false, status newer_mod");
  CHECK(gstr(t, "r_get") == "1" && gstr(t, "r_version") == "1", "guard: reads stay (get, version)");
  CHECK(count_of("store: write refused (newer mod version)") == 1, "guard: the refused line, once");
  t->lm->cur_event = EV_MENU;
  luaL_dostring(t->lm->L, "r_flush = tostring(hod.store.flush())");
  t->lm->cur_event = 0;
  CHECK(gstr(t, "r_flush") == "false" && rd(sdir(kU1) + L"\\store.json") == v5, "guard: flush false, the file untouched");
  store_on_request();
  store_on_written(true, false);
  CHECK(rd(sdir(kU1) + L"\\store.json") == v5, "guard: the game's save writes nothing over it");
  store_on_title();
  load_and_deliver();
  call(t, "w");
  CHECK(count_of("store read-only") == 1 && count_of("write refused (newer mod version)") == 1,
        "guard: each line once per start (a second load)");
  // S == R: writable, and every write stamps R
  st->mod_r = 5;
  store_on_title();
  load_and_deliver();
  CHECK(!st->newer_mod && store_status_of(t->mod) == SS_OK && call(t, "s") && gstr(t, "r_set") == "true" &&
            gstr(t, "r_writable") == "true" && gstr(t, "r_status") == "ok",
        "guard: S == R: writable");
  st->mod_r = 7;   // (R above S: writable, the write stamps 7)
  store_on_title();
  load_and_deliver();
  call(t, "s");
  store_on_request();
  store_on_written(true, false);
  CHECK(rd(sdir(kU1) + L"\\store.json").find("\"mod_version\":7,") != std::string::npos, "guard: a write stamps R (7)");
  // the .bak's stamp when it was used: shown as newer_mod (not backup)
  st->mod_r = 6;
  wr(sdir(kU1) + L"\\store.json", "broken");
  wr(sdir(kU1) + L"\\store.json.bak", stamped(9, "{\"a\":1}"));
  store_on_title();
  load_and_deliver();
  CHECK(st->status == SS_BACKUP && st->newer_mod && store_status_of(t->mod) == SS_NEWER_MOD, "guard: the .bak's stamp 9 > 6");
  // a store from before the stamp (mod_version 0) or without the key: 0, never newer
  wr(sdir(kU1) + L"\\store.json", stamped(0, "{\"a\":1}"));
  store_on_title();
  load_and_deliver();
  CHECK(st->status == SS_OK && st->stamp == 0 && !st->newer_mod, "guard: stamp 0 (before the guard): writable");
  // a bad stamp is a bad header
  StoreMap x = {};
  char why[200];
  std::string bad = stamped(1, "{}");
  bad.replace(bad.find("\"mod_version\":1"), 15, "\"mod_version\":\"1\"");
  CHECK(store_decode((const uint8_t*)bad.data(), bad.size(), x, why, sizeof why) == SD_BAD && strstr(why, "mod_version"),
        "guard: a mod_version that is not an integer: a bad header");
  bad = stamped(1, "{}");
  bad.replace(bad.find("\"mod_version\":1"), 15, "\"mod_version\":1000001");
  CHECK(store_decode((const uint8_t*)bad.data(), bad.size(), x, why, sizeof why) == SD_BAD, "guard: above 1,000,000: bad");
  bad = stamped(1, "{}");
  bad.replace(bad.find("\"mod_version\":1"), 15, "\"mod_version\":null");
  CHECK(store_decode((const uint8_t*)bad.data(), bad.size(), x, why, sizeof why) == SD_BAD, "guard: null: bad");
  bad = stamped(1, "{}");
  bad.replace(bad.find("\"mod_version\":1,"), 16, "");
  int32_t sm = -1;
  CHECK(store_decode((const uint8_t*)bad.data(), bad.size(), x, why, sizeof why, &sm) == SD_OK && sm == 0,
        "guard: no mod_version key: 0");
  smap_free(x);
  // store_from: the source's stamp is never compared
  DeleteFileW((sdir(kU1) + L"\\store.json.bak").c_str());
  wr(sdir(kU1) + L"\\store.json", stamped(9, "{\"a\":1}"));
  T* t2 = mk(kU2, kGuardLua, {kU1});
  t2->mod.store->mod_r = 1;
  use({t2});
  store_on_title();
  load_and_deliver();
  CHECK(t2->mod.store->status == SS_OK && !t2->mod.store->newer_mod && store_writable(t2->mod),
        "guard: a store_from source's stamp (9) is not compared");
  // the debug store: its own stamp, the same rule, status debug
  T* t3 = mk(kU1, kGuardLua, {}, true);
  t3->mod.store->mod_r = 2;
  place(kU1, stamped(4, "{\"a\":1}"), L"store.json", true);
  use({t3});
  store_on_title();
  load_and_deliver();
  CHECK(t3->mod.store->newer_mod && store_status_of(t3->mod) == SS_DEBUG && !store_writable(t3->mod),
        "guard: the debug store's stamp 4 > 2: read-only, status debug");
  // a new game save: a new store, writable
  store_on_written(true, true);
  CHECK(!t3->mod.store->newer_mod && t3->mod.store->stamp == 0, "guard: a new save starts a writable store");
  // WebAssembly: store_writable and the refusals
  if (!g_wasm.empty()) {
    fresh_root();
    WT* w = new WT();
    mod_init(w->mod, "wmod", 0, sink);
    w->mod.store = store_new(kU2, nullptr, 0, false, 2);
    w->wm = wm_load(&w->mod, g_wasm.data(), (uint32_t)g_wasm.size(), api_link_wasm, nullptr);
    place(kU2, stamped(3, "{\"w\":1}"));
    g_store_nmods = 1;
    g_store_mods[0] = &w->mod;
    load_and_deliver();
    CHECK(wi(w, "writable") == 0 && wi(w, "status") == 8 && wi(w, "set", {0}) == 0 && wi(w, "clear") == 0 &&
              wi(w, "setver", {4}) == 0 && wi(w, "get", {1024}) == 1,
          "guard (WASM): store_writable 0, status 8, writes 0, reads stay");
    CHECK(w->mod.store->mod_r == 2, "store_new keeps R");
    wm_close(w->wm);
    store_free(w->mod.store);
    delete w;
  }
  rm(t3);
  rm(t2);
  rm(t);
}

// --- MOD_SAVE_DATA_DESIGN §8b.9's owed game checks, the parts the hooks' entry points decide (C-api-mod-save-data) ----
// Check 3 (a new save): the title, a load that finds no save (op 3 -> 0x12: no store_on_loaded), the game's create
// write (op 2 with +0xE8 == 0). Check 5 (the window closed during a commit): a store.json.tmp left by a killed write.
// Check 6 (hodmods in the content root): the profile search skips it. The game's side of each stays a game check
// (work/hodsense_1206/kits/mod_save_data.json).
static void test_owed_8b9() {
  fresh_root();
  const char* src =
      "function bump() local n = (hod.store.get('count') or 0) + 1; r_set = tostring(hod.store.set('count', n)) end\n"
      "function look() r_ready = tostring(hod.store.ready()); r_status = hod.store.status(); "
      "r_count = tostring(hod.store.get('count')) end";
  T* t = mk(kU1, src);
  use({t});
  // check 6: a hodmods folder (lock files, -SAVES, a junk folder) beside the profile is never taken for a profile
  wr(std::wstring(g_root) + L"\\hodmods\\store.lock", "");
  CreateDirectoryW((std::wstring(g_root) + L"\\0000000000000000").c_str(), nullptr);   // (the DLC folder: no save)
  g_log.clear();
  load_and_deliver();
  CHECK(g_store.resolved && !g_store.late_off && !wcscmp(g_store.xuid, L"B13EBABEBABEBABE") &&
            logged("store: profile B13EBABEBABEBABE"),
        "8b.9-6: hodmods and the DLC folder in the content root: the SDK profile is still the one");
  call(t, "bump");
  store_on_request();
  store_on_written(true, false);
  std::string first = rd(sdir(kU1) + L"\\store.json");
  CHECK(first.find("\"count\":1") != std::string::npos, "8b.9: the first commit writes count 1");
  // check 5: a commit killed after its tmp was made (the game closed mid-write): store.json stays the last whole one
  wr(sdir(kU1) + L"\\store.json.tmp", "{\"format\":1,\"half");
  store_on_title();
  load_and_deliver();
  call(t, "look");
  CHECK(t->mod.store->status == SS_OK && gstr(t, "r_count") == "1", "8b.9-5: a leftover store.json.tmp is ignored at load");
  call(t, "bump");
  store_on_request();
  store_on_written(true, false);
  CHECK(rd(sdir(kU1) + L"\\store.json").find("\"count\":2") != std::string::npos &&
            !store_exists((sdir(kU1) + L"\\store.json.tmp").c_str()) && rd(sdir(kU1) + L"\\store.json.bak") == first,
        "8b.9-5: the next commit replaces it (tmp gone, the old store its .bak)");
  // check 3: the next start finds no save (dchd_savedata renamed away); the title, op 3 -> 0x12 (no load hook)
  std::wstring save = std::wstring(g_root) + L"\\B13EBABEBABEBABE\\58410A7A\\00000001\\dchd_savedata";
  std::wstring aside = std::wstring(g_root) + L"\\msd_aside_dchd_savedata";
  CHECK(MoveFileExW(save.c_str(), aside.c_str(), 0), "8b.9-3: the save moved aside");
  g_store.resolved = false;   // (a new start)
  g_store.late_off = false;
  store_on_title();
  call(t, "look");
  call(t, "bump");
  CHECK(gstr(t, "r_ready") == "false" && gstr(t, "r_set") == "false" && gstr(t, "r_count") == "nil",
        "8b.9-3: no save loaded: not ready, set refused, nothing to read");
  store_on_request();   // (the create answer asks for op 2; nothing ready, so no snapshot)
  CHECK(!t->mod.store->snap, "8b.9-3: no snapshot without a load");
  store_on_written(false, true);   // (a create that failed: nothing set aside, still not ready)
  CHECK(count_prefix(std::wstring(g_root) + L"\\hodmods\\" + W(kU1) + L"-SAVES", L"B13EBABEBABEBABE.old-") == 0 &&
            store_exists((sdir(kU1) + L"\\store.json").c_str()) && !t->mod.store->ready,
        "8b.9-3: a failed create write: the old store stays, nothing set aside");
  // the game's create write made the new save, then the hook's return
  std::wstring p = std::wstring(g_root) + L"\\B13EBABEBABEBABE\\58410A7A\\00000001\\dchd_savedata";
  CreateDirectoryW(p.c_str(), nullptr);
  wr(p + L"\\savedata.dat", std::string(15104, 'N'));
  g_log.clear();
  store_on_written(true, true);
  CHECK(logged("store: profile B13EBABEBABEBABE") && logged("a new game save: the old store set aside (B13EBABEBABEBABE.old-"),
        "8b.9-3: create write ok with +0xE8 0: the profile found, the old store set aside (logged)");
  CHECK(count_prefix(std::wstring(g_root) + L"\\hodmods\\" + W(kU1) + L"-SAVES", L"B13EBABEBABEBABE.old-") == 1 &&
            !store_exists(sdir(kU1).c_str()) && t->mod.store->status == SS_NEW && g_store.pending,
        "8b.9-3: ...the live folder gone, the store new, the store event pending");
  bool which[64];
  store_take_pending(which, 64);
  call(t, "look");
  CHECK(gstr(t, "r_ready") == "true" && gstr(t, "r_status") == "new" && gstr(t, "r_count") == "nil",
        "8b.9-3: delivered: ready, status new, empty");
  call(t, "bump");
  store_on_request();
  store_on_written(true, false);   // (the next commit: +0xE8 is set now)
  std::string fresh = rd(sdir(kU1) + L"\\store.json");
  CHECK(fresh.find("\"count\":1") != std::string::npos && !store_exists((sdir(kU1) + L"\\store.json.bak").c_str()),
        "8b.9-3: the next commit starts the new store at count 1 (no .bak)");
  rm(t);
}

// A host's answers (OpenHoD's bh_host.cpp): its runtime's save root instead of the command line, and a run whose
// game save writes are skipped (a refused save) makes no store commit
static bool g_host_skipped = false;
static void test_host_hooks() {
  fresh_root();
  T* t = mk(kU1, "function setz() hod.store.set('z', 'x') end");
  use({t});
  wchar_t other[MAX_PATH];
  GetFullPathNameW(L"out\\store_tmp", MAX_PATH, other, nullptr);
  g_store.test_save_root = nullptr;
  g_store.host_save_root = other;
  load_and_deliver();
  CHECK(g_store.late_off && store_status_of(t->mod) == SS_OFF, "host root: another root than stores.txt's: off");
  fresh_root();
  g_store.test_save_root = nullptr;
  g_store.host_save_root = L"";
  g_store.resolved = false;
  CHECK(!store_resolve() && g_store.late_off, "host root: empty: the save folder unknown, off");
  fresh_root();
  g_store.test_save_root = nullptr;
  g_store.host_save_root = g_root;   // (Documents\harmonyrecomp, the proxy's fallback, is not this folder)
  g_store.resolved = false;
  load_and_deliver();
  CHECK(!g_store.late_off && !wcscmp(g_store.xuid, L"B13EBABEBABEBABE") && t->mod.store->ready,
        "host root: stores.txt's root: on, the profile found, ready");
  g_store.host_save_skipped = [] { return g_host_skipped; };
  g_host_skipped = true;
  call(t, "setz");
  store_on_request();
  g_log.clear();
  store_on_written(true, false);
  CHECK(!store_exists((sdir(kU1) + L"\\store.json").c_str()) && !t->mod.store->snap && logged("save write was skipped"),
        "host skipped the game's write: no store commit, the snapshot dropped (logged)");
  CHECK(t->mod.store->gen != t->mod.store->disk_gen, "...the change stays pending");
  g_host_skipped = false;
  store_on_request();
  store_on_written(true, false);
  CHECK(rd(sdir(kU1) + L"\\store.json").find("\"z\":\"x\"") != std::string::npos &&
            t->mod.store->gen == t->mod.store->disk_gen,
        "a written game save again: the commit is made");
  g_store.host_save_root = nullptr;
  g_store.host_save_skipped = nullptr;
  rm(t);
}

// A replay plays (OpenHoD): the scripts run and write, nothing of it is kept or reaches the disk
static void test_replay_hold() {
  fresh_root();
  T* t = mk(kU1,
            "function win() hod.store.set('wins', (hod.store.get('wins') or 0) + 1) end\n"
            "function wipe() hod.store.clear() end\n"
            "function rd() R = tostring(hod.store.get('wins')) end\n");
  use({t});
  load_and_deliver();
  const std::wstring file = sdir(kU1) + L"\\store.json";
  auto save = [] {
    store_on_request();
    store_on_written(true, false);
  };
  auto wins = [&] {
    call(t, "rd");
    return gstr(t, "R");
  };
  CHECK(call(t, "win"), "hold: win runs");
  save();
  const std::string one = rd(file);
  CHECK(one.find("\"wins\":1") != std::string::npos, "hold: one win on the disk");
  CHECK(call(t, "win") && wins() == "2", "hold: a second win, not saved yet");
  store_hold();
  CHECK(call(t, "win") && call(t, "win") && wins() == "4", "hold: the replay's scripts read what they wrote");
  save();
  store_flush(t->mod);
  CHECK(rd(file) == one, "hold: a save and a flush in the replay write nothing of it");
  store_hold();
  CHECK(call(t, "wipe"), "hold: the replay clears the store");
  bool which[64];
  store_take_pending(which, 64);
  store_release();
  CHECK(wins() == "2", "hold: the player's own state is back");
  CHECK(store_take_pending(which, 64) == 1, "hold: the mod is told that its store was loaded again");
  save();
  CHECK(rd(file).find("\"wins\":2") != std::string::npos, "hold: the change that waited is written by the next save");
  store_release();
  CHECK(wins() == "2" && call(t, "win") && wins() == "3", "hold: a release without a hold does nothing");
  // another save is loaded while it is held: that one's state counts
  save();
  store_hold();
  call(t, "win");
  load_and_deliver();
  CHECK(wins() == "3", "hold: a load reads the disk");
  store_release();
  CHECK(wins() == "3", "hold: and a release after it brings nothing back");
  store_hold();
  store_release();
  CHECK(store_take_pending(which, 64) == 1 && wins() == "3",
        "hold: a mod that stored nothing in the replay is told too (it may have counted in memory)");
  // a new player's store: "new" is said again only while nothing was stored since
  fresh_root();
  load_and_deliver();
  CHECK(store_status_of(t->mod) == SS_NEW, "hold: a new store");
  store_hold();
  store_release();
  CHECK(store_status_of(t->mod) == SS_NEW, "hold: still new after a replay, nothing was stored");
  CHECK(call(t, "win"), "hold: the first win");
  store_hold();
  call(t, "wipe");
  store_release();
  CHECK(store_status_of(t->mod) == SS_OK && wins() == "1", "hold: not new any more after a replay: no first-run values over it");
  rm(t);
}

// A value ends where its length says: what follows in memory is not part of the number
static void test_number_end() {
  fresh_root();
  T* t = mk(kU1, "x = 1\n");
  use({t});
  lua_State* L = t->lm->L;
  const auto num = [&](const char* s, size_t n) {
    sl_push(L, s, s + n, nullptr);
    const lua_Integer v = lua_tointeger(L, -1);
    lua_pop(L, 1);
    return v;
  };
  CHECK(num("46340", 1) == 4 && num("22", 1) == 2 && num("-17", 2) == -1, "number: digits behind the value are not read");
  CHECK(num("9223372036854775807", 19) == INT64_MAX && num("-9223372036854775808", 20) == INT64_MIN && num("0", 1) == 0,
        "number: the largest and smallest whole numbers");
  rm(t);
}

// A level script is off (asleep) in the menu, where the save is loaded
static void test_asleep() {
  fresh_root();
  T* t = mk(kU1,
            "function win() hod.store.set('wins', (hod.store.get('wins') or 0) + 1) end\n"
            "function rd() R = tostring(hod.store.get('wins')) end\n");
  use({t});
  const auto sleep = [&](bool on) { t->mod.asleep.store(on), t->mod.off.store(on); };
  sleep(true);
  load_and_deliver();
  sleep(false);
  CHECK(call(t, "win"), "asleep: the woken level's script stores a value");
  sleep(true);
  store_on_request();   // (the save after the stage: it sleeps again)
  store_on_written(true, false);
  CHECK(rd(sdir(kU1) + L"\\store.json").find("\"wins\":1") != std::string::npos, "asleep: written with the save after the stage");
  load_and_deliver();
  sleep(false);
  CHECK(call(t, "rd") && gstr(t, "R") == "1", "asleep: read again by the next load");
  // a mod that failed stays out
  t->mod.off.store(true);
  t->mod.store->loaded = false;
  load_and_deliver();
  CHECK(!t->mod.store->loaded, "asleep: a mod that is off for good is not loaded");
  t->mod.off.store(false);
  rm(t);
}

int main() {
  setvbuf(stdout, nullptr, _IONBF, 0);
  thread_init();
  clock_calibrate();
  handles_init(g_handles, 1u << 16);
  CreateDirectoryW(L"out\\store_tmp", nullptr);
  test_format();
  test_lua_and_transactions();
  test_load_states();
  test_root_and_txt();
  test_manifest();
  test_wasm();
  test_version_guard();
  test_event();
  test_owed_8b9();
  test_host_hooks();
  test_replay_hold();
  test_asleep();
  test_number_end();
  test_boot_and_lock();
  printf("store tests: %d passed, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
