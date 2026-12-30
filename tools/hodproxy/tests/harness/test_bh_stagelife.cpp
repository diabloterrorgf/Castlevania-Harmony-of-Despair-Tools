// Mods over many stages and in bad moments (bug hunt 2026-12-22): each case failed before its fix, KNOWN_BUGS names in
// the headings. The engine is the real one; the game is a mock. Run from any folder: files go under %TEMP%.
#include <windows.h>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <string>
#include "behaviour/bh_thread.h"
#include "behaviour/bh_engine.h"
#include "enemysync.h"
using namespace bh;

static int g_ok, g_bad;
#define CHECK(c, what) ((c) ? (void)g_ok++ : (void)(g_bad++, printf("FAIL %s (line %d)\n", what, __LINE__)))

static std::string g_root, g_log;
static void sink(const char* l) { g_log += l, g_log += '\n'; }
static bool logged(const char* t) { return g_log.find(t) != std::string::npos; }
static void logf(const char* f, ...) {
  char s[600];
  va_list a;
  va_start(a, f);
  vsnprintf(s, sizeof s, f, a);
  va_end(a);
  sink(s);
}

// ---- features.h's functions on a mock session --------------------------------------------------------------------------
static int g_session;   // the game's truth: 0 offline, 1 the host, 2 a guest
namespace gc {
enum class F { enemy_net_id };
static uint32_t kFnSpawnEvent = 0x8244CA98;
static bool local(uint8_t*, uint32_t) { return true; }
static bool is_enemy(uint8_t*, uint32_t) { return true; }
static uint32_t rd(uint8_t*, uint32_t) { return 0; }
static uint32_t get(uint8_t*, F, uint32_t) { return 7; }
}  // namespace gc
namespace hubcore {
static bool block_ok(uint8_t*, uint32_t, uint32_t) { return true; }
}
namespace hub {
static bool call(void*, uint8_t*, uint32_t fn, const uint64_t*, int, uint64_t* r, const double* = nullptr) {
  if (r) *r = fn == 0x8243F6D0 ? g_session != 0 : fn == 0x82441B00 ? 33 : fn == 0x82441F48 ? g_session == 1 : 0;
  return true;
}
}  // namespace hub
#include "out/stagelife_extract.inc"

// ---- mods and the game's mock ------------------------------------------------------------------------------------------
static void text(const std::string& p, const std::string& s) {
  if (FILE* f = fopen(p.c_str(), "wb")) fwrite(s.data(), 1, s.size(), f), fclose(f);
}
static bool load(const char* id, const char* lua) {
  for (int i = 0; i < g_nmods; i++) loaded_free(g_mods[i]);
  g_nmods = 0, g_frame_no = 0, g_frame_done = 0, g_tick_acc = 0;
  reload_reset();
  g_log.clear();
  std::string d = g_root + "\\behaviour\\" + id;
  CreateDirectoryA((g_root + "\\behaviour").c_str(), nullptr), CreateDirectoryA(d.c_str(), nullptr);
  text(d + "\\behaviour.txt", "api 1\nlua main\n"), text(d + "\\main.lua", lua);
  SetEnvironmentVariableA("HOD_BEHAVIOUR", id), SetEnvironmentVariableA("HOD_FEATURE_DATA", g_root.c_str());
  return load_mods(1, sink) == 1;
}
static lua_Integer gi(const char* n) {   // (a global number or boolean of the mod)
  lua_State* L = g_mods[0]->lua->L;
  lua_getglobal(L, n);
  lua_Integer v = lua_isboolean(L, -1) ? lua_toboolean(L, -1) : lua_isinteger(L, -1) ? lua_tointeger(L, -1) : -1;
  lua_pop(L, 1);
  return v;
}
static void set_true(const char* n) {
  lua_pushboolean(g_mods[0]->lua->L, 1);
  lua_setglobal(g_mods[0]->lua->L, n);
}
static bool off() { return g_mods[0]->mod.off.load(); }
static uint8_t g_mem[64];
static double g_ctx[64];
static bool m_field(uint8_t*, uint32_t p, int f, double* o) {
  if (p != 0x1000 && p != 0x2000) return false;
  switch (f) {
    case PF_LOCAL: case PF_ALIVE: case PF_FACING: *o = 1; return true;
    case PF_X: case PF_FEET_X: *o = 100; return true;
    case PF_Y: case PF_FEET_Y: *o = 200; return true;
    default: return false;
  }
}
static int m_strike(void*, uint8_t*, const StrikeReq&) { return 1; }
static int m_owned(uint8_t* b, uint32_t e) { return behaviour_game_enemy_owned(b, e); }
static void player_frame(bool second = false) {
  ev_frame_mark();
  GameScope s(g_ctx, g_mem);
  ev_player_update(1.0 / 60, 0x1000, 0, 100);
  if (second) ev_player_update(1.0 / 60, 0x2000, 1, 100);
}

