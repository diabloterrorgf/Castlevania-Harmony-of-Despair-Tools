// hodmod_test.exe: the offline runner of `hodtools test` (spec v0.20 F; Behaviour API follow-up B part 6). The real
// behaviour engine (tools/hodproxy/behaviour, the headers the HoD proxy is built from, with their own Lua and wasm3)
// against a mock game: no game, no proxy DLL, no compiled mod code (the mod's Lua and WebAssembly run as in the game).
// hodlib/modtest.py writes the mod's folder as the Mod Loader writes it at Start and a plain script of the tests; this
// runs each test on a fresh load of the mod and prints what happened, one line each; modtest.py compares that with
// the tests' expectations and reports. usage: hodmod_test.exe <script file>
//
// Script lines (one test after another):
//   root <folder>            the HOD_FEATURE_DATA folder (behaviour\<id>\ inside) for the next tests
//   test <name>              a new test: the mod loaded fresh (HOD_BEHAVIOUR = mod), the mock reset
//   mod <id>
//   field <name> <n|b|i|nil> <value>   a mock field of the test player (catalogue player fields, the module template's
//                            fields, the host character's fields, and the mock's own: floor_push, wall_left,
//                            wall_right, ceiling_push, atk, int, status.0-2, mastery.N (hod.mastery's points of
//                            skill index N, any character, default 0), owned.T.I (hod.owned of item kind T index I,
//                            over the fake inventory)): set before the next step
//   step <k> <event> [key=value ...]   events: stage_start, stage_end, update (dt, repeat), input (held, pressed,
//                            released), hurt (amount, elements, status; of=N: enemy N is hurt instead of the player,
//                            by a weapon's collider, by=1: the test player's), hit (of=N, hp_lost, direct=1: enemy N lost
//                            HP to that collider, or to the player itself; told at the next update, as in the game), spawn (a host character's spawn), state
//                            (phase 0 enter / 1 update / 2 exit, base, other)
//   end                      the test's end: stage_end, then the report
// Output lines: "test <name>", "loaded <0|1>", "step <k> answer <json>", "step <k> call <text>", "step <k> log <line>",
// "step <k> off", "end log <line>", "end stats <json>" (hod.debug.stats of the test: bh_debugx.h), "done <ms>". The
// mock: one player (guest 0x1000, player 1, this machine's), its fields from the field lines (defaults below), every
// game call, strike, sound, music, MP and host field write logged as a call with the mock's plain answer. A mod
// message (hod.net.send: in hodmod_test.exe the spawn event, kind 11 / sub 1, a logged call; OpenHoD sends its own) comes
// back as the game sends it to every machine, the sender's own too: the next update delivers it (net handlers, hod.debug.net's lines). hod.debug.hooks finds no
// module in memory ("unchecked").
#define NOMINMAX
#include <windows.h>
#include <cmath>
#include <cstdio>
#include <map>
#include <string>
#include <vector>
#include "bh_thread.h"   // (build.cmd's -I: tools/hodproxy/behaviour for API 1; for API 2 (HOD_FORK_HOST) OpenHoD's copy of
#include "bh_engine.h"   //  it, src/hod/behaviour/proxy/hodproxy/behaviour, whose fork blocks include ../../../bh_values.h)

