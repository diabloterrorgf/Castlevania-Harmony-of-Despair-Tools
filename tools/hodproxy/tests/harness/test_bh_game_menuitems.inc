// DSS gap 6 (bh_menuitems.h hod.item_text, hod.menu_footer): retained item rows of the menus. The game side
// (features.h behaviour_item_text / behaviour_footer_row) has its own golden test. Included by test_bh_game.cpp.
static const char kMenuItemsA[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "ok" or tostring(e) end
t1 = hod.item_text(0x7D0, 0x01020003)
t2 = hod.item_text(0x7D1, 0xFFFFFFFE)
f1 = hod.menu_footer(0x7D0, 3, 25)
f2 = hod.menu_footer(0x7D1, 2, nil)
f3 = hod.menu_footer(0x7D2, nil, nil)
e_item = err(function() hod.item_text(8331, 1) end)
e_id = err(function() hod.item_text(1, -1) end)
e_id2 = err(function() hod.item_text(1, 0xFFFFFFFF) end)
e_frac = err(function() hod.menu_footer(1, 1.5) end)
e_big = err(function() hod.menu_footer(1, 100000) end)
hod.on("stage_start", function() hod.item_text(0x7D1, nil) hod.menu_footer(0x7D1) end)
)";
static const char kMenuItemsB[] = "hod.item_text(0x7D0, 77)\n";

static void test_menuitems_lua() {
  players_reset();
  std::string a = mod_dir("gmia"), bdir = mod_dir("gmib");
  write_text(a + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(a + "\\main.lua", kMenuItemsA);
  write_text(bdir + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(bdir + "\\main.lua", kMenuItemsB);
  CHECK(run("gmia,gmib") == 2, "menu items: both load");
  LoadedMod *ma = find("gmia"), *mb = find("gmib");
  if (!ma || !mb || !ma->lua) return (void)printf("%s", g_log.c_str());
  lua_State* L = ma->lua->L;
  auto boolean = [&](const char* n) {
    lua_getglobal(L, n);
    int v = lua_type(L, -1) == LUA_TBOOLEAN ? lua_toboolean(L, -1) : -1;
    lua_pop(L, 1);
    return v;
  };
  CHECK(boolean("t1") == 1 && boolean("t2") == 1 && boolean("f1") == 1 && boolean("f2") == 1 && boolean("f3") == 1,
        "menu items: set at load");
  CHECK(gstr(ma, "e_item").find("item must be a whole number 0-8330") != std::string::npos &&
            gstr(ma, "e_id").find("text_id must be") != std::string::npos &&
            gstr(ma, "e_id2").find("text_id must be") != std::string::npos &&
            gstr(ma, "e_frac").find("lv and mp must be") != std::string::npos &&
            gstr(ma, "e_big").find("lv and mp must be") != std::string::npos,
        "menu items: bad item, id or numbers raise");
  int32_t x = 0, y = 0;
  CHECK(menu_item_get(MI_TEXT, 0x7D0, &x, &y) && x == 77, "item_text: the later mod in load order wins");
  mb->mod.off.store(true);
  CHECK(menu_item_get(MI_TEXT, 0x7D0, &x, &y) && x == 0x01020003, "item_text: a mod off: the next one's");
  mb->mod.off.store(false);
  CHECK(menu_item_get(MI_TEXT, 0x7D1, &x, &y) && (uint32_t)x == 0xFFFFFFFEu, "item_text: the largest id");
  CHECK(menu_item_get(MI_FOOTER, 0x7D0, &x, &y) && x == 3 && y == 25, "menu_footer: lv and mp");
  CHECK(menu_item_get(MI_FOOTER, 0x7D1, &x, &y) && x == 2 && y == -1, "menu_footer: mp hidden");
  CHECK(!menu_item_get(MI_FOOTER, 0x7D2, &x, &y) && !menu_item_get(MI_TEXT, 0x7D2, &x, &y) &&
            !menu_item_get(MI_TEXT, 9000, &x, &y),
        "menu items: both nil, unset items and items past 8330: none");
  ev_stage_enter(); ev_stage_start();   // (withdrawn: nil)
  CHECK(!menu_item_get(MI_TEXT, 0x7D1, &x, &y) && !menu_item_get(MI_FOOTER, 0x7D1, &x, &y), "menu items: nil withdraws");
  ev_stage_end();
  run("");
  CHECK(!menu_item_get(MI_TEXT, 0x7D0, &x, &y) && g_mitems_n.load() == 0, "menu items: rows go with the mod record");
  if (g_fail) printf("%s", g_log.c_str());
}

static void test_menuitems_wasm() {
  players_reset();
  g_p[0].local = 1, g_p[1].local = 0;
  std::string d = mod_dir("gmiw");
  write_text(d + "\\behaviour.txt", "api 1\nwasm main\n");
  std::string wasm = read_text("out/menuitems.wasm");
  CHECK(wasm.size() > 8, "menu items wasm: the module was built");
  write_text(d + "\\main.wasm", wasm);
  CHECK(run("gmiw") == 1, "menu items wasm: the mod loads");
  LoadedMod* m = find("gmiw");
  if (!m || m->mod.off.load() || !m->nwasm) return (void)printf("%s", g_log.c_str());
  int32_t x = 0, y = 0;
  CHECK(has("items: 1 1") && menu_item_get(MI_TEXT, 0x7D3, &x, &y) && x == 5 &&
            menu_item_get(MI_FOOTER, 0x7D3, &x, &y) && x == 1 && y == -1,
        "menu items wasm: item_text, menu_footer (mp hidden)");
  ev_stage_enter(); ev_stage_start();
  frame();
  CHECK(has("suppress: 1") && isup_take(g_p[0].guest) == 0x10, "input_suppress wasm: the mask");
  frame();
  CHECK(m->mod.off.load(), "menu items wasm: lv past 99999 traps");
  ev_stage_end();
}