// B-bh-role-stale-stage-start: is_host / owns in stage_start and in the spawns of a loading stage
static void role_stage(int session, bool host, const char* what) {
  g_session = session;
  ev_stage_enter();
  behaviour_role_ask(nullptr, g_mem, true);   // (the stage start's hook, before the event)
  ev_stage_start();
  obj_push(EV_SPAWN, 0x7100, K_ENEMY);
  ev_frame_mark();   // (loading: no player's update yet)
  CHECK(gi("start_host") == host, what);
  CHECK(gi("spawn_host") == host && gi("spawn_owns") == host, what);
  behaviour_enemy_sync_send(nullptr, g_mem, 0x100);
  ev_player_update(1.0 / 60);
  CHECK(gi("frame_host") == host, what);
  ev_stage_end();
}
static void test_role() {
  CHECK(load("role", "hod.on('stage_start', function() start_host = hod.is_host() end)\n"
                     "hod.on('spawn', function(e) spawn_host, spawn_owns = hod.is_host(), hod.owns(e) end)\n"
                     "hod.on('frame', function() frame_host = hod.is_host() end)\n"), "role: loaded");
  role_stage(2, false, "role: the first stage of a launch, as a guest");
  role_stage(0, true, "role: alone after having been a guest");
  role_stage(1, true, "role: the host");
  role_stage(2, false, "role: a guest again within half a second");
  g_session = 0, behaviour_role_ask(nullptr, g_mem, true);
}

// B-bh-event-burst-mod-off: a burst of events is spread over two frames before the mod's own budget is spent
static void test_burst() {
  for (int k : {2000, 5000}) {
    CHECK(load("burst", "n = 0\nhod.on('spawn', function(o) local v = hod.vars(o) v.hp = 100 for i = 1, 60 do v.hp = v.hp + i end "
                        "n = n + 1 end)\n"), "burst: loaded");
    ev_stage_enter(), ev_stage_start();
    for (int i = 0; i < k; i++) ev_obj_spawn(0x60000000 + i * 64, K_ENEMY);
    player_frame();
    CHECK(k > 2000 ? gi("n") > 1000 && gi("n") < k : gi("n") == k, "burst: the first frame's part");
    player_frame();
    CHECK(gi("n") == k && !off(), "burst: every event ran in two frames and the mod is on");
    ev_stage_end();
  }
}

