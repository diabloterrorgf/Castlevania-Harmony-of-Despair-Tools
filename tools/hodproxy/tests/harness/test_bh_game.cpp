// Tests of the game bridge and the first character calls (bh_game.h, bh_game_api.h, the str modifier) and the proof's
// Lua mods (tools/hodproxy/behaviour/proof: Refectio and Arma Custos), against a mock game: two players (0x1000 this
// machine's, 0x2000 a remote copy), the recovery, mastery and spell power calls recorded. Run from tools\hodproxy\tests\harness
// (writes out\game_tmp).
#include <windows.h>
#include <cmath>
#include <set>
#include <cstdio>
#include <string>
#include <thread>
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
static std::string g_root;

// --- the mock game ------------------------------------------------------------------------------------------------------
struct FakeP {
  uint32_t guest;
  double hp, hp_max, mp;
  bool local;
  int index;
  uint32_t handle;
  uint32_t equip[15];
  int32_t guard;
  uint32_t held;
  double int_total;
  int character, body_frame;   // (G9, G1: body_frame -1 unreadable)
  int body_anim;               // (v0.75 body.anim: -1 unreadable)
};
static FakeP g_p[2];
static uint8_t g_fake_base[16];
static int g_ctx_tag;
struct Call {
  GameFn fn;
  uint64_t a[8];
  int n;
  double f1;
  void* ctx;
};
static std::vector<Call> g_calls;
static int g_open_during_call;   // (calls made while the scope was still open: must stay 0)
static double g_power = -80;   // (spell power at level 0; level L: g_power - 10 L)
static bool g_stage = true;    // (the shield tests: a stage for the probes and the size)
static int g_floor_at = -7;    // (floor_push's answer)
static double g_x_shift;       // (added to PF_X: a moving player, test_bh_game_history.inc)
static FakeP* fake(uint32_t g) {
  for (auto& p : g_p)
    if (p.guest == g) return &p;
  return nullptr;
}
static bool skill_status_call(GameFn fn, const uint64_t* args, uint64_t* r3);   // (test_bh_game_skill.inc)
static bool equip_call(const uint64_t* args, int n, uint64_t* r3);              // (test_bh_game_equip.inc)
static bool grant_call(const uint64_t* args, int n, uint64_t* r3);              // (test_bh_game_grant.inc)
static bool mock_call(void* ctx, uint8_t* base, GameFn fn, const uint64_t* args, int n, const double* f1_in, uint64_t* r3,
                      double* f1_out) {
  if (base != g_fake_base) return false;
  if (ts()->game_ctx) g_open_during_call++;
  Call c = {fn, {}, n, f1_in ? *f1_in : 0, ctx};
  for (int i = 0; i < n && i < 8; i++) c.a[i] = args[i];
  g_calls.push_back(c);
  if (fn == GF_RECOVER) {
    FakeP* p = fake((uint32_t)args[0]);
    if (p && f1_in) p->hp = (std::min)(p->hp_max, p->hp + std::floor(*f1_in));
  } else if (fn == GF_SKILL_POWER) {
    if (f1_out) *f1_out = g_power - 10.0 * (double)args[3];
    if (r3) *r3 = 0;
  } else if (fn == GF_INT_TOTAL) {
    FakeP* p = fake((uint32_t)args[0]);
    if (!p) return false;
    if (f1_out) *f1_out = p->int_total;
  } else if (fn == GF_HEARTS) {
    FakeP* p = fake((uint32_t)args[0]);
    if (p && f1_in) p->mp += std::floor(*f1_in);
  } else if (fn == GF_SPAWN_EVENT) {   // (the game sends it; this machine's own hook sees it too: bh_net.h)
    if (n == 8 && args[2] == 11 && args[3] == 1)
      ev_net_seen((uint32_t)args[0], (uint32_t)args[1] & 0xFFFF, (uint32_t)args[6] & 0xFFFF, (uint32_t)args[7] & 0xFFFF);
  } else if (fn == GF_FLOOR_PUSH || fn == GF_WALL_LEFT || fn == GF_WALL_RIGHT) {
    if (!g_stage) return false;
    if (r3) *r3 = fn == GF_FLOOR_PUSH ? (uint64_t)(uint32_t)g_floor_at : fn == GF_WALL_RIGHT && (int32_t)args[0] > 100;
  } else if (fn == GF_ITEM_ROW) {   // (the mock: weapons from id 0x33)
    if (r3) *r3 = (uint64_t)(uint32_t)((int32_t)args[0] - 0x33);
  } else if (fn == GF_WEAPON_ATK) {
    FakeP* p = fake((uint32_t)args[0]);
    if (!p) return false;
    if (f1_out) *f1_out = 40.0 + (double)args[1];
  } else if (fn == GF_STR_TOTAL || fn == GF_DEF_TOTAL || fn == GF_LCK_TOTAL || fn == GF_CON_TOTAL ||
             fn == GF_MND_TOTAL) {   // (v0.55: 11, 12, 13 + INT's; v0.60 con, mnd: 14, 15)
    FakeP* p = fake((uint32_t)args[0]);
    if (!p) return false;
    if (f1_out)
      *f1_out = p->int_total + (fn == GF_STR_TOTAL   ? 11
                                : fn == GF_DEF_TOTAL ? 12
                                : fn == GF_LCK_TOTAL ? 13
                                : fn == GF_CON_TOTAL ? 14
                                                     : 15);
  } else if (fn == GF_WEAPON_BASE_ATK) {   // (DSS step 4: the ATK alone, 20 below the mock's 824519C8)
    FakeP* p = fake((uint32_t)args[0]);
    if (!p) return false;
    if (f1_out) *f1_out = 20.0 + (double)args[1];
  } else if (fn == GF_DRAIN_HP) {
    FakeP* p = fake((uint32_t)args[0]);
    if (!p || !f1_in) return false;
    if (p->hp > 1) p->hp = (std::max)(1.0, p->hp - *f1_in);
  } else if (fn == GF_CLEAR_SHOTS) {
    if (r3) *r3 = 0;
  } else if (fn == GF_HAS_STATUS || fn == GF_CURE_STATUS) {
    return skill_status_call(fn, args, r3);
  } else if (fn == GF_EQUIP) {
    return equip_call(args, n, r3);
  } else if (fn == GF_MODIFY_ITEM) {
    return grant_call(args, n, r3);
  } else if (fn == GF_CEILING_PUSH) {
    if (!g_stage) return false;
    if (r3) *r3 = (int32_t)args[1] < 50 ? 6 : 0;   // (a ceiling above y 50)
  }
  return true;
}
static bool mock_field(uint8_t* base, uint32_t g, int f, double* out) {
  FakeP* p = base == g_fake_base ? fake(g) : nullptr;
  if (!p) return false;
  switch (f) {
    case PF_HP: *out = p->hp; return true;
    case PF_HP_MAX: *out = p->hp_max; return true;
    case PF_MP: *out = p->mp; return true;
    case PF_MP_MAX: *out = p->mp + 40; return true;   // (v0.58: any value apart from mp)
    case PF_LOCAL: *out = p->local; return true;
    case PF_ALIVE: *out = p->hp > 0; return true;
    case PF_NUMBER: *out = p->index; return true;
    case PF_HANDLE: *out = p->handle; return true;
    case PF_X: *out = (p->index ? 300 : 100) + g_x_shift; return true;
    case PF_Y: *out = 200; return true;
    case PF_FEET_X: *out = (p->index ? 300 : 100) + g_x_shift; return true;   // (the feet: 20 px below y's centre)
    case PF_FEET_Y: *out = 220; return true;
    case PF_BOX_LEFT: *out = (p->index ? 300 : 100) + g_x_shift - 10; return true;   // (the body box: x +-10,
    case PF_BOX_RIGHT: *out = (p->index ? 300 : 100) + g_x_shift + 10; return true;  //  y 180-220, x / y its middle)
    case PF_BOX_TOP: *out = 180; return true;
    case PF_BOX_BOTTOM: *out = 220; return true;
    case PF_FACING: *out = p->index ? -1 : 1; return true;
    case PF_SCALE_X:
    case PF_SCALE_Y: *out = 2; return true;
    case PF_GUARD: *out = p->guard; return true;
    case PF_HELD: *out = p->local ? p->held : 0; return true;
    case PF_CHARACTER: *out = p->character; return true;
    case PF_BODY_FRAME: return p->body_frame >= 0 && (*out = p->body_frame, true);
    case PF_BODY_ANIM: return p->body_anim >= 0 && (*out = p->body_anim, true);
    case PF_PLAYTIME: return p->local && (*out = 5400, true);   // (this machine's save: its own player only)
    default:
      if (f >= PF_EQUIP0 && f < PF_COUNT) return *out = p->equip[f - PF_EQUIP0], true;
      return false;
  }
}
static bool mock_set_mp(uint8_t* base, uint32_t g, double mp) {
  FakeP* p = base == g_fake_base ? fake(g) : nullptr;
  return p && (p->mp = mp, true);
}
static int mock_players(uint8_t* base, uint32_t* out, int max) {
  int n = 0;
  for (auto& p : g_p)
    if (base == g_fake_base && n < max) out[n++] = p.guest;
  return n;
}
static bool mock_stage_size(uint8_t* base, double* w, double* h) {
  if (base != g_fake_base || !g_stage) return false;
  *w = 1024, *h = 768;
  return true;
}
static bool mock_camera(uint8_t* base, double* r) {
  if (base != g_fake_base || !g_stage) return false;
  r[0] = 100, r[1] = 50, r[2] = 740, r[3] = 410;
  return true;
}
static int count(GameFn fn, uint32_t a0 = 0) {
  int n = 0;
  for (auto& c : g_calls) n += c.fn == fn && (!a0 || c.a[0] == a0);
  return n;
}
static double healed(uint32_t g) {
  double s = 0;
  for (auto& c : g_calls)
    if (c.fn == GF_RECOVER && c.a[0] == g) s += c.f1;
  return s;
}
static void players_reset() {
  g_p[0] = {0x1000, 100, 200, 50, true, 0, 0x10005, {}, -1, 0, 7};
  g_p[1] = {0x2000, 100, 200, 50, false, 1, 0x20006, {}, -1, 0, 9};
  g_calls.clear();
}
// One frame as the proxy runs it: the frame mark, then each player's update hook inside its game scope
static void frame(double dt = 1.0 / 60) {
  ev_frame_mark();
  for (auto& p : g_p) {
    GameScope s(&g_ctx_tag, g_fake_base);
    ev_before_update(dt, p.guest, p.index);
    ev_player_update(dt, p.guest, p.index, (float)p.hp);
  }
}
static uint8_t cast(int who, int32_t index, int32_t level) {
  GameScope s(&g_ctx_tag, g_fake_base);
  float cost = 0;
  return ev_cast(g_p[who].guest, g_p[who].index, 6, index, level, &cost);
}

