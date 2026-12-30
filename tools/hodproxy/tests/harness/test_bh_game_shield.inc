// The Shield Rod's engine parts (docs/research/behaviour_api/SHIELD_ROD_BEHAVIOUR_PLAN.md), included by test_bh_game.cpp
// after test_bh_game_draw.inc (its collect()). Part A: the guard / held / int fields, hod.players, spend_mp,
// restore_mp, floor_push, wall, stage_size; part D: atk modifiers' weapon; part E: the draw pivot.

static const char kShieldALua[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "" or tostring(e) end
S = hod.sprite("data/opd/weapon/ar/p_arsh04.opd")
step = 0
hod.on("after_update", function(p, dt)
  if p.index == 1 then
    r_guard, r_held = p.guard, p.held
    r_int = p.int
    return
  end
  P0 = p
  if step == 1 then
    guard, held, int = p.guard, p.held, p.int
    local list = hod.players()
    n_players = #list
    same0 = list[1] == p
    mp0 = p.mp
    spent = hod.spend_mp(p, 20)
    mp1 = p.mp
    spent_big = hod.spend_mp(p, 1000)
    mp2 = p.mp
    restored = hod.restore_mp(p, 3)
    fp = hod.floor_push(10.5, 20.9)
    wl_no, wl_yes = hod.wall(5, 6), hod.wall(150, 6)
    sw, sh = hod.stage_size()
    cx0, cy0, cx1, cy1 = hod.camera()
    e_mp = err(function() hod.spend_mp(p, 0) end)
    e_rmp = err(function() hod.restore_mp(p, 2e6) end)
    e_xy = err(function() hod.floor_push(0 / 0, 1) end)
    atk_rod = hod.modifier{stat = "atk", player = p, add = 5, weapon = 160}
    atk_all = hod.modifier{stat = "atk", player = p, add = 1}
    e_wpn = err(function() hod.modifier{stat = "str", player = p, add = 1, weapon = 3} end)
    e_wpn2 = err(function() hod.modifier{stat = "atk", player = p, add = 1, weapon = 70000} end)
    drew = hod.draw(S, 2, 10, 20, {pivot_x = 3, pivot_y = -4})
    e_piv = err(function() hod.draw(S, 2, 10, 20, {pivot_x = 1.5}) end)
    e_piv2 = err(function() hod.draw(S, 2, 10, 20, {pivot_y = 5000}) end)
  elseif step == 3 then
    fp_none, wl_none, sw_none = hod.floor_push(1, 1), hod.wall(1, 1), hod.stage_size()
    cam_none = hod.camera()
  end
end)
hod.on("frame", function(p)
  if step == 2 and P0 then spent_outside = hod.spend_mp(P0, 1) end
end)
)";

