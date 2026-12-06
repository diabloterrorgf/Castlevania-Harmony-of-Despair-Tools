// Tests of hod.hurt_self (spec "v0.46: hod.hurt_self"; work/api_plans_1206/HURT_SELF_PLAN.md §6.1): the Lua and WASM
// calls queue CO_HURT for the player's drain, which makes the bridge call GF_HURT_SELF (player, opts, elements; f1 the
// amount). The argument checks, the two forms (opts table, the earlier positional one), owner-only, the per-update cap
// and the loop guard. A mock game: player 0x1000 (number 0) is this machine's, 0x2000 (number 1) a remote copy. Its
// GF_HURT_SELF plays features.h's part: it sets the self-hurt mark, raises the hurt event as the incoming-damage hook
// does for a self-hurt (source and by = the player), lowers HP, and clears the mark. The features.h side
// (behaviour_hurt_self, behaviour_self_hp, the hurt hook's source) is in test_bh_fields_golden.cpp. Run from
// tools\hodproxy\tests\harness (opens out\hurtself.wasm, writes out\hurtself_tmp).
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
  for (int i = 0; i < g_nmods; i++) loaded_free(g_mods[i]);
  g_nmods = 0;
  g_log.clear();
  g_frame_no = 0;
  g_frame_done = 0;
  g_tick_acc = 0;
  g_wants_self_hurt = false;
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
static std::string gstr(LoadedMod* m, const char* name) {
  lua_getglobal(m->lua->L, name);
  std::string v = lua_type(m->lua->L, -1) == LUA_TSTRING ? lua_tostring(m->lua->L, -1) : "";
  lua_pop(m->lua->L, 1);
  return v;
}
static void sstr(LoadedMod* m, const char* name, const char* v) {
  lua_pushstring(m->lua->L, v);
  lua_setglobal(m->lua->L, name);
}

// --- the mock game ----------------------------------------------------------------------------------------------------
static uint8_t g_fake_base[16];
static int g_ctx_tag;
static double g_hp[2] = {100, 100};
struct HurtCall {
  uint32_t player, opts, elements;
  double amount;
  int n;
};
static std::vector<HurtCall> g_hurts;
static bool g_marked_in_call;   // (the mark named the player on this thread inside the call)
static bool mk_field(uint8_t* base, uint32_t g, int f, double* out) {
  if (base != g_fake_base || (g != 0x1000 && g != 0x2000)) return false;
  int i = g == 0x2000;
  switch (f) {
    case PF_LOCAL: *out = i ? 0 : 1; return true;
    case PF_ALIVE: *out = g_hp[i] > 0; return true;
    case PF_HP: *out = g_hp[i]; return true;
    case PF_HP_MAX: *out = 200; return true;
    case PF_NUMBER: *out = i; return true;
    case PF_HANDLE: *out = i ? 0x20006 : 0x10005; return true;
    case PF_X: *out = i ? 300 : 100; return true;
    case PF_Y: *out = 200; return true;
    case PF_FACING: *out = 1; return true;
    default: return false;
  }
}
static int mk_players(uint8_t* base, uint32_t* out, int max) {
  if (base != g_fake_base || max < 2) return 0;
  out[0] = 0x1000, out[1] = 0x2000;
  return 2;
}
// GF_HURT_SELF as features.h's behaviour_hurt_self makes it: the mark around the game's damage, whose hurt hook raises
// the hurt event with source = by = the player; the game lowers HP (whole numbers; at least 1 left unless lethal)
static bool mk_call(void* ctx, uint8_t* base, GameFn fn, const uint64_t* a, int n, const double* f1, uint64_t* r3,
                    double*) {
  if (fn != GF_HURT_SELF || ctx != &g_ctx_tag || base != g_fake_base || n != 3 || !f1) return false;
  uint32_t p = (uint32_t)a[0];
  g_hurts.push_back({p, (uint32_t)a[1], (uint32_t)a[2], *f1, n});
  g_self_hurt.player = p, g_self_hurt.lethal = ((uint32_t)a[1] & kHurtLethal) != 0;
  g_self_hurt.tid = GetCurrentThreadId();
  g_marked_in_call = self_hurt_on(p) && !self_hurt_on(p ^ 0x3000);
  double amount = *f1;
  uint32_t bits = (uint32_t)a[2];
  bool cancel = false;
  ev_hurt(p, K_PLAYER, p, K_PLAYER, &amount, &bits, &cancel, nullptr, p);
  int i = p == 0x2000;
  if (!cancel) {
    double left = g_hp[i] - std::floor(amount);
    g_hp[i] = g_self_hurt.lethal ? left : std::fmax(left, std::fmin(g_hp[i], 1));
  }
  g_self_hurt.tid = 0;
  g_self_hurt.player = 0, g_self_hurt.lethal = false;
  if (r3) *r3 = cancel ? (uint64_t)-1 : 0;
  return true;
}
static void mk_update() {   // (one frame: both players' updates, each in its game scope; the drain at its end)
  ev_frame_mark();
  for (uint32_t i = 0; i < 2; i++) {
    GameScope s(&g_ctx_tag, g_fake_base);
    ev_before_update(1.0 / 60, 0x1000 + 0x1000 * i, (int)i);
    ev_player_update(1.0 / 60, 0x1000 + 0x1000 * i, (int)i, (float)g_hp[i]);
  }
}
static void mk_bridge() {
  g_game = {};
  g_game.field = &mk_field;
  g_game.players = &mk_players;
  g_game.call = &mk_call;
}
static void mk_reset() {
  g_hp[0] = g_hp[1] = 100;
  g_hurts.clear();
  g_marked_in_call = false;
}

