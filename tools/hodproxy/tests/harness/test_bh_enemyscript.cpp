// Tests of an enemy's script (tools/hodproxy/behaviour/bh_enemyscript.h, OpenHoD only: build_fork.cmd's suite
// "enemyscript"), on a stand-in for the enemy in the game:
//   - Snort in the old AI language, in Lua and in WebAssembly: the same calls in every frame, the same walk; and a script
//     with the old language's rules of time and chance (enemy/words.txt, words.lua);
//   - every call of the table, from Lua and from WebAssembly: the same call on the Host, the same answer;
//   - every mistake with its message; waits, budgets, the time guard, the frame's share, guards, many enemies on many
//     threads, enemies that come and go; what a think costs.
// Run from tools\hodproxy\tests\harness (reads enemy\*, out\enemysnort.wasm).
#include <windows.h>
#include <cstdio>
#include <functional>
#include <set>
#include <string>
#include <thread>
#include <vector>
#include "../../../../tools/hodproxy/behaviour/bh_thread.h"
#include "../../../../tools/hodproxy/behaviour/bh_engine.h"
#include "../../../../tools/hodproxy/behaviour/bh_enemyscript.h"

using namespace bh;
static int g_fail = 0, g_ok = 0;
#define CHECK(c, what)                                \
  do {                                                \
    if (c) {                                          \
      g_ok++;                                         \
    } else {                                          \
      g_fail++;                                       \
      printf("FAIL %s (line %d)\n", what, __LINE__); \
    }                                                 \
  } while (0)

static std::mutex g_log_mu;
static std::string g_log;
static void sink(const char* line) {
  std::lock_guard<std::mutex> g(g_log_mu);
  g_log += line;
  g_log += "\n";
}
static bool logged(const char* s) { return g_log.find(s) != std::string::npos; }
static std::string read_text_file(const char* path) {
  FILE* f = fopen(path, "rb");
  if (!f) {
    printf("cannot read %s\n", path);
    exit(2);
  }
  std::string s;
  char b[4096];
  for (size_t n; (n = fread(b, 1, sizeof b, f)) > 0;) s.append(b, n);
  fclose(f);
  return s;
}

// The enemy in a stand-in world: a flat floor, two walls, a ledge, a player on a written walk
struct World : hodai::Host {
  virtual ~World() = default;
  double x = 600, y = 0, home = 600, player = 0, player_y = 0, vx = 0;
  int dir = -1, mode = 0, frame = 0, anim_left = 0;
  double speed = 0;
  unsigned seed = 12345;
  std::string calls;   // this frame's
  int own_state_left = 0;
  void log(const char* fmt, ...) {
    char b[256];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(b, sizeof b, fmt, ap);
    va_end(ap);
    calls += b;
  }
  void place(int f) {   // (the player walks up, stands, jumps, runs off and comes back, over and over)
    frame = f;
    const int t = f % 1500;
    player = t < 300 ? 1100 - 1.7 * t : t < 700 ? 590 : t < 900 ? 590 + 2.5 * (t - 700) : t < 1200 ? 1090 : 1090 - 2.0 * (t - 1200);
    if (f / 1500 % 2) player = 1200 - player;
    player_y = t > 500 && t < 560 ? -90 : 0;
  }
  bool wall() const { return dir < 0 ? x < 12 : x > 1188; }
  bool ledge() const { return dir > 0 && x > 850 && x < 862; }
  double sensor(int id) override {
    switch (id) {
      case 0: return std::hypot(player - x, player_y - y);
      case 1: return std::fabs(home - x);
      case 2: return player - x;
      case 3: return home - x;
      case 4: return player_y - y;
      case 5: return 0 - y;
      case 6: return (player - x) * dir > 0;
      case 7: return frame % 7 != 0;
      case 8: return wall();
      case 9: return ledge();
      case 10: return 100 - frame % 97;
      case 11: return 100 - frame % 97;
      case 12: return in_state;
      case 13: return anim_left <= 0;
      case 14: return 1;
      default: return 0;
    }
  }
  void move(int m, double s) override { mode = m, speed = s, log(" move %d %.9g", m, s); }
  void gravity(bool on) override { log(" gravity %d", on); }
  void walls(bool on) override { log(" walls %d", on); }
  void leash(double r) override { log(" leash %.9g", r); }
  void face(int to) override {
    const int toward = player > x ? 1 : -1;
    dir = to == 0 ? toward : to == 1 ? -1 : to == 2 ? 1 : -toward;
    log(" face %d", to);
  }
  void turn() override { dir = -dir, log(" turn"); }
  void jump(double h) override { log(" jump %.6g", h); }
  void anim(int n) override { anim_left = 30, log(" anim %d", n); }
  void attack(int n) override { anim_left = 30, log(" attack %d", n); }
  void shoot(const char* n, double s, double a) override { log(" shoot %s %.9g %.9g", n, s, a); }
  void spawn(const char* n, double, double) override { log(" spawn %s", n); }
  void say(const char* t) override { log(" say %s", t); }
  void attack_own(int n) override { log(" attack_own %d", n); }
  double in_state = 0;
  void time_in_state(double t) override { in_state = t; }
  double random01() override {
    seed = (seed * 1103515245u + 12345u) & 0x7FFFFFFFu;
    return seed / 2147483648.0;
  }
  double ext(int id, const double* a, int n) override {
    if (id == 13) return own_state_left > 0;
    if (id < 32) return id + 0.5 + (n ? a[0] : 0);
    if (id == 48) own_state_left = 5;
    log(" ext %d", id);
    for (int i = 0; i < n; i++) log(" %.6g", a[i]);
    if (id == 50 || id == 51) return id - 49;   // (let_go: yes; let_go_alive: two)
    if (id >= 58 && id <= 64) return id == 62 ? 0 : id - 57;   // (what is asked of parts)
    return 0;
  }
  void apply() {   // (the moves the scripts here use, a frame)
    if (anim_left > 0) anim_left--;
    if (own_state_left > 0) own_state_left--;
    const auto toward = [&](double t) {
      if (std::fabs(t - x) <= speed + 1) return vx = 0, void();
      dir = t > x ? 1 : -1, vx = dir * speed;
    };
    switch (mode) {
      case 1: case 6: toward(player); break;
      case 2: toward(2 * x - player); break;
      case 3: vx = dir * speed; break;
      case 4: toward(home); break;
      case 5:
        if (wall() || ledge()) dir = -dir;
        vx = dir * speed;
        break;
      default: vx = 0;
    }
    x = std::fmin(std::fmax(x + vx, 8), 1192);
  }
  std::string where() const {
    char b[96];
    snprintf(b, sizeof b, " | %.6f %d %u", x, dir, seed);
    return b;
  }
};

static int fake_sound(const char* name) {
  int n = -1;
  if (sscanf(name, "SE_%d", &n) == 1) return n;
  if (!strcmp(name, "VX_PROS_ATK")) return 900;
  if (!strcmp(name, "SE_EN_ZOMBI_COME")) return 74;
  return -1;
}
static EnemyScriptDef snort_def() {
  EnemyScriptDef d;
  d.id = "snort";
  d.anims = {"stand", "walk", "alert", "run", "bite"};
  d.sounds = {"squeal"};
  d.shots = {"mud"};
  d.lets_go = {"owl", "imp"};
  d.parts = {{"sword", 16}, {"shield", 4}};
  d.settings = {{"Ledges", "field(0x44F0, u8) == 17655.5"}, {"Sight", "(field(100, f32) < 256) * round(field(100, f32)) / 16 - -1"}};
  d.sound_id = fake_sound;
  return d;
}
static std::unique_ptr<EnemyScript> lua(const std::string& code, EnemyScriptDef d = snort_def()) {
  d.code = code;
  return enemy_script_load(std::move(d), sink);
}
static std::unique_ptr<EnemyScript> wasm(const char* path) {
  EnemyScriptDef d = snort_def();
  d.wasm = true;
  d.code = read_text_file(path);
  return enemy_script_load(std::move(d), sink);
}
// A script with one state `s`, whose body is `code`
static std::string one(const std::string& code) {
  return "local it = hod.enemy('snort')\nfunction it.states.s(me)\n" + code + "\nend\n";
}
static const double kDt = 1.0 / 60;

