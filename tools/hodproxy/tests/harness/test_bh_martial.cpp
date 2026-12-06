// Tests of the martial-art launcher (v0.39; work/api_plans_1206/MARTIAL_LAUNCHER_PLAN.md): hod.cast_skill{kind =
// "martial_art"} and WASM cast_skill(p, 10, ...) check through the bridge's GF_MARTIAL op 0 and leave one request per
// player; martial_take (the input hook's step) places it with op 1. A mock game: player 0x1000 (number 0), this
// machine's; its character answers art 3 (command 1, cost 10) and art 5 (command 2, cost 40); art 7 is in its list but
// not usable; art 8 is in the list while the game has a request pending. The features.h side (behaviour_martial) is
// in test_bh_fields_golden.cpp. Run from tools\hodproxy\tests\harness (opens out\martialmod.wasm, writes out\martial_tmp).
#include <windows.h>
#include <cmath>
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
static void sint(LoadedMod* m, const char* name, lua_Integer v) {
  lua_pushinteger(m->lua->L, v);
  lua_setglobal(m->lua->L, name);
}

// --- the mock game ----------------------------------------------------------------------------------------------------
static uint8_t g_fake_base[16];
static int g_ctx_tag;
static double g_mp = 50, g_local = 1;
static bool g_pending;              // (ctrl+356 set by the game: a request already waits)
static int g_op0, g_op1, g_placed_art = -1;
static bool mk_field(uint8_t* base, uint32_t g, int f, double* out) {
  if (base != g_fake_base || g != 0x1000) return false;
  switch (f) {
    case PF_LOCAL: *out = g_local; return true;
    case PF_ALIVE: *out = 1; return true;
    case PF_NUMBER: *out = 0; return true;
    case PF_MP: *out = g_mp; return true;
    case PF_X: *out = 100; return true;
    case PF_Y: *out = 200; return true;
    default: return false;
  }
}
static int mk_players(uint8_t* base, uint32_t* out, int max) {
  if (base != g_fake_base || max < 1) return 0;
  out[0] = 0x1000;
  return 1;
}
// GF_MARTIAL as features.h behaviour_martial answers it
static bool mk_call(void* ctx, uint8_t* base, GameFn fn, const uint64_t* a, int n, const double*, uint64_t* r3,
                    double* f1) {
  if (fn != GF_MARTIAL || ctx != &g_ctx_tag || base != g_fake_base || n != 3 || a[0] != 0x1000) return false;
  int32_t art = (int32_t)(uint32_t)a[2], cmd = art == 3 ? 1 : art == 5 ? 2 : art == 7 || art == 8 ? 3 : -1;
  double cost = art == 3 ? 10 : art == 5 ? 40 : 0;
  int64_t found = cmd < 0 ? -2 : art == 7 ? -3 : (g_pending || art == 8) ? -4 : cmd;
  if (f1) *f1 = found >= 0 ? cost : 0;
  if (a[1] == 0) {
    g_op0++;
    *r3 = (uint64_t)found;
    return true;
  }
  g_op1++;
  if (found < 0) return *r3 = 0, true;
  g_pending = true, g_placed_art = art;
  *r3 = 1;
  return true;
}
static void mk_update() {   // (one frame: player 0's update with its handlers in a game scope)
  ev_frame_mark();
  GameScope s(&g_ctx_tag, g_fake_base);
  ev_player_update(1.0 / 60, 0x1000, 0);
}
static bool mk_take(uint32_t player = 0x1000) {   // (the input hook's step, in its game scope)
  GameScope s(&g_ctx_tag, g_fake_base);
  return martial_take(player, 0);
}
static void mk_reset() { g_mp = 50, g_local = 1, g_pending = false, g_op0 = g_op1 = 0, g_placed_art = -1; }
static void mk_bridge() {
  g_game = {};
  g_game.field = &mk_field;
  g_game.players = &mk_players;
  g_game.call = &mk_call;
}

// The Lua mod: on its update, asks for art `want` (twice when `twice` is 1), res/res2 = 1 true, 0 nil, 2 other
static const char kLua[] = R"(
  want, twice, res, res2, bad_level = -1, 0, -1, -1, 0
  hod.on('after_update', function(p)
    if want < 0 then return end
    local r = hod.cast_skill{player = p, kind = 'martial_art', index = want, level = 3, dir = -1}
    res = r == true and 1 or (r == nil and 0 or 2)
    if twice == 1 then
      local r2 = hod.cast_skill{player = p, kind = 10, index = want}
      res2 = r2 == true and 1 or (r2 == nil and 0 or 2)
    end
    want = -1
  end)
  bad_level = pcall(hod.cast_skill, {player = nil, kind = 'martial_art', index = 3}) and 1 or 0
)";
static int lua_ask(LoadedMod* m, int art, int twice = 0) {
  sint(m, "want", art), sint(m, "twice", twice), sint(m, "res", -1), sint(m, "res2", -1);
  mk_update();
  return (int)gint(m, "res");
}

