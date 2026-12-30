// Parts C + D of docs/research/behaviour_api/COTM_ENEMIES_BEHAVIOUR_PLAN.md, included by test_bh_game.cpp after
// test_bh_game_enemy_bf.inc (its mock stand-ins g_e): preload and shot lines, hod.enemy_shot (only from the enemy's
// own think / dying), the shot_think event and its filter, shot fields, hod.shot_move / hod.shot_end, ceiling_push.
struct FakeShotReq {
  uint32_t standin;
  EnemyShotReq r;
  void* ctx;
};
static std::vector<FakeShotReq> g_shot_reqs;
static bool mock_enemy_shot(void* ctx, uint8_t* base, uint32_t s, const EnemyShotReq& r) {
  FakeE* e = base == g_fake_base ? fake_e(s) : nullptr;
  if (!e || e->decl < 0) return false;
  if (ts()->game_ctx) g_open_during_call++;
  g_shot_reqs.push_back({s, r, ctx});
  return true;
}
struct FakeS {
  uint32_t guest;
  int decl;
  double f[SF_COUNT];
  double dir, state, wl, wr;   // (spec v0.30 D: catalogued names, read by field code)
  double mvx, mvy;
  int moves, ends;
  double px, py;   // (part D2: shot_place, shot_keep)
  int places, keep;
};
static FakeS g_s[2];
static FakeS* fake_s(uint32_t g) {
  for (auto& s : g_s)
    if (s.guest == g) return &s;
  return nullptr;
}
static int mock_shot_decl(uint8_t* base, uint32_t w) {
  FakeS* s = base == g_fake_base ? fake_s(w) : nullptr;
  return s ? s->decl : -1;
}
static bool mock_shot_field(uint8_t* base, uint32_t w, int field, double* out) {
  FakeS* s = base == g_fake_base ? fake_s(w) : nullptr;
  if (!s || s->decl < 0 || field < 0) return false;
  if (field >= kTmplFieldCode) {
    uint8_t t = 0;
    if (field == tmpl_field_code("dir", 3, true, &t)) return *out = s->dir, true;
    if (field == tmpl_field_code("state", 5, true, &t)) return *out = s->state, true;
    if (field == tmpl_field_code("wall_left", 9, true, &t)) return *out = s->wl, true;
    if (field == tmpl_field_code("wall_right", 10, true, &t)) return *out = s->wr, true;
    return false;
  }
  if (field >= SF_COUNT) return false;
  *out = s->f[field];
  return true;
}
static bool mock_shot_op(uint8_t* base, uint32_t w, int op, double a, double b) {
  FakeS* s = base == g_fake_base ? fake_s(w) : nullptr;
  if (!s || s->decl < 0) return false;
  if (op == SO_MOVE) s->mvx = a, s->mvy = b, s->moves++;
  else if (op == SO_END) s->ends++;
  else if (op == SO_PLACE) s->px = a, s->py = b, s->places++;
  else if (op == SO_KEEP) s->keep = a != 0 ? 1 : 2;
  else return false;
  return true;
}
// part D2: hod.spawn_shot's game call
struct FakeSpawn {
  uint32_t from;
  ShotSpawn r;
  bool spawning, thinking;
  void* ctx;
};
static std::vector<FakeSpawn> g_spawns;
static uint32_t mock_spawn_shot(void* ctx, uint8_t* base, uint32_t from, const ShotSpawn& r) {
  if (base != g_fake_base) return 0;
  if (ts()->game_ctx) g_open_during_call++;
  g_spawns.push_back({from, r, ts()->spawning, ts()->shot_thinking == from, ctx});
  return 0x50003000u + 0x100u * (uint32_t)g_spawns.size();
}