// The Lua mod: `want` (set by the test) names a case run on player 0's next update with p (and q, the remote player);
// its results go in r1..r6 ("true" / "false" / an error's text)
static const char kLua[] = R"(
local function show(f) local ok, v = pcall(f) return tostring(v) end
want, q = nil, nil
cases = {}
cases.c1 = function(p, q) return hod.hurt_self(p, 20) end
cases.c2 = function(p, q) return hod.hurt_self(p, 7.5, {reaction = false, elements = {'fire', 'holy'}}), hod.hurt_self(p, 9, {lethal = true, from = 'back', elements = 0x40}), hod.hurt_self(p, 1, {from = 'front'}) end
cases.c3 = function(p, q) return hod.hurt_self(p, 10, false), hod.hurt_self(p, 10, true, true), hod.hurt_self(p, 10, nil, true) end
cases.c4 = function(p, q) return show(function() return hod.hurt_self(p, 0.5) end), show(function() return hod.hurt_self(p, 2e6) end), show(function() return hod.hurt_self(p, 'x') end), show(function() return hod.hurt_self(nil, 5) end), show(function() return hod.hurt_self(p, 5, {reaction = false, lethal = true}) end), show(function() return hod.hurt_self(p, 5, false, true) end) end
cases.c5 = function(p, q) return show(function() return hod.hurt_self(p, 5, {elements = {'poison'}}) end), show(function() return hod.hurt_self(p, 5, {elements = 0x4000}) end), show(function() return hod.hurt_self(p, 5, {elements = {'bogus'}}) end), show(function() return hod.hurt_self(p, 5, {from = 'side'}) end), show(function() return hod.hurt_self(p, 5, {reaction = 1}) end), show(function() return hod.hurt_self(p, 5, 3) end) end
cases.c6 = function(p, q) return hod.hurt_self(q, 20) end
cases.c7 = function(p, q) local t = {} for i = 1, 6 do t[i] = tostring(hod.hurt_self(p, 1, false)) end return table.concat(t, ' ') end
cases.c8 = function(p, q) return hod.hurt_self(p, 1, false) end
cases.c9 = function(p, q) return hod.hurt_self(p, 10) end
hurt_n, same, by_same, inner, hurt_amount, nest = 0, "", "", "", 0, false
hod.on('after_update', function(p)
  if p.index == 1 then q = p return end
  if not want then return end
  local f = cases[want]
  want = nil
  r1, r2, r3, r4, r5, r6 = f(p, q)
  r1, r2, r3, r4, r5, r6 = tostring(r1), tostring(r2), tostring(r3), tostring(r4), tostring(r5), tostring(r6)
end)
hod.on('hurt', function(t, s, amount, el, st, by)
  hurt_n = hurt_n + 1
  same = tostring(s ~= nil and s.index == t.index and s.is_local)
  by_same = tostring(by ~= nil and by.index == t.index)
  hurt_amount = amount
  if nest then inner = tostring(hod.hurt_self(t, 5)) end
end)
)";
static LoadedMod* g_m;
static void ask(const char* chunk) {
  for (const char* n : {"r1", "r2", "r3", "r4", "r5", "r6"}) sstr(g_m, n, "");
  sstr(g_m, "want", chunk);
  mk_update();   // (the call, at player 0's after_update)
  mk_update();   // (its drain: the bridge call)
}
static std::string r(int i) {
  char n[4] = {'r', (char)('0' + i), 0};
  return gstr(g_m, n);
}
static bool has_err(int i, const char* what) { return r(i).find(what) != std::string::npos; }