// B-bh-vars-kept-over-stages: the objects still there at a stage's end leave nothing in hod.vars
static void test_vars() {
  CHECK(load("vars", "spawns = 0\nhod.on('spawn', function(h) local v = hod.vars(h) fresh = v.ai == nil v.ai = {state = 'idle', t = 0} "
                     "for k in pairs(v) do spawns = spawns + 1 end end)\n"
                     "hod.on('frame', function(p) if not p then return end local v = hod.vars(p) v.n = (v.n or 0) + 1 seen = v.n frames = (frames or 0) + 1 end,"
                     " {filter = {player = true}})\n"
                     "hod.on('stage_end', function() end_n = seen end)\n"), "vars: loaded");
  lua_State* L = g_mods[0]->lua->L;
  size_t heap = 0;
  for (int st = 1; st <= 40; st++) {
    ev_stage_enter(), ev_stage_start();
    for (int e = 0; e < 60; e++) ev_obj_spawn(0x10000 + e * 0x100, K_ENEMY);
    for (int f = 0; f < 5; f++) player_frame();
    CHECK(gi("seen") == 5, "vars: a new stage's player starts without the last one's vars, and keeps his own");
    CHECK(!off() && gi("spawns") == 60 * st && gi("frames") == 5 * st && gi("fresh") == 1, "vars: they work in every stage");
    ev_stage_end();
    if (off()) return (void)printf("%s\n", g_log.c_str());
    lua_gc(L, LUA_GCCOLLECT, 0);
    if (st == 3) heap = g_mods[0]->mod.mem.lua_heap;
  }
  lua_getfield(L, LUA_REGISTRYINDEX, "hod.vars");
  CHECK(lua_isnil(L, -1), "vars: no table of a gone stage's objects is kept");
  lua_pop(L, 1);
  CHECK(g_mods[0]->mod.mem.lua_heap <= heap + 4096, "vars: the heap stays the same over 40 stages");
}

// B-bh-touch-repeat-17: more sources than the box can remember are never reported twice within repeat
static void test_touch() {
  for (int ns : {16, 40, 90}) {
    CHECK(load("touch", "n = 0\nhod.on('frame', function(p) if p and not b then b = hod.hurtbox{owner = p, box = {-50, -50, 50, 50}, "
                        "mode = 'touch', team = 'player', ['repeat'] = 5} end end, {filter = {player = true}})\n"
                        "hod.on('hurtbox_touch', function() n = n + 1 end)\n"), "touch: loaded");
    bhcv::reset();
    ev_stage_enter(), ev_stage_start(), player_frame();
    for (int f = 0; f < 30; f++) {
      ev_frame_mark();
      for (int i = 0; i < ns; i++) {
        bhcv::Rec r = {};
        r.shape = 0x9000 + i * 16, r.flags = 0x40020901u, r.kind = 1, r.bx0 = 95, r.by0 = 190, r.bx1 = 105, r.by1 = 200;
        r.src = 0x100 + i, r.cls = 5, r.who = 0x5000, r.who_kind = 2;
        bhcv::record(g_frame_no.load(), r);
      }
      GameScope s(g_ctx, g_mem);
      ev_player_update(1.0 / 60, 0x1000, 0, 100);
      Sleep(2);
    }
    lua_Integer n = gi("n");
    CHECK(n >= (ns < 64 ? ns : 64) && n <= ns, "touch: each source once within repeat");
    if (n > ns) printf("  (%d sources: %lld events)\n", ns, (long long)n);
    ev_stage_end();
  }
}

// B-bh-strike-lost-in-pause: a waiting strike keeps its slot over a pause, and loses it after its own life
static void test_strike() {
  CHECK(load("strike", "hod.on('tick', function(p) if p and want then want = false hod.strike{owner = p, x = 1, y = 1, hw = 8, hh = 8, "
                       "power = 10, life = 0.2} end end, {filter = {player = true}})\n"), "strike: loaded");
  ev_stage_enter(), ev_stage_start();
  set_true("want"), player_frame();
  uint32_t tag = 0;
  for (uint32_t i = 0; i < g_strikes.n; i++)
    if (g_strikes[i].used) tag = strike_packed(i, g_strikes[i].gen);
  float life = 0;
  CHECK(tag && strike_live(tag, 0x1000, &life), "strike: made");
  Sleep(450);   // (the game is paused: no update)
  set_true("want"), player_frame();
  CHECK(strike_live(tag, 0x1000, &life), "strike: still live after a pause and another strike");
  for (int i = 0; i < 24; i++) player_frame();   // (0.4 s of play)
  set_true("want"), player_frame();
  CHECK(!strike_live(tag, 0x1000, &life), "strike: its slot is free again after its life");
  ev_stage_end();
}

