// Part E of docs/research/behaviour_api/COTM_ENEMIES_BEHAVIOUR_PLAN.md (and the proof's gaps B1, F1, F2, S2-S4), included
// by test_bh_game.cpp after test_bh_game_enemy_cd.inc (its mocks g_e / g_s): hod.enemy_sprite, hod.shot_sprite,
// hod.enemy_boss_start, hod.shot_mode, hod.shot_end(s, "die"), the dying answer's template = "beside", option
// own_shots_only, the enemy fields on_floor / wall_left / wall_right and the shot fields state / wall_left / wall_right.
static std::vector<std::pair<uint32_t, SpriteSet>> g_esprites, g_ssprites;
static int g_boss_starts, g_shot_modes[3], g_shot_dies;
static bool mock_e_enemy_op(uint8_t* base, uint32_t s, int op, double a, double b) {
  if (op == EO_BOSS_START) {
    FakeE* e = base == g_fake_base ? fake_e(s) : nullptr;
    return e && e->decl >= 0 ? (g_boss_starts++, true) : false;
  }
  return mock_enemy_op(base, s, op, a, b);
}
static bool mock_e_shot_op(uint8_t* base, uint32_t w, int op, double a, double b) {
  FakeS* s = base == g_fake_base ? fake_s(w) : nullptr;
  if (!s || s->decl < 0) return false;
  if (op == SO_MODE && a >= 0 && a <= 2) return g_shot_modes[(int)a]++, true;
  if (op == SO_END && a == 1) return g_shot_dies++, true;
  return mock_shot_op(base, w, op, a, b);
}
static bool mock_enemy_sprite(uint8_t* base, uint32_t s, const SpriteSet& sp) {
  FakeE* e = base == g_fake_base ? fake_e(s) : nullptr;
  if (!e || e->decl < 0) return false;
  g_esprites.push_back({s, sp});
  return true;
}
static bool mock_shot_sprite(uint8_t* base, uint32_t w, const SpriteSet& sp) {
  FakeS* s = base == g_fake_base ? fake_s(w) : nullptr;
  if (!s || s->decl < 0) return false;
  g_ssprites.push_back({w, sp});
  return true;
}

static const char kEnemyELua[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "" or tostring(e) end
th = 0
hod.on("think", function(e, dt)
  th = th + 1
  if th > 1 then return end
  es1 = hod.enemy_sprite(e, {anim = 7, flip = true, shown = false, palette = 2})
  es2 = hod.enemy_sprite(e, {flip = false})
  boss = hod.enemy_boss_start(e)
  floor, wl, wr = e.on_floor, e.wall_left, hod.get(e, "wall_right")
  e_es_key = err(function() hod.enemy_sprite(e, {rotation = 1}) end)
  e_es_anim = err(function() hod.enemy_sprite(e, {anim = -1}) end)
  e_es_flip = err(function() hod.enemy_sprite(e, {flip = 1}) end)
  e_es_tab = err(function() hod.enemy_sprite(e, 3) end)
end, {filter = {enemy = "cerbs"}})
hod.on("dying", function(e) return {sequence_ticks = 10, template = "beside"} end, {filter = {enemy = "cerbs"}})
hod.on("dying", function(e) return {sequence_ticks = 5, template = "sideways"} end, {filter = {enemy = "sbomb"}})
hod.on("shot_think", function(s, dt)
  ss1 = hod.shot_sprite(s, {anim = 3, flip = true, shown = true, rotation = 1.5, scale_x = 2, scale_y = 0.5, hide_layers = true})
  ss2 = hod.shot_sprite(s, {hide_layers = false})
  st, swl, swr = s.state, s.wall_left, s.wall_right
  m1, m2, m3 = hod.shot_mode(s, "instead"), hod.shot_mode(s, "beside"), hod.shot_mode(s)
  died = hod.shot_end(s, "die")
  e_ss_key = err(function() hod.shot_sprite(s, {palette = 1}) end)
  e_ss_scale = err(function() hod.shot_sprite(s, {scale_x = -1}) end)
  e_ss_rot = err(function() hod.shot_sprite(s, {rotation = 0 / 0}) end)
  e_mode = err(function() hod.shot_mode(s, "sideways") end)
  e_end = err(function() hod.shot_end(s, "later") end)
end, {filter = {shot = "pws"}})
)";

