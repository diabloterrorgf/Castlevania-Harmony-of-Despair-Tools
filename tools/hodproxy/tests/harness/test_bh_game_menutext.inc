// DSS G7 (bh_menutext.h hod.menu_text, the "martial" menu screen): the retained Martial Arts rows, in Lua and
// WebAssembly. The game side (features.h behaviour_martial_rows) has its own golden test. Included by test_bh_game.cpp.
static const char kMenuTextA[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "ok" or tostring(e) end
a11 = hod.menu_text("martial.11", "345{attack}")
a12 = hod.menu_text("martial.12", "0123456789abcdef")
a0 = hod.menu_text("martial.0", "{attack}{attack}")
a63 = hod.menu_text("martial.63", "")
e_64 = err(function() hod.menu_text("martial.64", "x") end)
e_lead = err(function() hod.menu_text("martial.01", "x") end)
e_long_slot = err(function() hod.menu_text("martial.011", "x") end)
e_slot = err(function() hod.menu_text("footer", "x") end)
e_long = err(function() hod.menu_text("martial.1", "0123456789abcdefg") end)
e_brace = err(function() hod.menu_text("martial.1", "{atk}") end)
e_ctl = err(function() hod.menu_text("martial.1", "a\n") end)
e_num = err(function() hod.menu_text("martial.1", 5) end)
e_none = err(function() hod.menu_text("martial.1") end)
martial_code = hod.menu_screens.martial
menus = 0
hod.on("menu", function(screen) menus = menus + 1 hod.menu_text("martial.20", "menu") end,
       {filter = {screen = "martial"}})
)";
static const char kMenuTextB[] = R"(
b11 = hod.menu_text("martial.11", "B")
hod.on("stage_start", function() b11_off = hod.menu_text("martial.11", nil) end)
)";

static long long mt_int(LoadedMod* m, const char* n) {
  lua_getglobal(m->lua->L, n);
  long long v = lua_isinteger(m->lua->L, -1) ? (long long)lua_tointeger(m->lua->L, -1) : -12345;
  lua_pop(m->lua->L, 1);
  return v;
}
static std::string martial_text(int art, uint8_t glyph = 0x41) {
  char t[kMenuTextBytes + 1];
  return menu_martial_text(art, glyph, t) ? std::string(t) : std::string("<none>");
}