static const char kEnemyCDLua[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "" or tostring(e) end
th_n, st_n, st_all = 0, 0, 0
hod.on("think", function(e, dt)
  th_n = th_n + 1
  if th_n == 1 then
    fired = hod.enemy_shot(e, {id = 0x4068, x = 10, y = -20.5, power = 2, attributes = 0x40004042, marker = 0x123456})
    fired_def = hod.enemy_shot(e, {id = 7})
    e_noid = err(function() hod.enemy_shot(e, {x = 1}) end)
    e_badid = err(function() hod.enemy_shot(e, {id = 0x10000}) end)
    e_badcat = err(function() hod.enemy_shot(e, {id = 1, category = 12}) end)
    e_badkey = err(function() hod.enemy_shot(e, {id = 1, speed = 3}) end)
    e_badpow = err(function() hod.enemy_shot(e, {id = 1, power = -1}) end)
    e_badatt = err(function() hod.enemy_shot(e, {id = 1, attributes = 1.5}) end)
    e_badx = err(function() hod.enemy_shot(e, {id = 1, x = 0 / 0}) end)
    e_notab = err(function() hod.enemy_shot(e, 5) end)
    ceil_hi, ceil_lo = hod.ceiling_push(5, 10), hod.ceiling_push(5, 80)
    other_fired = hod.enemy_shot(other_e, {id = 1})   -- (another enemy than the thinking one)
  end
end, {filter = {enemy = "cerbs"}})
hod.on("think", function(e, dt) other_e = e end, {filter = {enemy = "pworm"}})
hod.on("dying", function(e) dy_fired = hod.enemy_shot(e, {id = 9}) return {sequence_ticks = 0} end, {filter = {enemy = "cerbs"}})
hod.on("shot_think", function(s, dt)
  st_n = st_n + 1
  st_s, st_dt = s, dt
  sx, sy, svx, svy, smark, sowner = s.x, s.y, hod.get(s, "vx"), s.vy, s.marker, s.owner
  s_nofield = s.hp
  e_sbad = err(function() hod.get(s, "hp") end)
  smoved = hod.shot_move(s, 40, -2)
  e_sspeed = err(function() hod.shot_move(s, 1 / 0, 0) end)
  if st_n == 2 then sended = hod.shot_end(s) end
  late_fired = hod.enemy_shot(other_e, {id = 1})   -- (not in an enemy's own think)
end, {filter = {shot = "beam"}})
hod.on("shot_think", function(s, dt) st_all = st_all + 1 end)
so_n = 0
hod.on("shot_think", function(s, dt)   -- (part D2: the soul)
  so_n = so_n + 1
  if so_n > 1 then return end
  so_level, so_struck, so_dir, so_ends, so_owner = s.level, s.struck, s.dir, s.ends, s.owner
  so_placed = hod.shot_place(s, 5, 6)
  so_kept = hod.shot_keep(s, true)
  so_piece = hod.spawn_shot(s, {kind = 8, id = 26, y = 40, level = 2})
  so_piece2 = hod.spawn_shot(s, {kind = 0, id = 117, x = 1.5, y = 2, dir = 1})
  so_cross = hod.spawn_shot(st_s, {kind = 8, id = 26})   -- (another shot than the thinking one)
  e_sp_need = err(function() hod.spawn_shot(s, {id = 1}) end)
  e_sp_kind = err(function() hod.spawn_shot(s, {kind = 12, id = 1}) end)
  e_sp_dir = err(function() hod.spawn_shot(s, {kind = 1, id = 1, dir = 0}) end)
  e_sp_key = err(function() hod.spawn_shot(s, {kind = 1, id = 1, speed = 1}) end)
  e_sp_lvl = err(function() hod.spawn_shot(s, {kind = 1, id = 1, level = 99}) end)
  e_keep = err(function() hod.shot_keep(s, 1) end)
  e_place = err(function() hod.shot_place(s, 0 / 0, 1) end)
end, {filter = {shot = "soul"}})
e_shot_badf = err(function() hod.on("shot_think", function() end, {filter = {shot = "cerbs"}}) end)
e_shot_enf = err(function() hod.on("shot_think", function() end, {filter = {enemy = "cerbs"}}) end)
e_think_shotf = err(function() hod.on("think", function() end, {filter = {enemy = "beam"}}) end)
e_wrong = err(function() hod.shot_move(5, 1, 1) end)
hod.after(1 / 60, function() timer_fired = other_e and hod.enemy_shot(other_e, {id = 1}) end)
hod.after(1 / 30, function() timer_spawn = st_s and hod.spawn_shot(st_s, {kind = 8, id = 26}) or false end)
)";
static const char kEnemyCD2Lua[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "" or tostring(e) end
e_noshots = err(function() hod.on("shot_think", function() end) end)
hod.on("spawn", function(o) end)
)";

static void test_enemies_cd() {
  g_game.enemy_decl = &mock_enemy_decl;
  g_game.enemy_field = &mock_enemy_field;
  g_game.enemy_op = &mock_enemy_op;
  g_game.enemy_shot = &mock_enemy_shot;
  g_game.shot_decl = &mock_shot_decl;
  g_game.shot_field = &mock_shot_field;
  g_game.shot_op = &mock_shot_op;
  g_game.spawn_shot = &mock_spawn_shot;
  struct {
    const char* id;
    const char* lines;
    const char* why;
  } bad[] = {{"ecbad1", "preload a 11 1\nenemy a 87600000 beside", "no enemy line above"},
             {"ecbad2", "enemy a 87600000 beside\npreload a 12 1", "category 0-11"},
             {"ecbad3", "enemy a 87600000 beside\npreload a 11 0x10000", "shot id 0-0xFFFF"},
             {"ecbad4", "enemy a 87600000 beside\npreload a 11", "preload <enemy id>"},
             {"ecbad5", "enemy a 87600000 beside\npreload a 11 1 2", "preload <enemy id>"},
             {"ecbad6", "enemy a 87600000 beside\npreload a 11 1\npreload a 0xB 0x1", "listed twice"},
#ifndef HOD_FORK_HOST   // (OpenHoD has no count and knows shots by name: test_bh_game_enemy.inc)
             {"ecbad7", "enemy a 87600000 beside\npreload a 1 1\npreload a 2 1\npreload a 3 1\npreload a 4 1\npreload a 5 1",
              "more than 4"},
             {"ecbad16", "enemy a 87600000 beside\nshot s 87700000 beside\npreload a shot s", "category 0-11"},
#endif
             {"ecbad8", "shot a 87700000 beside\npreload a 11 1", "is a shot line"},
             {"ecbad9", "shot a 87700000 beside\noption a bank X", "shots take only option template"},
             {"ecbad10", "shot a 87700000 beside\noption a template bat", "one of legion_body zombie_soul"},
             {"ecbad11", "enemy a 87600000 beside\noption a template legion_body", "one of bat legion"},
             {"ecbad12", "enemy a 87600000 beside\nshot a 87700000 beside", "listed twice"},
             {"ecbad13", "enemy a 87600000 beside\nshot b 87600000 beside", "listed twice"},
             {"ecbad14", "shot a 87750000 instead", "shot <id> <clone slot"},
             {"ecbad15", "enemy a 87600000 beside\npreload a -1 1", "category 0-11"}};
  for (auto& t : bad) {
    std::string d = mod_dir(t.id);
    write_text(d + "\\behaviour.txt", std::string("api 1\nlua main\n") + t.lines + "\n");
    write_text(d + "\\main.lua", "x = 1\n");
    g_log.clear();
    CHECK(run(t.id) == 0 && has(t.why), t.id);
    CHECK(g_nenemy_decls == 0, "shots: a refused manifest declares nothing");
  }
  std::string d1 = mod_dir("enc1"), d2 = mod_dir("enc2"), d3 = mod_dir("enc3");
  write_text(d1 + "\\behaviour.txt",
             "api 1\nlua main\nenemy cerbs 87900000 instead\noption cerbs template legion\npreload cerbs 11 0x4068\n"
             "preload cerbs 8 26\nshot beam 87A00000 instead\noption beam template legion_body\nenemy pworm 87600000 beside\n"
             "shot soul 87B00000 beside\n");
  write_text(d1 + "\\main.lua", kEnemyCDLua);
  write_text(d2 + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d2 + "\\main.lua", kEnemyCD2Lua);
  write_text(d3 + "\\behaviour.txt", "api 1\nlua main\nshot soul2 87B00000 beside\n");
  write_text(d3 + "\\main.lua", "x = 1\n");
  g_log.clear();
  CHECK(run("enc1,enc2,enc3") == 2, "shots: enc1 and enc2 load, enc3 is refused");
  CHECK(has("shot soul2: slot 87B00000 is also another mod's enemy or shot"), "shots: a shot slot declared twice");
  CHECK(g_nenemy_decls == 4, "shots: four declarations");
  if (g_nenemy_decls != 4) return;
  const EnemyDecl& c0 = g_enemy_decls[0];
  const EnemyDecl& s1 = g_enemy_decls[1];
  CHECK(!c0.shot && c0.npreload == 2 && enemy_preload(c0, 0).category == 11 && enemy_preload(c0, 0).id == 0x4068 &&
            enemy_preload(c0, 0).shot == -1 && enemy_preload(c0, 1).category == 8 && enemy_preload(c0, 1).id == 26,
        "preload: Cerberus's two lines");
  auto trow = [](const char* n) {
    for (int t = 2; t < bhtmpl::kNumTemplates; t++)
      if (!strcmp(bhtmpl::kTemplates[t].name, n)) return t;
    return -1;
  };
  CHECK(s1.shot && s1.instead && s1.o.tmpl == trow("legion_body") && s1.npreload == 0 && g_enemy_decls[3].shot &&
            !g_enemy_decls[3].instead && g_enemy_decls[3].o.tmpl == 0,
        "shots: the beam (instead, legion_body) and the soul (beside)");
  CHECK(bhtmpl::kTemplates[trow("bat")].alloc == 0x314A4 && bhtmpl::kTemplates[trow("legion")].alloc == 0x31564 &&
            bhtmpl::kTemplates[trow("legion_body")].think == 0x11D40 && bhtmpl::kTemplates[trow("legion_body")].kind == bhtmpl::TK_SHOT,
        "templates: the allocator globals, the body's update");
  CHECK(enemy_decl_of_id(c0.mod, "beam") == -1 && enemy_decl_of_id(c0.mod, "beam", true) == 1 &&
            enemy_decl_of_id(c0.mod, "cerbs", true) == -1 && enemy_mod_has_any(c0.mod, true) && enemy_mod_has_any(c0.mod),
        "shots: ids by kind");
  LoadedMod* m = find("enc1");
  LoadedMod* m2 = find("enc2");
  if (!m || !m->lua || !m2 || !m2->lua) return;
  CHECK(gstr(m, "e_shot_badf").find("filter shot must be the id of one of this mod's shot lines") != std::string::npos,
        "shot_think: an enemy id in the shot filter raises");
  CHECK(gstr(m, "e_shot_enf").find("not one this event reads") != std::string::npos, "shot_think: only the shot filter key");
  CHECK(gstr(m, "e_think_shotf").find("filter enemy must be") != std::string::npos, "think: a shot id in the enemy filter raises");
  CHECK(gstr(m, "e_wrong").find("must be a shot") != std::string::npos, "shot_move: a non-handle raises");
  CHECK(gstr(m2, "e_noshots").find("declares no shots") != std::string::npos, "shot_think: a mod without shots can't register");
  g_e[0] = {0x40001000, 0, {}, 0, 0, 0, 0};   // Cerberus (decl 0)
  g_e[1] = {0x40002000, 2, {}, 0, 0, 0, 0};   // the worm (decl 2)
  g_e[2] = {0x40003000, -1, {}, 0, 0, 0, 0};
  double f0[EF_COUNT] = {300, 400, 0, 0, 1, 50, 60, 1, 90, 210, 0};
  for (auto& e : g_e) memcpy(e.f, f0, sizeof f0);
  g_s[0] = {0x50001000, 1, {11, 12, 3, 4, 0x123456, (double)g_e[0].guest}, 0, 0, 0, 0};   // a beam piece
  g_s[1] = {0x50002000, 3, {1, 2, 0, 0, 0, 0}, 0, 0, 0, 0};                                 // a soul (no owner enemy)
  g_s[1].f[SF_CASTER] = 0x40009000;   // (part D2: a player casts it)
  g_s[1].f[SF_LEVEL] = 3, g_s[1].f[SF_STRUCK] = 77, g_s[1].dir = -1, g_s[1].f[SF_ENDS] = 2;
  uint64_t caster_h = 0;
  g_spawns.clear();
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
  auto isnil = [&](const char* n) {
    lua_getglobal(L, n);
    bool v = lua_isnil(L, -1);
    lua_pop(L, 1);
    return v;
  };
  g_shot_reqs.clear();
  int open_before = g_open_during_call;
  {
    GameScope scope(&g_ctx_tag, g_fake_base);
    ev_stage_enter(); ev_stage_start();
    caster_h = obj_get(0x40009000, K_PLAYER, 0);   // (a player the engine has seen this stage)
    ev_enemy_think(g_e[1].guest, 2, 1.0 / 60);   // (the worm: other_e)
    CHECK(ev_enemy_think(g_e[0].guest, 0, 1.0 / 60), "think: Cerberus's handlers ran");
  }
  CHECK(boolean("fired") == 1 && boolean("fired_def") == 1 && g_shot_reqs.size() == 2, "enemy_shot: two requests");
  if (g_shot_reqs.size() >= 2) {
    const EnemyShotReq& r = g_shot_reqs[0].r;
    CHECK(g_shot_reqs[0].standin == g_e[0].guest && r.category == 11 && r.id == 0x4068 && r.x == 10 && r.y == -20.5 &&
              r.power == 2 && r.attributes == 0x40004042u && r.marker == 0x123456u && g_shot_reqs[0].ctx == &g_ctx_tag,
          "enemy_shot: the request's fields, the scope's context");
    const EnemyShotReq& q = g_shot_reqs[1].r;
    CHECK(q.category == 11 && q.id == 7 && q.x == 300 && q.y == 400 && q.power == 1 && q.attributes == 0x40000000u &&
              q.marker == 0,
          "enemy_shot: the defaults (category 11, the enemy's position, power 1, harmless, marker 0)");
  }
  CHECK(g_open_during_call == open_before, "enemy_shot: the scope is closed while the game runs");
  CHECK(gstr(m, "e_noid").find("needs an id") != std::string::npos && gstr(m, "e_badid").find("0..0xFFFF") != std::string::npos &&
            gstr(m, "e_badcat").find("0..11") != std::string::npos &&
            gstr(m, "e_badkey").find("unknown request field 'speed'") != std::string::npos &&
            gstr(m, "e_badpow").find("0..1000") != std::string::npos &&
            gstr(m, "e_badatt").find("0..0xFFFFFFFF") != std::string::npos &&
            gstr(m, "e_badx").find("at most 2e9") != std::string::npos && gstr(m, "e_notab").find("table") != std::string::npos,
        "enemy_shot: bad requests raise");
  CHECK(boolean("other_fired") == 0, "enemy_shot: refused on an enemy that isn't the one thinking");
  CHECK(num("ceil_hi") == 6 && num("ceil_lo") == 0, "ceiling_push: the game call's answer");
  // the dying handlers may fire too; a timer may not
  g_shot_reqs.clear();
  {
    GameScope scope(&g_ctx_tag, g_fake_base);
    ev_enemy_dying(g_e[0].guest, 0);
    ev_frame_mark();
  }
  CHECK(boolean("dy_fired") == 1 && g_shot_reqs.size() == 1 && g_shot_reqs[0].r.id == 9, "enemy_shot: from dying");
  // shot_think: the beam's handlers (filtered and not), fields, move, end
  g_shot_reqs.clear();
  {
    GameScope scope(&g_ctx_tag, g_fake_base);
    CHECK(ev_shot_think(g_s[0].guest, 1, 0.02), "shot_think: the beam's handlers ran");
    CHECK(ev_shot_think(g_s[0].guest, 1, 0.02), "shot_think: again");
    CHECK(ev_shot_think(g_s[1].guest, 3, 0.02), "shot_think: the soul's (the unfiltered one)");
    CHECK(!ev_shot_think(g_s[0].guest, 0, 0.02) && !ev_shot_think(g_s[0].guest, -1, 0.02) &&
              !ev_shot_think(g_s[0].guest, 9, 0.02),
          "shot_think: an enemy's declaration, or none: no run");
  }
  CHECK(num("st_n") == 2 && num("st_all") == 3 && num("st_dt") == 0.02, "shot_think: the filters, dt");
  CHECK(num("sx") == 11 && num("sy") == 12 && num("svx") == 3 && num("svy") == 4 && num("smark") == 0x123456,
        "shot fields: position, velocity, marker");
  {
    lua_getglobal(L, "sowner");
    lua_getglobal(L, "other_e");
    uint64_t ho = lm_to_handle(L, -2, K_ENEMY);
    lua_pop(L, 2);
    CHECK(ho && ho == obj_find(g_e[0].guest, nullptr), "shot fields: owner is the owner enemy's handle");
  }
  CHECK(isnil("s_nofield") && gstr(m, "e_sbad").find("unknown shot field") != std::string::npos,
        "shot fields: unknown names (nil, an error in hod.get)");
  CHECK(boolean("smoved") == 1 && g_s[0].mvx == 40 && g_s[0].mvy == -2 && g_s[0].moves == 2, "shot_move: the velocity");
  CHECK(gstr(m, "e_sspeed").find("from -100000 to 100000") != std::string::npos, "shot_move: an infinite speed raises");
  CHECK(boolean("sended") == 1 && g_s[0].ends == 1, "shot_end: asked");
  CHECK(boolean("late_fired") == 0 && g_shot_reqs.empty(), "enemy_shot: refused from a shot's think");
  // part D2: the soul's fields, place, keep, spawn
  CHECK(num("so_level") == 3 && num("so_struck") == 77 && num("so_dir") == -1 && num("so_ends") == 2,
        "D2 shot fields: level, struck, dir, ends");
  {
    lua_getglobal(L, "so_owner");
    uint64_t ho = lm_to_handle(L, -1, K_PLAYER);
    lua_pop(L, 1);
    CHECK(caster_h && ho == caster_h, "D2 shot fields: owner is the casting player's handle");
  }
  CHECK(boolean("so_placed") == 1 && g_s[1].px == 5 && g_s[1].py == 6 && g_s[1].places == 1, "shot_place: the position");
  CHECK(boolean("so_kept") == 1 && g_s[1].keep == 1, "shot_keep: on");
  CHECK(g_spawns.size() == 2, "spawn_shot: two game calls (the cross one refused before the game)");
  if (g_spawns.size() >= 2) {
    const ShotSpawn& a = g_spawns[0].r;
    CHECK(g_spawns[0].from == g_s[1].guest && a.kind == 8 && a.id == 26 && a.x == 1 && a.y == 40 && a.dir == -1 &&
              a.level == 2 && g_spawns[0].ctx == &g_ctx_tag,
          "spawn_shot: kind, id, x from the shot, y given, dir from the shot, level given, the scope's context");
    const ShotSpawn& q = g_spawns[1].r;
    CHECK(q.kind == 0 && q.id == 117 && q.x == 1.5 && q.y == 2 && q.dir == 1 && q.level == 3,
          "spawn_shot: x, y, dir given, level from the shot");
    CHECK(g_spawns[0].spawning && g_spawns[0].thinking, "spawn_shot: the call runs marked spawning, from the shot's think");
  }
  {
    lua_getglobal(L, "so_piece");
    uint64_t hp = lm_to_handle(L, -1, K_SHOT);
    lua_pop(L, 1);
    CHECK(hp && hp == obj_find(0x50003100, nullptr), "spawn_shot: the new shot's handle");
  }
  CHECK(isnil("so_cross"), "spawn_shot: nil from another shot than the thinking one");
  CHECK(gstr(m, "e_sp_need").find("kind and id") != std::string::npos && gstr(m, "e_sp_kind").find("0..11") != std::string::npos &&
            gstr(m, "e_sp_dir").find("1 or -1") != std::string::npos &&
            gstr(m, "e_sp_key").find("unknown field 'speed'") != std::string::npos &&
            gstr(m, "e_sp_lvl").find("0..98") != std::string::npos,
        "spawn_shot: bad requests raise");
  CHECK(gstr(m, "e_keep").find("boolean") != std::string::npos && gstr(m, "e_place").find("at most 2e9") != std::string::npos,
        "shot_keep / shot_place: bad arguments raise");
  CHECK(!ts()->spawning && ts()->shot_thinking == 0, "D2: the worker's marks are cleared after the think");
  CHECK(isnil("timer_fired") || boolean("timer_fired") == 0, "enemy_shot: refused from a timer");
  {
    GameScope scope(&g_ctx_tag, g_fake_base);
    for (int i = 0; i < 4; i++) ev_frame_mark();
  }
  CHECK(isnil("timer_spawn") || boolean("timer_spawn") == 0, "spawn_shot: refused from a timer");
  // another mod's shot, or a shot no mod declared: no fields, no writes
  g_s[0].decl = -1;
  {
    GameScope scope(&g_ctx_tag, g_fake_base);
    ev_shot_think(g_s[0].guest, 1, 0.02);
  }
  CHECK(isnil("sx") && boolean("smoved") == 0 && g_s[0].moves == 2, "shot: not a declared shot: nil fields, no move");
  g_s[0].decl = 1;
  m->mod.off.store(true);
  {
    GameScope scope(&g_ctx_tag, g_fake_base);
    CHECK(!ev_shot_think(g_s[0].guest, 1, 0.02), "shot_think: an off mod's handlers don't run");
  }
  m->mod.off.store(false);
  ev_stage_end();
  g_game.enemy_decl = nullptr;
  g_game.enemy_field = nullptr;
  g_game.enemy_op = nullptr;
  g_game.enemy_shot = nullptr;
  g_game.shot_decl = nullptr;
  g_game.shot_field = nullptr;
  g_game.shot_op = nullptr;
  g_game.spawn_shot = nullptr;
}
