// Familiars G3, G5, G11 (FAMILIARS_BEHAVIOUR_PLAN.md §2): bh_boxes.h's table driven directly (the collision-lock
// recording, the query, the strike prepare's aim), then hod.enemy_boxes, hod.owned and hod.strike's target / min_y
// against the bridge, in Lua and WebAssembly. Included by test_bh_game.cpp after test_bh_game_shield.inc.
#include "../../../../tools/hodproxy/behaviour/bh_boxes.h"

static std::vector<EnemyBox> g_boxes_answer;
static double g_boxes_args[4];
static uint32_t g_boxes_only;
static int mock_enemy_boxes(uint8_t* base, double x, double y, double hw, double hh, uint32_t only, EnemyBox* out, int max) {
  if (base != g_fake_base) return 0;
  if (!only) g_boxes_args[0] = x, g_boxes_args[1] = y, g_boxes_args[2] = hw, g_boxes_args[3] = hh;
  g_boxes_only = only;
  int n = 0;
  for (const EnemyBox& e : g_boxes_answer)
    if (n < max && (!only || e.enemy == only)) out[n++] = e;
  return n;
}
static int g_owned_type, g_owned_index;
static int mock_owned(uint8_t* base, int type, int index) {
  if (base != g_fake_base) return -1;
  g_owned_type = type, g_owned_index = index;
  if (type == -1) return index == 77 ? 3 : -1;
  return type == 9 && index == 4 ? 9 : 0;
}