#ifdef HOD_FORK_HOST
// hodmod_test2.exe (behaviour API 2): what OpenHoD's bh_host.cpp adds to the engine, as the mock's plain answers. Each
// is logged as a call; the game's own work (a stage clear, a spawned enemy, a grab) does not happen offline, so
// hod.spawned stays pending, hod.enemy_info and hod.held find nothing. The value resolvers (bh_values.h g_item_of_uuid
// and the rest) stay unset: an item or character by UUID is not found offline.
static void call_note(const char* fmt, ...);
namespace bh {
static bool g_cleared;          // (hod.clear_stage: true once per test, as in the game; false when already asked)
static int32_t g_next_ticket;   // (hod.spawn_enemy's tickets, from 1 in each test)
static void fork_mock_reset() { g_cleared = false, g_next_ticket = 0; }
// The value resolvers over the root's values.txt, which modtest.py writes ("item <uuid> <id> <official 0|1>", "char
// <uuid> <number 1-16>": the game's own and the mod's offline numbers). (The "game:" names: the engine's loader reads
// the root's kinds\game_names.txt itself, which modtest.py writes too.)
static std::map<std::string, uint32_t> g_items_by_uuid, g_chars_by_uuid;
static std::map<uint32_t, std::string> g_uuid_by_item, g_uuid_by_char;
static std::map<uint32_t, bool> g_item_off;
static bool r_item_of_uuid(const char* u, uint32_t* id) {
  auto it = g_items_by_uuid.find(u);
  return it != g_items_by_uuid.end() && (*id = it->second, true);
}
static bool r_uuid_of_item(uint32_t id, char out[37]) {
  auto it = g_uuid_by_item.find(id);
  return it != g_uuid_by_item.end() && (snprintf(out, 37, "%s", it->second.c_str()), true);
}
static bool r_item_official(uint32_t id) { return g_item_off.count(id) && g_item_off[id]; }
static bool r_item_table(uint32_t t[17]) {   // (the game image's type table: each type's first id, as test_values.cpp)
  static const uint32_t k[17] = {0, 1, 41, 51, 551, 1551, 1651, 1851, 1861, 2061, 2161, 2211, 2221, 2321, 7321, 8321, 8331};
  memcpy(t, k, sizeof k);
  return true;
}
static bool r_uuid_of_char(int id, char out[37]) {
  auto it = g_uuid_by_char.find((uint32_t)id);
  return it != g_uuid_by_char.end() && (snprintf(out, 37, "%s", it->second.c_str()), true);
}
static int r_char_official(const char* u) {
  auto it = g_chars_by_uuid.find(u);
  return it == g_chars_by_uuid.end() ? 0 : (int)it->second;
}
static std::string read_text(const std::string& path) {
  std::string s;
  if (FILE* f = fopen(path.c_str(), "rb")) {
    char b[4096];
    size_t n;
    while ((n = fread(b, 1, sizeof b, f)) > 0) s.append(b, n);
    fclose(f);
  }
  return s;
}
static void fork_values_load(const std::string& root) {
  g_items_by_uuid.clear(), g_chars_by_uuid.clear(), g_uuid_by_item.clear(), g_uuid_by_char.clear(), g_item_off.clear();
  const std::string vals = read_text(root + "\\values.txt");
  size_t at = 0;
  while (at < vals.size()) {
    size_t e = vals.find('\n', at);
    if (e == std::string::npos) e = vals.size();
    char kind[8] = "", u[64] = "";
    unsigned n = 0, off = 0;
    const int got = sscanf(vals.substr(at, e - at).c_str(), "%7s %63s %u %u", kind, u, &n, &off);
    if (got >= 3 && !strcmp(kind, "item")) {
      g_items_by_uuid[u] = n, g_item_off[n] = off != 0;
      if (!g_uuid_by_item.count(n)) g_uuid_by_item[n] = u;
    } else if (got >= 3 && !strcmp(kind, "char")) {
      g_chars_by_uuid[u] = n;
      if (!g_uuid_by_char.count(n)) g_uuid_by_char[n] = u;
    }
    at = e + 1;
  }
  bhfork::g_item_of_uuid = &r_item_of_uuid, bhfork::g_uuid_of_item = &r_uuid_of_item;
  bhfork::g_item_official = &r_item_official, bhfork::g_uuid_of_char = &r_uuid_of_char;
  bhfork::g_char_official = &r_char_official, bhfork::g_item_table = &r_item_table;
}
static void spawn_lines_publish() {}
static void stage_objects_publish() {}
static void stage_objects_here(int32_t) {}
static int api_clear_stage(lua_State* L) {
  call_note("clear_stage");
  lua_pushboolean(L, !g_cleared);
  g_cleared = true;
  return 1;
}
static int api_next_chapter(lua_State* L) {   // (the runner's stage is no Survival: taken)
  call_note("next_chapter %s", lua_isnoneornil(L, 1) ? "none" : luaL_checkstring(L, 1));
  lua_pushboolean(L, true);
  return 1;
}
static int api_skeletons_go_on(lua_State* L) {   // (the runner's stage is no Survival: taken)
  const bool on = lua_isnoneornil(L, 1) || lua_toboolean(L, 1);
  call_note("skeletons_go_on %s", on ? "true" : "false");
  lua_pushboolean(L, true);
  return 1;
}
static int api_end_survival(lua_State* L) {   // (checked as bh_survivalend.h does, and noted: there is no round here)
  if (lua_type(L, 1) == LUA_TTABLE) {
    int n = 0;
    for (lua_pushnil(L); lua_next(L, 1); lua_pop(L, 1), ++n) {
      int ok = 0, okp = 0;
      const lua_Integer member = lua_isinteger(L, -2) ? lua_tointegerx(L, -2, &ok) : 0, points = lua_tointegerx(L, -1, &okp);
      if (!ok || member < 1 || member > 255) return luaL_error(L, "hod.end_survival: a key must be a player's p.index");
      if (!okp || points < 0 || points > 99999) return luaL_error(L, "hod.end_survival: points are whole numbers 0 .. 99999");
    }
    call_note("end_survival points for %d", n);
  } else if (!lua_isnoneornil(L, 1)) {
    if (!lm_to_handle(L, 1, K_PLAYER)) return luaL_error(L, "hod.end_survival: a player, or a table {[p.index] = points}");
    call_note("end_survival a winner");
  } else {
    call_note("end_survival");
  }
  lua_pushboolean(L, 1);
  return 1;
}
static int32_t spawn_note(const char* kind, size_t n, double x, double y, int facing) {
  call_note("spawn_enemy %.*s x=%g y=%g facing=%d", (int)n, kind, x, y, facing);
  return ++g_next_ticket;
}
static int api_spawn_enemy(lua_State* L) {
  size_t n = 0;
  const char* kind = luaL_checklstring(L, 1, &n);
  const double x = luaL_checknumber(L, 2), y = luaL_checknumber(L, 3);
  int facing = 1;
  if (!lua_isnoneornil(L, 4)) {
    luaL_checktype(L, 4, LUA_TTABLE);
    if (lua_getfield(L, 4, "facing") != LUA_TNIL) facing = (int)luaL_checkinteger(L, -1);
    lua_pop(L, 1);
    if (facing != 1 && facing != -1) return luaL_error(L, "hod.spawn_enemy: facing must be 1 or -1");
  }
  lua_pushinteger(L, spawn_note(kind, n, x, y, facing));
  return 1;
}
static int api_spawned(lua_State* L) {   // (pending: no enemy is made offline)
  luaL_checkinteger(L, 1);
  lua_pushnil(L);
  return 1;
}
// (bh_stageorder.h's argument checks; no level is loaded offline, so any name is taken)
static int api_switch(lua_State* L) {
  const char* name = luaL_checkstring(L, 1);
  if (!lua_isnoneornil(L, 2)) luaL_checktype(L, 2, LUA_TBOOLEAN);
  call_note("switch %s %s", name, lua_isnoneornil(L, 2) ? "other" : lua_toboolean(L, 2) ? "on" : "off");
  lua_pushboolean(L, 1);
  return 1;
}
static int api_switched(lua_State* L) {   // (nil: not known)
  luaL_checkstring(L, 1);
  lua_pushnil(L);
  return 1;
}
static int blocks_note(lua_State* L, const char* what, int args) {
  double v[6] = {};
  for (int i = 0; i < args; i++) v[i] = luaL_checknumber(L, i + 1);
  call_note("%s x0=%g y0=%g x1=%g y1=%g", what, v[0], v[1], v[2], v[3]);
  lua_pushboolean(L, 1);
  return 1;
}
static int api_copy_blocks(lua_State* L) { return blocks_note(L, "copy_blocks", 6); }
static int api_clear_blocks(lua_State* L) { return blocks_note(L, "clear_blocks", 4); }
static int api_restore_blocks(lua_State* L) { return blocks_note(L, "restore_blocks", 4); }
static int api_enemy_info(lua_State* L) {
  call_note("enemy_info");
  lua_pushnil(L);
  return 1;
}
static int api_pick_up_hint(lua_State* L) {
  if (!lm_to_handle(L, 1, K_PLAYER)) return luaL_error(L, "hod.pick_up_hint: the argument must be a player");
  call_note("pick_up_hint");
  lua_pushstring(L, "shown");
  return 1;
}
static int api_break_thing(lua_State* L) {   // (no level's things here)
  if (!lm_to_handle(L, 1, K_ENEMY)) return luaL_error(L, "hod.break_thing: the argument must be an enemy");
  call_note("break_thing");
  lua_pushboolean(L, 0);
  return 1;
}
static int grab_note(lua_State* L, const char* what) {
  call_note("%s", what);
  lua_pushboolean(L, 1);
  return 1;
}
static int api_grab(lua_State* L) {
  if (!lm_to_handle(L, 2, K_ENEMY) && !lm_to_handle(L, 2, K_ACTOR))
    return luaL_error(L, "hod.grab: the second argument must be an enemy or a thing of hod.things");
  return grab_note(L, "grab");
}
static int api_grab_offset(lua_State* L) {
  const double x = luaL_checknumber(L, 2), y = luaL_checknumber(L, 3);
  call_note("grab_offset x=%g y=%g", x, y);
  lua_pushboolean(L, 1);
  return 1;
}
static int api_throw(lua_State* L) { return grab_note(L, "throw"); }
static int api_release(lua_State* L) { return grab_note(L, "release"); }
static int api_held(lua_State* L) {
  lua_pushnil(L);
  return 1;
}
static int api_things(lua_State* L) {   // (no candle stands in the mock's stage)
  luaL_checktype(L, 1, LUA_TTABLE);
  call_note("things");
  lua_newtable(L);
  return 1;
}
m3ApiRawFunction(wapi_spawn_enemy) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(const char*, kind);
  m3ApiGetArg(int32_t, len);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  m3ApiGetArg(int32_t, facing);
  m3ApiGetArg(int32_t, param);
  (void)param;
  if (len < 0 || len > 64) m3ApiTrap("hod.spawn_enemy: the kind is 0 .. 64 bytes");
  m3ApiCheckMem(kind, (size_t)len);
  if (facing != 1 && facing != -1) m3ApiTrap("hod.spawn_enemy: facing must be 1 or -1");
  m3ApiReturn(spawn_note(kind, (size_t)len, x, y, facing));
}
m3ApiRawFunction(wapi_spawned) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, t);
  (void)t;
  m3ApiReturn(0);
}
m3ApiRawFunction(wapi_enemy_info) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, we);
  m3ApiGetArgMem(uint8_t*, dst);
  m3ApiGetArg(int32_t, len);
  (void)we;
  if (len < 0) m3ApiTrap("hod.enemy_info: negative buffer length");
  m3ApiCheckMem(dst, (size_t)len);
  call_note("enemy_info");
  m3ApiReturn(0);
}
m3ApiRawFunction(wapi_grab) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(int32_t, we);
  (void)wh, (void)we;
  call_note("grab");
  m3ApiReturn(1);
}
m3ApiRawFunction(wapi_grab_offset) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  (void)wh;
  call_note("grab_offset x=%g y=%g", x, y);
  m3ApiReturn(1);
}
m3ApiRawFunction(wapi_throw_held) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArgMem(const uint8_t*, src);
  m3ApiGetArg(int32_t, len);
  (void)wh;
  if (len != 96) m3ApiTrap("hod.throw_held: the block is 96 bytes");
  m3ApiCheckMem(src, 96);
  call_note("throw");
  m3ApiReturn(1);
}
m3ApiRawFunction(wapi_release_held) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  (void)wh;
  call_note("release");
  m3ApiReturn(1);
}
m3ApiRawFunction(wapi_held) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArgMem(uint8_t*, dst);
  (void)wh;
  m3ApiCheckMem(dst, 4);
  memset(dst, 0, 4);
  m3ApiReturn(0);
}
m3ApiRawFunction(wapi_things) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(double, x);
  (void)x;
  call_note("things");
  m3ApiReturn(0);
}
}  // namespace bh
#endif

