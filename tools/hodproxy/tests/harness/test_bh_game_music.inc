// hod.music, hod.music_now, hod.stage (music zones, 2026-12-02; bh_sound.h), included by test_bh_game.cpp after
// test_bh_game_shield.inc (its helpers): the mock bridge stands in for the game's music manager.

static std::vector<std::string> g_music_calls;
static std::string g_music_playing = "BGM_1_1";
static bool g_music_busy = false;
static int mock_music(void* ctx, uint8_t* base, const char* cue) {
  if (base != g_fake_base || ctx != &g_ctx_tag) return -1;
  g_music_calls.push_back(cue);
  if (!strcmp(cue, "NO_SUCH")) return 0;
  if (g_music_busy) return -1;
  g_music_playing = cue;
  return 1;
}
static bool mock_music_now(uint8_t* base, char* out, size_t n) {
  if (base != g_fake_base || g_music_playing.empty()) return false;
  snprintf(out, n, "%s", g_music_playing.c_str());
  return true;
}
static bool mock_stage_name(uint8_t* base, char* out, size_t n) {
  if (base != g_fake_base || !g_stage) return false;
  snprintf(out, n, "stage31_99");
  return true;
}

static const char kMusicLua[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "" or tostring(e) end
step = 0
hod.on("after_update", function(p, dt)
  if p.index ~= 0 then return end
  if step == 1 then
    st = hod.stage()
    now0 = hod.music_now()
    r1 = hod.music("BGM_DLC01_05")
    now1 = hod.music_now()
    r2 = hod.music("NO_SUCH")
    r3 = hod.music("BGM_1_B1")
    r4 = hod.music("BGM_1_1")
    r5 = hod.music("BGM_1_1")   -- (the 5th call this frame: not now)
    e_bad = err(function() hod.music("bad name!") end)
    e_long = err(function() hod.music(string.rep("A", 64)) end)
    e_num = err(function() hod.music() end)
  elseif step == 2 then
    busy = hod.music("BGM_1_B1")
  end
end)
)";

static void test_music_lua() {
  players_reset();
  g_stage = true;
  g_game.music = &mock_music, g_game.music_now = &mock_music_now, g_game.stage_name = &mock_stage_name;
  std::string d = mod_dir("music");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", kMusicLua);
  CHECK(run("music") == 1, "music: the mod loads");
  LoadedMod* m = find("music");
  if (!m || !m->lua) return;
  lua_State* L = m->lua->L;
  ev_stage_enter(); ev_stage_start();
  frame();
  g_music_calls.clear();
  luaL_dostring(L, "step = 1");
  frame();
  auto boolean = [&](const char* n) {
    lua_getglobal(L, n);
    int v = lua_type(L, -1) == LUA_TBOOLEAN ? lua_toboolean(L, -1) : lua_isnil(L, -1) ? -1 : -2;
    lua_pop(L, 1);
    return v;
  };
  CHECK(gstr(m, "st") == "stage31_99", "stage: the stage's name");
  CHECK(gstr(m, "now0") == "BGM_1_1" && gstr(m, "now1") == "BGM_DLC01_05", "music_now: the cue playing, before and after");
  CHECK(boolean("r1") == 1 && boolean("r3") == 1 && boolean("r4") == 1, "music: true when the game switches");
  CHECK(boolean("r2") == 0, "music: false for a cue the game has no track of");
  CHECK(boolean("r5") == -1, "music: nil past 4 calls in one frame");
  CHECK(g_music_calls.size() == 4 && g_music_calls[0] == "BGM_DLC01_05" && g_music_calls[1] == "NO_SUCH",
        "music: the bridge gets the cue names (4 calls)");
  CHECK(gstr(m, "e_bad").find("[A-Za-z0-9_]") != std::string::npos &&
            gstr(m, "e_long").find("1-63") != std::string::npos && !gstr(m, "e_num").empty(),
        "music: a bad cue raises");
  size_t before = g_music_calls.size();
  luaL_dostring(L, "outside = hod.music('BGM_1_B1'); outside_set = true");   // (no game scope here)
  CHECK(boolean("outside_set") == 1 && boolean("outside") == -1 && g_music_calls.size() == before,
        "music: nil outside a hook that runs game code (no call made)");
  g_music_busy = true;
  luaL_dostring(L, "step = 2");
  frame();
  CHECK(boolean("busy") == -1, "music: nil while the game says not now");
  g_music_busy = false;
  g_stage = false;
  luaL_dostring(L, "st = hod.stage()");
  CHECK(boolean("st") == -1, "stage: nil without a stage");
  g_stage = true;
}