static void test_lua() {
  mk_bridge();
  std::string a = mod_dir("hl");
  write_text(a + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(a + "\\main.lua", kLua);
  CHECK(run("hl") == 1, "lua: the mod loads");
  g_m = find("hl");
  if (!g_m || !g_m->lua) return (void)printf("%s", g_log.c_str());
  CHECK(g_wants_self_hurt.load(), "lua: a mod naming hurt_self asks for the HP clamp hook");
  ev_stage_start();
  mk_update();   // (the players' handles; q)

  // the forms: the opts table and the earlier positional one
  mk_reset();
  ask("c1");
  CHECK(r(1) == "true" && g_hurts.size() == 1 && g_hurts[0].player == 0x1000 && g_hurts[0].opts == kHurtReaction &&
            g_hurts[0].elements == 0 && g_hurts[0].amount == 20,
        "lua: (p, 20): queued; at the drain GF_HURT_SELF (player, reaction, no elements; f1 20)");
  CHECK(g_hp[0] == 80 && gint(g_m, "hurt_n") == 1 && gint(g_m, "hurt_amount") == 20,
        "lua: the hit: HP 100 -> 80, one hurt event with 20");
  CHECK(gstr(g_m, "same") == "true" && gstr(g_m, "by_same") == "true" && g_marked_in_call,
        "lua: the hurt event of a self-hurt: source == target, by == target (the mark names the player)");
  mk_reset();
  ask("c2");
  CHECK(r(1) == "true" && r(2) == "true" && r(3) == "true" && g_hurts.size() == 3, "lua: three table forms queued");
  CHECK(g_hurts.size() == 3 && g_hurts[0].opts == 0 && g_hurts[0].elements == 0x900 && g_hurts[0].amount == 7.5 &&
            g_hurts[1].opts == (kHurtReaction | kHurtLethal | kHurtFromBack) && g_hurts[1].elements == 0x40 &&
            g_hurts[2].opts == kHurtReaction && g_hurts[2].elements == 0,
        "lua: opts bits (reaction, lethal, from back) and element bits by name and by mask");
  mk_reset();
  ask("c3");
  CHECK(g_hurts.size() == 3 && g_hurts[0].opts == 0 && g_hurts[1].opts == (kHurtReaction | kHurtLethal) &&
            g_hurts[2].opts == (kHurtReaction | kHurtLethal),
        "lua: the earlier form (p, n, reaction, lethal); reaction nil is true");

  // the argument checks
  mk_reset();
  ask("c4");
  CHECK(has_err(1, "amount must be a number from 1 to 1e6") && has_err(2, "amount must be") && has_err(3, "amount must be"),
        "lua: amount outside 1-1e6, or not a number, raises");
  CHECK(has_err(4, "the first argument must be a player"), "lua: no player raises");
  CHECK(has_err(5, "lethal needs reaction") && has_err(6, "lethal needs reaction"), "lua: lethal without reaction raises");
  ask("c5");
  CHECK(has_err(1, "is not an element name") && has_err(2, "elements must be element bits") &&
            has_err(3, "is not an element name"),
        "lua: a status (by name or bit) or an unknown name in elements raises");
  CHECK(has_err(4, "opts.from must be") && has_err(5, "opts.reaction must be true or false") &&
            has_err(6, "reaction must be true or false"),
        "lua: from not front / back, a non-boolean reaction, a number as opts raise");
  CHECK(g_hurts.empty() && g_hp[0] == 100, "lua: nothing queued by a raising call");

  // owner-only: a remote copy, a dead player
  mk_reset();
  ask("c6");
  CHECK(r(1) == "false" && g_hurts.empty(), "lua: a remote copy -> false, no game call");
  g_hp[0] = 0;
  ask("c1");
  CHECK(r(1) == "false" && g_hurts.empty(), "lua: a dead player -> false");

  // the cap: kHurtSelfPerUpdate asks per player per frame
  mk_reset();
  ask("c7");
  CHECK(r(1) == "true true true true false false" && g_hurts.size() == 4, "lua: 4 asks per update queued, then false");
  ask("c8");
  CHECK(r(1) == "true" && g_hurts.size() == 5, "lua: the next frame queues again");

  // the loop guard: inside the hurt handler of a self-hurt, hurt_self answers false (logged once per power of two);
  // inside an ordinary hurt (no mark) it queues
  mk_reset();
  lua_pushboolean(g_m->lua->L, 1);
  lua_setglobal(g_m->lua->L, "nest");
  ask("c9");
  CHECK(gstr(g_m, "inner") == "false" && g_hurts.size() == 1 && count_of("a loop guard") == 1,
        "lua: hurt_self inside a self-hurt's hurt handler -> false, logged");
  ask("c9");
  ask("c9");
  CHECK(gstr(g_m, "inner") == "false" && g_hurts.size() == 3 && count_of("a loop guard") == 2,
        "lua: the guard holds every time; logged at the 1st and 2nd (powers of two), not the 3rd");
  sstr(g_m, "inner", "");
  {
    GameScope s(&g_ctx_tag, g_fake_base);
    double amount = 15;
    uint32_t bits = 0;
    bool cancel = false;
    ev_hurt(0x1000, K_PLAYER, 0x2000, K_PLAYER, &amount, &bits, &cancel, nullptr, 0x2000);   // (another player's hit)
  }
  CHECK(gstr(g_m, "inner") == "true" && gstr(g_m, "same") == "false", "lua: inside an ordinary hurt it queues");
  mk_update();
  CHECK(g_hurts.size() == 4 && g_hurts[3].amount == 5, "lua: ... and runs at the drain");
  lua_pushboolean(g_m->lua->L, 0);
  lua_setglobal(g_m->lua->L, "nest");
  CHECK(!self_hurt_on(), "the mark is clear after the calls");
  ev_stage_end();
}

// WASM: t_hurt(p, amount, opts, elements) -> the import's answer; a trap turns the mod off
static int32_t g_wh, g_wq;
static LoadedMod* load_wasm() {
  std::string b = mod_dir("hw");
  FILE* f = fopen("out\\hurtself.wasm", "rb");
  std::vector<uint8_t> w(65536);
  size_t n = f ? fread(w.data(), 1, w.size(), f) : 0;
  if (f) fclose(f);
  CHECK(n > 0, "wasm: out\\hurtself.wasm");
  write_file(b + "\\hs.wasm", w.data(), n);
  write_text(b + "\\behaviour.txt", "api 1\nwasm hs\n");
  if (run("hw") != 1) return nullptr;
  LoadedMod* m = find("hw");
  if (!m || !m->nwasm) return nullptr;
  ev_stage_start();
  mk_update();
  g_wh = wasm_handle(obj_find(0x1000)), g_wq = wasm_handle(obj_find(0x2000));
  return m;
}
static int t_hurt(LoadedMod* m, int32_t p, double amount, int32_t opts, int32_t el) {
  GameScope s(&g_ctx_tag, g_fake_base);
  int32_t r = -99;
  const void* av[4] = {&p, &amount, &opts, &el};
  IM3Function fn = nullptr;
  if (wm_call(m->wasm[0], "t_hurt", 4, av, kWasmHandlerUnits, 200, &fn) != WCALL_OK) return -100;
  const void* rv[1] = {&r};
  wm_get_results(m->wasm[0], fn, 1, rv);
  return (int)r;
}
static void test_wasm() {
  mk_bridge();
  LoadedMod* m = load_wasm();
  if (!m) return (void)printf("%s", g_log.c_str());
  CHECK(g_wants_self_hurt.load(), "wasm: a module importing hurt_self asks for the HP clamp hook");
  CHECK(g_wh != 0 && g_wq != 0, "wasm: the players' handles");
  mk_reset();
  CHECK(t_hurt(m, g_wh, 20, 1 | 4, 0x100) == 1 && t_hurt(m, g_wh, 3, 0, 0) == 1 && t_hurt(m, g_wh, 9, 3, 0x1FE0) == 1,
        "wasm: three asks queued (1)");
  CHECK(t_hurt(m, g_wq, 20, 1, 0) == 0, "wasm: a remote copy -> 0");
  mk_update();
  CHECK(g_hurts.size() == 3 && g_hurts[0].opts == 5 && g_hurts[0].elements == 0x100 && g_hurts[0].amount == 20 &&
            g_hurts[1].opts == 0 && g_hurts[2].opts == 3 && g_hurts[2].elements == 0x1FE0,
        "wasm: at the drain, GF_HURT_SELF with the opts and element bits as given");
  CHECK(!m->mod.off.load(), "wasm: still on");
  struct Bad {
    double amount;
    int32_t opts, el;
    const char* what;
  } bad[] = {{20, 8, 0, "opts has bits other than"},      {20, 2, 0, "lethal needs reaction"},
             {20, 1, 0x4000, "elements must be element bits"}, {0.5, 1, 0, "amount must be from 1 to 1e6"},
             {2e6, 1, 0, "amount must be from 1 to 1e6"}};
  for (const Bad& b : bad) {
    m = load_wasm();
    if (!m) return (void)printf("%s", g_log.c_str());
    t_hurt(m, g_wh, b.amount, b.opts, b.el);
    CHECK(m->mod.off.load() && g_log.find(b.what) != std::string::npos, b.what);
  }
  m = load_wasm();
  if (!m) return;
  mk_reset();
  mk_update();   // (a new frame number: reset() starts the count at 0 again, and the first load's asks were at 1)
  int got[6];
  for (int i = 0; i < 6; i++) got[i] = t_hurt(m, g_wh, 1, 0, 0);
  CHECK(got[0] + got[1] + got[2] + got[3] == 4 && got[4] == 0 && got[5] == 0, "wasm: the cap, 4 per update");
  ev_stage_end();
}

int main() {
  setvbuf(stdout, nullptr, _IONBF, 0);
  thread_init();
  clock_calibrate();
  handles_init(g_handles, 1u << 16);
  char cwd[MAX_PATH];
  GetCurrentDirectoryA(MAX_PATH, cwd);
  g_root = std::string(cwd) + "\\out\\hurtself_tmp";
  CreateDirectoryA(g_root.c_str(), nullptr);
  test_lua();
  test_wasm();
  reset();
  g_game = {};
  printf("%d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
