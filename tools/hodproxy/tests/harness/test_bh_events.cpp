// Tests of the first game events (bh_events.h): stage_start / stage_end / the global frame and tick, one chain per
// event across mods in (order, load order, registration) order, Lua and WASM handlers (WASM `on`), the frame mark and
// one designated player update per frame, 60 Hz ticks from frame time (4 per frame at most), timers after each tick,
// the stage clear, stage_start's load budgets, the mod lock (a busy lock skips a frame; a stage event fails the mod
// closed after 100 ms). Run from tools\hodproxy\tests\harness (opens out\evmod.wasm, writes out\events_tmp).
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
static size_t count_of(const char* s) {
  size_t n = 0;
  for (size_t p = 0; (p = g_log.find(s, p)) != std::string::npos; p++) n++;
  return n;
}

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
  for (int i = 0; i < g_nmods; i++) {
    loaded_free(g_mods[i]);
  }
  g_nmods = 0;
  g_log.clear();
  g_frame_no = 0;
  g_frame_done = 0;
  g_tick_acc = 0;
  reload_reset();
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
static int32_t wi(LoadedMod* m, const char* fn) {
  IM3Function f = nullptr;
  if (wm_call(m->wasm[0], fn, 0, nullptr, kWasmHandlerUnits, 200, &f) != WCALL_OK) return INT32_MIN;
  int32_t r = 0;
  const void* rv[1] = {&r};
  if (m3_GetRetCount(f) == 1) wm_get_results(m->wasm[0], f, 1, rv);
  return r;
}
// One game frame: the stage task's update (the mark), then n players' updates of dt seconds
static void frame(double dt, int players = 2) {
  ev_frame_mark();
  for (int p = 0; p < players; p++) ev_player_update(dt);
}

static const char kLuaA[] = R"(
  frames, ticks, starts, ends, timer, stage_frames, dt = 0, 0, 0, 0, 0, 0, 0
  hod.on('frame', function(p, d) frames = frames + 1 dt = d hod.log('info', 'chain A5') end, {order = 5})
  hod.on('frame', function() hod.log('info', 'chain A10') end, {order = 10})
  hod.on('frame', function() hod.log('info', 'chain A1') end, {order = 1})
  hod.on('frame', function() end, {filter = {player = true}})
  hod.on('tick', function(p, d) ticks = ticks + 1 end)
  hod.on('stage_start', function()
    starts = starts + 1
    hod.on('frame', function() stage_frames = stage_frames + 1 end)
    hod.every(1/60, function() timer = timer + 1 end)
  end)
  hod.on('stage_end', function() ends = ends + 1 end)
)";