// The Music zones game mod's own script (tools/modloader/builtin/music-zones/music_zones.lua) on the mock bridge:
// player 0 (this machine's, at x = 100 + g_x_shift, y 200) walks through the zones; player 1 (remote, x 300 + shift)
// stands in a zone of its own that must never switch this machine's music.
static void test_music_zones_script() {
  players_reset();
  g_stage = true;
  g_x_shift = 0;
  g_music_busy = false;
  g_music_playing = "BGM_1_1";
  g_game.music = &mock_music, g_game.music_now = &mock_music_now, g_game.stage_name = &mock_stage_name;
  std::string d = mod_dir("musiczones");
  write_text(d + "/behaviour.txt", "api 1\nlua main\ndata zones\n");
  write_text(d + "/main.lua", read_text("../../../../tools/modloader/builtin/music-zones/music_zones.lua"));
  write_text(d + "/zones.json",
             "{\"stages\": {\"stage31_99\": ["
             "{\"x\": 0, \"y\": 0, \"w\": 150, \"h\": 400, \"cue\": \"Z_A\"},"
             "{\"x\": 150, \"y\": 0, \"w\": 100, \"h\": 400, \"cue\": \"Z_B\"},"
             "{\"x\": 120, \"y\": 0, \"w\": 60, \"h\": 400, \"cue\": \"Z_C\"},"
             "{\"x\": 280, \"y\": 0, \"w\": 50, \"h\": 400, \"cue\": \"Z_R\"}],"
             " \"stage01_00\": [{\"x\": 0, \"y\": 0, \"w\": 4000, \"h\": 4000, \"cue\": \"Z_OTHER\"}]}}");
  CHECK(run("musiczones") == 1, "music zones: the mod loads");
  LoadedMod* m = find("musiczones");
  if (!m || !m->lua) return;
  ev_stage_enter(); ev_stage_start();
  g_music_calls.clear();
  auto step = [&](double shift, int frames = 1) {
    g_x_shift = shift;
    for (int i = 0; i < frames; i++) frame();
  };
  auto calls = [&]() {
    std::string s;
    for (auto& c : g_music_calls) s += (s.empty() ? "" : ",") + c;
    return s;
  };
  step(0, 3);   // (x 100: zone A, entered once)
  CHECK(calls() == "Z_A", "music zones: walking into a zone asks for its track once");
  step(30, 2);  // (x 130: zone C, listed after A, wins where they overlap)
  step(60, 2);  // (x 160: still C)
  step(90, 2);  // (x 190: zone B)
  step(400, 2); // (x 500: no zone: the music stays)
  if (calls() != "Z_A,Z_C,Z_B") printf("music zones: calls %s\n", calls().c_str());
  CHECK(calls() == "Z_A,Z_C,Z_B", "music zones: each zone entered once, the last listed on top");
  CHECK(g_music_playing == "Z_B", "music zones: walking out keeps the music");
  g_music_calls.clear();
  g_music_busy = true;   // (the game says "not now": the intro, a jingle, a switch under way)
  step(0, 3);
  CHECK(g_music_calls.size() == 3 && g_music_playing == "Z_B", "music zones: \"not now\" is asked again each update");
  g_music_busy = false;
  step(0, 3);
  CHECK(g_music_calls.size() == 4 && g_music_playing == "Z_A", "music zones: then switched once, and not asked again");
  bool remote = false;
  for (auto& c : g_music_calls) remote |= c == "Z_R";
  CHECK(!remote, "music zones: another machine's player never switches this machine's music");
  // a new stage with no zones of its own (another stage name): nothing
  g_music_calls.clear();
  ev_stage_enter(); ev_stage_start();
  g_stage = false;   // (no stage name yet: the script asks again later)
  step(0, 2);
  CHECK(g_music_calls.empty(), "music zones: nothing without a stage name");
  g_stage = true;
  step(0, 2);
  CHECK(calls() == "Z_A", "music zones: a new stage starts with no zone entered");
  g_x_shift = 0;
}

