// Tests of the cast_fire event (bh_events.h ev_cast_fire; Dana's request 9, Lua sub-weapons): a notification queued
// from the skill-factory hook's skip of a "handled" cast, delivered at the player's drain with (player, kind, index,
// level, x, y, dir); its kind / index filter; nothing for an unknown object or a point that isn't finite; WASM
// handlers with v(iiiiFFi). Run from tools\hodproxy\tests\harness (opens out\castfire.wasm, writes out\castfire_tmp).
#include <windows.h>
#include <cstdio>
#include <string>
#include <vector>
#include "../../../../tools/hodproxy/behaviour/bh_thread.h"
#include "../../../../tools/hodproxy/behaviour/bh_engine.h"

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
static SRWLOCK g_log_lk = SRWLOCK_INIT;
static void sink(const char* line) {
  AcquireSRWLockExclusive(&g_log_lk);
  g_log += line;
  g_log += "\n";
  ReleaseSRWLockExclusive(&g_log_lk);
}
static bool logged(const char* s) { return g_log.find(s) != std::string::npos; }

static std::string g_root;
static void write_file(const std::string& path, const void* d, size_t n) {
  FILE* f = fopen(path.c_str(), "wb");
  if (!f) {
    printf("cannot write %s\n", path.c_str());
    exit(2);
  }
  fwrite(d, 1, n, f);
  fclose(f);
}
static void write_text(const std::string& path, const std::string& s) { write_file(path, s.data(), s.size()); }
static std::string mod_dir(const char* id) {
  std::string d = g_root + "\\behaviour\\" + id;
  CreateDirectoryA((g_root + "\\behaviour").c_str(), nullptr);
  CreateDirectoryA(d.c_str(), nullptr);
  return d;
}
static void reset() {
  for (int i = 0; i < g_nmods; i++) loaded_free(g_mods[i]);
  g_nmods = 0;
  g_log.clear();
  g_frame_no = 0;
  g_frame_done = 0;
  g_tick_acc = 0;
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
static lua_Integer gint(LoadedMod* m, const char* name) {
  lua_getglobal(m->lua->L, name);
  lua_Integer v = lua_tointeger(m->lua->L, -1);
  lua_pop(m->lua->L, 1);
  return v;
}
static double gnum(LoadedMod* m, const char* name) {
  lua_getglobal(m->lua->L, name);
  double v = lua_tonumber(m->lua->L, -1);
  lua_pop(m->lua->L, 1);
  return v;
}
static int32_t wi(LoadedMod* m, const char* fn) {
  IM3Function f = nullptr;
  if (wm_call(m->wasm[0], fn, 0, nullptr, kWasmHandlerUnits, 200, &f) != WCALL_OK) return INT32_MIN;
  int32_t r = 0;
  const void* rv[1] = {&r};
  if (m3_GetRetCount(f) == 1) wm_get_results(m->wasm[0], f, 1, rv);
  return r;
}
// one frame with player 0 (guest 0x1000) updating: its drain delivers the queued notices
static void update_p0() {
  ev_frame_mark();
  ev_player_update(1.0 / 60, 0x1000, 0);
}

static const char kLua[] = R"(
  fires, subs, last = 0, 0, nil
  hod.on('cast', function(p, kind, index) if kind == 2 and index == 20 then return 'handled' end end)
  hod.on('cast_fire', function(p, kind, index, level, x, y, dir)
    fires = fires + 1
    f_kind, f_index, f_level, f_x, f_y, f_dir = kind, index, level, x, y, dir
    f_is_player = p ~= nil and 1 or 0
  end)
  hod.on('cast_fire', function() subs = subs + 1 end, {filter = {kind = 'subweapon', index = 20}})
  bad_key = pcall(hod.on, 'cast_fire', print, {filter = {player = true}})
  bad_kind = pcall(hod.on, 'cast_fire', print, {filter = {kind = 'sword'}})
  bad_miss = pcall(hod.on, 'cast_fire', print, {miss = 'handled'})
  bad_claim = pcall(hod.claim_skill, {kind = 'sword', index = 1})
  named_claim = hod.claim_skill{kind = 'glyph', index = 77} ~= nil and 1 or 0
)";

