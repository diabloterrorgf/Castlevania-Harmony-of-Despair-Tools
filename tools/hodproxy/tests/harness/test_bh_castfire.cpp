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

// The worked example as an api 1 script (fixtures/thrown_subweapon_api1.lua; examples/lua/thrown_subweapon is its format 2
// form, with its own offline test) loads and runs offline: its claim answers the row, a
// cast_fire makes a blade and its after_update runs for 70 frames (no game here: no terrain, no hits) without an error
static void test_example() {
  FILE* f = fopen("fixtures\\thrown_subweapon_api1.lua", "rb");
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

// --- v0.73 hod.strike's status_seconds and v0.72 hod.enemy_fill (bh_strike.h, bh_fill.h): the engine side. The game
// side (the take in 82246DF0, the end, the record, the draw swap) is features.h's; enemystone.h's table and record are
// test_enemysync's. The mock game of test_strike_touched; enemy E a K_ENEMY handle of guest 0x7000.
static const char kFillLua[] = R"(
  step = 0
  hod.on('after_update', function(p)
    if not E then return end
    step = step + 1
    local base = {owner = p, x = 100, y = 200, hw = 8, hh = 8, power = 5, life = .1}
    local function with(t) local s = {} for k, v in pairs(base) do s[k] = v end for k, v in pairs(t) do s[k] = v end return s end
    if step == 1 then
      r_set = hod.enemy_fill(E, 0xFF2010, 2)
      r_again = hod.enemy_fill(E, 0x00FF00, 1.5)
      e_colour = pcall(hod.enemy_fill, E, 0x1000000, 1)
      e_neg = pcall(hod.enemy_fill, E, -1, 1)
      e_frac = pcall(hod.enemy_fill, E, 1.5, 1)
      e_secs = pcall(hod.enemy_fill, E, 0xFF, 3601)
      e_nosecs = pcall(hod.enemy_fill, E, 0xFF)
      e_player = pcall(hod.enemy_fill, p, 0xFF, 1)
      s_nostone = pcall(hod.strike, with{status_seconds = 2})
      s_fire = pcall(hod.strike, with{elements = hod.elements.fire, status_seconds = 2})
      s_small = pcall(hod.strike, with{elements = hod.elements.stone, status_seconds = 0.05})
      s_big = pcall(hod.strike, with{elements = hod.elements.stone, status_seconds = 3601})
      s_ally = pcall(hod.strike, with{power = -5, team = 'ally', status_seconds = 2})
      s_str = pcall(hod.strike, with{elements = hod.elements.stone, status_seconds = 'x'})
      s_ok = hod.strike(with{elements = hod.elements.stone | hod.elements.slash, status_seconds = 2.5}) ~= nil
    elseif step == 2 then
      s_plain = hod.strike(with{elements = hod.elements.stone}) ~= nil
    elseif step == 3 then
      r_off = hod.enemy_fill(E, nil)
      r_zero = hod.enemy_fill(E, 0xFF, 0)
    elseif step == 4 then
      r_stale = hod.enemy_fill(E, 0xFF, 1)
    end
  end)
)";
static void lua_set_enemy(LoadedMod* m, uint64_t h) {
  if (h) lm_push_handle(m->lua->L, h);
  else lua_pushnil(m->lua->L);
  lua_setglobal(m->lua->L, "E");
}
static void test_fill_stone() {
  g_game = {};
  g_game.field = &st_field;
  g_game.players = &st_players;
  g_game.strike = &st_strike;
  g_wants_fill.store(false);
  std::string d = mod_dir("fs");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", kFillLua);
  CHECK(run("fs") == 1, "fill/stone: loads");
  LoadedMod* m = find("fs");
  if (!m || !m->lua) return;
  CHECK(g_wants_fill.load() && g_wants_strikes.load(), "fill/stone: the source naming enemy_fill / strike sets the boot flags");
  ev_stage_start();
  uint64_t eh = obj_get(0x7000, K_ENEMY);
  CHECK(eh != 0 && enemy_guest(eh) == 0x7000, "fill/stone: an enemy handle");
  lua_set_enemy(m, eh);
  g_nstrikes = 0, g_last_tag = 0;
  st_update();   // (step 1)
  CHECK(gint(m, "step") == 1 && lua_getglobal(m->lua->L, "r_set") == LUA_TBOOLEAN && lua_toboolean(m->lua->L, -1),
        "enemy_fill: true for a live enemy");
  lua_pop(m->lua->L, 1);
  Grow<FillLive, kMaxFills> live = {};
  uint64_t now = now_ms();
  int n = fill_live(live, now);
  CHECK(n == 1 && live[0].guest == 0x7000 && live[0].rgb == 0x00FF00, "enemy_fill: one fill, the latest call's colour");
  if (n != 1 || live[0].rgb != 0x00FF00) printf("--- log (n=%d)\n%s---\n", n, g_log.c_str());
  CHECK(fill_live(live, now + 1499) == 1 && fill_live(live, now + 1600) == 0, "enemy_fill: the latest call's time");
  CHECK(gint(m, "e_colour") == 0 && gint(m, "e_neg") == 0 && gint(m, "e_frac") == 0 && gint(m, "e_secs") == 0 &&
            gint(m, "e_nosecs") == 0 && gint(m, "e_player") == 0,
        "enemy_fill: colour past 0xFFFFFF / negative / not an integer, seconds past 3600 / missing, a player: errors");
  CHECK(gint(m, "s_nostone") == 0 && gint(m, "s_fire") == 0 && gint(m, "s_small") == 0 && gint(m, "s_big") == 0 &&
            gint(m, "s_ally") == 0 && gint(m, "s_str") == 0,
        "status_seconds: without stone, below 0.1, above 3600, on an ally strike, not a number: errors");
  lua_getglobal(m->lua->L, "s_ok");
  CHECK(lua_toboolean(m->lua->L, -1) && g_nstrikes == 1 && g_last_tag, "status_seconds: a stone strike with it is made");
  lua_pop(m->lua->L, 1);
  float s = 0;
  const Mod* sm = nullptr;
  CHECK(strike_status_of(g_last_tag, &s, &sm) && s == 2.5f && sm == &m->mod, "status_seconds: the strike's tag gives 2.5 s and its mod");
  CHECK(!strike_status_of(g_last_tag ^ 1, &s, &sm), "status_seconds: a stale tag gives none");
  m->mod.off.store(true);
  CHECK(!strike_status_of(g_last_tag, &s, &sm), "status_seconds: none while its mod is off");
  m->mod.off.store(false);
  uint32_t timed = g_last_tag;
  st_update();   // (step 2: a plain stone strike)
  CHECK(g_nstrikes == 2 && g_last_tag != timed && !strike_status_of(g_last_tag, &s, &sm),
        "status_seconds: a stone strike without it has none (the game's stone)");
  // the 64-per-mod limit (direct calls: the mock has no enemies to name), logged once
  fill_clear();
  int made = 0;
  for (int i = 0; i < 70; i++) made += fill_set(m->mod, obj_get(0x8000 + 16 * i, K_ENEMY), 0x123456, 10, now_ms());
  CHECK(made == kFillsPerMod && logged("limit: enemy_fill"), "enemy_fill: 64 per mod, the limit logged");
  CHECK(fill_set(m->mod, obj_get(0x8000, K_ENEMY), 0xABCDEF, 10, now_ms()), "enemy_fill: a filled enemy's colour still changes at the limit");
  m->mod.off.store(true);
  CHECK(fill_live(live, now_ms()) == 0 && g_fill_n.load() == 0, "enemy_fill: a mod that is off loses its fills");
  m->mod.off.store(false);
  fill_set(m->mod, eh, 0x112233, 10, now_ms());
  st_update();   // (step 3: removed with nil, and with 0 seconds)
  CHECK(fill_live(live, now_ms()) == 0, "enemy_fill: colour nil removes it");
  lua_getglobal(m->lua->L, "r_off");
  lua_getglobal(m->lua->L, "r_zero");
  CHECK(lua_toboolean(m->lua->L, -2) && lua_toboolean(m->lua->L, -1), "enemy_fill: removal answers true");
  lua_pop(m->lua->L, 2);
  fill_set(m->mod, eh, 0x112233, 10, now_ms());
  ev_stage_end();
  CHECK(g_fill_n.load() == 0, "enemy_fill: the stage's end clears the fills");
  ev_stage_start();
  handle_release(g_handles, obj_forget(0x7000), now_ms());   // (the enemy is gone: its handle stale)
  st_update();   // (step 4)
  lua_getglobal(m->lua->L, "r_stale");
  CHECK(lua_type(m->lua->L, -1) == LUA_TBOOLEAN && !lua_toboolean(m->lua->L, -1), "enemy_fill: false for a stale enemy");
  lua_pop(m->lua->L, 1);
  eh = obj_get(0x7000, K_ENEMY);
  CHECK(fill_set(m->mod, eh, 0x445566, 10, now_ms()) && fill_live(live, now_ms()) == 1, "enemy_fill: set again");
  handle_release(g_handles, obj_forget(0x7000), now_ms());
  CHECK(fill_live(live, now_ms()) == 0 && g_fill_n.load() == 0, "enemy_fill: a gone enemy's fill goes at the gather");
  fill_set(m->mod, obj_get(0x7000, K_ENEMY), 0x445566, 10, now_ms());
  reset();   // (the mod record goes for good: its fills too)
  CHECK(g_fill_n.load() == 0, "enemy_fill: a mod freed loses its fills");

  // WASM: enemy_fill and strike_ex
  std::string w = mod_dir("fw");
  FILE* f = fopen("out\\fillstone.wasm", "rb");
  std::vector<uint8_t> buf(65536);
  size_t nb = f ? fread(buf.data(), 1, buf.size(), f) : 0;
  if (f) fclose(f);
  CHECK(nb > 0, "wasm: out\\fillstone.wasm");
  write_file(w + "\\fs.wasm", buf.data(), nb);
  write_text(w + "\\behaviour.txt", "api 1\nwasm fs\n");
  g_wants_fill.store(false);
  CHECK(run("fw") == 1, "wasm fill/stone: loads");
  LoadedMod* wm = find("fw");
  if (!wm || !wm->nwasm) return;
  CHECK(g_wants_fill.load(), "wasm fill/stone: importing enemy_fill sets the boot flag");
  ev_stage_start();
  st_update();   // (the player's handle)
  uint64_t ph = obj_find(0x1000), e2 = obj_get(0x7100, K_ENEMY);
  auto call3 = [&](const char* fn, int32_t a, int32_t b2, int32_t c3) {
    const void* argv[3] = {&a, &b2, &c3};
    IM3Function fnp = nullptr;
    GameScope gs(&g_ctx_tag, g_fake_base);
    if (wm_call(wm->wasm[0], fn, 3, argv, kWasmHandlerUnits, 200, &fnp) != WCALL_OK) return INT32_MIN;
    int32_t r = 0;
    const void* rv[1] = {&r};
    wm_get_results(wm->wasm[0], fnp, 1, rv);
    return r;
  };
  int32_t we = wasm_handle(e2), wp = wasm_handle(ph);
  CHECK(call3("fill", we, 0x0000FF, 20) == 1 && fill_live(live, now_ms()) == 1 && live[0].rgb == 0xFF,
        "wasm enemy_fill: set");
  CHECK(call3("fill", we, -1, 20) == 1 && fill_live(live, now_ms()) == 0, "wasm enemy_fill: colour < 0 removes it");
  CHECK(call3("fill", we, 0x1000000, 20) == INT32_MIN && wm->mod.off.load(), "wasm enemy_fill: colour past 0xFFFFFF traps");
  wm->mod.off.store(false);
  CHECK(call3("fill", wp, 0xFF, 20) == INT32_MIN, "wasm enemy_fill: a player traps");
  wm->mod.off.store(false);
  g_nstrikes = 0;
  CHECK(call3("strike_st", wp, 0x8000, 25) != 0 && g_nstrikes == 1 && strike_status_of(g_last_tag, &s, &sm) && s == 2.5f,
        "wasm strike_ex: a stone strike with 2.5 s");
  CHECK(call3("strike_st", wp, 0x8000, 0) != 0 && g_nstrikes == 2 && !strike_status_of(g_last_tag, &s, &sm),
        "wasm strike_ex: 0 is none");
  CHECK(call3("strike_st", wp, 0x100, 25) == INT32_MIN && logged("status_seconds is 0 or 0.1-3600 with the stone element"),
        "wasm strike_ex: status without stone traps");
  wm->mod.off.store(false);
  ev_stage_end();
  reset();
  g_game = {};
}

