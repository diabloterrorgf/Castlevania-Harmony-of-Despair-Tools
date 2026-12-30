// Script values (docs/research/OPENHOD_SCRIPT_VALUES_PLAN.md): an api 2 mod's items and characters are values or names,
// never numbers. OpenHoD only; the mock game is the game suite's, the identity registry is the fake below. Built by
// build_fork.cmd (suite "values"), run by run_fork.py. A Lua script's checks come back as T(name, ok) lines.
#include <map>
#include <set>
#include <string>

#define main game_suite_main
#include "test_bh_game.cpp"
#undef main

// --- the fake registry: "aaaaaaaa-0000-0000-0000-<id>" an item, "cccccccc-...-<n>" a character ---------------------------
static const uint32_t kExtGlyph = 0x10000u + (9u << 20) + 1;   // (glyph index 101)
static const uint32_t kExtMartial = 0x10000u + (12u << 20) + 3;   // (martial art index 103)
static std::map<uint32_t, uint32_t> g_item_moved;   // UUID number -> this start's id (absent: the same)
static std::set<uint32_t> g_item_gone;              // (not installed this start)
static int g_run_dormant = 0;                       // the run id of character 500 (0: none now)
static bool uuid_n(const char* u, const char* head, uint32_t* n) {
  if (strncmp(u, head, 24)) return false;
  *n = (uint32_t)strtoul(u + 24, nullptr, 16);
  return true;
}
static void uuid_of(char out[37], const char* head, uint32_t n) { snprintf(out, 37, "%s%012x", head, n); }
static const char kIH[] = "aaaaaaaa-0000-0000-0000-", kCH[] = "cccccccc-0000-0000-0000-";
static bool f_item_of_uuid(const char* u, uint32_t* id) {
  uint32_t n;
  if (!uuid_n(u, kIH, &n) || g_item_gone.count(n) || (n > 8330 && n != kExtGlyph && n != kExtMartial)) return false;
  auto it = g_item_moved.find(n);
  *id = it == g_item_moved.end() ? n : it->second;
  return true;
}
static bool f_uuid_of_item(uint32_t id, char out[37]) {
  for (auto& [n, to] : g_item_moved)
    if (to == id) return uuid_of(out, kIH, n), true;
  if (id > 8330 && id != kExtGlyph && id != kExtMartial) return false;
  return uuid_of(out, kIH, id), true;
}
static bool f_item_official(uint32_t id) { return id <= 8330 && id != 0x815 && id != 0x816; }
static bool f_uuid_of_char(int id, char out[37]) {
  if (id >= 12 && id <= 15) return false;
  if (id == 0x120) return uuid_of(out, kCH, 0x777), true;
  if (g_run_dormant && id == g_run_dormant) return uuid_of(out, kCH, 0x500), true;
  return id >= 1 && id <= 16 ? (uuid_of(out, kCH, (uint32_t)id), true) : false;
}
static int f_char_official(const char* u) {
  uint32_t n;
  return uuid_n(u, kCH, &n) && n >= 1 && n <= 16 && (n < 12 || n == 16) ? (int)n : 0;
}
static bool f_char_installed(const char* u) {
  uint32_t n;
  return uuid_n(u, kCH, &n) && (n == 0x777 || n == 0x500);
}
static int f_run_of_uuid(const char* u) {
  uint32_t n;
  if (!uuid_n(u, kCH, &n)) return -1;
  return n == 0x777 ? 0x120 : n == 0x500 && g_run_dormant ? g_run_dormant : -1;
}
static bool f_char_known(int id) { return id == 0x120 || (g_run_dormant && id == g_run_dormant); }
static bool f_item_name(uint32_t id, char* out, size_t cap) { return snprintf(out, cap, "Item %u", id), id != 77; }
static bool f_char_name(int id, char* out, size_t cap) { return snprintf(out, cap, "Char %d", id), true; }