static void test_box_table() {
  using namespace bhbox;
  const uint64_t t0 = 1000000;
  auto rect = [](float x0, float y0, float x1, float y1) {
    Bounds b;
    b.kind = 1, b.x0 = x0, b.y0 = y0, b.x1 = x1, b.y1 = y1, b.cx = (x0 + x1) / 2, b.cy = (y0 + y1) / 2;
    return b;
  };
  auto all = [](uint32_t) { return true; };
  Box out[64];
  const uint32_t A = 0x82001000, B = 0x82001004;
  record(0x10, A, 0x8, rect(100, 50, 140, 90), t0);
  record(0x10, A, 0x8, rect(104, 50, 144, 90), t0 + 5);
  CHECK(query(0, 0, 0, 0, 0x10, t0 + 10, out, 64, all) == 1 && out[0].bd.x0 == 104,
        "boxes: a part that moved under 8 px updates its record");
  record(0x10, A, 0x8, rect(200, 50, 240, 90), t0 + 10);    // (far: a second record of that part)
  record(0x10, B, 0x8, rect(120, 10, 130, 20), t0 + 10);    // (another call site: another part)
  record(0x10, A, 0x18, rect(300, 50, 310, 60), t0 + 10);   // (the guard bit: another part, guarding)
  int n = query(250, 70, 200, 100, 0, t0 + 20, out, 64, all);
  CHECK(n == 4 && out[0].bd.x0 == 200 && out[1].bd.x0 == 300 && out[2].bd.x0 == 104 && out[3].bd.x0 == 120,
        "boxes: nearest the point first");
  CHECK(n == 4 && out[0].part == out[2].part && out[0].part != out[3].part && out[1].part != out[0].part &&
            out[0].part >= 1 && out[3].part >= 1 && out[1].part >= 1,
        "boxes: part is the same for one call site and flags, another for others");
  {   // no count of parts (T-recomp-fork-nolimit-box-parts; before: the 256th pair got 0): each its own number, kept
    bool ok = true;
    std::vector<uint16_t> nr;
    for (int round = 0; round < 2; round++)
      for (uint32_t i = 0; i < 1000; i++) {
        record(0x70, 0x82100000 + 4 * (i / 2), i & 1 ? 0x18 : 0x8, rect(500, 50, 510, 60), t0 + 10);
        uint16_t p = part_locked(0x82100000 + 4 * (i / 2), i & 1 ? 0x18 : 0x8);
        if (!round) nr.push_back(p);
        ok = ok && p == nr[i] && p >= 1 && (!i || p == nr[i - 1] + 1);
      }
    std::vector<Box> many(1200);
    int m = query(505, 55, 5, 5, 0x70, t0 + 10, many.data(), 1200, all);
    std::vector<uint8_t> seen(65536);
    for (int i = 0; i < m; i++) ok = ok && many[i].part && !seen[many[i].part]++;
    CHECK(ok && m == 1000, "boxes: 1,000 parts of one enemy keep their own numbers");
  }
  CHECK(n == 4 && out[1].guard && !out[0].guard && out[1].handle == 0x10, "boxes: guard from flag 0x10; the handle");
  CHECK(query(120, 70, 5, 5, 0, t0 + 20, out, 64, all) == 1 && out[0].bd.x0 == 104, "boxes: only boxes meeting the area");
  CHECK(query(250, 70, 200, 100, 0, t0 + 20, out, 2, all) == 2, "boxes: at most max");
  {   // (room for more than 64: the same boxes in the same order)
    std::vector<Box> more(1000);
    const int k = query(250, 70, 200, 100, 0, t0 + 20, out, 64, all), j = query(250, 70, 200, 100, 0, t0 + 20, more.data(), 1000, all);
    bool same = k == j && k > 0;
    for (int i = 0; same && i < k; i++) same = out[i].handle == more[i].handle && out[i].part == more[i].part && out[i].bd.x0 == more[i].bd.x0;
    CHECK(same, "boxes: a call with room for more than 64 gives the same ones");
  }
  CHECK(query(0, 0, 0, 0, 0x10, t0 + 20, out, 64, [](uint32_t) { return false; }) == 0, "boxes: dead enemies left out");
  CHECK(query(0, 0, 0, 0, 0x10, t0 + 107, out, 64, all) == 3, "boxes: a box not seen for over 100 ms is gone");
  CHECK(query(0, 0, 0, 0, 0x99, t0 + 20, out, 64, all) == 0, "boxes: another enemy's filter finds none");
  Bounds bad;
  record(0x40, A, 0x8, bad, t0 + 20);
  bad = rect(10, 10, 5, 20);
  record(0x40, A, 0x8, bad, t0 + 20);
  CHECK(query(0, 0, 0, 0, 0x40, t0 + 20, out, 64, all) == 0, "boxes: a shape without bounds is not recorded");
  // the strike prepare's aim (G11)
  float ax = 0, ay = 0;
  CHECK(aim(0x10, 150, 70, 10, 10, -INFINITY, t0 + 20, &ax, &ay) && ax == 136 && ay == 70,
        "aim: a rect: the point clamped 8 px inside the nearest box that meets the grown point");
  CHECK(!aim(0x10, 170, 70, 10, 10, -INFINITY, t0 + 20, &ax, &ay), "aim: no box meets the grown point: wait");
  CHECK(!aim(0x10, 305, 55, 2, 2, -INFINITY, t0 + 20, &ax, &ay), "aim: a guarding box is skipped while the enemy has others");
  CHECK(aim(0x10, 125, 15, 5, 5, -INFINITY, t0 + 20, &ax, &ay) && ax == 125 && ay == 15, "aim: a small box (margins halved)");
  CHECK(!aim(0x10, 125, 15, 5, 5, 30, t0 + 20, &ax, &ay), "aim: a box wholly above min_y is skipped");
  CHECK(aim(0x10, 124, 60, 20, 20, 70, t0 + 20, &ax, &ay) && ax == 124 && ay == 78, "aim: the box's top clipped at min_y");
  CHECK(!aim(0x10, 150, 70, 10, 10, -INFINITY, t0 + 200, &ax, &ay), "aim: stale boxes don't count");
  record(0x20, A, 0x18, rect(0, 0, 20, 20), t0 + 20);
  CHECK(aim(0x20, 10, 10, 1, 1, -INFINITY, t0 + 20, &ax, &ay) && ax == 10 && ay == 10, "aim: a guard-only enemy's guard box");
  Bounds c;
  c.kind = 2, c.x0 = 40, c.y0 = 40, c.x1 = 60, c.y1 = 60, c.cx = 50, c.cy = 50;
  record(0x30, A, 0x8, c, t0 + 20);
  CHECK(aim(0x30, 45, 70, 5, 15, -INFINITY, t0 + 20, &ax, &ay) && ax == 50 && ay == 50, "aim: a circle: its centre");
  CHECK(aim(0x30, 45, 70, 5, 15, 55, t0 + 20, &ax, &ay) && ax == 50 && ay == 55, "aim: a circle: y clamped below min_y");
}