static void test_enemies_e() {
  g_game.enemy_decl = &mock_enemy_decl;
  g_game.enemy_field = &mock_enemy_field;
  g_game.enemy_op = &mock_e_enemy_op;
  g_game.shot_decl = &mock_shot_decl;
  g_game.shot_field = &mock_shot_field;
  g_game.shot_op = &mock_e_shot_op;
  g_game.enemy_sprite = &mock_enemy_sprite;
  g_game.shot_sprite = &mock_shot_sprite;
  struct {
    const char* id;
    const char* lines;
    const char* why;
  } bad[] = {{"eebad1", "enemy a 87600000 beside\noption a own_shots_only", "own_shots_only needs an option template"},
             {"eebad2", "enemy a 87600000 beside\noption a template bat\noption a own_shots_only\noption a own_shots_only",
              "given twice"},
             {"eebad3", "shot a 87700000 beside\noption a own_shots_only", "shots take only option template"},
             {"eebad4", "enemy a 87600000 beside\noption a template legion\noption a own_shots_only 3", "takes no value"}};
  for (auto& t : bad) {
    std::string d = mod_dir(t.id);
    write_text(d + "\\behaviour.txt", std::string("api 1\nlua main\n") + t.lines + "\n");
    write_text(d + "\\main.lua", "x = 1\n");
    g_log.clear();
    CHECK(run(t.id) == 0 && has(t.why), t.id);
  }
  std::string d1 = mod_dir("ene1");
  write_text(d1 + "\\behaviour.txt",
             "api 1\nlua main\nenemy cerbs 87900000 instead\noption cerbs template legion\noption cerbs own_shots_only\n"
             "preload cerbs 11 0x4068\nenemy sbomb 87D00000 instead\noption sbomb template bat\n"
             "shot pws 87700000 beside\noption pws template legion_body\nshot soul 87B00000 instead\n"
             "option soul template zombie_soul\n");
  write_text(d1 + "\\main.lua", kEnemyELua);
  g_log.clear();
  CHECK(run("ene1") == 1, "part E: the mod loads");
  const int zs = 5;   // (bhtmpl::kTemplates: enemy, shot, bat, legion, legion_body, zombie_soul)
  CHECK(g_nenemy_decls == 4 && (g_enemy_decls[0].o.opts & EOPT_OWN_SHOTS_ONLY) && g_enemy_decls[3].o.tmpl == zs &&
            !strcmp(bhtmpl::kTemplates[zs].name, "zombie_soul") && bhtmpl::kTemplates[zs].think == 0x11D38 &&
            bhtmpl::kTemplates[zs].kind == bhtmpl::TK_SHOT,
        "part E: own_shots_only, template zombie_soul");
  LoadedMod* m = find("ene1");
  if (!m || !m->lua || g_nenemy_decls != 4) return;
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
  g_e[0] = {0x40001000, 0, {}, 0, 0, 0, 0};   // Cerberus
  g_e[1] = {0x40002000, 1, {}, 0, 0, 0, 0};   // the bomber
  g_e[2] = {0x40003000, -1, {}, 0, 0, 0, 0};
  for (auto& e : g_e) e.f[EF_ALIVE] = 1;
  g_e[0].f[EF_ON_FLOOR] = -3, g_e[0].f[EF_WALL_LEFT] = 0, g_e[0].f[EF_WALL_RIGHT] = 5;
  g_s[0] = {0x50001000, 2, {}, 0, 0, 0, 0};   // a small worm (pws)
  g_s[1] = {0x50002000, -1, {}, 0, 0, 0, 0};
  g_s[0].state = 1, g_s[0].wl = 4, g_s[0].wr = 0;
  g_esprites.clear(), g_ssprites.clear();
  g_boss_starts = 0, g_shot_dies = 0;
  memset(g_shot_modes, 0, sizeof g_shot_modes);
  bool beside_c = false, beside_b = true;
  int ticks_c = -1, ticks_b = -1;
  {
    GameScope scope(&g_ctx_tag, g_fake_base);
    ev_stage_enter(); ev_stage_start();
    ev_enemy_think(g_e[0].guest, 0, 1.0 / 60);
    ev_shot_think(g_s[0].guest, 2, 1.0 / 60);
    ticks_c = ev_enemy_dying(g_e[0].guest, 0, &beside_c);
    ticks_b = ev_enemy_dying(g_e[1].guest, 1, &beside_b);
  }
  CHECK(boolean("es1") == 1 && boolean("es2") == 1 && g_esprites.size() == 2, "enemy_sprite: two changes sent");
  if (g_esprites.size() == 2) {
    const SpriteSet& a = g_esprites[0].second;
    CHECK(g_esprites[0].first == g_e[0].guest && a.has == (SS_ANIM | SS_FLIP | SS_SHOWN | SS_PALETTE) && a.anim == 7 && a.flip &&
              !a.shown && a.palette == 2,
          "enemy_sprite: anim, flip, shown, palette");
    CHECK(g_esprites[1].second.has == SS_FLIP && !g_esprites[1].second.flip, "enemy_sprite: only the keys given");
  }
  CHECK(gstr(m, "e_es_key").find("unknown key 'rotation'") != std::string::npos &&
            gstr(m, "e_es_anim").find("0..0xFFFF") != std::string::npos && gstr(m, "e_es_flip").find("a boolean") != std::string::npos &&
            gstr(m, "e_es_tab").find("table") != std::string::npos,
        "enemy_sprite: bad tables raise");
  CHECK(boolean("boss") == 1 && g_boss_starts == 1, "enemy_boss_start: the stand-in's mark");
  CHECK(num("floor") == -3 && num("wl") == 0 && num("wr") == 5, "enemy fields: on_floor, wall_left, wall_right");
  CHECK(boolean("ss1") == 1 && boolean("ss2") == 1 && g_ssprites.size() == 2, "shot_sprite: two changes sent");
  if (g_ssprites.size() == 2) {
    const SpriteSet& a = g_ssprites[0].second;
    CHECK(a.has == (SS_ANIM | SS_FLIP | SS_SHOWN | SS_ROT | SS_SX | SS_SY | SS_HIDE_LAYERS) && a.anim == 3 && a.flip && a.shown &&
              a.rot == 1.5f && a.sx == 2 && a.sy == 0.5f,
          "shot_sprite: every key");
    CHECK(g_ssprites[1].second.has == 0, "shot_sprite: hide_layers = false asks nothing");
  }
  CHECK(num("st") == 1 && num("swl") == 4 && num("swr") == 0, "shot fields: state, wall_left, wall_right");
  CHECK(boolean("m1") == 1 && boolean("m2") == 1 && boolean("m3") == 1 && g_shot_modes[0] == 1 && g_shot_modes[1] == 1 &&
            g_shot_modes[2] == 1,
        "shot_mode: instead (2), beside (1), the line's (0)");
  CHECK(boolean("died") == 1 && g_shot_dies == 1, "shot_end(s, \"die\")");
  CHECK(gstr(m, "e_ss_key").find("unknown key 'palette'") != std::string::npos &&
            gstr(m, "e_ss_scale").find("0..100") != std::string::npos && gstr(m, "e_ss_rot").find("radians") != std::string::npos &&
            gstr(m, "e_mode").find("\"beside\", \"instead\" or nil") != std::string::npos &&
            gstr(m, "e_end").find("\"die\" or nil") != std::string::npos,
        "shot_sprite / shot_mode / shot_end: bad arguments raise");
  CHECK(ticks_c == 10 && beside_c, "dying: template = \"beside\" is read");
  CHECK(ticks_b == 5 && !beside_b, "dying: another template word is ignored (instead)");
  // not one of the mod's own: no writes
  g_e[0].decl = -1;
  g_esprites.clear();
  {
    GameScope scope(&g_ctx_tag, g_fake_base);
    lua_pushinteger(L, 0);
    lua_setglobal(L, "th");
    ev_enemy_think(g_e[0].guest, 0, 1.0 / 60);
  }
  CHECK(g_esprites.empty() && g_boss_starts == 1, "enemy_sprite / boss_start: nothing for an enemy that isn't declared");
  g_e[0].decl = 0;
  ev_stage_end();
  g_game.enemy_decl = nullptr;
  g_game.enemy_field = nullptr;
  g_game.enemy_op = nullptr;
  g_game.shot_decl = nullptr;
  g_game.shot_field = nullptr;
  g_game.shot_op = nullptr;
  g_game.enemy_sprite = nullptr;
  g_game.shot_sprite = nullptr;
}