// ---- the old language, Lua and WebAssembly side by side
static void side_by_side(const char* blob, EnemyScript* a, EnemyScript* b, int frames, const char* what, size_t states) {
  const std::string bytes = read_text_file(blob);
  hodai::Program prg;
  CHECK(prg.load((const uint8_t*)bytes.data(), (uint32_t)bytes.size()), "the old script loads");
  CHECK(a->error.empty() && (!b || b->error.empty()), "the new scripts load");
  if (!a->error.empty() || (b && !b->error.empty())) return printf("%s %s\n", a->error.c_str(), b ? b->error.c_str() : ""), void();
  hodai::State st;
  hodai::start(prg, st);
  World w[3];
  std::set<int> seen;
  size_t acted = 0;
  for (int f = 0; f < frames; f++) {
    budget_new_frame();
    for (World& k : w) k.calls.clear(), k.place(f);
    seen.insert(st.state);
    hodai::step(prg, st, w[0]);
    enemy_script_think(a, 1, w[1], kDt);
    if (b) enemy_script_think(b, 1, w[2], kDt);
    for (World& k : w) k.apply();
    acted += !w[0].calls.empty();
    for (int i = 1; i < (b ? 3 : 2); i++)
      if (w[0].calls + w[0].where() != w[i].calls + w[i].where()) {
        g_fail++;
        printf("FAIL %s, frame %d (%s):\n  old%s%s\n  new%s%s\n", what, f, i == 1 ? "Lua" : "WebAssembly", w[0].calls.c_str(),
               w[0].where().c_str(), w[i].calls.c_str(), w[i].where().c_str());
        return;
      }
  }
  CHECK(seen.size() == states, "every old state was in play");
  CHECK(acted > (size_t)frames / 10, "it did things");
  printf("%s: %d frames the same, %zu with calls\n", what, frames, acted);
}

// ---- one call, from Lua and from WebAssembly
struct Case {
  const char* call;     // Lua, behind "me:"
  const char* host;     // what the Host gets
  std::vector<MeArg> args;
};
static MeArg num(double v) { MeArg a; a.n = v; return a; }
static MeArg str(const char* s) { MeArg a; a.s = s, a.len = strlen(s); return a; }
static MeArg left_out_name() { MeArg a; a.s = "", a.len = 0; return a; }
static const double kNone = NAN;