// B-fork-death-ticks-frame-rate: a death sequence of n ticks lasts n / 60 s at any frame rate
static bool g_step60;   // (OpenHoD's framestep::Frames: exactly 1 at the 60 setting, else the measured time)
static float t_frames(float dt) { return g_step60 ? 1.0f : dt * 60; }
static void death_run(float dt, float jitter, int* thinks, int* seen) {   // (120 ticks; seen[t]: thinks that saw tick t)
  float left = 120, last = 0;
  uint32_t r = 12345;
  for (*thinks = 0; left > 0 && *thinks < 1000; ++*thinks) {
    seen[behaviour_death_ticks_shown(left)]++;
    r = r * 1664525u + 1013904223u;
    const float now = jitter * ((float)(r >> 16) / 32768.0f - 1);   // (a clock read early or late around a steady rate)
    left = behaviour_death_ticks_less(left, dt * (1 + now - last)), last = now;
  }
}
static void test_death_ticks() {
  bh::g_frames_fn.store(&t_frames);
  for (int fps : {30, 60, 75, 120, 144, 240})
    for (float jitter : {0.0f, 0.03f, 0.10f}) {
      int thinks = 0, seen[128] = {};
      g_step60 = fps == 60;
      death_run(1.0f / fps, jitter, &thinks, seen);
      CHECK(std::abs(thinks - 2 * fps) <= (fps == 60 ? 0 : 1 + fps / 60), "death ticks: 120 ticks are 2 s");
      CHECK(seen[1] >= 1 && seen[120] >= 1, "death ticks: the first and the last tick are seen at any frame rate");
      bool once = true;
      for (int t = 1; t <= 120; t++) once = once && seen[t] == 1;
      CHECK(fps != 60 || once, "death ticks: at 60 FPS each number once, whatever the measured time");
    }
  bh::g_frames_fn.store(nullptr);   // (the older proxy: one a think)
  int thinks = 0, seen[128] = {};
  death_run(1.0f / 60, 0.10f, &thinks, seen);
  CHECK(thinks == 120 && seen[60] == 1, "death ticks: without a host's step one a think");
}

// B-bh-memory-cap-half: live data over half the memory cap, with everyday garbage
static void test_memory() {
  for (int kb : {2000, 11000}) {
    CHECK(load("mem", "keep, n = {}, 0\nhod.on('frame', function(p) if n < limit then for i = 1, 40 do n = n + 1 "
                      "keep[n] = string.rep('x', 1000) .. n end else local t = {} for i = 1, 60 do t[i] = {x = i, y = i, s = 'p' .. i .. n} end end end)\n"),
          "memory: loaded");
    lua_pushinteger(g_mods[0]->lua->L, kb), lua_setglobal(g_mods[0]->lua->L, "limit");
    ev_stage_enter(), ev_stage_start();
    size_t peak = 0;
    for (int f = 0; f < 3000 && !off(); f++) {
      player_frame();
      if (size_t t = g_mods[0]->mod.mem.total.load(); t > peak) peak = t;
    }
    CHECK(!off() && gi("n") >= kb, "memory: the mod stays on");
    if (off()) printf("  (%d KB live, peak %zu KB)\n", kb, peak >> 10);
    CHECK(g_mods[0]->lua->gc_pause == (kb > 4096 ? 125 : 200), "memory: the collector's pace by the mod's size");
    ev_stage_end();
  }
  for (int n : {200000, 270000, 300000}) {   // (the data made in one go by the load: where its last collection ends varies)
    char lua[400];
    snprintf(lua, sizeof lua, "keep = {} for i = 1, %d do keep[i] = i end\nhod.on('frame', function(p) local t = {} for i = 1, 60 do "
             "t[i] = {x = i, y = i, s = 'p' .. i .. #t} end end)\n", n);
    CHECK(load("memload", lua), "memory: a big load: loaded");
    ev_stage_enter(), ev_stage_start();
    for (int f = 0; f < 2500 && !off(); f++) player_frame();
    CHECK(!off(), "memory: data made at the load: the mod stays on");
    if (off()) printf("  (%d numbers)\n%s", n, g_log.c_str());
    ev_stage_end();
  }
}