static void test_shield_a() {
  players_reset();
  g_stage = true;
  std::string d = mod_dir("shielda");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", kShieldALua);
  CHECK(run("shielda") == 1, "shield A: the mod loads");
  LoadedMod* m = find("shielda");
  if (!m || !m->lua) return;
  lua_State* L = m->lua->L;
  sprite_set_state(0, true, 16);
  sprite_set_ready(0, true);
  ev_stage_enter(); ev_stage_start();
  frame();   // (the players' handles)
  g_p[0].guard = 1, g_p[0].held = 0x60, g_p[1].guard = 0, g_p[1].held = 0x20;
  g_calls.clear();
  luaL_dostring(L, "step = 1");
  frame();
  auto num = [&](const char* n) {
    lua_getglobal(L, n);
    double v = lua_isnil(L, -1) ? -12345 : lua_tonumber(L, -1);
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
  CHECK(num("guard") == 1 && num("held") == 0x60, "fields: guard and held of this machine's player");
  CHECK(num("r_guard") == 0 && num("r_held") == 0, "fields: a remote copy's guard; its held is 0");
  CHECK(num("int") == 7 && num("r_int") == 9 && count(GF_INT_TOTAL) >= 2, "fields: int by the game's INT getter");
  CHECK(num("n_players") == 2 && boolean("same0") == 1, "players: the stage's players as the engine's handles");
  CHECK(boolean("spent") == 1 && num("mp0") == 50 && num("mp1") == 30, "spend_mp: MP -= mp now in its own update");
  CHECK(boolean("spent_big") == 0 && num("mp2") == 30, "spend_mp: false without the MP, nothing spent");
  CHECK(boolean("restored") == 1, "restore_mp: queued");
  CHECK(num("fp") == -7 && boolean("wl_no") == 0 && boolean("wl_yes") == 1, "floor_push / wall: the game's probes");
  bool fargs = false;
  for (auto& c : g_calls)
    if (c.fn == GF_FLOOR_PUSH) fargs = c.n == 4 && (int32_t)c.a[0] == 10 && (int32_t)c.a[1] == 20 && c.ctx == &g_ctx_tag;
  CHECK(fargs, "floor_push: (x, y) floored to the game's ints, with the scope's context");
  CHECK(num("sw") == 1024 && num("sh") == 768, "stage_size: w, h");
  CHECK(num("cx0") == 100 && num("cy0") == 50 && num("cx1") == 740 && num("cy1") == 410, "camera: x0, y0, x1, y1");
  CHECK(gstr(m, "e_mp").find("mp must be") != std::string::npos && gstr(m, "e_rmp").find("mp must be") != std::string::npos,
        "spend_mp / restore_mp: their ranges");
  CHECK(gstr(m, "e_xy").find("x and y must be numbers") != std::string::npos, "floor_push: NaN raises");
  // restore_mp at the drain (the end of player 0's update), through the hearts gain
  luaL_dostring(L, "step = 2");
  frame();
  bool hargs = false;
  for (auto& c : g_calls)
    if (c.fn == GF_HEARTS) hargs = c.n == 4 && c.a[0] == 0x1000 && c.a[1] == 0 && c.a[2] == 0 && c.a[3] == 1 && c.f1 == 3;
  CHECK(hargs && g_p[0].mp == 33, "restore_mp: the hearts gain (player, 0, 0, 1; f1 = mp) at the drain");
  CHECK(boolean("spent_outside") == 0 && g_p[0].mp == 33, "spend_mp: false outside the player's own update");
  // part D: atk modifiers' weapon
  uint64_t h0 = obj_find(0x1000);
  double v = 10;
  CHECK(ev_modifiers(MS_ATK, h0, -1, &v, 160) && v == 16, "atk weapon: the rod's weapon gets both modifiers");
  v = 10;
  CHECK(ev_modifiers(MS_ATK, h0, -1, &v, 3) && v == 11, "atk weapon: another weapon only the weapon-less one");
  v = 10;
  CHECK(ev_modifiers(MS_ATK, h0, -1, &v) && v == 11, "atk weapon: no weapon known: only the weapon-less one");
  CHECK(gstr(m, "e_wpn").find("weapon is for atk only") != std::string::npos &&
            gstr(m, "e_wpn2").find("weapon") != std::string::npos,
        "atk weapon: atk only, 0-65535");
  // part E: the pivot
  CHECK(boolean("drew") == 1, "pivot: the draw is queued");
  CHECK(gstr(m, "e_piv").find("pivot_x") != std::string::npos && gstr(m, "e_piv2").find("pivot_y") != std::string::npos,
        "pivot: whole numbers -4096..4096");
  // (the list drawn this frame: step 2 drew nothing, so redraw at step 1 and collect at once)
  luaL_dostring(L, "step = 1");
  frame();
  collect(0);
  bool piv = false;
  for (auto& x : g_drawn) piv = piv || (x.c.kind == 0 && x.c.frame == 2 && x.c.pivot_x == 3 && x.c.pivot_y == -4);
  CHECK(piv, "pivot: pivot_x / pivot_y in the queued draw");
  // no stage: the probes answer nil
  g_stage = false;
  luaL_dostring(L, "step = 3");
  frame();
  CHECK(isnil("fp_none") && isnil("wl_none") && isnil("sw_none") && isnil("cam_none"), "probes: nil without a stage");
  g_stage = true;
  CHECK(!m->mod.off.load(), "shield A: the mod is still on");
  if (g_fail) printf("%s", g_log.c_str());
  ev_stage_end();
}

// --- part C: hod.sound / hod.sound_bank ----------------------------------------------------------------------------------
static std::vector<std::string> g_cues;
static int mock_sound(void* ctx, uint8_t* base, const char* cue, double x, double y) {
  if (base != g_fake_base) return -1;
  if (ts()->game_ctx) g_open_during_call++;
  char t[128];
  snprintf(t, sizeof t, "%s@%g,%g", cue, x, y);
  g_cues.push_back(t);
  return strncmp(cue, "SE_MISSING", 10) ? 1 : 0;
}
// parts G and H's bridge: strikes recorded (g_strike_made colliders each, 0 = the game made none), the guard box
// and the nearest enemy answered from these values
static std::vector<StrikeReq> g_strikes_made;
static int g_strike_made = 1;
static int mock_strike(void* ctx, uint8_t* base, const StrikeReq& r) {
  if (base != g_fake_base) return 0;
  if (ts()->game_ctx) g_open_during_call++;
  g_strikes_made.push_back(r);
  return g_strike_made;
}
static bool g_guard_ok = false;
static double g_guard[4] = {90, 150, 130, 210};
static bool mock_guard_box(uint8_t* base, uint32_t player, double out[4]) {
  if (base != g_fake_base || !g_guard_ok || !fake(player)) return false;
  memcpy(out, g_guard, sizeof g_guard);
  return true;
}
static uint32_t g_near_enemy = 0;   // (0: none)
static double g_near_xy[2] = {400, 180};
static bool mock_nearest_enemy(uint8_t* base, double x, double y, double r, uint32_t* enemy, double* ex, double* ey) {
  if (base != g_fake_base || !g_near_enemy) return false;
  double dx = g_near_xy[0] - x, dy = g_near_xy[1] - y;
  if (dx * dx + dy * dy > r * r) return false;
  *enemy = g_near_enemy, *ex = g_near_xy[0], *ey = g_near_xy[1];
  return true;
}

static const char kShieldCLua[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "ok" or tostring(e):gsub("^.-hod%.", "hod.") end
b1 = hod.sound_bank("data/sound/SE_SHIELDROD.xsb", "data/sound/SE_SHIELDROD.xwb")
b2 = hod.sound_bank("data/sound/SE_SHIELDROD.xsb", "data/sound/SE_SHIELDROD.xwb")
e_b1 = err(function() hod.sound_bank("sound/SE_X.xsb", "data/sound/SE_X.xwb") end)
e_b2 = err(function() hod.sound_bank("data/sound/SE_X.xwb", "data/sound/SE_X.xsb") end)
e_b3 = err(function() hod.sound_bank("data/sound/../X.xsb", "data/sound/X.xwb") end)
hod.sound_bank("data/sound/A.xsb", "data/sound/A.xwb")
hod.sound_bank("data/sound/B.xsb", "data/sound/B.xwb")
e_b4 = err(function() hod.sound_bank("data/sound/C.xsb", "data/sound/C.xwb") end)
at_load = hod.sound("SE_SR_064B", 1, 2)
step = 0
hod.on("after_update", function(p)
  if p.index ~= 0 then return end
  if step == 1 then
    s1 = hod.sound("SE_SR_064B", 10.7, -20.2)
    s2 = hod.sound("SE_MISSING_1", 0, 0)
    e_c1 = err(function() hod.sound("SE SR", 0, 0) end)
    e_c2 = err(function() hod.sound(string.rep("A", 64), 0, 0) end)
    e_c3 = err(function() hod.sound("A", "x", 0) end)
    e_late = err(function() hod.sound_bank("data/sound/D.xsb", "data/sound/D.xwb") end)
    n_ok = 0
    for i = 1, 20 do if hod.sound("SE_SR_0001", 0, 0) then n_ok = n_ok + 1 end end
  elseif step == 2 then
    s_next = hod.sound("SE_SR_0002", 0, 0)
  end
end)
)";
static void test_shield_c() {
  players_reset();
  g_nbanks.store(0);
  std::string d = mod_dir("shieldc");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", kShieldCLua);
  CHECK(run("shieldc") == 1, "shield C: the mod loads");
  LoadedMod* m = find("shieldc");
  if (!m || !m->lua) return (void)printf("%s", g_log.c_str());
  auto gb = [&](const char* n) {
    lua_getglobal(m->lua->L, n);
    bool v = lua_toboolean(m->lua->L, -1);
    lua_pop(m->lua->L, 1);
    return v;
  };
  auto gi = [&](const char* n) {
    lua_getglobal(m->lua->L, n);
    lua_Integer v = lua_tointeger(m->lua->L, -1);
    lua_pop(m->lua->L, 1);
    return v;
  };
  CHECK(gb("b1") && gb("b2") && g_nbanks.load() == 4 && !strcmp(g_banks[0].xsb, "D:\\data\\sound\\SE_SHIELDROD.xsb") &&
            !strcmp(g_banks[0].xwb, "D:\\data\\sound\\SE_SHIELDROD.xwb"),
        "shield C: banks registered as game paths, the same one once");
  std::string pathmsg = "hod.sound_bank: the paths must be data/sound/<name>.xsb and data/sound/<name>.xwb ([A-Za-z0-9_], 1-40)";
  CHECK(gstr(m, "e_b1") == pathmsg && gstr(m, "e_b2") == pathmsg && gstr(m, "e_b3") == pathmsg,
        "shield C: bad bank paths raise");
  CHECK(gstr(m, "e_b4") == "ok" && g_nbanks.load() == 4 && m->mod.nbanks == 5, "shield C: a 5th hod.sound_bank of one mod (no count per mod)");
  {   // (T-recomp-fork-nolimit-script-tables d: 100 mods with 5 banks each, no count in all; 16 and 4 a mod before)
    static Mod fake[100];
    int ok = 0, before = g_nbanks.load();
    for (int i = 0; i < 100; i++) {
      fake[i].loading = true;
      for (int k = 0; k < 5; k++) {
        char x[64], w[64];
        snprintf(x, sizeof x, "data/sound/M%03d_%d.xsb", i, k), snprintf(w, sizeof w, "data/sound/M%03d_%d.xwb", i, k);
        const char* why = nullptr;
        ok += sound_bank_add(fake[i], x, strlen(x), w, strlen(w), &why);
      }
    }
    CHECK(ok == 500 && g_nbanks.load() == before + 500 && !strcmp(g_banks[before + 499].xsb, "D:\\data\\sound\\M099_4.xsb"),
          "shield C: 100 mods with 5 sound banks each all registered");
    g_nbanks.store(before);
  }
  {   // (review 1 of d: 5,000 banks keep their order and are found; the same paths again are the same bank, found by
      // one look (sound_bank_add walked every bank before: about 12.5 million compares for these 5,000 x 2 calls))
    static Mod many;
    many.loading = true;
    const int N = 5000, before = g_nbanks.load();
    int ok = 0, again = 0;
    char x[64], w[64];
    const char* why = nullptr;
    LARGE_INTEGER f, t0, t1, t2;
    QueryPerformanceFrequency(&f), QueryPerformanceCounter(&t0);
    for (int i = 0; i < N; i++) {
      snprintf(x, sizeof x, "data/sound/P%04d.xsb", i), snprintf(w, sizeof w, "data/sound/P%04d.xwb", i);
      ok += sound_bank_add(many, x, strlen(x), w, strlen(w), &why);
    }
    QueryPerformanceCounter(&t1);
    for (int i = N - 1; i >= 0; i--) {
      snprintf(x, sizeof x, "data/sound/P%04d.xsb", i), snprintf(w, sizeof w, "data/sound/P%04d.xwb", i);
      again += sound_bank_add(many, x, strlen(x), w, strlen(w), &why);
    }
    QueryPerformanceCounter(&t2);
    bool order = g_nbanks.load() == before + N;
    for (int i = 0; order && i < N; i++) {
      snprintf(x, sizeof x, "D:\\data\\sound\\P%04d.xsb", i);
      order = !strcmp(g_banks[before + i].xsb, x);
    }
    CHECK(ok == N && order, "shield C: 5,000 banks registered in their order");
    CHECK(again == N && g_nbanks.load() == before + N && many.nbanks == 2 * N, "shield C: the same 5,000 again: no new bank");
    snprintf(x, sizeof x, "data/sound/P%04d.xsb", 4321), snprintf(w, sizeof w, "data/sound/P%04d.xwb", 4321);
    const char* w2 = "data/sound/P4322.xwb";
    CHECK(sound_bank_add(many, x, strlen(x), w2, strlen(w2), &why) && g_nbanks.load() == before + N + 1,
          "shield C: the same xsb with another xwb is another bank");
    CHECK(sound_bank_select(x, strlen(x), w, strlen(w), false) == before + 4321 &&
              sound_bank_select(x, strlen(x), w2, strlen(w2), false) == before + N,
          "shield C: a select voice's bank found among 5,000");
    printf("shield C: 5,000 banks added in %.0f us, the same again in %.0f us\n",
           (t1.QuadPart - t0.QuadPart) * 1e6 / f.QuadPart, (t2.QuadPart - t1.QuadPart) * 1e6 / f.QuadPart);
    g_nbanks.store(before);
    many.loading = false;
  }
  CHECK(!gb("at_load"), "shield C: no sound at load (no game scope)");
  g_cues.clear();
  ev_stage_enter(); ev_stage_start();
  lua_pushinteger(m->lua->L, 1);
  lua_setglobal(m->lua->L, "step");
  frame();
  CHECK(gb("s1") && !gb("s2"), "shield C: a loaded cue plays (true), a missing one false");
  CHECK(!g_cues.empty() && g_cues[0] == "SE_SR_064B@10.7,-20.2", "shield C: the cue and position reach the game");
  CHECK(gstr(m, "e_c1") == "hod.sound: the cue must be [A-Za-z0-9_], 1-63 characters" &&
            gstr(m, "e_c2") == gstr(m, "e_c1") && gstr(m, "e_c3") == "hod.sound: x and y must be numbers",
        "shield C: bad cues and positions raise");
  CHECK(gstr(m, "e_late") == "hod.sound_bank: only while the mod loads", "shield C: banks only at load");
#ifdef HOD_FORK_HOST
  CHECK(gi("n_ok") == 20 && g_cues.size() == 22, "shield C: more than 16 cues a frame (the time for sounds is the bound)");
#else
  CHECK(gi("n_ok") == 14 && g_cues.size() == 16, "shield C: 16 cues per frame per mod");
#endif
  lua_pushinteger(m->lua->L, 2);
  lua_setglobal(m->lua->L, "step");
  frame();
  CHECK(gb("s_next"), "shield C: the next frame plays again");
  CHECK(!m->mod.off.load(), "shield C: still on");
  ev_stage_end();
  g_nbanks.store(0);
  // (review 1 of d) each hod.sound_bank costs kSoundBankCost of the entry's budget: a mod that names banks in a loop
  // at load fails at the load budget after about kLoadBudget / kSoundBankCost of them (before: tens of thousands)
  std::string f = mod_dir("sbflood");
  write_text(f + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(f + "\\main.lua",
             "for i = 1, 1000000 do hod.sound_bank(\"data/sound/F\" .. i .. \".xsb\", \"data/sound/F\" .. i .. \".xwb\") end\n");
  const int made = run("sbflood"), banks = g_nbanks.load();
  CHECK(made == 0 && banks > 0 && banks <= kLoadBudget / kSoundBankCost + 1,
        "shield C: hod.sound_bank in a loop at load: the mod fails at its load budget, the banks cost it");
  printf("shield C: a flood of hod.sound_bank at load: %d banks before the budget ran out\n", banks);
  g_nbanks.store(0);
}

#ifdef HOD_FORK_HOST   // (OpenHoD: a message is no game call, has no count a second and takes any value)
static int g_net_out;   // the messages for the other PCs
static uint32_t g_net_out_tag;
#endif
// --- parts F, G, H: hod.net, hod.strike / strike_touched, hod.guard_box, hod.nearest_enemy --------------------------------
// Mod shieldf sends and receives; shieldf2 (another id) listens to the same names; shieldg strikes and probes.
static const char kShieldFLua[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "ok" or tostring(e) end
pings, others, ping2 = {}, 0, 0
e_on = err(function() hod.on("net:ping", function() end) end)
e_on2 = err(function() hod.on("net:", function() end) end)
e_nm = err(function() hod.net.on("Bad Name", function() end) end)
e_fn = err(function() hod.net.on("fine", 5) end)
hod.net.on("ping", function(s, v, ...)
  pings[#pings + 1] = {s = s, v = v, loc = s.is_local, idx = s.index, n = select("#", ...)}
end)
hod.net.on("ping", function(s, v) ping2 = ping2 + 1 end)
hod.net.on("other", function() others = others + 1 end)
step = 0
hod.on("frame", function()
  if step == 1 and P0 then s_outside = hod.net.send(P0, "ping", 1) end
end)
hod.on("after_update", function(p)
  if p.index == 1 then
    P1 = p
    if step == 2 then s_remote = hod.net.send(p, "ping", 1) end
    return
  end
  P0 = p
  if step == 2 then
    r1 = hod.net.send(p, "ping", 123)
    r2 = hod.net.send(p, "pong", 5)
    r3 = hod.net.send(p, "ping", 65535)
    r4 = hod.net.send(p, "ping", 0)
    r5 = hod.net.send(p, "ping", 9)
    s_other = hod.net.send(P1, "ping", 1)
    e_n1 = err(function() hod.net.send(p, "Bad", 1) end)
    e_n2 = err(function() hod.net.send(p, "", 1) end)
    e_n3 = err(function() hod.net.send(p, string.rep("a", 41), 1) end)
    e_n4 = err(function() hod.net.send(p, "a b", 1) end)
    e_v1 = err(function() hod.net.send(p, "ping", -1) end)
    e_v2 = err(function() hod.net.send(p, "ping", 65536) end)
    e_v3 = err(function() hod.net.send(p, "ping", 1.5) end)
    e_v4 = err(function() hod.net.send(p, "ping", {}) end)
    e_p = err(function() hod.net.send(5, "ping", 1) end)
  elseif step == 4 then
    r_again = hod.net.send(p, "ping", 77)
  end
end)
)";
static const char kShieldF2Lua[] = R"(
got = {}
hod.net.on("ping", function(s, v) got[#got + 1] = v end)
step = 0
hod.on("after_update", function(p)
  if p.index == 0 and step == 1 then sent2 = hod.net.send(p, "ping", 42) end
end)
)";
static const char kShieldGLua[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "ok" or tostring(e) end
step = 0
HS, HITS = {}, {}
hod.on("hit", function(...)
  local a = {...}
  HITS[#HITS + 1] = {n = select("#", ...), att = a[1], tgt = a[2], hp = a[3], bits = a[4], st = a[5]}
end)
hod.on("after_update", function(p)
  if p.index == 1 then
    P1 = p
    if step == 2 then r_strike = hod.strike{owner = p, x = 1, y = 2, hw = 3, hh = 4, power = 5} end
    if step == 9 then r_ally = hod.strike{owner = p, x = 1, y = 2, hw = 3, hh = 4, power = -6, team = "ally"} end
    return
  end
  P0 = p
  if step == 1 then
    h1 = hod.strike{owner = p, x = 100.5, y = 200, hw = 30.2, hh = 10, power = 12.5, elements = 0x20,
                    ["repeat"] = 0.5, key = 2, life = 0.2, regions = true}
    h2 = hod.strike{owner = p, x = 1, y = 2, hw = 3, hh = 4, power = 5}
    t0_1, t0_2 = hod.strike_touched(h1), hod.strike_touched(h2)
    s_remote_owner = hod.strike{owner = P1, x = 1, y = 2, hw = 3, hh = 4, power = 5}
    local function bad(extra, drop)
      local t = {owner = p, x = 1, y = 2, hw = 3, hh = 4, power = 5}
      if drop then t[drop] = nil end
      for k, v in pairs(extra or {}) do t[k] = v end
      return err(function() hod.strike(t) end)
    end
    e_unknown = bad({speed = 3})
    e_owner = bad({owner = 5})
    e_nox = bad(nil, "x")
    e_xs = bad({x = "a"})
    e_hw0, e_hw1 = bad({hw = 0}), bad({hw = 5000})
    e_hh0 = bad({hh = 0})
    e_pw0, e_pw1, e_pw2 = bad({power = 0}), bad({power = -3}), bad({power = 2e6})
    e_rep0, e_rep1 = bad({["repeat"] = 3}), bad({["repeat"] = -1})
    e_life0, e_life1 = bad({life = 0.6}), bad({life = 0})
    e_key0, e_key1, e_key2 = bad({key = 128}), bad({key = 1.5}), bad({key = -1})
    e_el0, e_el1, e_el2 = bad({elements = 1}), bad({elements = 0x10000}), bad({elements = 1.5})
    e_tbl = err(function() hod.strike(5) end)
    t_other = hod.strike_touched(p)
    t_nil = hod.strike_touched(nil)
  elseif step == 3 then
    t1_1, t1_2 = hod.strike_touched(h1), hod.strike_touched(h2)
  elseif step == 4 then
    t_stale = hod.strike_touched(h1)
    s_none = hod.strike{owner = p, x = 1, y = 2, hw = 3, hh = 4, power = 5}
  elseif step == 5 then
    -- (257 a frame over 3 frames: one handler's 200k instruction budget holds about 700 strikes)
    n_live = n_live or 0
    last_nil = false
    for i = 1, 257 do
      local s = hod.strike{owner = p, x = i, y = 2, hw = 3, hh = 4, power = 5}
      if s then n_live = n_live + 1; HS[#HS + 1] = s else last_nil = true end
    end
  elseif step == 7 then
    gb_nil = hod.guard_box(p) == nil
    gb_n = select("#", hod.guard_box(p))
    ne_nil = hod.nearest_enemy(390, 180, 50) == nil
    e_gb = err(function() hod.guard_box(5) end)
    e_gb2 = err(function() hod.guard_box() end)
    e_r0 = err(function() hod.nearest_enemy(1, 2, 0) end)
    e_r1 = err(function() hod.nearest_enemy(1, 2, 2001) end)
    e_r2 = err(function() hod.nearest_enemy(1, 2, -5) end)
    e_r3 = err(function() hod.nearest_enemy(1, 2, "x") end)
    e_r4 = err(function() hod.nearest_enemy(0 / 0, 2, 10) end)
    e_r5 = err(function() hod.nearest_enemy(1, 2) end)
  elseif step == 8 then
    gl, gt, gr, gbm = hod.guard_box(p)
    gb_n2 = select("#", hod.guard_box(p))
    rl = hod.guard_box(P1)
    eh, ex, ey = hod.nearest_enemy(390, 180, 50)
    far_nil = hod.nearest_enemy(0, 0, 50) == nil
    big_ok = hod.nearest_enemy(0, 0, 2000) ~= nil
    same_enemy = eh ~= nil and eh == HITS[1].tgt
  elseif step == 9 then   -- G5: ally strikes (power < 0, team = "ally")
    a1 = hod.strike{owner = p, x = 10, y = 20, hw = 30, hh = 40, power = -25.5, team = "ally", regions = true}
    a_remote = hod.strike{owner = P1, x = 1, y = 2, hw = 3, hh = 4, power = -1, team = "ally"}
    a_player = hod.strike{owner = p, x = 1, y = 2, hw = 3, hh = 4, power = 5, team = "player"}
    a_premote = hod.strike{owner = P1, x = 1, y = 2, hw = 3, hh = 4, power = 5, team = "player"}
    local function bad(extra)
      local t = {owner = p, x = 1, y = 2, hw = 3, hh = 4, power = -5, team = "ally"}
      for k, v in pairs(extra) do t[k] = v end
      return err(function() hod.strike(t) end)
    end
    ea_pos, ea_zero, ea_big = bad({power = 5}), bad({power = 0}), bad({power = -2e6})
    ea_neg_player = bad({team = "player"})
    ea_enemy, ea_num = bad({team = "enemy"}), bad({team = 1})
    ea_el = bad({elements = 0x20})
    ea_target = bad({target = HITS[1].tgt, min_y = 5})
  elseif step == 10 then   -- repeat keys 0-127 (keys 4-127 since 2026-12-05)
    k4 = hod.strike{owner = p, x = 1, y = 2, hw = 3, hh = 4, power = 5, key = 4}
    k127 = hod.strike{owner = p, x = 1, y = 2, hw = 3, hh = 4, power = 5, key = 127}
    k0 = hod.strike{owner = p, x = 1, y = 2, hw = 3, hh = 4, power = 5, key = 0}
  end
end)
)";

static void test_shield_fgh() {
  players_reset();
  g_stage = true;
  g_strike_made = 1, g_guard_ok = false, g_near_enemy = 0;
  g_strikes_made.clear();
  std::string d = mod_dir("shieldf");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", kShieldFLua);
  d = mod_dir("shieldf2");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", kShieldF2Lua);
  d = mod_dir("shieldg");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", kShieldGLua);
  CHECK(run("shieldf,shieldf2,shieldg") == 3, "shield FGH: the three mods load");
  LoadedMod *mf = find("shieldf"), *mf2 = find("shieldf2"), *mg = find("shieldg");
  if (!mf || !mf->lua || !mf2 || !mf2->lua || !mg || !mg->lua) return (void)printf("%s", g_log.c_str());
  auto num = [&](LoadedMod* m, const char* n) {
    lua_getglobal(m->lua->L, n);
    double v = lua_isnil(m->lua->L, -1) ? -12345 : lua_tonumber(m->lua->L, -1);
    lua_pop(m->lua->L, 1);
    return v;
  };
  auto boolean = [&](LoadedMod* m, const char* n) {   // (-1: not a boolean)
    lua_getglobal(m->lua->L, n);
    int v = lua_type(m->lua->L, -1) == LUA_TBOOLEAN ? lua_toboolean(m->lua->L, -1) : -1;
    lua_pop(m->lua->L, 1);
    return v;
  };
  auto isnil = [&](LoadedMod* m, const char* n) {
    lua_getglobal(m->lua->L, n);
    bool v = lua_isnil(m->lua->L, -1);
    lua_pop(m->lua->L, 1);
    return v;
  };
  auto setstep = [&](LoadedMod* m, int s) {
    lua_pushinteger(m->lua->L, s);
    lua_setglobal(m->lua->L, "step");
  };
  auto has_s = [&](LoadedMod* m, const char* n, const char* part) { return gstr(m, n).find(part) != std::string::npos; };
  CHECK(has_s(mf, "e_on", "use hod.net.on(name, fn)") && has_s(mf, "e_on2", "use hod.net.on(name, fn)"),
        "net: hod.on(\"net:...\") directly is refused");
  CHECK(has_s(mf, "e_nm", "hod.net.on: the name must be") && !gstr(mf, "e_fn").empty() && gstr(mf, "e_fn") != "ok",
        "net.on: a bad name and a non-function raise");
  CHECK(net_mod_tag(mf->mod) != net_mod_tag(mf2->mod), "net: the two test mods' id tags differ");

  ev_stage_enter(); ev_stage_start();
  frame();   // (the players' handles; P0, P1 set)
  g_calls.clear();

#ifdef HOD_FORK_HOST
  g_net_out = 0;
  g_net_data_send = [](uint32_t tag, const char*, size_t, const uint8_t*, size_t) { return g_net_out++, g_net_out_tag = tag, 0; };
#endif
  // --- F: net --------------------------------------------------------------------------------------------------------
  setstep(mf, 1), setstep(mf2, 1);
  frame();   // ("frame" global handler: outside the player's own update; mod 2 sends from its own update)
  CHECK(boolean(mf, "s_outside") == 0, "net.send: false outside the player's own update (a global handler)");
#ifdef HOD_FORK_HOST
  CHECK(g_net_out == 1 && g_net_out_tag == net_mod_tag(mf2->mod) && !count(GF_SPAWN_EVENT) && boolean(mf2, "sent2") == 1,
        "net: the second mod's send went out once");
  g_net_out = 0;
#else
  CHECK(count(GF_SPAWN_EVENT) == 1 && boolean(mf2, "sent2") == 1, "net: the second mod's send went out once");
#endif
  setstep(mf, 2), setstep(mf2, 2);
  g_calls.clear();
  frame();
  CHECK(boolean(mf, "r1") == 1 && boolean(mf, "r2") == 1 && boolean(mf, "r3") == 1 && boolean(mf, "r4") == 1,
        "net.send: true for the first four sends of a second");
#ifdef HOD_FORK_HOST
  CHECK(boolean(mf, "r5") == 1, "net.send: no fixed count a second");
#else
  CHECK(boolean(mf, "r5") == 0, "net.send: the 5th send within a second is false (rate limit 4/s per player per mod)");
#endif
  CHECK(boolean(mf, "s_remote") == 0 && boolean(mf, "s_other") == 0,
        "net.send: false for a remote player, and for another player's handle from p's update");
#ifdef HOD_FORK_HOST
  CHECK(g_net_out == 9 && !count(GF_SPAWN_EVENT) && g_net_out_tag == net_mod_tag(mf->mod), "net.send: nine messages, only the local player's");
#else
  CHECK(count(GF_SPAWN_EVENT, 0x1000) == 4 && count(GF_SPAWN_EVENT, 0x2000) == 0, "net.send: four game calls, only for the local player");
  bool nargs = false;
  int seen = 0;
  for (auto& c : g_calls)
    if (c.fn == GF_SPAWN_EVENT && seen++ == 0)
      nargs = c.n == 8 && c.a[0] == 0x1000 && c.a[1] == 123 && c.a[2] == 11 && c.a[3] == 1 &&
              c.a[6] == net_mod_tag(mf->mod) && (c.a[6] & 0x8000) && c.a[7] == net_name_tag("ping", 4) && c.ctx == &g_ctx_tag;
  CHECK(nargs, "net.send: the spawn event (player, value, kind 11, sub 1, ..., mod tag with bit 15, name tag)");
#endif
  CHECK(has_s(mf, "e_n1", "name must be") && has_s(mf, "e_n2", "name must be") && has_s(mf, "e_n3", "name must be") &&
            has_s(mf, "e_n4", "name must be"),
        "net.send: bad names raise ([a-z0-9_-], 1-40)");
#ifdef HOD_FORK_HOST
  CHECK(gstr(mf, "e_v1") == "ok" && gstr(mf, "e_v2") == "ok" && gstr(mf, "e_v3") == "ok" && gstr(mf, "e_v4") == "ok",
        "net.send: any number and a table");
#else
  CHECK(has_s(mf, "e_v1", "from 0 to 65535") && has_s(mf, "e_v2", "from 0 to 65535") && has_s(mf, "e_v3", "from 0 to 65535") &&
            has_s(mf, "e_v4", "from 0 to 65535"),
        "net.send: bad values raise (integer 0-65535)");
#endif
  CHECK(has_s(mf, "e_p", "must be a player"), "net.send: a non-player raises");
  // (delivered at the next frame's drain, not the same frame; only the sending mod's handlers of that name)
  setstep(mf, 3), setstep(mf2, 3);
  lua_State* L = mf->lua->L;
  luaL_dostring(L, "n_pings = #pings");
  frame();
  luaL_dostring(L, "n_pings2 = #pings; pv1, pv2, pv3 = pings[1] and pings[1].v, pings[2] and pings[2].v, pings[3] and pings[3].v;"
                   "p1ok = pings[1] ~= nil and pings[1].s == P0 and pings[1].loc == true and pings[1].idx == 0 and pings[1].n == 0");
#ifdef HOD_FORK_HOST
  static const int kPings = 8;
#else
  static const int kPings = 3;
#endif
  CHECK(num(mf, "n_pings2") == kPings && num(mf, "ping2") == kPings, "net: three 'ping's delivered the next frame to both of this mod's 'ping' handlers");
  CHECK(num(mf, "pv1") == 123 && num(mf, "pv2") == 65535 && num(mf, "pv3") == 0, "net: values arrive in send order");
  CHECK(boolean(mf, "p1ok") == 1, "net: handler gets (sender handle = the player, value); sender.is_local");
  CHECK(num(mf, "others") == 0, "net: a different name ('pong', 'other') does not match");
  luaL_dostring(mf2->lua->L, "n_got = #got; g1 = got[1]");
  CHECK(num(mf2, "n_got") == 1 && num(mf2, "g1") == 42, "net: the other mod got only its own message");
  CHECK(num(mf, "n_pings2") == kPings, "net: the first mod did not get the other mod's 'ping'");
  // the rate window frees after a second
  Sleep(1100);
  setstep(mf, 4), setstep(mf2, 4);
  frame();
  CHECK(boolean(mf, "r_again") == 1, "net.send: true again after the second has passed");
  frame();
  luaL_dostring(L, "n_pings3 = #pings; pv4 = pings[#pings] and pings[#pings].v");
#ifdef HOD_FORK_HOST
  g_net_data_send = nullptr;
#endif
  CHECK(num(mf, "n_pings3") == kPings + 1 && num(mf, "pv4") == 77, "net: the new send is delivered too");

  // --- G: strike -----------------------------------------------------------------------------------------------------
  g_strikes_made.clear();
  setstep(mg, 1);
  frame();
  CHECK(boolean(mg, "t0_1") == 0 && boolean(mg, "t0_2") == 0, "strike_touched: false at first");
  CHECK(!isnil(mg, "h1") && !isnil(mg, "h2"), "strike: a handle when the game made colliders");
  CHECK(isnil(mg, "s_remote_owner"), "strike: nil for a remote owner");
  CHECK(g_strikes_made.size() == 2, "strike: only the two good calls reached the game");
  if (g_strikes_made.size() == 2) {
    const StrikeReq &a = g_strikes_made[0], &b = g_strikes_made[1];
    CHECK(a.owner == 0x1000 && a.x == 100.5f && a.y == 200 && a.hw == 31 && a.hh == 10 && a.power == 12.5f &&
              a.elements == 0x20 && a.repeat == 0.5f && a.key == 2 && a.life == 0.2f && a.regions,
          "strike: the request has x, y, hw (ceil), hh, power, elements, repeat, key, life, regions, owner");
    CHECK(b.owner == 0x1000 && b.x == 1 && b.y == 2 && b.hw == 3 && b.hh == 4 && b.power == 5 && b.elements == 0 &&
              b.repeat == 1 && b.key == -1 && b.life == 0.12f && !b.regions,
          "strike: defaults repeat 1, key -1, life 0.12, no elements, no regions");
    CHECK(a.packed != b.packed && (a.packed >> 20) < 1024 && (b.packed >> 20) < 1024, "strike: distinct slot tags");
  }
  CHECK(has_s(mg, "e_unknown", "unknown field 'speed'"), "strike: an unknown field raises");
  CHECK(has_s(mg, "e_owner", "owner must be a player"), "strike: owner must be a player");
  CHECK(has_s(mg, "e_nox", "x is required") && has_s(mg, "e_xs", "x must be a number"), "strike: x required, a number");
  CHECK(has_s(mg, "e_hw0", "hw must be") && has_s(mg, "e_hw1", "hw must be") && has_s(mg, "e_hh0", "hh must be"),
        "strike: hw / hh 1-4096");
  CHECK(has_s(mg, "e_pw0", "power must be") && has_s(mg, "e_pw1", "power must be") && has_s(mg, "e_pw2", "power must be"),
        "strike: power above 0, at most 1e6");
  CHECK(has_s(mg, "e_rep0", "repeat must be") && has_s(mg, "e_rep1", "repeat must be"), "strike: repeat 0-2");
  CHECK(has_s(mg, "e_life0", "life must be") && has_s(mg, "e_life1", "life must be"), "strike: life 0.01-0.5");
  CHECK(has_s(mg, "e_key0", "key must be a number from 0 to 127") && has_s(mg, "e_key2", "key must be a number from 0 to 127") &&
            has_s(mg, "e_key1", "key must be a whole number from 0 to 127"),
        "strike: key 0-127, whole");
  CHECK(has_s(mg, "e_el0", "elements must be hod.elements bits") && has_s(mg, "e_el1", "elements must be hod.elements bits") &&
            has_s(mg, "e_el2", "elements must be hod.elements bits"),
        "strike: elements are hod.elements bits");
  CHECK(!gstr(mg, "e_tbl").empty() && gstr(mg, "e_tbl") != "ok", "strike: a non-table raises");
  CHECK(boolean(mg, "t_other") == 0 && boolean(mg, "t_nil") == 0, "strike_touched: false for a non-strike");
  CHECK(g_open_during_call == 0, "strike: the scope is closed while the game call runs");
  uint32_t pk1 = g_strikes_made.size() == 2 ? g_strikes_made[0].packed : 0, pk2 = g_strikes_made.size() == 2 ? g_strikes_made[1].packed : 0;
  float life = 0;
  CHECK(strike_live(pk1, 0x1000, &life) && life == 0.2f, "strike_live: true for the owner, with the life");
  CHECK(strike_live(pk2, 0x1000, &life) && life == 0.12f, "strike_live: the default life");
  CHECK(!strike_live(pk1, 0x2000, &life) && !strike_live(pk1, 0, nullptr), "strike_live: false for another owner");
  CHECK(!strike_live(pk1 ^ 1, 0x1000, nullptr) && !strike_live(pk1 + (5u << 20), 0x1000, nullptr) &&
            !strike_live(0xFFFFFFFFu, 0x1000, nullptr),
        "strike_live: false for a wrong generation, a free slot, a slot out of range");
  CHECK(strike_handle_of(pk1) != 0 && strike_handle_of(pk1 ^ 1) == 0 && strike_handle_of(0xFFFFFFFFu) == 0,
        "strike_handle_of: the handle for a live tag, 0 otherwise");
  // remote owner from the remote player's own update
  setstep(mg, 2);
  frame();
  CHECK(isnil(mg, "r_strike") && g_strikes_made.size() == 2, "strike: nil from the remote player's own update too");
  // touched
  strike_touch(pk2 ^ 1);   // (a wrong generation touches nothing)
  strike_touch(pk1);
  strike_touch(0xFFFFFFFFu);
  setstep(mg, 3);
  frame();
  CHECK(boolean(mg, "t1_1") == 1 && boolean(mg, "t1_2") == 0, "strike_touched: true after strike_touch(packed), only that strike");
  // the mod off: the thunks' check fails
  mg->mod.off.store(true);
  CHECK(!strike_live(pk1, 0x1000, nullptr) && strike_handle_of(pk1) != 0, "strike_live: false once the mod is off");
  mg->mod.off.store(false);
  CHECK(strike_live(pk1, 0x1000, nullptr), "strike_live: true again with the mod on");
  // the stage's end drops them
  ev_stage_end();
  CHECK(!strike_live(pk1, 0x1000, nullptr) && !strike_live(pk2, 0x1000, nullptr) && strike_handle_of(pk1) == 0,
        "strike_live: false after the stage's end (strikes_clear)");
  ev_stage_enter(); ev_stage_start();
  frame();
  setstep(mg, 4);
  g_strike_made = 0;
  frame();
  CHECK(boolean(mg, "t_stale") == 0, "strike_touched: false for a strike of the last stage");
  CHECK(isnil(mg, "s_none"), "strike: nil when the game made no collider");
  g_strike_made = 1;
  setstep(mg, 5);
  size_t before = g_strikes_made.size();
  frame();
  frame();
  frame();
#ifdef HOD_FORK_HOST   // (OpenHoD: any number; each one is found by its tag)
  for (int i = 0; i < 40; i++) g_strike_us.store(0), frame();   // (43 x 257; their life never ends)
  CHECK(num(mg, "n_live") == 11051 && boolean(mg, "last_nil") == 0 && g_strikes_made.size() == before + 11051, "strike: 11,051 live in one mod");
  {
    std::set<uint64_t> handles;
    for (size_t i = before; i < g_strikes_made.size(); i++) {
      float life1 = 0;
      const uint64_t h = strike_handle_of(g_strikes_made[i].packed);
      if (h && strike_live(g_strikes_made[i].packed, 0x1000, &life1)) handles.insert(h);
    }
    CHECK(handles.size() == 11051, "strike: each has a tag and a handle of its own");
  }
#else
  CHECK(num(mg, "n_live") == 768 && boolean(mg, "last_nil") == 1, "strike: 768 live per mod, the 769th is nil (a failed call freed its slot)");
  CHECK(g_strikes_made.size() == before + 768, "strike: 768 reached the game");
#endif

  // --- the hit event's 5th argument ----------------------------------------------------------------------------------
  uint32_t first = g_strikes_made.size() > before ? g_strikes_made[before].packed : 0;
  ev_obj_hit(0x1000, K_PLAYER, 0x5000, K_ENEMY, 12, 0x100, first);
  ev_obj_hit(0x1000, K_PLAYER, 0x5000, K_ENEMY, 7, 0, 0);
  ev_obj_hit(0x1000, K_PLAYER, 0x5000, K_ENEMY, 3, 0x20, first ^ 1);
  setstep(mg, 6);
  frame();
  luaL_dostring(mg->lua->L,
                "n_hits = #HITS; hit_n = HITS[1] and HITS[1].n;"
                "hit_ok = HITS[1] ~= nil and HITS[1].att == P0 and HITS[1].tgt ~= nil and HITS[1].hp == 12 and HITS[1].bits == 0x100 and "
                "HITS[1].st == HS[1] and HS[1] ~= nil;"
                "hit2_nil = HITS[2] ~= nil and HITS[2].st == nil and HITS[2].hp == 7;"
                "hit3_nil = HITS[3] ~= nil and HITS[3].st == nil and HITS[3].bits == 0x20;");
  CHECK(num(mg, "n_hits") == 3 && num(mg, "hit_n") == 5, "hit: the event has 5 arguments when it comes with a strike tag");
  CHECK(boolean(mg, "hit_ok") == 1, "hit: (attacker, target, hp, bits, strike handle = the one hod.strike returned)");
  CHECK(boolean(mg, "hit2_nil") == 1 && boolean(mg, "hit3_nil") == 1, "hit: no strike tag or a stale one: the 5th is nil");

  // --- H: guard_box and nearest_enemy --------------------------------------------------------------------------------
  g_guard_ok = false, g_near_enemy = 0;
  setstep(mg, 7);
  frame();
  CHECK(boolean(mg, "gb_nil") == 1 && num(mg, "gb_n") == 1, "guard_box: nil when the game has no guard rectangle");
  CHECK(boolean(mg, "ne_nil") == 1, "nearest_enemy: nil without an enemy");
  CHECK(has_s(mg, "e_gb", "must be a player") && has_s(mg, "e_gb2", "must be a player"), "guard_box: a non-player raises");
  CHECK(has_s(mg, "e_r0", "r must be above 0, at most 2000") && has_s(mg, "e_r1", "r must be above 0, at most 2000") &&
            has_s(mg, "e_r2", "r must be above 0, at most 2000") && has_s(mg, "e_r3", "r must be above 0, at most 2000") &&
            has_s(mg, "e_r5", "r must be above 0, at most 2000"),
        "nearest_enemy: r out of 0 < r <= 2000 raises");
  CHECK(has_s(mg, "e_r4", "x and y must be numbers"), "nearest_enemy: NaN x raises");
  g_guard_ok = true, g_near_enemy = 0x5000;
  setstep(mg, 8);
  frame();
  CHECK(num(mg, "gl") == 90 && num(mg, "gt") == 150 && num(mg, "gr") == 130 && num(mg, "gbm") == 210 && num(mg, "gb_n2") == 4,
        "guard_box: four numbers l, t, r, b");
  CHECK(num(mg, "rl") == 90, "guard_box: any player's handle goes to the bridge");
  CHECK(!isnil(mg, "eh") && num(mg, "ex") == 400 && num(mg, "ey") == 180, "nearest_enemy: handle, x, y");
  CHECK(boolean(mg, "same_enemy") == 1, "nearest_enemy: the handle is the engine's handle of that enemy (as the hit's target)");
  CHECK(boolean(mg, "far_nil") == 1 && boolean(mg, "big_ok") == 1, "nearest_enemy: nil out of range, found within 2000");

  // --- DSS G5: ally strikes ------------------------------------------------------------------------------------------
  ev_stage_end();   // (step 5's 768 are still live)
  ev_stage_enter(); ev_stage_start();
  frame();
  g_strikes_made.clear();
  setstep(mg, 9);
  frame();
  CHECK(!isnil(mg, "a1") && !isnil(mg, "a_remote") && !isnil(mg, "r_ally") && !isnil(mg, "a_player"),
        "G5: ally strikes made (a local owner, a remote owner from either update), team = \"player\" as before");
  CHECK(isnil(mg, "a_premote"), "G5: a player strike for a remote owner is still nil");
  CHECK(g_strikes_made.size() == 4, "G5: only the four good calls reached the game");
  if (g_strikes_made.size() == 4) {
    // (P0's update first: a1, a_remote, a_player; then P1's: r_ally)
    const StrikeReq &a = g_strikes_made[0], &r = g_strikes_made[1], &q = g_strikes_made[2], &p = g_strikes_made[3];
    CHECK(a.ally && a.power == -25.5f && a.owner == 0x1000 && a.hw == 30 && a.hh == 40 && a.regions && a.elements == 0,
          "G5: the ally request: ally, negative power, owner, box, regions");
    CHECK(r.ally && r.power == -1 && r.owner == 0x2000, "G5: the remote ally request: P1 the owner");
    CHECK(p.ally && p.power == -6 && p.owner == 0x2000, "G5: the remote player's own update (P1's ally strike)");
    CHECK(!q.ally && q.power == 5, "G5: team = \"player\" is a plain strike");
    uint32_t pr = r.packed;
    CHECK(strike_live(pr, 0x2000, nullptr) && !strike_live(pr, 0x1000, nullptr), "G5: the thunks' check takes the remote owner");
  }
  CHECK(has_s(mg, "ea_pos", "power must be a number from -1e+06 to -1e-06") && has_s(mg, "ea_zero", "power must be") &&
            has_s(mg, "ea_big", "power must be"),
        "G5: an ally strike's power is -1e6 to below 0");
  CHECK(has_s(mg, "ea_neg_player", "power must be a number from 1e-06 to 1e+06"), "G5: a negative power needs team = \"ally\"");
  CHECK(has_s(mg, "ea_enemy", "team must be \"player\" or \"ally\"") && has_s(mg, "ea_num", "team must be"),
        "G5: team is \"player\" or \"ally\"");
  CHECK(has_s(mg, "ea_el", "an ally strike has no elements"), "G5: no elements on an ally strike");
  CHECK(has_s(mg, "ea_target", "an ally strike can't have a target"), "G5: no target on an ally strike");

  g_strikes_made.clear();
  setstep(mg, 10);
  frame();
  CHECK(!isnil(mg, "k4") && !isnil(mg, "k127") && !isnil(mg, "k0"), "strike: keys 4 and 127 are taken (0-127)");
  CHECK(g_strikes_made.size() == 3 && g_strikes_made[0].key == 4 && g_strikes_made[1].key == 127 &&
            g_strikes_made[2].key == 0,
        "strike: the key reaches the game as given");
  {
    // (the collider's +0x9F byte: 0-3 stay 0xFC-0xFF, 4-127 run down from 0xFB to 0x80; all distinct, none below 0x80)
    bool seen[256] = {}, ok = strike_key_byte(0) == 0xFC && strike_key_byte(3) == 0xFF && strike_key_byte(4) == 0xFB &&
                               strike_key_byte(127) == 0x80 && kStrikeKeyMax == 127;
    for (int k = 0; k <= kStrikeKeyMax; k++) {
      uint8_t v = strike_key_byte(k);
      ok = ok && v >= 0x80 && !seen[v];
      seen[v] = true;
    }
    CHECK(ok, "strike: keys 0-127 map to 128 distinct bytes 0x80-0xFF, 0-3 unchanged");
  }

  CHECK(!mf->mod.off.load() && !mf2->mod.off.load() && !mg->mod.off.load(), "shield FGH: the mods are still on");
  if (g_fail) printf("%s", g_log.c_str());
  ev_stage_end();
  g_guard_ok = false, g_near_enemy = 0;
}
