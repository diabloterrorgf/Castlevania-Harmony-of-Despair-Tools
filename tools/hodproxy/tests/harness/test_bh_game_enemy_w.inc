// Lua/WASM parity stage 3 (user 2026-12-03), included by test_bh_game.cpp after the enemy suites (their mocks): a
// WASM mod's own enemy and shot. think, dying and shot_think reach WASM handlers (every declaration of the mod;
// decl_id names it), and the enemy and shot calls work as the Lua ones (wasm_test/enemyw.c).
static int32_t ew_call(LoadedMod* m, const char* fn, bool* ok = nullptr) {
  IM3Function f = nullptr;
  WasmCallResult r = wm_call(m->wasm[0], fn, 0, nullptr, kWasmHandlerUnits, 200, &f);
  if (ok) *ok = r == WCALL_OK;
  if (r != WCALL_OK) return INT32_MIN;
  int32_t v = 0;
  const void* rv[1] = {&v};
  if (m3_GetRetCount(f) == 1) wm_get_results(m->wasm[0], f, 1, rv);
  return v;
}
static void test_enemies_wasm() {
  g_game.enemy_decl = &mock_enemy_decl;
  g_game.enemy_field = &mock_enemy_field;
  g_game.enemy_op = &mock_enemy_op;
  g_game.enemy_shot = &mock_enemy_shot;
  g_game.shot_decl = &mock_shot_decl;
  g_game.shot_field = &mock_shot_field;
  g_game.shot_op = &mock_shot_op;
  g_game.spawn_shot = &mock_spawn_shot;
  std::string d = mod_dir("enw1");
  write_text(d + "\\behaviour.txt",
             "api 1\nwasm main\nenemy cerbs 87900000 instead\noption cerbs template legion\npreload cerbs 11 7\n"
             "shot beam 87A00000 instead\noption beam template legion_body\n");
  std::string wasm = read_text("out/enemyw.wasm");
  CHECK(wasm.size() > 8, "enemy wasm: the module was built");
  write_text(d + "\\main.wasm", wasm);
  g_log.clear();
  CHECK(run("enw1") == 1, "enemy wasm: the mod loads (on think, dying, shot_think)");
  LoadedMod* m = find("enw1");
  if (!m || m->mod.off.load() || !m->nwasm || g_nenemy_decls != 2) {
    printf("%s", g_log.c_str());
    return;
  }
  g_e[0] = {0x40001000, 0, {}, 0, 0, 0, 0};    // Cerberus (decl 0)
  g_e[1] = {0x40003000, -1, {}, 0, 0, 0, 0};
  g_e[2] = {0x40004000, -1, {}, 0, 0, 0, 0};
  double f0[EF_COUNT] = {300, 400, 0, 0, 1, 50, 60, 1, 90, 210, 0};
  for (auto& e : g_e) memcpy(e.f, f0, sizeof f0);
  g_s[0] = {0x50001000, 1, {11, 12, 3, 4, 0x123456, (double)g_e[0].guest}, 0, 0, 0, 0};   // a beam piece (owner Cerberus)
  g_s[1] = {0x50002000, -1, {}, 0, 0, 0, 0};
  g_shot_reqs.clear();
  g_spawns.clear();
  uint64_t eh = 0;
  {
    GameScope scope(&g_ctx_tag, g_fake_base);
    ev_stage_enter(); ev_stage_start();
    CHECK(ev_enemy_think(g_e[0].guest, 0, 1.0 / 60), "think: the WASM handler ran");
    eh = obj_get(g_e[0].guest, K_ENEMY);
  }
  CHECK(ew_call(m, "g_th_n") == 1 && ew_call(m, "g_th_e") == wasm_handle(eh), "think(e, dt): the enemy's handle");
  CHECK(ew_call(m, "g_th_len") == 5 && ew_call(m, "g_th_id0") == 'c', "decl_id(e): \"cerbs\"");
  CHECK(ew_call(m, "g_th_x") == 300, "get_num(e, x) inside think");
  CHECK(ew_call(m, "g_th_moved") == 1 && g_e[0].moves == 1 && g_e[0].mvx == 30 && g_e[0].mvy == -5,
        "enemy_move(e, 30, -5)");
  CHECK(ew_call(m, "g_th_shot") == 1 && ew_call(m, "g_th_shot_xy") == 1 && g_shot_reqs.size() == 2, "enemy_shot: two requests");
  if (g_shot_reqs.size() == 2) {
    const EnemyShotReq& q = g_shot_reqs[0].r;
    CHECK(q.category == 11 && q.id == 7 && q.x == 300 && q.y == 400 && q.power == 1 && q.attributes == 0x40000000u &&
              q.marker == 0,
          "enemy_shot: NaN x, y are the enemy's position");
    const EnemyShotReq& r = g_shot_reqs[1].r;
    CHECK(r.x == 10 && r.y == -20.5 && r.power == 2 && r.attributes == 0x40004042u && r.marker == 0x123456u,
          "enemy_shot: given x, y, power, attributes, marker");
  }
  CHECK(!ev_enemy_think(g_e[0].guest, 9, 0.02) && !ev_enemy_think(g_e[0].guest, -1, 0.02),
        "think: no declaration: no run");
  // dying: the WASM answer (ticks | beside)
  {
    GameScope scope(&g_ctx_tag, g_fake_base);
    bool beside = false;
    CHECK(ev_enemy_dying(g_e[0].guest, 0, &beside) == 45 && beside && ew_call(m, "g_dy_n") == 1,
          "dying(e) -> 45 | 0x10000: 45 ticks, the template beside");
  }
  // shot_think: the shot calls, its owner, a spawned shot
  {
    GameScope scope(&g_ctx_tag, g_fake_base);
    CHECK(ev_shot_think(g_s[0].guest, 1, 0.02), "shot_think: the WASM handler ran");
    CHECK(!ev_shot_think(g_s[0].guest, 0, 0.02), "shot_think: an enemy's declaration: no run");
  }
  CHECK(ew_call(m, "g_st_n") == 1 && ew_call(m, "g_st_len") == 4 && ew_call(m, "g_st_id0") == 'b', "decl_id(s): \"beam\"");
  CHECK(ew_call(m, "g_st_moved") == 1 && g_s[0].moves == 1 && g_s[0].mvx == 3 && g_s[0].mvy == 4, "shot_move(s, 3, 4)");
  CHECK(ew_call(m, "g_st_placed") == 1 && g_s[0].places == 1 && g_s[0].px == 5 && g_s[0].py == 6, "shot_place(s, 5, 6)");
  CHECK(ew_call(m, "g_st_kept") == 1 && g_s[0].keep == 1, "shot_keep(s, 1)");
  CHECK(ew_call(m, "g_st_owner") == wasm_handle(eh), "shot_owner(s): Cerberus's handle");
  CHECK(ew_call(m, "g_st_spawn") != 0 && g_spawns.size() == 1 && g_spawns[0].from == g_s[0].guest &&
            g_spawns[0].r.kind == 11 && g_spawns[0].r.id == 5 && g_spawns[0].r.x == 11 && g_spawns[0].r.y == 12 &&
            g_spawns[0].thinking,
        "spawn_shot(s, 11, 5, NaN, NaN, 0, -1): the shot's place, from its own shot_think");
  CHECK(ew_call(m, "g_st_ended") == 1 && g_s[0].ends == 1, "shot_end(s, 1)");
  // outside the enemy's own think; kill; a refused request traps
  {
    GameScope scope(&g_ctx_tag, g_fake_base);
    size_t before = g_shot_reqs.size();
    CHECK(ew_call(m, "late_shot") == 0 && g_shot_reqs.size() == before, "enemy_shot outside its think: 0, nothing queued");
    CHECK(ew_call(m, "kill") == 1 && g_e[0].kills == 1, "enemy_kill(e)");
    bool ok = true;
    ew_call(m, "bad_cat", &ok);
    CHECK(!ok && m->mod.off.load() && has("category must be 0..11"), "enemy_shot with category 12 traps, the mod off");
  }
  ev_stage_end();
}

