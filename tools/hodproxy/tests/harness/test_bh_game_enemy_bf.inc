// Parts B + F of docs/research/behaviour_api/COTM_ENEMIES_BEHAVIOUR_PLAN.md, included by test_bh_game.cpp after
// test_bh_game_enemy.inc (its mock stand-ins): option lines, the dying event's death sequence, death_ticks and
// enemy_move in it, the hurt absorb.
static const char kEnemyBFLua[] = R"(
dy_n, th_n, absorb_on = 0, 0, true
hod.on("dying", function(e) dy_n = dy_n + 1; dy_e = e; return {sequence_ticks = 30} end, {filter = {enemy = "pworm"}})
hod.on("dying", function(e) return {sequence_ticks = 60} end, {filter = {enemy = "pworm"}, order = 5})
hod.on("dying", function(e) return {sequence_ticks = 99999} end, {filter = {enemy = "sbomb"}})
hod.on("dying", function(e) return {sequence_ticks = 2.5} end, {filter = {enemy = "sbomb"}, order = 6})
hod.on("think", function(e, dt) th_n = th_n + 1; d_ticks = e.death_ticks; sink_ok = hod.enemy_move(e, 0, 20) end,
       {filter = {enemy = "pworm"}})
hod.on("hurt", function(t, s, amount) return {absorb = absorb_on} end)
local ok, e = pcall(function() hod.on("dying", function() end, {filter = {enemy = "nope"}}) end)
e_dy_undecl = ok and "" or tostring(e)
)";
static const char kEnemyBF2Lua[] = R"(
hod.on("hurt", function(t, s, amount) return {absorb = true} end, {order = 10})
local ok, e = pcall(function() hod.on("dying", function() end) end)
e_dy_none = ok and "" or tostring(e)
)";