using namespace bh;

static const uint32_t kGuest = 0x1000;
static const uint32_t kWeapon = 0x2000, kEnemies = 0x3000;   // a weapon's collider; enemy N is kEnemies + N * 16
static uint8_t g_fake_base[16];
static int g_ctx_tag;
struct Val {
  double v;
  int ty;   // 0 number, 1 boolean, 2 integer
};
static std::map<std::string, Val> g_f;   // the test player's fields
static std::vector<std::string> g_lines;   // the engine's log lines since the last report
static std::vector<std::string> g_calls;   // the mock's calls since the last report
static SRWLOCK g_lk = SRWLOCK_INIT;

static void sink(const char* line) {
  AcquireSRWLockExclusive(&g_lk);
  g_lines.push_back(line);
  ReleaseSRWLockExclusive(&g_lk);
}
static void call_note(const char* fmt, ...) {
  char b[256];
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(b, sizeof b, fmt, ap);
  va_end(ap);
  AcquireSRWLockExclusive(&g_lk);
  g_calls.push_back(b);
  ReleaseSRWLockExclusive(&g_lk);
}
static bool fget(const std::string& n, double* out, int* ty = nullptr) {
  auto it = g_f.find(n);
  if (it == g_f.end()) return false;
  *out = it->second.v;
  if (ty) *ty = it->second.ty;
  return true;
}
static double fnum(const char* n, double def) {
  double v = def;
  fget(n, &v);
  return v;
}
static void fset(const std::string& n, double v, int ty) { g_f[n] = {v, ty}; }
static void fields_reset() {
  g_f.clear();
  fset("hp", 100, 0), fset("hp_max", 100, 0), fset("mp", 50, 0), fset("mp_max", 50, 0), fset("is_local", 1, 1), fset("alive", 1, 1);
  fset("index", 0, 2), fset("x", 100, 0), fset("y", 200, 0), fset("feet_x", 100, 0), fset("feet_y", 222, 0);
  fset("facing", 1, 2), fset("scale_x", 1, 0), fset("scale_y", 1, 0), fset("guard", 0, 2), fset("held", 0, 2);
  fset("character", 1, 2), fset("playtime", 0, 2);
}

