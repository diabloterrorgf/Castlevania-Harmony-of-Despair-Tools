// The behaviour mods' own enemies (docs/research/behaviour_api/COTM_ENEMIES_BEHAVIOUR_PLAN.md part A), included by
// test_bh_game.cpp: behaviour.txt enemy lines, hod.on("think") and its filter, ev_enemy_think, the enemy fields,
// hod.enemy_move and hod.enemy_kill against a mock stand-in table.

struct FakeE {
  uint32_t guest;
  int decl;   // the bridge's answer (-1: not a declared enemy)
  double f[EF_COUNT];
  double mvx, mvy;
  int moves, kills;
};
static FakeE g_e[3];
static FakeE* fake_e(uint32_t g) {
  for (auto& e : g_e)
    if (e.guest == g) return &e;
  return nullptr;
}
static int mock_enemy_decl(uint8_t* base, uint32_t s) {
  FakeE* e = base == g_fake_base ? fake_e(s) : nullptr;
  return e ? e->decl : -1;
}
static bool mock_enemy_field(uint8_t* base, uint32_t s, int field, double* out) {
  FakeE* e = base == g_fake_base ? fake_e(s) : nullptr;
  if (!e || field < 0 || field >= EF_COUNT) return false;
  *out = e->f[field];
  return true;
}
static bool mock_enemy_op(uint8_t* base, uint32_t s, int op, double a, double b) {
  FakeE* e = base == g_fake_base ? fake_e(s) : nullptr;
  if (!e || e->decl < 0) return false;
  if (op == EO_MOVE) e->mvx = a, e->mvy = b, e->moves++;
  else if (op == EO_KILL) e->kills++;
  else return false;
  return true;
}

static const char kEnemyLua[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "" or tostring(e) end
pw_n, all_n, sb_n = 0, 0, 0
hod.on("think", function(e, dt)
  pw_n = pw_n + 1
  pw_e, pw_dt = e, dt
  pw_x, pw_y, pw_vx, pw_hp, pw_max = e.x, e.y, hod.get(e, "vx"), e.hp, hod.get(e, "hp_max")
  pw_alive, pw_face, pw_tx, pw_ty = e.alive, e.facing, e.target_x, hod.get(e, "target_y")
  pw_nofield = e.mp
  e_badfield = err(function() hod.get(e, "mp") end)
  moved = hod.enemy_move(e, 30, -5)
  e_speed = err(function() hod.enemy_move(e, 0 / 0, 1) end)
  if pw_n == 2 then killed = hod.enemy_kill(e) end
end, {filter = {enemy = "pworm"}})
hod.on("think", function(e, dt) all_n = all_n + 1 end)
hod.on("think", function(e, dt) sb_n = sb_n + 1; sb_moved = hod.enemy_move(e, 1, 2) end, {filter = {enemy = "sbomb"}, order = 5})
e_undecl = err(function() hod.on("think", function() end, {filter = {enemy = "nope"}}) end)
e_badkey = err(function() hod.on("think", function() end, {filter = {player = true}}) end)
e_wasm = ""
)";
static const char kEnemyNoneLua[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "" or tostring(e) end
e_none = err(function() hod.on("think", function() end) end)
)";