// The in-game proof's WASM enemy (tools/hodproxy/behaviour/proof/proof-wasm-parity/wasm-enemy, run by
// tools/make_test_wasm_enemy_mod.py's zz-wasm-enemy): its main.wasm with the behaviour.txt the Mod Loader writes for it.
static void test_wasm_enemy_proof() {
  std::string d = mod_dir("zz-wasm-enemy");
  write_text(d + "\\behaviour.txt",
             "api 1\nwasm main\nenemy wbat 86C00000 instead\noption wbat template bat\npreload wbat 11 16466\n"
             "shot wball 86D00000 beside\noption wball template legion_body\n");
  std::string wasm = read_text("..\\..\\..\\..\\tools\\hodproxy\\behaviour\\proof\\proof-wasm-parity\\wasm-enemy\\main.wasm");
  CHECK(wasm.size() > 8, "wasm-enemy proof: main.wasm read (proof-wasm-parity\\build.cmd)");
  write_text(d + "\\main.wasm", wasm);
  g_log.clear();
  CHECK(run("zz-wasm-enemy") == 1, "wasm-enemy proof: the mod loads");
  LoadedMod* m = find("zz-wasm-enemy");
  if (!m || m->mod.off.load() || !m->nwasm || g_nenemy_decls != 2) {
    printf("%s", g_log.c_str());
    return;
  }
  CHECK(has("wasm-enemy: loaded, handlers registered=1"), "wasm-enemy proof: think, dying, shot_think registered");
  g_e[0] = {0x40001000, 0, {}, 0, 0, 0, 0};   // a wbat (decl 0)
  g_e[1] = {0x40003000, -1, {}, 0, 0, 0, 0};
  g_e[2] = {0x40004000, -1, {}, 0, 0, 0, 0};
  double f0[EF_COUNT] = {300, 400, 0, 0, 1, 10, 10, 1, 90, 210, 0};
  for (auto& e : g_e) memcpy(e.f, f0, sizeof f0);
  g_s[0] = {0x50001000, 1, {300, 400, 3, 4, 0, (double)g_e[0].guest}, 0, 0, 0, 0};   // a wball (decl 1), the bat's
  g_s[1] = {0x50002000, -1, {}, 0, 0, 0, 0};
  g_shot_reqs.clear();
  {
    GameScope scope(&g_ctx_tag, g_fake_base);
    ev_stage_enter(); ev_stage_start();
    bool all = true;
    for (int i = 0; i < 200; i++) all = ev_enemy_think(g_e[0].guest, 0, 1.0 / 60) && all;
    CHECK(all, "wasm-enemy proof: 200 thinks ran");
  }
  CHECK(ew_call(m, "g_think") == 200 && ew_call(m, "g_other") == 0, "wasm-enemy proof: think counted, decl_id wbat");
  CHECK(ew_call(m, "g_moved") == 200 && g_e[0].moves == 200 && g_e[0].mvx == 40 && g_e[0].mvy == 0,
        "wasm-enemy proof: enemy_move each think (frame 200: the sway right, at home's height)");
  CHECK(has("wasm-enemy: think decl_id=wbat kind=2 x=300 y=400 hp=10"), "wasm-enemy proof: the think line");
  CHECK(has("wasm-enemy: enemy_move 40,0 -> 1"), "wasm-enemy proof: the enemy_move line");
  CHECK(ew_call(m, "g_fired") == 1 && ew_call(m, "g_refused") == 0 && g_shot_reqs.size() == 1,
        "wasm-enemy proof: one shot at frame 180");
  if (g_shot_reqs.size() == 1) {
    const EnemyShotReq& q = g_shot_reqs[0].r;
    CHECK(q.category == 11 && q.id == 0x4052 && q.x == 300 && q.y == 400 && q.power == 0.6 &&
              q.attributes == 0x40000042u && q.marker == 0,
          "wasm-enemy proof: enemy_shot(0x4052, 11) at the bat");
  }
  CHECK(has("wasm-enemy: enemy_shot id=16466 -> 1 fired=1 refused=0"), "wasm-enemy proof: the enemy_shot line");
  {
    GameScope scope(&g_ctx_tag, g_fake_base);
    bool all = true;
    for (int i = 0; i < 240; i++) all = ev_shot_think(g_s[0].guest, 1, 1.0 / 60) && all;
    CHECK(all, "wasm-enemy proof: 240 shot_thinks ran");
  }
  CHECK(ew_call(m, "g_shot_think") == 240 && ew_call(m, "g_owned") == 1, "wasm-enemy proof: shot_think, owner the bat");
  CHECK(has("wasm-enemy: shot_think decl_id=wball kind=4 owner_kind=2 owned=1"), "wasm-enemy proof: the shot_think line");
  CHECK(ew_call(m, "g_ended") == 1 && g_s[0].ends == 1 && has("wasm-enemy: shot_end after 4 s -> 1 ended=1"),
        "wasm-enemy proof: shot_end after 240 frames");
  {
    GameScope scope(&g_ctx_tag, g_fake_base);
    bool beside = true;
    CHECK(ev_enemy_dying(g_e[0].guest, 0, &beside) == 0 && !beside && ew_call(m, "g_dying") == 1,
          "wasm-enemy proof: dying ran, answer -1 (the template's own death)");
  }
  CHECK(has("wasm-enemy: dying decl_id=wbat kind=2 answer=-1"), "wasm-enemy proof: the dying line");
  CHECK(!m->mod.off.load() && !has("wasm trap"), "wasm-enemy proof: no trap, the mod stays on");
  ev_stage_end();
}
