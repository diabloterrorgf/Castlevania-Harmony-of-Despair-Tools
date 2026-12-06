// v0.45 small calls: hod.sound's handle with hod.stop_sound / hod.sound_playing (bh_sound.h), hod.actors and
// hod.preload_shot (bh_game_api.h), Lua and WASM, on mock bridges. The game side (features.h behaviour_game_stop_sound,
// _sound_alive, _actors, _shot_preload) has its own golden test (test_bh_fields_golden.cpp small_calls_game). Included
// by test_bh_game.cpp after test_bh_game_itemname.inc; main runs test_smallcalls_lua and test_smallcalls_wasm.

// --- the mock game's cues: handles (gen << 16) | slot; the ones still playing; the stops sent
static uint32_t g_snd_next = 0x00010001u;
static std::vector<uint32_t> g_snd_live, g_snd_stopped;
static int g_snd_alive_calls;
static bool snd_live(uint32_t gh) {
  for (uint32_t x : g_snd_live)
    if (x == gh) return true;
  return false;
}
static void snd_end(uint32_t gh) {
  for (size_t i = 0; i < g_snd_live.size(); i++)
    if (g_snd_live[i] == gh) g_snd_live.erase(g_snd_live.begin() + (long)i), i--;
}
static bool snd_stopped(uint32_t gh) {
  for (uint32_t x : g_snd_stopped)
    if (x == gh) return true;
  return false;
}
static int mock_sound_h(void* ctx, uint8_t* base, const char* cue, double, double, uint32_t* gh) {
  if (base != g_fake_base || ctx != &g_ctx_tag) return -1;
  if (ts()->game_ctx) g_open_during_call++;
  if (!strncmp(cue, "SE_MISSING", 10)) return 0;   // (in no bank: not played, no handle)
  *gh = g_snd_next;
  g_snd_next += 0x10001u;
  g_snd_live.push_back(*gh);
  return strncmp(cue, "SE_UNSURE", 9) ? 1 : 0;   // (played, the bank check not made: false, with a handle)
}
static int mock_stop_sound(void* ctx, uint8_t* base, uint32_t gh) {
  if (base != g_fake_base || ctx != &g_ctx_tag) return -1;
  if (ts()->game_ctx) g_open_during_call++;
  g_snd_stopped.push_back(gh);
  snd_end(gh);
  return 1;
}
static int mock_sound_alive(void* ctx, uint8_t* base, uint32_t gh) {
  if (base != g_fake_base || ctx != &g_ctx_tag) return -1;
  g_snd_alive_calls++;
  return snd_live(gh) ? 1 : 0;
}
// --- the mock object table: two enemies, a shot, a gimmick and player 0
static int mock_actors(uint8_t* base, int kind, uint32_t* out, int max, uint32_t* walked) {
  if (base != g_fake_base || !g_stage) return -1;
  const struct {
    uint32_t o;
    int k;
  } objs[] = {{0x5000, K_ENEMY}, {0x5100, K_SHOT}, {0x5200, K_ENEMY}, {0x5300, K_ACTOR}, {g_p[0].guest, K_PLAYER}};
  int n = 0;
  for (const auto& e : objs)
    if (e.k == kind && n < max) out[n++] = e.o;
  *walked = 600;
  return n;
}
static std::vector<std::pair<uint32_t, uint32_t>> g_preloads;
static int mock_shot_preload(void* ctx, uint8_t* base, uint32_t category, uint32_t id) {
  if (base != g_fake_base || ctx != &g_ctx_tag) return -1;
  g_preloads.push_back({category, id});
  return 1;
}
static void smallcalls_bridge() {
  g_game.sound_h = &mock_sound_h, g_game.stop_sound = &mock_stop_sound, g_game.sound_alive = &mock_sound_alive;
  g_game.actors = &mock_actors, g_game.shot_preload = &mock_shot_preload, g_game.stage_name = &mock_stage_name;
}