// T-recomp-fork-nolimit-script-tables (boxes): n enemies with two body parts each, registered every frame (before: 512
// records, each registration a walk of all of them, the oldest overwritten). Every enemy keeps both boxes, found by
// enemy, by area and by aim; then the enemies are replaced by new ones again and again: the array follows the fresh ones
static double bench_us(std::vector<double>& us) {
  std::sort(us.begin(), us.end());
  return us[us.size() / 2];
}
static void test_box_table_many(int n) {
  using namespace bhbox;
  const uint64_t t0 = 5000000;
  const uint32_t A = 0x82002000, B = 0x82002004, kH = 0x00100000;
  auto rect = [](float x0, float y0, float x1, float y1) {
    Bounds b;
    b.kind = 1, b.x0 = x0, b.y0 = y0, b.x1 = x1, b.y1 = y1, b.cx = (x0 + x1) / 2, b.cy = (y0 + y1) / 2;
    return b;
  };
  auto all = [](uint32_t) { return true; };
  auto frame_at = [&](uint64_t now, uint32_t round, float dx) {
    for (int i = 0; i < n; i++) {
      float x = (float)i * 100 + dx;
      record(kH * round + (uint32_t)i + 1, A, 0x8, rect(x, 0, x + 20, 20), now);
      record(kH * round + (uint32_t)i + 1, B, 0x8, rect(x + 50, 0, x + 60, 30), now);
    }
  };
  std::vector<double> us;
  LARGE_INTEGER f, a, b;
  QueryPerformanceFrequency(&f);
  for (int k = 0; k < 21; k++) {
    QueryPerformanceCounter(&a);
    frame_at(t0 + 16 * (uint64_t)k, 1, (float)(k % 4));   // (moves under 8 px: the same records)
    QueryPerformanceCounter(&b);
    us.push_back((double)(b.QuadPart - a.QuadPart) * 1e6 / (double)f.QuadPart);
  }
  const uint64_t now = t0 + 16 * 20;
  printf("box table: %d enemies x 2 parts registered, one frame: %.0f us (median of 21)\n", n, bench_us(us));
  Box out[64];
  int by_enemy = 0, by_area = 0, by_aim = 0;
  for (int i = 0; i < n; i++) {
    uint32_t h = kH + (uint32_t)i + 1;
    by_enemy += query(0, 0, 0, 0, h, now, out, 64, all) == 2 && out[0].handle == h && out[1].handle == h;
    float x = (float)i * 100 + 20 % 4;   // (frame 20's offset: 0)
    by_area += query(x + 55, 15, 1, 1, 0, now, out, 64, all) == 1 && out[0].handle == h && out[0].bd.x0 == x + 50;
    float ax = 0, ay = 0;
    by_aim += aim(h, x + 10, 10, 2, 2, -INFINITY, now, &ax, &ay) && ax == x + 10;
  }
  char what[160];
  snprintf(what, sizeof what, "boxes: %d enemies x 2 parts, each enemy's two boxes kept and found (%d)", n, by_enemy);
  CHECK(by_enemy == n, what);
  snprintf(what, sizeof what, "boxes: %d enemies, each one's box found by its area (%d)", n, by_area);
  CHECK(by_area == n, what);
  snprintf(what, sizeof what, "boxes: %d enemies, each one aimed at (%d)", n, by_aim);
  CHECK(by_aim == n, what);
  us.clear();
  for (int k = 0; k < 21; k++) {
    QueryPerformanceCounter(&a);
    int got = query((float)(k * 977 % n) * 100, 10, 30, 30, 0, now, out, 64, all);
    QueryPerformanceCounter(&b);
    us.push_back((double)(b.QuadPart - a.QuadPart) * 1e6 / (double)f.QuadPart);
    (void)got;
  }
  printf("box table: hod.enemy_boxes over %d boxes, one call: %.1f us (median of 21)\n", 2 * n, bench_us(us));
  // the stage goes on: every enemy is replaced by a new one (new handles) 8 times; the stale records make room
  for (uint32_t round = 2; round <= 9; round++) frame_at(now + 200 * round, round, 0);
  const uint64_t last = now + 200 * 9;
  int newest = 0;
  for (int i = 0; i < n; i++) newest += query(0, 0, 0, 0, kH * 9 + (uint32_t)i + 1, last, out, 64, all) == 2;
  AcquireSRWLockShared(&g_lk);
  uint32_t cap = g_caprow, rows = g_nrow;
  ReleaseSRWLockShared(&g_lk);
  snprintf(what, sizeof what, "boxes: %d enemies replaced 8 times: the newest keep their boxes (%d), the array %u places (%u used)", n,
           newest, (unsigned)cap, (unsigned)rows);
  CHECK(newest == n && cap <= 8u * 2u * (uint32_t)n, what);
}