static void test_lua() {
  std::string a = mod_dir("cf");
  write_text(a + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(a + "\\main.lua", kLua);
  CHECK(run("cf") == 1, "lua: the mod loads");
  LoadedMod* m = find("cf");
  if (!m || !m->lua) return;
  CHECK(gint(m, "bad_key") == 0 && gint(m, "bad_kind") == 0 && gint(m, "bad_miss") == 0,
        "lua: player filter, an unknown kind and miss= are refused");
  CHECK(gint(m, "bad_claim") == 0 && gint(m, "named_claim") == 1, "claim_skill: a cast-kind name is taken, an unknown one refused");
  CHECK(ev_cast(0x1000, 0, 6, 77, 0) == CAST_HANDLED, "claim_skill: the named claim answers glyph 77");
  CHECK(ev_has(EV_CAST_FIRE), "lua: ev_has sees the handlers");
  ev_stage_start();
  CHECK(ev_cast(0x1000, 0, 2, 20, 3) == CAST_HANDLED, "lua: the cast is handled (the player gets a handle)");
  ev_cast_fire(0x1000, 0, 2, 20, 3, 120.5, 64.25, -1);
  CHECK(gint(m, "fires") == 0, "lua: queued, not run in the hook");
  update_p0();
  CHECK(gint(m, "fires") == 1 && gint(m, "subs") == 1, "lua: both handlers ran at the player's drain");
  CHECK(gint(m, "f_kind") == 2 && gint(m, "f_index") == 20 && gint(m, "f_level") == 3 && gnum(m, "f_x") == 120.5 &&
            gnum(m, "f_y") == 64.25 && gint(m, "f_dir") == -1 && gint(m, "f_is_player") == 1,
        "lua: the arguments (player, kind, index, level, x, y, dir)");
  ev_cast_fire(0x1000, 0, 6, 1, 0, 10, 20, 5);   // (another skill: the filtered handler is skipped; dir normalised)
  update_p0();
  CHECK(gint(m, "fires") == 2 && gint(m, "subs") == 1 && gint(m, "f_dir") == 1, "lua: the kind/index filter; dir 1");
  ev_cast_fire(0x1000, 0, 2, 20, 0, std::nan(""), 20, 1);
  ev_cast_fire(0x1000, 0, 2, 20, 0, 10, INFINITY, 1);
  ev_cast_fire(0x9000, 0, 2, 20, 0, 10, 20, 1);   // (an object the engine never saw)
  update_p0();
  CHECK(gint(m, "fires") == 2, "lua: nothing for a point that isn't finite or an unknown object");
  m->mod.off.store(true);
  ev_cast_fire(0x1000, 0, 2, 20, 0, 10, 20, 1);
  m->mod.off.store(false);
  update_p0();
  CHECK(gint(m, "fires") == 2, "lua: nothing queued for a mod that is off");
  ev_cast_fire(0x1000, 0, 2, 20, 0, 10, 20, 1);
  ev_stage_end();
  ev_stage_start();
  update_p0();
  CHECK(gint(m, "fires") == 2, "lua: a notice of the last stage is not delivered in the next");
}

static void test_wasm() {
  std::string b = mod_dir("cw");
  FILE* f = fopen("out\\castfire.wasm", "rb");
  std::vector<uint8_t> w(65536);
  size_t n = f ? fread(w.data(), 1, w.size(), f) : 0;
  if (f) fclose(f);
  CHECK(n > 0, "wasm: out\\castfire.wasm");
  write_file(b + "\\cf.wasm", w.data(), n);
  write_text(b + "\\behaviour.txt", "api 1\nwasm cf\n");
  CHECK(run("cw") == 1, "wasm: the mod loads");
  LoadedMod* m = find("cw");
  if (!m || !m->nwasm) return;
  CHECK(m->wasm[0]->nhandlers == 1 && ev_has(EV_CAST_FIRE), "wasm: one cast_fire handler at hod_init");
  m->mod.loading = true;
  CHECK(wi(m, "bad_on") == INT32_MIN && logged("a cast_fire handler must be v(iiiiFFi)"), "wasm: the signature is checked");
  reset();
  run("cw");
  m = find("cw");
  if (!m || !m->nwasm) return;
  ev_stage_start();
  update_p0();   // (the player's handle)
  ev_cast_fire(0x1000, 0, 2, 21, 4, -32.75, 300.5, -1);
  update_p0();
  uint64_t h = obj_find(0x1000);
  CHECK(wi(m, "fires") == 1 && wi(m, "fire_p") == wasm_handle(h) && wasm_handle(h) != 0, "wasm: ran once, the player");
  CHECK(wi(m, "fire_kind") == 2 && wi(m, "fire_index") == 21 && wi(m, "fire_level") == 4 && wi(m, "fire_x4") == -131 &&
            wi(m, "fire_y4") == 1202 && wi(m, "fire_dir") == -1,
        "wasm: kind, index, level, x, y (f64), dir");
}

// on_miss (Lua/WASM parity 2d, wasm_test/missmod.c): a WASM cast / item_use / pickup handler's declared answer for a
// moment it can't run, as Lua's miss=: a busy lock (lock-free, from the chain) and a trap; native declares nothing
static void test_wasm_miss() {
  std::string b = mod_dir("wm");
  FILE* f = fopen("out\\missmod.wasm", "rb");
  std::vector<uint8_t> w(65536);
  size_t n = f ? fread(w.data(), 1, w.size(), f) : 0;
  if (f) fclose(f);
  CHECK(n > 0, "on_miss: out\\missmod.wasm");
  write_file(b + "\\mm.wasm", w.data(), n);
  write_text(b + "\\behaviour.txt", "api 1\nwasm mm\n");
  CHECK(run("wm") == 1, "on_miss: the mod loads");
  LoadedMod* m = find("wm");
  if (!m || !m->nwasm) return;
  WasmMod* wm = m->wasm[0];
  CHECK(wm->nhandlers == 3 && wm->nmisses == 2 && wm->misses[0].event == EV_CAST && wm->misses[0].miss == CAST_REFUSE &&
            wm->misses[1].event == EV_ITEM_USE && wm->misses[1].miss == CAST_HANDLED,
        "on_miss: three handlers, two declared misses (native declares none)");
  CHECK(wi(m, "late") == INT32_MIN && logged("on_miss: only in hod_init"), "on_miss: only in hod_init (traps after)");
  m->mod.off.store(false);
  m->mod.loading = true;
  CHECK(wi(m, "bad_event") == INT32_MIN && logged("for cast, item_use and pickup only"), "on_miss: another event traps");
  m->mod.off.store(false);
  CHECK(wi(m, "bad_value") == INT32_MIN && logged("miss is 0 native, 1 handled or 2 refuse"), "on_miss: miss 3 traps");
  m->mod.off.store(false);
  CHECK(wi(m, "bad_sig") == INT32_MIN && logged("a cast handler must be i(iiii)"), "on_miss: the handler's signature is checked");
  reset();
  run("wm");
  m = find("wm");
  if (!m || !m->nwasm) return;
  wm = m->wasm[0];
  ev_stage_start();
  update_p0();
  // runs: each handler answers native
  CHECK(ev_cast(0x1000, 0, 6, 5, 1) == CAST_NATIVE && ev_item_use(0x1000, 0, 13, 9, true) == CAST_NATIVE &&
            ev_pickup(0x1000, 0, 13, 3, 1, 2, 0) == CAST_NATIVE && wi(m, "casts") == 1 && wi(m, "uses") == 1 &&
            wi(m, "picks") == 1,
        "on_miss: the handlers run and answer native");
  // a busy lock: the declared misses, lock-free
  m->mod.lock.owner.store(1);
  uint8_t c = ev_cast(0x1000, 0, 6, 5, 1), u = ev_item_use(0x1000, 0, 13, 9, true), p = ev_pickup(0x1000, 0, 13, 3, 1, 2, 0);
  m->mod.lock.owner.store(0);
  CHECK(c == CAST_REFUSE && u == CAST_HANDLED && p == CAST_NATIVE, "on_miss: a busy mod gives cast refuse, item_use handled, pickup native");
  CHECK(wi(m, "casts") == 1 && wi(m, "uses") == 1 && wi(m, "picks") == 1, "on_miss: ...and none of them ran");
  // a trap: the declared miss is the answer (the trap turns the mod off)
  wi(m, "set_trap");
  CHECK(ev_cast(0x1000, 0, 6, 5, 1) == CAST_REFUSE && wi(m, "casts") == INT32_MIN && m->mod.off.load(),
        "on_miss: a trapped cast handler gives its declared miss");
  // a module taken down (reload's wm_hollow): its declared misses go
  wm_hollow(wm);
  CHECK(wm->nmisses == 0, "on_miss: wm_hollow empties the table");
  ev_stage_end();
  reset();
}

// The worked example (examples/lua/thrown_subweapon/main.lua) loads and runs offline: its claim answers the row, a
// cast_fire makes a blade and its after_update runs for 70 frames (no game here: no terrain, no hits) without an error
static void test_example() {
  FILE* f = fopen("..\\..\\..\\..\\examples\\lua\\thrown_subweapon\\main.lua", "rb");
  std::string src;
  if (f) {
    char buf[4096];
    size_t n;
    while ((n = fread(buf, 1, sizeof buf, f)) > 0) src.append(buf, n);
    fclose(f);
  }
  CHECK(!src.empty(), "example: main.lua read");
  std::string d = mod_dir("ex");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata items\nrow 2 20\n");
  write_text(d + "\\main.lua", src);
  write_text(d + "\\items.json","{\"blade\": {\"id\": 1571}}");   // (0x623: sub-weapon index 20)
  CHECK(run("ex") == 1, "example: loads");
  LoadedMod* m = find("ex");
  if (!m || !m->lua) {
    printf("%s", g_log.c_str());
    return;
  }
  ev_stage_start();
  CHECK(ev_cast(0x1000, 0, 2, 20, 0) == CAST_HANDLED, "example: its claim answers the row handled");
  CHECK(ev_cast(0x1000, 0, 2, 21, 0) != CAST_HANDLED, "example: another row is not its");
  ev_cast_fire(0x1000, 0, 2, 20, 0, 100, 200, 1);
  for (int i = 0; i < 70; i++) update_p0();
  CHECK(!m->mod.off.load() && !logged("error") && !logged("[error]"), "example: 70 updates without an error");
  if (logged("error")) printf("%s", g_log.c_str());
}

// --- hod.strike_touched (2026-12-04; found in the cast_fire game tests): the proxy's enemy-HP hook (features.h
// behaviour_enemy_hp: an enemy's HP taken by a strike's collider) calls strike_touch(its tag); the script reads true
// from its next update while the strike's slot lives. A mock game: player 0x1000, this machine's, alive.
static uint8_t g_fake_base[16];
static int g_ctx_tag, g_nstrikes;
static uint32_t g_last_tag;
static bool st_field(uint8_t* base, uint32_t g, int f, double* out) {
  if (base != g_fake_base || g != 0x1000) return false;
  switch (f) {
    case PF_LOCAL: case PF_ALIVE: *out = 1; return true;
    case PF_NUMBER: *out = 0; return true;
    case PF_X: *out = 100; return true;
    case PF_Y: *out = 200; return true;
    default: return false;
  }
}
static int st_players(uint8_t* base, uint32_t* out, int max) {
  if (base != g_fake_base || max < 1) return 0;
  out[0] = 0x1000;
  return 1;
}
static int st_strike(void*, uint8_t* base, const StrikeReq& q) {
  if (base != g_fake_base) return 0;
  g_nstrikes++, g_last_tag = q.packed;
  return 1;
}
static void st_update() {
  ev_frame_mark();
  GameScope s(&g_ctx_tag, g_fake_base);
  ev_player_update(1.0 / 60, 0x1000, 0);
}
static void test_strike_touched() {
  g_game = {};
  g_game.field = &st_field;
  g_game.players = &st_players;
  g_game.strike = &st_strike;
  std::string d = mod_dir("st");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua",
             "local s, n = nil, 0\n"
             "hod.on('after_update', function(p, dt)\n"
             "  n = n + 1\n"
             "  if n == 1 then s = hod.strike{owner = p, x = 100, y = 200, hw = 8, hh = 8, power = 5, life = .1}\n"
             "    hod.log('info', 'ST made ' .. tostring(s ~= nil)) end\n"
             "  if s then hod.log('info', 'ST n=' .. n .. ' touched=' .. tostring(hod.strike_touched(s))) end\n"
             "end)\n");
  CHECK(run("st") == 1, "strike_touched: loads");
  g_nstrikes = 0, g_last_tag = 0;
  st_update();
  CHECK(logged("ST made true") && g_nstrikes == 1 && g_last_tag, "strike_touched: a strike made");
  CHECK(logged("ST n=1 touched=false"), "strike_touched: false when made");
  st_update();
  CHECK(logged("ST n=2 touched=false"), "strike_touched: false with no hit");
  strike_touch(g_last_tag ^ 1);   // (another generation: a stale collider's hit)
  st_update();
  CHECK(logged("ST n=3 touched=false"), "strike_touched: a stale tag's hit leaves it false");
  strike_touch(g_last_tag);   // (the enemy-HP hook, between two updates)
  st_update();
  CHECK(logged("ST n=4 touched=true"), "strike_touched: true on the update after its hit");
  st_update();
  CHECK(logged("ST n=5 touched=true"), "strike_touched: stays true");
  strikes_clear();   // (the stage ends)
  st_update();
  CHECK(logged("ST n=6 touched=false"), "strike_touched: false once the strike is gone");
  if (!logged("ST n=6 touched=false")) printf("--- log\n%s---\n", g_log.c_str());
  g_game = {};
}

int main() {
  setvbuf(stdout, nullptr, _IONBF, 0);
  thread_init();
  clock_calibrate();
  handles_init(g_handles, 1u << 16);
  char cwd[MAX_PATH];
  GetCurrentDirectoryA(MAX_PATH, cwd);
  g_root = std::string(cwd) + "\\out\\castfire_tmp";
  CreateDirectoryA(g_root.c_str(), nullptr);
  test_lua();
  test_wasm();
  test_wasm_miss();
  test_example();
  test_strike_touched();
  reset();
  printf("%d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
