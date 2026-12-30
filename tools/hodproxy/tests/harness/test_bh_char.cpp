// Tests of the host characters' engine half (behaviour/bh_character.h, spec v0.23 B-G, H5) against a mock game: three
// players, 0x1000 this machine's on host seat 13, 0x2000 a remote copy of seat 13, 0x3000 this machine's Simon (10).
// The proxy's entry points (char_spawn, char_state, char_state_change, char_command, char_off_groups) are called as
// charhost.h calls them. Run from tools\hodproxy\tests\harness (writes out\char_tmp).
#include <windows.h>
#include <cmath>
#include <cstdio>
#include <map>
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
static std::string g_root;
static uint8_t g_fake_base[16];
static int g_ctx_tag;

struct FakeP {
  uint32_t guest;
  bool local;
  int index, seat;
  std::map<uint64_t, double> mem;   // ((obj << 32) | off) -> value
};
static FakeP g_p[3];
static FakeP* fake(uint32_t g) {
  for (auto& p : g_p)
    if (p.guest == g) return &p;
  return nullptr;
}
static double& at(FakeP& p, int obj, uint32_t off) { return p.mem[((uint64_t)obj << 32) | off]; }
struct SpawnEv {   // (the spawn events the engine sent: the state record)
  uint64_t a[8];
  double f1;
};
static std::vector<SpawnEv> g_spawn;
static bool mock_call(void*, uint8_t*, GameFn fn, const uint64_t* a, int n, const double* f1, uint64_t*, double*) {
  if (fn != GF_SPAWN_EVENT || n != 8) return false;
  SpawnEv e;
  memcpy(e.a, a, sizeof e.a);
  e.f1 = f1 ? *f1 : 0;
  g_spawn.push_back(e);
  return true;
}
static bool mock_field(uint8_t* base, uint32_t g, int f, double* out) {
  FakeP* p = base == g_fake_base ? fake(g) : nullptr;
  if (!p) return false;
  switch (f) {
    case PF_HP: *out = 100; return true;
    case PF_HP_MAX: *out = 200; return true;
    case PF_MP: *out = 50; return true;
    case PF_LOCAL: *out = p->local; return true;
    case PF_ALIVE: *out = 1; return true;
    case PF_NUMBER: *out = p->index; return true;
    case PF_X: *out = 100; return true;
    case PF_Y: *out = 200; return true;
    case PF_FACING: *out = 1; return true;
    case PF_CHARACTER: *out = p->seat; return true;
    default: return false;
  }
}
static int mock_players(uint8_t* base, uint32_t* out, int max) {
  int n = 0;
  for (auto& p : g_p)
    if (base == g_fake_base && n < max) out[n++] = p.guest;
  return n;
}
static int g_nstrike_calls;
static int mock_strike(void*, uint8_t* base, const StrikeReq&) { return base == g_fake_base ? (g_nstrike_calls++, 1) : 0; }
static bool mock_host_rd(uint8_t* base, uint32_t g, int obj, uint32_t off, int, double* out) {
  FakeP* p = base == g_fake_base ? fake(g) : nullptr;
  if (!p) return false;
  *out = at(*p, obj, off);
  return true;
}
static bool mock_host_wr(uint8_t* base, uint32_t g, int obj, uint32_t off, int, double v) {
  FakeP* p = base == g_fake_base ? fake(g) : nullptr;
  if (!p) return false;
  at(*p, obj, off) = v;
  return true;
}

static void players_reset() {
  for (int i = 0; i < 3; i++) {
    g_p[i].guest = 0x1000u * (i + 1);
    g_p[i].local = i != 1;
    g_p[i].index = i;
    g_p[i].seat = i == 2 ? 10 : 13;
    g_p[i].mem.clear();
    at(g_p[i], charhost::FO_CTRL, 572) = 1;      // state: stand
    at(g_p[i], charhost::FO_CTRL, 308) = 0;      // air_mode: ground
    at(g_p[i], charhost::FO_BODY, 316) = 90;     // walk_base
    at(g_p[i], charhost::FO_JUMP, 28) = -290;    // jump_vy
    at(g_p[i], charhost::FO_CTRL, 708) = 313.6;  // jump_g
  }
}
static void frame(double dt = 1.0 / 60) {
  ev_frame_mark();
  for (auto& p : g_p) {
    GameScope s(&g_ctx_tag, g_fake_base);
    ev_before_update(dt, p.guest, p.index);
    ev_player_update(dt, p.guest, p.index, 100.f);
  }
}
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
static bool has(const char* s) { return g_log.find(s) != std::string::npos; }
static int count_of(const char* s) {
  int n = 0;
  for (size_t at = g_log.find(s); at != std::string::npos; at = g_log.find(s, at + 1)) n++;
  return n;
}
static CharRun state(int who, int phase, int base, int other = 0) {
  GameScope s(&g_ctx_tag, g_fake_base);
  return char_state(g_p[who].guest, g_p[who].index, g_p[who].seat, phase, base, other, 1.0 / 60);
}
static void spawn(int who) {
  GameScope s(&g_ctx_tag, g_fake_base);
  char_spawn(g_p[who].guest, g_p[who].index, g_p[who].seat);
}

// --- the smoke mod (tools/hodproxy/behaviour/proof/proof-nathan-host/smoke): the runner's first H5 check ----------------
static void test_smoke() {
  std::string src = "..\\..\\..\\..\\tools\\hodproxy\\behaviour\\proof\\proof-nathan-host\\smoke\\", d = mod_dir("smoke");
  for (const char* f : {"behaviour.txt", "main.lua"}) {
    std::string t = read_text(src + f);
    CHECK(!t.empty(), "smoke file read");
    write_text(d + "\\" + f, t);
  }
  players_reset();
  CHECK(run("smoke") == 1, "smoke: loads");
  LoadedMod* m = find("smoke");
  CHECK(m && !m->mod.off.load(), "smoke: on");
  if (!m || m->mod.off.load()) {
    printf("%s", g_log.c_str());
    return;
  }
  HostChar& c = m->mod.chars[0];
  CHECK(c.tmpl_index == 0 && c.nstates == 1 && c.states[0].slot == 0 && !strcmp(c.states[0].id, "push"),
        "smoke: one script state, slot 37");
  CHECK(char_seat_template(13) && !strcmp(char_seat_template(13)->name, "simon"), "seat 13: host:simon");
  CHECK(!char_of_seat(12) && !char_seat_template(12), "seat 12: no host character");
  spawn(0);
  spawn(1);
  CHECK(has("smoke: spawn character=smoke seat=13 walk_base=90.0 atk=nil grounded=true local=true"), "spawn line (local)");
  CHECK(has("smoke: spawn character=smoke seat=13 walk_base=90.0 atk=nil grounded=true local=false"), "spawn line (remote)");
  CHECK(m->mod.budget.char_owners.load() == 1u, "the character owner class: the local host player only");
  if (!has("smoke: spawn character=smoke seat=13 walk_base=90.0 atk=nil grounded=true local=true")) printf("--- log\n%s---\n", g_log.c_str());
  // 2 s, then every 4 s: set_state(p, "push") for the local one
  for (int i = 0; i < 60 * 2 + 4 * 60 + 5; i++) frame();
  CHECK(at(g_p[0], charhost::FO_CTRL, 580) == 37 && at(g_p[0], charhost::FO_CTRL, 588) == 0, "set_state: next state 37");
  CHECK(at(g_p[1], charhost::FO_CTRL, 580) == 0, "set_state: never on a remote copy");
  CHECK(at(g_p[2], charhost::FO_CTRL, 580) == 0, "set_state: never on another character");
  // the proxy's base update then changes the state: enter, updates, exit
  at(g_p[0], charhost::FO_CTRL, 576) = 1, at(g_p[0], charhost::FO_CTRL, 572) = 37, at(g_p[0], charhost::FO_CTRL, 580) = 0;
  CHECK(state(0, 0, 37, 1) == CRUN_RAN && has("smoke: enter from=1"), "enter(p, from)");
  g_nstrike_calls = 0;
  CHECK(state(0, 1, 37) == CRUN_RAN && has("smoke: update n=1 vx=120"), "update: velocity.x written and read");
  CHECK(at(g_p[0], charhost::FO_BODY, 336) == 120 && at(g_p[0], charhost::FO_BODY, 344) == 0, "velocity.x: body+336, +344 zeroed");
  CHECK(has("smoke: strike ok") && g_nstrike_calls == 1, "hod.strike from a script state");
  for (int i = 0; i < 40 && at(g_p[0], charhost::FO_CTRL, 580) != 1; i++) state(0, 1, 37);
  CHECK(at(g_p[0], charhost::FO_CTRL, 580) == 1 && has("leaving"), "update: back to the idle state after 0.5 s");
  CHECK(state(0, 2, 37, 1) == CRUN_RAN && has("smoke: exit to=1"), "exit(p, to)");
  CHECK(state(1, 3, 37) == CRUN_RAN && has("smoke: display"), "display on a remote copy");
  CHECK(state(0, 0, 38) == CRUN_NONE, "an undeclared slot: none (the proxy sends it to idle)");
  CHECK(state(2, 0, 37) == CRUN_NONE, "another character: none");
  CHECK(char_off_groups(13) == 0, "smoke: no native_off groups");
  int32_t ty = 0, art = 0;
  CHECK(!char_command(13, 0, &ty, &art), "smoke: no command answers (the native one)");
  CHECK(!has("scripts stopped"), "no fallback while on");
}