static void test_menutext_lua() {
  players_reset();
  std::string a = mod_dir("gmenua"), bdir = mod_dir("gmenub");
  write_text(a + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(a + "\\main.lua", kMenuTextA);
  write_text(bdir + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(bdir + "\\main.lua", kMenuTextB);
  CHECK(run("gmenua,gmenub") == 2, "menu_text: both mods load");
  LoadedMod *ma = find("gmenua"), *mb = find("gmenub");
  if (!ma || !mb || !ma->lua || !mb->lua) return (void)printf("%s", g_log.c_str());
  lua_State* L = ma->lua->L;
  auto boolean = [&](lua_State* S, const char* n) {
    lua_getglobal(S, n);
    int v = lua_type(S, -1) == LUA_TBOOLEAN ? lua_toboolean(S, -1) : -1;
    lua_pop(S, 1);
    return v;
  };
  CHECK(boolean(L, "a11") == 1 && boolean(L, "a12") == 1 && boolean(L, "a0") == 1 && boolean(L, "a63") == 1 &&
            boolean(mb->lua->L, "b11") == 1,
        "menu_text: set at load (retained)");
  CHECK(gstr(ma, "e_64").find("unknown slot 'martial.64'") != std::string::npos &&
            gstr(ma, "e_lead").find("unknown slot") != std::string::npos &&
            gstr(ma, "e_long_slot").find("unknown slot") != std::string::npos &&
            gstr(ma, "e_slot").find("unknown slot 'footer'") != std::string::npos,
        "menu_text: slots martial.0-63 only, no leading zeros");
  CHECK(gstr(ma, "e_long").find("at most 16 bytes") != std::string::npos &&
            gstr(ma, "e_brace").find("at most 16 bytes") != std::string::npos &&
            gstr(ma, "e_ctl").find("at most 16 bytes") != std::string::npos,
        "menu_text: 16 bytes 0x20-0x7E, '{' only as {attack}");
  CHECK(gstr(ma, "e_num").find("string or nil") != std::string::npos &&
            gstr(ma, "e_none") == "ok",
        "menu_text: a number raises; a missing text withdraws");
  CHECK(mt_int(ma, "martial_code") == MS_MARTIAL, "menu_text: hod.menu_screens.martial");
  // the lookup: the latest mod in load order wins; "{attack}" is the glyph; a mod off stops showing its text
  CHECK(martial_text(11) == "B", "menu_text: the later mod in load order wins");
  CHECK(martial_text(12, 0x5F) == "0123456789abcdef" && martial_text(0, 0x5F) == "\x5F\x5F" &&
            martial_text(63) == "" && martial_text(1) == "<none>" && martial_text(64) == "<none>" &&
            martial_text(-1) == "<none>",
        "menu_text: the stored rows, {attack} as the glyph, an empty row, unset arts");
  mb->mod.off.store(true);
  CHECK(martial_text(11, 0x42) == "345B", "menu_text: a mod off: the next mod's row");
  mb->mod.off.store(false);
  ev_stage_enter(); ev_stage_start();   // (b withdraws its row)
  CHECK(boolean(mb->lua->L, "b11_off") == 1 && martial_text(11, 0x42) == "345B", "menu_text: nil withdraws");
  // the "martial" screen: the menu event with its filter; a row set in it is shown by the same hook call
  ev_menu(MS_EQUIP, -1);
  CHECK(mt_int(ma, "menus") == 0 && martial_text(20) == "<none>", "menu_text: other screens don't match the filter");
  ev_menu(MS_MARTIAL, -1);
  CHECK(mt_int(ma, "menus") == 1 && martial_text(20) == "menu", "menu_text: the martial screen, a row set in it");
  ev_stage_end();
  // a reset frees the records: their rows go
  run("");
  CHECK(martial_text(12) == "<none>" && martial_text(20) == "<none>", "menu_text: the rows go with the mod record");
  if (g_fail) printf("%s", g_log.c_str());
}

// a full table (256 rows): false; a row of a mod that is off is taken
static void test_menutext_full() {
  players_reset();
  const char* ids[5] = {"gmf0", "gmf1", "gmf2", "gmf3", "gmf4"};
  for (int i = 0; i < 5; i++) {
    std::string d = mod_dir(ids[i]);
    write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
    write_text(d + "\\main.lua", i < 4 ? "n = 0 for a = 0, 63 do if hod.menu_text('martial.' .. a, 'r') then n = n + 1 end end\n"
                                          : "function try() return hod.menu_text('martial.5', 'late') end\n");
  }
  CHECK(run("gmf0,gmf1,gmf2,gmf3,gmf4") == 5, "menu_text full: the mods load");
  LoadedMod *m0 = find("gmf0"), *m3 = find("gmf3"), *m4 = find("gmf4");
  if (!m0 || !m3 || !m4 || !m4->lua) return;
  auto try_set = [&]() {
    lua_State* L = m4->lua->L;
    lua_getglobal(L, "try");
    int ok = lua_pcall(L, 0, 1, 0) == LUA_OK && lua_toboolean(L, -1);
    lua_pop(L, 1);
    return ok;
  };
#ifdef HOD_FORK_HOST
  CHECK(mt_int(m0, "n") == 64 && mt_int(m3, "n") == 64 && try_set() && g_mtext.n == 257, "menu_text: a 257th row (OpenHoD)");
#else
  CHECK(mt_int(m0, "n") == 64 && mt_int(m3, "n") == 64 && !try_set(), "menu_text full: 256 rows, then false");
#endif
  m0->mod.off.store(true);
  CHECK(try_set() && martial_text(5) == "late", "menu_text full: a mod off gives its rows up");
  run("");
}

static void test_menutext_wasm() {
  players_reset();
  std::string d = mod_dir("gmenuw");
  write_text(d + "\\behaviour.txt", "api 1\nwasm main\n");
  std::string wasm = read_text("out/menutext.wasm");
  CHECK(wasm.size() > 8, "menu_text wasm: the module was built");
  write_text(d + "\\main.wasm", wasm);
  CHECK(run("gmenuw") == 1, "menu_text wasm: the mod loads");
  LoadedMod* m = find("gmenuw");
  if (!m || m->mod.off.load() || !m->nwasm) return (void)printf("%s", g_log.c_str());
  CHECK(has("menu_text: 1 1 1"), "menu_text wasm: set, set, withdraw");
  CHECK(martial_text(13, 0x3C) == "W\x3C" && martial_text(14) == "<none>", "menu_text wasm: the rows");
  ev_menu(MS_MARTIAL, -1);
  CHECK(m->mod.off.load(), "menu_text wasm: a bad slot traps");
  CHECK(martial_text(13) == "<none>", "menu_text wasm: the mod off: its row not shown");
}