static void every_call() {
  static const Case kCases[] = {
      {"stop()", " move 0 0", {}},
      {"walk_toward('player', 96)", " move 1 1.60000002", {str("player"), num(96)}},
      {"walk_toward('home', 60)", " move 4 1", {str("home"), num(60)}},
      {"walk_away('player', 30)", " move 2 0.5", {str("player"), num(30)}},
      {"walk_forward(30)", " move 3 0.5", {num(30)}},
      {"go_home(30)", " move 4 0.5", {num(30)}},
      {"patrol(30)", " move 5 0.5", {num(30)}},
      {"fly_toward('player', 30)", " move 6 0.5", {str("player"), num(30)}},
      {"hover()", " move 7 0", {}},
      {"follow_path()", " ext 44 0", {num(kNone)}},
      {"follow_path(30)", " ext 44 0.5", {num(30)}},
      {"velocity(30, -60)", " ext 32 0.5 -1", {num(30), num(-60)}},
      {"leash(200)", " leash 200", {num(200)}},
      {"face('away')", " face 3", {str("away")}},
      {"turn()", " turn", {}},
      {"jump(40)", " jump 40", {num(40)}},
      {"gravity(false)", " gravity 0", {num(0)}},
      {"walls(true)", " walls 1", {num(1)}},
      {"teleport(5, -6)", " ext 40 5 -6", {num(5), num(-6)}},
      {"teleport_home()", " ext 40 100 0", {}},
      {"play('run')", " anim 3", {str("run")}},
      {"show()", " ext 37 1", {}},
      {"hide()", " ext 37 0", {}},
      {"opacity(50)", " ext 34 50", {num(50)}},
      {"rotate(90)", " ext 35 90", {num(90)}},
      {"scale(2)", " ext 36 2", {num(2)}},
      {"offset(1, 2)", " ext 33 1 2", {num(1), num(2)}},
      {"say('hi\\nyou')", " say hi you", {str("hi\nyou")}},
      {"attack('bite')", " attack 4", {str("bite")}},
      {"attack_box(1, 2, 3, 4)", " ext 46 1 2 3 4", {num(1), num(2), num(3), num(4)}},
      {"attack_box_of_frame(1)", " ext 47 1", {num(1)}},
      {"shoot('bone')", " shoot 8:24:bone 0 0", {str("bone"), num(kNone), num(kNone), num(kNone), num(kNone)}},
      {"shoot('bone', {speed = 120, angle = -20})", " shoot 8:24:bone 2 -20", {str("bone"), num(120), num(-20), num(kNone), num(kNone)}},
      {"shoot('mud', {y = -24, x = 6})", " shoot own:mud@6.000,-24.000 0 0", {str("mud"), num(kNone), num(kNone), num(6), num(-24)}},
      {"shoot_later('mud', 1.25, {speed = 120, angle = -20})", " shoot own:mud~1.2500 2 -20", {str("mud"), num(1.25), num(120), num(-20), num(kNone), num(kNone)}},
      {"shoot_later('mud', 0.5, {y = -24, x = 6})", " shoot own:mud~0.5000@6.000,-24.000 0 0", {str("mud"), num(0.5), num(kNone), num(kNone), num(6), num(-24)}},
      {"shoot_later('mud', 0)", " shoot own:mud 0 0", {str("mud"), num(0), num(kNone), num(kNone), num(kNone), num(kNone)}},
      {"let_go('imp', {y = -9, x = 7})", " ext 50 1 7 -9", {str("imp"), num(7), num(-9)}},
      {"let_go_alive('owl')", " ext 51 0", {str("owl")}},
      {"part_move('sword', 16, 5, -6.5, 90)", " ext 52 15 5 -6.5 90", {str("sword"), num(16), num(5), num(-6.5), num(90)}},
      {"part_move('shield', 1, 5, -6)", " ext 52 16 5 -6 nan", {str("shield"), num(1), num(5), num(-6), num(kNone)}},
      {"part_show('shield', 4, true)", " ext 53 19 1", {str("shield"), num(4), num(1)}},
      {"part_show('shield', 5, true)", "", {str("shield"), num(5), num(1)}},   // (no such one: nothing)
      {"part_opacity('sword', 1, 40)", " ext 54 0 40", {str("sword"), num(1), num(40)}},
      {"part_harmless('sword', 2, false)", " ext 55 1 0", {str("sword"), num(2), num(0)}},
      {"part_mend('sword', 3)", " ext 56 2", {str("sword"), num(3)}},
      {"part_mend('sword', 0)", "", {str("sword"), num(0)}},
      {"part_mend('sword', 1.5)", "", {str("sword"), num(1.5)}},
      {"part_play('sword', 3, 'bite')", " ext 57 2 4", {str("sword"), num(3), str("bite")}},
      {"part_hp('sword', 3)", " ext 58 2", {str("sword"), num(3)}},
      {"part_x('sword', 3)", " ext 59 2", {str("sword"), num(3)}},
      {"part_y('sword', 3)", " ext 60 2", {str("sword"), num(3)}},
      {"part_turn('shield', 3)", " ext 61 18", {str("shield"), num(3)}},
      {"part_was_hit('sword', 3)", " ext 62 2", {str("sword"), num(3)}},
      {"part_was_broken('sword', 3)", " ext 63 2", {str("sword"), num(3)}},
      {"parts_left('shield')", " ext 64 16 4", {str("shield")}},
      {"sound('squeal')", " ext 43 0", {str("squeal")}},
      {"sound('SE_EN_ZOMBI_COME')", " ext 38 74", {str("SE_EN_ZOMBI_COME")}},
      {"voice('VX_PROS_ATK')", " ext 49 900", {str("VX_PROS_ATK")}},
      {"effect(2)", " ext 39 2 0 0", {num(2), num(kNone), num(kNone)}},
      {"effect(2, {x = 4})", " ext 39 2 4 0", {num(2), num(4), num(kNone)}},
      {"harmless(true)", " ext 41 1", {num(1)}},
      {"heal()", " ext 42", {}},
      {"own_attack(2)", " attack_own 2", {num(2)}},
      {"own_state(2)", " ext 48 2 -1", {num(2), num(kNone)}},
      {"form(2)", " ext 45 2", {num(2)}},
      {"chance(100)", "", {num(100)}},
      {"chance(0)", "", {num(0)}},
      {"random(5, 6)", "", {num(5), num(6)}},
      {"random_int(1, 6)", "", {num(1), num(6)}},
      {"distance('player')", "", {str("player")}},
      {"distance('home')", "", {str("home")}},
      {"dx('player')", "", {str("player")}},
      {"dx('home')", "", {str("home")}},
      {"dy('player')", "", {str("player")}},
      {"dy('home')", "", {str("home")}},
      {"facing_player()", "", {}},
      {"on_ground()", "", {}},
      {"wall_ahead()", "", {}},
      {"ledge_ahead()", "", {}},
      {"hp()", "", {}},
      {"hp_percent()", "", {}},
      {"time_in_state()", "", {}},
      {"animation_done()", "", {}},
      {"animation_frame()", "", {}},
      {"has_player()", "", {}},
      {"players()", "", {}},
      {"sees_player()", "", {}},
      {"setting('Ledges')", "", {str("Ledges")}},
      {"setting('Sight')", "", {str("Sight")}},
      {"was_hit()", "", {}},
      {"vx()", "", {}},
      {"vy()", "", {}},
      {"frame_time()", "", {}},
      {"hard_mode()", "", {}},
      {"in_water()", "", {}},
      {"has_path()", "", {}},
      {"room()", "", {left_out_name()}},
      {"room('home')", "", {str("home")}},
      {"room_left()", "", {}},
      {"room_right()", "", {}},
      {"own_state_running()", "", {}},
  };
  auto ws = wasm("out\\enemysnort.wasm");
  CHECK(ws->error.empty(), "the module loads");
  if (!ws->error.empty()) return printf("%s\n", ws->error.c_str()), void();
  size_t size = 0;
  uint8_t* mem = m3_GetMemory(ws->wasm->module, &size, 0);
  std::set<std::string> called;
  for (const Case& c : kCases) {
    const std::string name(c.call, strchr(c.call, '(') - c.call);
    called.insert(name);
    int k = 0;
    while (k < kNumMeCalls && name != kMeCalls[k].name) k++;
    CHECK(k < kNumMeCalls, c.call);
    if (k == kNumMeCalls) continue;
    World a, b;
    a.place(100), b.place(100), a.x = b.x = 500;
    // Lua: the answer goes into the enemy's own values, read back as text
    auto ls = lua(one("local v = me:" + std::string(c.call) + "\nif v ~= nil then hod.log('info', 'answer', tostring(v)) end"));
    CHECK(ls->error.empty(), c.call);
    g_log.clear();
    budget_new_frame();
    enemy_script_think(ls.get(), 1, a, kDt);
    CHECK(a.calls == c.host, c.call);
    if (a.calls != c.host) printf("  got \"%s\", wanted \"%s\"\n%s", a.calls.c_str(), c.host, g_log.c_str());
    const size_t at = g_log.find("answer\t");
    std::string got = at == std::string::npos ? "" : g_log.substr(at + 7, g_log.find('\n', at) - at - 7);
    // WebAssembly: the import's own function, with the arguments as wasm3 lays them out
    EnemyRec r;
    r.time = kDt, r.entered = 0, r.thinks = 1;
    ws->cur = &r, ws->host = &b;
    uint64_t sp[12] = {};
    int n = kMeCalls[k].ret == ME_NONE ? 0 : 1;
    uint32_t text = 70000;
    const MeSig& s = me_sigs()[k];
    CHECK((int)c.args.size() == s.n, c.call);
    for (int i = 0; i < s.n && i < (int)c.args.size(); i++) {
      if (s.p[i].type == 'n') memcpy(&sp[n++], &c.args[(size_t)i].n, 8);
      else if (s.p[i].type == 'b') *(int32_t*)&sp[n++] = (int32_t)c.args[(size_t)i].n;
      else {
        memcpy(mem + text, c.args[(size_t)i].s, c.args[(size_t)i].len);
        *(uint32_t*)&sp[n++] = text, *(int32_t*)&sp[n++] = (int32_t)c.args[(size_t)i].len;
        text += 100;
      }
    }
    m3_SetResourceLimit(ws->wasm->rt, c_m3Limit_GasUnits, kWasmHandlerUnits);
    M3ImportContext ctx = {(void*)(intptr_t)k, nullptr};
    const void* trap = me_wasm(ws->wasm->rt, &ctx, sp, mem);
    ws->cur = nullptr, ws->host = nullptr;
    CHECK(!trap, c.call);
    if (trap) printf("  %s\n", (const char*)trap);
    CHECK(b.calls == c.host, c.call);
    std::string mine;
    char t[64];
    if (kMeCalls[k].ret == ME_YESNO) mine = *(int32_t*)sp ? "true" : "false";
    if (kMeCalls[k].ret == ME_NUM) snprintf(t, sizeof t, "%.14g", *(double*)sp), mine = t;
    if (kMeCalls[k].ret == ME_NUM && mine.find_first_not_of("-0123456789") == std::string::npos) mine += ".0";   // (Lua's floats)
    CHECK(got == mine, c.call);
    if (got != mine) printf("  Lua \"%s\", WebAssembly \"%s\"\n", got.c_str(), mine.c_str());
  }
  for (const MeCall& c : kMeCalls) CHECK(called.count(c.name), c.name);
  printf("%d calls, %zu cases, the same from both languages\n", kNumMeCalls, sizeof kCases / sizeof kCases[0]);
}

