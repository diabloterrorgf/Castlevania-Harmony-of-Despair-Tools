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
    ev_stage_start();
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
}