static const char kSmallCallsLua[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "ok" or tostring(e) end
step = 0
spawned = 0
hod.on("spawn", function(o) spawned = spawned + 1 if first and o == first then adopted = true end end)
hod.on("after_update", function(p, dt)
  if p.index ~= 0 then return end
  if step == 1 then
    ok1, h1 = hod.sound("SE_LOOP", 1, 2)
    play1 = hod.sound_playing(h1)
    stop1 = hod.stop_sound(h1)
    stop2 = hod.stop_sound(h1)
    play2 = hod.sound_playing(h1)
    okm, hm = hod.sound("SE_MISSING", 0, 0)
    oku, hu = hod.sound("SE_UNSURE", 0, 0)
    e_num = err(function() hod.stop_sound(1) end)
    e_kind = err(function() hod.sound_playing(p) end)
    e_none = err(function() hod.stop_sound() end)
    keep = hu
  elseif step == 2 or step == 3 then
    for i = 1, 16 do local _, h = hod.sound("SE_ONE", 0, 0) n_h = (n_h or 0) + (h and 1 or 0) end
  elseif step == 4 then
    _, over = hod.sound("SE_ONE", 0, 0)
  elseif step == 5 then
    _, again = hod.sound("SE_ONE", 0, 0)
  elseif step == 6 then
    old_stop = hod.stop_sound(keep)
    old_play = hod.sound_playing(keep)
    _, live = hod.sound("SE_LOOP", 0, 0)
  elseif step == 7 then
    error("boom")
  elseif step == 10 then
    ae = hod.actors{kind = "enemy"}
    first = ae[1]
    a1 = hod.actors{kind = "enemy", max = 1}
    as = hod.actors{kind = "shot"}
    ag = hod.actors{kind = "actor"}
    ap = hod.actors{kind = "player"}
    ap_is_p = ap[1] == p
    same = hod.actors{kind = "enemy"}[1] == first
    e_k = err(function() hod.actors{kind = "boss"} end)
    e_f = err(function() hod.actors{kind = "enemy", maxx = 2} end)
    e_m = err(function() hod.actors{kind = "enemy", max = 97} end)
    e_t = err(function() hod.actors("enemy") end)
  elseif step == 11 then
    no_stage = hod.actors{kind = "enemy"} == nil
  elseif step == 20 then
    pr1 = hod.preload_shot(8, 3)
    pr2 = hod.preload_shot(8, 3)
    pr3 = hod.preload_shot("soul", 5)
    e_c = err(function() hod.preload_shot(12, 0) end)
    e_i = err(function() hod.preload_shot(1, 0x10000) end)
    e_n = err(function() hod.preload_shot("nope", 1) end)
    e_x = err(function() hod.preload_shot(1.5, 1) end)
    cap_t, cap_f = 0, 0
    for i = 100, 114 do if hod.preload_shot(1, i) then cap_t = cap_t + 1 else cap_f = cap_f + 1 end end
  elseif step == 21 then
    pr4 = hod.preload_shot(8, 3)
  elseif step == 22 then
    pr5 = hod.preload_shot(8, 7)
  end
end)
)";

