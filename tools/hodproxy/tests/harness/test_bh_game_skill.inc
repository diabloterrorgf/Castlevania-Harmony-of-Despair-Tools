// Familiars G6, G7, G8 (bh_skill_api.h): hod.has_status / cure_status (the status query and the deferred Remedy cure),
// hod.cast_skill (the skill factory for a player, only from its own update), hod.soul_orb and hod.exists, against the
// mock bridge, in Lua and WebAssembly. Included by test_bh_game.cpp after test_bh_game_boxes.inc (its enemy boxes give
// the enemy handles).
static uint32_t g_status[2];   // (per fake player: bit s = has status s)
static uint32_t g_immune;      // (hod.add_status: bit s = the game refuses status s)
static std::vector<ShotSpawn> g_casts;
static std::vector<uint32_t> g_cast_players;
static uint32_t g_orb_args[2];
static double g_orb_xy[2];
static uint32_t g_next_object = 0x7000;
static std::vector<uint32_t> g_live_objects;
static FakeP* fake_any(uint32_t g) { return fake(g); }
static uint32_t mock_cast_skill(void*, uint8_t* base, uint32_t player, const ShotSpawn& r) {
  if (base != g_fake_base || !fake_any(player)) return 0;
  if (ts()->game_ctx) g_open_during_call++;
  g_casts.push_back(r);
  g_cast_players.push_back(player);
  if (r.kind == 9) return 0;   // (the mock's "resources not loaded")
  g_live_objects.push_back(g_next_object);
  if (g_next_object == 0x7000) obj_push(EV_SPAWN, 0x7000, K_SHOT);   // (the insert hook's event, during the call)
  return g_next_object += 0x100, g_next_object - 0x100;
}
static uint32_t mock_soul_orb(void*, uint8_t* base, uint32_t enemy, uint32_t player, double x, double y) {
  if (base != g_fake_base || !fake_any(player)) return 0;
  if (ts()->game_ctx) g_open_during_call++;
  g_orb_args[0] = enemy, g_orb_args[1] = player, g_orb_xy[0] = x, g_orb_xy[1] = y;
  g_live_objects.push_back(g_next_object);
  return g_next_object += 0x100, g_next_object - 0x100;
}
static int mock_object_kind(uint8_t* base, uint32_t o) {
  if (base != g_fake_base) return -1;
  if (fake_any(o)) return K_PLAYER;
  if (o == 0x5100 || o == 0x5200) return K_ENEMY;
  for (uint32_t x : g_live_objects)
    if (x == o) return o == 0x7000 ? K_SHOT : K_NONE;   // (the first object: a skill object, flagged a shot)
  return -1;
}
static bool skill_status_call(GameFn fn, const uint64_t* args, uint64_t* r3) {   // (mock_call's part for G6)
  FakeP* p = fake((uint32_t)args[0]);
  if (!p) return false;
  uint32_t& st = g_status[p == &g_p[0] ? 0 : 1];
  if (fn == GF_HAS_STATUS) {
    if (r3) *r3 = (st >> args[1]) & 1;
  } else if (args[2] == 1) {   // (the add path: refused for a status in g_immune, as the game's ability 38-40 check)
    if (!((g_immune >> args[1]) & 1)) st |= 1u << args[1];
  } else {
    st &= ~(1u << args[1]);
  }
  return true;
}
static void skills_reset() {
  g_status[0] = 4 | 1, g_status[1] = 2;   // (player 0: poison and stone; player 1: curse)
  g_casts.clear(), g_cast_players.clear(), g_live_objects.clear();
  g_next_object = 0x7000;
  g_orb_args[0] = g_orb_args[1] = 0;
}

