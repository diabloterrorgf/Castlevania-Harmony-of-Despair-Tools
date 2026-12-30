// hod.menu_draw / hod.menu_draw_clear (bh_menudraw.h, spec v0.42 part 1 and part 2): the retained menu rows. The game side
// (features.h behaviour_menu_draw / behaviour_select_template) has its own golden test. Included by test_bh_game.cpp.
static const char kMenuDrawA[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "ok" or tostring(e) end
S = hod.sprite("data/opd/skill/mdx/p_mdx00.opd")
d1 = hod.menu_draw(S, 2, 100, 200, {screen = "select"})
d2 = hod.menu_draw(S, 3, 10.4, 20.6, {screen = hod.menu_screens.select, name = "badge", depth = -5, scale_x = 2,
                                      opacity = 0.5, flip = true, tint = 0x123456, blend = "add", palette = 3,
                                      pivot_x = -4, pivot_y = 7, angle = 0.25})
d3 = hod.menu_draw(S, 1, 0, 0, {screen = "select", name = "gone"})
w3 = hod.menu_draw(nil, {screen = "select", name = "gone"})
w4 = hod.menu_draw(nil, {screen = "select", name = "never"})
e_confirm = err(function() hod.menu_draw(S, 0, 0, 0, {screen = "select-confirm"}) end)
d_equip = hod.menu_draw(S, 0, 1, 2, {screen = "equip", name = "eq"})   -- (part 2: the lobby pages)
d_mart = hod.menu_draw(S, 0, 3, 4, {screen = hod.menu_screens.martial})
d_page = hod.menu_draw(S, 0, 5, 6, {screen = "menu-8243A600"})
e_noscreen = err(function() hod.menu_draw(S, 0, 0, 0, {}) end)
e_notable = err(function() hod.menu_draw(S, 0, 0, 0) end)
e_badscreen = err(function() hod.menu_draw(S, 0, 0, 0, {screen = "nope"}) end)
e_body = err(function() hod.menu_draw(1000, 0, 0, 0, {screen = "select"}) end)
e_sprite = err(function() hod.menu_draw(9, 0, 0, 0, {screen = "select"}) end)
e_list = err(function() hod.menu_draw(S, 0, 0, 0, {screen = "select", list = 2}) end)
e_rel = err(function() hod.menu_draw(S, 0, 0, 0, {screen = "select", relative = "world"}) end)
e_palof = err(function() hod.menu_draw(S, 0, 0, 0, {screen = "select", palette_of = "p_wpf0"}) end)
e_name = err(function() hod.menu_draw(S, 0, 0, 0, {screen = "select", name = "a b"}) end)
e_name2 = err(function() hod.menu_draw(S, 0, 0, 0, {screen = "select", name = string.rep("x", 32)}) end)
e_scale = err(function() hod.menu_draw(S, 0, 0, 0, {screen = "select", scale_x = 0}) end)
e_opt = err(function() hod.menu_draw(S, 0, 0, 0, {screen = "select", bogus = 1}) end)
e_clear = err(function() hod.menu_draw_clear("select-confirm") end)
hod.on("stage_start", function()
  e_frame = err(function() hod.menu_draw(S, 10, 0, 0, {screen = "select"}) end)
  d1b = hod.menu_draw(S, 4, 100, 200, {screen = "select"})   -- (the same key: replaced)
end)
hod.on("stage_end", function()
  n_full = 0
  for i = 1, 70 do if hod.menu_draw(S, 0, i, 0, {screen = "select", name = "f" .. i}) then n_full = n_full + 1 end end
  cleared = hod.menu_draw_clear("select")
  cleared2 = hod.menu_draw_clear()
end)
)";
static const char kMenuDrawB[] = "T = hod.sprite(\"data/opd/skill/mdx/p_mdx00.opd\")\n"
                                 "hod.menu_draw(T, 0, 5, 5, {screen = \"select\", name = \"b1\"})\n";

