// v0.38 (bh_menuitems.h hod.menu_value): retained rows over the status summary's numbers (set / add / withdraw, every
// character or one, load order). The game side (features.h behaviour_menu_values: which character, which words are
// written) has its own golden test (test_bh_fields_golden.cpp menu_value_rows). Included by test_bh_game.cpp after
// test_bh_game_itemname.inc; out\menuvalue.wasm from wasm_test\menuvalue.c (build_game.cmd).
static const char kMenuValueA[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "ok" or tostring(e) end
v1 = hod.menu_value("str", 123)
v2 = hod.menu_value("con", {add = 7})
v3 = hod.menu_value("int", 456, 3)
v4 = hod.menu_value("atk", {set = 100})
v5 = hod.menu_value("atk1", {add = 5})
v6 = hod.menu_value("resist.stone", -50, 3)
v7 = hod.menu_value("hp", 1)
v8 = hod.menu_value("mnd", 9, 3)
v9 = hod.menu_value("mnd", {add = 1})
e_name = err(function() hod.menu_value("luck", 1) end)
e_nostr = err(function() hod.menu_value(5, 1) end)
e_frac = err(function() hod.menu_value("str", 1.5) end)
e_empty = err(function() hod.menu_value("str", {}) end)
e_both = err(function() hod.menu_value("str", {set = 1, add = 1}) end)
e_big = err(function() hod.menu_value("str", 100000) end)
e_small = err(function() hod.menu_value("str", {add = -100000}) end)
e_str = err(function() hod.menu_value("str", "5") end)
e_tfrac = err(function() hod.menu_value("str", {add = 0.5}) end)
e_ch0 = err(function() hod.menu_value("str", 1, 0) end)
e_ch17 = err(function() hod.menu_value("str", 1, 17) end)
e_chx = err(function() hod.menu_value("str", 1, "x") end)
hod.on("stage_start", function() hod.menu_value("hp", nil) hod.menu_value("int", nil, 3) end)
)";
static const char kMenuValueB[] = "hod.menu_value('con', {add = 3})\nhod.menu_value('str', 77, 3)\n"
                                  "hod.menu_value('def', {add = 2})\n";
static const char kMenuValueC[] = R"(
local names = {"hp", "mp", "hp_max", "mp_max", "atk", "atk1", "atk2", "def", "str", "int", "con", "mnd", "lck",
  "resist.slash", "resist.strike", "resist.pierce", "resist.fire", "resist.ice", "resist.lightning", "resist.holy",
  "resist.dark", "resist.poison", "resist.curse", "resist.stone"}
n_ok, n_full = 0, 0
for ch = 1, 16 do
  for _, nm in ipairs(names) do
    if hod.menu_value(nm, 1, ch) then n_ok = n_ok + 1 else n_full = n_full + 1 end
  end
end
)";

static long long mv_gint(LoadedMod* m, const char* name) {
  lua_State* L = m->lua->L;
  lua_getglobal(L, name);
  long long v = lua_isinteger(L, -1) ? (long long)lua_tointeger(L, -1) : -1;
  lua_pop(L, 1);
  return v;
}
// The words of a block whose word i holds 10 + i, after the rows for character ch
static std::vector<float> menu_value_shown(uint32_t ch, uint32_t* touched = nullptr) {
  std::vector<float> w(kMenuValueWords);
  for (int i = 0; i < kMenuValueWords; i++) w[i] = (float)(10 + i);
  uint32_t t = 0;
  menu_value_apply(ch, w.data(), &t);
  if (touched) *touched = t;
  return w;
}