#include "../../../../tools/hodproxy/musicstate.h"
// The music manager's states (tools/hodproxy/musicstate.h, MUSIC_SWITCH.md "States"; 2026-12-04): when a switch may
// act, what happens to the borrowed slot, and the track hod.music_now names. Pure: no game.
static void test_music_states() {
  using namespace musicstate;
  CHECK(!can_switch(kNone, 5) && !can_switch(kStageLoading, 5) && !can_switch(kFading, 5) && !can_switch(kLoading, 5),
        "music states: no switch with no stage, while the stage's bank loads, fading or loading a track");
  CHECK(can_switch(kStage, 0) && can_switch(kStage, 7) && !can_switch(kStage, -1),
        "music states: 2 switches once the stage's own music plays (+76 >= 0), not in the intro (-1)");
  CHECK(can_switch(kSwitched, -1) && can_switch(kSwitched, 3), "music states: 5 (a switched track) switches");
  CHECK(!can_switch(6, 3) && !can_switch(7, 3) && !can_switch(15, 3), "music states: stop and the jingles (6-15): no");
  CHECK(settle(kFading) == kWait, "music states: settle: 3 still fading waits");
  CHECK(settle(kLoading) == kPutBack && settle(kSwitched) == kPutBack && settle(15) == kPutBack,
        "music states: settle: 4 and on put the slot back");
  CHECK(settle(kNone) == kDrop && settle(kStageLoading) == kDrop && settle(kStage) == kDrop,
        "music states: settle: 0-2 (cleared, a stage restarted) keep the stage's own slots");
  CHECK(now_track(kLoading, 9, -1, 1, 2, 3) == 9 && now_track(kSwitched, 9, -1, 1, 2, 3) == 9,
        "music states: now: 4 and 5 name +76");
  CHECK(now_track(kStage, 4, 0, 1, 2, 3) == 4 && now_track(kStage, -1, 0, 1, 2, 3) == -1,
        "music states: now: 2 names the stage's track once it plays, none in the intro");
  CHECK(now_track(kFading, 9, -1, 1, 2, 3) == 1 && now_track(kFading, 9, 0, 1, 2, 3) == 2 &&
            now_track(kFading, 9, 1, 1, 2, 3) == 3 && now_track(kFading, 9, 2, 1, 2, 3) == -1,
        "music states: now: 3 names the slot being switched to (stage, boss, extra; another: none)");
  CHECK(now_track(kNone, 9, 0, 1, 2, 3) == -1 && now_track(kStageLoading, 9, 0, 1, 2, 3) == -1 &&
            now_track(6, 9, 0, 1, 2, 3) == -1,
        "music states: now: none in 0, 1 and 6-15");
}