#ifdef HOD_FORK_HOST
// (sizes, OpenHoD) n enemies' sizes kept at once (before: 512 rows, the 513th pushed out the one seen longest ago);
// when the map grows, the rows of enemies whose object is gone are dropped
static void test_size_table_many(int n) {
  using namespace bhbox;
  sizes_clear();
  auto shape = [](uint32_t h, float w, bool (*alive)(uint32_t)) {
    Bounds b;
    b.kind = 1, b.x0 = 100, b.y0 = 60, b.x1 = 100 + w, b.y1 = 100, b.cx = 100 + w / 2, b.cy = 80;
    frame_seen(), record_size(h, 0x8, b, 100, 100, alive);
  };
  static uint32_t s_live_from;   // (handles below it are gone)
  s_live_from = 0;
  auto alive = [](uint32_t h) { return h >= s_live_from; };
  std::vector<double> us;
  LARGE_INTEGER f, a, b;
  QueryPerformanceFrequency(&f);
  for (int k = 0; k < 21; k++) {
    frame_mark();
    QueryPerformanceCounter(&a);
    for (int i = 0; i < n; i++) shape(0x1000 + (uint32_t)i, (float)(10 + i % 50), alive);
    QueryPerformanceCounter(&b);
    us.push_back((double)(b.QuadPart - a.QuadPart) * 1e6 / (double)f.QuadPart);
  }
  printf("size table: %d enemies registered, one frame: %.0f us (median of 21)\n", n, bench_us(us));
  int kept = 0;
  for (int i = 0; i < n; i++) {
    Size s = size_of(0x1000 + (uint32_t)i);
    kept += s.has_size && s.has_box && s.w == (float)(10 + i % 50) && s.h == 40;
  }
  char what[160];
  snprintf(what, sizeof what, "sizes: %d enemies at once, each keeps its size (%d)", n, kept);
  CHECK(kept == n, what);
  // 8 more waves of n new enemies, each wave's objects gone when the next comes: the map follows the live ones
  for (uint32_t w = 1; w <= 8; w++) {
    s_live_from = 0x1000 + w * 0x10000;
    frame_mark();
    for (int i = 0; i < n; i++) shape(s_live_from + (uint32_t)i, 20, alive);
  }
  int newest = 0;
  for (int i = 0; i < n; i++) newest += size_of(s_live_from + (uint32_t)i).has_size;
  AcquireSRWLockShared(&g_lk);
  uint32_t cap = g_size.cap;
  ReleaseSRWLockShared(&g_lk);
  snprintf(what, sizeof what, "sizes: %d enemies replaced 8 times: the newest keep theirs (%d), the map %u places", n, newest, (unsigned)cap);
  CHECK(newest == n && cap <= 8u * 4096u * 2u, what);
  sizes_clear();
}
#endif

