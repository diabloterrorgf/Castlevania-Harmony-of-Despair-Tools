// Tests of item 8 (bh_budget.h, the fail-closed undo in bh_events.h): the per-(mod, owner) frame budget (a mod that
// spends past it fails closed), the engine-wide frame cap (entries answer as declared, nobody is turned off), WASM gas
// accounting, and the undo of a mod that went off (its tables withdrawn but its added rows kept, its queues dropped,
// its handles released, its timers killed). Run from tools\hodproxy\tests\harness (opens out\defmod.wasm, writes
// out\budget_tmp).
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
static void sink(const char* line) {
  g_log += line;
  g_log += "\n";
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
static void ldo(LoadedMod* m, const char* code) {
  if (luaL_dostring(m->lua->L, code)) {
    printf("lua: %s\n", lua_tostring(m->lua->L, -1));
    lua_pop(m->lua->L, 1);
  }
}

// The live handles of a mod (every kind, every owner)
static int mod_handles(uint16_t mod, Kind only = K_NONE) {
  int n = 0;
  for (int k = K_PLAYER; k < K_MAX; k++)
    for (int o = -1; o < 16; o++)
      if (only == K_NONE || only == (Kind)k) n += handle_count(g_handles, mod, o, (Kind)k);
  return n;
}

static void test_unit() {
  ModBudget b;
  budget_init(b);
  budget_new_frame();
  CHECK(budget_charge(b, false, 600000, "frame") == BV_OK && budget_charge(b, false, 200000, "tick") == BV_WARN &&
            budget_charge(b, false, 100000, "tick") == BV_OK,
        "owner: a warning once past 75%");
  CHECK(budget_charge(b, false, 500000, "spawn") == BV_OVER, "owner: past 1,000,000 Lua instructions");
  CHECK(b.peak[kBudgetOwners - 1].pct == 140 && !strcmp(b.peak[kBudgetOwners - 1].what, "frame"),
        "peak: this stage's costliest frame and its costliest entry");
  budget_new_frame();
  CHECK(budget_charge(b, true, 3000000, "x") != BV_OVER && budget_charge(b, true, 1500000, "x") == BV_OVER,
        "owner: past 4,000,000 WASM ops");
  budget_new_frame();
  CHECK(budget_charge(b, false, 900000) != BV_OVER, "owner: a new frame starts again");
  OwnerScope s(3, 1, true);
  CHECK(budget_charge(b, false, 900000) != BV_OVER && budget_owner() == 3, "owner: another owner has its own budget");
  budget_new_frame();
  CHECK(budget_engine_ok(), "engine: a fresh frame");
  budget_engine_set(g_budget_frame.load(), kEngineFrameCost);
  uint32_t r0 = g_engine_refused.load();
  CHECK(!budget_engine_ok() && g_engine_refused.load() == r0 + 1, "engine: spent, refused and counted");
  budget_new_frame();
  CHECK(budget_engine_ok() && budget_engine_used(g_budget_frame.load()) == 0, "engine: reset at the next frame");
  // (the rollover: a charge of the new frame replaces the old total in one step; one of the old frame's is dropped)
  budget_engine_set(g_budget_frame.load() - 1, kEngineFrameCost * 3);
  budget_engine_add(g_budget_frame.load(), 10);
  CHECK(budget_engine_used(g_budget_frame.load()) == 10 && budget_engine_ok(), "engine: the rollover starts from 0");
  budget_engine_add(g_budget_frame.load() - 1, 500);
  CHECK(budget_engine_used(g_budget_frame.load()) == 10, "engine: a late charge of the last frame is dropped");
  budget_engine_add(g_budget_frame.load(), (int64_t)1 << 40);
  CHECK(budget_engine_used(g_budget_frame.load()) == 0xFFFFFFFFu && !budget_engine_ok(), "engine: the total saturates");
}

static const char kLuaBurn[] = R"(
  pf, gf, x = 0, 0, 0
  hod.on('frame', function(p) pf = pf + 1 for i = 1, 30000 do x = x + i end end, {filter = {player = true}})
)";
static const char kLuaCap[] = R"(
  gf = 0
  hod.on('frame', function() gf = gf + 1 end)
  hod.on('cast', function() return 'refuse' end)
)";
static const char kLuaUndo[] = R"(
  hod.claim_skill{kind = 6, index = 50}
  hod.on('before_update', function(p)
    if not made then
      made = true
      R = hod.damage_rule{target = p, cancel = true}
      M = hod.modifier{stat = 'mp_gain', add = 5}
      hod.body_override(p, {palette = 3})
      hod.every(1, function() end)
    end
    if boom then error('boom') end
  end)
)";