// The catalogue's name of a player field id (kPlayerFields, "equip.N")
static std::string pf_name(int field) {
  if (field >= PF_EQUIP0 && field < PF_EQUIP0 + 15) return "equip." + std::to_string(field - PF_EQUIP0);
  for (const auto& f : kPlayerFields)
    if (f.field == field) return f.name;
  return "";
}
// The name of a host field (obj, off): the first template field there, else "obj<o>+<off>"
static std::string host_name(int obj, uint32_t off) {
  if (obj == charhost::FO_BODY && off == 336) return "velocity.x";
  if (obj == charhost::FO_BODY && off == 340) return "velocity.y";
  for (int i = 0; i < charhost::kNumTemplates; i++)
    for (int k = 0; k < charhost::kTemplates[i].nfields; k++)
      if (charhost::kTemplates[i].fields[k].obj == obj && charhost::kTemplates[i].fields[k].off == off)
        return charhost::kTemplates[i].fields[k].name;
  return "obj" + std::to_string(obj) + "+" + std::to_string(off);
}

static const char* const kFnNames[GF_COUNT] = {"recover", "add_mastery", "skill_power", "int_total", "hearts",
                                               "floor_push", "wall_left", "wall_right", "spawn_event", "ceiling_push",
                                               "item_row", "weapon_atk", "has_status", "cure_status", "equip",
                                               "weapon_base_atk", "drain_hp", "clear_shots", "martial", "modify_item", "hurt_self",
                                               "str_total", "def_total", "lck_total", "con_total", "mnd_total"};