static void test_enemies_bf() {
  g_game.enemy_decl = &mock_enemy_decl;
  g_game.enemy_field = &mock_enemy_field;
  g_game.enemy_op = &mock_enemy_op;
  struct {
    const char* id;
    const char* lines;
    const char* why;
  } bad[] = {{"eobad1", "enemy a 87600000 beside\noption a sparkle", "unknown option sparkle"},
             {"eobad2", "option a poison_touch\nenemy a 87600000 beside", "no enemy or shot line above"},
             {"eobad3", "enemy a 87600000 beside\noption a floor_walker", "option floor_walker: use field lines (spec v0.30)"},
             {"eobad4", "enemy a 87600000 beside\nfield a setup floor_probe set 1", "field floor_probe needs option template"},
             {"eobad5", "enemy a 87600000 beside\noption a template bat\nfield a activate layer[0].shown set 1",
              "not a field of template bat"},
             {"eobad6", "enemy a 87600000 beside\noption a template legion\nfield a activate layer[0..31].shown set 0",
              "index out of 0..30"},
             {"eobad7", "enemy a 87600000 beside\nfield a setup:after collision_on set 1", "takes no :before/:after"},
             {"eobad8", "enemy a 87600000 beside\noption a bank VX-BAD", "letters, digits or _"},
             {"eobad9", "enemy a 87600000 beside\noption a template bat\noption a template bat", "given twice"},
             {"eobad10", "enemy a 87600000 beside\noption a template wyrm", "option template: one of bat legion"},
             {"eobad11", "enemy a 87600000 beside\noption a poison_touch yes", "use field lines"},
             {"eobad12", "enemy a 87600000 beside\nfield b setup collision_on set 1", "field for b: no enemy line above"},
             {"eobad13", "enemy a 87600000 beside\noption a", "option <enemy id> <name> [value]"},
             {"eobad14", "enemy a 87600000 beside\noption a bank A B", "option <enemy id> <name> [value]"},
             {"eobad15", "enemy a 87600000 beside\noption a no_corpses", "use field lines"}};
  for (auto& t : bad) {
    std::string d = mod_dir(t.id);
    write_text(d + "\\behaviour.txt", std::string("api 1\nlua main\n") + t.lines + "\n");
    write_text(d + "\\main.lua", "x = 1\n");
    g_log.clear();
    CHECK(run(t.id) == 0 && has(t.why), t.id);
    CHECK(g_nenemy_decls == 0, "options: a refused manifest declares nothing");
  }
  std::string d1 = mod_dir("enb1"), d2 = mod_dir("enb2");
  write_text(d1 + "\\behaviour.txt",
             "api 1\nlua main\nenemy pworm 87600000 instead\noption pworm template bat\nfield pworm setup attributes or 0x4000\n"
             "field pworm setup floor_sensor set 6.5\nfield pworm death_start collision_on set 0\nenemy cerbs 87900000 instead\n"
             "option cerbs template legion\nfield cerbs activate layer[1..30].shown set 0\nfield cerbs died corpse_mask or 0x1FF\n"
             "option cerbs bank VX_ENEMY_CERBERUS\nenemy sbomb 87D00000 beside\n");
  write_text(d1 + "\\main.lua", kEnemyBFLua);
  write_text(d2 + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d2 + "\\main.lua", kEnemyBF2Lua);
  g_log.clear();
  CHECK(run("enb1,enb2") == 2, "options: both mods load");
  CHECK(g_nenemy_decls == 3, "options: three declarations");
  if (g_nenemy_decls != 3) return;
  const EnemyOptions& o0 = g_enemy_decls[0].o;
  const EnemyOptions& o1 = g_enemy_decls[1].o;
  auto trow = [](const char* n) {
    for (int t = 2; t < bhtmpl::kNumTemplates; t++)
      if (!strcmp(bhtmpl::kTemplates[t].name, n)) return t;
    return -1;
  };
  const FieldLine* fl0 = g_enemy_decls[0].fields;
  CHECK(o0.tmpl == trow("bat") && o0.opts == 0 && g_enemy_decls[0].nfields == 3 && fl0[0].op == bhtmpl::FOP_OR &&
            fl0[0].vals[0] == 0x4000 && fl0[1].moment == bhtmpl::FM_SETUP && fl0[1].vals[0] == 6.5 &&
            fl0[2].moment == bhtmpl::FM_DEATH_START,
        "options: the worm's (bat template; field lines: attributes, floor sensor 6.5, collision at its death)");
  CHECK(o1.tmpl == trow("legion") && o1.opts == EOPT_BANK && g_enemy_decls[1].nfields == 2 &&
            g_enemy_decls[1].fields[0].first == 1 && g_enemy_decls[1].fields[0].last == 30 &&
            g_enemy_decls[1].fields[1].moment == bhtmpl::FM_DIED && !strcmp(o1.bank, "VX_ENEMY_CERBERUS"),
        "options: Cerberus's (legion template, bank; field lines: layers 1-30, corpse mask)");
  CHECK(g_enemy_decls[2].o.tmpl == 0 && g_enemy_decls[2].o.opts == 0 && g_enemy_decls[2].nfields == 0, "options: none for the bomber");
  CHECK(bhtmpl::kTemplates[trow("bat")].think == 0x117E8 && bhtmpl::kTemplates[trow("legion")].think == 0x12548 &&
            bhtmpl::kTemplates[trow("bat")].hit_flag == 0x44D2 && bhtmpl::kTemplates[trow("legion")].hit_flag == 0,
        "templates: the port's think offsets and hit flag");
  LoadedMod* m = find("enb1");
  LoadedMod* m2 = find("enb2");
  if (!m || !m->lua || !m2 || !m2->lua) return;
  CHECK(gstr(m, "e_dy_undecl").find("hod.on('dying'): filter enemy must be") != std::string::npos,
        "dying: an undeclared id raises");
  CHECK(gstr(m2, "e_dy_none").find("hod.on('dying'): this mod declares no enemies") != std::string::npos,
        "dying: a mod without enemies can't register");
  g_e[0] = {0x40001000, 0, {}, 0, 0, 0, 0};
  g_e[1] = {0x40002000, 1, {}, 0, 0, 0, 0};
  g_e[2] = {0x40003000, 2, {}, 0, 0, 0, 0};
  double f0[EF_COUNT] = {100, 200, 0, 0, 1, 0, 60, 0, 90, 210, 0};
  for (auto& e : g_e) memcpy(e.f, f0, sizeof f0);
  lua_State* L = m->lua->L;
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
  {
    GameScope scope(&g_ctx_tag, g_fake_base);
    ev_stage_enter(); ev_stage_start();
    CHECK(ev_enemy_dying(g_e[0].guest, 0) == 60 && num("dy_n") == 1, "dying: the later answer replaces the earlier");
    CHECK(ev_enemy_dying(g_e[1].guest, 1) == 0, "dying: no handler for Cerberus: the template's death at once");
    CHECK(ev_enemy_dying(g_e[2].guest, 2) == 0, "dying: answers out of range or not whole are ignored");
    CHECK(ev_enemy_dying(g_e[0].guest, -1) == 0 && ev_enemy_dying(g_e[0].guest, 9) == 0, "dying: no declaration, 0");
    // in the sequence: not alive, death_ticks counts, enemy_move still moves it
    g_e[0].f[EF_DEATH_TICKS] = 5;
    ev_enemy_think(g_e[0].guest, 0, 1.0 / 60);
    CHECK(num("d_ticks") == 5 && boolean("sink_ok") == 1 && g_e[0].mvy == 20, "sequence: death_ticks, the sink moves");
    g_e[0].f[EF_DEATH_TICKS] = 0;
    g_e[0].mvy = 0;
    ev_enemy_think(g_e[0].guest, 0, 1.0 / 60);
    CHECK(num("d_ticks") == 0 && boolean("sink_ok") == 0 && g_e[0].mvy == 0, "sequence over, dead: no move");
    m->mod.off.store(true);
    CHECK(ev_enemy_dying(g_e[0].guest, 0) == 0, "dying: an off mod answers nothing");
    m->mod.off.store(false);
  }
  // the hurt absorb: the declaring mod's answer only, and only for its enemies
  double amt;
  uint32_t bits;
  bool cancel, absorb;
  auto hurt = [&](uint32_t target, Kind k, bool* ab) {
    amt = 10, bits = 0, cancel = false, absorb = false;
    return ev_hurt(target, k, 0, K_NONE, &amt, &bits, &cancel, ab);
  };
  CHECK(hurt(g_e[0].guest, K_ENEMY, &absorb) && absorb && amt == 10, "absorb: the declaring mod's answer, damage unchanged");
  lua_pushboolean(L, 0);
  lua_setglobal(L, "absorb_on");
  hurt(g_e[0].guest, K_ENEMY, &absorb);
  CHECK(!absorb, "absorb: another mod's absorb is ignored");
  lua_pushboolean(L, 1);
  lua_setglobal(L, "absorb_on");
  g_e[0].decl = -1;
  hurt(g_e[0].guest, K_ENEMY, &absorb);
  CHECK(!absorb, "absorb: not a declared enemy: ignored");
  g_e[0].decl = 0;
  hurt(0x1000, K_PLAYER, &absorb);
  CHECK(!absorb, "absorb: a player: ignored");
  g_game.enemy_decl = nullptr;
  g_game.enemy_field = nullptr;
  g_game.enemy_op = nullptr;
}