static const char kT[] = R"LUA(
out = {}
function T(name, ok) out[#out + 1] = (ok and "ok " or "FAIL ") .. name end
function E(name, want, f, ...)
  local ok, err = pcall(f, ...)
  local hit = not ok and type(err) == "string" and err:find(want, 1, true) ~= nil
  out[#out + 1] = (hit and "ok " or "FAIL ") .. name .. (hit and "" or (": " .. tostring(err)))
end
)LUA";
static void script_results(LoadedMod* m, const char* what, int least) {
  lua_State* L = m->lua->L;
  lua_getglobal(L, "out");
  const int n = (int)lua_rawlen(L, -1);
  for (int i = 1; i <= n; i++) {
    lua_rawgeti(L, -1, i);
    const char* s = lua_tostring(L, -1);
    const bool ok = s && !strncmp(s, "ok ", 3);
    CHECK(ok, (std::string(what) + ": " + (s ? s + (ok ? 3 : 5) : "?")).c_str());
    lua_pop(L, 1);
  }
  lua_pop(L, 1);
  lua_pushnil(L), lua_setglobal(L, "out");
  luaL_dostring(L, "out = {}");
  CHECK(n >= least, (std::string(what) + ": every check ran").c_str());
}
static int run2(const char* list) {
  reset();
  SetEnvironmentVariableA("HOD_BEHAVIOUR", list);
  SetEnvironmentVariableA("HOD_FEATURE_DATA", g_root.c_str());
  return load_mods(2, sink);
}

// --- step 2: the values themselves -----------------------------------------------------------------------------------------
static const char kValuesLua[] = R"LUA(
local I, C = "aaaaaaaa-0000-0000-0000-", "cccccccc-0000-0000-0000-"
T("hod.api is 2", hod.api == 2)
local ref = hod.item("refectio")
T("a local name", ref ~= nil and ref.id == "refectio" and ref.uuid == I .. "000000000815")
T("a UUID, any case", hod.item((I .. "000000000815"):upper()) == ref)
T("another item is another value", hod.item("arma-custos") ~= ref)
T("a game: name", hod.item("game:weapon/confodere").uuid == I .. "000000000042")
T("the first and last game: names", hod.item("game:armor/zz") ~= nil and hod.item("game:weapon/zz") ~= nil)
T("unknown names are nil", hod.item("nope") == nil and hod.item("game:weapon/nope") == nil and hod.item("game:") == nil
  and hod.item("") == nil and hod.item(I .. "0000ffffffff") == nil)
T("a value is its own value", hod.item(ref) == ref)
local t = {[ref] = 1}
T("a table key", t[hod.item("refectio")] == 1 and t[hod.item("arma-custos")] == nil)
E("no arithmetic", "arithmetic", function() return ref + 1 end)
E("no comparison", "compare", function() return ref < hod.item("arma-custos") end)
T("fields", ref.name == "Item 2069" and ref.kind == "glyph" and ref.official == false)
T("an official item", hod.item("game:weapon/confodere").official == true and hod.item("game:weapon/confodere").kind == "weapon"
  and hod.item("game:weapon/confodere").id == nil)
T("a name that can't be read is nil", hod.item(I .. "00000000004d").name == nil)
local ext = hod.item(I .. "000000910001")
T("an extension item", ext ~= nil and ext.kind == "glyph" and ext.uuid == I .. "000000910001")
T("an unknown field is nil", ref.hp == nil and ref.index == nil)
E("hod.get of an unknown field", "unknown field 'hp' of item value", hod.get, ref, "hp")
T("hod.get of a value", hod.get(ref, "kind") == "glyph")
E("a field can't be written", "can't be written", function() ref.name = "x" end)
T("hod.exists", hod.exists(ref) == true and hod.exists(hod.character("game:character/shanoa")) == true)
E("a number is no item", "not a number (got 1571)", hod.item, 1571)
E("nor is nothing", "not a nil", hod.item, nil)
E("a character is no item", "not a character value", hod.item, hod.character("game:character/shanoa"))
E("hod.data items", "use hod.item", hod.data, "items")
E("hod.data characters", "use hod.character", hod.data, "characters")
T("the mod's own data", hod.data("mine").a == 5)
local sh = hod.character("game:character/shanoa")
T("a character", sh ~= nil and sh.uuid == C .. "000000000003" and sh.official and sh.name == "Char 3" and sh.kind == nil)
T("the same by UUID", hod.character(C .. "000000000003") == sh)
local mod = hod.character(C .. "000000000777")
T("a mod character", mod ~= nil and mod ~= sh and mod.official == false and mod.name == "Char 288")
dormant = hod.character(C .. "000000000500")
T("a dormant character is a value", dormant ~= nil and dormant ~= mod and dormant.uuid == C .. "000000000500" and dormant.name == nil)
T("one no package has is nil", hod.character(C .. "000000000900") == nil and hod.character("nope") == nil)
T("an item's UUID is no character", hod.character(I .. "000000000042") == nil)
E("a number is no character", "not a number (got 3)", hod.character, 3)
E("an item is no character", "not a item value", hod.character, ref)
hod.on("frame", function(p)
  if p.index ~= 0 then return end
  seen = hod.character(p)
end, {filter = {player = true}})
)LUA";