static void test_engine() {
  char cwd[MAX_PATH];
  GetCurrentDirectoryA(MAX_PATH, cwd);
  g_root = std::string(cwd) + "\\out\\budget_tmp";
  CreateDirectoryA(g_root.c_str(), nullptr);
  std::string a = mod_dir("bburn"), c = mod_dir("bcap"), u = mod_dir("bundo"), w = mod_dir("bw");
  write_text(a + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(a + "\\main.lua", kLuaBurn);
  write_text(c + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(c + "\\main.lua", kLuaCap);
  write_text(u + "\\behaviour.txt", "api 1\nrow 6 51\nlua main\n");
  write_text(u + "\\main.lua", kLuaUndo);
  FILE* f = fopen("out\\defmod.wasm", "rb");
  std::vector<uint8_t> wb(65536);
  size_t n = f ? fread(wb.data(), 1, wb.size(), f) : 0;
  if (f) fclose(f);
  CHECK(n > 0, "budget: out\\defmod.wasm");
  write_file(w + "\\bw.wasm", wb.data(), n);
  write_text(w + "\\behaviour.txt", "api 1\nwasm bw\n");
  CHECK(run("bburn,bcap,bundo,bw") == 4, "budget: four mods load");
  LoadedMod* mburn = find("bburn");
  LoadedMod* mcap = find("bcap");
  LoadedMod* mundo = find("bundo");
  LoadedMod* mw = find("bw");
  if (!mburn || !mcap || !mundo || !mw || !mburn->lua) return;
  ev_stage_start();

  // the per-(mod, owner) frame budget: ~120,000 instructions per handler, many updates of player 0 in one frame
  ev_frame_mark();
  for (int i = 0; i < 12 && !mburn->mod.off.load(); i++) ev_player_update(1.0 / 60, 0x1000, 0);
  CHECK(mburn->mod.off.load() && gint(mburn, "pf") >= 7 && gint(mburn, "pf") <= 10 &&
            logged("per-frame budget"),
        "owner: past 1,000,000 in one frame fails the mod closed");
  CHECK(logged("bburn: budget warning: owner=player 0 pct=") && logged("bburn: budget over: owner=player 0 pct=10") &&
            logged("top=frame"),
        "report: the warning and over lines (owner, share, costliest entry)");
  CHECK(!mcap->mod.off.load() && !mundo->mod.off.load(), "owner: the other mods run on");

  // WASM gas is counted per (mod, owner)
  int64_t ops = mw->mod.budget.use[kBudgetOwners - 1].wasm_ops;
  CHECK(ops > 0 && ops < 100000, "wasm: its global frame handler's ops counted");

  // the engine-wide cap: entries answer as declared, nobody is turned off
  ev_frame_mark();
  ev_player_update(1.0 / 60, 0x1000, 0);
  lua_Integer g0 = gint(mcap, "gf");
  ev_frame_mark();
  budget_engine_set(g_budget_frame.load(), kEngineFrameCost);
  ev_player_update(1.0 / 60, 0x1000, 0);
  CHECK(gint(mcap, "gf") == g0 && !mcap->mod.off.load(), "engine: past the cap, the frame handler is skipped");
  CHECK(ev_cast(0x1000, 0, 2, 3, 1) == CAST_NATIVE, "engine: a blocking event answers as declared");
  ev_frame_mark();
  ev_player_update(1.0 / 60, 0x1000, 0);
  CHECK(gint(mcap, "gf") == g0 + 1 && ev_cast(0x1000, 0, 2, 3, 1) == CAST_REFUSE, "engine: the next frame runs again");

  // the fail-closed undo
  ev_frame_mark();
  ev_before_update(1.0 / 60, 0x1000, 0);
  ev_player_update(1.0 / 60, 0x1000, 0);
  CHECK(mundo->mod.rules.damage.n == 1 && mundo->mod.rules.mods.n == 1 && mundo->mod.rules.body.n == 1 &&
            mundo->mod.rules.claims.n == 2,
        "undo: the mod's tables are set");
  CHECK(mod_handles(mundo->mod.index, K_RULE) == 1 && mod_handles(mundo->mod.index, K_MODIFIER) == 1,
        "undo: the mod holds rule handles");
  ldo(mundo, "boom = true");
  ev_before_update(1.0 / 60, 0x1000, 0);
  CHECK(mundo->mod.off.load(), "undo: the error turned it off");
  ev_frame_mark();
  ev_player_update(1.0 / 60, 0x1000, 0);   // (the global frame's drain point runs the undo)
  CHECK(mundo->mod.undone && logged("bundo: undone:"), "undo: run once at a drain point, logged");
  CHECK(mundo->mod.rules.damage.n == 0 && mundo->mod.rules.mods.n == 0 && mundo->mod.rules.body.n == 0 &&
            mundo->mod.rules.claims.n == 1 && mundo->mod.rules.claims.r[0].added_row,
        "undo: tables withdrawn, the added row kept");
  CHECK(ev_cast(0x1000, 0, 6, 51, 1) == CAST_REFUSE && ev_cast(0x1000, 0, 6, 50, 1) != CAST_HANDLED,
        "undo: the added row still refuses, the game-row claim is gone");
  int live = 0;
  for (int i = 0; i < mundo->mod.timers.cap; i++) live += mundo->mod.timers.t[i].kind != TK_FREE && !mundo->mod.timers.t[i].dead;
  CHECK(live == 0, "undo: its timers killed");
  CHECK(mod_handles(mundo->mod.index) == 0, "undo: its handles released");
  ev_stage_end();
  CHECK(logged("bburn: budget peak: owner=player 0 pct=10") && logged("lua=") && logged("/1000000 wasm=0/4000000 top=frame"),
        "report: the stage's peak per owner at stage_end");
  CHECK(logged("bw: budget peak: owner=global pct=0 lua=0/1000000 wasm="), "report: WASM peaks too");
  reset();
}

int main() {
  setvbuf(stdout, nullptr, _IONBF, 0);
  thread_init();
  clock_calibrate();
  handles_init(g_handles, 1u << 16);
  test_unit();
  test_engine();
  printf("%d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