static void test_events() {
  char cwd[MAX_PATH];
  GetCurrentDirectoryA(MAX_PATH, cwd);
  g_root = std::string(cwd) + "\\out\\events_tmp";
  CreateDirectoryA(g_root.c_str(), nullptr);
  std::string a = mod_dir("ma"), b = mod_dir("mb");
  write_text(a + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(a + "\\main.lua", kLuaA);
  FILE* f = fopen("out\\evmod.wasm", "rb");
  std::vector<uint8_t> w(65536);
  size_t n = f ? fread(w.data(), 1, w.size(), f) : 0;
  if (f) fclose(f);
  CHECK(n > 0, "events: out\\evmod.wasm");
  write_file(b + "\\ev.wasm", w.data(), n);
  write_text(b + "\\behaviour.txt", "api 1\nwasm ev\n");
  CHECK(run("ma,mb") == 2, "events: both mods load");
  LoadedMod* ma = find("ma");
  LoadedMod* mb = find("mb");
  if (!ma || !mb || !ma->lua || mb->nwasm != 1) return;
  CHECK(mb->wasm[0]->nhandlers == 5 && mb->mod.nhandlers == 5, "wasm on: 5 handlers at hod_init");

  // no frame mark yet: a player update runs nothing
  ev_player_update(0.016);
  CHECK(gint(ma, "frames") == 0 && wi(mb, "frames") == 0, "frame: nothing before the first mark");

  ev_stage_enter(); ev_stage_start();
  CHECK(gint(ma, "starts") == 1 && wi(mb, "starts") == 1, "stage_start: both mods");
  CHECK(wi(mb, "starts2") == 1, "stage_start: a handler whose slot a registration shifted still runs (by seq)");
  CHECK(ma->mod.nhandlers == 8 && mb->wasm[0]->nhandlers == 6, "stage_start: handlers registered in it");

  g_log.clear();
  frame(1.0 / 60);
  CHECK(gint(ma, "frames") == 1 && wi(mb, "frames") == 1, "frame: once per frame, not per player");
  CHECK(gint(ma, "stage_frames") == 1 && wi(mb, "stage_frames") == 1, "frame: the stage handlers run");
  size_t p1 = g_log.find("chain A1"), p5a = g_log.find("chain A5"), p5b = g_log.find("chain B5"),
         p10 = g_log.find("chain A10");
  CHECK(p1 != std::string::npos && p1 < p5a && p5a < p5b && p5b < p10, "chain: (order, load order) across mods");
  CHECK(wi(mb, "last_player") == 0 && wi(mb, "dt_ms") == 17, "frame: WASM gets (0, dt)");
  CHECK(gint(ma, "ticks") == 1 && wi(mb, "ticks") == 1, "tick: one per 1/60 s of frame time");
  CHECK(gint(ma, "timer") == 1, "timers: run after the tick");

  // 30 Hz frames: two ticks each; a 1 s frame: 4 ticks (the rest dropped); a 120 Hz frame: a tick every other frame
  frame(1.0 / 30);
  CHECK(gint(ma, "ticks") == 3 && gint(ma, "timer") == 3, "tick: two at 30 Hz");
  frame(1.0);
  CHECK(gint(ma, "ticks") == 7 && wi(mb, "ticks") == 7, "tick: at most 4 per frame (dt clamped)");
  frame(1.0 / 120);
  frame(1.0 / 120);
  CHECK(gint(ma, "ticks") == 8, "tick: 120 Hz frames make one tick per two");
  CHECK(gint(ma, "frames") == 5, "frame: 5 frames so far");

  // a busy mod lock: the frame skips that mod's handlers (counted), the others run
  ma->mod.lock.owner.store(1);   // (as if another thread held it)
  frame(1.0 / 60);
  ma->mod.lock.owner.store(0);
  CHECK(gint(ma, "frames") == 5 && wi(mb, "frames") == 6 && g_lock_skips.load() > 0, "lock: a busy mod is skipped");

  ev_stage_end();
  CHECK(gint(ma, "ends") == 1 && wi(mb, "ends") == 1, "stage_end: both mods");
  CHECK(ma->mod.nhandlers == 7 && mb->wasm[0]->nhandlers == 5, "stage_end: the stage's handlers dropped");
  int before = (int)gint(ma, "timer");
  frame(1.0 / 60);
  CHECK(gint(ma, "timer") == before && gint(ma, "stage_frames") == 5, "stage_end: the stage timer and handler gone");
  CHECK(wi(mb, "late_on") == INT32_MIN && mb->mod.off.load(), "wasm on: refused outside hod_init / stage_start");

  // a stage event whose lock stays busy fails that mod closed
  ma->mod.lock.owner.store(1);
  ev_stage_enter(); ev_stage_start();
  ma->mod.lock.owner.store(0);
  CHECK(ma->mod.off.load() && logged("its lock was busy for 100 ms at stage_start"), "lock: a stage event fails closed");
  reset();
}

static void test_wasm_on_rules() {
  std::string b = mod_dir("mc");
  FILE* f = fopen("out\\evmod.wasm", "rb");
  std::vector<uint8_t> w(65536);
  size_t n = f ? fread(w.data(), 1, w.size(), f) : 0;
  if (f) fclose(f);
  write_file(b + "\\ev.wasm", w.data(), n);
  write_text(b + "\\behaviour.txt", "api 1\nwasm ev\n");
  run("mc");
  LoadedMod* mc = find("mc");
  if (!mc) return;
  mc->mod.loading = true;   // (as if in hod_init)
  CHECK(wi(mc, "bad_on") == INT32_MIN && logged("must be v(iF)"), "wasm on: a wrong signature traps");
  reset();
  run("mc");
  mc = find("mc");
  mc->mod.loading = true;
  CHECK(wi(mc, "hurt_on") != 0 && wi(mc, "hurt_on") != INT32_MIN, "wasm on: subweapon_cost is accepted (v(iiF), v0.35)");
  reset();
  run("mc");
  mc = find("mc");
  mc->mod.loading = true;
  CHECK(wi(mc, "cost_bad_sig") == INT32_MIN && logged("must be v(iiF)"), "wasm on: subweapon_cost with a wrong signature traps");
  reset();
  run("mc");
  mc = find("mc");
  mc->mod.loading = true;
  CHECK(wi(mc, "off_on") == INT32_MIN && logged("takes frame, tick"), "wasm on: other events refused for now");
  reset();
  // a stage_start stop is fatal; stage_start gets the load budget
  std::string a = mod_dir("md");
  write_text(a + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(a + "\\main.lua", "hod.on('stage_start', function() local x = 0 for i = 1, 500000 do x = x + i end ok = 1 end)");
  run("md");
  LoadedMod* md = find("md");
  ev_stage_enter(); ev_stage_start();
  CHECK(md && !md->mod.off.load() && gint(md, "ok") == 1, "stage_start: the load budget (500k loop fits)");
  reset();
}


static const char kLuaP[] = R"(
  counts, nkeys, pt, g, stale_runs = {}, 0, 0, 0, 0
  hod.on('frame', function(p, dt)
    local k = hod.debug.dump(p)
    if not counts[k] then nkeys = nkeys + 1 counts[k] = 0 end
    counts[k] = counts[k] + 1
    last = p
  end, {filter = {player = true}})
  hod.on('tick', function(p, d) pt = pt + 1 end, {filter = {player = true}})
  hod.on('frame', function(p) g = g + 1 gp = tostring(p) end)
  bad1 = pcall(hod.on, 'frame', print, {filter = {player = 5}})
  bad2 = pcall(hod.on, 'frame', print, {filter = {player = false}})
  hod.on('stage_start', function()
    if last then hod.on('frame', function() stale_runs = stale_runs + 1 end, {filter = {player = last}}) end
  end)
)";

static void pframe() {
  ev_frame_mark();
  ev_player_update(1.0 / 60, 0x1000, 0);
  ev_player_update(1.0 / 60, 0x2000, 1);
}

static void test_players() {
  std::string a = mod_dir("mp");
  write_text(a + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(a + "\\main.lua", kLuaP);
  CHECK(run("mp") == 1, "players: the mod loads");
  LoadedMod* mp = find("mp");
  if (!mp || !mp->lua) return;
  lua_getglobal(mp->lua->L, "bad1");
  lua_getglobal(mp->lua->L, "bad2");
  CHECK(!lua_toboolean(mp->lua->L, -2) && !lua_toboolean(mp->lua->L, -1), "players: filter player 5 / false refused");
  lua_pop(mp->lua->L, 2);
  ev_stage_enter(); ev_stage_start();
  for (int i = 0; i < 3; i++) pframe();
  CHECK(gint(mp, "g") == 3, "players: the global frame once per frame (not per player)");
  lua_getglobal(mp->lua->L, "gp");
  CHECK(std::string(lua_tostring(mp->lua->L, -1)) == "nil", "players: the global frame's player is nil");
  lua_pop(mp->lua->L, 1);
  CHECK(gint(mp, "nkeys") == 2, "players: two players, two handles");
  CHECK(gint(mp, "pt") == 6, "players: one tick per player per 1/60 s frame");
  ev_player_update(1.0 / 60, 0x1000, 0);   // (a player update without a new mark: its own frame only)
  CHECK(gint(mp, "g") == 3 && gint(mp, "pt") == 7, "players: an unmarked update runs only its player's events");
  ev_stage_end();
  ev_stage_enter(); ev_stage_start();   // (registers a handler filtered on the last stage's handle)
  for (int i = 0; i < 2; i++) pframe();
  CHECK(gint(mp, "nkeys") == 4, "players: the next stage gives new handles");
  CHECK(gint(mp, "stale_runs") == 0, "players: a handle from the last stage matches nothing");
  reset();
}


static const char kLuaO[] = R"(
  sp, en, rm, de, same = 0, 0, 0, 0, 0
  hod.on('spawn', function(h) sp = sp + 1 last = h end)
  hod.on('spawn', function(h) en = en + 1 end, {filter = {kind = 'enemy'}})
  hod.on('remove', function(h) rm = rm + 1 removed_x = hod.vars(h).x end)
  hod.on('death', function(h) de = de + 1 dk = hod.debug.dump(h) end, {filter = {kind = 'enemy'}})
  hod.on('frame', function() if last and mark then hod.vars(last).x = 5 mark = false end end)
  hod.on('frame', function(p) if p == pspawn then same = same + 1 end end, {filter = {player = true}})
  hod.on('spawn', function(h) pspawn = h end, {filter = {kind = 'player'}})
  bad = pcall(hod.on, 'spawn', print, {filter = {kind = 'boss'}})
  function after_remove() return hod.vars(last).x end
)";

static void test_objects() {
  std::string a = mod_dir("mo");
  write_text(a + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(a + "\\main.lua", kLuaO);
  CHECK(run("mo") == 1, "objects: the mod loads");
  LoadedMod* mo = find("mo");
  if (!mo || !mo->lua) return;
  lua_State* L = mo->lua->L;
  lua_getglobal(L, "bad");
  CHECK(!lua_toboolean(L, -1), "objects: filter kind 'boss' refused");
  lua_pop(L, 1);
  ev_stage_enter(); ev_stage_start();
  ev_obj_spawn(0x3000, K_ENEMY);
  ev_obj_spawn(0x4000, K_SHOT);
  CHECK(gint(mo, "sp") == 0, "objects: a pushed event waits for the frame point");
  frame(1.0 / 60);
  CHECK(gint(mo, "sp") == 2 && gint(mo, "en") == 1, "objects: spawn for both, the kind filter for the enemy only");
  lua_pushboolean(L, 1);
  lua_setglobal(L, "mark");
  frame(1.0 / 60);   // (the frame handler writes hod.vars(last).x = 5 on the shot)
  ev_obj_death(0x3000, K_ENEMY);
  frame(1.0 / 60);
  lua_getglobal(L, "dk");
  CHECK(gint(mo, "de") == 1 && std::string(lua_tostring(L, -1) ? lua_tostring(L, -1) : "").find("<enemy") == 0,
        "objects: death with the enemy's handle");
  lua_pop(L, 1);
  ev_obj_remove(0x4000);
  ev_obj_remove(0x9000);   // (never seen: no event)
  frame(1.0 / 60);
  CHECK(gint(mo, "rm") == 1 && gint(mo, "removed_x") == 5, "objects: remove runs once, the vars still readable in it");
  CHECK(obj_find(0x4000) == 0, "objects: the removed object leaves the registry");
  lua_pushcfunction(L, [](lua_State* L2) -> int {
    lua_getglobal(L2, "after_remove");
    lua_call(L2, 0, 1);
    return 1;
  });
  CHECK(lm_call(mo->lua, 0, 1, kHandlerBudget, kHandlerCpuMs) == ENTRY_OK && lua_isnil(L, -1),
        "objects: the removed object's vars are gone");
  lua_pop(L, 1);
  // the player's spawn handle is its per-player frame handle
  ev_obj_spawn(0x1000, K_PLAYER);
  frame(1.0 / 60);
  ev_frame_mark();
  ev_player_update(1.0 / 60, 0x1000, 0);
  CHECK(gint(mo, "same") == 1, "objects: a player's spawn handle is its frame handle");
  // an address that comes back as another kind is a new object
  uint64_t h1 = obj_find(0x3000);
  ev_obj_spawn(0x3000, K_ACTOR);
  frame(1.0 / 60);
  Kind k = K_NONE;
  uint64_t h2 = obj_find(0x3000, &k);
  CHECK(h1 && h2 && h1 != h2 && k == K_ACTOR && !handle_get(g_handles, h1, K_NONE, nullptr),
        "objects: a reused address with another kind gets a new handle (the old one stale)");
  // a spawn at an address that still has a handle (its remove was lost) starts a new object
  uint64_t h3 = obj_find(0x3000);
  ev_obj_spawn(0x3000, K_ACTOR);
  frame(1.0 / 60);
  uint64_t h4 = obj_find(0x3000);
  CHECK(h3 && h4 && h3 != h4 && !handle_get(g_handles, h3, K_NONE, nullptr),
        "objects: a spawn over a lost remove gets a new handle (the old one stale)");
  // the queue grows (T-recomp-fork-nolimit-script-tables b; 1,024 before, the rest dropped): 5,000 events in one frame
  // all run, none dropped
  int before = (int)gint(mo, "sp");
  for (uint32_t i = 0; i < 5000; i++) ev_obj_spawn(0x100000 + i * 16, K_SHOT);
  frame(1.0 / 60);
  CHECK(gint(mo, "sp") - before == 5000 && g_objq.dropped == 0 && g_objq.left() == 0, "objects: 5,000 events in one frame all run");
  int rm0 = (int)gint(mo, "rm");
  for (uint32_t i = 0; i < 5000; i++) ev_obj_remove(0x100000 + i * 16);
  frame(1.0 / 60);
  CHECK(gint(mo, "rm") - rm0 == 5000 && obj_find(0x100000) == 0 && obj_find(0x100000 + 4999 * 16) == 0,
        "objects: and their 5,000 removes (the handles released)");
  // drained in parts: a frame whose script budget is spent runs none and keeps them, in order, for the next frame
  before = (int)gint(mo, "sp");
  for (uint32_t i = 0; i < 3000; i++) ev_obj_spawn(0x200000 + i * 16, K_ACTOR);
  budget_engine_set(g_budget_frame.load() + 1, kEngineFrameCost);   // (the next frame's budget already spent)
  frame(1.0 / 60);
  CHECK(gint(mo, "sp") == before && g_objq.left() == 3000 && obj_find(0x200000) == 0,
        "objects: a frame with its budget spent keeps the events for the next");
  ev_obj_spawn(0x300000, K_ACTOR);
  frame(1.0 / 60);
  CHECK(gint(mo, "sp") - before == 3001 && g_objq.left() == 0 && obj_find(0x200000 + 2999 * 16) && obj_find(0x300000),
        "objects: the next frame runs them all, the later push after them (none lost)");
  // an event waits at most one frame: put off once, it runs at the next drain even when that frame's budget is spent too
  // (its handlers then refused, as any handler past the budget)
  for (uint32_t i = 0; i < 10; i++) ev_obj_spawn(0x310000 + i * 16, K_ACTOR);
  budget_engine_set(g_budget_frame.load() + 1, kEngineFrameCost);
  frame(1.0 / 60);
  for (uint32_t i = 0; i < 5; i++) ev_obj_spawn(0x320000 + i * 16, K_ACTOR);
  budget_engine_set(g_budget_frame.load() + 1, kEngineFrameCost);
  frame(1.0 / 60);
  CHECK(g_objq.left() == 5 && obj_find(0x310000 + 9 * 16) && !obj_find(0x320000),
        "objects: events put off once run at the next drain whatever its budget; newer ones wait");
  frame(1.0 / 60);
  CHECK(g_objq.left() == 0 && obj_find(0x320000 + 4 * 16), "objects: and the newer ones the frame after");
  // stage_end: queued events, the drain's rest and every handle go
  for (uint32_t i = 0; i < 4; i++) ev_obj_spawn(0x330000 + i * 16, K_ACTOR);
  budget_engine_set(g_budget_frame.load() + 1, kEngineFrameCost);
  frame(1.0 / 60);   // (4 put off)
  ev_obj_spawn(0x5000, K_ENEMY);
  uint64_t hp = obj_find(0x1000);
  ev_stage_end();
  g_objq.take();
  CHECK(g_objq.queued() == 0 && g_objq.left() == 0 && obj_find(0x1000) == 0 && !handle_get(g_handles, hp, K_NONE, nullptr) &&
            g_objq.dropped == 0,
        "objects: stage_end clears the queue and the drain's rest and releases every handle");
  Sleep(1100);   // (the 8,000 handles released above are reused after 1 s: test_registry needs nearly all 65,536)
  reset();
}

// Lua/WASM parity stage 4 (user 2026-12-03): spawn, remove, death, revive and hit reach WASM handlers (no kind filter:
// hod.kind tells the objects apart; wasm_test/objmod.c)
static void test_wasm_objects() {
  std::string d = mod_dir("wobj");
  FILE* f = fopen("out\\objmod.wasm", "rb");
  std::vector<uint8_t> w(65536);
  size_t n = f ? fread(w.data(), 1, w.size(), f) : 0;
  if (f) fclose(f);
  CHECK(n > 0, "wasm objects: out\\objmod.wasm");
  write_file(d + "\\main.wasm", w.data(), n);
  write_text(d + "\\behaviour.txt", "api 1\nwasm main\n");
  CHECK(run("wobj") == 1, "wasm objects: the mod loads (on spawn, remove, death, revive, hit)");
  LoadedMod* m = find("wobj");
  if (!m || m->nwasm != 1 || m->mod.off.load()) {
    printf("%s", g_log.c_str());
    return;
  }
  ev_stage_enter(); ev_stage_start();
  ev_obj_spawn(0x3000, K_ENEMY);
  ev_obj_spawn(0x4000, K_SHOT);
  ev_obj_spawn(0x1000, K_PLAYER);
  frame(1.0 / 60);
  CHECK(wi(m, "sp_n") == 3 && wi(m, "sp_enemy") == 1 && wi(m, "sp_last_kind") == 1,
        "wasm spawn: every object, kind(h) 2 for the enemy, 1 for the player");
  CHECK(wi(m, "kind_nil") == 0, "kind(0): 0");
  ev_obj_hit(0x1000, K_PLAYER, 0x3000, K_ENEMY, 12.5f, 3);
  frame(1.0 / 60);
  CHECK(wi(m, "hit_n") == 1 && wi(m, "hit_att_kind") == 1 && wi(m, "hit_tkind") == 2 && wi(m, "hit_hp10") == 125 &&
            wi(m, "hit_bits") == 3,
        "wasm hit(attacker, target, hp_lost, elements)");
  CHECK(wi(m, "hit5_n") == 1 && wi(m, "hit5_strike") == 0, "wasm hit, 5 arguments: a hit not made by a strike gives 0");
  {   // (parity 2a: a strike's hit gives the 5-argument handler the strike's WASM handle, as strike() returns it)
    const uint32_t slot = 7, gen = 0x123;
    while (g_strikes.n <= slot) g_strikes.add();
    uint64_t sh = handle_make(g_handles, K_STRIKE, m->mod.index, 0x1000, strike_packed(slot, gen), 0);
    g_strikes[slot].used = true, g_strikes[slot].gen = gen, g_strikes[slot].h = sh;
    ev_obj_hit(0x1000, K_PLAYER, 0x3000, K_ENEMY, 2.0f, 0, strike_packed(slot, gen));
    frame(1.0 / 60);
    CHECK(sh && wi(m, "hit5_n") == 2 && wi(m, "hit5_strike") == wasm_handle(sh) && wi(m, "hit_n") == 2,
          "wasm hit, 5 arguments: the strike's handle (wasm_handle); the 4-argument handler still runs");
    g_strikes[slot] = {};
    handle_release(g_handles, sh, 0);
  }
  ev_obj_death(0x3000, K_ENEMY);
  ev_obj_revive(0x1000);
  frame(1.0 / 60);
  CHECK(wi(m, "de_n") == 1 && wi(m, "de_kind") == 2 && wi(m, "rv_n") == 1, "wasm death (the enemy), revive (the player)");
  ev_obj_remove(0x4000);
  frame(1.0 / 60);
  CHECK(wi(m, "rm_n") == 1 && wi(m, "rm_kind") == 4, "wasm remove: once, the shot still alive in it");
  ev_stage_end();
  reset();
}

static const char kLuaH[] = R"(
  pd, rv, sp = 0, 0, 0
  hod.on('death', function(h) pd = pd + 1 dead = h end, {filter = {kind = 'player'}})
  hod.on('revive', function(h) rv = rv + 1 back = (h == dead) end)
  hod.on('spawn', function(h) sp = sp + 1 end)
)";

static void test_hp() {
  std::string a = mod_dir("mh");
  write_text(a + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(a + "\\main.lua", kLuaH);
  CHECK(run("mh") == 1, "hp: the mod loads");
  LoadedMod* mh = find("mh");
  if (!mh || !mh->lua) return;
  ev_stage_enter(); ev_stage_start();
  // the frame mark drains the queue (the stage loads before any player update)
  ev_obj_spawn(0x3000, K_ENEMY);
  ev_frame_mark();
  CHECK(gint(mh, "sp") == 1, "hp: the stage task's update drains the object events");
  auto upd = [](float hp) {
    ev_frame_mark();
    ev_player_update(1.0 / 60, 0x1000, 0, hp);
  };
  upd(300);   // (the first reading only sets the baseline)
  upd(300);
  upd(120);
  upd(0);
  upd(0);
  upd(0);
  CHECK(gint(mh, "pd") == 1, "hp: one death when HP reaches 0 (the next frame point delivers it)");
  upd(50);
  upd(50);
  lua_getglobal(mh->lua->L, "back");
  CHECK(gint(mh, "rv") == 1 && lua_toboolean(mh->lua->L, -1), "hp: one revive, with the same player's handle");
  lua_pop(mh->lua->L, 1);
  upd(std::nanf(""));   // (an unreadable HP changes nothing)
  upd(-5);
  upd(-5);
  CHECK(gint(mh, "pd") == 2, "hp: a second death after the revive");
  reset();
}


static const char kLuaI[] = R"(
  seen, second = 0, -1
  hod.on('input', function(p, held, pr, rl)
    seen = seen + 1 lastp = p
    if held == 1 then return {consume = true}
    elseif held == 2 then return {buttons = 8}
    elseif held == 4 then return {buttons = 16, pressed = 0}
    elseif held == 64 then return 5
    end
  end)
  hod.on('input', function(p, held) second = held end, {order = 10})
  bad = pcall(hod.on, 'input', print, {filter = {kind = 'player'}})
  hod.on('frame', function(p) fp = p end, {filter = {player = true}})
)";

static void test_input() {
  std::string a = mod_dir("mi");
  write_text(a + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(a + "\\main.lua", kLuaI);
  CHECK(run("mi") == 1, "input: the mod loads");
  LoadedMod* mi = find("mi");
  if (!mi || !mi->lua) return;
  lua_State* L = mi->lua->L;
  lua_getglobal(L, "bad");
  CHECK(!lua_toboolean(L, -1), "input: only player and character filter keys");
  lua_pop(L, 1);
  ev_stage_enter(); ev_stage_start();
  uint32_t h, pr, rl;
  bool c;
  auto in = [&](uint32_t held, uint32_t p0, uint32_t r0) {
    h = held, pr = p0, rl = r0, c = false;
    return ev_input(0x1000, 0, &h, &pr, &rl, &c);
  };
  CHECK(in(1, 1, 0) && c && h == 0 && pr == 0 && rl == 0 && gint(mi, "second") == -1,
        "input: consume zeroes the masks and stops the chain");
  CHECK(in(2, 2, 0) && !c && h == 8 && pr == 8 && rl == 0 && gint(mi, "second") == 8,
        "input: buttons replace held, edges from the last held; the next handler sees the new held");
  CHECK(in(4, 4, 0) && h == 16 && pr == 0 && rl == 8, "input: pressed given, released computed");
  CHECK(!in(32, 32, 0) && h == 32 && pr == 32 && gint(mi, "second") == 32, "input: no answer, no change");
  CHECK(!in(64, 0, 0) && h == 64, "input: a non-table answer changes nothing");
  CHECK(!in(2, 2, 0) || pr == (8u & ~64u), "input: the edges use the last update's held (64)");
  // the player's handle is the same as its frame handle
  ev_frame_mark();
  ev_player_update(1.0 / 60, 0x1000, 0);
  lua_getglobal(L, "lastp");
  lua_getglobal(L, "fp");
  CHECK(lua_touserdata(L, -1) && lua_touserdata(L, -1) == lua_touserdata(L, -2), "input: the player's handle is its frame handle");
  lua_pop(L, 2);
  // a busy mod lock: the handler misses, nothing changes
  int before = (int)gint(mi, "seen");
  mi->mod.lock.owner.store(1);
  CHECK(!in(2, 2, 0) && h == 2, "input: a busy lock changes nothing");
  mi->mod.lock.owner.store(0);
  CHECK(gint(mi, "seen") == before, "input: (the handler didn't run)");
  reset();
}


// The registry under churn: many objects made and removed keep lookups right and the table clean
static void test_registry() {
  obj_release_all();
  bool ok = true;
  uint64_t keep = obj_get(0x7000, K_ENEMY);
  for (uint32_t round = 0; round < 20 && ok; round++) {
    for (uint32_t i = 0; i < 2000; i++) ok = ok && obj_get(0x200000 + (round * 2000 + i) * 0x40, K_SHOT) != 0;
    for (uint32_t i = 0; i < 2000; i++) {
      uint64_t h = obj_forget(0x200000 + (round * 2000 + i) * 0x40);
      ok = ok && h;
      handle_release(g_handles, h, now_ms());
    }
  }
  CHECK(ok && g_nobjs == 1 && g_ntombs <= g_nslots / 8 && obj_find(0x7000) == keep && g_nslots == kObjSlots0,
        "registry: 40000 objects made and removed: lookups right, removed slots cleaned, table not grown");
  // (T-recomp-fork-bh-registry-grow: the table grows past the old 3072; every object found, kinds and marks kept)
  static uint64_t hs[20000];
  ok = true;
  for (uint32_t i = 0; i < 20000 && ok; i++)
    ok = (hs[i] = obj_get(0x900000 + i * 4, i % 3 ? K_SHOT : K_ENEMY, -1, i % 7 == 0 ? 1 : 0)) != 0;
  CHECK(ok && g_nobjs == 20001 && g_nslots == 32768, "registry: 20000 more objects all made (table doubled to 32768)");
  ok = obj_find(0x7000) == keep;
  for (uint32_t i = 0; i < 20000 && ok; i++) {
    Kind kd = K_NONE;
    ok = obj_find(0x900000 + i * 4, &kd) == hs[i] && kd == (i % 3 ? K_SHOT : K_ENEMY) &&
         obj_adopt_early(0x900000 + i * 4, hs[i]) == (i % 7 == 0);
  }
  CHECK(ok, "registry: all 20001 found after growing, with their kinds and early marks");
  for (uint32_t i = 0; i < 20000; i += 2) handle_release(g_handles, obj_forget(0x900000 + i * 4), now_ms());
  ok = g_nobjs == 10001 && g_ntombs <= g_nslots / 8;
  for (uint32_t i = 0; i < 20000 && ok; i++) ok = obj_find(0x900000 + i * 4) == (i % 2 ? hs[i] : 0);
  CHECK(ok, "registry: half forgotten: the rest found, the forgotten gone, tombs cleaned");
  // (the bound is the engine's handle table: a full one refuses cleanly, the registry stays right)
  uint32_t made = 0, refused_at = 0;
  for (uint32_t i = 0; i < 200000 && !refused_at; i++) {
    if (obj_get(0x2000000 + i * 4, K_SHOT)) made++;
    else refused_at = 0x2000000 + i * 4;
  }
  CHECK(refused_at && g_nobjs == 10001 + made && g_nobjs <= 65535 && g_nslots <= kObjSlotsMax &&
            obj_find(refused_at) == 0 && obj_find(0x7000) == keep && obj_find(0x900004) == hs[1],
        "registry: the handle table full refuses cleanly (0), nothing else lost");
  obj_release_all();
  CHECK(g_nobjs == 0 && g_ntombs == 0 && obj_find(0x7000) == 0, "registry: released");
  Sleep(1100);   // (the released handles are reused after 1 s: the later tests need them)
}


static const char kLuaB[] = R"(
  hurts, second_amount, hits, mps, attacks = 0, -1, 0, 0, 0
  hod.on('hurt', function(t, s, amount, el, st, by)
    hurts = hurts + 1 last_src = s last_el = el last_st = st last_by_is_t = by ~= nil and by == t by_nil = by == nil
    if amount == 100 then return {amount = amount / 2}
    elseif amount == 7 then return {cancel = true}
    elseif amount == 9 then return {strip_status = {'stone', 'poison'}}
    elseif amount == 11 then return {strip_status = hod.elements.curse}
    elseif amount == 13 then return {amount = -5}
    end
  end)
  hod.on('hurt', function(t, s, amount) second_amount = amount end, {order = 10})
  hod.on('hit', function(a, t, lost, el) hits = hits + 1 hit_lost = lost hit_el = el hit_a = a hit_t = t end)
  hod.on('mp_gain', function(p, amount, src)
    mps = mps + 1 mp_src = src
    if src == hod.mp_sources.hearts then return amount * 2 end
  end)
  hod.on('subweapon_cost', function(p, item, cost)
    sc_n = (sc_n or 0) + 1 sc_item, sc_cost = item, cost
    if item == 1552 then return 'free' end
    if item == 1553 then return 0 / 0 end
    if item == 1554 then return -40 end
    if item == 1555 then return 1e12 end
    if item == 1556 then return cost end
    return cost / 2
  end)
  hod.on('subweapon_cost', function(p, item, cost) sc_second = cost end, {order = 10})
  hod.on('attack', function(p, hit) attacks = attacks + 1 return {add_elements = {'fire', 'holy', 'nonsense'}, scale = 0.5} end)
  hod.on('attack', function(p, hit) return {scale = 0.63} end)
  hod.on('attack', function(p, hit) return {scale = -1} end)
  hod.on('attack', function(p, hit) if cancel_next then return {cancel = true, scale = 3} end end, {order = -10})
  hod.on('mastery', function(p, kind, index, points)
    m_kind, m_index, m_points = kind, index, points
    if index == 7 then return -3 end
    if index == 8 then return nil end
    return points * 1.2
  end)
  hod.on('mastery', function(p, kind, index, points) m_second = points end, {order = 10})
  el_fire, src_regen = hod.elements.fire, hod.mp_sources.curse
)";

static void test_blocking() {
  std::string a = mod_dir("mb2");
  write_text(a + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(a + "\\main.lua", kLuaB);
  CHECK(run("mb2") == 1, "blocking: the mod loads");
  LoadedMod* m = find("mb2");
  if (!m || !m->lua) return;
  CHECK(gint(m, "el_fire") == 0x100 && gint(m, "src_regen") == 2, "blocking: hod.elements and hod.mp_sources");
  ev_stage_enter(); ev_stage_start();
  double amt;
  uint32_t bits;
  bool cancel;
  auto hurt = [&](double x, uint32_t b0, uint32_t src = 0x6000) {
    amt = x, bits = b0, cancel = false;
    return ev_hurt(0x1000, K_PLAYER, src, src ? K_ENEMY : K_NONE, &amt, &bits, &cancel);
  };
  CHECK(hurt(100, 0x120) && amt == 50 && !cancel && gint(m, "second_amount") == 50,
        "hurt: the amount halved, the next handler sees the new amount");
  CHECK(gint(m, "last_el") == 0x120 && gint(m, "last_st") == 0, "hurt: elements and status split");
  CHECK(hurt(7, 0) && cancel && gint(m, "second_amount") == 50, "hurt: cancel stops the chain");
  CHECK(hurt(9, 0xC000 | 0x2000 | 0x100) && bits == (0x2000 | 0x100), "hurt: strip_status by names (stone, poison)");
  CHECK(hurt(11, 0x2000 | 0x40) && bits == 0x40, "hurt: strip_status by mask");
  CHECK(hurt(13, 0) && amt == 0, "hurt: a negative amount is 0");
  CHECK(hurt(5, 0, 0) && amt == 5, "hurt: no answer, the same amount (source unknown)");
  lua_getglobal(m->lua->L, "by_nil");
  CHECK(lua_toboolean(m->lua->L, -1), "hurt: by nil when none is known");
  lua_pop(m->lua->L, 1);
  lua_getglobal(m->lua->L, "last_src");
  CHECK(lua_isnil(m->lua->L, -1), "hurt: an unknown source is nil");
  lua_pop(m->lua->L, 1);
  amt = 5, bits = 0, cancel = false;
  ev_hurt(0x1000, K_PLAYER, 0x6000, K_ENEMY, &amt, &bits, &cancel, nullptr, 0x1000);
  lua_getglobal(m->lua->L, "last_by_is_t");
  CHECK(lua_toboolean(m->lua->L, -1), "hurt: by is the player behind the source");
  lua_pop(m->lua->L, 1);
  // mp_gain: the answer is the new amount
  double mp = 10;
  CHECK(ev_mp_gain(0x1000, 0, MPS_HEARTS, &mp) && mp == 20 && gint(m, "mp_src") == MPS_HEARTS, "mp_gain: hearts doubled");
  mp = 3;
  CHECK(ev_mp_gain(0x1000, 0, MPS_CURSE, &mp) && mp == 3, "mp_gain: no answer, the same amount");
  // subweapon_cost (v0.35): (player, item, cost) -> the new cost, rounded half up within 0-65535
  uint32_t sc = 3;
  CHECK(ev_subweapon_cost(0x1000, 0, 1551, &sc) && sc == 2 && gint(m, "sc_item") == 1551 && gint(m, "sc_cost") == 3,
        "subweapon_cost: 3 / 2 = 1.5 rounds half up to 2; the handler saw item and cost");
  sc = 4;
  CHECK(ev_subweapon_cost(0x1000, 0, 1551, &sc) && sc == 2 && gint(m, "sc_second") == 2,
        "subweapon_cost: 4 -> 2, the next handler sees the new cost");
  sc = 7;
  CHECK(!ev_subweapon_cost(0x1000, 0, 1552, &sc) && sc == 7, "subweapon_cost: a string answer is ignored");
  CHECK(!ev_subweapon_cost(0x1000, 0, 1553, &sc) && sc == 7, "subweapon_cost: NaN is ignored");
  CHECK(!ev_subweapon_cost(0x1000, 0, 1555, &sc) && sc == 7, "subweapon_cost: an answer beyond 1e9 is ignored");
  CHECK(!ev_subweapon_cost(0x1000, 0, 1556, &sc) && sc == 7, "subweapon_cost: answering the same cost is no change");
  sc = 70;
  CHECK(ev_subweapon_cost(0x1000, 0, 1554, &sc) && sc == 0, "subweapon_cost: a negative answer is 0 (a free throw)");
  CHECK(subcost_round(65535.4) == 65535 && subcost_round(70000) == 65535 && subcost_round(-3) == 0 &&
            subcost_round(2.5) == 3 && subcost_round(2.49) == 2 && subcost_round(NAN) == 0 && subcost_round(1e9) == 65535,
        "subweapon_cost: the final value is floor(x + 0.5) within 0-65535");
  // attack: added element names (unknown ones ignored)
  uint32_t add = 0;
  CHECK(ev_attack(0x1000, 0x8000, &add) && add == (0x100 | 0x800), "attack: add_elements by names");
  double ak = 0;
  CHECK(ev_attack(0x1000, 0x8000, &add, &ak) && std::fabs(ak - 0.5 * 0.63) < 1e-12,
        "attack: scale multiplies down the chain (0.5 x 0.63; -1 ignored)");
  CHECK(ev_attack_scaled(100, 0.63) == 63 && ev_attack_scaled(150, 0.01) == 1 && ev_attack_scaled(0, 2) == 0 &&
            ev_attack_scaled(10, 1) == 10 && ev_attack_scaled(7, 2.5) == 17,
        "attack: floor(damage x scale), at least 1; 0 stays");
  bool acancel = true;
  CHECK(ev_attack(0x1000, 0x8000, &add, &ak, &acancel) && !acancel, "attack: no cancel without one");
  int before = (int)gint(m, "attacks");
  luaL_dostring(m->lua->L, "cancel_next = true");
  CHECK(ev_attack(0x1000, 0x8000, &add, &ak, &acancel) && acancel && (int)gint(m, "attacks") == before,
        "attack: cancel = true is answered and stops the chain (the later handlers don't run)");
  luaL_dostring(m->lua->L, "cancel_next = false");
  CHECK(ev_attack(0x1000, 0x8000, &add, &ak, &acancel) && !acancel && (int)gint(m, "attacks") == before + 1,
        "attack: the next call decides again");
  // mastery: the answer replaces the points (floored, 0-99999), the next handler sees it; game kind -> cast kind
  int32_t pts = 10;
  CHECK(ev_mastery(0x1000, 1, 5, &pts) && pts == 12 && gint(m, "m_kind") == 2 && gint(m, "m_index") == 5 &&
            gint(m, "m_second") == 12,
        "mastery: points x 1.2 floored, subweapon = cast kind 2, the next handler sees 12");
  pts = 10;
  CHECK(ev_mastery(0x1000, 7, 7, &pts) && pts == 0 && gint(m, "m_kind") == 8, "mastery: a negative answer is 0 (beast 8)");
  pts = 10;
  CHECK(!ev_mastery(0x1000, 3, 8, &pts) && pts == 10 && gint(m, "m_kind") == 6, "mastery: no answer, no change (glyph 6)");
  pts = 10;
  CHECK(!ev_mastery(0x1000, 2, 5, &pts) && pts == 10, "mastery: a kind the game's mastery never takes: no event");
  // hit: queued, delivered at the frame point with both handles
  ev_obj_hit(0x6000, K_ENEMY, 0x1000, K_PLAYER, 25.0f, 0x40);
  ev_obj_hit(0, K_NONE, 0x1000, K_PLAYER, 3.0f, 0);
  CHECK(gint(m, "hits") == 0, "hit: queued");
  frame(1.0 / 60);
  lua_getglobal(m->lua->L, "hit_a");
  CHECK(gint(m, "hits") == 2 && lua_isnil(m->lua->L, -1) && gint(m, "hit_lost") == 3,
        "hit: delivered in order; an unknown attacker is nil");
  lua_pop(m->lua->L, 1);
  // no handler for an event: nothing runs (the fast path)
  CHECK(!ev_has(EV_ANIM) && ev_has(EV_HURT), "blocking: ev_has");
  // a busy lock: the handler misses, nothing changes
  m->mod.lock.owner.store(1);
  CHECK(!hurt(100, 0) && amt == 100, "hurt: a busy lock changes nothing");
  m->mod.lock.owner.store(0);
  reset();
}

static const char kLuaC[] = R"(
  casts, preloads, equips, anims, menus, second = 0, 0, 0, 0, 0, 0
  hod.on('cast', function(p, kind, index, level)
    casts = casts + 1 last_level = level
    if index == 3 then return 'refuse' elseif index == 4 then return 'handled' elseif index == 5 then error('boom') end
  end, {filter = {kind = 'glyph'}, miss = 'refuse'})
  hod.on('cast', function(p, kind, index) second = second + 1 if index == 7 then return 'handled' end end, {order = 10})
  hod.on('cast_preload', function(p, kind, index) preloads = preloads + 1 if index == 9 then return 'handled' end end,
    {filter = {kind = hod.cast_kinds.spell}})
  hod.on('equip', function(p, slot, item) equips = equips + 1 eq_slot = slot eq_item = item end)
  hod.on('anim', function(p, clip, frame, motion) anims = anims + 1 an_clip = clip an_frame = frame an_motion = motion end)
  hod.on('menu', function(screen, who) menus = menus + 1 menu_screen = screen menu_who = who end,
    {filter = {screen = 'equip'}})
  confirms = 0
  hod.on('menu', function(screen, who) confirms = confirms + 1 conf_who = who conf_screen = screen end,
    {filter = {screen = 'select-confirm'}})
  hod.on('draw_body', function(p, frame, pal)
    if frame == 1 then hod.body_override(p, {frame_map = {[1] = 5}, palette = 2})
    elseif frame == 2 then hod.body_override(p, {hide = true}) end
  end)
  draws_mine = 0
  bf_ok = pcall(hod.on, 'draw_body', function(p) draws_mine = draws_mine + 1 end, {filter = {player = true}}) and 1 or 0
  local _, e = pcall(hod.on, 'draw_body', print, {filter = {kind = 'x'}})
  bf_bad = tostring(e):find("filter key 'kind' is not one this event reads", 1, true) and 1 or 0
  bad1 = pcall(hod.on, 'cast', print, {miss = 'maybe'})
  bad2 = pcall(hod.on, 'hurt', print, {miss = 'refuse'})
  bad3 = pcall(hod.on, 'cast', print, {filter = {kind = 'sword'}})
  bad4 = pcall(hod.on, 'menu', print, {filter = {screen = 'nowhere'}})
  hod.on('stage_start', function()
    late_draw = pcall(hod.on, 'draw_body', print)
    late_miss = pcall(hod.on, 'cast', print, {miss = 'refuse'})
  end)
  equip_screen, kind_glyph = hod.menu_screens.equip, hod.cast_kinds.glyph
)";

static void test_skills() {
  std::string a = mod_dir("mc");
  write_text(a + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(a + "\\main.lua", kLuaC);
  CHECK(run("mc") == 1, "skills: the mod loads");
  LoadedMod* m = find("mc");
  if (!m || !m->lua) return;
  lua_State* L = m->lua->L;
  for (const char* g : {"bad1", "bad2", "bad3", "bad4"}) {
    lua_getglobal(L, g);
    CHECK(!lua_toboolean(L, -1), (std::string("skills: refused: ") + g).c_str());
    lua_pop(L, 1);
  }
  CHECK(gint(m, "kind_glyph") == 6 && gint(m, "equip_screen") == MS_EQUIP, "skills: hod.cast_kinds, hod.menu_screens");
  CHECK(ev_draw_body_wanted(), "draw_body: wanted (registered at load)");
  ev_stage_enter(); ev_stage_start();
  lua_getglobal(L, "late_draw");
  CHECK(!lua_toboolean(L, -1), "draw_body: refused in stage_start");
  lua_pop(L, 1);
  lua_getglobal(L, "late_miss");
  CHECK(!lua_toboolean(L, -1), "cast: miss= refused in stage_start");
  lua_pop(L, 1);
  // cast: the first non-native answer decides; a filtered handler only for its kind
  CHECK(ev_cast(0x1000, 0, 6, 1, 3) == CAST_NATIVE && gint(m, "casts") == 1 && gint(m, "last_level") == 3 &&
            gint(m, "second") == 1, "cast: native, both handlers ran, the level passed");
  CHECK(ev_cast(0x1000, 0, 6, 3, 1) == CAST_REFUSE && gint(m, "second") == 1, "cast: refuse stops the chain");
  CHECK(ev_cast(0x1000, 0, 6, 4, 1) == CAST_HANDLED, "cast: handled");
  CHECK(ev_cast(0x1000, 0, 2, 3, 1) == CAST_NATIVE && gint(m, "casts") == 3, "cast: the kind filter skips a subweapon");
  CHECK(ev_cast(0x1000, 0, 2, 7, 1) == CAST_HANDLED, "cast: a later handler's answer");
  // cast_preload
  CHECK(ev_cast_preload(0x1000, 0, 5, 9) && gint(m, "preloads") == 1, "cast_preload: handled");
  CHECK(!ev_cast_preload(0x1000, 0, 5, 1) && !ev_cast_preload(0x1000, 0, 6, 9) && gint(m, "preloads") == 2,
        "cast_preload: native; the kind filter");
  // equip / anim: changes after the update, the first reading a baseline
  PlayerReads rd = {};
  rd.has_equip = rd.has_anim = true;
  rd.equip[3] = 0x80D;
  rd.clip = 4, rd.anim_count = 10, rd.frame = 2, rd.motion = 7;
  ev_frame_mark();
  ev_player_update(1.0 / 60, 0x1000, 0, std::nanf(""), &rd);
  CHECK(gint(m, "equips") == 0 && gint(m, "anims") == 0, "equip/anim: the first reading is the baseline");
  rd.equip[3] = 0x80E, rd.equip[14] = 0x60F;
  rd.anim_count = 11, rd.frame = 3;
  ev_player_update(1.0 / 60, 0x1000, 0, std::nanf(""), &rd);
  CHECK(gint(m, "equips") == 2 && gint(m, "eq_slot") == 14 && gint(m, "eq_item") == 0x60F, "equip: one per changed slot");
  CHECK(gint(m, "anims") == 1 && gint(m, "an_clip") == 4 && gint(m, "an_frame") == 3 && gint(m, "an_motion") == 7,
        "anim: a frame change");
  ev_player_update(1.0 / 60, 0x1000, 0, std::nanf(""), &rd);
  CHECK(gint(m, "equips") == 2 && gint(m, "anims") == 1, "equip/anim: nothing changed, nothing fired");
  rd.clip = 5;
  ev_player_update(1.0 / 60, 0x1000, 0, std::nanf(""), &rd);
  CHECK(gint(m, "anims") == 2 && gint(m, "an_clip") == 5, "anim: a clip change");
  // draw_body (the player has a handle from its update)
  // (v0.7 A: the handler is a notification at the player's drain; it sets the override the next draw reads)
  int32_t fr = 1, pal = 0;
  bool hide = false;
  CHECK(!ev_draw_body(0x1000, &fr, &pal, &hide) && fr == 1, "draw_body: no override yet, the handler queued");
  ev_player_update(1.0 / 60, 0x1000, 0, std::nanf(""), &rd);
  CHECK(ev_draw_body(0x1000, &fr, &pal, &hide) && fr == 5 && pal == 2 && !hide, "draw_body: frame and palette");
  CHECK(gint(m, "bf_ok") == 1 && gint(m, "draws_mine") == 1 && gint(m, "bf_bad") == 1,
        "draw_body: a player filter is taken (host Nathan's character filter, runner 18) and runs; other keys refused");
  fr = 2;
  ev_draw_body(0x1000, &fr, &pal, &hide);
  ev_player_update(1.0 / 60, 0x1000, 0, std::nanf(""), &rd);
  fr = 2, hide = false;
  CHECK(ev_draw_body(0x1000, &fr, &pal, &hide) && hide, "draw_body: hide");
  fr = 1, pal = 0, hide = false;
  CHECK(!ev_draw_body(0x9000, &fr, &pal, &hide) && fr == 1, "draw_body: an unknown object draws natively");
  // menu: by screen
  ev_menu(MS_SELECT, -1);
  ev_menu(MS_EQUIP, -1);
  lua_getglobal(L, "menu_who");
  CHECK(gint(m, "menus") == 1 && gint(m, "menu_screen") == MS_EQUIP && lua_isnil(L, -1), "menu: the screen filter");
  lua_pop(L, 1);
  ev_menu(MS_SELECT, 13);
  ev_menu(MS_SELECT_CONFIRM, 13);
  CHECK(gint(m, "menus") == 1 && gint(m, "confirms") == 1 && gint(m, "conf_who") == 13 &&
        gint(m, "conf_screen") == MS_SELECT_CONFIRM && menu_screen_of("select-confirm") == MS_SELECT_CONFIRM,
        "menu: select-confirm, once, with the confirmed character");
  ev_menu(MS_EQUIP, 6);   // (v0.37: the equipment screen passes the character being equipped)
  lua_getglobal(L, "menu_who");
  CHECK(gint(m, "menus") == 2 && gint(m, "menu_screen") == MS_EQUIP && lua_isinteger(L, -1) && lua_tointeger(L, -1) == 6,
        "menu: the equipment screen's character id");
  lua_pop(L, 1);
  ev_stage_end();
  reset();
}

static const char kLuaU[] = R"(
  before, after, mine, order_ok, last = 0, 0, 0, true, ''
  hod.on('before_update', function(p, dt) before = before + 1 last = 'b' bdt = dt end)
  hod.on('after_update', function(p, dt)
    after = after + 1
    if last ~= 'b' then order_ok = false end
    last = 'a'
    if not first then first = p end
  end)
  hod.on('frame', function(p) if last ~= 'a' then order_ok = false end last = 'f' end, {filter = {player = true}})
  hod.on('stage_start', function()
    if first then hod.on('after_update', function() mine = mine + 1 end, {filter = {player = first}}) end
  end)
  bad = pcall(hod.on, 'before_update', print, {filter = {kind = 'enemy'}})
)";

static void test_update_around() {
  std::string a = mod_dir("mu");
  write_text(a + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(a + "\\main.lua", kLuaU);
  CHECK(run("mu") == 1, "update: the mod loads");
  LoadedMod* m = find("mu");
  if (!m || !m->lua) return;
  lua_getglobal(m->lua->L, "bad");
  CHECK(!lua_toboolean(m->lua->L, -1), "update: filter kind refused");
  lua_pop(m->lua->L, 1);
  ev_stage_enter(); ev_stage_start();
  auto upd = [](uint32_t g, int32_t i, double dt) {
    ev_before_update(dt, g, i);
    ev_player_update(dt, g, i);
  };
  ev_frame_mark();
  upd(0x1000, 0, 0.5);
  upd(0x2000, 1, 1.0 / 60);
  CHECK(gint(m, "before") == 2 && gint(m, "after") == 2, "update: before and after once per player update");
  lua_getglobal(m->lua->L, "bdt");
  CHECK(lua_tonumber(m->lua->L, -1) == 1.0 / 60, "update: dt passed");
  lua_pop(m->lua->L, 1);
  lua_getglobal(m->lua->L, "order_ok");
  CHECK(lua_toboolean(m->lua->L, -1), "update: before, then after, then the player's own frame");
  lua_pop(m->lua->L, 1);
  ev_before_update(10.0, 0x1000, 0);   // (dt clamped like the frame's)
  lua_getglobal(m->lua->L, "bdt");
  CHECK(lua_tonumber(m->lua->L, -1) == 0.25, "update: dt clamped to 0.25");
  lua_pop(m->lua->L, 1);
  ev_player_update(1.0 / 60, 0x1000, 0);
  ev_stage_end();
  ev_stage_enter(); ev_stage_start();
  ev_frame_mark();
  upd(0x1000, 0, 1.0 / 60);
  upd(0x2000, 1, 1.0 / 60);
  CHECK(gint(m, "mine") == 0, "update: a last-stage handle filter matches nothing");
  reset();
}

// A cast handler that fails: its declared miss is the answer (the error then turns the mod off)
static void test_cast_miss() {
  std::string a = mod_dir("mc3");
  write_text(a + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(a + "\\main.lua", "hod.on('cast', function() error('boom') end, {miss = 'refuse', filter = {kind = 6}})\n");
  CHECK(run("mc3") == 1, "cast miss: the mod loads");
  ev_stage_enter(); ev_stage_start();
  LoadedMod* m = find("mc3");
  if (!m || !m->lua) return;
  m->mod.lock.owner.store(1);   // (another worker holds the mod's lock: the chain gets its declared miss, lock-free)
  uint8_t busy_glyph = ev_cast(0x1000, 0, 6, 5, 1), busy_sub = ev_cast(0x1000, 0, 2, 5, 1);
  m->mod.lock.owner.store(0);
  CHECK(busy_glyph == CAST_REFUSE && busy_sub == CAST_NATIVE, "cast: a busy mod gives its declared miss (by its filter)");
  CHECK(ev_cast(0x1000, 0, 6, 5, 1) == CAST_REFUSE, "cast: an error gives the declared miss");
  ChainEntry e = {0, 0, 0, -1, 0, CAST_REFUSE, 6, -1};
  CastState st = {2, 5, 1, 1, CAST_NATIVE, false};
  cast_miss(&st, e);
  CHECK(st.answer == CAST_NATIVE, "cast: a miss never answers a cast its filter doesn't match");
  st.kind = 6;
  cast_miss(&st, e);
  CHECK(st.answer == CAST_REFUSE, "cast: ... and does for one it matches");
  ev_stage_end();
  reset();
}

// WebAssembly handlers of the item-5 events: cast's i32 answer, the player as a WASM handle, the notifications
static void test_wasm_skills() {
  std::string b = mod_dir("mw");
  FILE* f = fopen("out\\evmod.wasm", "rb");
  std::vector<uint8_t> w(65536);
  size_t n = f ? fread(w.data(), 1, w.size(), f) : 0;
  if (f) fclose(f);
  write_file(b + "\\ev.wasm", w.data(), n);
  write_text(b + "\\behaviour.txt", "api 1\nwasm ev\n");
  CHECK(run("mw") == 1, "wasm skills: the mod loads");
  LoadedMod* m = find("mw");
  if (!m || !m->nwasm) return;
  m->mod.loading = true;   // (as if in hod_init)
  CHECK(wi(m, "bad_cast_on") == INT32_MIN && logged("a cast handler must be i(iiii)"), "wasm skills: cast's signature checked");
  reset();
  run("mw");
  m = find("mw");
  if (!m || !m->nwasm) return;
  m->mod.loading = true;
  CHECK(wi(m, "skills_on") == 6, "wasm skills: six registrations");
  m->mod.loading = false;
  CHECK(ev_has(EV_CAST) && ev_has(EV_MENU) && !ev_has(EV_HURT), "wasm skills: ev_has sees WASM handlers");
  ev_stage_enter(); ev_stage_start();
  CHECK(ev_cast(0x1000, 0, 6, 3, 1) == CAST_REFUSE && ev_cast(0x1000, 0, 6, 4, 1) == CAST_HANDLED &&
            ev_cast(0x1000, 0, 6, 1, 1) == CAST_NATIVE && wi(m, "casts") == 3,
        "wasm skills: cast answers refuse / handled / native");
  uint64_t h = obj_find(0x1000);
  CHECK(h && wi(m, "cast_player") == wasm_handle(h) && wasm_handle(h) != 0, "wasm skills: the player as a WASM handle");
  CHECK(ev_cast_preload(0x1000, 0, 5, 9) && !ev_cast_preload(0x1000, 0, 5, 1), "wasm skills: cast_preload");
  PlayerReads rd = {};
  rd.has_equip = rd.has_anim = true;
  ev_frame_mark();
  ev_before_update(1.0 / 60, 0x1000, 0);
  ev_player_update(1.0 / 60, 0x1000, 0, std::nanf(""), &rd);
  rd.equip[2] = 0x80D, rd.anim_count = 1;
  ev_player_update(1.0 / 60, 0x1000, 0, std::nanf(""), &rd);
  CHECK(wi(m, "befores") == 1 && wi(m, "equips") == 1 && wi(m, "equip_item") == 0x80D && wi(m, "anims") == 1,
        "wasm skills: before_update, equip, anim");
  ev_menu(MS_EQUIP, -1);
  CHECK(wi(m, "menus") == 1 && wi(m, "menu_screen") == MS_EQUIP, "wasm skills: menu");
  ev_stage_end();
  reset();
}


// item_use / pickup (ITEM_EVENTS_RE.md Â§5): answers, result= / miss=, the filter, an added item row's default refuse
static const char kLuaItems[] = R"(
  uses, picks, last_how, last_x, src_nil = 0, 0, nil, nil, nil
  hod.on('item_use', function(p, kind, index, how)
    uses = uses + 1
    last_how = how
    if index == 5 then return 'handled' end
    if index == 6 then return 'refuse' end
    if index == 8 then error('boom8') end
    return nil   -- (its result=: handled)
  end, {filter = {kind = 'consumable'}, result = 'handled'})
  hod.on('item_use', function() btn_only = (btn_only or 0) + 1 end, {filter = {how = 'button', index = 11}})
  hod.on('pickup', function(p, kind, index, x, y, src)
    picks = picks + 1
    last_x = x
    src_nil = src == nil
    if index == 3 then return 'refuse' end
    return 'native'
  end, {filter = {kind = 13}})
  kinds_ok = hod.item_kinds.consumable == 13 and hod.item_kinds.money == 1
  bad1 = pcall(hod.on, 'item_use', print, {result = 'maybe'})
  bad2 = pcall(hod.on, 'pickup', print, {filter = {how = 'button'}})
  bad3 = pcall(hod.on, 'item_use', print, {filter = {how = 'eat'}})
  bad4 = pcall(hod.on, 'hurt', print, {result = 'refuse'})
  bad5 = pcall(hod.on, 'pickup', print, {filter = {kind = 'sword'}})
  hod.on('stage_start', function() late = pcall(hod.on, 'pickup', print, {miss = 'refuse'}) end)
)";

static void test_items() {
  std::string a = mod_dir("mi"), b2 = mod_dir("mj");
  write_text(a + "\\behaviour.txt", "api 1\nlua main\nitem 13 70\n");
  write_text(a + "\\main.lua", kLuaItems);
  write_text(b2 + "\\behaviour.txt", "api 1\nlua main\nitem 13 71\n");
  write_text(b2 + "\\main.lua", "x = 1\n");
  CHECK(run("mi,mj") == 2, "items: both mods load");
  CHECK(g_wants_items.load() && g_item_rows.size() == 2 && item_row_owner(13, 71) == 1 && item_row_owner(13, 5) < 0,
        "items: the item rows and the boot flag");
  LoadedMod* m = find("mi");
  if (!m || !m->lua) return;
  lua_State* L = m->lua->L;
  for (const char* g : {"bad1", "bad2", "bad3", "bad4", "bad5"}) {
    lua_getglobal(L, g);
    CHECK(!lua_toboolean(L, -1), (std::string("items: refused: ") + g).c_str());
    lua_pop(L, 1);
  }
  lua_getglobal(L, "kinds_ok");
  CHECK(lua_toboolean(L, -1), "items: hod.item_kinds");
  lua_pop(L, 1);
  ev_stage_enter(); ev_stage_start();
  lua_getglobal(L, "late");
  CHECK(!lua_toboolean(L, -1), "items: miss= refused in stage_start");
  lua_pop(L, 1);
  CHECK(ev_item_use(0x1000, 0, 13, 5, true) == CAST_HANDLED && gint(m, "uses") == 1, "item_use: handled");
  lua_getglobal(L, "last_how");
  CHECK(lua_type(L, -1) == LUA_TSTRING && !strcmp(lua_tostring(L, -1), "button"), "item_use: how = button");
  lua_pop(L, 1);
  CHECK(ev_item_use(0x1000, 0, 13, 6, false) == CAST_REFUSE, "item_use: refuse");
  lua_getglobal(L, "last_how");
  CHECK(lua_type(L, -1) == LUA_TSTRING && !strcmp(lua_tostring(L, -1), "pickup"), "item_use: how = pickup");
  lua_pop(L, 1);
  CHECK(ev_item_use(0x1000, 0, 13, 7, true) == CAST_HANDLED, "item_use: no answer gives result=");
  CHECK(ev_item_use(0x1000, 0, 14, 7, true) == CAST_NATIVE && gint(m, "uses") == 3, "item_use: the kind filter");
  CHECK(ev_item_use(0x1000, 0, 13, 71, true) == CAST_HANDLED, "item_use: another mod's answer beats a row's default");
  ev_item_use(0x1000, 0, 13, 11, false);
  CHECK(gint(m, "btn_only") == 0, "item_use: the how filter skips a pickup");
  // pickup
  CHECK(ev_pickup(0x1000, 0, 13, 3, 10.5, 20, 0) == CAST_REFUSE && gint(m, "picks") == 1, "pickup: refuse");
  lua_getglobal(L, "last_x");
  lua_getglobal(L, "src_nil");
  CHECK(lua_tonumber(L, -2) == 10.5 && lua_toboolean(L, -1), "pickup: x passed, src nil");
  lua_pop(L, 2);
  CHECK(ev_pickup(0x1000, 0, 13, 4, 0, 0, 0) == CAST_NATIVE, "pickup: native");
  CHECK(ev_pickup(0x1000, 0, 13, 70, 0, 0, 0) == CAST_NATIVE, "pickup: an own row answered native by its mod");
  CHECK(ev_pickup(0x1000, 0, 13, 71, 0, 0, 0) == CAST_REFUSE, "pickup: a row its mod didn't answer is refused");
  CHECK(ev_pickup(0x1000, 0, 9, 71, 0, 0, 0) == CAST_NATIVE, "pickup: the row is by type and index");
  // a busy lock: the declared miss (result= handled), by the filter's kind
  m->mod.lock.owner.store(1);
  uint8_t busy13 = ev_item_use(0x1000, 0, 13, 9, true), busy14 = ev_item_use(0x1000, 0, 14, 9, true);
  m->mod.lock.owner.store(0);
  CHECK(busy13 == CAST_HANDLED && busy14 == CAST_NATIVE, "item_use: a busy mod gives its declared miss (by its filter)");
  CHECK(ev_item_use(0x1000, 0, 13, 8, true) == CAST_HANDLED, "item_use: an error gives the declared miss");
  ev_stage_end();
  reset();
  CHECK(ev_item_use(0x1000, 0, 13, 71, true) == CAST_NATIVE, "items: no mods, native");
}

// hod.voice_language (bh_sound.h): the tags a mod sets while it loads, their lookup (the tag, without trailing digits,
// "*"), a "game" row shielding a tag from "*", a later call replacing, the refusals; the voice-name parser
static const char kLuaVoice[] = R"(
  ok1 = hod.voice_language("SOMA", "ja") and 1 or 0
  hod.voice_language("SOM", "ja")
  hod.voice_language("ALC", "ja")
  hod.voice_language("ALC", "en")
  hod.voice_language("C13", "game")
  hod.voice_language("*", "ja")
  bad_tag = pcall(hod.voice_language, "SO_MA", "ja") and 1 or 0
  bad_lang = pcall(hod.voice_language, "SOMA", "fr") and 1 or 0
  too_long = pcall(hod.voice_language, "ABCDEFGHIJKLMNOP", "ja") and 1 or 0
  late = -1
  hod.on('frame', function() late = pcall(hod.voice_language, "X", "ja") and 1 or 0 end)
)";
static int vl(const char* tag) { return voice_lang_of(tag, strlen(tag)); }
static bool vtag(const char* s, int pre, size_t n) {
  int p = 0;
  size_t k = 0;
  return voice_name_tag(s, &p, &k) && p == pre && k == n;
}
static void test_voice_language() {
  std::string d = mod_dir("mv");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", kLuaVoice);
  CHECK(!g_vlang_on.load() && vl("SOMA") == -1, "voice: nothing set before a mod asks");
  CHECK(run("mv") == 1, "voice: the mod loads");
  LoadedMod* m = find("mv");
  if (!m || !m->lua) return;
  CHECK(gint(m, "ok1") == 1 && g_vlang_on.load(), "voice: a tag set while loading");
  CHECK(gint(m, "bad_tag") == 0 && gint(m, "bad_lang") == 0 && gint(m, "too_long") == 0,
        "voice: a bad tag, a bad language and a 16-character tag are refused");
  CHECK(vl("SOMA") == 1 && vl("SOM") == 1, "voice: the bank's and the cues' tags");
  CHECK(vl("SOM4") == 1 && vl("SOM46") == 1, "voice: a tag not set is tried without its trailing digits");
  CHECK(vl("ALC") == 0 && vl("ALC6") == 0, "voice: a later call replaces an earlier one");
  CHECK(vl("C13") == -1, "voice: \"game\" set for a tag keeps it from \"*\"");
  CHECK(vl("C131") == -1 && vl("C136") == -1 && vl("C1") == 1,
        "voice: a host seat's cue with the player's number (VX_C131_ATK1) is that seat's");
  CHECK(vl("DEATH") == 1 && vl("MAJO") == 1 && vl("C12") == 1, "voice: \"*\" for every tag not set");
  CHECK(g_nvtags.load() == 4, "voice: one row per tag");
  CHECK(voice_lang_of("C131", 4, false) == 1 && voice_lang_of("C13", 3, false) == -1,
        "voice: seat 131's tag on Character Select is not seat 13's (no player's number after it)");
  {   // (any number of tags: one per mod character and language)
    Mod& vm = m->mod;
    const bool was = vm.loading;
    vm.loading = true;
    const char* why = nullptr;
    bool all = true;
    char t[16];
    for (int i = 0; i < 1000; i++) {
      int tn = snprintf(t, sizeof t, "Q%08XQ", i);
      all = voice_language_set(vm, t, (size_t)tn, i & 1, &why) && all;
    }
    vm.loading = was;
    for (int i = 0; i < 1000; i++) {
      int tn = snprintf(t, sizeof t, "Q%08XQ", i);
      all = all && voice_lang_of(t, (size_t)tn) == (i & 1);
    }
    CHECK(all && !why && g_nvtags.load() == 1004 && vl("SOMA") == 1 && vl("ALC") == 0, "voice: 1000 more tags, each its own language");
  }
  frame(0.016, 1);
  CHECK(gint(m, "late") == 0, "voice: refused once the mod has loaded");
  CHECK(vtag("VX_SOMA", 3, 4) && vtag("VXJ_SOM_ATK1", 4, 3) && vtag("VX_SOMA.xsb", 3, 4) &&
            vtag("VX_C13_SELECT", 3, 3) && vtag("VXJ_ENEMY_B_imp_090", 4, 5),
        "voice: the tag of a bank, a cue, a file name");
  int p = 0;
  size_t k = 0;
  CHECK(!voice_name_tag("SE_SOMA", &p, &k) && !voice_name_tag("VXA_SOMA", &p, &k) && !voice_name_tag("VX_", &p, &k) &&
            !voice_name_tag("VX__X", &p, &k) && !voice_name_tag("VX_ABCDEFGHIJKLMNOP_X", &p, &k) &&
            !voice_name_tag("V", &p, &k),
        "voice: not voice names");
  g_vtags.store(nullptr), g_nvtags.store(0), g_vlang_others.store(-1), g_vlang_on.store(false);   // (the next tests start without a choice)
  reset();
}

#include "test_bh_events_answers.inc"

// Reload without restarting the game (bh_reload.h): reload.txt's requests at a stage start and at a global frame, the
// record kept, the runtimes and data loaded again, the refusals, a failed reload leaving the mod off with its slots
// still holding closed structs, and a fixed one turning it on again
static void reload_ask(const char* lines) {
  // (a new write time each time: the engine reads the file when its time or size changed)
  static int bump = 0;
  std::string p = g_root + "\\behaviour\\reload.txt";
  write_text(p, lines);
  HANDLE h = CreateFileA(p.c_str(), FILE_WRITE_ATTRIBUTES, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr, OPEN_EXISTING, 0,
                         nullptr);
  if (h != INVALID_HANDLE_VALUE) {
    FILETIME ft;
    GetSystemTimeAsFileTime(&ft);
    ULARGE_INTEGER u = {{ft.dwLowDateTime, ft.dwHighDateTime}};
    u.QuadPart += (ULONGLONG)(++bump) * 10000000ull;
    ft.dwLowDateTime = u.LowPart, ft.dwHighDateTime = u.HighPart;
    SetFileTime(h, nullptr, nullptr, &ft);
    CloseHandle(h);
  }
}
static void next_stage() {
  ev_stage_end();
  ev_stage_enter(); ev_stage_start();
}
#ifdef HOD_FORK_HOST
// A mod with shots by name (T-recomp-fork-enemy-slots step 6.3): its declarations, and so the places its WebAssembly shot
// values hold, stay through a reload; one that changes a preload line is refused
static void test_reload_shots() {
  const std::string d = mod_dir("rs"), kLines = "api 1\ndebug 1\nlua main\nenemy a module dll/enemy/dll_rs.dll beside\npreload a shot s\n"
                                                "preload a 11 1\npreload a 11 2\npreload a 11 3\npreload a 11 4\n"
                                                "shot s module dll/shot/dllshotrs.dll beside\n";
  write_text(d + "\\behaviour.txt", kLines);
  write_text(d + "\\main.lua", "v = 1");
  CHECK(run("rs") == 1 && g_nenemy_decls == 2 && g_nenemy_preloads == 5, "reload shots: the mod loads, five preload lines");
  LoadedMod* m = find("rs");
  if (!m || g_nenemy_decls != 2) return;
  const EnemyDecl e0 = g_enemy_decls[0], e1 = g_enemy_decls[1];
  auto same = [&] {
    return g_nenemy_decls == 2 && g_nenemy_preloads == 5 && !memcmp(&e0, &g_enemy_decls[0], sizeof e0) && !memcmp(&e1, &g_enemy_decls[1], sizeof e1) &&
           enemy_preload(e0, 0).shot == 1 && enemy_preload(e0, 4).id == 4;
  };
  ev_stage_enter(); ev_stage_start();
  write_text(d + "\\main.lua", "v = 2");
  reload_ask("rs 1 stage\n");
  g_log.clear();
  next_stage();
  CHECK(logged("rs: reload 1: done") && gint(m, "v") == 2 && same(), "reload shots: the same lines: done, the declarations stay");
  write_text(d + "\\behaviour.txt", kLines + "preload a 11 5\n");
  reload_ask("rs 2 stage\n");
  g_log.clear();
  next_stage();
  CHECK(logged("rs: reload 2: refused") && logged("its enemies and shots") && gint(m, "v") == 2 && same(),
        "reload shots: a preload line more: refused, nothing changes");
  ev_stage_end();
}
#endif
static void test_reload() {
  std::string a = mod_dir("rl"), b = mod_dir("rw"), c = mod_dir("rn");
  DeleteFileA((g_root + "\\behaviour\\reload.txt").c_str());
  const char* kMan = "api 1\ndebug 1\nlua main\ndata cfg\n";
  write_text(a + "\\behaviour.txt", kMan);
  write_text(a + "\\cfg.json", "{\"n\": 1}");
  const char* kV1 = "v = 1 n = hod.data('cfg').n starts = 0 frames = 0 ticked = 0\n"
                    "hod.on('stage_start', function() starts = starts + 1 end)\n"
                    "hod.on('frame', function() frames = frames + 1 end)\n"
                    "hod.every(1/60, function() ticked = ticked + 1 end)\n"
                    "hod.shared.set('k', 1)\n";
  write_text(a + "\\main.lua", kV1);
  FILE* f = fopen("out\\evmod.wasm", "rb");
  std::vector<uint8_t> w(65536);
  size_t n = f ? fread(w.data(), 1, w.size(), f) : 0;
  if (f) fclose(f);
  write_file(b + "\\ev.wasm", w.data(), n);
  write_text(b + "\\behaviour.txt", "api 1\ndebug 1\nwasm ev\n");
  write_text(c + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(c + "\\main.lua", "x = 1");
  std::string e = mod_dir("rf");   // (a WASM mod that fails at the start: reloaded once fixed)
  write_text(e + "\\behaviour.txt", "api 1\ndebug 1\nwasm ev\n");
  write_file(e + "\\ev.wasm", "\0asm\1\0\0\0\xff", 9);
  CHECK(run("rl,rw,rn,rf") == 3, "reload: three of the four mods load");
  LoadedMod* rl = find("rl");
  LoadedMod* rw = find("rw");
  LoadedMod* rn = find("rn");
  if (!rl || !rw || !rn || !rl->lua || rw->nwasm != 1) return;
  CHECK(rl->manifest && rl->manifest_len == strlen(kMan) && rl->declared, "reload: the start's behaviour.txt is kept");
  ev_stage_enter(); ev_stage_start();
  frame(1.0 / 60);
  CHECK(gint(rl, "v") == 1 && gint(rl, "n") == 1 && gint(rl, "frames") == 1, "reload: version 1 runs");
  CHECK(wi(rw, "frames") == 1 && wi(rw, "starts") == 1, "reload: the WASM mod runs");
  LuaMod* old_lua = rl->lua;
  WasmMod* old_wasm = rw->wasm[0];
  Mod* rec = &rl->mod;

  // a stage-start request: scripts and data again, the record kept
  write_text(a + "\\main.lua", std::string(kV1) + "v = 2\n");
  write_text(a + "\\cfg.json", "{\"n\": 5}");
  reload_ask("rl 7 stage\nrw 7 stage\nrn 7 stage\nnobody 7 stage\n");
  frame(1.0 / 60);   // (not now: "stage" requests wait for the stage start)
  CHECK(gint(rl, "v") == 1 && !logged("rl: reload 7"), "reload: a stage request waits for the stage start");
  g_log.clear();
  next_stage();
  CHECK(logged("rl: reload 7: done at the stage start (Lua yes, 0 WebAssembly, 1 data; reload 1 of this start)"),
        "reload: done line (Lua)");
  CHECK(logged("rw: reload 7: done at the stage start (Lua no, 1 WebAssembly, 0 data"), "reload: done line (WASM)");
  CHECK(logged("rn: reload 7: refused: only for a mod in debug mode"), "reload: refused without debug mode");
  CHECK(find("rl") == rl && &rl->mod == rec && !rl->mod.off.load() && rl->reloads == 1, "reload: the record stays, on");
  CHECK(rl->lua != old_lua && rw->wasm[0] != old_wasm, "reload: new runtimes");
  CHECK(old_lua->L == nullptr && old_lua->nhandlers == 0 && old_wasm->rt == nullptr && old_wasm->nhandlers == 0,
        "reload: the old runtimes closed in place (their structs wait in the graves)");
  CHECK(g_graves != nullptr, "reload: graves kept");
  CHECK(gint(rl, "v") == 2 && gint(rl, "n") == 5 && gint(rl, "starts") == 1 && gint(rl, "frames") == 0,
        "reload: the new scripts and data, stage_start ran once in the new state");
  CHECK(wi(rw, "starts") == 1 && wi(rw, "frames") == 0, "reload: the new WASM instance got stage_start");
  CHECK(rl->mod.nhandlers == 2 && rw->mod.nhandlers == rw->wasm[0]->nhandlers, "reload: handler counts start again");
  frame(1.0 / 60);
  CHECK(gint(rl, "frames") == 1 && wi(rw, "frames") == 1 && gint(rl, "ticked") == 1, "reload: frames, ticks, timers run");
  // the same request number again: nothing
  g_log.clear();
  reload_ask("rl 7 stage\nrw 7 stage\n");
  next_stage();
  CHECK(!logged("reload 7"), "reload: a request is done once");

  // a syntax error, a broken module and bad JSON: refused by the pre-check (spec v0.70), the running version untouched
  LuaMod* keep_lua = rl->lua;
  WasmMod* keep_wasm = rw->wasm[0];
  write_text(a + "\\main.lua", "this is not Lua");
  write_file(b + "\\ev.wasm", "\0asm\1\0\0\0\xff", 9);
  reload_ask("rl 8 stage\nrw 8 stage\n");
  g_log.clear();
  next_stage();
  CHECK(logged("rl: reload 8: refused: main.lua does not compile: main:1:") && !rl->mod.off.load() &&
            rl->lua == keep_lua && gint(rl, "v") == 2 && gint(rl, "starts") == 3,
        "reload: a syntax error is refused, the old version runs on (its globals too)");
  CHECK(logged("rw: reload 8: refused: ev.wasm: ") && !rw->mod.off.load() && rw->wasm[0] == keep_wasm &&
            wi(rw, "starts") == 3,
        "reload: a broken module is refused, the old one runs on");
  CHECK(rl->mod.stop_note_until && strstr(rl->mod.stop_note, "rl: reload 8 refused: main.lua does not compile"),
        "reload: the refusal on the stop-overlay line");
  write_text(a + "\\main.lua", kV1);
  write_text(a + "\\cfg.json", "{\"n\": ");
  reload_ask("rl 16 stage\n");
  g_log.clear();
  next_stage();
  CHECK(logged("rl: reload 16: refused: cfg.json: ") && !rl->mod.off.load() && rl->lua == keep_lua &&
            gint(rl, "n") == 5,
        "reload: bad JSON is refused, the old data stays");
  write_text(a + "\\cfg.json", "{\"n\": 5}");

  // an error while the new version starts, with no last good copy: off, its slots keep closed structs; a fixed
  // script turns it on again
  src_free(rl->src_good);
  rl->src_good = nullptr;
  write_text(a + "\\main.lua", "error('boom')");
  reload_ask("rl 17 stage\n");
  g_log.clear();
  next_stage();
  CHECK(logged("rl: reload 17: failed: a Lua script failed at load") && rl->mod.off.load(), "reload: a failed load: off");
  CHECK(rl->lua && !rl->lua->L && !rl->lua->nhandlers, "reload: a failed load leaves a closed Lua struct, never null");
  frame(1.0 / 60);
  next_stage();
  CHECK(rl->mod.off.load(), "reload: an off mod runs nothing (no crash)");
  write_text(a + "\\main.lua", kV1);
  write_file(b + "\\ev.wasm", w.data(), n);
  reload_ask("rl 9 stage\nrw 9 stage\n");
  next_stage();
  CHECK(!rl->mod.off.load() && !rw->mod.off.load() && gint(rl, "v") == 1 && wi(rw, "starts") == 1 && rl->src_good,
        "reload: a fixed script turns the mod on again (and is the last good version)");

  // a changed behaviour.txt: refused, the running scripts stay
  write_text(a + "\\behaviour.txt", "api 1\ndebug 1\nlua main\ndata cfg\ndata more\n");
  write_text(a + "\\more.json", "1");
  reload_ask("rl 10 stage\n");
  g_log.clear();
  next_stage();
  CHECK(logged("rl: reload 10: refused: behaviour.txt changed (its data files): that needs a new start") &&
            !rl->mod.off.load() && gint(rl, "starts") == 2,
        "reload: a changed manifest is refused, the old scripts run on");
  write_text(a + "\\behaviour.txt", kMan);

  // a game hook the start did not install (the word search): the mod goes off, the flag back
  CHECK(!g_wants_strikes.load(), "reload: no strike hooks at this start");
  write_text(a + "\\main.lua", std::string(kV1) + "local s = hod.strike\n");
  reload_ask("rl 11 stage\n");
  g_log.clear();
  next_stage();
  CHECK(logged("rl: reload 11: failed: it now uses hod.strike, whose game hooks are installed only at a start") &&
            logged("the last good version runs again") && !rl->mod.off.load() && !g_wants_strikes.load() &&
            gint(rl, "v") == 1,
        "reload: a new hook need fails, the last good version runs again");
  // a sprite path the start did not have (the proxy sizes its art table once, at boot): refused the same way
  write_text(a + "\\main.lua", std::string(kV1) + "hod.sprite('data/opd/test/p_reloadnew.opd')\n");
  reload_ask("rl 14 stage\n");
  g_log.clear();
  next_stage();
  CHECK(logged("rl: reload 14: failed: it now uses hod.sprite with a sprite path the start did not have") &&
            !rl->mod.off.load() && gint(rl, "v") == 1,
        "reload: a new sprite fails, the last good version runs again");

  // "now": at the next global frame (the file looked at every 30 frames); a busy lock waits for a later frame
  write_text(a + "\\main.lua", std::string(kV1) + "v = 3\n");
  reload_ask("rl 12 now\n");
  rl->mod.lock.owner.store(1);
  g_log.clear();
  for (int i = 0; i < 31; i++) frame(1.0 / 60);
  CHECK(rl->reload_want == RW_NOW && !logged("rl: reload 12"), "reload now: a busy lock waits");
  rl->mod.lock.owner.store(0);
  frame(1.0 / 60);
  CHECK(logged("rl: reload 12: done now") && !rl->mod.off.load() && gint(rl, "v") == 3, "reload now: done in a frame");

  // online: refused
  g_net_role.store(2);
  reload_ask("rl 13 stage\n");
  g_log.clear();
  next_stage();
  g_net_role.store(0);
  CHECK(logged("rl: reload 13: refused: not while playing online") && !rl->mod.off.load(), "reload: refused online");

  // a WASM mod that failed at the start: fixed, then reloaded (its slots were empty at the start)
  LoadedMod* rf = find("rf");
  CHECK(rf && rf->mod.off.load() && rf->nwasm == 0, "reload: rf failed at the start");
  write_file(e + "\\ev.wasm", w.data(), n);
  reload_ask("rf 15 stage\n");
  g_log.clear();
  next_stage();
  CHECK(rf && logged("rf: reload 15: done") && !rf->mod.off.load() && rf->nwasm == 1 && wi(rf, "starts") == 1,
        "reload: a mod that failed at the start loads once fixed");
  reset();
  CHECK(g_graves == nullptr, "reload: the graves freed at the reset");
  DeleteFileA((g_root + "\\behaviour\\reload.txt").c_str());
}

// Hot reload (spec v0.70): on_unload / on_reload carry state, a failed start rolls back to the last good version with
// its store changes undone, on_unload's errors, and 100 reloads leaving nothing behind
static const char kHotUuid[] = "0123456789abcdef0123456789abcdef";
static std::string hot_src(int v, const char* extra = "") {
  char head[96];
  snprintf(head, sizeof head, "v = %d\n", v);
  return std::string(head) +
         "count = 0 got = nil reloaded = 0 ticks = 0\n"
         "hod.on('frame', function() count = count + 1 if not stored then stored = hod.store.set('saved', 42) end end)\n"
         "hod.every(1/60, function() ticks = ticks + 1 end)\n"
         "function on_unload() return {count = count, nested = {a = {1, 2, 3}, s = 'x', f = 1.5}, flag = true, "
         "[7] = 'seven'} end\n"
         "function on_reload(old) got = old if old then count = old.count end reloaded = reloaded + 1 end\n" +
         extra;
}
static bool lua_true(LoadedMod* m, const char* expr) {
  std::string code = std::string("return ") + expr;
  lua_State* L = m->lua->L;
  if (luaL_dostring(L, code.c_str()) != LUA_OK) {
    printf("  (%s)\n", lua_tostring(L, -1));
    lua_pop(L, 1);
    return false;
  }
  bool r = lua_toboolean(L, -1);
  lua_pop(L, 1);
  return r;
}
static int live_timers(const Mod& m) {
  int n = 0;
  for (int i = 0; i < m.timers.cap; i++) n += m.timers.t[i].id != 0 && !m.timers.t[i].dead;
  return n;
}
static void test_hot_reload() {
  std::string a = mod_dir("hr");
  DeleteFileA((g_root + "\\behaviour\\reload.txt").c_str());
  write_text(a + "\\behaviour.txt", std::string("api 1\ndebug 1\nuuid ") + kHotUuid + "\nlua main\n");
  write_text(a + "\\main.lua", hot_src(1));
  CHECK(run("hr") == 1, "hot: the mod loads");
  LoadedMod* hr = find("hr");
  CHECK(hr && hr->lua && hr->mod.store, "hot: Lua state and store made");
  if (!hr || !hr->lua || !hr->mod.store) return;
  int ok0 = g_ok;
  CHECK(hr->src_good && hr->src_good->n == 1 && !strcmp(hr->src_good->f[0].ext, "lua"),
        "hot: the start keeps a last good copy (Debug mod)");
  // (the store as if loaded and its event delivered: writes are kept)
  auto saved_store = g_store;
  g_store.on = true;
  g_store.late_off = false;
  g_store.lock_state = 1;
  ModStore* st = hr->mod.store;
  st->loaded = st->ready = true;
  st->status = SS_OK;
  ev_stage_enter(); ev_stage_start();
  for (int i = 0; i < 3; i++) frame(1.0 / 60);
  CHECK(gint(hr, "count") == 3 && smap_find(st->live, "saved", 5) >= 0, "hot: version 1 runs and saves");

  // a change shows; on_unload's table carries into on_reload
  write_text(a + "\\main.lua", hot_src(2));
  reload_ask("hr 1 stage\n");
  g_log.clear();
  next_stage();
  CHECK(logged("hr: reload 1: done") && gint(hr, "v") == 2 && gint(hr, "reloaded") == 1 && gint(hr, "count") == 3,
        "hot: the new version runs, on_reload got the count");
  CHECK(lua_true(hr, "got.nested.a[3] == 3 and got.nested.s == 'x' and got.nested.f == 1.5 and got.flag == true "
                     "and got[7] == 'seven' and math.type(got.count) == 'integer'"),
        "hot: nested tables, numbers, strings, booleans and integer keys carry over");
  CHECK(hr->mod.store == st && smap_find(st->live, "saved", 5) >= 0, "hot: the store and its values stay");
  CHECK(strstr(hr->mod.stop_note, "hr: reload 1 done") != nullptr, "hot: done on the stop-overlay line");

  // an error in the new top level: the last good version (2) starts again with the carried state
  frame(1.0 / 60);   // (count 4)
  write_text(a + "\\main.lua", hot_src(3, "error('top level boom')\n"));
  reload_ask("hr 2 stage\n");
  g_log.clear();
  next_stage();
  CHECK(logged("hr: reload 2: failed: a Lua script failed at load") && logged("the last good version runs again") &&
            !hr->mod.off.load() && gint(hr, "v") == 2 && gint(hr, "count") == 4 && gint(hr, "reloaded") == 1,
        "hot: a top-level error rolls back to the last good version, state carried");
  CHECK(strstr(hr->mod.stop_note, "hr: reload 2 failed, old version runs") != nullptr,
        "hot: the failure on the stop-overlay line");
  frame(1.0 / 60);
  CHECK(gint(hr, "count") == 5, "hot: the rolled-back version handles frames");

  // an error in on_reload after a store write: rolled back, the write undone
  write_text(a + "\\main.lua",
             hot_src(4, "function on_reload(old) hod.store.set('bad', 1) error('on_reload boom') end\n"));
  reload_ask("hr 3 stage\n");
  g_log.clear();
  next_stage();
  CHECK(logged("hr: reload 3: failed: on_reload failed: ") && logged("on_reload boom") && !hr->mod.off.load() &&
            gint(hr, "v") == 2 && gint(hr, "count") == 5,
        "hot: an on_reload error rolls back");
  CHECK(smap_find(st->live, "bad", 3) < 0 && smap_find(st->live, "saved", 5) >= 0,
        "hot: the failed version's store write is undone, the saved value kept");

  // a store write by a version refused after it loaded (a game hook the start didn't install): undone too
  write_text(a + "\\main.lua", hot_src(9, "hod.store.set('bad2', 1)\nlocal s = hod.strike\n"));
  reload_ask("hr 9 stage\n");
  g_log.clear();
  next_stage();
  CHECK(logged("hr: reload 9: failed: it now uses hod.strike") && !hr->mod.off.load() && gint(hr, "v") == 2 &&
            smap_find(st->live, "bad2", 4) < 0,
        "hot: a version refused after loading keeps none of its store writes");

  // on_unload returning what can't carry (a function, a cycle) or failing: old_state nil, the reload goes on
  write_text(a + "\\main.lua", hot_src(5, "function on_unload() return {f = print} end\n"));
  reload_ask("hr 4 stage\n");
  next_stage();
  write_text(a + "\\main.lua", hot_src(6, "function on_unload() local t = {} t.t = t return t end\n"));
  reload_ask("hr 5 stage\n");
  g_log.clear();
  next_stage();
  CHECK(logged("hr: reload 5: on_unload: a function (only nil, booleans, numbers, strings and tables carry over)") &&
            logged("hr: reload 5: done") && gint(hr, "v") == 6 && lua_true(hr, "got == nil"),
        "hot: a function in on_unload's result: old_state nil, reloaded");
  write_text(a + "\\main.lua", hot_src(7, "function on_unload() error('unload boom') end\n"));
  reload_ask("hr 6 stage\n");
  g_log.clear();
  next_stage();
  CHECK(logged("hr: reload 6: on_unload: a table that holds itself (a cycle)") && gint(hr, "v") == 7 &&
            lua_true(hr, "got == nil"),
        "hot: a cycle: old_state nil, reloaded");
  write_text(a + "\\main.lua", hot_src(8));
  reload_ask("hr 7 stage\n");
  g_log.clear();
  next_stage();
  CHECK(logged("hr: reload 7: on_unload: it failed: ") && logged("unload boom") && logged("hr: reload 7: done") &&
            !hr->mod.off.load() && gint(hr, "v") == 8,
        "hot: an error in on_unload: old_state nil, reloaded, the mod on");

  // 100 reloads: handlers, timers, handles, memory and graves stay bounded
  frame(1.0 / 60);
  int nh0 = hr->mod.nhandlers, tm0 = live_timers(hr->mod);
  size_t mem0 = 0;
  const uint64_t graves_t0 = now_ms();
  for (int i = 0; i < 100; i++) {
    write_text(a + "\\main.lua", hot_src(100 + i));
    char line[64];
    snprintf(line, sizeof line, "hr %d stage\n", 1000 + i);
    reload_ask(line);
    next_stage();
    frame(1.0 / 60);
    if (i == 9) mem0 = hr->mod.mem.total.load();
  }
  size_t mem1 = hr->mod.mem.total.load();
  int graves = 0;
  for (Grave* g = g_graves; g; g = g->next) graves++;
  CHECK(gint(hr, "v") == 199 && hr->reloads >= 100 && !hr->mod.off.load(), "hot: 100 reloads done");
  CHECK(hr->mod.nhandlers == nh0 && hr->lua->nhandlers == nh0 && live_timers(hr->mod) == tm0,
        "hot: no handler or timer piles up over 100 reloads");
  CHECK(handle_count(g_handles, hr->mod.index, -1, K_TIMER) <= 1, "hot: no handles pile up");
  CHECK(mem1 <= mem0 + 64 * 1024, "hot: the mod's memory count stays flat over 100 reloads");
  if (mem1 > mem0 + 64 * 1024) printf("  (memory %zu -> %zu)\n", mem0, mem1);
  const uint64_t graves_took = now_ms() - graves_t0;   // (a busy PC: past kGraveMs the first ones are freed already, as they should)
  CHECK((graves >= 100 || graves_took >= kGraveMs) && graves <= 120, "hot: one grave per reload (two per rollback), freed later");
  if (graves < 100 || graves > 120) printf("  (%d graves, 100 reloads took %llu ms)\n", graves, (unsigned long long)graves_took);
  graves_sweep(true);
  CHECK(g_graves == nullptr && gint(hr, "count") >= 1, "hot: the graves free, the mod still runs");
  CHECK(smap_find(st->live, "saved", 5) >= 0 && hr->mod.store == st, "hot: the saved value survives 100 reloads");

  // online: refused on any machine (host or client): the running scripts stay
  g_net_role.store(1);
  write_text(a + "\\main.lua", hot_src(300));
  reload_ask("hr 8 stage\n");
  g_log.clear();
  next_stage();
  g_net_role.store(0);
  CHECK(logged("hr: reload 8: refused: not while playing online") && gint(hr, "v") == 199, "hot: refused online (host)");
  int ran = g_ok - ok0;   // (an early return above would skip checks without failing one)
  CHECK(ran == 23, "hot: every check ran");
  if (ran != 23) printf("  (%d checks)\n", ran);
  g_store = saved_store;
  reset();
  DeleteFileA((g_root + "\\behaviour\\reload.txt").c_str());
}

// hod.debug.record (bh_record.h, follow-up B part 6): the steps of one player, the reads, the input answer, the caps
static bool rec_field(uint8_t*, uint32_t p, int field, double* out) {
  if (p != 0x1000 && p != 0x2000) return false;
  if (field == PF_HP) return *out = 100, true;
  if (field == PF_MP) return *out = 50, true;
  if (field == PF_LOCAL) return *out = p == 0x1000, true;
  if (field == PF_CHARACTER) return *out = 3, true;
  return false;
}
static const char kLuaRec[] = R"(
  ticks, rec_ok = 0, nil
  hod.on('input', function(p, held)
    local hp, mp = p.hp, hod.get(p, 'mp')
    if not rec_ok then
      bad_key = not pcall(hod.debug.record, {tick = 3})
      bad_event = not pcall(hod.debug.record, {events = {'jump'}})
      rec_ok = hod.debug.record{ticks = 3, events = {'input', 'frame', 'tick', 'hurt'}}
    end
    if held == 16 then return {buttons = 0} end
  end)
  hod.on('frame', function(p, d) local x = p.mp end, {filter = {player = true}})
  hod.on('tick', function() ticks = ticks + 1 end)
  hod.on('hurt', function(t, src, amt) if t.hp then return {amount = amt / 2} end end)
)";
static void test_record() {
  std::string a = mod_dir("rc"), b = mod_dir("rd"), w = mod_dir("rw2");
  write_text(a + "\\behaviour.txt", "api 1\ndebug 1\nlua main\n");
  write_text(a + "\\main.lua", kLuaRec);
  write_text(b + "\\behaviour.txt", "api 1\nlua main\n");   // (not in debug mode: a no-op)
  write_text(b + "\\main.lua", "hod.on('input', function(p) if r == nil then r = hod.debug.record{ticks = 5} end end)");
  FILE* f = fopen("out\\recmod.wasm", "rb");
  std::vector<uint8_t> wb(65536);
  size_t n = f ? fread(wb.data(), 1, wb.size(), f) : 0;
  if (f) fclose(f);
  write_file(w + "\\rec.wasm", wb.data(), n);
  write_text(w + "\\behaviour.txt", "api 1\ndebug 1\nwasm rec\n");
  CHECK(run("rc,rd,rw2") == 3, "record: the mods load");
  LoadedMod* rc = find("rc");
  LoadedMod* rd = find("rd");
  LoadedMod* rw = find("rw2");
  if (!rc || !rd || !rw || !rc->lua || rw->nwasm != 1) return;
  GameBridge saved = g_game;
  static uint8_t fake_base[16];
  g_game_base.store(fake_base);
  g_game.field = rec_field;
  ev_stage_enter(); ev_stage_start();
  uint32_t h, pr, rl;
  bool c;
  auto in = [&](uint32_t guest, uint32_t held) {
    h = held, pr = held, rl = 0, c = false;
    return ev_input(guest, guest == 0x1000 ? 0 : 1, &h, &pr, &rl, &c);
  };
  auto upd = [&]() {
    ev_frame_mark();
    ev_player_update(1.0 / 60, 0x1000, 0);
    ev_player_update(1.0 / 60, 0x2000, 1);
  };
  in(0x1000, 16);   // (starts the recordings: this input itself is not in them)
  lua_State* L = rc->lua->L;
  lua_getglobal(L, "rec_ok");
  lua_getglobal(L, "bad_key");
  lua_getglobal(L, "bad_event");
  CHECK(lua_toboolean(L, -3) && lua_toboolean(L, -2) && lua_toboolean(L, -1), "record: started; a bad key or event raises");
  lua_pop(L, 3);
  lua_getglobal(rd->lua->L, "r");
  CHECK(lua_type(rd->lua->L, -1) == LUA_TBOOLEAN && !lua_toboolean(rd->lua->L, -1), "record: off debug mode, false");
  lua_pop(rd->lua->L, 1);
  CHECK(wi(rw, "rec_ok") == 1, "record: WASM debug_record started");
  CHECK(logged("rc: [info] ") && logged(" p1 record 1: {\"begin\": 1, \"player\": 1, \"character\": 3, \"local\": true, "
                                         "\"ticks\": 3, \"events\": [\"frame\", \"tick\", \"input\", \"hurt\"]}"),
        "record: the begin line");
  upd();   // (update 0: the global frame and ticks, p1's frame)
  in(0x2000, 16);   // (the other player's input: not recorded)
  in(0x1000, 16);
  double amt = 30;
  uint32_t bits = 0;
  bool cancel = false;
  ev_hurt(0x1000, K_PLAYER, 0, K_NONE, &amt, &bits, &cancel);
  upd();   // (update 1)
  in(0x1000, 32);
  upd();   // (update 2: the third, the end)
  in(0x1000, 32);   // (after the end: not recorded)
  upd();
  CHECK(logged("record 1: {\"u\": 0, \"ev\": \"frame\", \"args\": [null, 0.016666666666666666]}"), "record: the global frame (no player)");
  CHECK(logged("record 1: {\"u\": 0, \"ev\": \"frame\", \"args\": [\"p\", 0.016666666666666666], \"reads\": {\"mp\": 50}}"),
        "record: p1's frame with its read");
  CHECK(logged("record 1: {\"u\": 1, \"ev\": \"input\", \"args\": [\"p\", 16, 16, 0], \"reads\": {\"hp\": 100, \"mp\": 50}, "
               "\"answer\": {\"held\": 0, \"pressed\": 0, \"released\": 0, \"consume\": false}}"),
        "record: the input with its reads and the game's answer");
  CHECK(logged("\"ev\": \"hurt\", \"args\": [\"p\", null, 30, 0, 0, null], \"reads\": {\"hp\": 100}, \"answer\": {\"amount\": 15, \"cancel\": false}}"),
        "record: the hurt with its answer");
  CHECK(logged("record 1: {\"u\": 2, \"ev\": \"input\", \"args\": [\"p\", 32, 32, 0]"), "record: update 2's input");
  CHECK(logged("record 1: {\"end\": \"ticks\", \"updates\": 3, "), "record: ends after 3 updates");
  CHECK(count_of("\"u\": 3") == 0 && count_of(" p2 record") == 0 && count_of("[\"h:player\"") == 0,
        "record: nothing after its end, nothing of the other player");
  CHECK(count_of("rw2: [info] ") >= 3 && logged("record 2: {\"u\": 1, \"ev\": \"input\", \"args\": [\"p\", 0, 0, 0], \"reads\": {\"hp\": 100}") &&
            logged("record 2: {\"end\": \"ticks\", \"updates\": 2, "),
        "record: WASM's recording (get_num reads), 2 updates");
  // the 256 KB cap: a long recording of many steps ends "bytes"
  g_log.clear();
  rc->mod.logged = 0;
  lua_pushnil(L);
  lua_setglobal(L, "rec_ok");
  in(0x1000, 1);
  uint64_t ph = 0;
  for (RecEntry& e : g_rec)
    if (e.mod == &rc->mod) ph = e.h, e.mask = ~0ull, e.ticks = 600;
  CHECK(ph != 0, "record: restarted");
  for (int i = 0; i < 2000 && count_of("\"end\": \"bytes\"") == 0; i++) {
    in(0x1000, 2);
    ev_hurt(0x1000, K_PLAYER, 0, K_NONE, &amt, &bits, &cancel);
    in(0x1000, 4);   // (a different step each time)
  }
  CHECK(logged("\"end\": \"bytes\""), "record: ends at 256 KB");
  // the stage's end ends a recording
  lua_pushnil(L);
  lua_setglobal(L, "rec_ok");
  in(0x1000, 1);
  g_log.clear();
  ev_stage_end();
  CHECK(logged("\"end\": \"stage\""), "record: the stage's end ends it");
  g_game = saved;
  g_game_base.store(nullptr);
  reset();
}

// hod.debug.fields / hooks / stats / mark / measure / net (bh_debugx.h, follow-up B part 7)
static bool dx_field(uint8_t*, uint32_t p, int field, double* out) {
  if (p != 0x1000 && p != 0x2000) return false;
  if (field == PF_HP) return *out = 100, true;
  if (field == PF_MP) return *out = 50, true;
  if (field == PF_LOCAL) return *out = p == 0x1000, true;
  if (field == PF_ALIVE) return *out = 1, true;
  if (field == PF_CHARACTER) return *out = 3, true;
  if (field == PF_NUMBER) return *out = p == 0x1000 ? 0 : 1, true;
  return false;
}
#ifdef HOD_FORK_HOST   // (a message goes on the side channel, no game call; a whole number is 9 bytes packed)
#define NET_CALLS(n) 0
#define NET_SIZE "9"
#else
#define NET_CALLS(n) (n)
#define NET_SIZE "2"
#endif
static int g_dx_spawn_events;
static bool dx_call(void*, uint8_t*, GameFn fn, const uint64_t* a, int n, const double*, uint64_t* r3, double* f1) {
  if (fn == GF_SPAWN_EVENT && n >= 8 && a[2] == 11 && a[3] == 1) {   // (the game sends a mod message to every machine)
    g_dx_spawn_events++;
    ev_net_seen((uint32_t)a[0], (uint32_t)a[1], (uint32_t)a[6], (uint32_t)a[7]);
    return true;
  }
  if (fn == GF_INT_TOTAL && f1) return *f1 = 33, true;
  if (r3) *r3 = 0;
  return false;
}
static bool g_dx_tu2 = false;   // (dx_hooks as features.h answers for a title-update base module, "player module")
static int dx_hooks(uint8_t*, int tmpl, int8_t* st, int n) {
  if (tmpl != charhost::template_index("charlotte") || n < 7) return 0;
  if (g_dx_tu2) {
    for (int i = 0; i < 7; i++) st[i] = i < 2 ? 1 : i < 6 ? -2 : -1;   // (TU2 ctor / TryHurt ok, 4 unchecked, none 7th)
    return 1;
  }
  for (int i = 0; i < 7; i++) st[i] = i == 2 ? 0 : 1;   // (no_floor missing)
  return 13;
}
static const char kLuaDx[] = R"(
  hod.debug.net(true)
  CPU_LOAD = hod.cpu_ms()
  hod.on('input', function(p, held, pressed)
    if pressed == 16 then
      F = hod.debug.fields(p)
      H = hod.debug.hooks('dllCharlotte.dll')
      H2 = hod.debug.hooks('host:nobody')
      B = hod.debug.hooks()
      bad_fields = not pcall(hod.debug.fields, 5)
      bad_mark = not pcall(hod.debug.mark, '')
      M0 = hod.debug.measure('m')
      C0 = hod.cpu_ms()
      MK = hod.debug.mark('m')
      local s = 0 for i = 1, 500 do s = s + i end
      MI, MC = hod.debug.measure('m')
      C1 = hod.cpu_ms()
      MAGAIN = hod.debug.measure('m')
      SENT = hod.net.send(p, 'ping', 42)
    elseif pressed == 32 then
      for i = 1, 17 do LASTMARK = hod.debug.mark('n' .. i) end
    elseif pressed == 64 then
      S = hod.debug.stats()
    end
  end)
  hod.on('input', function() end)
  hod.net.on('ping', function(sender, v) GOT = v GOT_FROM = sender.index end)
)";
static const char kLuaDy[] = R"(
  hod.on('input', function(p)
    N = hod.debug.net(true)
    MK = hod.debug.mark('a')
    MS = hod.debug.measure('a')
    F = hod.debug.fields(p)
    S = hod.debug.stats()
    CN = hod.cpu_ms()
  end)
)";
static std::string lua_eval_str(lua_State* L, const char* expr) {
  std::string code = std::string("return tostring(") + expr + ")";
  if (luaL_loadstring(L, code.c_str()) != LUA_OK || lua_pcall(L, 0, 1, 0) != LUA_OK) {
    std::string e = lua_tostring(L, -1) ? lua_tostring(L, -1) : "?";
    lua_pop(L, 1);
    return "ERR " + e;
  }
  std::string r = lua_tostring(L, -1) ? lua_tostring(L, -1) : "";
  lua_pop(L, 1);
  return r;
}
static std::string wasm_str(LoadedMod* m, const char* ptr_fn, int32_t n) {
  int32_t p = wi(m, ptr_fn);
  size_t sz = 0;
  uint8_t* mem = m3_GetMemory(m->wasm[0]->module, &sz, 0);
  if (!mem || p < 0 || n < 0 || (size_t)p + (size_t)n > sz) return "";
  return std::string((const char*)mem + p, (size_t)n);
}
static void test_debugx() {
  std::string a = mod_dir("dx"), b = mod_dir("dy"), w = mod_dir("dw");
  write_text(a + "\\behaviour.txt", "api 1\ndebug 1\nlua main\n");
  write_text(a + "\\main.lua", kLuaDx);
  write_text(b + "\\behaviour.txt", "api 1\nlua main\n");   // (not in debug mode)
  write_text(b + "\\main.lua", kLuaDy);
  FILE* f = fopen("out\\dbgmod.wasm", "rb");
  std::vector<uint8_t> wb(65536);
  size_t n = f ? fread(wb.data(), 1, wb.size(), f) : 0;
  if (f) fclose(f);
  CHECK(n > 0, "debugx: out\\dbgmod.wasm");
  write_file(w + "\\dbg.wasm", wb.data(), n);
  write_text(w + "\\behaviour.txt", "api 1\ndebug 1\nwasm dbg\n");
  CHECK(run("dx,dy,dw") == 3, "debugx: the mods load");
  LoadedMod* dx = find("dx");
  LoadedMod* dy = find("dy");
  LoadedMod* dw = find("dw");
  if (!dx || !dy || !dw || !dx->lua || !dy->lua || dw->nwasm != 1) return;
  GameBridge saved = g_game;
  static uint8_t fake_base[16];
  g_game_base.store(fake_base);
  g_game.field = dx_field;
  g_game.call = dx_call;
  g_game.hooks = dx_hooks;
  ev_stage_enter(); ev_stage_start();
  static int ctx_tag;
  uint32_t h, pr, rl;
  bool c;
  auto in = [&](uint32_t guest, uint32_t held) {
    GameScope scope(&ctx_tag, fake_base);   // (a game call's scope: int, net.send)
    h = held, pr = held, rl = 0, c = false;
    return ev_input(guest, guest == 0x1000 ? 0 : 1, &h, &pr, &rl, &c);
  };
  auto upd = [&]() {
    GameScope scope(&ctx_tag, fake_base);
    ev_frame_mark();
    ev_player_update(1.0 / 60, 0x1000, 0);
    ev_player_update(1.0 / 60, 0x2000, 1);
  };
  upd();
  in(0x1000, 16);
  lua_State* L = dx->lua->L;
  CHECK(lua_eval_str(L, "#F") == "47", "fields: 32 player fields (v0.60 con, mnd last; v0.75 body.anim) and equip.0-14");
  CHECK(lua_eval_str(L, "F[1].name .. '=' .. tostring(F[1].value) .. ' ' .. tostring(F[1].writable)") == "hp=100.0 false",
        "fields: hp first, its value, not writable");
  CHECK(lua_eval_str(L, "F[14].name .. '=' .. tostring(F[14].value)") == "int=33.0", "fields: int by the game's getter");
  CHECK(lua_eval_str(L, "F[31].name .. '=' .. tostring(F[31].value)") == "con=nil", "fields: con, a game call that fails: nil");
  CHECK(lua_eval_str(L, "F[33].name .. '=' .. tostring(F[33].value)") == "equip.0=nil", "fields: equip.0, unreadable: nil");
  CHECK(lua_eval_str(L, "H.base .. ' ' .. H.module .. ' ' .. #H.entries") == "host:charlotte seat 13 6",
        "hooks: Charlotte's module from its file name, the seat's clone, 6 entries (no slot_accept)");
  CHECK(lua_eval_str(L, "H.entries[1].name .. '=' .. H.entries[1].status .. ' ' .. H.entries[3].name .. '=' .. "
                        "H.entries[3].status") == "constructor=ok no_floor=missing",
        "hooks: found and missing entries");
  CHECK(lua_eval_str(L, "H2") == "nil" && lua_eval_str(L, "#B .. ' ' .. B[1]") == "12 host:simon",
        "hooks: an unknown base is nil; no base lists the 12");
  {   // (slot-17 game check 2026-12-05: a title-update base module's functions without a TU2 fingerprint)
    GameScope scope(&ctx_tag, fake_base);
    g_dx_tu2 = true;
    CHECK(lua_eval_str(L, "(function() local h = hod.debug.hooks('dllCharlotte.dll') local s = h.module .. ' ' .. "
                          "#h.entries for _, e in ipairs(h.entries) do s = s .. ' ' .. e.status end return s end)()") ==
              "player module 6 ok ok unchecked unchecked unchecked unchecked",
          "hooks: a title-update base module: constructor and try_hurt checked, the others unchecked (not missing)");
    g_dx_tu2 = false;
  }
  CHECK(lua_eval_str(L, "tostring(bad_fields) .. tostring(bad_mark)") == "truetrue", "fields / mark: bad arguments raise");
  CHECK(lua_eval_str(L, "M0") == "nil" && lua_eval_str(L, "MK") == "true" && lua_eval_str(L, "MAGAIN") == "nil",
        "measure: nil without a mark, nil after its pair");
  lua_getglobal(L, "MI");
  lua_Integer mi = lua_tointeger(L, -1);
  lua_pop(L, 1);
  CHECK(mi >= 1000 && mi < 20000, "measure: the loop's instructions");
  CHECK(lua_eval_str(L, "SENT") == "true" && g_dx_spawn_events == NET_CALLS(2), "net: sent (and the WASM mod's)");
  CHECK(logged("dx: [info] ") && logged(" net send: name=ping value=42 size=" NET_SIZE " from=p1: sent"), "net: the send's line");
  upd();   // (the message comes back: drained at the frame)
  CHECK(lua_eval_str(L, "GOT .. ' ' .. GOT_FROM") == "42 0", "net: the handler got it");
  CHECK(logged(" net recv: name=ping value=42 size=" NET_SIZE " from=p1 (local)"), "net: the receive's line");
  in(0x1000, 32);
  CHECK(lua_eval_str(L, "LASTMARK") == "false" && logged("dx: limit: hod.debug.mark: 16 names"), "mark: 16 names, then false");
  in(0x1000, 64);
  // (S was taken inside the first input handler of the third input: that entry and the second handler's aren't counted)
  luaL_dostring(L, "function ROW(n) for _, r in ipairs(S.handlers) do if r.name == n then return r end end end");
  CHECK(lua_eval_str(L, "ROW('input').runtime .. ' ' .. ROW('input').calls") == "lua 2", "stats: the input row");
  CHECK(lua_eval_str(L, "ROW('input').max > 1000 and ROW('input').total >= ROW('input').max and ROW('input').cpu_max >= 0 "
                        "and ROW('input').last > 0") == "true",
        "stats: instructions, CPU");
  CHECK(lua_eval_str(L, "ROW('input#2').calls") == "2", "stats: the second input handler's own row");
  printf("  stats rows:%s\n", lua_eval_str(L, "(function() local t = '' for _, r in ipairs(S.handlers) do t = t .. ' ' .. r.name "
                                              ".. '/' .. r.calls end return t end)()").c_str());
  CHECK(lua_eval_str(L, "S.limits.measures.used .. ' ' .. S.limits.handlers.used .. ' ' .. S.limits_hit[1]") == "16 3 measure",
        "stats: limits and the limit hit");
  CHECK(lua_eval_str(L, "S.memory.used > 0 and S.memory.cap == 16777216") == "true", "stats: memory");
  // not in debug mode: mark / measure / net no-ops; fields and stats work
  lua_State* L2 = dy->lua->L;
  CHECK(lua_eval_str(L2, "tostring(N) .. tostring(MK) .. tostring(MS)") == "falsefalsenil", "debug off: net, mark, measure no-ops");
  CHECK(lua_eval_str(L2, "#F .. ' ' .. type(S.handlers)") == "47 table", "debug off: fields and stats work");
  CHECK(lua_eval_str(L2, "tostring(CN)") == "nil", "v0.57 hod.cpu_ms: nil outside debug mode");
  CHECK(lua_eval_str(L, "tostring(type(C0) == 'number' and C0 >= 0 and C1 >= C0 and C1 < 1000) .. ' ' .. type(CPU_LOAD)") ==
            "true number",
        "v0.57 hod.cpu_ms: debug mode, a number that grows across a loop; the main chunk is an entry too");
  CHECK(wi(dw, "cpu_ok") == 1, "v0.57 WASM cpu_ms: debug mode, finite and growing");
  // WASM
  int32_t nf = wi(dw, "nfields");
  std::string fj = wasm_str(dw, "fields_ptr", nf);
  CHECK(nf > 0 && fj.rfind("[{\"name\":\"hp\",\"value\":100,\"writable\":false},", 0) == 0 && fj.back() == ']' &&
            fj.find("{\"name\":\"int\",\"value\":33,") != std::string::npos,
        "WASM debug_fields: the JSON list");
  CHECK(wi(dw, "nsmall") == nf, "WASM debug_fields: a small buffer gets the size");
  CHECK(wi(dw, "ngone") == 2, "WASM debug_fields: a handle whose object has gone: an empty list, no trap");
  std::string hj = wasm_str(dw, "hooks_ptr", wi(dw, "nhooks"));
  CHECK(hj == "{\"base\":\"host:charlotte\",\"module\":\"seat 13\",\"entries\":[{\"name\":\"constructor\",\"status\":\"ok\"},"
              "{\"name\":\"try_hurt\",\"status\":\"ok\"},{\"name\":\"no_floor\",\"status\":\"missing\"},{\"name\":\"martial_query\","
              "\"status\":\"ok\"},{\"name\":\"voice_silent\",\"status\":\"ok\"},{\"name\":\"start_motion\",\"status\":\"ok\"}]}",
        "WASM debug_hooks: the JSON");
  CHECK(wasm_str(dw, "bases_ptr", wi(dw, "nbases")).rfind("[\"host:simon\",", 0) == 0 && wi(dw, "nbad") == -1,
        "WASM debug_hooks: the bases; an unknown base -1");
  CHECK(wi(dw, "unmarked") == -1 && wi(dw, "marked") == 1 && wi(dw, "measured") >= 300, "WASM mark / measure");
  CHECK(wi(dw, "net") == 1 && wi(dw, "sent") == 1 && logged("dw: [info] ") && logged(" net send: name=pong value=7 size=" NET_SIZE " from=p1: sent"),
        "WASM debug_net and its send line");
  int32_t ns = wi(dw, "do_stats");
  std::string sj = wasm_str(dw, "stats_ptr", ns);
  CHECK(ns > 0 && sj.rfind("{\"memory\":{\"used\":", 0) == 0 && sj.find("{\"name\":\"input\",\"runtime\":\"wasm\",\"calls\":3,") != std::string::npos &&
            sj.back() == '}',
        "WASM debug_stats: the JSON");
  // the stage's end: measures and a stats line (debug mode only)
  g_log.clear();
  ev_stage_end();
  CHECK(logged("dx: measure m: n=1 instructions min/avg/max ") && logged("dx: stats: ") && logged("dw: measure loop: n=1 "),
        "stage end: the measures and stats lines");
  CHECK(count_of("dy: measure") == 0 && count_of("dy: stats:") == 0, "stage end: nothing off debug mode");
  g_game = saved;
  g_game_base.store(nullptr);
  reset();
}