// hod.modify_item's fake inventory: a count per item id (0 at each test's start), the game's clamps (0..9) applied at
// the drain; hod.owned reads it (an id, or a type and index the mod declared in its `items` data)
static std::map<int, int> g_inv;
static LoadedMod* g_mod;
static bool mock_call(void*, uint8_t*, GameFn fn, const uint64_t* a, int n, const double* f1, uint64_t* r3,
                      double* f1_out) {
  char args[160] = "";
  size_t k = 0;
  for (int i = 0; i < n && k + 24 < sizeof args; i++)
    k += (size_t)snprintf(args + k, sizeof args - k, " %lld", (long long)(int64_t)a[i]);
  if (f1) snprintf(args + k, sizeof args - k, " f1=%g", *f1);
  call_note("call %s%s", fn < GF_COUNT ? kFnNames[fn] : "?", args);
  switch (fn) {
    case GF_SPAWN_EVENT:   // (a mod message: the game's spawn-event hook sees it on this machine too)
      if (n >= 8 && a[2] == 11 && a[3] == 1) ev_net_seen((uint32_t)a[0], (uint32_t)a[1], (uint32_t)a[6], (uint32_t)a[7]);
      return true;
    case GF_RECOVER: fset("hp", fnum("hp", 0) + (f1 ? *f1 : 0), 0); return true;
    case GF_HEARTS: fset("mp", fnum("mp", 0) + (f1 ? *f1 : 0), 0); return true;
    case GF_DRAIN_HP: fset("hp", std::fmax(1, fnum("hp", 0) - (f1 ? *f1 : 0)), 0); return true;
    case GF_HURT_SELF: {   // (the game's damage, roughly: whole HP; at least 1 left unless lethal; no DEF here)
      double hp = fnum("hp", 0), left = hp - std::floor(f1 ? *f1 : 0);
      if (n < 2 || !((uint32_t)a[1] & kHurtLethal)) left = std::fmax(left, std::fmin(hp, 1));
      fset("hp", left, 0);
      if (r3) *r3 = 0;
      return true;
    }
    case GF_FLOOR_PUSH: return r3 && (*r3 = (uint32_t)(int32_t)fnum("floor_push", 0), true);
    case GF_CEILING_PUSH: return r3 && (*r3 = (uint32_t)(int32_t)fnum("ceiling_push", 0), true);
    case GF_WALL_LEFT: return r3 && (*r3 = (uint32_t)(int32_t)fnum("wall_left", 0), true);
    case GF_WALL_RIGHT: return r3 && (*r3 = (uint32_t)(int32_t)fnum("wall_right", 0), true);
    case GF_ITEM_ROW: return r3 && (*r3 = 1, true);
    case GF_WEAPON_ATK: case GF_WEAPON_BASE_ATK: return f1_out && (*f1_out = fnum("atk", 50), true);
    case GF_INT_TOTAL: return f1_out && (*f1_out = fnum("int", 20), true);
    case GF_STR_TOTAL: return f1_out && (*f1_out = fnum("str", 20), true);   // (v0.55 stat getters)
    case GF_DEF_TOTAL: return f1_out && (*f1_out = fnum("def", 20), true);
    case GF_LCK_TOTAL: return f1_out && (*f1_out = fnum("lck", 20), true);
    case GF_CON_TOTAL: return f1_out && (*f1_out = fnum("con", 20), true);   // (v0.60)
    case GF_MND_TOTAL: return f1_out && (*f1_out = fnum("mnd", 20), true);
    case GF_SKILL_POWER: return f1_out && (*f1_out = fnum("skill_power", 100), true);
    case GF_HAS_STATUS: return r3 && (*r3 = n > 1 ? (uint32_t)fnum(("status." + std::to_string(a[1])).c_str(), 0) : 0, true);
    case GF_EQUIP: return r3 && (*r3 = 1, true);
    case GF_MODIFY_ITEM: {
      if (n < 4) return false;
      int id = (int)a[2], change = (int32_t)(uint32_t)a[3], have = g_inv[id];
      int now = change > 0 ? (std::min)(9, have + change) : (std::max)(0, have + change);
      g_inv[id] = now;
      call_note("modify_item %d %+d -> %d", id, now - have, now);
      return r3 && (*r3 = now != have, true);
    }
    default: if (r3) *r3 = 0; return true;
  }
}
#ifdef HOD_FORK_HOST
static int mock_ext_byte(uint32_t id) { return g_inv[(int)id] << 4; }   // (a mod's item: OpenHoD's own store, the same fake inventory)
#endif
static int mock_owned(uint8_t*, int type, int index) {
  double v = 0;
  if (type >= 1 && fget("owned." + std::to_string(type) + "." + std::to_string(index), &v)) return (int)v;
  if (type == -1) return index >= 1 && index <= 0x208A ? g_inv[index] : -1;
  for (int i = 0; g_mod && i < g_mod->mod.ngrants; i++)
    if (g_mod->mod.grants[i].type == type && g_mod->mod.grants[i].index == index) return g_inv[g_mod->mod.grants[i].id];
  return type >= 1 && type <= 15 && index >= 0 ? 0 : -1;
}
// hod.mastery (v0.69): the field mastery.<index> for every character (one fake save), 0 when not set; no word past 49
static int64_t mock_saved_mastery(uint8_t*, int character, int index) {
  double v = 0;
  if (character < 1 || character > 16 || index < 0 || index >= 50) return -1;
  return fget("mastery." + std::to_string(index), &v) && v >= 0 ? (int64_t)v : 0;
}
static bool mock_field(uint8_t*, uint32_t g, int field, double* out) {
  if (g != kGuest) return false;
  if (field == PF_HANDLE) return *out = 1, true;   // (no field of the catalogue: skill_power and add_mastery need the player to have one)
  std::string n = pf_name(field);
  return !n.empty() && fget(n, out);
}
static bool mock_tmpl(uint8_t*, uint32_t g, const char* name, size_t n, double* out, int* type) {
  if (g != kGuest) return false;
  int ty = 0;
  if (!fget(std::string(name, n), out, &ty)) return false;
  *type = ty;
  return true;
}
static bool mock_set_mp(uint8_t*, uint32_t g, double mp) {
  call_note("set mp=%g", mp);
  return g == kGuest && (fset("mp", mp, 0), true);
}
static int mock_players(uint8_t*, uint32_t* out, int max) { return max > 0 ? (out[0] = kGuest, 1) : 0; }
static bool mock_stage(uint8_t*, double* w, double* h) {
  *w = fnum("stage_w", 2048), *h = fnum("stage_h", 1024);
  return true;
}
static int mock_sound(void*, uint8_t*, const char* cue, double, double) { return call_note("sound %s", cue), 1; }
static int mock_sound_all(void*, uint8_t*, const char* cue, uint32_t*) { return call_note("sound_everywhere %s", cue), 1; }
static int mock_music(void*, uint8_t*, const char* cue) { return call_note("music %s", cue), 1; }
static int mock_strike(void*, uint8_t*, const StrikeReq& r) {
  call_note("strike power=%g x=%g y=%g hw=%d hh=%d elements=%u", r.power, r.x, r.y, r.hw, r.hh, r.elements);
  return 1;
}
static bool mock_host_rd(uint8_t*, uint32_t g, int obj, uint32_t off, int, double* out) {
  return g == kGuest && fget(host_name(obj, off), out);
}
static bool mock_host_wr(uint8_t*, uint32_t g, int obj, uint32_t off, int, double v) {
  if (g != kGuest) return false;
  std::string n = host_name(obj, off);
  call_note("set %s=%g", n.c_str(), v);
  int ty = 0;
  double old = 0;
  fget(n, &old, &ty);
  fset(n, v, ty);
  return true;
}