// ---- mistakes and their messages
static void load_error(const std::string& code, const char* want) {
  auto es = lua(code);
  const bool ok = es->error.find(want) != std::string::npos;
  CHECK(ok, want);
  if (!ok) printf("  got \"%s\"\n", es->error.c_str());
  World w;
  CHECK(enemy_script_think(es.get(), 1, w, kDt) == EnemyThink::DEAD, "an enemy without a script dies");
}
static void run_error(const std::string& body, const char* want) {
  auto es = lua(one(body));
  CHECK(es->error.empty(), "it loads");
  if (!es->error.empty()) printf("  %s\n", es->error.c_str());
  World w;
  g_log.clear();
  EnemyThink t = EnemyThink::RAN;
  for (int i = 0; i < 3 && t != EnemyThink::DEAD; i++) budget_new_frame(), t = enemy_script_think(es.get(), 1, w, kDt);
  const bool ok = t == EnemyThink::DEAD && logged(want);
  CHECK(ok, want);
  if (!ok) printf("  log:\n%s", g_log.c_str());
}
static void mistakes() {
  const std::string head = "local it = hod.enemy('snort')\n";
  load_error("local it = hod.enemy('snor')", "snort:1: hod.enemy(\"snor\"): this script belongs to the enemy \"snort\"");
  load_error("local x = = 1", "snort:1: unexpected symbol near '='");
  load_error(head, "snort: it has no states");
  load_error(head + "it.states.a = 5", "state \"a\" must be a function, or a table with on_enter and each_frame, not a number");
  load_error(head + "it.states.a = {}", "state \"a\" is empty");
  load_error(head + "it.states.a = {each_fram = function() end}", "state \"a\" has a \"each_fram\"; a state has on_enter and each_frame; did you mean \"each_frame\"?");
  load_error(head + "it.states.a = {on_enter = 1}", "state \"a\": on_enter must be a function, not a number");
  load_error(head + "it.states.a = print it.states.b = print", "its first state is not set (.first = \"a\")");
  load_error(head + "it.states.stand = print it.states.b = print it.first = 'stnad'", ".first: there is no state \"stnad\"; did you mean \"stand\"?");
  load_error(head + "it.frist = 'a'", "snort:2: an enemy has .states, .first and .values, no .frist");
  load_error(head + "it.state.a = print", "snort:2: an enemy has .states, .first and .values, no .state");
  load_error(head + "hod.rand()", "snort:2: hod.rand is for mods; in an enemy's script use me:random");
  load_error(head + "hod.grab()", "snort:2: an enemy's script has no hod.grab");
  load_error(head + "while true do end", "stopped while it loaded");
  run_error("me:jmp(5)", "state \"s\": snort:3: attempt to call a nil value (method 'jmp'); did you mean me:jump?");
  run_error("local a = 1\nme:evry(5)", "snort:4: attempt to call a nil value (method 'evry'); did you mean me:every?");
  run_error("me.stop()", "state \"s\": snort:3: write me:stop(...) with a colon");
  run_error("me:walk_toward('palyer', 5)", "me:walk_toward: to must be \"player\" or \"home\", not \"palyer\"; did you mean \"player\"?");
  run_error("me:walk_toward('player')", "me:walk_toward: speed is missing: a number");
  run_error("me:walk_toward('player', -5)", "me:walk_toward: speed can't be below 0");
  run_error("me:walk_toward(5, 5)", "me:walk_toward: to must be \"player\" or \"home\", not 5");
  run_error("me:patrol(1/0)", "me:patrol: speed must be a number, not inf");
  run_error("me:stop(1)", "me:stop takes 0 values, not 1");
  run_error("me:gravity(0)", "me:gravity: on must be true or false, not 0");
  run_error("me:play('alrt')", "me:play: this enemy has no animation \"alrt\"; did you mean \"alert\"?");
  run_error("me:play('animation_2')", "me:play: this enemy has no animation \"animation_2\"");
  run_error("me:shoot('bnoe')", "me:shoot: there is no shot \"bnoe\"; did you mean \"bone\"?");
  run_error("me:let_go('owk')", "me:let_go: this enemy lets no \"owk\" go; did you mean \"owl\"?");
  run_error("me:shoot_later('bone', 1)", "me:shoot_later: only one of its own shots can wait, not a shot of the game");
  run_error("me:shoot_later('mud', -1)", "me:shoot_later: it waits 0 to 60 seconds");
  run_error("me:shoot_later('mud', 61)", "me:shoot_later: it waits 0 to 60 seconds");
  run_error("me:shoot('bone', 5)", "me:shoot: its options are a table: {speed = ...}");
  run_error("me:shoot('bone', {sped = 5})", "me:shoot has no option \"sped\"; did you mean \"speed\"?");
  {   // (no mistake: where it starts is often worked out)
    auto es = lua(one("if me:shoot('bone', {x = 600}) or me:shoot('bone', {y = -513}) then me:turn() end me:stop() me:wait(9)"));
    World w;
    g_log.clear();
    const EnemyThink t = (budget_new_frame(), enemy_script_think(es.get(), 1, w, kDt));
    CHECK(t == EnemyThink::RAN && w.calls.find("shoot") == std::string::npos && w.calls.find("turn") == std::string::npos && w.calls.find("move") != std::string::npos,
          "a shot that would start too far away is left out");
    CHECK(logged("shots left out: a shot starts at most 512 pixels from its enemy") && g_log.find("shots left out") == g_log.rfind("shots left out"), "and said once");
  }
  run_error("me:sound('squeel')", "me:sound: there is no sound \"squeel\"; did you mean \"squeal\"?");
  run_error("me:voice('SE_74')", "me:voice: a voice's name begins with VX_, not \"SE_74\"");
  run_error("me:setting('Ledgs')", "me:setting: this enemy has no setting \"Ledgs\"; did you mean \"Ledges\"?");
  run_error("me:wait()", "me:wait: it takes a number of seconds, 0 or more");
  run_error("me:wait(-1)", "me:wait: it takes a number of seconds");
  run_error("table.sort({3, 2, 1}, function(a, b) me:wait(1) return a < b end)", "me:wait can't be used here");
  run_error("return 'S'", "state \"s\" returned \"S\": there is no such state; did you mean \"s\"?");
  run_error("return 5", "state \"s\" returned a number: a state returns the next state's name, or nothing");
  run_error("me.jump = 5", "me.jump is one of the enemy's calls (me:jump): give your value another name");
  run_error("error({})", "state \"s\": an error without a text");
  run_error("local t = me.target.x", "attempt to index a nil value (field 'target')");
  run_error("coroutine.yield()", "attempt to index a nil value (global 'coroutine')");
  {   // a shot may fly backwards; an animation or a sound by a number that was worked out
    auto s = lua(one("me:shoot('bone', {speed = -120}) me:play(2 + 1) me:sound(70 + 4)"));
    World sw;
    budget_new_frame();
    enemy_script_think(s.get(), 1, sw, kDt);
    CHECK(sw.calls == " shoot 8:24:bone -2 0 anim 3 ext 38 74", "a shot backwards, numbers in place of names");
  }
  // the line of a helper far down, with the way there
  auto es = lua("local it = hod.enemy('snort')\nlocal function aim(me)\n  return me.none + 1\nend\nfunction it.states.s(me)\n  me:wait(0)\n  aim(me)\nend\n");
  World w;
  g_log.clear();
  for (int i = 0; i < 3; i++) budget_new_frame(), enemy_script_think(es.get(), 1, w, kDt);
  CHECK(logged("enemy snort: state \"s\": snort:3: attempt to perform arithmetic on a nil value (field 'none')"), "an error behind a wait");
  CHECK(logged("at snort:3 in aim") && logged("at snort:7 in"), "its traceback");
}

