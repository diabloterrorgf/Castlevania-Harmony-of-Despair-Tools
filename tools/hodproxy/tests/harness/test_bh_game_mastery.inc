// hod.mastery (spec v0.69): this machine's save model's mastery words through the bridge's saved_mastery, from Lua and
// WebAssembly (wasm_test/mastery.c). Player 0 is this machine's (character 7), player 1 a remote copy (character 9).
// Included by test_bh_game.cpp.
static int g_mastery_character, g_mastery_index;
static int64_t mock_saved_mastery(uint8_t* base, int character, int index) {
  if (base != g_fake_base || character < 1 || character > 16 || index < 0 || index >= 50) return -1;
  g_mastery_character = character, g_mastery_index = index;
  return character * 1000 + index;   // (any word: character and index both show in it)
}

static const char kMasteryLua[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "ok" or tostring(e):gsub("^.-hod%.", "hod.") end
step = 0
hod.on("after_update", function(p)
  if p.index ~= 0 then P1 = p return end
  if step ~= 1 then return end
  m1 = hod.mastery(p, "subweapon", 5)
  m2 = hod.mastery(p, 6, 3)
  m3 = hod.mastery(10, "spirit", 0)
  m4 = hod.mastery(16, 8, 49)
  m_far = hod.mastery(p, "subweapon", 50) == nil
  m_remote = hod.mastery(P1, "subweapon", 5) == nil
  e1 = err(function() hod.mastery(p, "weapon", 1) end)
  e2 = err(function() hod.mastery(p, "subweapon", -1) end)
  e3 = err(function() hod.mastery(0, "subweapon", 1) end)
  e4 = err(function() hod.mastery(17, "subweapon", 1) end)
  e5 = err(function() hod.mastery("x", "subweapon", 1) end)
  e6 = err(function() hod.mastery(p, "subweapon", 1.5) end)
  e7 = err(function() hod.mastery(2.5, "subweapon", 1) end)
end)
)";

static void test_mastery_lua() {
  players_reset();
  g_p[0].character = 7, g_p[1].character = 9;
  g_game.saved_mastery = &mock_saved_mastery;
  std::string d = mod_dir("gmastery");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", kMasteryLua);
  CHECK(run("gmastery") == 1, "mastery lua: the mod loads");
  LoadedMod* m = find("gmastery");
  if (!m || !m->lua) return (void)printf("%s", g_log.c_str());
  lua_State* L = m->lua->L;
  auto num = [&](const char* n) {
    lua_getglobal(L, n);
    double v = lua_isnil(L, -1) ? -12345 : lua_tonumber(L, -1);
    lua_pop(L, 1);
    return v;
  };
  auto boolean = [&](const char* n) {
    lua_getglobal(L, n);
    int v = lua_type(L, -1) == LUA_TBOOLEAN ? lua_toboolean(L, -1) : -1;
    lua_pop(L, 1);
    return v;
  };
  auto has_s = [&](const char* n, const char* part) { return gstr(m, n).find(part) != std::string::npos; };
  ev_stage_enter(); ev_stage_start();
  frame();
  lua_pushinteger(L, 1), lua_setglobal(L, "step");
  frame();
  CHECK(num("m1") == 7005 && num("m2") == 7003, "mastery: this machine's player reads its own character's words");
  CHECK(num("m3") == 10000 && num("m4") == 16049, "mastery: a character number reads that character's words");
  CHECK(boolean("m_far") == 1 && boolean("m_remote") == 1, "mastery: nil for index 50+ and for a remote player");
  CHECK(has_s("e1", "earns no mastery") && has_s("e2", "index must be") && has_s("e3", "character must be 1..16") &&
            has_s("e4", "character must be 1..16") && has_s("e5", "must be a player or a character") &&
            has_s("e6", "index must be") && has_s("e7", "character must be 1..16"),
        "mastery: bad arguments raise");
  g_game.saved_mastery = nullptr;
  int64_t before = g_mastery_index;
  lua_pushinteger(L, 1), lua_setglobal(L, "step");
  frame();
  CHECK(num("m1") == -12345 && num("m3") == -12345 && g_mastery_index == before,
        "mastery: nil when the bridge has no save read");
  ev_stage_end();
}

static void test_mastery_wasm() {
  players_reset();
  g_p[0].character = 7, g_p[1].character = 9;
  g_game.saved_mastery = &mock_saved_mastery;
  std::string d = mod_dir("gmasteryw");
  write_text(d + "\\behaviour.txt", "api 1\nwasm main\n");
  std::string wasm = read_text("out/mastery.wasm");
  CHECK(wasm.size() > 8, "mastery wasm: the module was built");
  write_text(d + "\\main.wasm", wasm);
  CHECK(run("gmasteryw") == 1, "mastery wasm: the mod loads");
  LoadedMod* m = find("gmasteryw");
  if (!m || m->mod.off.load() || !m->nwasm) return (void)printf("%s", g_log.c_str());
  ev_stage_enter(); ev_stage_start();
  frame();
  frame();
  CHECK(has("mastery: 7005 10003 16049 -1 -1"),
        "mastery wasm: own player, a character number, index 49; -1 for index 50 and the remote player");
  frame();   // (its 3rd update: kind 1 (weapon) traps, the mod goes off)
  CHECK(m->mod.off.load() && has("kind must earn mastery"), "mastery wasm: a kind without mastery traps");
  ev_stage_end();
  g_game.saved_mastery = nullptr;
}