static void test_menuvalue_lua() {
  players_reset();
  std::string a = mod_dir("gmva"), bdir = mod_dir("gmvb"), cdir = mod_dir("gmvc");
  write_text(a + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(a + "\\main.lua", kMenuValueA);
  write_text(bdir + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(bdir + "\\main.lua", kMenuValueB);
  write_text(cdir + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(cdir + "\\main.lua", kMenuValueC);
  CHECK(run("gmva,gmvb") == 2, "menu value: both load");
  LoadedMod *ma = find("gmva"), *mb = find("gmvb");
  if (!ma || !mb || !ma->lua) return (void)printf("%s", g_log.c_str());
  lua_State* L = ma->lua->L;
  bool all = true;
  for (const char* n : {"v1", "v2", "v3", "v4", "v5", "v6", "v7", "v8", "v9"}) {
    lua_getglobal(L, n);
    all = all && lua_type(L, -1) == LUA_TBOOLEAN && lua_toboolean(L, -1);
    lua_pop(L, 1);
  }
  CHECK(all, "menu value: set at load (true)");
  all = gstr(ma, "e_name").find("name must be one of") != std::string::npos &&
        gstr(ma, "e_nostr").find("name must be one of") != std::string::npos;
  CHECK(all, "menu value: an unknown name or a non-string name raises");
  all = true;
  for (const char* n : {"e_frac", "e_empty", "e_both", "e_big", "e_small", "e_str", "e_tfrac"})
    all = all && gstr(ma, n).find("value must be a whole number -99999..99999") != std::string::npos;
  CHECK(all, "menu value: a float, {}, both keys, past +-99999, a string or a fractional add raises");
  all = true;
  for (const char* n : {"e_ch0", "e_ch17", "e_chx"})
    all = all && gstr(ma, n).find("character must be a whole number 1-16 or nil") != std::string::npos;
  CHECK(all, "menu value: character 0, 17 or a string raises");
  uint32_t t = 0;
  std::vector<float> w = menu_value_shown(3, &t);
  CHECK(w[0] == 1 && w[1] == 11, "menu value: hp set to 1; mp untouched");
  CHECK(w[4] == 105 && w[5] == 100, "menu value: atk sets both hands, then atk1 adds (inside a mod by name)");
  CHECK(w[6] == 18, "menu value: def + 2 (the second mod)");
  CHECK(w[7] == 77, "menu value: str: the later mod's character row wins over the earlier any-character set");
  CHECK(w[8] == 456 && w[22] == -50, "menu value: character 3's own rows (int, resist.stone)");
  CHECK(w[9] == 29, "menu value: con: adds stack over mods (19 + 7 + 3)");
  CHECK(w[10] == 9, "menu value: mnd: inside a mod the any-character add, then the character's set");
  CHECK(w[11] == 21 && w[23] == 33 && w[2] == 12 && w[3] == 13 && w[12] == 22 && w[21] == 31,
        "menu value: words without rows untouched (lck, the 12th resistance, max HP/MP, the others)");
  CHECK(t == (1u << 0 | 1u << 4 | 1u << 5 | 1u << 6 | 1u << 7 | 1u << 8 | 1u << 9 | 1u << 10 | 1u << 22),
        "menu value: touched: exactly the written words");
  w = menu_value_shown(5);
  CHECK(w[7] == 123 && w[8] == 18 && w[10] == 21 && w[22] == 32 && w[9] == 29,
        "menu value: another character: the any-character rows only");
  uint32_t t0 = 99, t17 = 99;
  w = menu_value_shown(0, &t0);
  menu_value_shown(17, &t17);
  CHECK(t0 == 0 && t17 == 0 && w[7] == 17, "menu value: character 0 or 17: nothing");
  std::vector<float> nan(kMenuValueWords, std::nanf(""));
  uint32_t tn = 0;
  menu_value_apply(3, nan.data(), &tn);
  CHECK(tn == 0, "menu value: a word that is not a number is left alone");
  mb->mod.off.store(true);
  w = menu_value_shown(3);
  CHECK(w[7] == 123 && w[9] == 26 && w[6] == 16, "menu value: a mod off: its rows skipped");
  mb->mod.off.store(false);
  ev_stage_start();   // (hp and character 3's int withdrawn)
  w = menu_value_shown(3);
  CHECK(w[0] == 10 && w[8] == 18 && w[7] == 77, "menu value: nil withdraws (the any-character row and a character's)");
  ev_stage_end();
  CHECK(run("gmva,gmvb,gmvc") == 3, "menu value: three mods load");
  ma = find("gmva"), mb = find("gmvb");
  LoadedMod* mc = find("gmvc");
  if (!ma || !mb || !mc || !mc->lua) return (void)printf("%s", g_log.c_str());
  CHECK(mv_gint(mc, "n_ok") == kMenuItemMax - 12 && mv_gint(mc, "n_full") == 16 * kMenuValueNameN - (kMenuItemMax - 12),
        "menu value: the shared 256-row table fills: false past it");
  CHECK(!menu_value_set(&ma->mod, 1, 0, false, MV_SET, 5), "menu value: a full table refuses a new row");
  mc->mod.off.store(true);
  w = menu_value_shown(3);
  CHECK(w[7] == 77 && w[9] == 29 && w[1] == 11, "menu value: the full table's rows of a mod off are skipped");
  CHECK(menu_value_set(&ma->mod, 3, 1, false, MV_SET, 5), "menu value: full: a mod off's row is taken over");
  w = menu_value_shown(3);
  CHECK(w[1] == 5, "menu value: the taken-over row applies");
  CHECK(menu_value_set(&ma->mod, 3, 1, true, MV_SET, 0) && menu_value_shown(3)[1] == 11, "menu value: withdrawn again");
  mc->mod.off.store(false);
  run("");
  CHECK(g_mitems_n.load() == 0 && menu_value_shown(3)[7] == 17, "menu value: rows go with the mod record");
  if (g_fail) printf("%s", g_log.c_str());
}

static void test_menuvalue_wasm() {
  players_reset();
  g_p[0].local = 1, g_p[1].local = 0;
  std::string d = mod_dir("gmvw");
  write_text(d + "\\behaviour.txt", "api 1\nwasm main\n");
  std::string wasm = read_text("out/menuvalue.wasm");
  CHECK(wasm.size() > 8, "menu value wasm: the module was built");
  write_text(d + "\\main.wasm", wasm);
  CHECK(run("gmvw") == 1, "menu value wasm: the mod loads");
  LoadedMod* m = find("gmvw");
  if (!m || m->mod.off.load() || !m->nwasm) return (void)printf("%s", g_log.c_str());
  std::vector<float> w1 = menu_value_shown(1), w2 = menu_value_shown(2);
  CHECK(has("values: 1 1 1") && w1[7] == 50 && w2[7] == 55 && w1[11] == 21 && w2[4] == 7 && w2[5] == 7,
        "menu value wasm: set for every character, add for one, a withdrawn row, atk");
  ev_stage_start();
  frame();
  CHECK(m->mod.off.load(), "menu value wasm: an unknown name traps");
  ev_stage_end();
  run("");
}