// ---- waits, own values, other enemies
static void waits() {
  auto es = lua("local it = hod.enemy('snort')\nit.first = 'a'\nlocal other\n"
                "it.states.a = {on_enter = function(me) me:turn() me:wait(0.05) me:heal() end,\n"
                "  each_frame = function(me) me.n = (me.n or 0) + 1 me:leash(me.n) if me.n == 3 then return 'b' end end}\n"
                "function it.states.b(me) me:jump(1) local ok = pcall(function() me:wait(0.05) error('x') end) me:jump(ok and 2 or 3) me:wait(0) return 'c' end\n"
                "function it.states.c(me) me:own_state(2) me:jump(4) return 'd' end\n"
                "function it.states.d(me) if me:every(0.05) then me:jump(5) end other = other or me if other ~= me then other:stop() end end\n");
  CHECK(es->error.empty(), "it loads");
  World w;
  std::string all;   // (0.05 as a float is a little more than three frames, as in the old language: four)
  for (int f = 0; f < 44; f++) {
    budget_new_frame();
    w.calls.clear(), w.place(1);
    enemy_script_think(es.get(), 7, w, kDt);
    w.apply();
    all += w.calls.empty() ? "." : w.calls + ";";
  }
  const char* want = " turn;... ext 42; leash 1; leash 2; leash 3; jump 1;... jump 3;.";
  CHECK(!all.compare(0, strlen(want), want), "on_enter with a wait, each_frame, a wait inside pcall");
  CHECK(all.find(" ext 48 2 -1;.... jump 4; jump 5;... jump 5;... jump 5;") != std::string::npos, "own_state waits for its end; every");
  if (g_fail) printf("  %s\n", all.c_str());
  CHECK(enemy_script_state(es.get(), 7) == "d", "its state's name");
  // another enemy: its own values, and only itself
  World w2;
  std::string first;
  for (int f = 0; f < 5; f++) w2.calls.clear(), budget_new_frame(), enemy_script_think(es.get(), 8, w2, kDt), first += w2.calls;
  CHECK(first == " turn ext 42", "a second enemy starts by itself");
  g_log.clear();
  EnemyThink t = EnemyThink::RAN;
  for (int f = 0; f < 60 && t != EnemyThink::DEAD; f++) budget_new_frame(), w2.apply(), t = enemy_script_think(es.get(), 8, w2, kDt);
  CHECK(t == EnemyThink::DEAD && logged("me:stop: this enemy does not think now"), "a state can't move another enemy");

  // hurt, gone
  auto hs = lua(one("if me:was_hit() then me:turn() end"));
  World h;
  const auto think = [&](uint64_t i) { h.calls.clear(), budget_new_frame(); enemy_script_think(hs.get(), i, h, kDt); return h.calls; };
  // (the stand-in's ext 4 is 4.5: was_hit asks both; so a world without it)
  struct Calm : World { double ext(int id, const double* a, int n) override { return id == 4 ? 0 : World::ext(id, a, n); } } calm;
  const auto quiet = [&](uint64_t i) { calm.calls.clear(), budget_new_frame(); enemy_script_think(hs.get(), i, calm, kDt); return calm.calls; };
  CHECK(think(1) == " turn", "the Host's own answer counts");
  CHECK(quiet(2).empty(), "not hit");
  enemy_script_hurt(hs.get(), 2);
  CHECK(quiet(1).empty() && quiet(2) == " turn" && quiet(2).empty(), "hit: told once, to the one that was hit");
  enemy_script_gone(hs.get(), 2);
  enemy_script_gone(hs.get(), 1);
  CHECK(hs->recs.empty(), "gone enemies leave nothing");

  // WebAssembly: start, gone, the place of a gone one given again
  auto ws = wasm("out\\enemysnort.wasm");
  World a;
  a.place(0);
  enemy_script_think(ws.get(), 1, a, kDt), enemy_script_think(ws.get(), 2, a, kDt);
  CHECK(ws->recs[1]->slot == 0 && ws->recs[2]->slot == 1, "small numbers from 0");
  enemy_script_gone(ws.get(), 1);
  enemy_script_think(ws.get(), 3, a, kDt);
  CHECK(ws->recs[3]->slot == 0 && ws->slots == 2, "a gone one's number is used again");
  IM3Function f = nullptr;
  int32_t v = 0;
  const void* rv[1] = {&v};
  CHECK(wm_call(ws->wasm, "counts", 0, nullptr, kWasmHandlerUnits, 20, &f) == WCALL_OK && !wm_get_results(ws->wasm, f, 1, rv) && v == 3001,
        "start and gone were called");
}

// ---- budgets, the time guard, the frame's share
static void numbers_and_values() {
  // a written number is the old language's 32-bit one, a worked-out one is not; other scripts keep Lua's own
  auto es = lua("local it = hod.enemy('snort')\nit.values = {n = 3, on = true, name = 'x'}\nit.values.more = 0.1\n"
                "it.states.s = {on_enter = function(me) me.n = me.n + 1 me:wait(0.1) me:leash(me:time_in_state() * 60) end,\n"
                "each_frame = function(me) me:leash(me:time_in_state() * 60) me:offset(me.n, me.on and me.more * 1e9 or 0) me.on = false end}");
  CHECK(es->error.empty(), es->error.c_str());
  World w, w2;
  std::string all;
  for (int f = 0; f < 10; f++) w.calls.clear(), budget_new_frame(), enemy_script_think(es.get(), 1, w, f % 2 ? kDt : 1.0 / 59.94), all += w.calls + ";";
  char want[200];
  snprintf(want, sizeof want, ";;;;;;; leash 8; leash 1 ext 33 4 %.6g; leash 2 ext 33 4 0;", (double)0.1f * 1e9);
  CHECK(all == want, "start values; on_enter has its own time; 0.1 is a 32-bit number; a frame is a frame");
  if (all != want) printf("  got %s\n  not %s\n", all.c_str(), want);
  for (int f = 0; f < 9; f++) w2.calls.clear(), budget_new_frame(), enemy_script_think(es.get(), 2, w2, kDt);
  CHECK(w2.calls.find("ext 33 4 1") != std::string::npos, "a second enemy starts with the same values");
  load_error("local it = hod.enemy('snort')\nit.values = 5\nit.states.a = print", ".values is a table");
  load_error("local it = hod.enemy('snort')\nit.values = {jump = 5}\nit.states.a = print", ".values: jump is one of the enemy's calls");
  load_error("local it = hod.enemy('snort')\nit.values = {t = {}}\nit.states.a = print", ".values: t must be a number, true, false or a text, not a table");
  EnemyScriptDef d = snort_def();
  d.settings = {{"Bad", "field(3, u9)"}};
  CHECK(lua(one("me:stop()"), d)->error.find("its setting \"Bad\" can't be read") == 0, "a setting that is no expression");
}
static void budgets() {
  // a loop without an end: stopped for the frame, the state starts over, the other enemy goes on, then the script is off
  auto es = lua(one("if me.loops == nil then me.loops = me:hp() < 0 end\nif me:dx('home') > 50 then me:turn() while true do end end\nme:heal()"));
  World bad, good;
  bad.home = bad.x + 100, good.home = good.x;
  g_log.clear();
  int stops = 0;
  EnemyThink t = EnemyThink::RAN;
  for (int f = 0; f < 40 && t != EnemyThink::DEAD; f++) {
    budget_new_frame();
    bad.calls.clear(), good.calls.clear();
    t = enemy_script_think(es.get(), 1, bad, kDt);
    if (t == EnemyThink::DEAD) break;
    CHECK(bad.calls == " turn", "stopped, and from the top again");
    CHECK(enemy_script_think(es.get(), 2, good, kDt) == EnemyThink::RAN && good.calls == " ext 42", "the other one thinks on");
    stops++;
  }
  CHECK(t == EnemyThink::DEAD && stops == kOverFrames - 1, "off after so many frames");
  CHECK(logged("state \"s\" was stopped for this frame and starts over: instruction budget spent (a loop needs a me:wait)"), "said once, with the reason");
  CHECK(logged("at snort:4 in"), "and where");
  CHECK(logged("turned off for the rest of this start: state \"s\" was stopped in 10 frames within 10 s"), "and that it is off");
  CHECK(enemy_script_think(es.get(), 2, good, kDt) == EnemyThink::DEAD, "all enemies of the kind are told");

  // a script's pcall can't catch the stop, nor can a wait hide it
  auto pc = lua(one("pcall(function() while true do end end)\nme:heal()"));
  World w;
  budget_new_frame();
  enemy_script_think(pc.get(), 1, w, kDt);
  CHECK(w.calls.empty(), "no pcall catches it");
  auto pw = lua(one("me:wait(0)\npcall(function() while true do end end)\nme:heal()"));
  for (int f = 0; f < 4; f++) budget_new_frame(), enemy_script_think(pw.get(), 1, w, kDt);
  CHECK(w.calls.empty() && pw->recs[1]->thread_ref == LUA_NOREF, "nor behind a wait");

  // each stretch between two waits has its own budget, and the count goes on through them
  const std::string work = "for i = 1, 70000 do end\n";   // (one instruction a turn, about)
  auto wt = lua(one("me.a = 0\nfor k = 1, 6 do\n" + work + "me:wait(0)\nend\nme:heal()"));
  int64_t most = 0;
  int f = 0;
  for (; f < 20 && w.calls.empty(); f++) {
    const int64_t before = wt->lua->charged_total;
    budget_new_frame();
    enemy_script_think(wt.get(), 1, w, kDt);
    const int64_t did = wt->lua->charged_total - before;
    most = did > most ? did : most;
    if (f < 6) CHECK(did > 69000 && did < 145000, "each frame's work is counted once");
  }
  CHECK(w.calls == " ext 42" && f == 7, "six waits, no stop");
  printf("70,000 turns of an empty loop between two waits: %lld instructions counted\n", (long long)most);

  // the time guard follows the thread: a slow Host call, then more script
  struct Slow : World {
    double sensor(int id) override {
      const int64_t end = qpc_now() + (int64_t)(30 * g_clock.qpc_per_ms);
      volatile int k = 0;
      while (qpc_now() < end) k = k + 1;
      return World::sensor(id);
    }
  } slow;
  auto tg = lua(one("me:wait(0)\nme:hp()\nfor i = 1, 50000 do end\nme:heal()"));
  g_log.clear();
  for (int i = 0; i < 2; i++) budget_new_frame(), enemy_script_think(tg.get(), 1, slow, kDt);
  CHECK(slow.calls.empty() && logged("CPU time guard"), "a think past 20 ms is stopped, behind a wait too");

  // memory: the cap turns the script off
  auto mm = lua(one("me.t = me.t or {}\nfor i = 1, 60 do me.t[#me.t + 1] = ('x'):rep(1000) .. i .. #me.t end"));
  t = EnemyThink::RAN;
  g_log.clear();
  for (int i = 0; i < 400 && t != EnemyThink::DEAD; i++) budget_new_frame(), t = enemy_script_think(mm.get(), 1, w, kDt);
  CHECK(t == EnemyThink::DEAD && logged("memory cap (16 MB) reached"), "16 MB a script");
  if (t != EnemyThink::DEAD || !logged("memory cap (16 MB) reached")) printf("%s", g_log.c_str());

  // without mods nothing marks the frames: the enemies' own thinks do
  auto un = lua(one("for i = 1, 60000 do end\nme:turn()"));
  World u1, u2;
  int both = 0;
  for (int i = 0; i < 100; i++)
    both += (enemy_script_think(un.get(), 1, u1, kDt) == EnemyThink::RAN) + (enemy_script_think(un.get(), 2, u2, kDt) == EnemyThink::RAN);
  CHECK(both == 200, "frames go on without a mod");

  // more work than a frame has room for: all of them get on, in turn, and the script stays on
  auto many = lua(one("me.n = (me.n or 0) + 1\nfor i = 1, 60000 do end\nme:leash(me.n)"));
  const int kMany = 40, kFrames = 200;
  std::vector<World> ws((size_t)kMany);
  std::vector<int> ran((size_t)kMany), last((size_t)kMany), gap((size_t)kMany);
  int64_t top = 0;
  g_log.clear();
  for (int fr = 0; fr < kFrames; fr++) {
    budget_new_frame();
    const int64_t before = many->lua->charged_total;
    for (int i = 0; i < kMany; i++)
      if (enemy_script_think(many.get(), (uint64_t)i + 1, ws[(size_t)i], kDt) == EnemyThink::RAN) {
        ran[(size_t)i]++;
        gap[(size_t)i] = std::max(gap[(size_t)i], fr - last[(size_t)i]);
        last[(size_t)i] = fr;
      }
    top = std::max<int64_t>(top, many->lua->charged_total - before);
  }
  const int least = *std::min_element(ran.begin(), ran.end()), widest = *std::max_element(gap.begin(), gap.end());
  CHECK(!many->mod->off.load() && top <= kOwnerFrameLua, "never past the script's frame budget");
  CHECK(least >= kFrames / 12 && widest <= 12, "every one of them gets on");
  CHECK(logged("some of them think a frame later"), "the log says so");
  printf("%d enemies with 60,000 instructions each: %d to %d thinks in %d frames, longest wait %d frames\n", kMany, least,
         *std::max_element(ran.begin(), ran.end()), kFrames, widest);
}