static const char kSkillsLua[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "ok" or tostring(e):gsub("^.-hod%.", "hod.") end
step = 0
hod.on("after_update", function(p)
  if p.index ~= 0 then P1 = p return end
  P0 = p
  if step == 1 then
    st_p, st_s, st_c, st_n = hod.has_status(p, "poison"), hod.has_status(p, 2), hod.has_status(p, "curse"), 0
    st_remote = P1 and hod.has_status(P1, "curse")
    cure1 = hod.cure_status(p, "stone")
    cure2 = hod.cure_status(p, "curse")
    still_stone = hod.has_status(p, "stone")
    cure_remote = P1 and hod.cure_status(P1, "curse")
    S = hod.cast_skill{player = p, kind = "spell", index = 2, level = 3}
    S2 = hod.cast_skill{player = p, kind = 4, index = 7, x = 5, y = 6, dir = -1}
    S9 = hod.cast_skill{player = p, kind = "union", index = 0}
    S_remote = P1 and hod.cast_skill{player = P1, kind = 8, index = 2}
    s_exists, s2_exists = hod.exists(S), hod.exists(S2)
    local B = hod.enemy_boxes{x = 100, y = 200, hw = 50, hh = 40}
    E = B[1].enemy
    O = hod.soul_orb(E, p, 11, 12)
    o_exists = hod.exists(O)
    O_remote = P1 and hod.soul_orb(E, P1, 1, 2)
    p_exists, e_exists, nil_exists = hod.exists(p), hod.exists(E), hod.exists(nil)
    e_st1 = err(function() hod.has_status(p, "sleep") end)
    e_st2 = err(function() hod.has_status(5, 0) end)
    e_st3 = err(function() hod.cure_status(p, 3) end)
    e_cs1 = err(function() hod.cast_skill{player = p, kind = 8} end)
    e_cs2 = err(function() hod.cast_skill{player = p, kind = 12, index = 0} end)
    e_cs3 = err(function() hod.cast_skill{player = p, kind = 8, index = 0, dir = 2} end)
    e_cs4 = err(function() hod.cast_skill{player = p, kind = 8, index = 0, power = 2} end)
    e_cs5 = err(function() hod.cast_skill{player = E, kind = 8, index = 0} end)
    e_so1 = err(function() hod.soul_orb(p, p, 1, 2) end)
    e_so2 = err(function() hod.soul_orb(E, E, 1, 2) end)
    e_so3 = err(function() hod.soul_orb(E, p, "x", 2) end)
    e_ex = err(function() hod.exists(5) end)
    e_mast = err(function() hod.add_mastery(p, "spell", 2, 1) end)
    ok_mast = err(function() hod.add_mastery(p, "beast", 1, 1) end)
  elseif step == 2 then
    s_after_drain = hod.exists(S)
    after_c = hod.has_status(p, "stone")
    after_p = hod.has_status(p, "poison")
  end
end)
hod.on("frame", function()
  if step == 1 and P0 then outside = hod.cast_skill{player = P0, kind = 8, index = 2} end
end)
)";