// --- v0.74 hod.owns (bh_net.h, T-api-owner-not-host): the engine side; who owns is features.h's (esync::owns, tested
// by test_enemysync). The mock answers per guest: 0x7100 this machine, 0x7200 another, anything else gone.
static int own_mock(uint8_t*, uint32_t g) { return g == 0x7100 ? 1 : g == 0x7200 ? 0 : -1; }
static const char kOwnsLua[] = R"(
  hod.on('after_update', function(p)
    if not E1 then return end
    o_mine, o_theirs, o_gone = hod.owns(E1), hod.owns(E2), hod.owns(E3)
    e_player = pcall(hod.owns, p) and 1 or 0
    e_nil = pcall(hod.owns, nil) and 1 or 0
    E1 = nil
  end)
)";
static void test_owns() {
  g_game = {};
  g_game.field = &st_field;
  g_game.players = &st_players;
  std::string d = mod_dir("ow");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", kOwnsLua);
  CHECK(run("ow") == 1, "owns: loads");
  LoadedMod* m = find("ow");
  if (!m || !m->lua) return;
  ev_stage_start();
  lua_State* L = m->lua->L;
  const char* names[] = {"E1", "E2", "E3"};
  const uint32_t guests[] = {0x7100, 0x7200, 0x7300};
  for (int i = 0; i < 3; i++) lm_push_handle(L, obj_get(guests[i], K_ENEMY)), lua_setglobal(L, names[i]);
  st_update();   // (no enemy_owned in the bridge: every answer nil)
  lua_getglobal(L, "o_mine");
  CHECK(lua_isnil(L, -1), "owns: nil without the game's answer");
  lua_pop(L, 1);
  g_game.enemy_owned = &own_mock;
  for (int i = 0; i < 3; i++) lm_push_handle(L, obj_get(guests[i], K_ENEMY)), lua_setglobal(L, names[i]);
  st_update();
  lua_getglobal(L, "o_mine");
  lua_getglobal(L, "o_theirs");
  lua_getglobal(L, "o_gone");
  CHECK(lua_type(L, -3) == LUA_TBOOLEAN && lua_toboolean(L, -3) && lua_type(L, -2) == LUA_TBOOLEAN && !lua_toboolean(L, -2) &&
            lua_isnil(L, -1),
        "owns: true for this machine's enemy, false for another's, nil when gone");
  lua_pop(L, 3);
  CHECK(gint(m, "e_player") == 0 && gint(m, "e_nil") == 0, "owns: a player or nil: errors");
  ev_stage_end();
  reset();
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
  test_fill_stone();
  test_owns();
  printf("%d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