static void write_names() {
  CreateDirectoryA((g_root + "\\kinds").c_str(), nullptr);
  write_text(g_root + "\\kinds\\game_names.txt",
             "gamenames 1\n"
             "armor/zz aaaaaaaa-0000-0000-0000-000000000227\n"
             "character/shanoa cccccccc-0000-0000-0000-000000000003\n"
             "glyph/luminatio aaaaaaaa-0000-0000-0000-000000000810\n"
             "martial/kick aaaaaaaa-0000-0000-0000-0000000008a5\n"
             "spell/fire aaaaaaaa-0000-0000-0000-000000000746\n"
             "subweapon/axe aaaaaaaa-0000-0000-0000-000000000612\n"
             "weapon/confodere aaaaaaaa-0000-0000-0000-000000000042\n"
             "weapon/zz aaaaaaaa-0000-0000-0000-000000000043\n");
}
static void test_values() {
  std::string d = mod_dir("vals");
  write_text(d + "\\behaviour.txt", "api 2\nlua main\ndata items\ndata mine\n");
  write_text(d + "\\items.json", items_json(8));
  write_text(d + "\\mine.json", "{\"a\": 5}");
  write_text(d + "\\main.lua", std::string(kT) + kValuesLua);
  std::string o = mod_dir("old");
  write_text(o + "\\behaviour.txt", "api 1\nlua main\ndata items\n");
  write_text(o + "\\items.json", items_json(8));
  write_text(o + "\\main.lua", std::string(kT) + R"LUA(
T("api 1 beside it", hod.api == 1 and hod.item == nil and hod.data("items").refectio.id == 2069)
E("api 1 hod.character", "must be a player handle", hod.character, "shanoa")
)LUA");
  CHECK(run2("vals,old") == 2, "values: both mods load");
  LoadedMod *m = find("vals"), *old = find("old");
  if (!m || !m->lua || !old || !old->lua) return (void)printf("%s\n", g_log.c_str());
  if (m->mod.off.load()) printf("%s\n", g_log.c_str());
  script_results(m, "values", 34);
  script_results(old, "api 1", 2);
  lua_State* L = m->lua->L;
  auto same = [&](const char* expr) {
    luaL_dostring(L, (std::string("return ") + expr).c_str());
    const bool b = lua_toboolean(L, -1);
    lua_settop(L, 0);
    return b;
  };
  g_p[0].character = 3;
  ev_stage_enter(); ev_stage_start();
  frame();
  CHECK(same("seen == hod.character('game:character/shanoa')"), "values: hod.character(player), an official one");
  g_p[0].character = 0x120;
  frame();
  CHECK(same("seen == hod.character('cccccccc-0000-0000-0000-000000000777')"), "values: hod.character(player), a mod character");
  g_run_dormant = 0x1A0;
  g_p[0].character = 0x1A0;
  frame();
  CHECK(same("seen == dormant and dormant.name == 'Char 416'"), "values: a dormant character keeps its value when it gets a run id");
  g_run_dormant = 0, g_p[0].character = 3;
  ev_stage_end();
  CHECK(!m->mod.off.load(), "values: the mod is still on");

  // the C++ side: packing, the kinds, the file
  bhfork::ItemArg a;
  CHECK(bhfork::item_arg_of(kExtGlyph, &a) && a.type == 9 && a.index == 101, "values: an extension id's type and index");
  CHECK(bhfork::item_arg_of(51, &a) && a.type == 3 && a.index == 0 && bhfork::item_arg_of(8330, &a) && a.type == 15 && a.index == 9,
        "values: the first weapon and the last stock id");
  CHECK(!bhfork::item_arg_of(0, &a) && !bhfork::item_arg_of(8331, &a), "values: no item's ids");
  CHECK(value_of_wasm(value_to_wasm(item_value(kExtMartial))) == item_value(kExtMartial) && !value_of_wasm(1571) &&
            !value_of_wasm(0x40000000) && !value_of_wasm(0x60000000) && !value_of_wasm(0x6F000001) && !value_of_wasm(-1),
        "values: a WebAssembly value is tagged");
  bool kinds = true;
  for (int c = 1; c <= kCastKindMax; c++) {
    const int t = bhfork::type_of_cast_kind(c);
    kinds = kinds && (c == 9 || c == 11 ? !t : t && bhfork::cast_kind_of_type(t) == c && bhfork::game_kind_of_type(t) == game_skill_kind(c));
  }
  for (const auto& c : kCastKindNames)   // (the same thing has the same place in both name lists, whatever its spelling)
    if (const int t = bhfork::type_of_cast_kind(c.kind)) kinds = kinds && t >= 3 && t <= 12 && t != 4;
  CHECK(kinds, "values: every cast kind agrees with the engine's own list");
  std::string why;
  auto parse = [&](const char* s) { return bhfork::game_names_parse(s, strlen(s), &why); };
  CHECK(!parse("") && !parse("gamenames 2\n") && !parse("gamenames 1\nweapon/b aaaaaaaa-0000-0000-0000-000000000042\nweapon/a aaaaaaaa-0000-0000-0000-000000000042\n") &&
            !parse("gamenames 1\nweapon/b 42\n") && !parse("gamenames 1\nweapon aaaaaaaa-0000-0000-0000-000000000042\n"),
        "values: game_names.txt of another form is refused");
  CHECK(parse("gamenames 1\r\nweapon/b aaaaaaaa-0000-0000-0000-000000000042\r\nweapon/b-2 aaaaaaaa-0000-0000-0000-000000000043"),
        "values: CRLF and no last line end");
  char u[37];
  CHECK(bhfork::game_name_uuid("weapon/b", u) && u[35] == '2' && bhfork::game_name_uuid("weapon/b-2", u) && u[35] == '3' &&
            !bhfork::game_name_uuid("weapon/", u),
        "values: a name that starts another");
}