static void test_smallcalls_lua() {
  GameBridge saved = g_game;
  players_reset();
  g_stage = true;
  smallcalls_bridge();
  g_snd_live.clear(), g_snd_stopped.clear(), g_preloads.clear();
  std::string d = mod_dir("smallc"), d2 = mod_dir("smallc2");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", kSmallCallsLua);
  write_text(d2 + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d2 + "\\main.lua", "x = 1\n");
  CHECK(run("smallc,smallc2") == 2, "small calls: the mods load");
  LoadedMod* m = find("smallc");
  LoadedMod* m2 = find("smallc2");
  if (!m || !m->lua || !m2) return (void)(g_game = saved);
  lua_State* L = m->lua->L;
  auto val = [&](const char* n) {   // 1 true, 0 false, -1 nil, 2 a handle, -2 other
    lua_getglobal(L, n);
    int t = lua_type(L, -1);
    int v = t == LUA_TBOOLEAN ? lua_toboolean(L, -1) : t == LUA_TNIL ? -1 : t == LUA_TLIGHTUSERDATA ? 2 : -2;
    lua_pop(L, 1);
    return v;
  };
  auto num = [&](const char* n) {
    lua_getglobal(L, n);
    double v = lua_tonumber(L, -1);
    lua_pop(L, 1);
    return v;
  };
  auto handle = [&](const char* n) {
    lua_getglobal(L, n);
    uint64_t h = lm_to_handle(L, -1, K_NONE);
    lua_pop(L, 1);
    return h;
  };
  auto set_step = [&](int s) {
    char b[32];
    snprintf(b, sizeof b, "step = %d", s);
    luaL_dostring(L, b);
    frame();
  };
  ev_stage_start();
  frame();
  // --- sound handles
  set_step(1);
  CHECK(val("ok1") == 1 && val("h1") == 2 && handle_kind(handle("h1")) == K_SOUND, "sound: true and a sound handle");
  CHECK(val("play1") == 1 && val("stop1") == 1, "sound_playing: true while it plays; stop_sound: true");
  CHECK(g_snd_stopped.size() == 1 && g_snd_stopped[0] == 0x00010001u, "stop_sound: the game's stop of its cue handle");
  CHECK(val("stop2") == 0 && val("play2") == 0 && g_snd_stopped.size() == 1, "a stopped handle is spent: false, no call");
  CHECK(val("okm") == 0 && val("hm") == -1, "sound: a cue in no bank: false, no handle");
  CHECK(val("oku") == 0 && val("hu") == 2, "sound: played but not checked: false, with a handle");
  CHECK(gstr(m, "e_num").find("must be a sound handle") != std::string::npos &&
            gstr(m, "e_kind").find("must be a sound handle") != std::string::npos &&
            gstr(m, "e_none").find("must be a sound handle") != std::string::npos,
        "stop_sound / sound_playing: a non-sound argument raises");
  set_step(2);
  set_step(3);
  CHECK(num("n_h") == 31 && m->mod.nsounds == 32, "sound: 32 live handles per mod (the 33rd play has none)");
  int alive_before = g_snd_alive_calls;
  set_step(4);
  CHECK(val("over") == -1 && has("32 live sound handles") && g_snd_alive_calls - alive_before == 32,
        "sound: past 32 (all still playing, each asked): the cue plays with no handle, logged");
  for (int i = 0; i < 5; i++) snd_end(g_snd_live[1]);   // (5 of the one-shots end: [0] is SE_UNSURE's)
  set_step(5);
  CHECK(val("again") == 2 && m->mod.nsounds == 28, "sound: ended cues are reclaimed at the cap");
  uint32_t kept_gh = 0x00020002u;   // (SE_UNSURE's, still playing)
  CHECK(snd_live(kept_gh), "the kept cue still plays");
  ev_stage_end();
  ev_stage_start();
  set_step(6);
  CHECK(val("old_stop") == 0 && val("old_play") == 0 && !snd_stopped(kept_gh) && val("live") == 2,
        "a handle of the last stage is stale: false, no call");
  uint64_t live = handle("live");
  int nstop = (int)g_snd_stopped.size();
  luaL_dostring(L, "out_stop = hod.stop_sound(live); out_play = hod.sound_playing(live); out_set = true");
  CHECK(val("out_set") == 1 && val("out_stop") == 0 && val("out_play") == -1 && (int)g_snd_stopped.size() == nstop,
        "outside a hook that runs game code: stop_sound false, sound_playing nil, no call");
  {
    GameScope s(&g_ctx_tag, g_fake_base);
    CHECK(!sound_stop_now(m2->mod, live) && sound_playing_now(m2->mod, live) == 0 && (int)g_snd_stopped.size() == nstop,
          "another mod's handle: false, no call");
  }
  // fail closed: its live cue is stopped at the next player update (sound_stops_drain)
  uint32_t live_gh = g_snd_live.back();
  set_step(7);
  CHECK(m->mod.off.load(), "small calls: a script error fails the mod closed");
  ev_undo_all();
  CHECK(!snd_stopped(live_gh) && has("playing sounds to be stopped"), "fail closed: its live cues queued");
  {
    GameScope s(&g_ctx_tag, g_fake_base);
    sound_stops_drain();
    sound_stops_drain();
  }
  int stops = 0;
  for (uint32_t x : g_snd_stopped) stops += x == live_gh;
  CHECK(stops == 1, "fail closed: the live cue stopped once, at the next update");
  ev_stage_end();
  // --- actors and preload_shot (a new start: the mod was off)
  CHECK(run("smallc") == 1, "small calls: the mod loads again");
  m = find("smallc");
  if (!m || !m->lua) return (void)(g_game = saved);
  L = m->lua->L;
  g_preloads.clear();
  ev_stage_start();
  frame();
  set_step(10);
  lua_getglobal(L, "ae");
  int nae = (int)lua_rawlen(L, -1);
  lua_pop(L, 1);
  luaL_dostring(L, "n_a1, n_as, n_ag, n_ap = #a1, #as, #ag, #ap");
  CHECK(nae == 2 && num("n_a1") == 1 && num("n_as") == 1 && num("n_ag") == 1 && num("n_ap") == 1,
        "actors: the enemies, max, the shots, the gimmicks, the players");
  CHECK(val("ap_is_p") == 1 && val("same") == 1, "actors: a player's handle is its own; the same object, the same handle");
  CHECK(gstr(m, "e_k").find("kind must be") != std::string::npos &&
            gstr(m, "e_f").find("unknown field") != std::string::npos &&
            gstr(m, "e_m").find("1-96") != std::string::npos && gstr(m, "e_t") != "ok",
        "actors: a bad kind, field, max or argument raises");
  luaL_dostring(L, "step = 0");
  ev_obj_spawn(0x5000, K_ENEMY);   // (its spawn event, queued after the list was made)
  frame();
  CHECK(val("adopted") == 1, "actors: an object's spawn event carries the handle actors gave it");
  g_stage = false;
  set_step(11);
  CHECK(val("no_stage") == 1, "actors: nil without a stage");
  g_stage = true;
  set_step(20);
  CHECK(val("pr1") == 1 && val("pr2") == 1 && val("pr3") == 1, "preload_shot: true (and true again)");
  CHECK(g_preloads.size() >= 2 && g_preloads[0] == std::make_pair(8u, 3u) && g_preloads[1] == std::make_pair(0u, 5u),
        "preload_shot: asked once per stage; a cast kind name is its category (soul 0)");
  CHECK(gstr(m, "e_c").find("category") != std::string::npos && gstr(m, "e_i").find("0..0xFFFF") != std::string::npos &&
            gstr(m, "e_n").find("category") != std::string::npos && gstr(m, "e_x").find("category") != std::string::npos,
        "preload_shot: a bad category or id raises");
  CHECK(num("cap_t") == 14 && num("cap_f") == 1 && g_preloads.size() == 16 && has("16 shots asked this stage"),
        "preload_shot: 16 per stage per mod, logged");
  size_t npre = g_preloads.size();
  ev_stage_end();
  ev_stage_start();
  luaL_dostring(L, "out_pre = hod.preload_shot(9, 1); out_pre_set = true");
  CHECK(val("out_pre_set") == 1 && val("out_pre") == -1 && g_preloads.size() == npre, "preload_shot: nil outside a hook");
  set_step(21);
  CHECK(val("pr4") == 1 && g_preloads.size() == npre + 1, "preload_shot: a new stage asks again");
  g_stage = false;
  set_step(22);
  CHECK(val("pr5") == -1 && g_preloads.size() == npre + 1, "preload_shot: nil without a stage");
  g_stage = true;
  CHECK(!m->mod.off.load(), "small calls: the mod is still on");
  ev_stage_end();
  run("");
  g_game = saved;
}