static void test_menudraw_lua() {
  players_reset();
  std::string a = mod_dir("gmda"), bdir = mod_dir("gmdb");
  write_text(a + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(a + "\\main.lua", kMenuDrawA);
  write_text(bdir + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(bdir + "\\main.lua", kMenuDrawB);
  CHECK(run("gmda,gmdb") == 2, "menu_draw: both load");
  LoadedMod *ma = find("gmda"), *mb = find("gmdb");
  if (!ma || !mb || !ma->lua) return (void)printf("%s", g_log.c_str());
  lua_State* L = ma->lua->L;
  auto boolean = [&](const char* n) {
    lua_getglobal(L, n);
    int v = lua_type(L, -1) == LUA_TBOOLEAN ? lua_toboolean(L, -1) : -1;
    lua_pop(L, 1);
    return v;
  };
  auto num = [&](const char* n) {
    lua_getglobal(L, n);
    lua_Integer v = lua_isinteger(L, -1) ? lua_tointeger(L, -1) : -999;
    lua_pop(L, 1);
    return v;
  };
  auto has_err = [&](const char* n, const char* text) { return gstr(ma, n).find(text) != std::string::npos; };
  CHECK(boolean("d1") == 1 && boolean("d2") == 1 && boolean("d3") == 1 && boolean("w3") == 1 && boolean("w4") == 1,
        "menu_draw: set and withdrawn at load");
  CHECK(has_err("e_confirm", "is an event, not a screen") &&
            has_err("e_noscreen", "screen is required") && has_err("e_notable", "table expected") &&
            has_err("e_badscreen", "hod.menu_screens name or code"),
        "menu_draw: screen required; select-confirm and unknown screens raise");
  {
    MenuDrawRow p[kMenuDrawMax];
    CHECK(boolean("d_equip") == 1 && boolean("d_mart") == 1 && boolean("d_page") == 1 &&
              menu_draw_snapshot(MS_EQUIP, p, kMenuDrawMax) == 1 && !strcmp(p[0].name, "eq") && p[0].x == 1 &&
              menu_draw_snapshot(MS_MARTIAL, p, kMenuDrawMax) == 1 && p[0].x == 3 &&
              menu_draw_snapshot(MS_8243A600, p, kMenuDrawMax) == 1 && p[0].x == 5 &&
              menu_draw_snapshot(MS_823E6340, p, kMenuDrawMax) == 0,
          "menu_draw: part 2: rows on the footer screens and the Martial Arts page, each on its own screen");
    CHECK(menu_draw_clear(&ma->mod, MS_EQUIP) == 1 && menu_draw_clear(&ma->mod, MS_MARTIAL) == 1 &&
              menu_draw_clear(&ma->mod, MS_8243A600) == 1,
          "menu_draw: part 2: those rows cleared per screen");
  }
  CHECK(has_err("e_body", "body sprite can't be drawn on a menu") && has_err("e_sprite", "not one of this mod's sprites"),
        "menu_draw: body sprites and other ids raise");
  CHECK(has_err("e_list", "'list' is not for menus") && has_err("e_rel", "'relative' is not for menus") &&
            has_err("e_palof", "'palette_of' is not for menus"),
        "menu_draw: list, relative, palette_of raise");
  CHECK(has_err("e_name", "name must be 1-31 bytes") && has_err("e_name2", "name must be 1-31 bytes") &&
            has_err("e_scale", "scale_x must be") && has_err("e_opt", "unknown option 'bogus'") &&
            has_err("e_clear", "screen must be a hod.menu_screens screen"),
        "menu_draw: bad names, ranges, options and the clear's screen raise");
  MenuDrawRow r[kMenuDrawMax];
  int n = menu_draw_snapshot(MS_SELECT, r, kMenuDrawMax);
  CHECK(n == 3 && g_mdraw_n.load() == 3, "menu_draw: three rows (two of a, one of b)");
  const MenuDrawRow* one = nullptr; const MenuDrawRow* badge = nullptr;
  for (int i = 0; i < n; i++) {
    if (r[i].mod == &ma->mod && !strcmp(r[i].name, "1")) one = &r[i];
    if (r[i].mod == &ma->mod && !strcmp(r[i].name, "badge")) badge = &r[i];
  }
  CHECK(n == 3 && r[2].mod == &mb->mod, "menu_draw: the snapshot in load order (the later mod last, drawn over)");
  CHECK(one && one->frame == 2 && one->x == 100 && one->y == 200 && one->scale_x == 1 && one->opacity == 1 &&
            one->depth == 0 && one->tint == 0xFFFFFF && one->palette == -1 && !one->blend && !one->flip &&
            one->sprite == ma->mod.sprites[0],
        "menu_draw: the default name \"1\" and the defaults");
  CHECK(badge && badge->frame == 3 && fabsf(badge->x - 10.4f) < 1e-5f && badge->depth == -5 && badge->scale_x == 2 &&
            badge->scale_y == 1 && badge->opacity == 0.5f && badge->flip == 1 && badge->blend == 1 &&
            badge->tint == 0x123456 && badge->palette == 3 && badge->pivot_x == -4 && badge->pivot_y == 7 &&
            fabsf(badge->angle - 0.25f) < 1e-6f,
        "menu_draw: the options");
  CHECK(menu_draw_snapshot(MS_EQUIP, r, kMenuDrawMax) == 0, "menu_draw: another screen has none");
  mb->mod.off.store(true);
  CHECK(menu_draw_snapshot(MS_SELECT, r, kMenuDrawMax) == 2, "menu_draw: an off mod's rows are skipped");
  mb->mod.off.store(false);
  sprite_set_state(ma->mod.sprites[0], true, 8);   // (the boot check: 8 frames)
  ev_stage_enter(); ev_stage_start();
  CHECK(has_err("e_frame", "frame must be one of the sprite's frames") && boolean("d1b") == 1,
        "menu_draw: the frame checked against the file's count");
  n = menu_draw_snapshot(MS_SELECT, r, kMenuDrawMax);
  one = nullptr;
  for (int i = 0; i < n; i++)
    if (r[i].mod == &ma->mod && !strcmp(r[i].name, "1")) one = &r[i];
  CHECK(n == 3 && one && one->frame == 4, "menu_draw: the same key replaces its row");
  ev_stage_end();
  // 64 rows: b's 1 + a's 2 + 61 of the 70 new ones; then the clears (a's: 63 on select, none left)
#ifdef HOD_FORK_HOST   // (any number of rows)
  const int first = 70;
#else
  const int first = 61;
#endif
  CHECK(num("n_full") == first, "menu_draw: false once the 64-row table is full (OpenHoD: never)");
  CHECK(num("cleared") == first + 2 && num("cleared2") == 0 && g_mdraw_n.load() == 1, "menu_draw_clear: this mod's rows only");
  mb->mod.off.store(true);
  MenuDrawRow x = {};
  x.mod = &ma->mod, x.screen = MS_SELECT, strcpy(x.name, "z");
  for (int i = 0; i < kMenuDrawMax - 1; i++) snprintf(x.name, sizeof x.name, "z%d", i), menu_draw_set(x, false);
  snprintf(x.name, sizeof x.name, "last");
#ifdef HOD_FORK_HOST
  CHECK(g_mdraw_n.load() == kMenuDrawMax && menu_draw_set(x, false) && g_mdraw_n.load() == kMenuDrawMax + 1,
        "menu_draw: a 65th row, and the off mod keeps its own");
#else
  CHECK(g_mdraw_n.load() == kMenuDrawMax && menu_draw_set(x, false) && g_mdraw_n.load() == kMenuDrawMax,
        "menu_draw: a full table reuses an off mod's row");
#endif
  mb->mod.off.store(false);
  run("");
  CHECK(g_mdraw_n.load() == 0 && menu_draw_snapshot(MS_SELECT, r, kMenuDrawMax) == 0,
        "menu_draw: rows go with the mod record");
  if (g_fail) printf("%s", g_log.c_str());
}

static void test_menudraw_wasm() {
  players_reset();
  g_p[0].local = 1, g_p[1].local = 0;
  std::string d = mod_dir("gmdw");
  write_text(d + "\\behaviour.txt", "api 1\nwasm main\n");
  std::string wasm = read_text("out/menudraw.wasm");
  CHECK(wasm.size() > 8, "menu_draw wasm: the module was built");
  write_text(d + "\\main.wasm", wasm);
  CHECK(run("gmdw") == 1, "menu_draw wasm: the mod loads");
  LoadedMod* m = find("gmdw");
  if (!m || m->mod.off.load() || !m->nwasm) return (void)printf("%s", g_log.c_str());
  MenuDrawRow r[kMenuDrawMax];
  int n = menu_draw_snapshot(MS_SELECT, r, kMenuDrawMax);
  CHECK(has("mdraw: 1 1 1 1 2 1") && n == 2, "menu_draw wasm: set, named, withdrawn; clear counts");
  CHECK(menu_draw_snapshot(MS_EQUIP, r, kMenuDrawMax) == 1 && !strcmp(r[0].name, "e") && r[0].x == 7,
        "menu_draw wasm: part 2: a row on the equipment screen");
  n = menu_draw_snapshot(MS_SELECT, r, kMenuDrawMax);
  const MenuDrawRow* one = nullptr; const MenuDrawRow* gem = nullptr;
  for (int i = 0; i < n; i++) {
    if (!strcmp(r[i].name, "1")) one = &r[i];
    if (!strcmp(r[i].name, "gem")) gem = &r[i];
  }
  CHECK(one && one->frame == 1 && one->x == 30 && one->y == 40 && !one->blend && !one->flip && one->palette == -1,
        "menu_draw wasm: the default name, defaults");
  CHECK(gem && gem->frame == 2 && gem->blend == 1 && gem->flip == 1 && gem->tint == 0x00FF00 && gem->scale_x == 2 &&
            gem->opacity == 0.5f && gem->palette == 2 && gem->depth == 3,
        "menu_draw wasm: flags, tint, scale, opacity, palette, depth");
  ev_stage_enter(); ev_stage_start();
  frame();
  CHECK(m->mod.off.load(), "menu_draw wasm: select-confirm traps");
  ev_stage_end();
  run("");
}