static const char kBoxesLua[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "ok" or tostring(e):gsub("^.-hod%.", "hod.") end
step = 0
hod.on("after_update", function(p)
  if p.index ~= 0 then P1 = p return end
  if step ~= 1 then return end
  B = hod.enemy_boxes{x = 100, y = 200, hw = 50, hh = 40}
  n = #B
  local b1 = B[1]
  k1, g1, part1, x01, y01, x11, y11 = b1.kind, b1.guard, b1.part, b1.x0, b1.y0, b1.x1, b1.y1
  k2, g2 = B[2].kind, B[2].guard
  E = b1.enemy
  O = hod.enemy_boxes{x = 0, y = 0, hw = 0, hh = 0, enemy = B[2].enemy}
  nO, sameO = #O, O[1] and O[1].enemy == B[2].enemy
  e_u = err(function() hod.enemy_boxes{x = 1, y = 2, hw = 3, hh = 4, r = 5} end)
  e_hw = err(function() hod.enemy_boxes{x = 1, y = 2, hw = -1, hh = 4} end)
  e_hh = err(function() hod.enemy_boxes{x = 1, y = 2, hw = 1, hh = 5000} end)
  e_x = err(function() hod.enemy_boxes{y = 2, hw = 1, hh = 1} end)
  e_en = err(function() hod.enemy_boxes{x = 1, y = 2, hw = 3, hh = 4, enemy = p} end)
  e_t = err(function() hod.enemy_boxes(5) end)
  o1, o2, o3, o4 = hod.owned(p, 77), hod.owned(p, "glyph", 4), hod.owned(p, 9, 4), hod.owned(p, 78)
  o_remote = hod.owned(P1, 77) == nil
  e_o1 = err(function() hod.owned(p, 0) end)
  e_o2 = err(function() hod.owned(p, "nope", 1) end)
  e_o3 = err(function() hod.owned(p, "glyph", -1) end)
  e_o4 = err(function() hod.owned(5, 1) end)
  e_o5 = err(function() hod.owned(p, 1.5) end)
  s0 = hod.strike{owner = p, x = 10, y = 20, hw = 3, hh = 4, power = 5}
  s1 = hod.strike{owner = p, x = 10, y = 20, hw = 3, hh = 4, power = 5, target = E, min_y = 150}
  s2 = hod.strike{owner = p, x = 10, y = 20, hw = 3, hh = 4, power = 5, target = E}
  e_s1 = err(function() hod.strike{owner = p, x = 1, y = 2, hw = 3, hh = 4, power = 5, min_y = 3} end)
  e_s2 = err(function() hod.strike{owner = p, x = 1, y = 2, hw = 3, hh = 4, power = 5, target = p} end)
  e_s3 = err(function() hod.strike{owner = p, x = 1, y = 2, hw = 3, hh = 4, power = 5, target = E, regions = true} end)
  e_s4 = err(function() hod.strike{owner = p, x = 1, y = 2, hw = 3, hh = 4, power = 5, target = E, min_y = 2e7} end)
end)
)";

static void boxes_answer_reset() {
  g_boxes_answer = {{0x5100, 60, 170, 90, 210, 1, 0, 3}, {0x5200, 120, 190, 140, 210, 2, 1, 7}};
}

static void test_boxes_lua() {
  players_reset();
  boxes_answer_reset();
  g_wants_boxes = false;
  std::string d = mod_dir("gboxes");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", kBoxesLua);
  CHECK(run("gboxes") == 1, "boxes lua: the mod loads");
  LoadedMod* m = find("gboxes");
  if (!m || !m->lua) return (void)printf("%s", g_log.c_str());
  CHECK(g_wants_boxes.load() && g_wants_strikes.load(), "boxes lua: naming enemy_boxes wants the box table");
  lua_State* L = m->lua->L;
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
  auto has_s = [&](const char* n, const char* part) { return gstr(m, n).find(part) != std::string::npos; };
  ev_stage_enter(); ev_stage_start();
  frame();
  g_strikes_made.clear();
  g_strike_made = 1;
  lua_pushinteger(L, 1), lua_setglobal(L, "step");
  frame();
  CHECK(num("n") == 2 && g_boxes_args[0] == 100 && g_boxes_args[1] == 200 && g_boxes_args[2] == 50 &&
            g_boxes_args[3] == 40,
        "enemy_boxes: the bridge's boxes for the area");
  CHECK(gstr(m, "k1") == "rect" && boolean("g1") == 0 && num("part1") == 3 && num("x01") == 60 && num("y01") == 170 &&
            num("x11") == 90 && num("y11") == 210,
        "enemy_boxes: kind, guard, part, bounds");
  CHECK(gstr(m, "k2") == "circle" && boolean("g2") == 1, "enemy_boxes: a circle, guarding");
  CHECK(num("nO") == 1 && boolean("sameO") == 1 && g_boxes_only == 0x5200, "enemy_boxes: enemy = e: that enemy's boxes");
#ifdef HOD_FORK_HOST   // (OpenHoD: every box, 64 a call before)
  {
    const std::vector<EnemyBox> two = g_boxes_answer;
    while (g_boxes_answer.size() < 1000) g_boxes_answer.push_back({0x5100, (float)g_boxes_answer.size(), 0, 1, 1, 1, 0, 3});
    luaL_dostring(L, "local b = hod.enemy_boxes{x = 0, y = 0, hw = 1, hh = 1} many, lastx = #b, b[#b].x0");
    CHECK(num("many") == 1000 && num("lastx") == 999, "enemy_boxes: 1,000 boxes of one call");
    g_boxes_answer = two;
  }
#endif
  CHECK(has_s("e_u", "unknown field 'r'") && has_s("e_hw", "hw must be") && has_s("e_hh", "hh must be") &&
            has_s("e_x", "x must be") && has_s("e_en", "enemy must be an enemy") && !has_s("e_t", "ok"),
        "enemy_boxes: bad arguments raise");
  CHECK(num("o1") == 3 && num("o2") == 9 && num("o3") == 9 && num("o4") == -12345 && boolean("o_remote") == 1,
        "owned: an item id, (kind name, index), (kind, index); nil for no such item or a remote player");
  CHECK(has_s("e_o1", "item must be") && has_s("e_o2", "kind must be") && has_s("e_o3", "index must be") &&
            has_s("e_o4", "must be a player") && has_s("e_o5", "item must be"),
        "owned: bad arguments raise");
  CHECK(g_strikes_made.size() == 3, "strike target: three strikes reached the game");
  if (g_strikes_made.size() == 3) {
    const StrikeReq &a = g_strikes_made[0], &b = g_strikes_made[1], &c = g_strikes_made[2];
    CHECK(a.target == 0 && std::isinf(a.min_y) && a.min_y < 0, "strike: no target by default");
    CHECK(b.target == 0x5100 && b.min_y == 150 && !b.regions, "strike: target (the enemy's object) and min_y");
    CHECK(c.target == 0x5100 && std::isinf(c.min_y) && c.min_y < 0, "strike: min_y defaults to none");
  }
  CHECK(has_s("e_s1", "min_y needs a target") && has_s("e_s2", "target must be an enemy") &&
            has_s("e_s3", "target and regions") && has_s("e_s4", "min_y must be"),
        "strike: bad target / min_y raise");
  ev_stage_end();
}