static void reset_engine() {
  for (int i = 0; i < g_nmods; i++) loaded_free(g_mods[i]);
  g_nmods = 0;
  g_frame_no = 0;
  g_frame_done = 0;
  g_tick_acc = 0;
  reload_reset();
}
static void flush(const char* head, const char* modid) {
  AcquireSRWLockExclusive(&g_lk);
  std::vector<std::string> lines, calls;
  lines.swap(g_lines);
  calls.swap(g_calls);
  ReleaseSRWLockExclusive(&g_lk);
  size_t ml = strlen(modid);
  for (auto& c : calls) printf("%s call %s\n", head, c.c_str());
  for (auto& l : lines) {
    bool mine = l.size() > ml + 1 && !l.compare(0, ml, modid) && l[ml] == ':';
    printf("%s %s %s\n", head, mine ? "log" : "proxy", l.c_str());
  }
}

static std::map<std::string, std::string> kv(const std::vector<std::string>& tok, size_t from) {
  std::map<std::string, std::string> m;
  for (size_t i = from; i < tok.size(); i++) {
    size_t e = tok[i].find('=');
    if (e != std::string::npos) m[tok[i].substr(0, e)] = tok[i].substr(e + 1);
  }
  return m;
}
static double num(const std::map<std::string, std::string>& m, const char* k, double def) {
  auto it = m.find(k);
  return it == m.end() ? def : atof(it->second.c_str());
}

