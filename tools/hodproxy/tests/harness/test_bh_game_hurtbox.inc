// hod.hurtbox (bh_hurtbox.h, spec v0.48): the per-player box stack, its checks and lifetime. The game side (features.h
// behaviour_hurtbox_shape: the corners written at 8244ADF4's registration) has its own golden test
// (test_bh_fields_golden.cpp hurtbox_site). Included by test_bh_game.cpp; test_hurtbox_lua / test_hurtbox_wasm.
static bool g_mock_hb_site = true;
static int g_mock_hb_site_calls;
static bool mock_hurtbox_site(uint8_t* base) {
  g_mock_hb_site_calls++;
  return base == g_fake_base && g_mock_hb_site;
}

static const char kHurtboxA[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "ok" or tostring(e) end
step = 0
hod.on("after_update", function(p)
  if p.index == 1 then P1 = p return end
  step = step + 1
  if step == 1 then
    h1 = hod.hurtbox{owner = p, box = {-12, -60, 12, -1}}
    g1 = hod.hurtbox{owner = p, box = {-8, 0, 8, 0}, mode = "grow", crouch = {-2, 0, 2, 0}}
    e_inv = err(function() hod.hurtbox{owner = p, box = {12, -60, -12, -1}} end)
    e_flat = err(function() hod.hurtbox{owner = p, box = {-12, -1, 12, -1}} end)
    e_big = err(function() hod.hurtbox{owner = p, box = {-513, -60, 12, -1}} end)
    e_nan = err(function() hod.hurtbox{owner = p, box = {0/0, -60, 12, -1}} end)
    e_inf = err(function() hod.hurtbox{owner = p, box = {-1, -2, 1, -1}, mode = "grow", crouch = {math.huge, 0, 0, 0}} end)
    e_three = err(function() hod.hurtbox{owner = p, box = {1, 2, 3}} end)
    e_str = err(function() hod.hurtbox{owner = p, box = {"a", -2, 1, -1}} end)
    e_nobox = err(function() hod.hurtbox{owner = p} end)
    e_owner = err(function() hod.hurtbox{owner = 5, box = {-1, -2, 1, -1}} end)
    e_noowner = err(function() hod.hurtbox{box = {-1, -2, 1, -1}} end)
    e_mode = err(function() hod.hurtbox{owner = p, box = {-1, -2, 1, -1}, mode = "add"} end)
    e_key = err(function() hod.hurtbox{owner = p, box = {-1, -2, 1, -1}, size = 3} end)
    e_crouch = err(function() hod.hurtbox{owner = p, box = {-1, -2, 1, -1}, crouch = {1, 1, 1, 1}} end)
  elseif step == 2 then
    h_remote = hod.hurtbox{owner = P1, box = {-4, -40, 4, -1}, crouch = {-4, -16, 4, -1}}
    extra, n_ok, last = {}, 0, "set"
    for i = 1, 7 do
      local h = hod.hurtbox{owner = p, box = {-1, -2, 1, -1}}
      if h then n_ok = n_ok + 1 extra[#extra + 1] = h else last = "nil" end
    end
  elseif step == 3 then
    for _, h in ipairs(extra) do hod.withdraw(h) end
    w_g1 = hod.withdraw(g1)
    w_again = hod.withdraw(g1)
    w_bad = hod.withdraw(P1)
  elseif step == 6 then
    late = hod.hurtbox{owner = p, box = {-5, -50, 5, -1}}
  end
end)
)";
static const char kHurtboxB[] = R"(
bstep = 0
hod.on("after_update", function(p)
  if p.index ~= 0 then return end
  bstep = bstep + 1
  if bstep == 4 then hb = hod.hurtbox{owner = p, box = {-30, -90, 30, -1}}
  elseif bstep == 5 then w_b = hod.withdraw(hb) end
end)
)";