static void test_skills_lua() {
  players_reset();
  boxes_answer_reset();
  skills_reset();
  std::string d = mod_dir("gskills");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", kSkillsLua);
  CHECK(run("gskills") == 1, "skills lua: the mod loads");
  LoadedMod* m = find("gskills");
  if (!m || !m->lua) return (void)printf("%s", g_log.c_str());
  lua_State* L = m->lua->L;
  auto boolean = [&](const char* n) {
    lua_getglobal(L, n);
    int v = lua_type(L, -1) == LUA_TBOOLEAN ? lua_toboolean(L, -1) : lua_isnil(L, -1) ? -1 : -2;
    lua_pop(L, 1);
    return v;
  };
  auto has_s = [&](const char* n, const char* part) { return gstr(m, n).find(part) != std::string::npos; };
  ev_stage_enter(); ev_stage_start();
  frame();
  lua_pushinteger(L, 1), lua_setglobal(L, "step");
  frame();
  CHECK(boolean("st_p") == 1 && boolean("st_s") == 1 && boolean("st_c") == 0 && boolean("st_remote") == 1,
        "has_status: the query's answer by name or number, any player");
  int q = count(GF_HAS_STATUS);
  CHECK(q >= 4, "has_status: a game call each");
  CHECK(boolean("cure1") == 1 && boolean("cure2") == 1 && boolean("cure_remote") == 0,
        "cure_status: queued for this machine's player, not a remote one");
  CHECK(boolean("still_stone") == 1, "cure_status: deferred (nothing cured during the handler)");
  CHECK(g_casts.size() == 3 && g_cast_players.size() == 3 && g_cast_players[0] == 0x1000, "cast_skill: three factory calls for p");
  if (g_casts.size() == 3) {
    const ShotSpawn &a = g_casts[0], &b = g_casts[1];
    CHECK(a.kind == 8 && a.id == 2 && a.level == 3 && a.x == 100 && a.y == 200 && a.dir == 1,
          "cast_skill: the game kind of a cast kind name (spell: 8), index, level; x, y and dir default to p's");
    CHECK(b.kind == 2 && b.id == 7 && b.level == 0 && b.x == 5 && b.y == 6 && b.dir == -1, "cast_skill: x, y, dir given");
  }
  CHECK(boolean("S") == -2 && boolean("S2") == -2 && boolean("S9") == -1, "cast_skill: handles; nil when nothing is made");
  CHECK(boolean("S_remote") == -1, "cast_skill: nil for another machine's player (not its update)");
  CHECK(boolean("outside") == -1 && g_casts.size() == 3, "cast_skill: nil outside the player's own update");
  CHECK(boolean("s_exists") == 1 && boolean("s2_exists") == 1, "exists: new objects exist");
  CHECK(boolean("O") == -2 && g_orb_args[0] == 0x5100 && g_orb_args[1] == 0x1000 && g_orb_xy[0] == 11 && g_orb_xy[1] == 12,
        "soul_orb: the enemy's and player's objects and the start point");
  CHECK(boolean("o_exists") == 1 && boolean("O_remote") == -1, "soul_orb: exists; nil for a remote player");
  CHECK(boolean("p_exists") == 1 && boolean("e_exists") == 1 && boolean("nil_exists") == 0, "exists: players, enemies, nil");
  CHECK(has_s("e_st1", "status must be") && has_s("e_st2", "must be a player") && has_s("e_st3", "status must be"),
        "status: bad arguments raise");
  CHECK(has_s("e_cs1", "kind and index are needed") && has_s("e_cs2", "kind must be") && has_s("e_cs3", "dir must be") &&
            has_s("e_cs4", "unknown field 'power'") && has_s("e_cs5", "player must be a player"),
        "cast_skill: bad arguments raise");
  CHECK(has_s("e_so1", "must be an enemy") && has_s("e_so2", "must be a player") && has_s("e_so3", "x and y must be"),
        "soul_orb: bad arguments raise");
  CHECK(has_s("e_ex", "must be a handle"), "exists: a number raises");
  CHECK(has_s("e_mast", "earns no mastery") && gstr(m, "ok_mast") == "ok", "add_mastery: only kinds the game counts");
  lua_pushinteger(L, 2), lua_setglobal(L, "step");
  frame();
  CHECK(count(GF_CURE_STATUS) == 1, "cure_status: the drain cures only a status p has (stone, not curse)");
  bool stone = false;
  for (auto& c : g_calls)
    if (c.fn == GF_CURE_STATUS) stone = c.a[0] == 0x1000 && c.a[1] == 2 && c.a[2] == 0 && c.f1 == 0;
  CHECK(stone, "cure_status: the Remedy call (p, status, 0; f1 0)");
  CHECK(boolean("after_c") == 0 && boolean("after_p") == 1, "cure_status: stone gone, poison kept");
  CHECK(boolean("s_after_drain") == 1, "cast_skill: its spawn event, drained at the next frame, adopts the handle");
  g_live_objects.clear();   // (the game destroyed them)
  lua_getglobal(L, "O");
  uint64_t oh = lm_to_handle(L, -1, K_NONE);
  lua_pop(L, 1);
  CHECK(oh && !exists_now(oh), "exists: false once the game's table no longer names the object");
  CHECK(oh && !obj_find(0x7200), "exists: an object of no event kind found gone drops its handle");
  obj_push(EV_SPAWN, 0x6600, K_ACTOR);   // (a gimmick: its remove event, queued later, is what releases it)
  frame();
  uint64_t gh = obj_find(0x6600);
  CHECK(gh && !exists_now(gh) && obj_find(0x6600) == gh, "exists: a gone gimmick's handle is left to its remove event");
  ev_stage_end();
  CHECK(oh && !exists_now(oh), "exists: false after the stage");
}

