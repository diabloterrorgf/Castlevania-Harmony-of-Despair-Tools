// hod.menu_palette (bh_menupal.h, spec "v0.43: hod.menu_palette"): a host character's palette row in the menus, per
// costume. Included by test_bh_char.cpp after test_bh_char_proof.inc; main() calls test_menupal_lua and
// test_menupal_wasm (out\menupal.wasm, built by build_char.cmd from wasm_test\menupal.c). The hook itself
// (features.h behaviour_palette_lookup) has its golden test (test_bh_fields_golden.cpp menu_palette_rows).
static const char kMenuPalLua[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "ok" or tostring(e) end
r1 = hod.menu_palette(0, 40)
r2 = hod.menu_palette(3, 255, "pal")
r3 = hod.menu_palette(4, 0)
e_cost = err(function() hod.menu_palette(8, 1) end)
e_neg = err(function() hod.menu_palette(-1, 1) end)
e_frac = err(function() hod.menu_palette(1.5, 1) end)
e_str = err(function() hod.menu_palette("0", 1) end)
e_row = err(function() hod.menu_palette(0, 256) end)
e_rowneg = err(function() hod.menu_palette(0, -1) end)
e_rowfrac = err(function() hod.menu_palette(0, 2.5) end)
e_char = err(function() hod.menu_palette(0, 1, "nobody") end)
e_chartype = err(function() hod.menu_palette(0, 1, {}) end)
hod.on("stage_start", function() hod.menu_palette(3, nil) end)
)";
static const char kMenuPalTwo[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "ok" or tostring(e) end
e_several = err(function() hod.menu_palette(0, 1) end)
r = hod.menu_palette(2, 7, "b")
)";
static const char kMenuPalNone[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "ok" or tostring(e) end
e_none = err(function() hod.menu_palette(0, 1) end)
)";

static std::string mp_global(LoadedMod* m, const char* n) {
  if (!m || !m->lua) return "<no state>";
  lua_State* L = m->lua->L;
  lua_getglobal(L, n);
  std::string s = lua_type(L, -1) == LUA_TBOOLEAN ? (lua_toboolean(L, -1) ? "true" : "false")
                  : lua_isstring(L, -1)           ? lua_tostring(L, -1)
                                                  : "<other>";
  lua_pop(L, 1);
  return s;
}
static int mp_row(int seat, int costume) {
  int r = -1;
  return menu_palette_row(seat, costume, &r) ? r : -1;
}
static int mp_answer(const char* stem, int preview, uint32_t costume) {
  int r = -1;
  return menu_palette_answer(menupal_fnv1(stem), preview, costume, &r) ? r : -1;
}