// The box hurtbox_for answers for player who now: its box's left side (NaN: none) and mode
static float hb_left(int who, uint8_t* mode = nullptr, bool* crouch = nullptr) {
  HurtboxPick pk;
  if (!hurtbox_for(g_p[who].guest, &pk)) return NAN;
  if (mode) *mode = pk.mode;
  if (crouch) *crouch = pk.has_crouch;
  return pk.box[0];
}

static void test_hurtbox_lua() {
  players_reset();
  g_game.hurtbox_site = &mock_hurtbox_site, g_mock_hb_site = true;
  g_p[0].local = 1, g_p[1].local = 0;
  std::string a = mod_dir("ghurt"), b = mod_dir("ghurtb");
  write_text(a + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(a + "\\main.lua", kHurtboxA);
  write_text(b + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(b + "\\main.lua", kHurtboxB);
  g_wants_hurtbox = false;
  CHECK(run("ghurt,ghurtb") == 2 && g_wants_hurtbox.load(), "hurtbox: both load; a source naming hurtbox wants the row");
  LoadedMod *ma = find("ghurt"), *mb = find("ghurtb");
  if (!ma || !mb || !ma->lua || !mb->lua) return (void)printf("%s", g_log.c_str());
  auto truthy = [&](LoadedMod* m, const char* n) {
    lua_getglobal(m->lua->L, n);
    int v = lua_isnil(m->lua->L, -1) ? 0 : lua_type(m->lua->L, -1) == LUA_TBOOLEAN ? lua_toboolean(m->lua->L, -1) : 1;
    lua_pop(m->lua->L, 1);
    return v;
  };
  auto num = [&](LoadedMod* m, const char* n) {
    lua_getglobal(m->lua->L, n);
    double v = lua_isnumber(m->lua->L, -1) ? lua_tonumber(m->lua->L, -1) : -1;
    lua_pop(m->lua->L, 1);
    return v;
  };
  ev_stage_enter(); ev_stage_start();
  frame();   // (A step 1)
  CHECK(truthy(ma, "h1") && truthy(ma, "g1"), "hurtbox: replace and grow boxes made");
  uint8_t mode = 9;
  bool crouch = false;
  CHECK(hb_left(0, &mode, &crouch) == -8 && mode == HB_GROW && crouch, "hurtbox: the newest box wins (grow, its crouch)");
  const char* bad[] = {"e_inv", "e_flat", "e_big", "e_nan", "e_inf", "e_three", "e_str", "e_nobox", "e_crouch"};
  bool all = true;
  for (const char* n : bad) {
    bool hit = gstr(ma, n).find("hurtbox: box must be {l, t, r, b} with l < r, t < b, each within 512") != std::string::npos;
    if (!hit) printf("  (%s: %s)\n", n, gstr(ma, n).c_str());
    all = all && hit;
  }
  CHECK(all, "hurtbox: inverted, flat, past 512, NaN, inf, short, non-number, missing boxes raise");
  CHECK(gstr(ma, "e_owner").find("hurtbox: owner must be a player") != std::string::npos &&
            gstr(ma, "e_noowner").find("hurtbox: owner must be a player") != std::string::npos,
        "hurtbox: an owner that is not a player raises");
  CHECK(gstr(ma, "e_mode").find("mode must be \"replace\", \"grow\" or \"touch\"") != std::string::npos &&
            gstr(ma, "e_key").find("unknown field 'size'") != std::string::npos,
        "hurtbox: an unknown mode or field raises");
  frame();   // (A step 2: the remote copy's box, seven more for p0)
  CHECK(truthy(ma, "h_remote") && hb_left(1, nullptr, &crouch) == -4 && crouch, "hurtbox: a remote player's box (any player)");
#ifdef HOD_FORK_HOST
  CHECK(num(ma, "n_ok") == 7 && gstr(ma, "last") != "nil", "hurtbox: a 9th of one player (OpenHoD)");
#else
  CHECK(num(ma, "n_ok") == 6 && gstr(ma, "last") == "nil", "hurtbox: 8 a player; the 9th is nil");
#endif
  frame();   // (A step 3: withdraws)
  CHECK(truthy(ma, "w_g1") == 1 && truthy(ma, "w_again") == 0 && truthy(ma, "w_bad") == 0,
        "hurtbox: hod.withdraw takes a box once; a player handle is not one");
  CHECK(hb_left(0, &mode) == -12 && mode == HB_REPLACE, "hurtbox: withdrawn: the one before comes back");
  frame();   // (B step 4: a newer box from another mod)
  CHECK(truthy(mb, "hb") && hb_left(0) == -30, "hurtbox: a later mod's newer box wins");
  mb->mod.off.store(true);
  CHECK(hb_left(0) == -12, "hurtbox: its mod off: the box before");
  mb->mod.off.store(false);
  frame();   // (B step 5: B withdraws its own)
  CHECK(truthy(mb, "w_b") == 1 && hb_left(0) == -12, "hurtbox: withdrawing the newest brings back the one before");
  ma->mod.off.store(true);
  CHECK(std::isnan(hb_left(0)) && std::isnan(hb_left(1)), "hurtbox: every box of a mod that is off goes");
  ma->mod.off.store(false);
  CHECK(hb_left(0) == -12 && g_hurtbox_live.load() > 0, "hurtbox: (a mod on again: its boxes count)");
  ev_stage_end();
  CHECK(g_hurtbox_live.load() == 0 && std::isnan(hb_left(0)), "hurtbox: cleared at the stage's end");
  ev_stage_enter(); ev_stage_start();
  g_mock_hb_site = false, g_hurtbox_said = false;
  frame();   // (A step 4)
  frame();   // (A step 5)
  frame();   // (A step 6: the call site is not the known code)
  CHECK(!truthy(ma, "late") && g_hurtbox_live.load() == 0 && has("is not the known code: no hurt boxes"),
        "hurtbox: an unknown call site: nil, said in the log");
  ev_stage_end();
  g_mock_hb_site = true;
  run("");
  CHECK(g_hurtbox_live.load() == 0, "hurtbox: nothing left after the mods go");
  if (g_fail) printf("%s", g_log.c_str());
}

static void test_hurtbox_wasm() {
  players_reset();
  g_game.hurtbox_site = &mock_hurtbox_site, g_mock_hb_site = true;
  g_p[0].local = 1, g_p[1].local = 0;
  std::string d = mod_dir("ghurtw");
  write_text(d + "\\behaviour.txt", "api 1\nwasm main\n");
  std::string wasm = read_text("out/hurtbox.wasm");
  CHECK(wasm.size() > 8, "hurtbox wasm: the module was built");
  write_text(d + "\\main.wasm", wasm);
  g_wants_hurtbox = false;
  CHECK(run("ghurtw") == 1 && g_wants_hurtbox.load(), "hurtbox wasm: the mod loads; importing hurtbox wants the row");
  LoadedMod* m = find("ghurtw");
  if (!m || m->mod.off.load() || !m->nwasm) return (void)printf("%s", g_log.c_str());
  ev_stage_enter(); ev_stage_start();
  frame();   // (1: a replace box with a crouch box, then a grow box without one)
  uint8_t mode = 9;
  bool crouch = true;
  CHECK(has("hurtbox: 1 1") && hb_left(0, &mode, &crouch) == -3 && mode == HB_GROW && !crouch,
        "hurtbox wasm: replace and grow (NaN: no crouch box)");
  frame();   // (2: the grow box withdrawn)
  CHECK(has("withdraw: 1 0") && hb_left(0, &mode, &crouch) == -12 && mode == HB_REPLACE && crouch,
        "hurtbox wasm: withdraw: the replace box again; a second withdraw is 0");
  ev_stage_end(), ev_stage_enter(), ev_stage_start();
  frame();   // (3: a call with the player of the stage before: 0, no trap)
  CHECK(has("gone: 0") && !m->mod.off.load(), "hurtbox wasm: a player who has gone gives 0, the mod stays on");
  frame();   // (4: an inverted box traps)
  CHECK(m->mod.off.load() && std::isnan(hb_left(0)), "hurtbox wasm: an inverted box traps; its boxes go");
  ev_stage_end();
  run("");
}

// --- phase 2: touch boxes (bh_hurtbox.h hurtbox_touch_scan over bh_colview.h's capture; colview.h fills the source
// class and attacker in game, here the records are made directly) ---
static const char kTouchA[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "ok" or tostring(e) end
step, hits = 0, {}
hod.on("hurtbox_touch", function(h, a, k)
  local who = h == t1 and "t1" or h == t2 and "t2" or "?"
  hits[#hits + 1] = who .. ":" .. k .. ":" .. (a == nil and "nil" or a == P1 and "p1" or "other")
end)
hod.on("after_update", function(p)
  if p.index == 1 then P1 = p return end
  step = step + 1
  if step == 1 then
    t1 = hod.hurtbox{owner = p, box = {-10, -40, 10, 0}, mode = "touch"}
    t2 = hod.hurtbox{owner = p, box = {20, -40, 40, 0}, mode = "touch", team = "player", ["repeat"] = 0}
    e_team = err(function() hod.hurtbox{owner = p, box = {-1, -2, 1, -1}, mode = "touch", team = "foe"} end)
    e_rep = err(function() hod.hurtbox{owner = p, box = {-1, -2, 1, -1}, mode = "touch", ["repeat"] = 6} end)
    e_rep_mode = err(function() hod.hurtbox{owner = p, box = {-1, -2, 1, -1}, ["repeat"] = 1} end)
    e_crouch = err(function() hod.hurtbox{owner = p, box = {-1, -2, 1, -1}, mode = "touch", crouch = {-1, -2, 1, -1}} end)
    e_box = err(function() hod.hurtbox{owner = p, box = {1, -2, -1, -1}, mode = "touch"} end)
    n_more, last = 0, "set"
    for i = 1, 15 do
      if hod.hurtbox{owner = p, box = {-1, -500, 1, -499}, mode = "touch"} then n_more = n_more + 1 else last = "nil" end
    end
  elseif step == 4 then
    w_t1 = hod.withdraw(t1)
  end
end)
)";

static void touch_rec(uint32_t shape, uint32_t flags, float x0, float y0, float x1, float y1, uint32_t src, uint8_t cls,
                      uint32_t who, uint8_t who_kind) {
  bhcv::Rec r = {};
  r.kind = 1, r.flags = flags, r.shape = shape;
  r.v[0] = r.bx0 = x0, r.v[1] = r.by0 = y0, r.v[2] = r.bx1 = x1, r.v[3] = r.by1 = y1;
  r.src = src, r.cls = cls, r.who = who, r.who_kind = who_kind;
  bhcv::record(g_frame_no.load(), r);
}
// The capture of one frame around player 0 (feet 100, 220, facing right): t1 covers x 90-110, t2 x 120-140
static void touch_frame_recs() {
  bhcv::reset();
  touch_rec(0x9100, 0x800200C1u, 95, 190, 105, 200, 0x11, 6, g_p[1].guest, 1);   // P1's whip: t1 "weapon"
  touch_rec(0x9200, 0x800200C1u, 95, 190, 105, 200, 0x12, 6, g_p[0].guest, 1);   // the owner's own whip: never
  touch_rec(0x9300, 0x40020901u, 125, 200, 130, 205, 0x13, 5, 0x5000, 2);        // an enemy shot: t2 "shot"
  touch_rec(0x9400, 0x00000002u, 135, 210, 138, 230, 0, 0, 0, 0);                // a hazard: t2 "hazard", nil
  touch_rec(0x9500, 0x40020901u, 92, 200, 96, 204, 0x15, 5, 0x5000, 2);          // a shot in t1: t1 is team enemy
  touch_rec(0x9600, 0x80000802u, 100, 150, 104, 179, 0x16, 4, g_p[1].guest, 1);  // above t1 (y 180-220): no touch
  touch_rec(0x9700, 0x00000001u, 100, 200, 104, 204, 0x17, bhcv::kClsStrike, g_p[1].guest, 1);   // a strike: t1
  touch_rec(0x9800, 0x40000011u, 300, 200, 310, 210, 0x18, 3, 0x5000, 2);        // an enemy body far away
}

static void test_hurtbox_touch_lua() {
  players_reset();
  g_p[0].local = 1, g_p[1].local = 0;
  std::string a = mod_dir("gtouch");
  write_text(a + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(a + "\\main.lua", kTouchA);
  g_wants_colview = false;
  CHECK(run("gtouch") == 1 && g_wants_colview.load(), "hurtbox touch: loads; naming hurtbox and touch wants the capture");
  LoadedMod* ma = find("gtouch");
  if (!ma || !ma->lua) return (void)printf("%s", g_log.c_str());
  auto hits = [&]() {
    std::string s;
    lua_State* L = ma->lua->L;
    lua_getglobal(L, "hits");
    for (lua_Integer i = 1; lua_istable(L, -1) && i <= (lua_Integer)luaL_len(L, -1); i++) {
      lua_rawgeti(L, -1, i);
      s += lua_tostring(L, -1) ? lua_tostring(L, -1) : "?";
      s += " ";
      lua_pop(L, 1);
    }
    lua_pop(L, 1);
    return s;
  };
  ev_stage_enter(); ev_stage_start();
  bhcv::reset();
  frame();   // (step 1: the boxes; nothing captured)
#ifdef HOD_FORK_HOST
  const int touches = 17;
  CHECK(g_touch_live.load() == 17 && gstr(ma, "last") == "set", "hurtbox touch: a 17th of one mod (OpenHoD)");
#else
  const int touches = 16;
  CHECK(g_touch_live.load() == 16 && gstr(ma, "last") == "nil", "hurtbox touch: 16 a mod; the 17th is nil");
#endif
  CHECK(gstr(ma, "e_team").find("team must be \"enemy\" or \"player\"") != std::string::npos &&
            gstr(ma, "e_rep").find("repeat must be a number from 0 to 5") != std::string::npos &&
            gstr(ma, "e_crouch").find("crouch is not for mode = \"touch\"") != std::string::npos &&
            gstr(ma, "e_box").find("box must be {l, t, r, b}") != std::string::npos,
        "hurtbox touch: a bad team, repeat, crouch or box raises");
  CHECK(gstr(ma, "e_rep_mode").find("hurtbox:") != std::string::npos, "hurtbox touch: repeat only with mode = \"touch\"");
  CHECK(bhcv::armed(GetTickCount64()), "hurtbox touch: a live touch box keeps the capture armed");
  touch_frame_recs();
  frame();   // (step 2: the capture)
  std::string h = hits();
  CHECK(h == "t1:weapon:p1 t1:strike:p1 t2:shot:other t2:hazard:nil ",   // (box by box, records in order)
        (std::string("hurtbox touch: team, kind, attacker, the owner's own whip left out (") + h + ")").c_str());
  touch_frame_recs();
  frame();   // (step 3: the same sources again: t1 within its 0.5 s, t2 repeat 0)
  h = hits();
  CHECK(h == "t1:weapon:p1 t1:strike:p1 t2:shot:other t2:hazard:nil t2:shot:other t2:hazard:nil ",
        (std::string("hurtbox touch: repeat 0.5 holds a source back, repeat 0 reports it again (") + h + ")").c_str());
  bhcv::reset();
  frame();   // (step 4: t1 withdrawn; nothing captured)
  h = hits();
  lua_getglobal(ma->lua->L, "w_t1");
  bool w = lua_toboolean(ma->lua->L, -1);
  lua_pop(ma->lua->L, 1);
  CHECK(w && g_touch_live.load() == touches - 1, "hurtbox touch: hod.withdraw takes a touch box");
  ma->mod.off.store(true);
  touch_frame_recs();
  frame();
  CHECK(hits().size() == h.size(), "hurtbox touch: a mod that is off hears nothing");
  ma->mod.off.store(false);
  ev_stage_end();
  CHECK(g_touch_live.load() == 0, "hurtbox touch: cleared at the stage's end");
  run("");
  bhcv::reset();
  if (g_fail) printf("%s", g_log.c_str());
}

#ifdef HOD_FORK_HOST
// 600 sources in one touch box (64 before): each reported once in the box's repeat time, also those behind the 64th
static void test_hurtbox_touch_many() {
  players_reset();
  g_p[0].local = 1, g_p[1].local = 0;
  std::string a = mod_dir("gtouchm");
  write_text(a + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(a + "\\main.lua", "n = 0\nhod.on('hurtbox_touch', function() n = n + 1 end)\nhod.on('after_update', function(p)\n"
                              "  if p.index == 0 and not t then t = hod.hurtbox{owner = p, box = {-10, -40, 10, 0}, mode = 'touch', ['repeat'] = 5} end\nend)\n");
  CHECK(run("gtouchm") == 1, "hurtbox touch: the mod with one box loads");
  LoadedMod* m = find("gtouchm");
  if (!m || !m->lua) return (void)printf("%s", g_log.c_str());
  ev_stage_enter(); ev_stage_start();
  frame();
  for (int k = 0; k < 4; k++) {
    bhcv::reset();
    for (uint32_t i = 0; i < 600; i++) touch_rec(0x20000 + 4 * i, 0x00000001u, 100, 200, 104, 204, 0x20000 + i, bhcv::kClsStrike, g_p[1].guest, 1);
    frame();
  }
  frame();
  lua_getglobal(m->lua->L, "n");
  CHECK(lua_tointeger(m->lua->L, -1) == 600, "hurtbox touch: 600 sources in one box, each reported once");
  lua_pop(m->lua->L, 1);
  ev_stage_end();
  run("");
  bhcv::reset();
}
#endif

static void test_hurtbox_touch_wasm() {
  players_reset();
  g_p[0].local = 1, g_p[1].local = 0;
  std::string d = mod_dir("gtouchw");
  write_text(d + "\\behaviour.txt", "api 1\nwasm main\n");
  std::string wasm = read_text("out/hurtbox_touch.wasm");
  CHECK(wasm.size() > 8, "hurtbox touch wasm: the module was built");
  write_text(d + "\\main.wasm", wasm);
  g_wants_colview = false;
  CHECK(run("gtouchw") == 1 && g_wants_colview.load(), "hurtbox touch wasm: loads; importing hurtbox_touch wants the capture");
  LoadedMod* m = find("gtouchw");
  if (!m || m->mod.off.load() || !m->nwasm) return (void)printf("%s", g_log.c_str());
  ev_stage_enter(); ev_stage_start();
  bhcv::reset();
  frame();   // (1: the box)
  touch_frame_recs();
  frame();   // (2: P1's whip (kind 0) and the strike (2), each with an attacker)
  CHECK(has("touch: 1 0 1") && has("touch: 1 2 1") && !has("touch: 1 3"),
        "hurtbox touch wasm: hurtbox_touch(h, attacker, kind 0-7)");
  ev_stage_end(), ev_stage_enter(), ev_stage_start();
  frame();   // (3: a call with the player of the stage before: 0, no trap)
  CHECK(has("gone: 0") && !m->mod.off.load(), "hurtbox touch wasm: a player who has gone gives 0, the mod stays on");
  frame();   // (4: a bad team)
  CHECK(m->mod.off.load(), "hurtbox touch wasm: a bad team traps");
  ev_stage_end();
  run("");
  bhcv::reset();
}