static void test_skills_wasm() {
  players_reset();
  boxes_answer_reset();
  skills_reset();
  std::string d = mod_dir("gskillsw");
  write_text(d + "\\behaviour.txt", "api 1\nwasm main\n");
  std::string wasm = read_text("out/skills.wasm");
  CHECK(wasm.size() > 8, "skills wasm: the module was built");
  write_text(d + "\\main.wasm", wasm);
  CHECK(run("gskillsw") == 1, "skills wasm: the mod loads");
  LoadedMod* m = find("gskillsw");
  if (!m || m->mod.off.load() || !m->nwasm) return (void)printf("%s", g_log.c_str());
  ev_stage_enter(); ev_stage_start();
  frame();
  CHECK(has("skills: status 11 cure 1 skill 11 orb 11 none 0"), "skills wasm: status, cure, a skill object, an orb, exists");
  CHECK(g_casts.size() == 1 && g_casts[0].kind == 8 && g_casts[0].id == 2 && g_casts[0].level == 1 && g_casts[0].dir == 1,
        "skills wasm: cast_skill's arguments reach the factory");
  frame();
  CHECK(m->mod.off.load(), "skills wasm: status 3 traps");
  CHECK(count(GF_CURE_STATUS) == 1, "skills wasm: the cure ran at the drain");
  ev_stage_end();
}