static void test_smallcalls_wasm() {
  GameBridge saved = g_game;
  players_reset();
  g_stage = true;
  smallcalls_bridge();
  g_snd_stopped.clear(), g_preloads.clear();
  std::string d = mod_dir("smallw");
  write_text(d + "\\behaviour.txt", "api 1\nwasm main\n");
  std::string wasm = read_text("out/smallcalls.wasm");
  CHECK(wasm.size() > 8, "small calls wasm: the module was built");
  write_text(d + "\\main.wasm", wasm);
  CHECK(run("smallw") == 1, "small calls wasm: the mod loads");
  LoadedMod* m = find("smallw");
  if (!m || m->mod.off.load() || !m->nwasm) return (void)(printf("%s", g_log.c_str()), g_game = saved);
  ev_stage_start();
  frame();
  if (!has("wasm: 1 1 1 0 0 2 1 0")) printf("%s", g_log.c_str());
  CHECK(has("wasm: 1 1 1 0 0 2 1 0") && g_snd_stopped.size() == 1 && g_preloads.size() == 1 &&
            g_preloads[0] == std::make_pair(8u, 4u),
        "small calls wasm: sound_play, sound_playing, stop_sound (twice), actors, preload_shot, stop_sound(0)");
  frame();
  CHECK(m->mod.off.load() && has("must be a sound handle"), "small calls wasm: stop_sound of a player handle traps");
  ev_stage_end();
  run("");
  g_game = saved;
}
