// v0.33 (bh_menuitems.h hod.item_name): retained item names, a game text id or a string of 1-63 characters
// 0x20-0x7E. The game side (features.h behaviour_item_name / behaviour_text_lookup) has its own golden test
// (test_bh_fields_golden.cpp item_name_rows). Included by test_bh_game.cpp after test_bh_game_menuitems.inc.
static const char kItemNameA[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "ok" or tostring(e) end
n1 = hod.item_name(0x7D0, "Leather Whip")
n2 = hod.item_name(0x7D1, 0x00010005)
n3 = hod.item_name(0x7D2, string.rep("a", 63))
n4 = hod.item_name(0x7D4, " ~")
e_long = err(function() hod.item_name(1, string.rep("a", 64)) end)
e_empty = err(function() hod.item_name(1, "") end)
e_ctl = err(function() hod.item_name(1, "a\nb") end)
e_utf8 = err(function() hod.item_name(1, "caf\195\169") end)
e_neg = err(function() hod.item_name(1, -1) end)
e_big = err(function() hod.item_name(1, 0xFFFFFFFF) end)
e_frac = err(function() hod.item_name(1, 1.5) end)
e_tbl = err(function() hod.item_name(1, {}) end)
e_item = err(function() hod.item_name(8331, "x") end)
hod.on("stage_start", function() hod.item_name(0x7D0, "Chain Whip") hod.item_name(0x7D2, nil) end)
)";
static const char kItemNameB[] = "hod.item_name(0x7D1, \"B wins\")\n";

static std::string item_name_shown(uint32_t item) {
  uint32_t id = 0;
  if (!menu_item_name(item, &id)) return "<none>";
  if ((id & 0xFFFF0000u) != kNameTextBase) return "id " + std::to_string(id);
  char t[kItemNameBytes + 1];
  menu_name_text(id & 0xFFFF, t, sizeof t);
  return t;
}

static void test_itemname_lua() {
  players_reset();
  std::string a = mod_dir("gina"), bdir = mod_dir("ginb");
  write_text(a + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(a + "\\main.lua", kItemNameA);
  write_text(bdir + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(bdir + "\\main.lua", kItemNameB);
  CHECK(run("gina,ginb") == 2, "item name: both load");
  LoadedMod *ma = find("gina"), *mb = find("ginb");
  if (!ma || !mb || !ma->lua) return (void)printf("%s", g_log.c_str());
  lua_State* L = ma->lua->L;
  auto boolean = [&](const char* n) {
    lua_getglobal(L, n);
    int v = lua_type(L, -1) == LUA_TBOOLEAN ? lua_toboolean(L, -1) : -1;
    lua_pop(L, 1);
    return v;
  };
  CHECK(boolean("n1") == 1 && boolean("n2") == 1 && boolean("n3") == 1 && boolean("n4") == 1, "item name: set at load");
  const char* bad[] = {"e_long", "e_empty", "e_ctl", "e_utf8"};
  bool all = true;
  for (const char* n : bad) all = all && gstr(ma, n).find("a name string must be 1-63 characters") != std::string::npos;
  CHECK(all, "item name: a string too long, empty, with a control or a byte past 0x7E raises");
  CHECK(gstr(ma, "e_neg").find("name must be a text id") != std::string::npos &&
            gstr(ma, "e_big").find("name must be a text id") != std::string::npos &&
            gstr(ma, "e_frac").find("name must be a text id") != std::string::npos &&
            gstr(ma, "e_tbl").find("name must be a text id") != std::string::npos &&
            gstr(ma, "e_item").find("item must be a whole number 0-8330") != std::string::npos,
        "item name: a bad id, a non-string non-number or a bad item raises");
  CHECK(item_name_shown(0x7D0) == "Leather Whip", "item name: a string row's text");
  CHECK(item_name_shown(0x7D2) == std::string(63, 'a') && item_name_shown(0x7D4) == " ~", "item name: 63 bytes; 0x20 and 0x7E");
  CHECK(item_name_shown(0x7D1) == "B wins", "item name: the later mod in load order wins");
  mb->mod.off.store(true);
  CHECK(item_name_shown(0x7D1) == "id 65541", "item name: a mod off: the next one's text id");
  mb->mod.off.store(false);
  int32_t x = 0, y = 0;
  CHECK(!menu_item_get(MI_TEXT, 0x7D0, &x, &y) && item_name_shown(0x7D3) == "<none>" &&
            item_name_shown(9000) == "<none>",
        "item name: not a description row; unset items and items past 8330: none");
  uint32_t id = 0, id2 = 0, gone = 0;
  menu_item_name(0x7D0, &id);
  menu_item_name(0x7D2, &gone);
  char t[8];
  CHECK(menu_name_text(id & 0xFFFF, t, sizeof t) == 0 && t[0] == 0, "item name: a buffer too small: empty");
  ev_stage_enter(); ev_stage_start();   // ("Chain Whip"; 0x7D2 withdrawn)
  menu_item_name(0x7D0, &id2);
  CHECK(item_name_shown(0x7D0) == "Chain Whip" && id2 == id, "item name: changed in place (the same row)");
  char g[kItemNameBytes + 1];
  CHECK(item_name_shown(0x7D2) == "<none>" && menu_name_text(gone & 0xFFFF, g, sizeof g) == 0 && g[0] == 0,
        "item name: nil withdraws; a kept id of the old row reads empty");
  ev_stage_end();
  run("");
  CHECK(item_name_shown(0x7D0) == "<none>" && g_mitems_n.load() == 0, "item name: rows go with the mod record");
  if (g_fail) printf("%s", g_log.c_str());
}

static void test_itemname_wasm() {
  players_reset();
  std::string d = mod_dir("ginw");
  write_text(d + "\\behaviour.txt", "api 1\nwasm main\n");
  std::string wasm = read_text("out/itemname.wasm");
  CHECK(wasm.size() > 8, "item name wasm: the module was built");
  write_text(d + "\\main.wasm", wasm);
  CHECK(run("ginw") == 1, "item name wasm: the mod loads");
  LoadedMod* m = find("ginw");
  if (!m || m->mod.off.load() || !m->nwasm) return (void)printf("%s", g_log.c_str());
  CHECK(has("names: 1 1 1") && item_name_shown(0x7D5) == "Vampire Killer" && item_name_shown(0x7D6) == "id 7" &&
            item_name_shown(0x7D7) == "<none>",
        "item name wasm: item_name_text, item_name, a withdrawn row");
  ev_stage_enter(); ev_stage_start();
  frame();
  CHECK(m->mod.off.load(), "item name wasm: a name with a byte past 0x7E traps");
  ev_stage_end();
  run("");
}