static int count(const std::string& s, const char* what) {
  int n = 0;
  for (size_t at = 0; (at = s.find(what, at)) != std::string::npos; at++) n++;
  return n;
}
static void guards() {
  const std::string code = one("for i = 1, 10 do me:shoot('bone') me:sound('squeal') me:voice('VX_PROS_ATK') me:effect(1) end");
  for (int raised = 0; raised < 2; raised++) {
    EnemyScriptDef d = snort_def();
    if (raised) d.guards = {10, 10000, 20, 10000, 10, 10000};
    auto es = lua(code, d);
    World w;
    g_log.clear();
    std::string first;
    for (int f = 0; f < 60; f++) {
      budget_new_frame();
      enemy_script_think(es.get(), 1, w, kDt);
      if (!f) first = w.calls;
    }
    const int s1 = count(first, "shoot"), n1 = count(first, "ext 43") + count(first, "ext 49"), e1 = count(first, "ext 39");
    const int s = count(w.calls, "shoot"), n = count(w.calls, "ext 43") + count(w.calls, "ext 49"), e = count(w.calls, "ext 39");
    if (!raised) {
      CHECK(s1 == 3 && n1 == 2 && e1 == 2 && s == 8 && n == 8 && e == 8, "the defaults: 3 and 8 shots, 2 and 8 sounds and effects");
      CHECK(logged("shots left out: one enemy makes at most 3 a frame and 8 a second (its data's limits: shots_a_frame, shots_a_second)") &&
            count(g_log, "left out") == 3, "said once each");
    } else {
      CHECK(s1 == 10 && n1 == 20 && e1 == 10 && s == 600 && n == 1200 && e == 600, "an author's own limits");
    }
  }
  // An attack box is there for one frame: 8 in each frame are never too many, at any frame rate; more stay 8
  for (const int fps : {30, 60, 120, 144}) {
    auto es = lua(one("for i = 1, 9 do me:attack_box(1, 2, 3, 4) end"));
    World w;
    for (int f = 0; f < 3 * fps; f++) {
      budget_new_frame();
      enemy_script_think(es.get(), 1, w, 1.0 / fps);
    }
    const int n = count(w.calls, "ext 46");
    CHECK(n == 8 * 3 * fps, "eight attack boxes in every frame");
    if (n != 8 * 3 * fps) printf("  at %d FPS: %d of %d\n", fps, n, 8 * 3 * fps);
    // an author's own lower limit is for 60 frames, those of a wait among them: 2 of 4, then a second's wait, and 2 again
    EnemyScriptDef low = snort_def();
    low.guards.attack_boxes_a_second = 2;
    auto few = lua(one("for i = 1, 4 do me:attack_box(1, 2, 3, 4) end me:wait(2.2)"), low);
    World v;
    for (int f = 0; f < 4 * fps; f++) {
      budget_new_frame();
      enemy_script_think(few.get(), 1, v, 1.0 / fps);
    }
    CHECK(count(v.calls, "ext 46") == 4, "a lower limit counts the frames of a wait");
  }
}