// hod.add_status (status infliction, 2026-12-04): queued like cure_status; at the drain the game's add path (8244DCA0
// flag 1, f1 1), then the timer write (player +2812 / +2816, f32) only when seconds were given and the status took.
struct StatusWrite { uint32_t player, off; int obj, type; double v; };
static std::vector<StatusWrite> g_status_writes;
static double g_stone_left;   // (player 0's +2820, the stone slot the game counts down)
static bool mock_status_host_wr(uint8_t* base, uint32_t player, int obj, uint32_t off, int type, double v) {
  if (base != g_fake_base || !fake(player)) return false;
  g_status_writes.push_back({player, off, obj, type, v});
  if (off == 2820 && obj == 0) g_stone_left = v;
  return true;
}
static bool mock_status_host_rd(uint8_t* base, uint32_t player, int obj, uint32_t off, int type, double* v) {
  if (base != g_fake_base || !fake(player) || obj != 0 || off != 2820 || type != 3) return false;
  *v = g_stone_left;
  return true;
}
static const char kAddStatusLua[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "ok" or tostring(e):gsub("^.-hod%.", "hod.") end
step = 0
hod.on("after_update", function(p)
  if p.index ~= 0 then P1 = p return end
  if step == 1 then
    a1 = hod.add_status(p, "poison", 5)
    a2 = hod.add_status(p, "curse", {seconds = 2.5})
    a3 = hod.add_status(p, 2)
    a4 = hod.add_status(p, "curse", {})
    a_remote = P1 and hod.add_status(P1, "poison")
    during = hod.has_status(p, "poison")
    e1 = err(function() hod.add_status(p, "sleep") end)
    e2 = err(function() hod.add_status(5, 0) end)
    e3 = err(function() hod.add_status(p, "poison", 0) end)
    e4 = err(function() hod.add_status(p, "poison", 4000) end)
    e5 = err(function() hod.add_status(p, "stone", -1) end)
    e6 = err(function() hod.add_status(p, "curse", "x") end)
  elseif step == 2 then
    after_p, after_c, after_s = hod.has_status(p, "poison"), hod.has_status(p, "curse"), hod.has_status(p, "stone")
    i1 = hod.add_status(p, "poison", 9)
  end
end)
)";
static void test_add_status_lua() {
  players_reset();
  boxes_answer_reset();
  skills_reset();
  g_status[0] = 0, g_status[1] = 0, g_immune = 0;
  g_status_writes.clear();
  g_game.host_wr = &mock_status_host_wr;
  std::string d = mod_dir("gaddst");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", kAddStatusLua);
  CHECK(run("gaddst") == 1, "add_status lua: the mod loads");
  LoadedMod* m = find("gaddst");
  if (!m || !m->lua) return (void)(g_game.host_wr = nullptr, printf("%s", g_log.c_str()));
  lua_State* L = m->lua->L;
  auto boolean = [&](const char* n) {
    lua_getglobal(L, n);
    int v = lua_type(L, -1) == LUA_TBOOLEAN ? lua_toboolean(L, -1) : lua_isnil(L, -1) ? -1 : -2;
    lua_pop(L, 1);
    return v;
  };
  auto has_s = [&](const char* n, const char* part) { return gstr(m, n).find(part) != std::string::npos; };
  ev_stage_enter(); ev_stage_start();
  frame();
  lua_pushinteger(L, 1), lua_setglobal(L, "step");
  size_t c0 = g_calls.size();
  frame();
  CHECK(boolean("a1") == 1 && boolean("a2") == 1 && boolean("a3") == 1 && boolean("a4") == 1 && boolean("a_remote") == 0,
        "add_status: queued for this machine's player, not a remote one");
  CHECK(boolean("during") == 0, "add_status: deferred (nothing added during the handler)");
  CHECK(has_s("e1", "status must be") && has_s("e2", "must be a player") && has_s("e3", "seconds must be") &&
            has_s("e4", "seconds must be") && has_s("e5", "seconds must be") && has_s("e6", "seconds must be"),
        "add_status: bad arguments raise");
  int adds = 0;
  bool args_ok = true;
  for (size_t i = c0; i < g_calls.size(); i++)
    if (g_calls[i].fn == GF_CURE_STATUS) {
      adds++;
      args_ok = args_ok && g_calls[i].a[0] == 0x1000 && g_calls[i].a[2] == 1 && g_calls[i].f1 == 1;
    }
  CHECK(adds == 4 && args_ok, "add_status: the drain runs the game's add path (p, status, 1; f1 1) per call");
  CHECK(g_status[0] == 7 && g_status[1] == 0, "add_status: poison, curse and stone on p, nothing on the remote player");
  bool w_p = false, w_c = false;
  for (auto& w : g_status_writes) {
    if (w.off == 2812 && w.v == 5 && w.obj == 0 && w.type == 3) w_p = true;
    if (w.off == 2816 && w.v == 2.5 && w.obj == 0 && w.type == 3) w_c = true;
  }
  CHECK(w_p && w_c && g_status_writes.size() == 2,
        "add_status: seconds set the timer (+2812 poison, +2816 curse, f32); none for nil, {} or stone");
  lua_pushinteger(L, 2), lua_setglobal(L, "step");
  g_status[0] = 0, g_immune = 1;   // (the game refuses poison now: an immunity)
  g_status_writes.clear();
  size_t c1 = g_calls.size();
  frame();
  frame();
  int adds2 = 0;
  for (size_t i = c1; i < g_calls.size(); i++) adds2 += g_calls[i].fn == GF_CURE_STATUS && g_calls[i].a[2] == 1;
  CHECK(adds2 >= 1, "add_status: the refused add still ran the game's add path (step 2 queues one each update)");
  CHECK(boolean("i1") == 1 && !(g_status[0] & 1) && g_status_writes.empty(),
        "add_status: a refused status gets no timer write (the game's immunity holds)");
  ev_stage_end();
  g_game.host_wr = nullptr, g_immune = 0;
}