// The Music zones script against the body box (version 3, 2026-12-05) and its two fallbacks. Player 0's mock body box
// is x (100 + g_x_shift) +-10, y 180-220 (feet 220, centre 200; the box's edges are its last pixels). Zones, 40 px wide
// each with gaps between them: one at the feet (y 215-225), the middle (195-205), the head (175-185), one ending just
// above the head (160-180: the box's top 180 is not inside [160, 180)), and a full-height one at x 1400 reached only
// by the box's right edge. old: 0 = this proxy, 1 = no box fields (2026-12-04's: the feet), 2 = no feet either (p.x /
// p.y): hod.get raises on those names, as an older proxy's does.
static std::string music_zones_body_run(int old) {
  players_reset();
  g_stage = true;
  g_x_shift = 0;
  g_music_busy = false;
  g_music_playing = "BGM_1_1";
  g_game.music = &mock_music, g_game.music_now = &mock_music_now, g_game.stage_name = &mock_stage_name;
  std::string d = mod_dir(old == 0 ? "mzbody" : old == 1 ? "mzfeet" : "mzxy");
  std::string pre;
  if (old) {
    pre = "local real_get = hod.get\n"
          "local hide = {box_left = true, box_top = true, box_right = true, box_bottom = true";
    pre += old == 2 ? ", feet_x = true, feet_y = true}\n" : "}\n";
    pre += "hod.get = function(o, k, ...) if hide[k] then error('hod.get: unknown field ' .. k) end "
           "return real_get(o, k, ...) end\n";
  }
  write_text(d + "/behaviour.txt", "api 1\nlua main\ndata zones\n");
  write_text(d + "/main.lua", pre + read_text("../../../../tools/modloader/builtin/music-zones/music_zones.lua"));
  write_text(d + "/zones.json",
             "{\"stages\": {\"stage31_99\": ["
             "{\"x\": 1000, \"y\": 215, \"w\": 40, \"h\": 10, \"cue\": \"Z_FEET\"},"
             "{\"x\": 1100, \"y\": 195, \"w\": 40, \"h\": 10, \"cue\": \"Z_MID\"},"
             "{\"x\": 1200, \"y\": 175, \"w\": 40, \"h\": 10, \"cue\": \"Z_HEAD\"},"
             "{\"x\": 1300, \"y\": 160, \"w\": 40, \"h\": 20, \"cue\": \"Z_ABOVE\"},"
             "{\"x\": 1400, \"y\": 0, \"w\": 40, \"h\": 400, \"cue\": \"Z_SIDE\"}]}}");
  CHECK(run(old == 0 ? "mzbody" : old == 1 ? "mzfeet" : "mzxy") == 1, "music zones body: the mod loads");
  ev_stage_enter(); ev_stage_start();
  g_music_calls.clear();
  auto at = [&](double centre) {   // (player 0's centre x, two updates there)
    g_x_shift = centre - 100;
    for (int i = 0; i < 2; i++) frame();
  };
  at(1020), at(1070);   // (the feet zone, then a gap)
  at(1120), at(1170);   // (the middle)
  at(1220), at(1270);   // (the head)
  at(1320), at(1360);   // (just above the head)
  at(1385);             // (beside the full-height zone: the box's right edge 1395)
  at(1390);             // (its right edge 1400: in)
  std::string s;
  for (auto& c : g_music_calls) s += (s.empty() ? "" : ",") + c;
  ev_stage_end();
  g_x_shift = 0;
  return s;
}
static void test_music_zones_body() {
  std::string s = music_zones_body_run(0);
  if (s != "Z_FEET,Z_MID,Z_HEAD,Z_SIDE") printf("music zones body: calls %s\n", s.c_str());
  CHECK(s == "Z_FEET,Z_MID,Z_HEAD,Z_SIDE",
        "music zones body: zones at the feet, the middle and the head switch; one ending above the head doesn't; one "
        "beside the body once the box's edge reaches it");
}
static void test_music_zones_old_proxy(bool feet) {
  std::string s = music_zones_body_run(feet ? 1 : 2);
  // feet only (x 100 + shift, y 220): the feet zone only; p.x / p.y (y 200): the middle zone only. A point never
  // reaches the side zone (the centre stops at 1390)
  const char* want = feet ? "Z_FEET" : "Z_MID";
  if (s != want) printf("music zones old proxy (%s): calls %s\n", feet ? "feet" : "x/y", s.c_str());
  CHECK(s == want, feet ? "music zones: a proxy without the box fields falls back to the feet (the feet zone only)"
                        : "music zones: a proxy without the feet falls back to p.x / p.y (the middle zone only)");
}