static void test_lua() {
  mk_bridge();
  std::string a = mod_dir("ml");
  write_text(a + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(a + "\\main.lua", kLua);
  CHECK(run("ml") == 1, "lua: the mod loads");
  LoadedMod* m = find("ml");
  if (!m || !m->lua) {
    printf("%s", g_log.c_str());
    return;
  }
  CHECK(gint(m, "bad_level") == 0, "lua: no player is an error");
  ev_stage_start();
  mk_update();   // (the player's handle)

  mk_reset();
  CHECK(lua_ask(m, 3) == 1 && g_op0 == 1 && g_op1 == 0, "lua: art 3 -> true; checked (op 0), not placed yet");
  CHECK(mk_take() && g_op1 == 1 && g_placed_art == 3, "take: the input hook places art 3 (op 1)");
  CHECK(!mk_take() && g_op1 == 1, "take: once only");

  mk_reset();
  CHECK(lua_ask(m, 5, 1) == 1 && gint(m, "res2") == 0, "lua: a second call before the hook took the first -> nil");
  CHECK(mk_take() && g_placed_art == 5, "take: the first request is the one placed");

  mk_reset();
  CHECK(lua_ask(m, 9) == 0 && g_op1 == 0, "lua: an art the character has no command for -> nil");
  CHECK(lua_ask(m, 7) == 0, "lua: an art that isn't usable -> nil");
  CHECK(lua_ask(m, 8) == 0, "lua: a request already pending in the game -> nil");
  g_mp = 39;
  CHECK(lua_ask(m, 5) == 0, "lua: MP 39 under the cost 40 -> nil");
  g_mp = 40;
  CHECK(lua_ask(m, 5) == 1, "lua: MP 40 at the cost 40 -> true");
  CHECK(mk_take(), "take: placed");
  mk_reset();
  g_local = 0;
  CHECK(lua_ask(m, 3) == 0 && g_op0 == 0, "lua: a remote player -> nil, no game call");
  g_local = 1;
  CHECK(!mk_take() && g_op1 == 0, "take: nothing left by the refusals");

  // a request the input hook never takes: dropped after kMartialFrames frames, and at a stage's end
  mk_reset();
  CHECK(lua_ask(m, 3) == 1, "lua: art 3 requested");
  for (uint32_t i = 0; i < kMartialFrames + 1; i++) ev_frame_mark();
  CHECK(!mk_take() && g_op1 == 0, "take: a request older than kMartialFrames frames is dropped");
  CHECK(lua_ask(m, 3) == 1, "lua: a new request is taken after the stale one went");
  ev_stage_end();
  ev_stage_start();
  CHECK(!mk_take() && g_op1 == 0, "take: a request of the last stage is dropped");
  mk_reset();
  CHECK(lua_ask(m, 3) == 1 && !mk_take(0x2000) && g_op1 == 0, "take: another player object never takes it");
  CHECK(mk_take() && g_placed_art == 3, "take: ... the request stays for its own player");

  // the game refuses at placing time (the matcher's request came first): take answers false
  mk_reset();
  CHECK(lua_ask(m, 3) == 1, "lua: art 3 requested");
  g_pending = true;
  CHECK(!mk_take() && g_op1 == 1 && g_placed_art == -1, "take: the game's own pending request wins; nothing placed");
  // no game scope: nil
  mk_reset();
  sint(m, "want", 3);
  ev_frame_mark();
  ev_player_update(1.0 / 60, 0x1000, 0);   // (no GameScope: the game call can't be made)
  CHECK(gint(m, "res") == 0 && g_op0 == 0, "lua: no game scope -> nil");
}

static void test_wasm() {
  mk_bridge();
  std::string b = mod_dir("mw");
  FILE* f = fopen("out\\martialmod.wasm", "rb");
  std::vector<uint8_t> w(65536);
  size_t n = f ? fread(w.data(), 1, w.size(), f) : 0;
  if (f) fclose(f);
  CHECK(n > 0, "wasm: out\\martialmod.wasm");
  write_file(b + "\\mm.wasm", w.data(), n);
  write_text(b + "\\behaviour.txt", "api 1\nwasm mm\n");
  CHECK(run("mw") == 1, "wasm: the mod loads");
  LoadedMod* m = find("mw");
  if (!m || !m->nwasm) {
    printf("%s", g_log.c_str());
    return;
  }
  ev_stage_start();
  mk_update();   // (the player's handle)
  int32_t wh = wasm_handle(obj_find(0x1000));
  CHECK(wh != 0, "wasm: the player's handle");
  auto cast = [&](int32_t art) {
    GameScope s(&g_ctx_tag, g_fake_base);
    int32_t args[2] = {wh, art}, r = -99;
    const void* av[2] = {&args[0], &args[1]};
    IM3Function fn = nullptr;
    if (wm_call(m->wasm[0], "t_cast", 2, av, kWasmHandlerUnits, 200, &fn) != WCALL_OK) return -100;
    const void* rv[1] = {&r};
    wm_get_results(m->wasm[0], fn, 1, rv);
    return (int)r;
  };
  mk_reset();
  CHECK(cast(3) == 1 && !m->mod.off.load(), "wasm: kind 10, art 3 -> 1 (NaN x / y and dir 0 don't trap)");
  CHECK(mk_take() && g_placed_art == 3, "wasm: the input hook places it");
  mk_reset();
  CHECK(cast(9) == 0 && cast(7) == 0, "wasm: not this character's art, not usable -> 0");
  g_mp = 5;
  CHECK(cast(3) == 0, "wasm: too little MP -> 0");
  CHECK(!m->mod.off.load(), "wasm: the mod is still on");
}

int main() {
  setvbuf(stdout, nullptr, _IONBF, 0);
  thread_init();
  clock_calibrate();
  handles_init(g_handles, 1u << 16);
  char cwd[MAX_PATH];
  GetCurrentDirectoryA(MAX_PATH, cwd);
  g_root = std::string(cwd) + "\\out\\martial_tmp";
  CreateDirectoryA(g_root.c_str(), nullptr);
  test_lua();
  test_wasm();
  reset();
  g_game = {};
  printf("%d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