// ---- many enemies: threads, coming and going, cost
static void many_threads() {
  auto es = lua(read_text_file("enemy\\snort.lua"));
  const int kThreads = 8, kEach = 25, kFrames = 400;
  std::vector<std::unique_ptr<World>> w;
  for (int i = 0; i < kThreads * kEach; i++) w.push_back(std::make_unique<World>()), w.back()->x = w.back()->home = 100 + 5 * i;
  std::atomic<int> ran{0}, waited{0}, skipped{0}, dead{0};
  for (int f = 0; f < kFrames; f++) {
    budget_new_frame();
    std::vector<std::thread> t;
    for (int k = 0; k < kThreads; k++)
      t.emplace_back([&, k] {
        for (int i = k * kEach; i < (k + 1) * kEach; i++) {
          w[(size_t)i]->calls.clear(), w[(size_t)i]->place(f);
          switch (enemy_script_think(es.get(), (uint64_t)i + 1, *w[(size_t)i], kDt)) {
            case EnemyThink::RAN: ran++; break;
            case EnemyThink::WAITED: waited++; break;
            case EnemyThink::SKIPPED: skipped++; break;
            default: dead++;
          }
          w[(size_t)i]->apply();
        }
      });
    for (auto& x : t) x.join();
  }
  CHECK(!skipped && !dead && ran + waited == kThreads * kEach * kFrames, "no think is lost to a busy script");
  printf("%d enemies on %d threads, %d frames: %d ran, %d waited, %d skipped\n", kThreads * kEach, kThreads, kFrames, ran.load(),
         waited.load(), skipped.load());
}
static void come_and_go() {
  auto es = lua(one("me.a = {1, 2, 3}\nme:wait(1)"));
  World w;
  size_t settled = 0;
  for (uint64_t i = 1; i <= 20000; i++) {
    budget_new_frame();
    enemy_script_think(es.get(), i, w, kDt);
    enemy_script_gone(es.get(), i);
    if (i == 5000) settled = es->mod->mem.total.load();
  }
  const size_t now = es->mod->mem.total.load();
  CHECK(es->recs.empty() && now < settled + 200000, "20,000 enemies that waited and went leave no memory behind");
  printf("20,000 enemies came and went: %zu KB, %zu KB\n", settled >> 10, now >> 10);
}
static void cost() {
  for (int n : {1, 64, 200}) {
    auto es = lua(read_text_file("enemy\\snort.lua"));
    std::vector<World> w((size_t)n);
    for (int i = 0; i < n; i++) w[(size_t)i].x = w[(size_t)i].home = 100 + 5 * i;
    const int kFrames = 1500;
    double best = 1e9;
    int64_t ticks = 0, c0 = es->lua->charged_total;
    int thinks = 0;
    for (int f = 0; f < kFrames; f++) {
      budget_new_frame();
      for (World& k : w) k.calls.clear(), k.place(f);
      const int64_t q = qpc_now();
      for (int i = 0; i < n; i++) thinks += enemy_script_think(es.get(), (uint64_t)i + 1, w[(size_t)i], kDt) == EnemyThink::RAN;
      const int64_t d = qpc_now() - q;
      ticks += d;
      best = std::min(best, qpc_to_ms(d));
      for (World& k : w) k.apply();
    }
    const double avg = qpc_to_ms(ticks) / kFrames;
    printf("%d Snorts: %.3f ms a frame (%.2f us a think that ran, %lld instructions)\n", n, avg, qpc_to_ms(ticks) * 1000 / (thinks ? thinks : 1),
           (long long)(es->lua->charged_total - c0) / (thinks ? thinks : 1));
    if (n == 200) CHECK(avg < 3.0, "200 enemies stay far from a frame's 16.7 ms (goal: under 1 ms)");
  }
}