static void test_enemies() {
  g_game.enemy_decl = &mock_enemy_decl;
  g_game.enemy_field = &mock_enemy_field;
  g_game.enemy_op = &mock_enemy_op;
  // the manifest: bad lines refuse the mod
  struct {
    const char* id;
    const char* line;
    const char* why;
  } bad[] = {{"enbad1", "enemy pworm 87650000 beside", "clone slot"},
             {"enbad2", "enemy pworm 87600000 sideways", "clone slot"},
             {"enbad3", "enemy pworm 85000000 beside", "clone slot"},
             {"enbad4", "enemy Pworm 87600000 beside", "clone slot"},
             {"enbad5", "enemy pworm 87600000 beside extra", "clone slot"},
             {"enbad6", "enemy a 87600000 beside\nenemy a 87700000 beside", "listed twice"},
             {"enbad7", "enemy a 87600000 beside\nenemy b 87600000 instead", "listed twice"}};
  for (auto& t : bad) {
    std::string d = mod_dir(t.id);
    write_text(d + "\\behaviour.txt", std::string("api 1\nlua main\n") + t.line + "\n");
    write_text(d + "\\main.lua", "x = 1\n");
    g_log.clear();
    CHECK(run(t.id) == 0 && has(t.why), t.id);
    CHECK(g_nenemy_decls == 0, "enemies: a refused manifest declares nothing");
  }
  // two mods: en1 declares two enemies; en2 the same slot (refused); en3 none
  std::string d1 = mod_dir("en1"), d2 = mod_dir("en2"), d3 = mod_dir("en3");
  write_text(d1 + "\\behaviour.txt", "api 1\nlua main\nenemy pworm 87600000 instead\nenemy sbomb 87D00000 beside\n");
  write_text(d1 + "\\main.lua", kEnemyLua);
  write_text(d2 + "\\behaviour.txt", "api 1\nlua main\nenemy worm2 87600000 beside\n");
  write_text(d2 + "\\main.lua", "x = 1\n");
  write_text(d3 + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d3 + "\\main.lua", kEnemyNoneLua);
  g_log.clear();
  CHECK(run("en1,en2,en3") == 2, "enemies: en1 and en3 load, en2 is refused");
  CHECK(has("also another mod's enemy"), "enemies: a slot declared twice refuses the second mod");
  CHECK(g_nenemy_decls == 2 && g_enemy_decls[0].instead && !g_enemy_decls[1].instead &&
            g_enemy_decls[0].slot == 0x87600000u && !strcmp(g_enemy_decls[1].id, "sbomb"),
        "enemies: the declarations");
  CHECK(enemy_decl_of_addr(0x87600000u) == 0 && enemy_decl_of_addr(0x876FFFFCu) == 0 &&
            enemy_decl_of_addr(0x87700000u) == -1 && enemy_decl_of_addr(0x87D12548u) == 1,
        "enemies: a slot holds its 1 MB");
  LoadedMod* m = find("en1");
  LoadedMod* m3 = find("en3");
  if (!m || !m->lua || !m3 || !m3->lua) return;
  CHECK(gstr(m, "e_undecl").find("one of this mod's enemy lines") != std::string::npos, "think: an undeclared id raises");
  CHECK(gstr(m, "e_badkey").find("not one this event reads") != std::string::npos, "think: only the enemy filter key");
  CHECK(gstr(m3, "e_none").find("declares no enemies") != std::string::npos, "think: a mod without enemies can't register");
  // the stand-ins: a worm (decl 0), a bomber (decl 1), an enemy no mod declared
  g_e[0] = {0x40001000, 0, {}, 0, 0, 0, 0};
  g_e[1] = {0x40002000, 1, {}, 0, 0, 0, 0};
  g_e[2] = {0x40003000, -1, {}, 0, 0, 0, 0};
  double f0[EF_COUNT] = {100.5, 200, -12, 3, -1, 40, 60, 1, 90, 210};
  for (auto& e : g_e) memcpy(e.f, f0, sizeof f0);
  lua_State* L = m->lua->L;
  {
    GameScope scope(&g_ctx_tag, g_fake_base);
    ev_stage_enter(); ev_stage_start();
    CHECK(ev_enemy_think(g_e[0].guest, 0, 1.0 / 60), "think: the worm's handlers ran");
    CHECK(ev_enemy_think(g_e[0].guest, 0, 0.02), "think: again");
    CHECK(ev_enemy_think(g_e[1].guest, 1, 0.5), "think: the bomber's");
    CHECK(!ev_enemy_think(g_e[0].guest, -1, 0.1) && !ev_enemy_think(g_e[0].guest, 7, 0.1), "think: no declaration, no run");
  }
  auto num = [&](const char* n) {
    lua_getglobal(L, n);
    double v = lua_isnumber(L, -1) ? lua_tonumber(L, -1) : -9999;
    lua_pop(L, 1);
    return v;
  };
  auto boolean = [&](const char* n) {
    lua_getglobal(L, n);
    int v = lua_type(L, -1) == LUA_TBOOLEAN ? lua_toboolean(L, -1) : -1;
    lua_pop(L, 1);
    return v;
  };
  auto isnil = [&](const char* n) {
    lua_getglobal(L, n);
    bool v = lua_isnil(L, -1);
    lua_pop(L, 1);
    return v;
  };
  CHECK(num("pw_n") == 2 && num("all_n") == 3 && num("sb_n") == 1, "think: the filters pick each enemy's handlers");
  CHECK(num("pw_dt") == 0.02, "think: dt");
  CHECK(num("pw_x") == 100.5 && num("pw_y") == 200 && num("pw_vx") == -12 && num("pw_hp") == 40 && num("pw_max") == 60,
        "enemy fields: position, velocity, HP");
  CHECK(boolean("pw_alive") == 1 && num("pw_face") == -1 && num("pw_tx") == 90 && num("pw_ty") == 210,
        "enemy fields: alive, facing, target");
  CHECK(isnil("pw_nofield") && gstr(m, "e_badfield").find("unknown enemy field") != std::string::npos,
        "enemy fields: unknown names (nil as e.<name>, an error in hod.get)");
  CHECK(boolean("moved") == 1 && g_e[0].mvx == 30 && g_e[0].mvy == -5 && g_e[0].moves == 2, "enemy_move: the velocity");
  CHECK(gstr(m, "e_speed").find("from -100000 to 100000") != std::string::npos, "enemy_move: a NaN speed raises");
  CHECK(boolean("killed") == 1 && g_e[0].kills == 1, "enemy_kill: the worm");
  CHECK(boolean("sb_moved") == 1 && g_e[1].mvx == 1, "enemy_move: the bomber");
  // a dead enemy, and an enemy that isn't the mod's: no writes
  g_e[0].f[EF_ALIVE] = 0;
  g_e[1].decl = -1;
  {
    GameScope scope(&g_ctx_tag, g_fake_base);
    ev_enemy_think(g_e[0].guest, 0, 0.02);
    ev_enemy_think(g_e[1].guest, 1, 0.02);
  }
  CHECK(boolean("moved") == 0 && g_e[0].moves == 2 && g_e[0].kills == 1, "enemy_move: refused for a dead enemy");
  CHECK(boolean("sb_moved") == 0 && g_e[1].moves == 1, "enemy_move: refused for another mod's (or no mod's) enemy");
  // an off mod's enemies think no more
  m->mod.off.store(true);
  {
    GameScope scope(&g_ctx_tag, g_fake_base);
    CHECK(!ev_enemy_think(g_e[0].guest, 0, 0.02), "think: an off mod's handlers don't run");
  }
  g_game.enemy_decl = nullptr;
  g_game.enemy_field = nullptr;
  g_game.enemy_op = nullptr;
  // T-recomp-fork-nolimit-script-tables (c): no count of declarations (48 in all, 16 a mod before): all 64 clone slots
  // declared across four mods, one with 20 lines; the slots are the bound, so a 65th line (a slot listed twice) refuses
  std::string all;
  int slot = 0;
  for (int k = 0; k < 4; k++) {
    char id[16];
    snprintf(id, sizeof id, "enall%d", k);
    std::string d = mod_dir(id), lines = "api 1\nlua main\n";
    if (k == 0)   // (and a behaviour.txt past the old 4,096 bytes)
      for (int c = 0; c < 80; c++) lines += "# a comment line of the first mod, to make its behaviour.txt long\n";
    for (int j = 0; j < (k == 0 ? 20 : k == 3 ? 4 : 20); j++, slot++) {
      char ln[80];
      uint32_t a = slot < 32 ? 0x86000000u + 0x100000u * (uint32_t)slot : 0x89F00000u + 0x100000u * (uint32_t)(slot - 32);
      snprintf(ln, sizeof ln, "%s e%d %08X beside\n", j % 5 == 4 ? "shot" : "enemy", slot, (unsigned)a);
      lines += ln;
    }
    write_text(d + "\\behaviour.txt", lines);
    write_text(d + "\\main.lua", "x = 1\n");
    all += (all.empty() ? "" : ",") + std::string(id);
  }
  g_log.clear();
  CHECK(slot == 64 && run(all.c_str()) == 4 && g_nenemy_decls == 64,
        "enemies: all 64 clone slots declared, one mod with 20 (its behaviour.txt over 4 KB)");
  bool each = true;
  for (int s = 0; s < 64; s++) {
    uint32_t a = s < 32 ? 0x86000000u + 0x100000u * (uint32_t)s : 0x89F00000u + 0x100000u * (uint32_t)(s - 32);
    int d = enemy_decl_of_addr(a + 0x1234);
    char want[16];
    snprintf(want, sizeof want, "e%d", s);
    each = each && d == s && !strcmp(g_enemy_decls[d].id, want) && g_enemy_decls[d].shot == (s % 20 % 5 == 4);
  }
  CHECK(each, "enemies: each slot finds its own declaration");
  {
    std::string d = mod_dir("enall4");
    write_text(d + "\\behaviour.txt", "api 1\nlua main\nenemy again 87600000 beside\n");
    write_text(d + "\\main.lua", "x = 1\n");
  }
  g_log.clear();
  CHECK(run((all + ",enall4").c_str()) == 4 && has("also another mod's enemy") && g_nenemy_decls == 64,
        "enemies: a 65th line can only name a slot already taken: refused");
  // T-recomp-fork-enemy-slots step 6: lines that name the module's file
  struct {
    const char* id;
    const char* line;
    const char* why;
  } mbad[] = {{"embad1", "enemy a module dll/shot/dll_exbat.dll beside", "enemy <id> module dll/enemy/"},
              {"embad2", "shot a module dll/enemy/dll_exbat.dll beside", "shot <id> module dll/shot/"},
              {"embad3", "enemy a module dll/enemy/DLL_ExBat.dll beside", "lower-case"},
              {"embad4", "enemy a module dll/enemy/../dll_exbat.dll beside", "lower-case"},
              {"embad5", "enemy a module dll/enemy/.dll beside", "lower-case"},
              {"embad6", "enemy a module dll/enemy/dll_exbat.dll sideways", "lower-case"},
              {"embad7", "enemy a module dll/enemy/dll_exbat.dll beside 1", "lower-case"},
              {"embad8", "enemy a module dll/enemy/dll_exbat.dll beside\nenemy b module dll/enemy/dll_exbat.dll beside", "module listed twice"},
              {"embad9", "enemy a module dll/enemy/dll_exbat.dll beside\nshot a 87600000 beside", "listed twice"},
              {"embad10", "enemy a module beside", "enemy"}};
#ifdef HOD_FORK_HOST
  std::string longest = "dll/enemy/" + std::string(81, 'a') + ".dll", over = "dll/enemy/" + std::string(82, 'a') + ".dll";
  for (auto& t : mbad) {
    std::string d = mod_dir(t.id);
    write_text(d + "\\behaviour.txt", std::string("api 1\nlua main\n") + t.line + "\n");
    write_text(d + "\\main.lua", "x = 1\n");
    g_log.clear();
    CHECK(run(t.id) == 0 && has(t.why) && g_nenemy_decls == 0, t.id);
  }
  auto mod = [](const char* id, const std::string& lines) {
    std::string d = mod_dir(id);
    write_text(d + "\\behaviour.txt", "api 1\nlua main\n" + lines);
    write_text(d + "\\main.lua", "x = 1\n");
  };
  mod("emover", "enemy a module " + over + " beside\n");
  g_log.clear();
  CHECK(run("emover") == 0 && has("lower-case"), "enemies: a path longer than its room is refused, never cut");
  mod("em1", "enemy a module " + longest + " instead\nenemy b 87600000 beside\nshot c module dll/shot/dllshot_x-1.dll beside\n");
  mod("em2", "enemy a module dll/enemy/dll_exbat.dll beside\n");
  mod("em3", "shot z module dll/shot/dllshot_x-1.dll beside\n");
  g_log.clear();
  CHECK(run("em1,em2,em3") == 2 && has("dll/shot/dllshot_x-1.dll is also another mod's enemy or shot") && g_nenemy_decls == 4,
        "enemies: module lines of two mods; a module another mod declared refuses the third");
  CHECK(g_enemy_decls[0].instead && !g_enemy_decls[0].slot && longest == g_enemy_decls[0].module && g_enemy_decls[2].shot &&
            !g_enemy_decls[1].module[0] && g_enemy_decls[3].mod != g_enemy_decls[0].mod,
        "enemies: what the module lines declare");
  CHECK(enemy_decl_of_addr(0) == -1 && enemy_decl_of_addr(0x1234) == -1 && enemy_decl_of_addr(0x87601234u) == 1 &&
            enemy_decl_of_path("dll/enemy/dll_exbat.dll") == 3 && enemy_decl_of_path("") == -1,
        "enemies: a module line has no slot, a slot line no path");
  LoadedModule at = {"", 0x87600000u, 0x40000, false};
  CHECK(enemy_decl_of_module(at) == -1 && (at.fixed = true, enemy_decl_of_module(at) == 1) &&
            (strcpy(at.path, "dll/enemy/dll_exbat.dll"), enemy_decl_of_module(at) == 3),
        "enemies: a slot line takes only its fixed module; a path wins over a slot");
  std::string many;   // (more than the 64 slots)
  for (int i = 0; i < 300; i++) many += "enemy m" + std::to_string(i) + " module dll/enemy/dll_m" + std::to_string(i) + ".dll beside\n";
  mod("emany", many);
  CHECK(run("emany") == 1 && g_nenemy_decls == 300 && enemy_decl_of_path("dll/enemy/dll_m299.dll") == 299,
        "enemies: one mod with 300 module lines");
  // step 6.3: preload lines that name one of the mod's shot lines, and any number of them
  struct {
    const char* id;
    const char* lines;
    const char* why;
  } pbad[] = {{"epbad1", "enemy a 87600000 beside\npreload a shot nope", "enemy a: preload shot nope: the mod has no shot line of that id"},
              {"epbad2", "enemy a 87600000 beside\nenemy b 87700000 beside\npreload a shot b", "has no shot line of that id"},
              {"epbad3", "enemy a 87600000 beside\npreload a shot s\npreload a shot s\nshot s 87700000 beside", "listed twice"},
              {"epbad4", "shot s 87700000 beside\npreload s shot s", "is a shot line"},
              {"epbad5", "enemy a 87600000 beside\nshot s 87700000 beside\npreload a shot", "preload <enemy id> shot <"},
              {"epbad6", "enemy a 87600000 beside\nshot s 87700000 beside\npreload a shot s 1", "preload <enemy id> shot <"},
              {"epbad7", "enemy a 87600000 beside\nshot s 87700000 beside\npreload a shots s", "category 0-11"},
              {"epbad8", "shot s 87700000 beside\npreload a shot s\nenemy a 87600000 beside", "no enemy line above names it"},
              {"epbad9", "enemy a 87600000 beside\npreload a shot sssssssssssssssssssssssssssssssssssssssssssss", "one of the mod's shot lines"}};
  for (auto& t : pbad) {
    mod(t.id, std::string(t.lines) + "\n");
    g_log.clear();
    CHECK(run(t.id) == 0 && has(t.why) && g_nenemy_decls == 0 && g_nenemy_preloads == 0, t.id);
  }
  // (two mods that use the same names; the lines of two enemies mixed; the shot below its preload line)
  std::string lines1 = "enemy a module dll/enemy/dll_aa.dll beside\nenemy b module dll/enemy/dll_bb.dll beside\npreload a shot ball\n"
                       "preload b 11 5\npreload a 11 6\npreload b shot ball\npreload a shot spark\n";
  for (int i = 0; i < 40; i++) lines1 += "preload " + std::string(i % 2 ? "a" : "b") + " 8 " + std::to_string(100 + i) + "\n";
  const std::string lines2 = "shot ball module dll/shot/dllshotball1.dll beside\nshot spark module dll/shot/dllshotspark.dll instead\n";
  mod("ep1", lines1 + lines2);
  mod("ep2", "shot ball module dll/shot/dllshotball2.dll beside\nenemy a module dll/enemy/dll_cc.dll beside\npreload a shot ball\n");
  CHECK(run("ep1,ep2") == 2 && g_nenemy_decls == 6 && g_nenemy_preloads == 46, "preload: two mods with shots by name, 46 lines");
  const EnemyDecl &pa = g_enemy_decls[0], &pb = g_enemy_decls[1], &pc = g_enemy_decls[5];
  auto is = [](const ShotPreload& p, uint32_t category, uint32_t id, int shot) { return p.category == category && p.id == id && p.shot == shot; };
  CHECK(pa.npreload == 23 && is(enemy_preload(pa, 0), 0, 0, 2) && is(enemy_preload(pa, 1), 11, 6, -1) && is(enemy_preload(pa, 2), 0, 0, 3) &&
            is(enemy_preload(pa, 3), 8, 101, -1) && is(enemy_preload(pa, 22), 8, 139, -1),
        "preload: an enemy's lines in their order, its shots' declarations");
  CHECK(pb.npreload == 22 && is(enemy_preload(pb, 0), 11, 5, -1) && is(enemy_preload(pb, 1), 0, 0, 2) && is(enemy_preload(pb, 21), 8, 138, -1),
        "preload: the other enemy's");
  CHECK(pc.npreload == 1 && is(enemy_preload(pc, 0), 0, 0, 4), "preload: the same name in another mod is that mod's shot");
  // what a reload compares
  auto change = [&](const std::string& x, const std::string& y) {
    const std::string a = "api 1\nlua main\n" + x, b = "api 1\nlua main\n" + y;
    return std::string(manifest_change(a.c_str(), a.size(), b.c_str(), b.size(), 1));
  };
  CHECK(change(lines1 + lines2, "# a comment\n" + lines1 + lines2) == "behaviour.txt (comments or spacing)", "reload: the same lines are the same");
  CHECK(change(lines1 + lines2, lines1 + "preload a 8 999\n" + lines2) == "its enemies and shots" &&
            change("enemy a 87600000 beside\npreload a shot s\n" + lines2 + "shot s 87700000 beside\n",
                   "enemy a 87600000 beside\npreload a shot ball\n" + lines2 + "shot s 87700000 beside\n") == "its enemies and shots",
        "reload: a preload line more, or another name, is a change");
#else
  for (auto& t : mbad) {   // (the proxy knows no module lines)
    std::string d = mod_dir(t.id);
    write_text(d + "\\behaviour.txt", std::string("api 1\nlua main\n") + t.line + "\n");
    write_text(d + "\\main.lua", "x = 1\n");
    g_log.clear();
    CHECK(run(t.id) == 0 && has("clone slot") && g_nenemy_decls == 0, t.id);
  }
#endif
}
