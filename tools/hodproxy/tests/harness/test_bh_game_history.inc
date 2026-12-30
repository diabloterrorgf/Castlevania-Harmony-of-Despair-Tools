// DSS G6 hod.body_history (bh_history.h): test_bh_game's history tests. Included by test_bh_game.cpp.
// One frame with the body sprite read (frame = 100 + k, or unreadable when k < 0), players at x + k
static void frame_hist(int k) {
  g_x_shift = k < 0 ? 0 : k;
  ev_frame_mark();
  for (auto& p : g_p) {
    GameScope s(&g_ctx_tag, g_fake_base);
    PlayerReads rd = {};
    rd.has_anim = k >= 0;
    rd.frame = k >= 0 ? 100 + k : -1;
    ev_before_update(1.0 / 60, p.guest, p.index);
    ev_player_update(1.0 / 60, p.guest, p.index, (float)p.hp, &rd);
  }
}

static const char kHistLua[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "ok" or tostring(e) end
step = 0
hod.on("after_update", function(p)
  if p.index == 1 then P1 = p return end
  if step == 1 then
    x0, y0, f0, d0 = hod.body_history(p, 0)
    x3, y3, f3, d3 = hod.body_history(p, 3)
    x8 = hod.body_history(p, 8)
    x47, y47, f47 = hod.body_history(p, 47)
    rx, ry, rf, rd = hod.body_history(P1, 0)
    e_n1, e_n2, e_n3 = err(function() hod.body_history(p, 48) end), err(function() hod.body_history(p, -1) end),
                       err(function() hod.body_history(p, 1.5) end)
    e_p = err(function() hod.body_history(5, 0) end)
    e_none = err(function() hod.body_history(p) end)
  elseif step == 2 then
    fx, fy, ff, fd = hod.body_history(p, 0)
    fn = select("#", hod.body_history(p, 0))
    fprev = select(3, hod.body_history(p, 1))
  elseif step == 3 then
    after_stage = hod.body_history(p, 0)
    after5 = hod.body_history(p, 5)
    after_n = select("#", hod.body_history(p, 0))
  end
end)
)";

static void test_history_lua() {
  players_reset();
  g_stage = true;
  g_wants_history = false;
  std::string d = mod_dir("ghist");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", kHistLua);
  CHECK(run("ghist") == 1, "history: the mod loads");
  LoadedMod* m = find("ghist");
  if (!m || !m->lua) return (void)printf("%s", g_log.c_str());
  CHECK(g_wants_history.load(), "history: a source naming body_history wants the record");
  lua_State* L = m->lua->L;
  auto num = [&](const char* n) {
    lua_getglobal(L, n);
    double v = lua_isnil(L, -1) ? -12345 : lua_tonumber(L, -1);
    lua_pop(L, 1);
    return v;
  };
  auto setstep = [&](int s) {
    lua_pushinteger(L, s);
    lua_setglobal(L, "step");
  };
  auto has_s = [&](const char* n, const char* part) { return gstr(m, n).find(part) != std::string::npos; };
  ev_stage_enter(); ev_stage_start();
  for (int k = 0; k < 9; k++) frame_hist(k);   // (9 updates: x 100..108, frames 100..108)
  setstep(1);
  frame_hist(9);   // (the 10th: x 109, frame 109, recorded before its after_update)
  CHECK(num("x0") == 109 && num("y0") == 200 && num("f0") == 109 && num("d0") == 1, "history: n 0 is this update (x, y, frame, facing)");
  CHECK(num("x3") == 106 && num("f3") == 106 && num("d3") == 1, "history: n 3 is three updates before");
  CHECK(num("x8") == 101, "history: n 8 (the compiled Pluto+3's echo entry)");
  CHECK(num("x47") == 100 && num("f47") == 100, "history: past the recorded ones: the oldest");
  // (P0's handler runs before P1's update of this frame: P1's latest is the last frame's)
  CHECK(num("rx") == 308 && num("rf") == 108 && num("rd") == -1, "history: a remote copy has its own (facing -1)");
  CHECK(has_s("e_n1", "n must be an integer from 0 to 47") && has_s("e_n2", "n must be") && has_s("e_n3", "n must be") &&
            has_s("e_none", "n must be"),
        "history: n 0-47, an integer");
  CHECK(has_s("e_p", "must be a player"), "history: a non-player raises");
  // an unreadable body frame: nil in its place, the rest there
  setstep(2);
  frame_hist(-1);
  CHECK(num("fx") == 100 && num("fy") == 200 && num("ff") == -12345 && num("fd") == 1 && num("fn") == 4,
        "history: an unreadable frame is nil (4 values still)");
  CHECK(num("fprev") == 109, "history: the update before keeps its frame");
  // the 48-entry ring wraps
  for (int k = 0; k < 60; k++) frame_hist(200 + k);   // (x 300..359)
  setstep(1);
  frame_hist(260);
  CHECK(num("x0") == 360 && num("x47") == 313, "history: 48 entries kept, the oldest dropped");
  // a new stage forgets
  ev_stage_end();
  ev_stage_enter(); ev_stage_start();
  setstep(3);
  frame_hist(-1);
  CHECK(num("after_n") == 4 && num("after_stage") == 100 && num("after5") == 100,
        "history: a new stage starts again (this update only, no entry of the last stage)");
  ev_stage_end();
  g_wants_history = false;
  g_x_shift = 0;
  // nothing recorded while no mod wants it
  hist_clear();
  ev_stage_enter(); ev_stage_start();
  frame_hist(5);
  HistEntry e;
  CHECK(!hist_get(g_p[0].guest, 0, &e), "history: nothing recorded while no mod names body_history");
  ev_stage_end();
  g_x_shift = 0;
}
