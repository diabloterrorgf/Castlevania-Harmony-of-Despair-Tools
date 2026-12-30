// DSS hod.anchor (bh_anchor.h): the held position (the game side, features.h behaviour_anchor, writes the six position
// fields from anchor_take after the native update). Included by test_bh_game.cpp.
static const char kAnchorLua[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "ok" or tostring(e) end
step = 0
hod.on("after_update", function(p)
  if p.index == 1 then P1 = p return end
  step = step + 1
  if step == 1 then
    a_here = hod.anchor(p, nil, nil, 0.04)
    e_s0 = err(function() hod.anchor(p, 1, 2, 0) end)
    e_s_big = err(function() hod.anchor(p, 1, 2, 601) end)
    e_x = err(function() hod.anchor(p, "a", 2, 1) end)
    e_inf = err(function() hod.anchor(p, math.huge, 2, 1) end)
    e_p = err(function() hod.anchor(5, 1, 2, 1) end)
  elseif step == 2 then
    a_remote = hod.anchor(P1, 5, 6, 1)
  elseif step == 5 then
    a_set = hod.anchor(p, 40, 50, 10)
  elseif step == 6 then
    a_rel = hod.anchor(p, nil)
  elseif step == 7 then
    a_again = hod.anchor(p, 7, 8, 10)
  end
end)
)";

static void test_anchor_lua() {
  players_reset();
  g_p[0].local = 1, g_p[1].local = 0;
  std::string d = mod_dir("ganchor");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", kAnchorLua);
  CHECK(run("ganchor") == 1, "anchor: the mod loads");
  LoadedMod* m = find("ganchor");
  if (!m || !m->lua) return (void)printf("%s", g_log.c_str());
  lua_State* L = m->lua->L;
  auto boolean = [&](const char* n) {
    lua_getglobal(L, n);
    int v = lua_type(L, -1) == LUA_TBOOLEAN ? lua_toboolean(L, -1) : -1;
    lua_pop(L, 1);
    return v;
  };
  ev_stage_enter(); ev_stage_start();
  frame();   // (step 1)
  float x = 0, y = 0;
  CHECK(boolean("a_here") == 1, "anchor: this machine's player");
  CHECK(gstr(m, "e_s0").find("seconds must be more than 0") != std::string::npos &&
            gstr(m, "e_s_big").find("at most 600") != std::string::npos &&
            gstr(m, "e_x").find("number expected") != std::string::npos &&
            gstr(m, "e_inf").find("x must be a number") != std::string::npos &&
            gstr(m, "e_p").find("must be a player") != std::string::npos,
        "anchor: bad seconds, x or player raises");
  CHECK(anchor_take(g_p[0].guest, 1.0 / 60, &x, &y) && x == 100 && y == 200, "anchor: nil x, y = where p is now");
  CHECK(!anchor_take(g_p[1].guest, 1.0 / 60, &x, &y), "anchor: none for the copy");
  CHECK(anchor_take(g_p[0].guest, 1.0 / 60, &x, &y) && anchor_take(g_p[0].guest, 1.0 / 60, &x, &y) &&
            !anchor_take(g_p[0].guest, 1.0 / 60, &x, &y) && g_anchor_n.load() == 0,
        "anchor: 0.04 s = 3 updates at 60/s (rounded up), then it goes");
  for (int i = 0; i < 4; i++) frame();   // (step 5: set 40, 50)
  CHECK(boolean("a_remote") == 0, "anchor: false for a remote copy");
  CHECK(boolean("a_set") == 1 && anchor_take(g_p[0].guest, 1.0 / 60, &x, &y) && x == 40 && y == 50, "anchor: x, y held");
  frame();   // (step 6: released)
  CHECK(boolean("a_rel") == 1 && !anchor_take(g_p[0].guest, 1.0 / 60, &x, &y), "anchor: nil releases");
  frame();   // (step 7)
  m->mod.off.store(true);
  CHECK(boolean("a_again") == 1 && !anchor_take(g_p[0].guest, 1.0 / 60, &x, &y) && g_anchor_n.load() == 0,
        "anchor: its mod off: it goes");
  m->mod.off.store(false);
  {   // (T-recomp-fork-nolimit-script-tables e: as many players as there are, not 16)
    bool all = true;
    for (int i = 0; i < 40; i++) all = anchor_set(0x700000u + 0x1000u * (uint32_t)i, &m->mod, (float)i, 2, 5) && all;
    int held = 0;
    for (int i = 0; i < 40; i++) held += anchor_take(0x700000u + 0x1000u * (uint32_t)i, 1.0 / 60, &x, &y) && x == (float)i;
    CHECK(all && held == 40 && g_anchor_n.load() == 40, "anchor: 40 players held at once, each at its own place");
    anchor_set(0x700000u, &m->mod, 0, 0, 0);
    CHECK(g_anchor_n.load() == 39 && anchor_set(0x7F0000u, &m->mod, 7, 7, 5) && g_anchor_n.load() == 40,
          "anchor: a released entry is used again");
    anchor_clear();
  }
  anchor_set(g_p[0].guest, &m->mod, 1, 2, 5);
  ev_stage_end();
  CHECK(g_anchor_n.load() == 0, "anchor: cleared at stage end");
  if (g_fail) printf("%s", g_log.c_str());
}

static void test_anchor_wasm() {
  players_reset();
  g_p[0].local = 1, g_p[1].local = 0;
  std::string d = mod_dir("ganchorw");
  write_text(d + "\\behaviour.txt", "api 1\nwasm main\n");
  std::string wasm = read_text("out/anchor.wasm");
  CHECK(wasm.size() > 8, "anchor wasm: the module was built");
  write_text(d + "\\main.wasm", wasm);
  CHECK(run("ganchorw") == 1, "anchor wasm: the mod loads");
  LoadedMod* m = find("ganchorw");
  if (!m || m->mod.off.load() || !m->nwasm) return (void)printf("%s", g_log.c_str());
  ev_stage_enter(); ev_stage_start();
  frame();
  float x = 0, y = 0;
  CHECK(has("anchor: 1 1") && anchor_take(g_p[0].guest, 1.0 / 60, &x, &y) && x == 40 && y == 50,
        "anchor wasm: set here, then at (40, 50)");
  frame();
  CHECK(!anchor_take(g_p[0].guest, 1.0 / 60, &x, &y), "anchor wasm: seconds 0 releases");
  frame();
  CHECK(m->mod.off.load(), "anchor wasm: an infinite x traps");
  ev_stage_end();
}