int main(int argc, char** argv) {
  setvbuf(stdout, nullptr, _IOFBF, 1 << 16);
  if (argc < 2) {
    printf("usage: hodmod_test.exe <script file>\n");
    return 2;
  }
  FILE* f = fopen(argv[1], "rb");
  if (!f) {
    printf("error cannot read %s\n", argv[1]);
    return 2;
  }
  std::vector<std::string> script;
  char buf[4096];
  while (fgets(buf, sizeof buf, f)) {
    size_t n = strlen(buf);
    while (n && (buf[n - 1] == '\n' || buf[n - 1] == '\r')) buf[--n] = 0;
    script.push_back(buf);
  }
  fclose(f);
  thread_init();
  clock_calibrate();
  handles_init(g_handles, 1u << 16);
  g_game = {};
  g_game.call = &mock_call;
  g_game.field = &mock_field;
  g_game.owned = &mock_owned;
#ifdef HOD_FORK_HOST
  bhfork::g_item_ext_byte = &mock_ext_byte;
#endif
  g_game.saved_mastery = &mock_saved_mastery;
  g_game.player_tmpl = &mock_tmpl;
  g_game.set_mp = &mock_set_mp;
  g_game.players = &mock_players;
  g_game.stage_size = &mock_stage;
  g_game.sound = &mock_sound;
  g_game.sound_all = &mock_sound_all;
  g_game.music = &mock_music;
  g_game.strike = &mock_strike;
  g_game.host_rd = &mock_host_rd;
  g_game.host_wr = &mock_host_wr;
  std::string root, modid, name;
  LoadedMod* m = nullptr;
  bool in_test = false, said_off = false;
  int64_t t0 = 0;
  for (const std::string& line : script) {
    std::vector<std::string> tok;
    for (size_t i = 0; i < line.size();) {
      size_t j = line.find(' ', i);
      if (j == std::string::npos) j = line.size();
      if (j > i) tok.push_back(line.substr(i, j - i));
      i = j + 1;
    }
    if (tok.empty()) continue;
    const std::string& w = tok[0];
    std::string rest = line.size() > w.size() + 1 ? line.substr(w.size() + 1) : "";
    if (w == "root") {
      root = rest;
#ifdef HOD_FORK_HOST
      fork_values_load(root);
#endif
    } else if (w == "mod") {
      modid = rest;
    } else if (w == "test") {
      name = rest;
      reset_engine();
      fields_reset();
      g_inv.clear(), g_mod = nullptr;
#ifdef HOD_FORK_HOST
      fork_mock_reset();
#endif
      AcquireSRWLockExclusive(&g_lk);
      g_lines.clear(), g_calls.clear();
      ReleaseSRWLockExclusive(&g_lk);
      SetEnvironmentVariableA("HOD_BEHAVIOUR", modid.c_str());
      SetEnvironmentVariableA("HOD_FEATURE_DATA", root.c_str());
      t0 = qpc_now();
      printf("test %s\n", name.c_str());
      load_mods(kApiVersion, sink);   // (1, or 2 in hodmod_test2.exe: bh_api.h)
      m = nullptr;
      for (int i = 0; i < g_nmods; i++)
        if (!strcmp(g_mods[i]->mod.id, modid.c_str())) m = g_mods[i];
      g_mod = m;
      bool on = m && !m->mod.off.load();
      printf("loaded %d\n", on ? 1 : 0);
      flush("load", modid.c_str());
      in_test = on, said_off = false;
    } else if (w == "field" && tok.size() >= 4 && in_test) {
      if (tok[2] == "nil") g_f.erase(tok[1]);
      else fset(tok[1], atof(tok[3].c_str()), tok[2] == "b" ? 1 : tok[2] == "i" ? 2 : 0);
    } else if (w == "step" && tok.size() >= 3 && in_test) {
      std::string head = "step " + tok[1];
      const std::string& ev = tok[2];
      auto a = kv(tok, 3);
      GameScope scope(&g_ctx_tag, g_fake_base);
      if (ev == "stage_start") {
#ifdef HOD_FORK_HOST
        ev_stage_enter();   // (OpenHoD's bh_stagestart.h: the stage task's enter comes first, or ev_stage_start does nothing;
        GameScope none(nullptr, nullptr);   //  its handlers run with no game scope there: game calls answer nil)
#endif
        ev_stage_start();
      } else if (ev == "stage_end") {
        GameScope none(nullptr, nullptr);   // (the game's stage leave opens none: bh_host.cpp bh_stage_leave, hodproxy.cpp h_stage_leave)
        ev_stage_end();
      } else if (ev == "update") {
        int n = (int)num(a, "repeat", 1);
        double dt = num(a, "dt", 1.0 / 60);
        for (int i = 0; i < n && !m->mod.off.load(); i++) {
          {
            GameScope none(nullptr, nullptr);   // (the stage task's update opens none: bh_host.cpp bh_stage_update, hodproxy.cpp
            ev_frame_mark();                    //  h_stage_update; the hit, spawn and net handlers queued before it run here: game calls answer nil)
          }
          ev_before_update(dt, kGuest, 0);
          ev_player_update(dt, kGuest, 0, (float)fnum("hp", NAN));
        }
      } else if (ev == "input") {
        uint32_t held = (uint32_t)num(a, "held", 0), pressed = (uint32_t)num(a, "pressed", held),
                 released = (uint32_t)num(a, "released", 0);
        bool consume = false;
        ev_input(kGuest, 0, &held, &pressed, &released, &consume);
        // (as features.h behaviour_input: hod.input.suppress, then the holds and injections, then the read is recorded)
        uint32_t mask = isup_take(kGuest);
        if (consume) held = pressed = released = 0;
        else held &= ~mask, pressed &= ~mask, released &= ~mask;
        iinj_apply_record(kGuest, &held, &pressed, &released);
        fset("held", held, 2);
        printf("%s answer {\"held\": %u, \"pressed\": %u, \"released\": %u, \"consume\": %s}\n", head.c_str(), held,
               pressed, released, consume ? "true" : "false");
      } else if (ev == "hurt") {
        double amount = num(a, "amount", 10);
        uint32_t bits = (uint32_t)num(a, "elements", 0) | (uint32_t)num(a, "status", 0);
        bool cancel = false;
        if (int of = (int)num(a, "of", 0))
          ev_hurt(kEnemies + of * 16, K_ENEMY, kWeapon, K_SHOT, &amount, &bits, &cancel, nullptr,
                  num(a, "by", 0) != 0 ? kGuest : 0);
        else
          ev_hurt(kGuest, K_PLAYER, 0, K_NONE, &amount, &bits, &cancel);
        printf("%s answer {\"amount\": %.17g, \"cancel\": %s}\n", head.c_str(), amount, cancel ? "true" : "false");
      } else if (ev == "hit") {
        bool direct = num(a, "direct", 0) != 0;
        ev_obj_hit(direct ? kGuest : kWeapon, direct ? K_PLAYER : K_SHOT, kEnemies + (int)num(a, "of", 1) * 16, K_ENEMY,
                   (float)num(a, "hp_lost", 10), 0);
      } else if (ev == "cast") {   // (a skill used: the cast event and the claims; answered "handled", the game's launcher
        // gets to the frame it leaves the hand: cast_fire, which the next update gives to the scripts)
        int kind = (int)num(a, "kind", 0), index = (int)num(a, "index", 0), level = (int)num(a, "level", 0);
        int got = ev_cast(kGuest, 0, kind, index, level);
        if (got == CAST_HANDLED)
          ev_cast_fire(kGuest, 0, kind, index, level, num(a, "x", fnum("x", 0)), num(a, "y", fnum("y", 0)),
                       (int)num(a, "dir", 1));
        printf("%s answer {\"result\": \"%s\"}\n", head.c_str(),
               got == CAST_HANDLED ? "handled" : got == CAST_REFUSE ? "refuse" : "native");
      } else if (ev == "spawn") {
        char_spawn(kGuest, 0, (int)fnum("character", 1));
      } else if (ev == "state") {
        CharRun r = char_state(kGuest, 0, (int)fnum("character", 1), (int)num(a, "phase", 1), (int)num(a, "base", 0),
                               (int)num(a, "other", 0), num(a, "dt", 1.0 / 60));
        (void)r;
      } else {
        printf("%s error unknown event %s\n", head.c_str(), ev.c_str());
      }
      flush(head.c_str(), modid.c_str());
      std::string fj = "{";
      for (auto& kvp : g_f) {
        char v[48];
        if (kvp.second.ty == 1) snprintf(v, sizeof v, "%s", kvp.second.v != 0 ? "true" : "false");
        else if (kvp.second.ty == 2) snprintf(v, sizeof v, "%lld", (long long)kvp.second.v);
        else if (std::isfinite(kvp.second.v)) snprintf(v, sizeof v, "%.17g", kvp.second.v);
        else snprintf(v, sizeof v, "null");
        fj += (fj.size() > 1 ? ", \"" : "\"") + kvp.first + "\": " + v;
      }
      printf("%s fields %s}\n", head.c_str(), fj.c_str());
      if (m->mod.off.load() && !said_off) {
        said_off = true;
        printf("%s off\n", head.c_str());
      }
    } else if (w == "end" && in_test) {
      ev_stage_end();   // (no game scope, as the stage_end step)
      flush("end", modid.c_str());
      {
        static char sj[kDxStatsJsonMax + 1];
        DxJson j = {sj, sizeof sj, 0};
        sj[0] = 0;
        dx_stats_json(m->mod, j, kDxStatsJsonMax);
        printf("end stats %s\n", sj);
      }
      if (m->mod.off.load() && !said_off) printf("end off\n");
      printf("done %.1f\n", qpc_to_ms(qpc_now() - t0));
      in_test = false;
    } else if (w == "end") {
      printf("done 0\n");
    }
  }
  reset_engine();
  fflush(stdout);
  return 0;
}