// ---- online: two PCs, one of them decides
// The words between them, each `late` frames on its way
struct Pc {
  std::unique_ptr<EnemyScript> es;
  World w;
  bool follow = false;
  int frame = 0;
  std::string did;        // every call of the enemy, frame by frame
  std::vector<std::string> states;
};
struct Flying {
  int at;
  EnemyWord word;
  unsigned seed;
};
static void online() {
  const std::string code =
      "local it = hod.enemy('snort')\n"
      "it.first = 'look'\n"
      "it.values = {n = 0, angry = false, name = 'x'}\n"
      "it.states.look = {on_enter = function(me) me:play('stand') end, each_frame = function(me)\n"
      "  if me:time_in_state() > 0.4 then me.n = me.n + 1 me.angry = me.n % 2 == 0 return 'shoot' end end}\n"
      "function it.states.shoot(me)\n"
      "  me:face('player') me:wait(0.3) me:shoot('mud', {speed = 60, angle = me:random(0, 40)}) me:wait(0.5)\n"
      "  if me:chance(50) then return 'run' end return 'look'\n"
      "end\n"
      "it.states.run = {on_enter = function(me) me.name = 'run' .. me.n me:play('run') end, each_frame = function(me)\n"
      "  me:walk_toward('player', 90) if me:time_in_state() > 0.8 then return 'look' end end}\n";
  const auto play = [&](int late, int start, bool handoff, const char* what) {
    Pc a, b;
    a.es = lua(code), b.es = lua(code);
    CHECK(a.es->error.empty(), "it loads");
    if (!a.es->error.empty()) return printf("%s\n", a.es->error.c_str()), void();
    CHECK(a.es->version == b.es->version && a.es->version != lua(one("me:turn()"))->version, "the same script has the same version");
    b.follow = true;
    std::vector<Flying> air;
    bool swapped = false;
    int apart = 0, most_apart = 0, shots[2] = {}, since = 0;
    std::vector<std::string> order[2];
    for (int f = 0; f < 1800; f++) {
      budget_new_frame();
      if (handoff && f == 900) swapped = true, a.follow = true, b.follow = false;
      for (Pc* p : {&a, &b}) {
        if (p == &b && f < start) continue;   // (it wakes later there)
        World& w = p->w;
        w.calls.clear(), w.place(f);
        const std::string before = enemy_script_state(p->es.get(), 1);
        for (size_t i = 0; p->follow && i < air.size();) {
            if (air[i].at <= f) {
              Flying x = std::move(air[i]);
              air.erase(air.begin() + (ptrdiff_t)i);
              x.word.age += late / 60.0;
              CHECK(enemy_script_take(p->es.get(), 1, x.word), "a word is taken");
              w.seed = x.seed;
            } else {
              i++;
            }
        }
        EnemyTurn t;
        t.follow = p->follow;
        enemy_script_think(p->es.get(), 1, w, kDt, &t);
        if (!p->follow && (t.began || (handoff && swapped && f == 900))) {
          Flying x{f + late, {}, w.seed};
          CHECK(enemy_script_give(p->es.get(), 1, &x.word) && x.word.has_values, "a word is given");
          air.push_back(std::move(x));
        }
        CHECK(!(p->follow && t.began), "a follower begins nothing itself");
        w.apply();
        const std::string now = enemy_script_state(p->es.get(), 1);
        auto& o = order[p == &b];
        if (o.empty() || (now != before) || t.began) o.push_back(now);
        if (w.calls.find("shoot own:mud") != std::string::npos) shots[p == &b]++;
      }
      const std::string sa = enemy_script_state(a.es.get(), 1), sb = f < start ? "" : enemy_script_state(b.es.get(), 1);
      if (f > start + 120) {
        since = sa == sb ? 0 : since + 1;
        apart += sa != sb, most_apart = std::max(most_apart, since);
      }
    }
    printf("%s: %d frames in another state, %d at most in a row; shots %d and %d; states %zu and %zu\n", what, apart, most_apart, shots[0], shots[1],
           order[0].size(), order[1].size());
    CHECK(most_apart <= late + 2, "never longer apart than a word needs");
    if (!start) {   // (the last ones may still be on their way)
      const size_t n = std::min(order[0].size(), order[1].size());
      CHECK(n + 2 >= std::max(order[0].size(), order[1].size()) && std::equal(order[0].begin(), order[0].begin() + (ptrdiff_t)n, order[1].begin()),
            "the same states in the same order");
    }
    CHECK(std::abs(shots[0] - shots[1]) <= 1 + start / 60, "both PCs shoot as often");
    EnemyWord x, y;
    for (int k = 0; k < 2; k++) CHECK(enemy_script_give(k ? b.es.get() : a.es.get(), 1, k ? &y : &x), "asked");
    if (!start && x.state == y.state) CHECK(x.values.size() == y.values.size(), "with the same values");
  };
  play(0, 0, false, "no delay");
  play(6, 0, false, "100 ms");
  play(18, 0, false, "300 ms");
  play(6, 300, false, "joins after 5 s");
  play(6, 0, true, "the owner changes");

  // no word: it waits, goes on in its state, and begins the next one itself once it decides
  {
    auto es = lua("local it = hod.enemy('snort')\nit.first = 'a'\nfunction it.states.a(me) me:turn() return 'b' end\nfunction it.states.b(me) me:jump(5) me:wait(9) end\n");
    World w;
    EnemyTurn t;
    t.follow = true;
    int turns = 0;
    for (int f = 0; f < 120; f++) {
      budget_new_frame();
      w.calls.clear();
      enemy_script_think(es.get(), 1, w, kDt, &t);
      turns += w.calls == " turn";
    }
    CHECK(turns == 3 && enemy_script_state(es.get(), 1) == "a", "without a word it goes on in its state, 0.75 s later");
    t.follow = false;
    w.calls.clear();
    budget_new_frame();
    enemy_script_think(es.get(), 1, w, kDt, &t);
    CHECK(t.began && enemy_script_state(es.get(), 1) == "b" && w.calls == " jump 5", "it decides now: what it chose begins at once");
  }
  // the same with a state that is only an on_enter: it doesn't run again, and what it chose isn't lost when the owner is gone
  {
    auto es = lua("local it = hod.enemy('snort')\nit.first = 'a'\nit.states.a = {on_enter = function(me) me:turn() me:wait(0.1) return 'b' end}\nfunction it.states.b(me) me:jump(5) me:wait(9) end\n");
    World w;
    EnemyTurn t;
    t.follow = true;
    int turns = 0;
    for (int f = 0; f < 200; f++) {
      budget_new_frame();
      w.calls.clear();
      enemy_script_think(es.get(), 1, w, kDt, &t);
      turns += w.calls == " turn";
    }
    CHECK(turns == 1 && !t.began && enemy_script_state(es.get(), 1) == "a", "it waits on in the state it is in");
    t.follow = false;
    w.calls.clear();
    budget_new_frame();
    enemy_script_think(es.get(), 1, w, kDt, &t);
    CHECK(t.began && enemy_script_state(es.get(), 1) == "b" && w.calls == " jump 5", "and goes on once this PC decides");
  }
  // values: every kind, gone ones, calls' names, tables; damaged words
  {
    auto a = lua(one("me.i = 7 me.f = 0.5 me.t = 'a\\0b' me.yes = true me.no = false me.list = {1} me:wait(1)")),
         b = lua(one("if me.i then me:say(tostring(me.i) .. math.type(me.i) .. ' ' .. me.f .. ' ' .. #me.t .. tostring(me.yes) .. tostring(me.no) .. tostring(me.list) .. tostring(me.old)) end\n"
                     "me.old = 1 me.list = 'mine' me:wait(1)"));
    World w;
    budget_new_frame();
    enemy_script_think(a.get(), 1, w, kDt), enemy_script_think(b.get(), 1, w, kDt);
    EnemyWord x;
    CHECK(enemy_script_give(a.get(), 1, &x) && x.has_values && x.state == 0, "given");
    std::vector<uint8_t> call = {4, 0, 't', 'u', 'r', 'n', 1};
    x.values.insert(x.values.end(), call.begin(), call.end());
    CHECK(enemy_script_take(b.get(), 1, x), "taken");
    w.calls.clear();
    budget_new_frame();
    enemy_script_think(b.get(), 1, w, kDt);
    if (w.calls != " say 7integer 0.5 3truefalsenilnil") printf("%s\n", w.calls.c_str());
    CHECK(w.calls == " say 7integer 0.5 3truefalsenilnil", "every kind of value comes over, one the owner has not goes, a table stays there");
    const std::string was = enemy_script_state(b.get(), 1);
    int refused = 0;
    for (size_t n = 1; n < x.values.size(); n++) {   // (cut anywhere: refused, or whole values)
      EnemyWord y = x;
      y.values.resize(n);
      std::vector<WordValue> all;
      if (es_read_values(y.values, &all)) continue;
      refused++;
      CHECK(!enemy_script_take(b.get(), 1, y), "a damaged word is refused");
    }
    CHECK(refused > 20, "most cuts are damage");
    EnemyWord bad = x;
    bad.state = 1;
    CHECK(!enemy_script_take(b.get(), 1, bad), "no such state");
    bad.state = -1;
    CHECK(!enemy_script_take(b.get(), 1, bad), "nor below 0");
    bad.state = 0, bad.age = NAN;
    CHECK(!enemy_script_take(b.get(), 1, bad), "no time");
    auto c = lua(one("for i = 1, 1100 do me['v' .. i] = i end me:wait(1)"));
    enemy_script_think(c.get(), 1, w, kDt);
    CHECK(enemy_script_give(c.get(), 1, &x) && !x.has_values && x.values.empty() && logged("are not sent to the other players"), "too many values: told, the state still goes");
  }
  // a taken state makes up what it is behind, in its waits
  {
    auto es = lua(one("me:wait(1) me:jump(1) me:wait(1) me:jump(2) me:wait(5)"));
    World w;
    EnemyWord x;
    x.age = 0.5;
    CHECK(enemy_script_take(es.get(), 1, x), "taken before its first think");
    int at[2] = {};
    for (int f = 1; f <= 200; f++) {
      budget_new_frame();
      w.calls.clear();
      enemy_script_think(es.get(), 1, w, kDt);
      if (w.calls == " jump 1") at[0] = f;
      if (w.calls == " jump 2") at[1] = f;
    }
    CHECK(std::abs(at[0] - 31) <= 1 && std::abs(at[1] - 91) <= 1, "half a second late: the first wait is half a second shorter, the second is whole");
  }
  // WebAssembly: its number, the same way
  {
    auto es = wasm("out\\enemysnort.wasm");
    World w;
    EnemyTurn t;
    t.follow = true;
    bool held = false;
    for (int f = 0; f < 600 && !held; f++) {
      budget_new_frame();
      w.calls.clear(), w.place(f);
      enemy_script_think(es.get(), 1, w, kDt, &t);
      w.apply();
      held = es->recs.at(1)->holding;
    }
    const int32_t next = es->recs.at(1)->held, was = es->recs.at(1)->wasm_state;
    CHECK(held && next != was, "me_set_state waits too");
    EnemyWord x;
    x.state = next;
    CHECK(enemy_script_take(es.get(), 1, x) && es->recs.at(1)->wasm_state == next && !es->recs.at(1)->holding, "and takes the owner's");
    CHECK(enemy_script_give(es.get(), 1, &x) && x.state == next && !x.has_values, "it has no values to send");
  }
}

int main() {
  setvbuf(stdout, nullptr, _IONBF, 0);
  if (!enemy_engine_ready()) return printf("FAIL no engine (line 0)\n"), 1;
  {
    auto l = lua(read_text_file("enemy\\snort.lua"));
    auto w = wasm("out\\enemysnort.wasm");
    side_by_side("enemy\\snort.hai", l.get(), w.get(), 12000, "Snort", 10);
    EnemyScriptDef d = snort_def();
    auto k = lua(read_text_file("enemy\\words.lua"), d);
    side_by_side("enemy\\words.hai", k.get(), nullptr, 12000, "words", 4);
    if (logged("turned off")) printf("%s", g_log.c_str());
  }
  every_call();
  mistakes();
  waits();
  numbers_and_values();
  budgets();
  guards();
  many_threads();
  come_and_go();
  online();
  cost();
  printf("%d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