// Whose a handler is, when a character that lists its script isn't in the game (B-bh-api2-filter-hears-all): an entry
// without a UUID and without a character line of its own has no place. Its script hears no other character's events
static void test_values_owners() {
  std::string d = mod_dir("own");
  write_text(d + "\\behaviour.txt", "api 2\nlua lost\nlua both\nlua free\ndata characters\n");
  write_text(d + "\\characters.json", "{\"far\": {\"scripts\": [\"lost\", \"both\"]}, "
                                      "\"near\": {\"uuid\": \"cccccccc-0000-0000-0000-000000000777\", \"scripts\": [\"both\"]}}");
  for (const char* s : {"lost", "both", "free"})
    write_text(d + "\\" + s + ".lua", std::string(s) + "_n = 0 hod.on('mp_gain', function() " + s + "_n = " + s + "_n + 1 end)\n" +
                                      "hod.on('stage_start', function() " + s + "_s = 1 end)\n");
  CHECK(run2("own") == 1, "owners: the mod loads");
  LoadedMod* m = find("own");
  if (!m || !m->lua) return (void)printf("%s\n", g_log.c_str());
  auto num = [&](const char* name) {
    lua_getglobal(m->lua->L, name);
    const int v = (int)lua_tointeger(m->lua->L, -1);
    return lua_pop(m->lua->L, 1), v;
  };
  auto gain = [&](int character) {
    g_p[0].character = character;
    double mp = 10;
    GameScope s(&g_ctx_tag, g_fake_base);
    ev_mp_gain(g_p[0].guest, 0, MPS_HEARTS, &mp);
  };
  g_p[0].character = 3;
  ev_stage_enter(); ev_stage_start();
  frame();
  CHECK(num("lost_s") == 1 && num("both_s") == 1 && num("free_s") == 1, "owners: an event without a player reaches every script");
  gain(3);
  CHECK(num("lost_n") == 0 && num("both_n") == 0 && num("free_n") == 1, "owners: another character's event: only the script nobody lists");
  gain(0x120);
  CHECK(num("lost_n") == 0 && num("both_n") == 1 && num("free_n") == 2, "owners: the other character that lists it is heard");
  ev_stage_end();
  g_p[0].character = 3;
  CHECK(!m->mod.off.load(), "owners: the mod is still on");
}

#include "test_bh_values_calls.inc"
#include "test_bh_values_net.inc"

int main(int argc, char** argv) {
  (void)argc, (void)argv;
  setvbuf(stdout, nullptr, _IONBF, 0);
  thread_init();
  clock_calibrate();
  handles_init(g_handles, 1u << 16);
  g_game = {&mock_call, &mock_field, &mock_set_mp, &mock_players, &mock_stage_size, &mock_sound, &mock_strike,
            &mock_guard_box, &mock_nearest_enemy};
  g_game.enemy_boxes = &mock_enemy_boxes, g_game.owned = &mock_owned;
  g_game.cast_skill = &mock_cast_skill, g_game.soul_orb = &mock_soul_orb, g_game.object_kind = &mock_object_kind;
  g_game.cell = &mock_cell, g_game.camera = &mock_camera;
  using namespace bhfork;
  g_item_of_uuid = &f_item_of_uuid, g_uuid_of_item = &f_uuid_of_item, g_item_official = &f_item_official;
  g_uuid_of_char = &f_uuid_of_char, g_char_official = &f_char_official, g_char_installed = &f_char_installed;
  g_run_of_uuid = &f_run_of_uuid, g_char_known = &f_char_known, g_item_name = &f_item_name, g_char_name = &f_char_name;
  char cwd[MAX_PATH];
  GetCurrentDirectoryA(MAX_PATH, cwd);
  g_root = std::string(cwd) + "\\out\\values_tmp";
  CreateDirectoryA(g_root.c_str(), nullptr);
  players_reset();
  write_names();
  test_values();
  test_values_owners();
  test_values_calls();
  test_values_net();
  printf("%d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