static void test_menupal_lua() {
  std::string d = mod_dir("mpal");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata characters\ncharacter pal 12 simon\n");
  write_text(d + "\\main.lua", kMenuPalLua);
  write_text(d + "\\characters.json", "{\"pal\": {\"host\": \"simon\", \"menu_palettes\": {\"1\": 50, \"7\": 3}}}");
  d = mod_dir("mptwo");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ncharacter a 13 simon\ncharacter b 14 simon\n");
  write_text(d + "\\main.lua", kMenuPalTwo);
  d = mod_dir("mpnone");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", kMenuPalNone);
  const char* bad[] = {"{\"8\": 1}", "{\"0\": 256}", "{\"0\": 1.5}", "{\"00\": 1}", "[1]", "{\"0\": \"1\"}"};
  for (int i = 0; i < 6; i++) {   // (one at a time: the loader refuses two mods on one seat)
    d = mod_dir("mpbad");
    write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata characters\ncharacter q 15 simon\n");
    write_text(d + "\\main.lua", "\n");
    write_text(d + "\\characters.json", std::string("{\"q\": {\"host\": \"simon\", \"menu_palettes\": ") + bad[i] + "}}");
    players_reset();
    g_log.clear();
    run("mpbad");
    LoadedMod* b = find("mpbad");
    CHECK(b && b->mod.off.load() && has("\"menu_palettes\" must be {\"<costume 0-7>\": <row 0-255>, ...}"), bad[i]);
    run("");
  }
  CHECK(mp_row(15, 0) == -1, "menu_palette: a refused entry sets no row");
  players_reset();
  run("mpal,mptwo,mpnone");
  LoadedMod *m = find("mpal"), *two = find("mptwo"), *none = find("mpnone");
  CHECK(m && !m->mod.off.load() && two && !two->mod.off.load() && none && !none->mod.off.load(), "menu_palette: the mods load");
  if (!m || !two || !none) return (void)printf("%s", g_log.c_str());
  CHECK(mp_global(m, "r1") == "true" && mp_global(m, "r2") == "true" && mp_global(m, "r3") == "true",
        "menu_palette: true (the only host character; named; row 0)");
  bool all = true;
  for (const char* n : {"e_cost", "e_neg", "e_frac", "e_str"})
    all = all && mp_global(m, n).find("costume must be a whole number 0-7") != std::string::npos;
  CHECK(all, "menu_palette: a costume outside 0-7, fractional or not a number raises");
  all = true;
  for (const char* n : {"e_row", "e_rowneg", "e_rowfrac"})
    all = all && mp_global(m, n).find("row must be a whole number 0-255 or nil") != std::string::npos;
  CHECK(all, "menu_palette: a row outside 0-255 or fractional raises");
  CHECK(mp_global(m, "e_char").find("'nobody' is not one of this mod's host characters") != std::string::npos &&
            mp_global(m, "e_chartype").find("character must be a name string") != std::string::npos,
        "menu_palette: a character that is none of the mod's, or not a string, raises");
  CHECK(mp_global(two, "e_several").find("several host characters: name one") != std::string::npos &&
            mp_global(two, "r") == "true",
        "menu_palette: several host characters: one must be named");
  CHECK(mp_global(none, "e_none").find("this mod has no host character") != std::string::npos,
        "menu_palette: a mod without a host character raises");
  CHECK(g_wants_menupal.load() && menu_palette_on(), "menu_palette: the hook is wanted and on");
  CHECK(mp_row(12, 0) == 40 && mp_row(12, 3) == 255 && mp_row(12, 4) == 0 && mp_row(12, 2) == -1,
        "menu_palette: the script's rows (row 0 is a row; unset costumes: the game's)");
  CHECK(mp_row(12, 1) == 50 && mp_row(12, 7) == 3, "menu_palette: the data entry's rows");
  CHECK(mp_row(14, 2) == 7 && mp_row(13, 2) == -1 && mp_row(15, 0) == -1, "menu_palette: per seat; a refused mod's none");
  CHECK(menu_palette_seat_set(12) && menu_palette_seat_set(14) && !menu_palette_seat_set(13) && !menu_palette_seat_set(15) &&
            !menu_palette_seat_set(11),
        "menu_palette: which seats have rows");
  CHECK(mp_answer("p_ch12", -1, 0) == 40 && mp_answer("chost12/p_ch12", -1, 1) == 50 && mp_answer("p_ch14", -1, 2) == 7,
        "lookup answer: a host body sprite by its name hash, in its costume");
  CHECK(mp_answer("p_ch12", -1, 2) == -1 && mp_answer("p_ch12", -1, 8) == -1 && mp_answer("p_ch12", -1, 255) == -1,
        "lookup answer: an unset costume, or a row byte past 7: the game's");
  CHECK(mp_answer("p_simon", -1, 0) == -1 && mp_answer("p_ch13", -1, 0) == -1 && mp_answer("p_nathan", -1, 0) == -1,
        "lookup answer: other sprites, or a seat without rows: the game's");
  CHECK(mp_answer("ui_face12", 14, 2) == 7 && mp_answer("p_ch12", 14, 0) == -1,
        "lookup answer: the captured preview goes by its seat, not its name hash");
  ev_stage_start();   // (the handler withdraws costume 3)
  CHECK(mp_answer("p_ch12", -1, 0) == -1 && mp_answer("ui_face12", 14, 2) == -1, "lookup answer: none while a stage runs");
  CHECK(mp_row(12, 3) == -1 && mp_row(12, 0) == 40, "menu_palette: nil withdraws (from an event)");
  ev_stage_end();
  CHECK(mp_answer("p_ch12", -1, 0) == 40, "lookup answer: back after the stage");
  two->mod.off.store(true);
  CHECK(mp_answer("p_ch14", -1, 2) == -1 && mp_answer("p_ch12", -1, 0) == 40 && !menu_palette_seat_set(14),
        "lookup answer: a mod that goes off: the game's rows (others keep theirs)");
  run("");
  CHECK(mp_row(12, 0) == -1 && mp_row(12, 1) == -1 && mp_row(14, 2) == -1, "menu_palette: rows go with the mod record");
  if (g_fail) printf("%s", g_log.c_str());
}

static void test_menupal_wasm() {
  std::string d = mod_dir("mpw"), w = read_bin("out\\menupal.wasm");
  CHECK(w.size() > 8, "menu_palette wasm: the module was built");
  write_text(d + "\\behaviour.txt", "api 1\nwasm main\ncharacter w 13 simon\n");
  write_text(d + "\\main.wasm", w);
  players_reset();
  CHECK(run("mpw") == 1, "menu_palette wasm: the mod loads");
  LoadedMod* m = find("mpw");
  if (!m || m->mod.off.load() || !m->nwasm) return (void)printf("%s", g_log.c_str());
  CHECK(has("menupal: 1 1 1") && mp_row(13, 0) == 33 && mp_row(13, 5) == 9 && mp_row(13, 6) == -1,
        "menu_palette wasm: set (the only character; named), withdrawn with -1");
  CHECK(wi(m, "set_row_255") == 1 && mp_row(13, 7) == 255, "menu_palette wasm: row 255");
  CHECK(wi(m, "bad_costume") == INT32_MIN && m->mod.off.load(), "menu_palette wasm: a costume of 8 traps");
  CHECK(mp_row(13, 0) == -1, "menu_palette wasm: a mod that went off: the game's rows");
  for (const char* fn : {"bad_row", "bad_name"}) {
    run("");
    players_reset();
    run("mpw");
    LoadedMod* n = find("mpw");
    CHECK(n && !n->mod.off.load() && wi(n, fn) == INT32_MIN && n->mod.off.load(), fn);
  }
  run("");
  if (g_fail) printf("%s", g_log.c_str());
}