// B-bh-element-name-typo, B-bh-modifier-limits-cross, B-bh-option-key-typo: a mistyped option raises instead of being taken
// as "everything" or left out
static void test_args() {
  CHECK(load("args", "function e(f, ...) local ok, r = pcall(f, ...) if ok then return 'ok' end return tostring(r) end\n"
                     "hod.on('tick', function(p) if not p or done then return end done = true\n"
                     "local function rule(w, o) local t = o or {cancel = true} t.target = p t.when = w return e(hod.damage_rule, t) end\n"
                     "good = rule({elements = {'fire', 'holy'}}) == 'ok' and rule({status = {'stone'}}) == 'ok' and rule({elements = 0x100}) == 'ok'\n"
                     "  and rule({}) == 'ok' and rule({elements = {}}) == 'ok' and rule(nil, {strip_status = {'curse'}}) == 'ok'\n"
                     "typo = rule({elements = {'fyre'}}):find('fyre', 1, true) ~= nil\n"
                     "str = rule({elements = 'fire'}):find('list of names', 1, true) ~= nil\n"
                     "kind = rule({elements = {'poison'}}) ~= 'ok' and rule({status = {'fire'}}) ~= 'ok' and rule({elements = 0x4000}) ~= 'ok'\n"
                     "keyed = rule({elements = {fire = true}}) ~= 'ok'\n"
                     "strip = rule(nil, {cancel = true, strip_status = {'ston'}}) ~= 'ok'\n"
                     "add = e(hod.attack_rule, {player = p, add_elements = {'fire', 'nonsense'}}) ~= 'ok' and\n"
                     "  e(hod.attack_rule, {player = p, add_elements = {'fire', 'poison'}}) == 'ok'\n"
                     "local s = {owner = p, x = 1, y = 1, hw = 8, hh = 8, power = 1, elements = {'fire', 'poison'}}\n"
                     "strike = e(hod.strike, s) == 'ok' s.elements = {'fyre'} strike_bad = e(hod.strike, s) ~= 'ok'\n"
                     "local m = hod.modifier{player = p, stat = 'str', at_most = 50}\n"
                     "cross = e(hod.set_modifier, m, {at_least = 80}) ~= 'ok' and e(hod.set_modifier, m, {at_least = 80, at_most = 90}) == 'ok'\n"
                     "  and e(hod.set_modifier, m, {at_most = 70}) ~= 'ok' and e(hod.set_modifier, m, {at_least = false, at_most = 70}) == 'ok'\n"
                     "status = e(hod.add_status, p, 'stone', {second = 2}) ~= 'ok' and e(hod.add_status, p, 'stone', {seconds = 2}) == 'ok'\n"
                     "hurt = e(hod.hurt_self, p, 5, {letal = true}) ~= 'ok' and e(hod.hurt_self, p, 5, {lethal = true}) == 'ok'\n"
                     "end, {filter = {player = true}})\n"), "args: loaded");
  ev_stage_enter(), ev_stage_start(), player_frame(), player_frame();
  if (off()) printf("%s\n", g_log.c_str());
  CHECK(gi("done") == 1 && !off(), "args: ran");
  for (const char* n : {"good", "typo", "str", "kind", "keyed", "strip", "add", "strike", "strike_bad", "cross", "status", "hurt"})
    CHECK(gi(n) == 1, n);
  ev_stage_end();
}

int main() {
  setvbuf(stdout, nullptr, _IONBF, 0);
  thread_init(), clock_calibrate(), handles_init(g_handles, 1u << 16);
  char t[MAX_PATH];
  GetTempPathA(MAX_PATH, t);
  g_root = std::string(t) + "bh_stagelife_" + std::to_string(GetCurrentProcessId());
  CreateDirectoryA(g_root.c_str(), nullptr);
  g_game.field = &m_field, g_game.strike = &m_strike, g_game.enemy_owned = &m_owned;
  g_game_base.store(g_mem);
  esync::g_owner_fn.store([](uint32_t) { return -1; });   // (OpenHoD's owner table: no answer yet)
  test_role();
  test_burst();
  test_vars();
  test_touch();
  test_strike();
  test_death_ticks();
  test_memory();
  test_args();
  printf("%d ok, %d failed\n", g_ok, g_bad);
  return g_bad != 0;
}