// --- files ----------------------------------------------------------------------------------------------------------------
static void write_text(const std::string& path, const std::string& s) {
  FILE* f = fopen(path.c_str(), "wb");
  if (!f) {
    printf("cannot write %s\n", path.c_str());
    exit(2);
  }
  fwrite(s.data(), 1, s.size(), f);
  fclose(f);
}
static std::string read_text(const std::string& path) {
  FILE* f = fopen(path.c_str(), "rb");
  if (!f) return "";
  std::string s;
  char b[4096];
  size_t n;
  while ((n = fread(b, 1, sizeof b, f)) > 0) s.append(b, n);
  fclose(f);
  return s;
}
static std::string mod_dir(const char* id) {
  std::string d = g_root + "\\behaviour\\" + id;
  CreateDirectoryA((g_root + "\\behaviour").c_str(), nullptr);
  CreateDirectoryA(d.c_str(), nullptr);
  return d;
}
// The data file "items" the Mod Loader writes for a behaviour block's "items" (item slots): the glyphs' numbers this
// start, Refectio at `first`, Arma Custos at first + 1 (the loader's own: 8 / 9)
static std::string items_json(int first) {
  char b[400];
  snprintf(b, sizeof b,
           "{\"refectio\": {\"kind\": \"glyph\", \"type\": 9, \"index\": %d, \"id\": %d, \"cast\": 6},\n"
           " \"arma-custos\": {\"kind\": \"glyph\", \"type\": 9, \"index\": %d, \"id\": %d, \"cast\": 6}}\n",
           first, 0x80D + first, first + 1, 0x80E + first);
  return b;
}
static void copy_proof(const char* id, const char* settings = nullptr, int first = 8) {
  std::string src = "..\\..\\..\\..\\tools\\hodproxy\\behaviour\\proof\\" + std::string(id), d = mod_dir(id);
  write_text(d + "\\items.json", items_json(first));
  for (const char* f : {"behaviour.txt", "main.lua", "settings.json"}) {
    std::string t = read_text(src + "\\" + f);
    CHECK(!t.empty(), "proof file read");
    if (settings && !strcmp(f, "settings.json")) t = settings;
    write_text(d + "\\" + f, t);
  }
}
static void reset() {
  for (int i = 0; i < g_nmods; i++) loaded_free(g_mods[i]);
  g_nmods = 0;
  g_nsprites = 0;
  g_wants_body_art = false;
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
static std::string gstr(LoadedMod* m, const char* name) {
  lua_getglobal(m->lua->L, name);
  std::string v = lua_type(m->lua->L, -1) == LUA_TSTRING ? lua_tostring(m->lua->L, -1) : "";
  lua_pop(m->lua->L, 1);
  return v;
}
static bool has(const char* s) { return g_log.find(s) != std::string::npos; }

// --- the calls ------------------------------------------------------------------------------------------------------------
static const char kApiLua[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "" or tostring(e) end
e_kind = err(function() hod.skill_power(nil, "glyph", 1, 0) end)
e_field = ""
e_spell = ""
hod.on("stage_start", function() end)
hod.on("cast", function(p, kind, index, level)
  if index == 1 then
    got = {hp = p.hp, hp_max = p.hp_max, mp = p.mp, is_local = p.is_local, alive = p.alive, index = p.index,
           eq3 = hod.get(p, "equip.3"), eq14 = hod.get(p, "equip.14"), bogus = p.bogus, atk = p.atk,
           atk2 = hod.get(p, "atk"), watk = p.weapon_atk,
           st = {p.str, p.def, hod.get(p, "lck"), p.int, p.con, hod.get(p, "mnd")}, mpmax = p.mp_max}
    e_field = err(function() hod.get(p, "speed") end)
    e_eq = err(function() hod.get(p, "equip.15") end)
    e_spell = err(function() hod.skill_power(p, "spell", 1, 0) end)
    e_src = err(function() hod.modifier{stat = "str", player = p, add = 1, source = "hit"} end)
    e_pts = err(function() hod.add_mastery(p, "glyph", 1, 17) end)
    e_hp = err(function() hod.heal(p, 0) end)
    power = hod.skill_power(p, "glyph", 1, level)
    healed = hod.heal(p, 30)
    mastered = hod.add_mastery(p, "glyph", 4, 3)
    strmod = hod.modifier{stat = "str", player = p, add = 7, scale = 2}
  elseif index == 2 then   -- (a stopped entry: its deferred heal is dropped)
    hod.heal(p, 11)
    error("stop")
  end
  return "handled"
end, {filter = {kind = "glyph"}})
hod.on("frame", function(p, dt)
  if want_frame_power then frame_power = hod.skill_power(p, "glyph", 1, 0) end
  if want_drain and p.index == 0 then   -- (DSS step 4)
    want_drain = false
    drained = hod.drain_hp(p, 25)
    cleared = hod.clear_enemy_shots(p, 32, 0, -26)
    e_dr = err(function() hod.drain_hp(p, -1) end)
    e_cl = err(function() hod.clear_enemy_shots(p, 300) end)
    e_cl2 = err(function() hod.clear_enemy_shots(p, 32, 1.5) end)
  end
end, {filter = {player = true}})
hod.on("menu", function() menu_power = hod.skill_power(nil, "glyph", 1, 0) end)
)";

static void test_calls() {
  players_reset();
  std::string d = mod_dir("gapi");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", kApiLua);
  CHECK(run("gapi") == 1, "calls: the mod loads");
  LoadedMod* m = find("gapi");
  if (!m || !m->lua) return;
  CHECK(gstr(m, "e_kind").find("must be a player") != std::string::npos, "skill_power: a player is required");
  ev_stage_enter(); ev_stage_start();
  frame();   // (the players' handles)
  g_p[0].equip[3] = 188, g_p[0].equip[14] = 7, g_p[0].equip[0] = 0xC4;
  CHECK(cast(0, 1, 2) == CAST_HANDLED, "calls: the cast handler answers");
  lua_State* L = m->lua->L;
  luaL_dostring(L, "r_hp, r_max, r_mp, r_loc, r_alive, r_idx, r_eq3, r_eq14, r_bogus, r_atk, r_atk2 = got.hp, got.hp_max, "
                   "got.mp, got.is_local, got.alive, got.index, got.eq3, got.eq14, got.bogus, got.atk, got.atk2");
  luaL_dostring(L, "r_watk = got.watk");
  luaL_dostring(L, "r_stats = string.format('%g %g %g %g %g %g', table.unpack(got.st, 1, 6))");
  auto num = [&](const char* n) {
    lua_getglobal(L, n);
    double v = lua_tonumber(L, -1);
    lua_pop(L, 1);
    return v;
  };
  auto isint = [&](const char* n) {
    lua_getglobal(L, n);
    bool v = lua_isinteger(L, -1);
    lua_pop(L, 1);
    return v;
  };
  auto boolean = [&](const char* n) {
    lua_getglobal(L, n);
    int v = lua_type(L, -1) == LUA_TBOOLEAN ? lua_toboolean(L, -1) : -1;
    lua_pop(L, 1);
    return v;
  };
  CHECK(num("r_hp") == 100 && num("r_max") == 200 && num("r_mp") == 50, "get: hp, hp_max, mp (p.<field>)");
  CHECK(boolean("r_loc") == 1 && boolean("r_alive") == 1, "get: is_local and alive are booleans");
  CHECK(isint("r_idx") && num("r_idx") == 0 && isint("r_eq3") && num("r_eq3") == 188 && num("r_eq14") == 7,
        "get: index and equip.N are integers");
  CHECK(boolean("r_bogus") == -1, "sugar: an unknown name is nil");
  CHECK(num("r_atk") == 40 + 0x91 && num("r_atk2") == 40 + 0x91, "p.atk: 824519C8 with equip.0's row (0xC4 - 0x33)");
  CHECK(gstr(m, "e_field").find("unknown player field 'speed'") != std::string::npos &&
            gstr(m, "e_eq").find("unknown player field 'equip.15'") != std::string::npos,
        "get: an unknown field raises");
  CHECK(gstr(m, "e_spell").empty(), "skill_power: spell (cast kind 5) has a game skill kind since A4");
  CHECK(gstr(m, "e_src").find("source is for mp_gain only") != std::string::npos, "modifier: str takes no source");
  CHECK(gstr(m, "e_pts").find("points must be") != std::string::npos && gstr(m, "e_hp").find("hp must be") != std::string::npos,
        "add_mastery / heal: their ranges");
  CHECK(num("power") == -100, "skill_power: the game's formula at the given level (mock: -80 - 10 x level)");
  bool sp_args = false;
  for (auto& c : g_calls)
    if (c.fn == GF_SKILL_POWER) sp_args = c.n == 4 && c.a[0] == 3 && c.a[1] == 1 && c.a[2] == 0x10005 && c.a[3] == 2 && c.ctx == &g_ctx_tag;
  CHECK(sp_args, "skill_power: (game kind 3, index, the player's entity handle, level) with the scope's context");
  CHECK(boolean("healed") == 1 && boolean("mastered") == 1, "heal / add_mastery: queued for this machine's player");
  CHECK(count(GF_RECOVER) == 0 && count(GF_ADD_MASTERY) == 0, "heal / add_mastery: deferred (nothing yet)");
  double v = 10;
  uint64_t h0 = obj_find(0x1000), h1 = obj_find(0x2000);
  CHECK(ev_modifiers(MS_STR, h0, -1, &v) && v == 27, "str modifier: value x scale + add on the STR total");
  v = 10;
  CHECK(!ev_modifiers(MS_STR, h1, -1, &v) && v == 10, "str modifier: only its player");
  v = 10;
  CHECK(!ev_modifiers(MS_MP_GAIN, h0, -1, &v), "str modifier: not an mp_gain one");
  frame();   // (player 0's drain: the heal, then 3 mastery points)
  CHECK(count(GF_RECOVER, 0x1000) == 1 && healed(0x1000) == 30 && g_p[0].hp == 130, "heal: at the player's drain");
  bool ma = count(GF_ADD_MASTERY) == 3;
  for (auto& c : g_calls)
    if (c.fn == GF_ADD_MASTERY) ma = ma && c.n == 3 && c.a[0] == 0x10005 && c.a[1] == 3 && c.a[2] == 4;
  CHECK(ma, "add_mastery: one game call per point (entity handle, game kind 3, index)");
  // the remote copy: refused
  g_calls.clear();
  CHECK(cast(1, 1, 0) == CAST_HANDLED, "calls: a remote player's cast");
  CHECK(boolean("healed") == 0 && boolean("mastered") == 0, "heal / add_mastery: false for a remote copy");
  frame();
  CHECK(count(GF_RECOVER) == 0 && count(GF_ADD_MASTERY) == 0, "heal / add_mastery: nothing for a remote copy");
  // a dead player at the drain: dropped
  g_calls.clear();
  cast(0, 1, 0);
  g_p[0].hp = 0;
  frame();
  CHECK(count(GF_RECOVER) == 0 && count(GF_ADD_MASTERY) == 0, "heal: dropped at the drain when the player died");
  g_p[0].hp = 100;
  // outside a game scope: no call
  g_calls.clear();
  {
    float cost = 0;
    ev_cast(0x1000, 0, 6, 1, 0, &cost);   // (no scope: skill_power nil)
  }
  CHECK(num("power") == 0 && count(GF_SKILL_POWER) == 0, "skill_power: nil outside a game scope");
  if (g_fail) printf("power %g calls %d off %d\n%s", num("power"), count(GF_SKILL_POWER), (int)m->mod.off.load(), g_log.c_str());
  luaL_dostring(L, "want_frame_power = true");
  frame();
  CHECK(num("frame_power") == -80, "skill_power: in a player's frame handler (its update's scope)");
  CHECK(num("r_watk") == 20 + 0x91, "p.weapon_atk: 8245D178 with equip.0's row");
  {
    lua_getglobal(L, "r_stats");
    std::string st = lua_isstring(L, -1) ? lua_tostring(L, -1) : "?";
    lua_pop(L, 1);
    double it = g_p[0].int_total;
    char want[128];
    snprintf(want, sizeof want, "%g %g %g %g %g %g", it + 11, it + 12, it + 13, it, it + 14, it + 15);
    CHECK(st == want, "v0.55 stat getters: p.str, p.def, p.lck (the game's getters); v0.60 p.con, p.mnd (GF_CON_TOTAL, "
                      "GF_MND_TOTAL)");
    luaL_dostring(L, "r_mpmax = got.mpmax");
    lua_getglobal(L, "r_mpmax");
    double mx = lua_isnumber(L, -1) ? lua_tonumber(L, -1) : -1;
    lua_pop(L, 1);
    CHECK(mx == g_p[0].mp + 40, "v0.58 p.mp_max: the player field (stats +20 + +32)");
    if (g_fail) printf("stats '%s' want '%s'\n", st.c_str(), want);   // (each mock answers its own offset)
  }
  // drain_hp / clear_enemy_shots (DSS step 4): deferred to the player's drain
  g_calls.clear();
  g_p[0].hp = 100;
  luaL_dostring(L, "want_drain = true");
  frame();
  frame();
  bool clr = false;
  for (auto& c : g_calls)
    if (c.fn == GF_CLEAR_SHOTS) clr = c.n == 4 && c.a[0] == 0x1000 && c.a[1] == 32 && c.a[2] == 0 && (int32_t)c.a[3] == -26;
  CHECK(boolean("drained") == 1 && boolean("cleared") == 1 && count(GF_DRAIN_HP, 0x1000) == 1 && g_p[0].hp == 75 && clr,
        "drain_hp 25: 100 -> 75 at the drain; clear_enemy_shots (player, 32, 0, -26)");
  CHECK(gstr(m, "e_dr").find("hp must be") != std::string::npos && gstr(m, "e_cl").find("radius must be") != std::string::npos &&
            gstr(m, "e_cl2").find("dx must be") != std::string::npos,
        "drain_hp / clear_enemy_shots: their ranges");
  g_p[0].hp = 100;
  // reads outside a scope use the last base seen
  {
    uint64_t h = obj_find(0x1000);
    lua_pushlightuserdata(L, (void*)(uintptr_t)h);
    lua_setglobal(L, "P0");
    luaL_dostring(L, "out_hp = P0.hp");
    CHECK(num("out_hp") == g_p[0].hp && g_p[0].hp > 0, "get: a read outside a scope (the last base)");
  }
  // a stopped entry drops its heal (last: the error turns the mod off)
  g_calls.clear();
  cast(0, 2, 0);
  frame();
  CHECK(count(GF_RECOVER) == 0, "heal: a stopped entry's heal is dropped");
  ev_stage_end();
  luaL_dostring(L, "after_hp = P0.hp");
  lua_getglobal(L, "after_hp");
  CHECK(lua_isnil(L, -1), "get: nil for a stale handle (the stage ended)");
  lua_pop(L, 1);
}

// --- the proof: Refectio ---------------------------------------------------------------------------------------------------
static void test_refectio() {
  players_reset();
  copy_proof("proof-refectio");
  CHECK(run("proof-refectio") == 1, "refectio: the proof mod loads");
  LoadedMod* m = find("proof-refectio");
  if (!m || !m->lua) return printf("%s", g_log.c_str()), (void)0;
  ev_stage_enter(); ev_stage_start();
  frame();
  CHECK(cast(0, 7, 0) == CAST_NATIVE, "refectio: another glyph is not its");
  g_p[0].hp = 50;
  CHECK(cast(0, 8, 1) == CAST_HANDLED, "refectio: its glyph is handled");
  frame();   // (a claimed glyph: its cast handler runs at the player's drain, K7 C1)
  CHECK(has("refectio: cast at level 2: 90.0 HP over 20 ticks"), "refectio: the total is the game's power (-(-80 - 10))");
  for (int i = 0; i < 60 * 21; i++) frame();
  CHECK(count(GF_RECOVER, 0x1000) == 20 && healed(0x1000) == 90 && g_p[0].hp == 140, "refectio: 20 ticks pay 90 HP");
  bool whole = true;
  for (auto& c : g_calls)
    if (c.fn == GF_RECOVER) whole = whole && c.f1 == std::floor(c.f1) && (c.f1 == 4 || c.f1 == 5);
  CHECK(whole, "refectio: whole-HP ticks (90 / 20: 4s and 5s)");
  CHECK(count(GF_ADD_MASTERY) == 20, "refectio: a mastery point per tick that paid");
  // the room left clips it; full HP pays nothing
  g_calls.clear();
  g_p[0].hp = 197.5;
  cast(0, 8, 0);   // (80 over 20: 4 a tick)
  for (int i = 0; i < 60 * 3 + 5; i++) frame();
  CHECK(count(GF_RECOVER) == 1 && healed(0x1000) == 3 && g_p[0].hp == 200, "refectio: clipped to the room left (ceil)");
  CHECK(count(GF_ADD_MASTERY) == 1, "refectio: full HP: no more recovery, no more mastery");
  // a recast restarts it; death ends it
  g_calls.clear();
  g_p[0].hp = 10;
  cast(0, 8, 0);
  for (int i = 0; i < 60 * 2 + 5; i++) frame();
  cast(0, 8, 0);
  for (int i = 0; i < 60 + 5; i++) frame();
  CHECK(count(GF_RECOVER) == 3 && healed(0x1000) == 12, "refectio: a recast restarts the ticks");
  g_p[0].hp = 0;
  frame();
  g_p[0].hp = 10;
  g_calls.clear();
  for (int i = 0; i < 60 * 3; i++) frame();
  CHECK(count(GF_RECOVER) == 0, "refectio: death ends it");
  // a remote copy's cast: handled, no heal
  g_calls.clear();
  CHECK(cast(1, 8, 0) == CAST_HANDLED, "refectio: a remote copy's cast is handled");
  for (int i = 0; i < 60 * 2; i++) frame();
  CHECK(count(GF_RECOVER) == 0 && count(GF_SKILL_POWER) == 0, "refectio: only the caster's machine heals");
  // the stage's end drops it
  cast(0, 8, 0);
  ev_stage_end();
  ev_stage_enter(); ev_stage_start();
  g_calls.clear();
  for (int i = 0; i < 60 * 2; i++) frame();
  CHECK(count(GF_RECOVER) == 0, "refectio: the stage's end ends it");
  CHECK(!m->mod.off.load(), "refectio: still on");
  ev_stage_end();
}

// --- the proof: Arma Custos -----------------------------------------------------------------------------------------------
static double str_of(uint32_t g, double base = 100) {
  double v = base;
  ev_modifiers(MS_STR, obj_find(g), -1, &v);
  return v;
}
// The proofs carry no glyph number: with Refectio given 12 and Arma Custos 13 by the loader, they follow
// As a package (K7 C1, 2026-12-01): the Mod Loader adds the glyph's row pre-claimed "refuse"; the proof's own claim at
// load upgrades it, so the cast reaches its handler (without the claim the row refused it before any handler)
static void test_package_row() {
  players_reset();
  copy_proof("proof-refectio");
  std::string bt = mod_dir("proof-refectio") + "\\behaviour.txt";
  write_text(bt, read_text(bt) + "row 6 8\n");   // (the row the Mod Loader derives for the glyph item)
  CHECK(run("proof-refectio") == 1, "package row: the proof loads with its glyph's row");
  ev_stage_enter(); ev_stage_start();
  frame();
  g_p[0].hp = 50;
  CHECK(cast(0, 8, 1) == CAST_HANDLED, "package row: the refused row is claimed handled by the proof");
  frame();
  CHECK(has("refectio: cast at level 2: 90.0 HP over 20 ticks"), "package row: the cast handler runs");
  for (int i = 0; i < 60 * 21; i++) frame();
  CHECK(healed(0x1000) == 90, "package row: it heals");
  ev_stage_end();
}
static void test_renumbered() {
  players_reset();
  copy_proof("proof-refectio", nullptr, 12);
  copy_proof("proof-arma-custos", nullptr, 12);
  CHECK(run("proof-refectio,proof-arma-custos") == 2, "renumbered: both proofs load");
  ev_stage_enter(); ev_stage_start();
  frame();
  g_p[0].hp = 50;
  CHECK(cast(0, 8, 1) == CAST_NATIVE && cast(0, 9, 1) == CAST_NATIVE, "renumbered: glyphs 8 and 9 are the game's now");
  CHECK(cast(0, 12, 1) == CAST_HANDLED, "renumbered: Refectio is glyph 12");
  frame();   // (a claimed glyph: its cast handler runs at the player's drain, K7 C1)
  CHECK(has("refectio: cast at level 2: 90.0 HP over 20 ticks"), "renumbered: Refectio heals at 12");
  CHECK(cast(0, 13, 1) == CAST_HANDLED, "renumbered: Arma Custos is glyph 13");
  frame();   // (a claimed glyph: its cast handler runs at the player's drain, K7 C1)
  bool sp = false;
  for (auto& c : g_calls)
    if (c.fn == GF_SKILL_POWER && c.a[1] == 12) sp = true;
  CHECK(sp, "renumbered: skill_power asks for glyph 12");
  for (int i = 0; i < 60 * 21; i++) frame();
  CHECK(healed(0x1000) == 90, "renumbered: Refectio pays its 90 HP");
  ev_stage_end();
  write_text(mod_dir("proof-refectio") + "\\items.json", "{}");
  int loaded = run("proof-refectio");
  CHECK(loaded == 0 || (find("proof-refectio") && find("proof-refectio")->mod.off.load()),
        "renumbered: without its item's number the proof turns itself off");
}
static void test_arma() {
  players_reset();
  copy_proof("proof-arma-custos");
  CHECK(run("proof-arma-custos") == 1, "arma: the proof mod loads");
  LoadedMod* m = find("proof-arma-custos");
  if (!m || !m->lua) return printf("%s", g_log.c_str()), (void)0;
  ev_stage_enter(); ev_stage_start();
  frame();
  g_p[0].hp = 200;
  CHECK(cast(0, 9, 3) == CAST_HANDLED, "arma: its glyph is handled");
  frame();   // (a claimed glyph: its cast handler runs at the player's drain, K7 C1)
  double lv = 10 + 15.0 * 3 / 8;   // (level 4: 15.625)
  CHECK(std::fabs(str_of(0x1000) - (100 + lv)) < 1e-9, "arma: STR + the level value at full HP");
  CHECK(str_of(0x2000) == 100, "arma: only the caster");
  g_p[0].hp = 100;
  frame();
  CHECK(std::fabs(str_of(0x1000) - (100 + lv * 1.75)) < 1e-9, "arma: x (1 + 1.5 x the missing HP fraction)");
  g_p[0].equip[0] = 189, g_p[0].equip[1] = 188;
  frame();
  CHECK(std::fabs(str_of(0x1000) - (100 + lv * 1.75 * 1.5)) < 1e-9, "arma: x 1.5 with both Custos items (either way)");
  g_p[0].equip[1] = 0;
  CHECK(cast(0, 9, 12) == CAST_HANDLED, "arma: a recast");
  frame();   // (a claimed glyph: its cast handler runs at the player's drain, K7 C1)
  double lv8 = 25;
  CHECK(std::fabs(str_of(0x1000) - (100 + lv8 * 1.75)) < 1e-9, "arma: the level is capped at 9 (8 0-based)");
  g_calls.clear();
  for (int i = 0; i < 60 * 59; i++) frame();
  CHECK(str_of(0x1000) > 100, "arma: still on at 59 s");
  frame(0.25);   // (a hitch: no timer)
  frame(0.5);
  CHECK(str_of(0x1000) > 100, "arma: a hitch frame runs no timer");
  for (int i = 0; i < 61; i++) frame();
  CHECK(str_of(0x1000) == 100 && has("arma-custos: buff ended (time)"), "arma: ends after 60 s");
  int pts = count(GF_ADD_MASTERY);
  CHECK(pts >= 39 && pts <= 40, "arma: a mastery point per 1.5 s of buff");
  // death ends it
  cast(0, 9, 0);
  frame();   // (a claimed glyph: its cast handler runs at the player's drain, K7 C1)
  CHECK(str_of(0x1000) > 100, "arma: on again");
  g_p[0].hp = 0;
  frame();
  CHECK(str_of(0x1000) == 100 && has("buff ended (HP 0)"), "arma: death ends it");
  g_p[0].hp = 100;
  // a remote copy: nothing
  CHECK(cast(1, 9, 0) == CAST_HANDLED, "arma: a remote copy's cast is claimed too");
  frame();
  CHECK(str_of(0x2000) == 100, "arma: a remote copy's cast changes nothing");
  // the stage's end drops the modifier
  cast(0, 9, 0);
  ev_stage_end();
  ev_stage_enter(); ev_stage_start();
  frame();
  CHECK(str_of(0x1000) == 100, "arma: the stage's end ends it");
  CHECK(!m->mod.off.load(), "arma: still on");
  ev_stage_end();
}

#include "test_bh_game_draw.inc"
#include "test_bh_game_body.inc"
#include "test_bh_game_shield.inc"
#include "test_bh_game_music.inc"
#include "test_bh_game_boxes.inc"
#include "test_bh_game_skill.inc"
#include "test_bh_game_equip.inc"
#include "test_bh_game_grant.inc"
#include "test_bh_game_history.inc"
#include "test_bh_game_menutext.inc"
#include "test_bh_game_anchor.inc"
#include "test_bh_game_menuitems.inc"
#include "test_bh_game_itemname.inc"
#include "test_bh_game_menuvalue.inc"
#include "test_bh_game_inputsup.inc"
#include "test_bh_game_solid.inc"
#include "test_bh_game_debugview.inc"
#include "test_bh_game_srmod.inc"
#include "test_bh_game_enemy.inc"
#include "test_bh_game_enemy_bf.inc"
#include "test_bh_game_enemy_cd.inc"
#include "test_bh_game_enemy_e.inc"
#include "test_bh_game_enemy_w.inc"   // (Lua/WASM parity stage 3)
#include "test_bh_game_menudraw.inc"
#include "test_bh_game_smallcalls.inc"
#include "test_bh_game_hurtbox.inc"
#include "test_bh_game_gunner.inc"   // (Gunner feedback 2026-12-06)
#include "test_bh_game_mastery.inc"   // (hod.mastery, v0.69)

int main() {
  setvbuf(stdout, nullptr, _IONBF, 0);
  thread_init();
  clock_calibrate();
  handles_init(g_handles, 1u << 16);
  g_game = {&mock_call, &mock_field, &mock_set_mp, &mock_players, &mock_stage_size, &mock_sound, &mock_strike,
            &mock_guard_box, &mock_nearest_enemy};
  g_game.enemy_boxes = &mock_enemy_boxes, g_game.owned = &mock_owned;
  g_game.cast_skill = &mock_cast_skill, g_game.soul_orb = &mock_soul_orb, g_game.object_kind = &mock_object_kind;
  g_game.cell = &mock_cell, g_game.camera = &mock_camera;
  char cwd[MAX_PATH];
  GetCurrentDirectoryA(MAX_PATH, cwd);
  g_root = std::string(cwd) + "\\out\\game_tmp";
  CreateDirectoryA(g_root.c_str(), nullptr);
  test_calls();
  test_refectio();
  test_arma();
  test_renumbered();
  test_package_row();
  CHECK(g_open_during_call == 0 && !g_calls.empty(), "game_call: the scope is closed while the game runs");
  test_draw();
  test_many_sprites();
  test_body_art();
  test_body_wasm();
  test_proof_art();
  test_refectio_wasm();
  test_spawn_owner();
  test_stats();
  test_shield_a();
  test_music_states();
  test_music_lua();
  test_music_zones_script();
  test_music_zones_body();
  test_music_zones_old_proxy(true);
  test_music_zones_old_proxy(false);
  test_shield_c();
  test_srmod();
  test_shield_fgh();
  test_box_table();
  test_box_table_many(5000);
#ifdef HOD_FORK_HOST
  test_size_table_many(5000);
#endif
  test_boxes_lua();
  test_boxes_wasm();
  test_skills_lua();
  test_skills_wasm();
  test_add_status_lua();
  test_add_status_stone_end();
  test_add_status_wasm();
  test_equip_lua();
  test_equip_wasm();
  test_grant_lua();
  test_grant_loader();
  test_grant_wasm();
  test_history_lua();
  test_menutext_lua();
  test_menutext_full();
  test_menutext_wasm();
  test_anchor_lua();
  test_anchor_wasm();
  test_menuitems_lua();
  test_menuitems_wasm();
  test_itemname_lua();
  test_itemname_wasm();
  test_hurtbox_lua();
  test_hurtbox_wasm();
  test_hurtbox_touch_lua();
#ifdef HOD_FORK_HOST
  test_hurtbox_touch_many();
#endif
  test_hurtbox_touch_wasm();
  test_smallcalls_lua();
  test_smallcalls_wasm();
  test_gunner_feedback();
  test_mastery_lua();
  test_mastery_wasm();
  test_menudraw_lua();
  test_menudraw_wasm();
  test_menuvalue_lua();
  test_menuvalue_wasm();
  test_suppress_lua();
  test_solid_lua();
  test_solid_wasm();
  test_solid_proof();
  test_aiview_table();
  test_feed();
  test_colview_table();
  test_debugview_plain();
  test_debugview_lua();
  test_overlay_script();
  test_enemies();
  test_enemies_bf();
  test_enemies_cd();
  test_enemies_e();
  test_enemies_wasm();
  test_wasm_enemy_proof();
  printf("%d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