// --- a mod with the characters data (states order, native_off, move, commands), the API's refusals --------------------
static const char kCharsJson[] =
    "{\"hero\": {\"uuid\": \"x\", \"seat\": 14, \"id\": 14, \"bit\": 0, \"index\": 0, \"base\": \"host:simon\",\n"
    "  \"host\": \"simon\", \"states\": [\"dash\", \"slam\"], \"native_off\": [\"weapon_y\", \"action_53\"],\n"
    "  \"move\": {\"walk_speed\": 1.5, \"air_jumps_max\": 2}, \"commands\": \"cmds\"}}\n";
static const char kHeroLua[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "" or tostring(e) end
hod.state{id = "dash", update = function(p, dt) hod.set(p, "velocity.x", 200) error("boom") end}
hod.state{id = "slam", air = true, enter = function(p, from) entered = from end}
e_dup = err(function() hod.state{id = "dash"} end)
e_key = err(function() hod.state{id = "x", bogus = 1} end)
seen = {}
hod.on("state_enter", function(p, s) seen[#seen + 1] = tostring(s) end, {filter = {character = "hero"}})
hod.on("land", function(p) landed = (landed or 0) + 1 end)
-- the character filter on input / attack / hurt / mastery (DSS gaps 2)
hod.on("input", function(p) in_n = (in_n or 0) + 1 end, {filter = {character = "hero"}})
hod.on("attack", function(p) atk_n = (atk_n or 0) + 1 return {scale = 2} end, {filter = {character = "hero"}})
hod.on("hurt", function(t) hurt_n = (hurt_n or 0) + 1 end, {filter = {character = "hero"}})
hod.on("mastery", function(p) return 1 end, {filter = {character = "hero"}})
e_hfp = err(function() hod.on("hurt", function() end, {filter = {player = true}}) end)
hod.on("character_spawn", function(p)
  if not p.is_local then return end
  e_ro = err(function() hod.set(p, "state", 3) end)
  e_rng = err(function() hod.set(p, "walk_base", 9999) end)
  e_vel = err(function() hod.set(p, "velocity.y", 5000) end)
  walk = hod.get(p, "move.walk_speed")
  aj = hod.get(p, "move.air_jumps_max")
  ok_scale = hod.set(p, "move.walk_speed", 2.0)
  off1 = hod.native_off(p, "weapon_y", false)
  e_grp = err(function() hod.native_off(p, "nope", true) end)
  hero_p = p
  bad_state = hod.set_state(p, 39)   -- (a slot with no script state)
  native_state = hod.set_state(p, 15)
end)
)";
static void test_hero() {
  std::string d = mod_dir("hero");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata characters\ndata cmds\ncharacter hero 14 simon\n");
  write_text(d + "\\main.lua", kHeroLua);
  write_text(d + "\\characters.json", kCharsJson);
  write_text(d + "\\cmds.json", "{\"martial_query\": [{\"command\": 0, \"art\": 11, \"type\": 10}, {\"command\": 2, \"art\": -1, \"type\": 9}]}");
  players_reset();
  g_p[0].seat = 14, g_p[1].seat = 14;
  CHECK(run("hero") == 1, "hero: loads");
  LoadedMod* m = find("hero");
  if (!m || m->mod.off.load()) {
    printf("%s", g_log.c_str());
    CHECK(false, "hero: on");
    return;
  }
  HostChar& c = m->mod.chars[0];
  const charhost::Template& t = *char_template(c);
  int wy = charhost::group_index(t, "weapon_y", 8), a53 = charhost::group_index(t, "action_53", 9);
  CHECK(c.norder == 2 && c.nstates == 2 && c.states[1].slot == 1 && c.states[1].air, "hero: two states in the data's order");
  CHECK(c.off_start == ((1u << wy) | (1u << a53)) && c.move[0] == 1.5f && c.air_jumps == 2, "hero: native_off and move");
  int32_t ty = 0, art = 0;
  CHECK(char_command(14, 0, &ty, &art) && ty == 10 && art == 11, "command 0: art 11, type 10");
  CHECK(char_command(14, 2, &ty, &art) && ty == 9 && art == -1, "command 2: art -1, type 9");
  CHECK(!char_command(14, 1, &ty, &art), "command 1: the native answer");
  lua_State* L = m->lua->L;
  auto gs = [&](const char* n) {
    lua_getglobal(L, n);
    std::string v = lua_type(L, -1) == LUA_TSTRING ? lua_tostring(L, -1) : lua_type(L, -1) == LUA_TNIL ? "nil" : "?";
    lua_pop(L, 1);
    return v;
  };
  auto gn = [&](const char* n) {
    lua_getglobal(L, n);
    double v = lua_isnumber(L, -1) ? lua_tonumber(L, -1) : NAN;
    lua_pop(L, 1);
    return v;
  };
  auto gb = [&](const char* n) {
    lua_getglobal(L, n);
    int v = lua_type(L, -1) == LUA_TBOOLEAN ? lua_toboolean(L, -1) : -1;
    lua_pop(L, 1);
    return v;
  };
  CHECK(gs("e_dup").find("declared twice") != std::string::npos, "hod.state: a repeated id is refused");
  CHECK(gs("e_key").find("unknown key") != std::string::npos, "hod.state: an unknown key is refused");
  spawn(0);
  CHECK(gs("e_ro").find("read-only") != std::string::npos, "hod.set: a read-only field");
  CHECK(gs("e_rng").find("range") != std::string::npos, "hod.set: out of the field's range");
  CHECK(gs("e_vel").find("3000") != std::string::npos, "hod.set: velocity range");
  CHECK(gn("walk") == 1.0 && gn("aj") == 2, "hod.get: move.* (the native walk, the data's air jumps)");
  CHECK(gb("ok_scale") == 1 && at(g_p[0], charhost::FO_BODY, 316) == 180, "move.walk_speed 2.0: walk_base 180");
  CHECK(gb("off1") == 1 && char_off_groups(14) == (1u << a53), "hod.native_off: weapon_y back on");
  CHECK(gs("e_grp").find("no group") != std::string::npos, "hod.native_off: an unknown group");
  CHECK(gb("bad_state") == 0 && gb("native_state") == 1 && at(g_p[0], charhost::FO_CTRL, 580) == 15,
        "set_state: an empty slot refused, a native id taken");
  {   // (Gunner feedback 2026-12-06: in a hurt state (Simon 26-30) or death the game sends a new state straight back)
    at(g_p[0], charhost::FO_CTRL, 580) = 0;
    at(g_p[0], charhost::FO_CTRL, 572) = 28;
    luaL_dostring(L, "hurt_set = hod.set_state(hero_p, 15)");
    CHECK(gb("hurt_set") == 0 && at(g_p[0], charhost::FO_CTRL, 580) == 0, "set_state: refused in the knock-back (28)");
    at(g_p[0], charhost::FO_CTRL, 572) = t.death;
    luaL_dostring(L, "death_set = hod.set_state(hero_p, 15)");
    CHECK(gb("death_set") == 0, "set_state: refused while dying");
    at(g_p[0], charhost::FO_CTRL, 572) = 2;
    luaL_dostring(L, "calm_set = hod.set_state(hero_p, 15)");
    CHECK(gb("calm_set") == 1 && at(g_p[0], charhost::FO_CTRL, 580) == 15, "set_state: taken again out of it");
  }
  CHECK(char_state_air(14, 38) && !char_state_air(14, 37), "slam is an air state (no floor check)");
  // state changes: state_enter with the character filter, land
  {
    GameScope s(&g_ctx_tag, g_fake_base);
    char_state_change(g_p[0].guest, 0, 14, 1, 38, false);
    char_state_change(g_p[0].guest, 0, 14, 38, 17, false);
    char_state_change(g_p[2].guest, 2, 10, 1, 7, false);   // (Simon: not this mod's)
  }
  lua_getglobal(L, "seen");
  lua_rawgeti(L, -1, 1);
  std::string s1 = lua_type(L, -1) == LUA_TSTRING ? lua_tostring(L, -1) : "";
  lua_rawgeti(L, -2, 2);
  std::string s2 = lua_type(L, -1) == LUA_TSTRING ? lua_tostring(L, -1) : "";
  lua_Integer nseen = (lua_Integer)lua_rawlen(L, -3);
  lua_pop(L, 3);
  CHECK(s1 == "slam" && s2 == "17" && nseen == 2, "state_enter: the script state's id, then the number");
  CHECK(gn("landed") == 1, "land: once, on state 17");
  // the character filter: hero's players (seat 14) run the handlers, Simon's (seat 10) don't
  {
    GameScope s(&g_ctx_tag, g_fake_base);
    uint32_t add = 0, held = 1, pr = 1, rel = 0;
    double k = 1, amt = 10;
    uint32_t hb = 0;
    bool cancel = false, consume = false;
    bool a0 = ev_attack(g_p[0].guest, 0x9000, &add, &k);
    double k0 = k;
    bool a2 = ev_attack(g_p[2].guest, 0x9100, &add, &k);
    CHECK(a0 && k0 == 2 && !a2 && k == 1 && gn("atk_n") == 1, "attack: {character} runs for hero's player only");
    ev_hurt(g_p[0].guest, K_PLAYER, 0, K_NONE, &amt, &hb, &cancel);
    ev_hurt(g_p[2].guest, K_PLAYER, 0, K_NONE, &amt, &hb, &cancel);
    CHECK(gn("hurt_n") == 1, "hurt: {character} is the target's");
    ev_input(g_p[0].guest, 0, &held, &pr, &rel, &consume);
    ev_input(g_p[2].guest, 2, &held, &pr, &rel, &consume);
    CHECK(gn("in_n") == 1, "input: {character}");
    int32_t pts = 5;
    bool m0 = ev_mastery(g_p[0].guest, 1, 3, &pts);
    int32_t p0 = pts;
    pts = 5;
    bool m2 = ev_mastery(g_p[2].guest, 1, 3, &pts);
    CHECK(m0 && p0 == 1 && !m2 && pts == 5, "mastery: {character}");
  }
  CHECK(gs("e_hfp").find("not one this event reads") != std::string::npos, "hurt: no player filter");
  CHECK(state(0, 0, 38, 37) == CRUN_RAN && gs("entered") == "dash", "enter(p, from): from a script state, its id");
  // the fallback (CH-2): dash's update raises -> the mod off -> one line, the switches read off
  CHECK(state(0, 1, 37) == CRUN_RAN && m->mod.off.load(), "an update that raises turns the mod off");
  CHECK(char_seat_off(14) && char_seat_off(14), "the seat is off (fallen)");
  CHECK(count_of("hero: scripts stopped; playing on the host's own moves") == 1, "CH-2: the line, exactly once");
  CHECK(char_off_groups(14) == 0 && !char_command(14, 0, &ty, &art), "fallen: native_off and commands withdrawn");
  CHECK(state(0, 1, 37) == CRUN_NONE, "fallen: no script state runs (the proxy sends it to idle)");
}

// --- refused at load --------------------------------------------------------------------------------------------------
static void test_refusals() {
  std::string d = mod_dir("toomany");
  std::string lua;
  for (int i = 0; i < 17; i++) lua += "hod.state{id = \"s" + std::to_string(i) + "\"}\n";
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ncharacter many 15 simon\n");
  write_text(d + "\\main.lua", lua);
  d = mod_dir("notmpl");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ncharacter x 12 nohost\n");
  write_text(d + "\\main.lua", "\n");
  d = mod_dir("nochar");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", "hod.state{id = \"a\"}\n");
  d = mod_dir("order");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata characters\ndata cmds\ncharacter hero 13 simon\n");
  write_text(d + "\\main.lua", "hod.state{id = \"slam\"}\nhod.state{id = \"dash\"}\n");
  write_text(d + "\\characters.json", kCharsJson);
  write_text(d + "\\cmds.json", "{}");
  d = mod_dir("hurt");   // (spec v0.44: hurt_react is a host character's event; without one, hod.on refuses it)
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", "hod.on('hurt_react', function() end)\n");
  d = mod_dir("hurtok");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ncharacter h 14 simon\n");
  write_text(d + "\\main.lua", "hod.on('hurt_react', function() end)\n");
  players_reset();
  run("toomany,notmpl,nochar,order,hurt,hurtok");
  for (const char* id : {"toomany", "notmpl", "nochar", "order", "hurt"}) {
    LoadedMod* m = find(id);
    CHECK(m && m->mod.off.load(), id);
  }
  LoadedMod* hok = find("hurtok");
  CHECK(hok && !hok->mod.off.load(), "hod.on('hurt_react') with a host character: loads");
  CHECK(has("all 16 of host simon's script-state slots"), "more than K states: refused");
  CHECK(has("no character host template 'nohost'"), "an unknown template: refused");
  CHECK(has("this mod has no host character"), "hod.state without a character line: refused");
  if (!has("out of the order") || !has("hurt_react")) printf("--- log\n%s---\n", g_log.c_str());
  CHECK(has("out of the order"), "a declaration order unlike the data's: refused");
  CHECK(has("hod.on('hurt_react'): this event is for a mod's host characters only"), "hurt_react without a host: refused");
  CHECK(!has("scripts stopped"), "a mod refused at load logs no fallback line");
}

// --- named motions (D, Q7) and hod.mute_native_voice ---------------------------------------------------------------
static const char kMovesLua[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "" or tostring(e) end
hod.state{id = "tackle", motion = "tackle"}
hod.state{id = "plain", display = function(p) replay_in = hod.is_replay() end}
replay_out = hod.is_replay()
e_motion = err(function() hod.state{id = "x", motion = "nope"} end)
hod.on("character_spawn", function(p)
  if p.is_local then
    played = hod.play_motion(p, "tackle")
    spun = hod.get(p, "motion")
    e_name = err(function() hod.play_motion(p, "nope") end)
    muted = hod.mute_native_voice(p, true)
    mapped = hod.motion_map(p, {[187] = 31, [191] = 33})
    offed = hod.native_off(p, "weapon_y", true)
    e_mm_id = err(function() hod.motion_map(p, {[9999] = 1}) end)
    e_mm_anim = err(function() hod.motion_map(p, {[187] = 70000}) end)
    local big = {} for i = 1, 17 do big[i] = 1 end
    e_mm_many = err(function() hod.motion_map(p, big) end)
    e_mm_kind = err(function() hod.motion_map(p, {[187] = "x"}) end)
    turned = hod.facing(p, -1)
    e_dir = err(function() hod.facing(p, 0) end)
    reset_done = hod.reset_attack(p)
    e_ra = err(function() hod.reset_attack(nil) end)
    clipped = hod.weapon_clip(p, 5, 0x91)
    e_wc_clip = err(function() hod.weapon_clip(p, 70000) end)
    e_wc_frac = err(function() hod.weapon_clip(p, 1.5) end)
    e_wc_row = err(function() hod.weapon_clip(p, 3, -1) end)
    e_wc_p = err(function() hod.weapon_clip(nil, 3) end)
  else
    remote_turned = hod.facing(p, -1)
    remote_reset = hod.reset_attack(p)
    remote_clipped = hod.weapon_clip(p, 32)
    remote_played = hod.play_motion(p, "whip_spin")
    remote_mapped = hod.motion_map(p, {[188] = 40})
  end
end)
)";
static void test_motions() {
  std::string d = mod_dir("moves");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata characters\ndata moves\ncharacter nathan 13 simon\n");
  write_text(d + "\\main.lua", kMovesLua);
  write_text(d + "\\characters.json", "{\"nathan\": {\"host\": \"simon\", \"motions\": \"moves\"}}");
  // (the file's order, not the keys' order: zeta takes the first free id)
  write_text(d + "\\moves.json", "{\"zeta\": {\"anim\": 3}, \"tackle\": {\"anim\": 26, \"speed\": 1.5, \"loop\": false},\n"
                                 " \"whip_spin\": {\"action\": 191, \"anim\": 28, \"loop\": true}}");
  // a one-character mod with a data file "motions" and no key (H6's proof before the Mod Loader writes it)
  d = mod_dir("proofmoves");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata motions\ncharacter p 14 simon\n");
  write_text(d + "\\main.lua", "hod.state{id = \"tackle\", motion = \"tackle\"}\n");
  write_text(d + "\\motions.json", "{\"tackle\": {\"anim\": 26, \"speed\": 1.0, \"loop\": false},"
                                   " \"whip_spin\": {\"action\": 191, \"anim\": 28}, \"whip_spin_crouch\": {\"action\": 192, \"anim\": 29}}");
  players_reset();
  CHECK(run("moves,proofmoves") == 2, "moves: both load");
  LoadedMod* m = find("moves");
  if (!m || m->mod.off.load()) {
    printf("%s", g_log.c_str());
    CHECK(false, "moves: on");
    return;
  }
  HostChar& c = m->mod.chars[0];
  CHECK(c.nmotions == 3 && !strcmp(c.motions[0].name, "zeta") && c.motions[0].id == 193 && c.motions[1].id == 194 &&
        c.motions[2].id == 191 && c.motions[2].remap && c.motions[2].anim == 28, "motions: free ids in file order, a remap");
  CHECK(c.states[0].motion == 194 && c.states[1].motion == -1, "hod.state: motion resolves to its id");
  CHECK(char_state_motion(13, 37) == 194 && char_state_motion(13, 38) == -1, "char_state_motion");
  CharMotionWrite mw[8];
  CHECK(char_motion_writes(13, mw, 8) == 3 && mw[1].id == 194 && mw[1].anim == 26 && !mw[1].remap, "char_motion_writes");
  CHECK(mw[0].loop == -1 && mw[1].loop == 0 && mw[2].loop == 1 && mw[2].remap, "loop: not given -1, false 0, true 1 (a remap too)");
  CHECK(!has("motion loop follows"), "loop is applied now: no 'follows the art' line");
  LoadedMod* pm = find("proofmoves");
  CHECK(pm && !pm->mod.off.load() && pm->mod.chars[0].nmotions == 3 && pm->mod.chars[0].states[0].motion == 193,
        "a data file \"motions\" without the key (one host character)");
  lua_State* L = m->lua->L;
  auto gs = [&](const char* n) {
    lua_getglobal(L, n);
    std::string v = lua_type(L, -1) == LUA_TSTRING ? lua_tostring(L, -1) : lua_type(L, -1) == LUA_TNIL ? "nil" : "?";
    lua_pop(L, 1);
    return v;
  };
  auto gb = [&](const char* n) {
    lua_getglobal(L, n);
    int v = lua_type(L, -1) == LUA_TBOOLEAN ? lua_toboolean(L, -1) : -1;
    lua_pop(L, 1);
    return v;
  };
  CHECK(gs("e_motion").find("not one of character nathan's motions") != std::string::npos, "hod.state: an unknown motion");
  CHECK(!char_voice_muted(13), "voice: not muted before");
  spawn(0);
  spawn(1);
  CHECK(gb("played") == 1 && at(g_p[0], charhost::FO_CTRL, 584) == 194, "play_motion: ctrl+584 = its id");
  CHECK(at(g_p[0], charhost::FO_CTRL, charhost::kRateAt) == 1.5 && at(g_p[1], charhost::FO_CTRL, charhost::kRateAt) == 1,
        "play_motion: ctrl+12 = the motion's speed (v0.26; 1 without one)");
  CHECK(gs("e_name").find("not one of character nathan's motions") != std::string::npos, "play_motion: an unknown name");
  CHECK(gb("remote_played") == 1 && at(g_p[1], charhost::FO_CTRL, 584) == 191, "play_motion on a remote copy (display)");
  CHECK(gb("muted") == 1 && char_voice_muted(13), "mute_native_voice: the seat's switch on");
  {
    int32_t mid[16], man[16];
    int mn = char_motion_map(13, g_p[0].guest, mid, man, 16);
    bool both = mn == 2 && ((mid[0] == 187 && man[0] == 31 && mid[1] == 191 && man[1] == 33) ||
                            (mid[1] == 187 && man[1] == 31 && mid[0] == 191 && man[0] == 33));
    CHECK(gb("mapped") == 1 && both, "motion_map: the seat's entries (K7 C4 prep)");
    CHECK(gs("e_mm_id").find("ids within the template's motion table") != std::string::npos &&
              gs("e_mm_anim").find("anims 0-65535") != std::string::npos &&
              gs("e_mm_many").find("at most 16 entries") != std::string::npos &&
              gs("e_mm_kind").find("ids within") != std::string::npos,
          "motion_map: a bad id, anim, size or value raises");
    CHECK(char_motion_map(13, g_p[0].guest, mid, man, 16) == 2, "motion_map: a refused call leaves the map as it was");
    CHECK(char_motion_map(14, g_p[0].guest, mid, man, 16) == 0, "motion_map: another seat has none");
    // (B-proxy-motion-map-per-seat: two players on one host character, each with its own map)
    CHECK(gb("remote_mapped") == 1 && char_motion_map(13, g_p[1].guest, mid, man, 16) == 1 && mid[0] == 188 &&
              man[0] == 40,
          "motion_map: the other player of the seat (a remote copy) has its own map");
    CHECK(char_motion_map(13, g_p[0].guest, mid, man, 16) == 2, "motion_map: the other player's call left this one's map");
    CHECK(char_motion_map(13, 0x7FFF0000u, mid, man, 16) == 0, "motion_map: a player object with no call has none");
    int wy = charhost::group_index(*char_template(m->mod.chars[0]), "weapon_y", 8);
    CHECK(gb("offed") == 1 && wy >= 0 && (char_off_groups(13) & (1u << wy)) && !(char_off_groups(13, false) & (1u << wy)),
          "native_off: this machine's player's switch, kept over a remote copy's spawn; a remote copy gets the load's");
  }
  CHECK(gb("turned") == 1 && at(g_p[0], charhost::FO_CTRL, 592) == 1, "hod.facing(p, -1): ctrl+592 = 1");
  CHECK(gb("clipped") == 1 && wclip_for(g_p[0].guest, 0x91) == 5 && wclip_for(g_p[0].guest, 0x92) == -1,
        "weapon_clip: the player's clip for that weapon row only");
  CHECK(gb("remote_clipped") == 1 && wclip_for(g_p[1].guest, 0x92) == 32, "weapon_clip: a copy, any row");
  CHECK(gs("e_wc_clip").find("clip must be a whole number 0-65535") != std::string::npos &&
            gs("e_wc_frac").find("clip must be") != std::string::npos &&
            gs("e_wc_row").find("weapon must be a WEPN row") != std::string::npos &&
            gs("e_wc_p").find("must be a player") != std::string::npos,
        "weapon_clip: bad clip, row or player raises");
  m->mod.off.store(true);
  CHECK(wclip_for(g_p[0].guest, 0x91) == -1, "weapon_clip: native once the mod is off");
  m->mod.off.store(false);
  wclip_clear(g_p[1].guest);
  CHECK(wclip_for(g_p[1].guest, 0x92) == -1 && wclip_for(g_p[0].guest, 0x91) == 5, "weapon_clip: cleared per player");
  CHECK(gs("e_dir").find("1 (right) or -1") != std::string::npos, "hod.facing: a bad direction raises");
  CHECK(gb("remote_turned") == 0 && at(g_p[1], charhost::FO_CTRL, 592) == 0, "hod.facing: never a remote copy");
  CHECK(gb("reset_done") == 1 && at(g_p[0], charhost::FO_CTRL, 608) == 6 && at(g_p[0], charhost::FO_CTRL, 612) == 3 &&
            at(g_p[0], charhost::FO_CTRL, 604) == 6,
        "hod.reset_attack(p): the module's attack reset, ctrl+608 = 6, +612 = 3, +604 = 6 (v0.61)");
  CHECK(gb("remote_reset") == 0 && at(g_p[1], charhost::FO_CTRL, 608) == 0 && at(g_p[1], charhost::FO_CTRL, 604) == 0,
        "hod.reset_attack: never a remote copy");
  CHECK(gs("e_ra").find("must be a player handle") != std::string::npos, "hod.reset_attack(nil) raises");
  CHECK(gb("replay_out") == 0, "hod.is_replay: false at load");
  CHECK(state(1, 3, 38) == CRUN_RAN && gb("replay_in") == 1, "hod.is_replay: true in a display handler");
  CHECK(!char_voice_muted(14), "another seat: not muted");
  m->mod.off.store(true);
  CHECK(!char_voice_muted(13) && char_state_motion(13, 37) == -1, "fallen: voice back, no state motion");
  {
    int32_t mid[16], man[16];
    CHECK(char_motion_map(13, g_p[0].guest, mid, man, 16) == 0 && char_motion_map(13, g_p[1].guest, mid, man, 16) == 0,
          "fallen: no motion map (the words come back)");
  }
  CHECK(char_motion_writes(13, mw, 8) == 3, "fallen: the motions stay (data, CH-2)");

  // refusals: a bad anim, too many new motions, a twice-remapped id, Soma's (no free ids)
  d = mod_dir("badanim");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata motions\ncharacter b 12 simon\n");
  write_text(d + "\\main.lua", "\n");
  write_text(d + "\\motions.json", "{\"a\": {\"anim\": 255}}");
  d = mod_dir("toomanymo");
  std::string j = "{";
  for (int i = 0; i < 44; i++) j += std::string(i ? "," : "") + "\"m" + std::to_string(i) + "\": {\"anim\": 1}";
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata motions\ncharacter b 13 simon\n");
  write_text(d + "\\main.lua", "\n");
  write_text(d + "\\motions.json", j + "}");
  d = mod_dir("twice");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata motions\ncharacter b 14 simon\n");
  write_text(d + "\\main.lua", "\n");
  write_text(d + "\\motions.json", "{\"a\": {\"action\": 191, \"anim\": 1}, \"b\": {\"action\": 191, \"anim\": 2}}");
  d = mod_dir("somamo");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata motions\ncharacter s 15 soma\n");
  write_text(d + "\\main.lua", "\n");
  write_text(d + "\\motions.json", "{\"a\": {\"anim\": 1}, \"r\": {\"action\": 5, \"anim\": 2}}");
  players_reset();
  run("badanim,toomanymo,twice,somamo");
  for (const char* id : {"badanim", "toomanymo", "twice"}) {
    LoadedMod* x = find(id);
    CHECK(x && x->mod.off.load(), id);
  }
  if (!has("remaps motion 191 twice")) printf("--- log\n%s---\n", g_log.c_str());
  CHECK(has("motion 1: a name"), "anim 255: refused");
  CHECK(has("more new motions than host simon's 43 free motion ids"), "44 new motions: refused");
  CHECK(has("remaps motion 191 twice"), "a twice-remapped id: refused");
  LoadedMod* sm = find("somamo");   // (Soma's 45 free ids, template.free_motions: the first is 194)
  CHECK(sm && !sm->mod.off.load() && sm->mod.nchars == 1 && sm->mod.chars[0].nmotions == 2 &&
            sm->mod.chars[0].motions[0].id == 194 && sm->mod.chars[0].motions[1].id == 5,
        "Soma: a new motion takes the first free id 194, a remap its own id");
}

// --- WASM hod_state (H5 part 4) ---------------------------------------------------------------------------------------
static std::string read_bin(const char* path) { return read_text(path); }
static int32_t wi(LoadedMod* m, const char* fn) {
  IM3Function f = nullptr;
  if (wm_call(m->wasm[0], fn, 0, nullptr, kWasmHandlerUnits, 200, &f) != WCALL_OK) return INT32_MIN;
  int32_t r = 0;
  const void* rv[1] = {&r};
  if (m3_GetRetCount(f) == 1) wm_get_results(m->wasm[0], f, 1, rv);
  return r;
}
static void wasm_mod(const char* id, const char* wasm) {
  std::string d = mod_dir(id), w = read_bin(wasm);
  CHECK(!w.empty(), "the test module was built");
  write_text(d + "\\behaviour.txt", "api 1\nwasm main\ndata motions\ncharacter w 13 simon\n");
  write_text(d + "\\main.wasm", w);
  write_text(d + "\\motions.json", "{\"tackle\": {\"anim\": 26}}");
}
static void test_wasm() {
  wasm_mod("wchar", "out\\charmod.wasm");
  players_reset();
  g_spawn.clear();
  CHECK(run("wchar") == 1, "wchar: loads");
  LoadedMod* m = find("wchar");
  if (!m || m->mod.off.load()) {
    printf("%s", g_log.c_str());
    CHECK(false, "wchar: on");
    return;
  }
  HostChar& c = m->mod.chars[0];
  CHECK(wi(m, "r1") == 1 && wi(m, "r2") == 1, "hod_state: both kept");
  CHECK(c.nstates == 2 && !strcmp(c.states[0].id, "dash") && c.states[0].motion == 193 && c.states[0].wmod &&
            c.states[0].wenter_args && c.states[1].air && !c.states[1].wenter_args && !c.states[1].wfn[1],
        "hod_state: dash (motion tackle, enter returns args), glide (air, enter only)");
  CHECK(c.layout == char_layout_tag(c) && c.layout <= 0xFFF, "the layout tag is set after the load");
  CHECK(wi(m, "replay_init") == 0, "is_replay: 0 at load");
  spawn(0);
  frame();
  CHECK(wi(m, "set") == 1 && at(g_p[0], charhost::FO_CTRL, 580) == 37, "set_state(p, \"dash\"): ctrl+580 = 37");
  at(g_p[0], charhost::FO_CTRL, 580) = 0;
  CHECK(state(0, 0, 37, 1) == CRUN_RAN && wi(m, "from") == 1, "enter(p, from): a native number");
  CHECK(wi(m, "moved") == 1 && at(g_p[0], charhost::FO_CTRL, 584) == 193, "play_motion from WASM: ctrl+584 = 193");
  CHECK(wi(m, "faced") == 1 && at(g_p[0], charhost::FO_CTRL, 592) == 1, "facing(p, -1) from WASM");
  CHECK(g_spawn.size() == 1 && (g_spawn[0].a[1] & 15) == 0 && (g_spawn[0].a[1] >> 4) == c.layout && g_spawn[0].a[2] == 11 &&
            g_spawn[0].a[3] == 1 && g_spawn[0].a[4] == 5 && g_spawn[0].a[5] == 9 && g_spawn[0].a[6] == net_mod_tag(m->mod) &&
            g_spawn[0].a[7] == 0 && g_spawn[0].f1 == 194,
        "the state record: slot 0, the layout tag, args 5 and 9 from enter's i32, motion 193 + 1, r10 0");
  CHECK(state(0, 0, 38, 37) == CRUN_RAN && wi(m, "from2") == -1, "enter(p, from): a script state as -(index + 1)");
  CHECK(state(0, 1, 37) == CRUN_RAN && wi(m, "updates") == 1, "update(p, dt)");
  CHECK(state(0, 2, 37, 38) == CRUN_RAN && wi(m, "to") == -2, "exit(p, to): glide is -2");
  CHECK(state(0, 2, 37, 0) == CRUN_RAN && wi(m, "to") == 0, "exit(p, to): 0 when the game exits");
  CHECK(state(1, 3, 37, 5 | 9 << 8) == CRUN_RAN && wi(m, "da") == 5 && wi(m, "db") == 9 && wi(m, "replay") == 1,
        "display(p, a, b) on a remote copy; is_replay 1");
  CHECK(state(1, 3, 37, -1) == CRUN_RAN && wi(m, "da") == -1 && wi(m, "db") == -1, "display without a record: -1, -1");
  // Lua/WASM parity stage 4: the character events reach WASM handlers
  CHECK(wi(m, "e_cs_n") == 1 && wi(m, "e_cs_p") != 0, "character_spawn(p) in WASM");
  CHECK(wi(m, "e_dsp_n") == 2 && wi(m, "e_dsp_s") == -1 && wi(m, "e_dsp_a") == -1 && wi(m, "e_dsp_b") == -1,
        "display event (p, state, a, b) in WASM: dash -1, no record -1, -1");
  {
    GameScope s(&g_ctx_tag, g_fake_base);
    char_state_change(g_p[0].guest, 0, g_p[0].seat, 1, 37, false);
  }
  CHECK(wi(m, "e_sx_n") == 1 && wi(m, "e_sx_s") == 1 && wi(m, "e_se_n") == 1 && wi(m, "e_se_s") == -1,
        "state_exit(p, 1), state_enter(p, -1): a native number, a script state as -(index + 1)");
  {
    GameScope s(&g_ctx_tag, g_fake_base);
    char_state_change(g_p[0].guest, 0, g_p[0].seat, 37, char_template(c)->landing[0], false);
  }
  CHECK(wi(m, "e_sx_s") == -1 && wi(m, "e_se_s") == char_template(c)->landing[0] && wi(m, "e_land_n") == 1,
        "state_enter on a landing state, then land(p)");
  CHECK(state(1, 2, 38, 0) == CRUN_RAN, "glide has no exit: still handled");
  // Lua/WASM parity (2026-12-03): the host-character calls that were Lua-only
  if (getenv("PAR_DBG")) printf("p_set=%d off=%d log:\n%s\n", wi(m, "p_set"), (int)m->mod.off.load(), g_log.c_str());
  CHECK(wi(m, "p_set") == 1 && at(g_p[0], charhost::FO_BODY, 336) == 150 && at(g_p[0], charhost::FO_BODY, 344) == 0,
        "set(p, velocity.x, 150) from WASM: body+336, +344 zeroed");
  CHECK(wi(m, "p_get") == 150, "get_num(p, velocity.x): a host field");
  CHECK(wi(m, "p_get_scale") == 100, "get_num(p, move.walk_speed): 1.0 of the native value");
  CHECK(wi(m, "p_char") == 1 && wi(m, "p_char0") == 'w', "character(p): \"w\", length 1");
  CHECK(wi(m, "p_char_short") == 1, "character(p) into a 0-byte buffer: the length, nothing copied");
  CHECK(wi(m, "p_grounded") == 1, "grounded(p): 1 (air_mode 0)");
  at(g_p[0], charhost::FO_CTRL, 308) = 3;
  CHECK(wi(m, "p_grounded") == 0, "grounded(p): 0 (air_mode 3, falling)");
  {   // (a script's state: the game doesn't keep air_mode there, the floor counts. B-api-grounded-late-in-script-state)
    auto ctrl = [](uint32_t off) -> double& { return at(g_p[0], charhost::FO_CTRL, off); };
    double& vy = at(g_p[0], charhost::FO_BODY, 340);
    const double was = ctrl(572), was_vy = vy;
    ctrl(780) = -1, ctrl(60) = 1, vy = 480;
    CHECK(wi(m, "p_grounded") == 0, "grounded(p): the game's own state goes by air_mode, whatever the floor");
    ctrl(572) = char_template(c)->slots[1];
    CHECK(wi(m, "p_grounded") == 1, "grounded(p): a script's state that began in the air, on the floor with his fall's speed");
    ctrl(60) = 0;
    CHECK(wi(m, "p_grounded") == 0, "grounded(p): a script's state, no floor");
    ctrl(308) = 0;
    CHECK(wi(m, "p_grounded") == 0, "grounded(p): a script's state that began on the ground, now in the air");
    ctrl(60) = 1, vy = -300;
    CHECK(wi(m, "p_grounded") == 0, "grounded(p): a script's state, rising");
    vy = 0;
    CHECK(wi(m, "p_grounded") == 1, "grounded(p): a script's state, standing");
    for (int floor : {2, 7, 8}) {
      ctrl(60) = floor, ctrl(76) = 0;
      CHECK(wi(m, "p_grounded") == 1, "grounded(p): a floor he can drop through");
      ctrl(76) = 2;
      CHECK(wi(m, "p_grounded") == 0, "grounded(p): while he drops through it");
    }
    ctrl(76) = 0, ctrl(60) = 2, ctrl(776) = 5, ctrl(780) = 5;
    CHECK(wi(m, "p_grounded") == 0, "grounded(p): the moving floor he drops through");
    ctrl(776) = 6;
    CHECK(wi(m, "p_grounded") == 1, "grounded(p): the next moving floor");
    ctrl(572) = was, vy = was_vy, ctrl(60) = ctrl(776) = ctrl(780) = 0;
  }
  at(g_p[0], charhost::FO_CTRL, 308) = 0;
  {
    int wy = charhost::group_index(*char_template(c), "weapon_y", 8);
    CHECK(wy >= 0 && wi(m, "p_off") == 1 && (char_off_groups(13) & (1u << wy)), "native_off(p, weapon_y, 1)");
    CHECK(wi(m, "p_on") == 1 && !(char_off_groups(13) & (1u << wy)), "native_off(p, weapon_y, 0): back on");
  }
  {
    int32_t mid[16], man[16];
    int mn = char_motion_map(13, g_p[0].guest, mid, man, 16);
    CHECK(wi(m, "p_mmap") == 1 && (mn = char_motion_map(13, g_p[0].guest, mid, man, 16)) == 2 &&
              ((mid[0] == 187 && man[0] == 31 && mid[1] == 191 && man[1] == 33) ||
               (mid[1] == 187 && man[1] == 31 && mid[0] == 191 && man[0] == 33)),
          "motion_map(p, {187, 31, 191, 33}, 2)");
    CHECK(char_motion_map(13, g_p[1].guest, mid, man, 16) == 0, "motion_map(p, ...): only player p's map");
    CHECK(wi(m, "p_mmap_clear") == 1 && char_motion_map(13, g_p[0].guest, mid, man, 16) == 0, "motion_map(p, 0, 0): cleared");
  }
  CHECK(wi(m, "p_mute") == (char_template(c)->voice_entry > 0 ? 1 : 0) &&
            char_voice_muted(13) == (char_template(c)->voice_entry > 0),
        "mute_native_voice(p, 1): as the Lua call (simon's voice slot)");
  at(g_p[0], charhost::FO_CTRL, 604) = 0, at(g_p[0], charhost::FO_CTRL, 608) = 0, at(g_p[0], charhost::FO_CTRL, 612) = 1;
  CHECK(wi(m, "p_reset_attack") == 1 && at(g_p[0], charhost::FO_CTRL, 608) == 6 &&
            at(g_p[0], charhost::FO_CTRL, 612) == 3 && at(g_p[0], charhost::FO_CTRL, 604) == 6,
        "reset_attack(p) from WASM: ctrl+608 = 6, +612 = 3, +604 = 6 (v0.61)");
  CHECK(wi(m, "late") == INT32_MIN && m->mod.off.load(), "hod_state after the load traps (the mod off)");
  // the parity calls' refusals trap (each on a fresh copy: a trap turns the mod off)
  static const char* const kTraps[][2] = {{"p_set_ro", "not a writable host field"},
                                          {"p_off_bad", "no such group"},
                                          {"p_mmap_bad", "anims 0-65535"},
                                          {"p_reset_attack0", "hod.reset_attack: the first argument must be a player"}};
  for (auto& t : kTraps) {
    char id[24];
    snprintf(id, sizeof id, "wtrap-%s", t[0] + 2);
    for (char* q = id; *q; q++)
      if (*q == '_') *q = '-';   // (mod ids: a-z, 0-9, -)
    wasm_mod(id, "out\\charmod.wasm");
    players_reset();
    CHECK(run(id) == 1, id);
    LoadedMod* k = find(id);
    if (!k) continue;
    spawn(0);
    frame();
    state(0, 0, 37, 1);   // (dash's enter: the module keeps player 0)
    g_log.clear();
    char what[96];
    snprintf(what, sizeof what, "%s traps (%s), the mod off", t[0], t[1]);
    CHECK(wi(k, t[0]) == INT32_MIN && k->mod.off.load() && has(t[1]), what);
  }
  // refused at load
  wasm_mod("wbad1", "out\\charbad1.wasm");
  CHECK(run("wbad1") == 0 && has("unknown key 'speed'"), "hod_state: an unknown option key refuses the load");
  wasm_mod("wbad2", "out\\charbad2.wasm");
  CHECK(run("wbad2") == 0 && has("update must be v(iF)"), "hod_state: a callback of the wrong signature");
  wasm_mod("wbad3", "out\\charbad3.wasm");
  CHECK(run("wbad3") == 1, "a module without hod_state loads");
}

// --- the state record, Lua (H5 part 4) ----------------------------------------------------------------------------------
static const char kRecLua[] = R"(
hod.state{id = "dash", motion = "tackle", enter = function(p, from) return 7, 200 end,
  display = function(p, a, b) hod.log("info", "display " .. tostring(a) .. " " .. tostring(b)) end}
hod.state{id = "bad", enter = function(p, from) return 300 end}
hod.on("display", function(p, s, a, b) hod.log("info", "event " .. tostring(s) .. " " .. tostring(a) .. " " .. tostring(b)) end)
)";
static void test_record() {
  std::string d = mod_dir("rec");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata motions\ncharacter r 13 simon\n");
  write_text(d + "\\main.lua", kRecLua);
  write_text(d + "\\motions.json", "{\"tackle\": {\"anim\": 26}, \"spin\": {\"anim\": 30}}");
  players_reset();
  g_spawn.clear();
  CHECK(run("rec") == 1, "rec: loads");
  LoadedMod* m = find("rec");
  if (!m || m->mod.off.load()) {
    printf("%s", g_log.c_str());
    CHECK(false, "rec: on");
    return;
  }
  HostChar& c = m->mod.chars[0];
  spawn(0);
  at(g_p[0], charhost::FO_CTRL, 584) = 193;   // (the enter thunk writes the state's motion first)
  CHECK(state(0, 0, 37, 1) == CRUN_RAN && g_spawn.size() == 1 && g_spawn[0].a[4] == 7 && g_spawn[0].a[5] == 200 &&
            g_spawn[0].f1 == 194,
        "Lua enter's two results are the record's args");
  CHECK(state(0, 0, 38, 1) == CRUN_RAN && g_spawn.size() == 2 && g_spawn[1].a[4] == 0 && has("record args other than"),
        "an arg out of 0-255: sent as 0, one log line");
  CHECK(state(1, 0, 37, 1) == CRUN_RAN && g_spawn.size() == 2, "a remote copy sends no record");
  for (int i = 0; i < 12; i++) state(0, 0, 37, 1);
  CHECK(g_spawn.size() == 8, "at most 8 records a second per character");
  // the receiving side's check (the values as sent)
  CharRecord r{};
  const SpawnEv e = g_spawn[0];
  CHECK(char_record_check(13, (uint32_t)e.a[1], (uint32_t)e.a[4], (uint32_t)e.a[5], (uint32_t)e.a[6], e.f1, &r) &&
            r.base == 37 && r.motion == 193 && nv_same(r.a, nv_int(7)) && nv_same(r.b, nv_int(200)),
        "char_record_check: slot 0 is base 37, motion 193, args");
  CHECK(!char_record_check(13, (uint32_t)e.a[1], 7, 200, (uint32_t)e.a[6] ^ 1, e.f1, &r), "another mod's tag: not ours");
  CHECK(!char_record_check(13, (uint32_t)(e.a[1] ^ 0x10), 7, 200, (uint32_t)e.a[6], e.f1, &r) &&
            has("a state record from another version of this mod"),
        "another layout: refused, logged");
  CHECK(!char_record_check(13, ((uint32_t)c.layout << 4) | 5, 7, 200, (uint32_t)e.a[6], e.f1, &r), "a slot with no state");
  CHECK(char_record_check(13, (uint32_t)e.a[1], 7, 200, (uint32_t)e.a[6], 51, &r) && r.motion == -1,
        "a motion the character doesn't name: not written");
  CHECK(char_record_check(13, (uint32_t)e.a[1], 7, 200, (uint32_t)e.a[6], 195, &r) && r.motion == 194,
        "a named motion (spin) is taken");
  CHECK(!char_record_check(12, (uint32_t)e.a[1], 7, 200, (uint32_t)e.a[6], e.f1, &r), "a seat without the mod");
  // display(p, a, b) and the display event
  g_log.clear();
  CHECK(state(1, 3, 37, 7 | 200 << 8) == CRUN_RAN && has("display 7 200") && has("event dash 7 200"),
        "display(p, a, b) and the event (p, state, a, b)");
  CHECK(state(1, 3, 37, -1) == CRUN_RAN && has("display nil nil") && has("event dash nil nil"), "without a record: nil, nil");
}

#include "test_bh_char_proof.inc"
#include "test_bh_char_menupal.inc"   // (hod.menu_palette)
// --- select_voice (the characters entry's {"bank", "cue", "cue_ja"}): the bank from the mod's assets, the cues ---------
static void test_select_voice() {
  static const char kAssets[] =
      "{\"sounds\": {\"vx\": {\"xsb\": \"data/sound/VX_SELTEST.xsb\", \"xwb\": \"data/sound/VX_SELTEST.xwb\"}}}";
  std::string d = mod_dir("voice");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata characters\ndata assets\ncharacter v 15 simon\n");
  write_text(d + "\\main.lua", "\n");
  write_text(d + "\\assets.json", kAssets);
  write_text(d + "\\characters.json", "{\"v\": {\"host\": \"simon\", \"select_voice\": {\"bank\": \"vx\", \"cue\": "
                                      "\"SEL_EN\", \"cue_ja\": \"SEL_JA\"}}}");
  d = mod_dir("voicebad");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata characters\ndata assets\ncharacter w 12 simon\n");
  write_text(d + "\\main.lua", "\n");
  write_text(d + "\\assets.json", kAssets);
  write_text(d + "\\characters.json", "{\"w\": {\"host\": \"simon\", \"select_voice\": {\"bank\": \"nope\", \"cue\": \"X\"}}}");
  d = mod_dir("voicecue");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata characters\ndata assets\ncharacter u 13 simon\n");
  write_text(d + "\\main.lua", "\n");
  write_text(d + "\\assets.json", kAssets);
  write_text(d + "\\characters.json", "{\"u\": {\"host\": \"simon\", \"select_voice\": {\"bank\": \"vx\", \"cue\": \"a b\"}}}");
  d = mod_dir("voicenull");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata characters\ncharacter n 14 simon\n");
  write_text(d + "\\main.lua", "\n");
  write_text(d + "\\characters.json", "{\"n\": {\"host\": \"simon\", \"select_voice\": null}}");
  players_reset();
  run("voice,voicebad,voicecue,voicenull");
  LoadedMod* m = find("voice");
  CHECK(m && !m->mod.off.load(), "select_voice: loads");
  char cue[64] = {};
  CHECK(char_select_voice_cue(15, 0, cue) && !strcmp(cue, "SEL_EN"), "select_voice: the cue (English)");
  CHECK(char_select_voice_cue(15, 1, cue) && !strcmp(cue, "SEL_JA"), "select_voice: cue_ja (Japanese)");
  CHECK(m && m->mod.nbanks == 0, "select_voice: not one of the mod's 4 hod.sound_bank calls");
  bool bank = false;
  for (int i = 0; i < g_nbanks.load(); i++)
    bank = bank || (!strcmp(g_banks[i].xsb, "D:\\data\\sound\\VX_SELTEST.xsb") &&
                    !strcmp(g_banks[i].xwb, "D:\\data\\sound\\VX_SELTEST.xwb"));
  CHECK(bank, "select_voice: its bank is queued with the mods' banks");
  for (int i = 0; i < g_nbanks.load(); i++)
    if (!strcmp(g_banks[i].xsb, "D:\\data\\sound\\VX_SELTEST.xsb"))
    {
      CHECK(g_banks[i].both, "select_voice: cue_ja is not a VXJ_ name: the bank named stays loaded beside a twin");
      CHECK(bank_select_langs(i, 0) == 1 && bank_select_langs(i, 1) == 2, "select_voice: asked in the game's language");
      const char* why = nullptr;
      m->mod.loading = true;
      CHECK(voice_language_set(m->mod, "C15", 3, 1, &why) && bank_select_langs(i, 0) == 2 &&
                char_voice_lang(*char_of_seat(15), 0) == 1, "select_voice: the seat's tag C15 in Japanese, the game in English");
      CHECK(voice_language_set(m->mod, "C15", 3, 0, &why) && bank_select_langs(i, 1) == 1, "select_voice: and in English");
      CHECK(voice_language_set(m->mod, "C15", 3, -1, &why) && bank_select_langs(i, 1) == 2, "select_voice: and the game's");
      m->mod.loading = false;
      for (int k = 0; k < g_nbanks.load(); k++)
        if (k != i) CHECK(!bank_select_langs(k, 0), "select_voice: no other bank is a select voice's");
    }
  LoadedMod* bad = find("voicebad");
  LoadedMod* badc = find("voicecue");
  CHECK(bad && bad->mod.off.load() && has("must name one of the mod's sound banks"), "select_voice: an unknown bank refuses");
  CHECK(badc && badc->mod.off.load() && has("select_voice.cue must be a cue name"), "select_voice: a bad cue refuses");
  CHECK(!char_select_voice_cue(12, 0, cue) && !char_select_voice_cue(13, 0, cue) && !char_select_voice_cue(14, 0, cue),
        "select_voice: none for a refused mod's seat or a seat without one");
  LoadedMod* nul = find("voicenull");
  CHECK(nul && !nul->mod.off.load(), "select_voice: null (none) loads");
  m->mod.off.store(true);
  CHECK(!char_select_voice_cue(15, 0, cue), "select_voice: none once its mod is off");
}

// --- borrowed moves (spec v0.31): the "borrow" key's parse, the remap, the refusals at load ------------------------------
static void test_borrow() {
  std::string d = mod_dir("borrow");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata characters\ncharacter b 14 soma\n");
  write_text(d + "\\main.lua", "hod.state{id = \"s1\"}\n");
  write_text(d + "\\characters.json",
             "{\"b\": {\"host\": \"soma\", \"borrow\": [{\"name\": \"whip\", \"from\": \"simon\", \"state\": 23, \"fields\": "
             "{\"0x260\": 0, \"612\": -1}, \"remap\": {\"23\": \"whip\", \"25\": 1, \"24\": \"s1\"}, \"attack\": 0}, "
             "{\"name\": \"kick\", "
             "\"from\": 7, \"state\": 22}]}}");
  players_reset();
  CHECK(run("borrow") == 1, "borrow: loads");
  LoadedMod* m = find("borrow");
  if (!m || m->mod.off.load()) {
    printf("%s", g_log.c_str());
    CHECK(false, "borrow: on");
    return;
  }
  HostChar& c = m->mod.chars[0];
  const charhost::Template& t = *char_template(c);
  CHECK(charhost::group_index(t, "guardian", 8) == 0 && (char_off_groups(14) & 1), "outside OpenHoD a Soma character's guardians are always off");
  CHECK(c.nborrow == 2 && c.borrow[0].slot == t.nslots - 1 && c.borrow[1].slot == t.nslots - 2 &&
            !strcmp(charhost::kTemplates[c.borrow[0].donor].name, "simon") &&
            !strcmp(charhost::kTemplates[c.borrow[1].donor].name, "charlotte") && c.borrow[0].state == 23,
        "borrow: two moves, the template's last slots from the top down; \"from\" by name or character id");
  CHECK(c.borrow[0].nfields == 2 && c.borrow[0].field_at[0] == 0x260 && c.borrow[0].field_val[0] == 0 &&
            c.borrow[0].field_at[1] == 612 && c.borrow[0].field_val[1] == 0xFFFFFFFFu,
        "borrow: fields in the file's order, hex or decimal offsets, negative values");
  CHECK(c.borrow[0].attack == 0 && c.borrow[1].attack == -1, "borrow: \"attack\" 0 kept; none is -1");
  CHECK(has("character b: 2 borrowed move(s)") && has("'whip' = simon state 23 in slot 52"), "borrow: the boot line");
  CharBorrow bo[kMaxCharBorrows];
  CHECK(char_borrows(14, bo, kMaxCharBorrows) == 2 && char_borrow_count(14) == 2 && char_borrow_remaps(14) == 3 &&
            !char_borrow_count(13),
        "borrow: the seat's moves, their count and remaps");
  int s1 = t.slots[0];
  CHECK(char_borrow_remap(14, 52, 23) == 52 && char_borrow_remap(14, 52, 25) == 1 && char_borrow_remap(14, 52, 24) == s1 &&
            char_borrow_remap(14, 52, 7) == 7,
        "borrow: in its state, the donor's ids remapped (by name, number, a script state); others as asked");
  CHECK(char_borrow_remap(14, 1, 23) == 23 && char_borrow_remap(14, 51, 25) == 25 && char_borrow_remap(13, 52, 25) == 25,
        "borrow: no remap outside the borrowed state, in another borrow's, or on another seat");
  CHECK(char_target(c, "whip", 4, true, false, 0) == 52 && char_target(c, "kick", 4, true, false, 0) == 51 &&
            char_target(c, nullptr, 0, false, true, 52) == 52 && char_target(c, nullptr, 0, false, true, 50) == 0,
        "borrow: hod.set_state takes its name or its slot number (an empty slot stays refused)");
  CHECK(c.nstates == 1 && c.states[0].slot == 0, "borrow: script states keep their slots from the first one up");
  m->mod.off.store(true);
  CHECK(char_borrow_remap(14, 52, 25) == 25, "borrow: no remap once the mod is off");
  // refused at load
  struct Bad { const char* json; const char* lua; const char* want; };
  static const Bad kBad[] = {
      {"[{\"name\": \"w\", \"from\": \"nobody\", \"state\": 23}]", "", "borrow 1: {\"from\""},
      {"[{\"name\": \"w\", \"from\": \"simon\", \"state\": 0}]", "", "borrow 1: {\"from\""},
      {"[{\"name\": \"w\", \"from\": \"simon\", \"state\": 54}]", "", "borrow 1: {\"from\""},
      {"[{\"name\": \"W!\", \"from\": \"simon\", \"state\": 23}]", "", "borrow 1: {\"from\""},
      {"[{\"name\": \"w\", \"from\": \"simon\", \"state\": 23, \"fields\": {\"0x348\": 0}}]", "", "field '0x348'"},
      {"[{\"name\": \"w\", \"from\": \"simon\", \"state\": 23, \"fields\": {\"0x60\": 0}}]", "", "field '0x60'"},
      {"[{\"name\": \"w\", \"from\": \"simon\", \"state\": 23, \"fields\": {\"0x244\": 0}}]", "", "field '0x244'"},
      {"[{\"name\": \"w\", \"from\": \"simon\", \"state\": 23, \"fields\": {\"0x261\": 0}}]", "", "field '0x261'"},
      {"[{\"name\": \"w\", \"from\": \"simon\", \"state\": 23, \"fields\": {\"0x260\": 0.5}}]", "", "field '0x260'"},
      {"[{\"name\": \"w\", \"from\": \"simon\", \"state\": 23, \"attack\": 2}]", "", "\"attack\" must be 0 or 1"},
      {"[{\"name\": \"w\", \"from\": \"simon\", \"state\": 23, \"attack\": 0.5}]", "", "\"attack\" must be 0 or 1"},
      {"[{\"name\": \"w\", \"from\": \"simon\", \"state\": 23, \"attack\": \"0\"}]", "", "\"attack\" must be 0 or 1"},
      {"[{\"name\": \"w\", \"from\": \"simon\", \"state\": 23}, {\"name\": \"w\", \"from\": \"simon\", \"state\": 24}]", "",
       "borrow 'w' is named twice"},
      {"[{\"name\": \"w\", \"from\": \"simon\", \"state\": 23, \"remap\": {\"23\": \"nope\"}}]", "", "is not one of its"},
      {"[{\"name\": \"w\", \"from\": \"simon\", \"state\": 23, \"remap\": {\"23\": 52}}]", "", "remap '23'"},
      {"[{\"name\": \"w\", \"from\": \"simon\", \"state\": 23, \"remap\": {\"0\": 1}}]", "", "remap '0'"},
      {"[{\"name\": \"w\", \"from\": \"simon\", \"state\": 23}]", "hod.state{id = \"w\"}\n", "is the name of a borrowed move"},
      {"[{\"name\": \"a\", \"from\": \"simon\", \"state\": 23}, {\"name\": \"b\", \"from\": \"simon\", \"state\": 23}, "
       "{\"name\": \"c\", \"from\": \"simon\", \"state\": 23}, {\"name\": \"d\", \"from\": \"simon\", \"state\": 23}, "
       "{\"name\": \"e\", \"from\": \"simon\", \"state\": 23}, {\"name\": \"f\", \"from\": \"simon\", \"state\": 23}, "
       "{\"name\": \"g\", \"from\": \"simon\", \"state\": 23}, {\"name\": \"h\", \"from\": \"simon\", \"state\": 23}, "
       "{\"name\": \"i\", \"from\": \"simon\", \"state\": 23}]", "", "at most 8 moves"},
      {"{\"name\": \"w\"}", "", "at most 8 moves"},
  };
  for (const Bad& k : kBad) {
    d = mod_dir("borrowbad");
    write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata characters\ncharacter b 14 soma\n");
    write_text(d + "\\main.lua", k.lua);
    write_text(d + "\\characters.json", std::string("{\"b\": {\"host\": \"soma\", \"borrow\": ") + k.json + "}}");
    players_reset();
    run("borrowbad");
    LoadedMod* bm = find("borrowbad");
    char what[160];
    snprintf(what, sizeof what, "borrow refused at load: %s", k.want);
    bool ok = (!bm || bm->mod.off.load()) && has(k.want);
    if (!ok) printf("%s", g_log.c_str());
    CHECK(ok, what);
  }
  // the generated construction data (charhost_borrow.h): Simon 23 as the game-proven probe built it
  const charhost::BorrowModule* sm = charhost::borrow_module("simon");
  const charhost::BorrowState* s23 = sm ? charhost::borrow_state(*sm, 23) : nullptr;
  CHECK(sm && sm->image_base == 0x835A0000 && sm->ctrl_size == 844 && s23 && !s23->why && s23->ctor_rva == 0x1C6F8 &&
            s23->vtable_rva == 0x2D68 && s23->size >= 44 && !s23->tail,
        "charhost_borrow.h: Simon's state 23 (base 835A0000, ctor 1C6F8, vtable 2D68, no ctrl tail)");
  const charhost::BorrowModule* jm = charhost::borrow_module("jonathan");
  const charhost::BorrowState* j23 = jm ? charhost::borrow_state(*jm, 23) : nullptr;
  CHECK(j23 && j23->tail >= 0x348 && charhost::borrow_module("soma")->ctrl_size == 840,
        "charhost_borrow.h: Jonathan's 23 uses the ctrl tail; Soma's ctrl is 840 bytes");
}

// --- mechanic groups (T-charmods-mix-mechanics): the "mechanics" key's parse and its refusals at load ----------------------
static LoadedMod* load_mech(const std::string& borrow, const std::string& mech) {
  std::string d = mod_dir("mech");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata characters\ncharacter b 14 soma\n");
  write_text(d + "\\main.lua", "");
  write_text(d + "\\characters.json", "{\"b\": {\"host\": \"soma\", \"borrow\": [" + borrow + "], \"mechanics\": " + mech + "}}");
  players_reset();
  run("mech");
  return find("mech");
}
static void test_mechanics() {
  auto move = [](const char* name, const char* from, int st) {
    return "{\"name\": \"" + std::string(name) + "\", \"from\": \"" + from + "\", \"state\": " + std::to_string(st) + "}";
  };
  auto group = [](const char* from, const char* g) {
    return "{\"from\": \"" + std::string(from) + "\", \"group\": \"" + g + "\"}";
  };
  const std::string magnes = move("m1", "shanoa", 37) + ", " + move("m2", "shanoa", 38),
                    charge = move("c1", "charlotte", 37) + ", " + move("c2", "charlotte", 38) + ", " + move("c3", "charlotte", 39),
                    guardian = move("g1", "soma", 38) + ", " + move("g2", "soma", 39);
  LoadedMod* m = load_mech(magnes + ", " + charge, "[" + group("shanoa", "magnes") + ", " + group("charlotte", "charge") + ", " +
                                                       group("julius", "whip_alt") + "]");
  uint8_t g[kMaxCharMech] = {};
  bool on = m && !m->mod.off.load() && char_mechanics(14, g, kMaxCharMech) == 3;
  if (!on) printf("%s", g_log.c_str());
  CHECK(on && !strcmp(charhost::kGroups[g[0]].name, "magnes") && !strcmp(charhost::kGroups[g[1]].name, "charge") &&
            !strcmp(charhost::kGroups[g[2]].name, "whip_alt") && charhost::kGroups[g[2]].caps == 0x200,
        "mechanics: three groups in the entry's order");
  CHECK(char_mechanics(13, g, kMaxCharMech) == 0 && char_mechanics(14, g, 1) == 1, "mechanics: another seat none; max kept");
  const uint16_t tag = on ? m->mod.chars[0].layout : 0;
  m = load_mech(magnes + ", " + charge, "[" + group("shanoa", "magnes") + "]");
  CHECK(m && !m->mod.off.load() && m->mod.chars[0].nborrow == 5 && m->mod.chars[0].nmech == 1 && m->mod.chars[0].layout != tag,
        "mechanics: more than 4 borrowed moves load; other groups give another layout tag");
  std::string eight, nine;
  for (int i = 0; i < 9; i++) {
    nine += (i ? ", " : "") + move(("b" + std::to_string(i)).c_str(), "simon", 23);
    if (i == 7) eight = nine;
  }
  m = load_mech(eight, "[]");
  CHECK(m && !m->mod.off.load() && m->mod.chars[0].nborrow == 8, "borrow: 8 moves load");
  std::string many;
  for (int i = 0; i < 9; i++) many += (i ? ", " : "") + group("julius", "whip_alt");
  struct Bad { std::string borrow, mech; const char* want; };
  const Bad bad[] = {
      {"", "[" + many + "]", "at most 8 groups"},
      {"", "{}", "at most 8 groups"},
      {"", "[" + group("shanoa", "nope") + "]", "mechanics 1: {\"from\""},
      {"", "[" + group("nobody", "magnes") + "]", "mechanics 1: {\"from\""},
      {"", "[5]", "mechanics 1: {\"from\""},
      {"", "[" + group("julius", "whip_alt") + ", " + group("julius", "whip_alt") + "]", "can't be on one character"},
      {charge + ", " + guardian, "[" + group("charlotte", "charge") + ", " + group("soma", "guardian") + "]",
       "can't be on one character"},
      {move("m1", "shanoa", 37), "[" + group("shanoa", "magnes") + "]", "needs shanoa state 38 in \"borrow\""},
      {nine, "[]", "at most 8 moves"},
  };
  for (const Bad& k : bad) {
    m = load_mech(k.borrow, k.mech);
    bool ok = (!m || m->mod.off.load()) && has(k.want);
    if (!ok) printf("%s", g_log.c_str());
    CHECK(ok, (std::string("mechanics refused at load: ") + k.want).c_str());
  }
}

int main() {
  setvbuf(stdout, nullptr, _IONBF, 0);
  thread_init();
  clock_calibrate();
  handles_init(g_handles, 1u << 16);
  g_game = {};
  g_game.call = &mock_call;
  g_game.field = &mock_field;
  g_game.players = &mock_players;
  g_game.strike = &mock_strike;
  g_game.host_rd = &mock_host_rd;
  g_game.host_wr = &mock_host_wr;
  char cwd[MAX_PATH];
  GetCurrentDirectoryA(MAX_PATH, cwd);
  g_root = std::string(cwd) + "\\out\\char_tmp";
  CreateDirectoryA(g_root.c_str(), nullptr);
  test_smoke();
  test_hero();
  test_refusals();
  test_motions();
  test_wasm();
  test_wasm_host_proof();
  test_record();
  test_select_voice();
  test_mechanics();
  test_borrow();
  test_menupal_lua();
  test_menupal_wasm();
  printf("%d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