#ifdef HOD_FORK_HOST
// hod.net between two mods whose ids have one hash (bh_loader.h net_tag_give): each has a number of its own and hears only its
// own messages; the other PC's records come with our numbers (online/game/modsync.h)
static uint32_t g_nt_tag, g_nt_sent;
static bool nt_call(void*, uint8_t*, GameFn fn, const uint64_t* a, int n, const double*, uint64_t* r3, double*) {
  if (r3) *r3 = 0;
  if (fn != GF_SPAWN_EVENT || n < 8) return false;
  g_nt_tag = (uint32_t)a[6];
  ev_net_seen((uint32_t)a[0], (uint32_t)a[1], (uint32_t)a[6], (uint32_t)a[7]);
  return true;
}
static void test_net_tags() {
  std::string one, two;
  std::vector<std::string> seen(0x8000);
  for (int i = 0; two.empty(); i++) {
    std::string id = "nt-" + std::to_string(i);
    std::string& s = seen[net_hash16(id.c_str(), id.size()) & 0x7FFF];
    if (s.empty()) s = id;
    else one = s, two = id;
  }
  const char* lua = "GOT = 0 N = 0\n"
                    "hod.on('input', function(p, held) if held == VAL then SENT = hod.net.send(p, 'ping', held) end end)\n"
                    "hod.net.on('ping', function(s, v) GOT = v N = N + 1 end)\n";
  const std::string ids[2] = {one, two};
  for (int i = 0; i < 2; i++) {
    std::string d = mod_dir(ids[i].c_str());
    write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
    write_text(d + "\\main.lua", (i ? "VAL = 32\n" : "VAL = 16\n") + std::string(lua));
  }
  for (int order = 0; order < 2; order++) {
    CHECK(run((order ? two + "," + one : one + "," + two).c_str()) == 2, "net tags: both mods load");
    LoadedMod *a = find(one.c_str()), *b = find(two.c_str());
    if (!a || !b || !a->lua || !b->lua) return;
    LoadedMod* first = order ? b : a;
    uint32_t ta = net_mod_tag(a->mod), tb = net_mod_tag(b->mod);
    CHECK(net_id_tag(a->mod) == net_id_tag(b->mod) && ta != tb && (ta & 0x8000) && (tb & 0x8000), "net tags: two numbers");
    CHECK(net_mod_tag(first->mod) == net_id_tag(first->mod), "net tags: the first one's is its hash, as always");
    CHECK(logged("another mod's id has the same hash"), "net tags: the log says so");
    GameBridge saved = g_game;
    static uint8_t fake_base[16];
    static int ctx_tag;
    g_game_base.store(fake_base);
    g_game.field = dx_field;
    g_game.call = nt_call;
    g_net_sent = [](uint32_t tag) { g_nt_sent = tag; };
    g_net_data_send = [](uint32_t tag, const char*, size_t, const uint8_t*, size_t) { return g_nt_tag = tag, 0; };
    ev_stage_enter(); ev_stage_start();
    auto upd = [&]() {
      GameScope scope(&ctx_tag, fake_base);
      ev_frame_mark();
      ev_player_update(1.0 / 60, 0x1000, 0);
      ev_player_update(1.0 / 60, 0x2000, 1);
    };
    auto press = [&](uint32_t held) {
      {
        GameScope scope(&ctx_tag, fake_base);
        uint32_t h = held, pr = held, rl = 0;
        bool c = false;
        ev_input(0x1000, 0, &h, &pr, &rl, &c);
      }
      upd();
      upd();
    };
    upd();
    press(16);
    CHECK(g_nt_tag == ta && g_nt_sent == ta && gint(a, "GOT") == 16 && gint(b, "N") == 0, "net tags: the first mod's message");
    press(32);
    CHECK(g_nt_tag == tb && g_nt_sent == tb && gint(b, "GOT") == 32 && gint(a, "N") == 1, "net tags: the second mod's message");
    NvBytes data;
    nv_pack(data, nv_int(77));
    CHECK(ev_net_data(0x2000, tb, "ping", 4, std::move(data)), "net tags: (from the other PC's player)");
    upd();
    upd();
    CHECK(gint(b, "GOT") == 77 && gint(a, "N") == 1, "net tags: a remote message");
    g_net_sent = nullptr, g_net_data_send = nullptr;
    g_game = saved;
    g_game_base.store(nullptr);
    reset();
  }
}
#endif

int main() {
  setvbuf(stdout, nullptr, _IONBF, 0);
  thread_init();
  clock_calibrate();
  handles_init(g_handles, 1u << 16);
  test_events();
  test_wasm_on_rules();
  test_players();
  test_objects();
  test_wasm_objects();
  test_wasm_answers();
  test_wasm_parity_proof();
  test_hp();
  test_input();
  test_registry();
  test_blocking();
  test_update_around();
  test_skills();
  test_cast_miss();
  test_wasm_skills();
  test_items();
  test_voice_language();
  test_reload();
#ifdef HOD_FORK_HOST
  test_reload_shots();
#endif
  test_hot_reload();
  test_record();
  test_debugx();
#ifdef HOD_FORK_HOST
  test_net_tags();
#endif
  printf("%d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