// Stone with seconds (2026-12-04): +2820 = n, and the engine's stone end cures it (the Remedy call, flag 0) once the
// game's countdown there reaches 0; withdrawn when the stone ends first, dropped at the stage's end.
static const char kStoneEndLua[] = R"(
step = 0
hod.on("after_update", function(p)
  if p.index ~= 0 then return end
  if step == 1 then s1 = hod.add_status(p, "stone", 3) step = 0 end
end)
)";
static void test_add_status_stone_end() {
  players_reset();
  boxes_answer_reset();
  skills_reset();
  g_status[0] = 0, g_status[1] = 0, g_immune = 0, g_stone_left = 0;
  g_status_writes.clear();
  g_game.host_wr = &mock_status_host_wr;
  g_game.host_rd = &mock_status_host_rd;
  std::string d = mod_dir("gstend");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", kStoneEndLua);
  CHECK(run("gstend") == 1, "stone end: the mod loads");
  LoadedMod* m = find("gstend");
  if (!m || !m->lua) return (void)(g_game.host_wr = nullptr, g_game.host_rd = nullptr, printf("%s", g_log.c_str()));
  lua_State* L = m->lua->L;
  auto cures = [&]() {
    int n = 0;
    for (auto& c : g_calls) n += c.fn == GF_CURE_STATUS && c.a[2] == 0 && c.a[1] == 2;
    return n;
  };
  auto arm = [&]() { lua_pushinteger(L, 1), lua_setglobal(L, "step"), frame(); };
  ev_stage_enter(); ev_stage_start();
  frame();
  arm();
  CHECK((g_status[0] & 4) && g_stone_left == 3 && !g_status_writes.empty() && g_status_writes.back().off == 2820 &&
            g_status_writes.back().type == 3 && cures() == 0,
        "stone end: stone with 3 s petrifies and writes +2820 = 3 (f32); not cured yet");
  g_stone_left = 0.5;
  frame();
  CHECK((g_status[0] & 4) && cures() == 0, "stone end: still stone while +2820 is above 0");
  g_stone_left = 0;
  frame();
  CHECK(!(g_status[0] & 4) && cures() == 1, "stone end: at 0 the Remedy call (p, 2, 0) cures it, once");
  g_status[0] |= 4;   // (a later stone with no seconds: a hit's)
  frame();
  frame();
  CHECK((g_status[0] & 4) && cures() == 1, "stone end: disarmed after its cure (a later untimed stone stays)");
  g_status[0] = 0;
  arm();
  g_status[0] &= ~4u;   // (the player mashed out first)
  frame();
  g_status[0] |= 4, g_stone_left = 0;   // (stoned again by a hit, the slot reset)
  frame();
  CHECK((g_status[0] & 4) && cures() == 1, "stone end: withdrawn when the stone ended first");
  g_status[0] = 0;
  arm();
  ev_stage_end();
  ev_stage_enter(); ev_stage_start();
  g_stone_left = 0;
  frame();
  CHECK((g_status[0] & 4) && cures() == 1, "stone end: dropped at the stage's end");
  g_status[0] = 0;
  arm();
  CHECK(!(g_status[1] & 4) && cures() == 1, "stone end: only p (the remote player untouched)");
  m->mod.off.store(true);
  g_stone_left = 0;
  frame();
  CHECK((g_status[0] & 4) && cures() == 1, "stone end: dropped when the mod goes off");
  m->mod.off.store(false);
  ev_stage_end();
  g_game.host_wr = nullptr, g_game.host_rd = nullptr;
}

static void test_add_status_wasm() {
  players_reset();
  boxes_answer_reset();
  skills_reset();
  g_status[0] = 0, g_immune = 0;
  g_status_writes.clear();
  g_game.host_wr = &mock_status_host_wr;
  std::string d = mod_dir("gaddstw");
  write_text(d + "\\behaviour.txt", "api 1\nwasm main\n");
  std::string wasm = read_text("out/addstatus.wasm");
  CHECK(wasm.size() > 8, "add_status wasm: the module was built");
  write_text(d + "\\main.wasm", wasm);
  CHECK(run("gaddstw") == 1, "add_status wasm: the mod loads");
  LoadedMod* m = find("gaddstw");
  if (!m || m->mod.off.load() || !m->nwasm) return (void)(g_game.host_wr = nullptr, printf("%s", g_log.c_str()));
  ev_stage_enter(); ev_stage_start();
  frame();
  CHECK(has("addstatus: 1 1"), "add_status wasm: two calls queued");
  frame();
  CHECK((g_status[0] & 3) == 3 && g_status_writes.size() >= 1 && g_status_writes[0].off == 2812 &&
            g_status_writes[0].v == 7,
        "add_status wasm: poison with 7 s (the timer), curse with the game's time (no write)");
  CHECK(!m->mod.off.load() && (g_status[0] & 4) && g_status_writes.size() == 2 && g_status_writes[1].off == 2820 &&
            g_status_writes[1].v == 3,
        "add_status wasm: stone with 3 s (its timer written)");
  frame();
  CHECK(m->mod.off.load(), "add_status wasm: seconds over an hour trap");
  ev_stage_end();
  g_game.host_wr = nullptr;
}