static void test_boxes_wasm() {
  players_reset();
  boxes_answer_reset();
  g_wants_boxes = false;
  std::string d = mod_dir("gboxesw");
  write_text(d + "\\behaviour.txt", "api 1\nwasm main\n");
  std::string wasm = read_text("out/boxes.wasm");
  CHECK(wasm.size() > 8, "boxes wasm: the module was built");
  write_text(d + "\\main.wasm", wasm);
  CHECK(run("gboxesw") == 1, "boxes wasm: the mod loads");
  LoadedMod* m = find("gboxesw");
  if (!m || m->mod.off.load() || !m->nwasm) return (void)printf("%s", g_log.c_str());
  CHECK(g_wants_boxes.load() && g_wants_strikes.load(), "boxes wasm: importing enemy_boxes / strike_target wants the hooks");
  ev_stage_enter(); ev_stage_start();
  g_strikes_made.clear();
  g_strike_made = 1;
  frame();
  CHECK(has("boxes: n 2 kind 12 guard 1 part 3 x0 60 only 1 owned 3 9 -1 strike 1 ally 1 hist 1 100 200 -1 1"),
        "boxes wasm: boxes, the enemy filter, owned counts, a strike on the target, an ally strike, body_history");
  CHECK(g_wants_history.load(), "boxes wasm: importing body_history wants the record (G6)");
  CHECK(g_strikes_made.size() == 2 && g_strikes_made[0].target == 0x5100 && std::isinf(g_strikes_made[0].min_y),
        "boxes wasm: strike_target's target and min_y reach the game");
  CHECK(g_strikes_made.size() == 2 && g_strikes_made[1].ally && g_strikes_made[1].power == -7 && !g_strikes_made[0].ally,
        "boxes wasm: strike with a negative power is an ally strike (G5)");
  CHECK(g_strikes_made.size() == 2 && g_strikes_made[0].key == 127 && g_strikes_made[1].key == 4,
        "boxes wasm: repeat keys 127 (strike_target) and 4 (strike) are taken (0-127)");
  frame();
  frame();
#ifdef HOD_FORK_HOST
  CHECK(!m->mod.off.load(), "boxes wasm: more than 64 may be asked for");
#else
  CHECK(m->mod.off.load(), "boxes wasm: max 65 traps");
#endif
  ev_stage_end();
}
