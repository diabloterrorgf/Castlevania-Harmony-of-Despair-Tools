// Gunner feedback (2026-12-06, docs/research/GUNNER_FEEDBACK_1206.md): the game's sound calls are excluded from the
// CPU time guard (bh_sound.h SoundExcl), and the stage_end line counts the log lines dropped past the caps
// (bh_mod.h mod_log_dropped). Included by test_bh_game.cpp after test_bh_game_smallcalls.inc (its mock cues).

// A cue start that costs the game 15 ms of this thread's CPU (a mod's own bank, as the Gunner measured ~10 ms)
static int mock_sound_slow(void* ctx, uint8_t* base, const char* cue, double x, double y, uint32_t* gh) {
  int64_t end = qpc_now() + (int64_t)(15.0 * g_clock.qpc_per_ms);
  volatile uint64_t spin = 0;
  while (qpc_now() < end) spin = spin + 1;
  return mock_sound_h(ctx, base, cue, x, y, gh);
}

// A still-playing test that costs the game 25 ms (more than the whole 20 ms guard; not gated by the 4 ms start budget)
static int mock_sound_alive_slow(void* ctx, uint8_t* base, uint32_t gh) {
  int64_t end = qpc_now() + (int64_t)(25.0 * g_clock.qpc_per_ms);
  volatile uint64_t spin = 0;
  while (qpc_now() < end) spin = spin + 1;
  return mock_sound_alive(ctx, base, gh);
}

static const char kGunnerLua[] = R"(
step = 0
hod.on("after_update", function(p, dt)
  if p.index ~= 0 then return end
  if step == 1 then
    a, ha = hod.sound("SE_A", 0, 0)
    b = hod.sound("SE_B", 0, 0)
    both = true
  elseif step == 3 then
    c = hod.sound("SE_C", 0, 0)
  elseif step == 4 then
    alive = hod.sound_playing(ha)
    local x = 0
    for i = 1, 5000 do x = x + i end   -- (script work after it: the guard checks at the count hook)
    after = true
  elseif step == 2 then
    for i = 1, 200 do print("filler line number", i, string.rep("x", 400)) end
  end
end)
)";

static void test_gunner_feedback() {
  GameBridge saved = g_game;
  players_reset();
  g_stage = true;
  smallcalls_bridge();
  g_game.sound_h = &mock_sound_slow;
  g_snd_live.clear(), g_snd_stopped.clear();
  std::string d = mod_dir("gunnerfb");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", kGunnerLua);
  CHECK(run("gunnerfb") == 1, "gunner feedback: the mod loads");
  LoadedMod* m = find("gunnerfb");
  if (!m || !m->lua) return (void)(g_game = saved);
  lua_State* L = m->lua->L;
  auto boolean = [&](const char* n) {
    lua_getglobal(L, n);
    int v = lua_type(L, -1) == LUA_TBOOLEAN ? lua_toboolean(L, -1) : -1;
    lua_pop(L, 1);
    return v;
  };
  ev_stage_enter(); ev_stage_start();
  frame();
  luaL_dostring(L, "step = 1");
  frame();
  CHECK(boolean("both") == 1 && boolean("a") == 1, "two 15 ms cue starts in one handler: the handler runs to its end");
  CHECK(!has("CPU time guard") && !m->mod.off.load(), "the game's sound time is not the script's: no time stop");
  CHECK(m->mod.lock.depth == 0 && m->lua->guard.open == nullptr, "the exclusion is closed after the call");
  CHECK(boolean("b") == 0 && g_snd_live.size() == 1 && has("past 4 ms of the game's sound work this frame"),
        "past 4 ms of sound work this frame: the next start answers false, no call, logged");
  luaL_dostring(L, "step = 3");
  frame();
  CHECK(boolean("c") == 1 && g_snd_live.size() == 2, "the next frame: starts play again");
  // one sound call longer than the whole guard (25 ms): without the exclusion the handler would be stopped
  g_game.sound_alive = &mock_sound_alive_slow;
  luaL_dostring(L, "step = 4");
  frame();
  CHECK(boolean("after") == 1 && boolean("alive") == 1 && !has("CPU time guard") && !m->mod.off.load(),
        "a 25 ms game sound call inside a handler: not the script's time, no stop");
  g_game.sound_alive = &mock_sound_alive;
  // the dropped-lines line: 200 lines of ~450 bytes pass the 64 KB script cap
  luaL_dostring(L, "step = 2");
  frame();
  CHECK(has("log cap (64 KB) reached") && m->mod.script_dropped > 0, "past the script cap: lines dropped, counted");
  g_log.clear();
  ev_stage_end();
  // (the mock calls sleep 15, 15 and 25 ms; a busy PC only makes that longer)
  const size_t avg_at = g_log.find("gunnerfb: sound calls this stage: 3, average ");
  CHECK(avg_at != std::string::npos && atof(g_log.c_str() + avg_at + strlen("gunnerfb: sound calls this stage: 3, average ")) >= 14 && has("1 starts refused (past 4 ms a frame)"),
        "stage_end: the sound calls' measured cost");
  char want[96];
  snprintf(want, sizeof want, "gunnerfb: %u log lines dropped this start (script log cap: %u, engine log cap: 0)",
           (unsigned)m->mod.script_dropped, (unsigned)m->mod.script_dropped);
  CHECK(has(want), "stage_end: the N log lines dropped line");
  g_log.clear();
  ev_stage_enter(); ev_stage_start();
  ev_stage_end();
  CHECK(!has("log lines dropped"), "no new drops: no second line");
  // a must line past a full engine cap still reaches the log
  m->mod.engine_capped = true;
  g_log.clear();
  mod_log(m->mod, "an ordinary engine line");
  mod_log_must(m->mod, "turned off for the rest of this start: test");
  CHECK(!has("an ordinary engine line") && has("gunnerfb: turned off for the rest of this start: test"),
        "a stop or off line passes a full engine cap");
  run("");
  g_game = saved;
}
