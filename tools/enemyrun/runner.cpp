// hodenemy_run.exe: an enemy's script outside the game (T-em-script-enemies step 4), with the engine OpenHoD is built from
// (tools/hodproxy/behaviour/bh_enemyscript.h and its own Lua and wasm3). hodlib/enemyrun.py starts it. Two uses:
//
//   hodenemy_run.exe serve FILE     the preview: the script runs here, the room is the caller's (enemyai.SimHost). Every
//                                   sense is a question on the output, answered by a line on the input; see serve().
//   hodenemy_run.exe compare FILE   the proof of the converter (hodlib/enemylua.py): each old script's bytecode in the old
//                                   interpreter and its Lua here, in the same made-up world, frame by frame. See compare().
//   hodenemy_run.exe copies FILE    the same for copies of base-game enemies, in their whole engine: copies.h.
// Both also write what the old one did onto a tape ("tape PATH" in a case, tape.h), and hold the new one alone against such a tape
// ("replay SEEDS FRAMES EACH PATH STATES" in place of "run"; "part" behind it: the tape has more seeds than these).
//
// FILE: lines of fields with tabs between. Of one script:
//   lua PATH | wasm PATH, id ID, anims NAME.., sounds NAME.., shots NAME.., lets_go NAME.., part NAME COUNT, setting NAME EXPRESSION, limit KEY NUMBER
// and before all of them: soundnames PATH (hodlib/soundnames.py names_file)
#define NOMINMAX
#include <windows.h>
#include <fcntl.h>
#include <io.h>

#include <algorithm>
#include <cstdio>
#include <functional>
#include <map>
#include <set>
#include <string>
#include <vector>

#include "bh_itemext.h"
#if __has_include("bh_viewscroll.h")
#include "bh_viewscroll.h"
#endif
#include "../hodproxy/behaviour/bh_thread.h"
#include "../hodproxy/behaviour/bh_engine.h"
#include "../hodproxy/behaviour/bh_enemyscript.h"

#include "tape.h"

using namespace bh;

static std::vector<std::string> g_sound_names;
static std::map<std::string, int> g_sound_ids;
static int sound_id(const char* name) {
  const auto it = g_sound_ids.find(name);
  return it == g_sound_ids.end() ? -1 : it->second;
}
static bool read_file(const std::string& path, std::string* out) {
  wchar_t w[32768];
  if (!MultiByteToWideChar(CP_UTF8, 0, path.c_str(), -1, w, 32768)) return false;
  FILE* f = _wfopen(w, L"rb");
  if (!f) return false;
  char b[65536];
  out->clear();
  for (size_t n; (n = fread(b, 1, sizeof b, f)) > 0;) out->append(b, n);
  fclose(f);
  return true;
}
static bool write_file(const std::string& path, const std::string& data) {
  wchar_t w[32768];
  if (!MultiByteToWideChar(CP_UTF8, 0, path.c_str(), -1, w, 32768)) return false;
  FILE* f = _wfopen(w, L"wb");
  if (!f) return false;
  const bool ok = fwrite(data.data(), 1, data.size(), f) == data.size();
  return !fclose(f) && ok;
}
static std::vector<std::string> split(const std::string& s, char by) {
  std::vector<std::string> v;
  size_t a = 0;
  for (size_t b; (b = s.find(by, a)) != std::string::npos; a = b + 1) v.push_back(s.substr(a, b - a));
  v.push_back(s.substr(a));
  return v;
}
static std::vector<std::vector<std::string>> read_rows(const std::string& path) {
  std::string t;
  if (!read_file(path, &t)) fprintf(stderr, "can't read %s\n", path.c_str()), exit(2);
  std::vector<std::vector<std::string>> rows;
  for (std::string& ln : split(t, '\n')) {
    if (!ln.empty() && ln.back() == '\r') ln.pop_back();
    if (!ln.empty()) rows.push_back(split(ln, '\t'));
  }
  return rows;
}
static void read_sounds(const std::string& path) {
  std::string t;
  if (!read_file(path, &t)) fprintf(stderr, "can't read %s\n", path.c_str()), exit(2);
  std::vector<std::string> all = split(t, '\n');
  for (size_t i = 2; i < all.size(); i++) {
    while (!all[i].empty() && all[i].back() == '\r') all[i].pop_back();
    if (all[i].empty() && i + 1 == all.size()) break;
    g_sound_ids.emplace(all[i], (int)g_sound_names.size());   // (a name twice: its first, as in the game)
    g_sound_names.push_back(all[i]);
  }
}
// One row of a script's description. false: it is none
static bool def_row(const std::vector<std::string>& r, EnemyScriptDef* d) {
  const std::vector<std::string> rest(r.begin() + 1, r.end());
  if (r[0] == "lua" || r[0] == "wasm") {
    d->wasm = r[0] == "wasm";
    if (!read_file(r[1], &d->code)) fprintf(stderr, "can't read %s\n", r[1].c_str()), exit(2);
  } else if (r[0] == "id") d->id = r[1];
  else if (r[0] == "anims") d->anims = rest;
  else if (r[0] == "sounds") d->sounds = rest;
  else if (r[0] == "shots") d->shots = rest;
  else if (r[0] == "lets_go") d->lets_go = rest;
  else if (r[0] == "part") d->parts.push_back({r[1], atoi(r[2].c_str())});
  else if (r[0] == "setting") d->settings.push_back({r[1], r[2]});
  else if (r[0] == "limit") {
    for (const auto& k : kEnemyGuardKeys)
      if (r[1] == k.key) d->guards.*k.at = atoi(r[2].c_str());
  } else return false;
  d->sound_id = sound_id;
  return true;
}

// ---- the preview ---------------------------------------------------------------------------------------------------------
// Input: "think INSTANCE SECONDS", "hurt INSTANCE", "gone INSTANCE". Output of a think, a line each, numbers with all digits:
//   ? sensor ID | ? ext ID A.. | ? random      a question: the next input line is its answer
//   ! WHAT ARGS..                              an action (move, gravity, walls, leash, face, turn, jump, anim, attack, own_attack,
//                                              shoot SPEED ANGLE KEY, say TEXT, ext ID A.., time SECONDS)
//   log TEXT                                   what the script or the engine writes
//   done RAN|WAITED|SKIPPED|DEAD STEPS STATE   the end: the instructions it took, and its state now
struct Pipe : hodai::Host {
  double ask() {
    fflush(stdout);
    char b[128];
    if (!fgets(b, sizeof b, stdin)) exit(0);
    return strtod(b, nullptr);
  }
  double sensor(int id) override { return printf("? sensor %d\n", id), ask(); }
  double random01() override { return printf("? random\n"), ask(); }
  double ext(int id, const double* a, int n) override {
    const bool asks = id < 32 || id == 50 || id == 51 || (id >= 58 && id <= 64);   // (let_go, let_go_alive and what is asked of parts answer)
    printf("%c ext %d", asks ? '?' : '!', id);
    for (int i = 0; i < n; i++) printf(" %.17g", a[i]);
    printf("\n");
    return asks ? ask() : 0;
  }
  void move(int m, double s) override { printf("! move %d %.17g\n", m, s); }
  void gravity(bool on) override { printf("! gravity %d\n", on); }
  void walls(bool on) override { printf("! walls %d\n", on); }
  void leash(double r) override { printf("! leash %.17g\n", r); }
  void face(int to) override { printf("! face %d\n", to); }
  void turn() override { printf("! turn\n"); }
  void jump(double h) override { printf("! jump %.17g\n", h); }
  void anim(int n) override { printf("! anim %d\n", n); }
  void attack(int n) override { printf("! attack %d\n", n); }
  void attack_own(int n) override { printf("! own_attack %d\n", n); }
  void shoot(const char* k, double s, double a) override { printf("! shoot %.17g %.17g %s\n", s, a, k); }
  void spawn(const char*, double, double) override {}
  void say(const char* t) override { printf("! say %s\n", t); }
  void time_in_state(double t) override { printf("! time %.17g\n", t); }
};
static void serve_log(const char* line) {
  for (const std::string& s : split(line, '\n'))
    if (!s.empty()) printf("log %s\n", s.c_str());
}
static int serve(const std::string& path) {
  EnemyScriptDef d;
  for (const auto& r : read_rows(path)) {
    if (r[0] == "soundnames") read_sounds(r[1]);
    else def_row(r, &d);
  }
  auto es = enemy_script_load(std::move(d), serve_log);
  printf(es->error.empty() ? "ready\n" : "error %s\n", es->error.c_str());
  fflush(stdout);
  Pipe pipe;
  char b[256], what[16];
  while (fgets(b, sizeof b, stdin)) {
    unsigned long long i = 0;
    double dt = 0;
    if (sscanf(b, "%15s %llu %lf", what, &i, &dt) < 2) continue;
    if (!strcmp(what, "hurt")) enemy_script_hurt(es.get(), i);
    else if (!strcmp(what, "gone")) enemy_script_gone(es.get(), i);
    else if (!strcmp(what, "think")) {
      static const char* const kEnds[] = {"RAN", "WAITED", "SKIPPED", "DEAD"};
      budget_new_frame();
      const int64_t c = es->lua ? es->lua->charged_total : 0;
      const EnemyThink t = enemy_script_think(es.get(), i, pipe, dt);
      const std::string state = es->lua ? enemy_script_state(es.get(), i) : "";
      printf("done %s %lld %s\n", kEnds[(int)t], es->lua ? (long long)(es->lua->charged_total - c) : 0ll, state.c_str());
      fflush(stdout);
    }
  }
  return 0;
}

// ---- the proof -----------------------------------------------------------------------------------------------------------
// Rows of a case, after its script's: "case NAME" (first), "hai PATH" (the bytecode), "state N NAME 0|1" (old state N is the
// new state NAME; 1: its on_enter), "value N NAME KIND" (old value N is me.NAME; KIND: hodlib/enemylua.py Converted.values),
// "ownshot NAME TYPE ID", and "run SEEDS FRAMES [SEEDS OF EACH STATE]" (last: it runs).
//
// The world of a case is made up: senses that jump and drift, yes / no ones that flip, a player who comes and goes, on both
// sides the same, since each side has its own copy fed by its own calls. Every old state is also started by itself with random
// values, so states a normal life seldom reaches are compared as well. After each frame: the calls (their numbers as the
// 32-bit floats the game takes), the random numbers used, the state, and every value kept.
struct Rng {
  uint32_t s;
  uint32_t next() { return s = s * 1664525u + 1013904223u, s ^ (s >> 15); }
  double unit() { return next() % 65536 / 65536.0; }
  int upto(int n) { return (int)(next() % (uint32_t)n); }
  bool chance(double p) { return unit() < p; }
};
static double fl(double v) {   // (as the game gets it; no -0)
  const float f = (float)v;
  return f == 0 ? 0 : f;
}
struct Fuzz : hodai::Host {
  Rng r;
  uint32_t draw = 1;      // the enemy's own random numbers
  bool old = false;       // the old engine's: its caps on sounds and effects sit in its Host, the new one's in the calls
  hodai::Rate snd, fx;
  uint32_t frame = 0;
  std::string calls;
  double dx = 0, dy = 0, hx = 0, hy = 0, sx = 0, sy = 0, vx = 0, vy = 0, in_state = 0, hp = 100, level = 1;
  bool yes[16] = {};
  int room[3] = {1, 1, 1}, players = 1, frame_no = 0, own_left = 0, hard = 0;
  explicit Fuzz(uint32_t seed) : r{seed * 2654435761u + 77} {
    draw = seed * 7919 + 1;
    hard = r.chance(0.4);
    level = r.chance(0.5) ? 1 : r.unit();
    for (int i = 0; i < 40; i++) new_frame();
  }
  double place(double wide) {   // near, far, and on the marks scripts ask for
    switch (r.upto(6)) {
      case 0: return 0;
      case 1: return (double)(float)(r.unit() * 16 - 8);
      case 2: return (double)(float)((r.upto(41) - 20) * 16);
      case 3: return (double)(float)((r.unit() * 2 - 1) * 60);
      default: return (double)(float)((r.unit() * 2 - 1) * wide);
    }
  }
  void new_frame() {
    frame++;
    if (r.chance(0.04)) dx = place(500);
    if (r.chance(0.04)) dy = place(250);
    if (r.chance(0.02)) hx = place(500), hy = place(250);
    if (r.chance(0.05)) sx = (r.unit() * 2 - 1) * 3, sy = (r.unit() * 2 - 1) * 2;
    if (r.chance(0.1)) sx = sy = 0;
    dx = (double)(float)(dx + sx), dy = (double)(float)(dy + sy), hx = (double)(float)(hx - sx), hy = (double)(float)(hy - sy);
    for (int i = 0; i < 16; i++)
      if (r.chance(yes[i] ? 0.15 : 0.05)) yes[i] = !yes[i];
    if (r.chance(0.02)) room[r.upto(3)] = r.upto(8) ? 1 + r.upto(2) : 0;
    if (r.chance(0.05)) room[0] = room[1] = room[2] = 1;
    if (r.chance(0.02)) players = r.upto(5) ? 1 + r.upto(2) : 0;
    if (r.chance(0.05)) players = 1;
    if (r.chance(0.2)) frame_no = r.upto(40);
    if (r.chance(0.02)) hp = r.upto(101);
    if (r.chance(0.06)) vx = (double)(float)((r.unit() * 2 - 1) * 6), vy = (double)(float)((r.unit() * 2 - 1) * 6);
    if (r.chance(0.03)) vx = 0;
    if (r.chance(0.03)) vy = 0;
    if (own_left > 0) own_left--;
  }
  void add(const char* fmt, ...) {
    char b[256];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(b, sizeof b, fmt, ap);
    va_end(ap);
    calls += b;
  }
  double sensor(int id) override {
    switch (id) {
      case 0: return (double)(float)std::hypot(dx, dy);
      case 1: return (double)(float)std::hypot(hx, hy);
      case 2: return dx;
      case 3: return hx;
      case 4: return dy;
      case 5: return hy;
      case 6: case 7: case 8: case 9: case 13: return yes[id];
      case 10: return hp * 3;
      case 11: return hp;
      case 12: return in_state;
      case 14: return players;
      default: return 0;
    }
  }
  double ext(int id, const double* a, int n) override {
    switch (id) {
      case 0: return vx;
      case 1: return vy;
      case 2: return 1.0 / 60;
      case 3: return hard;
      case 4: return yes[1] && yes[2];
      case 5: return yes[3];
      case 6: return room[(int)a[0]];
      case 7: {   // (a field of its own object: a box set or not, a small number, by its kind)
        Rng f{(uint32_t)a[0] * 31u + draw0};
        const double v = f.upto(3) == 0 ? 0 : f.upto(2) ? 1 : f.upto(9);
        return a[1] == 3 ? v * 40 : v;
      }
      case 8: return yes[4];
      case 9: return yes[5];
      case 10: return frame_no;
      case 11: return -200 + dx / 4;
      case 12: return 200 + dx / 4;
      case 13: return own_left > 0;
      case 32: vx = (double)(float)a[0], vy = (double)(float)a[1]; break;
      case 48: own_left = r_own(); break;
    }
    if (id == 38 && !(a[0] >= 0)) return 0;   // (no sound has a number below 0)
    if (old && (id == 38 || id == 43 || id == 49) && !snd.allowed(frame)) return 0;
    if (old && id == 39 && !fx.allowed(frame)) return 0;
    if (id == 38 || id == 49) {   // (by name: two numbers can have one)
      const int k = (int)a[0];
      add(" ext %d %s", id, k >= 0 && k < (int)g_sound_names.size() ? g_sound_names[(size_t)k].c_str() : "?");
      return 0;
    }
    add(" ext %d", id);
    for (int i = 0; i < n; i++) add(" %.9g", fl(id == 44 ? std::fabs(a[i]) : a[i]));
    return 0;
  }
  uint32_t draw0 = 0, own_n = 0;
  int r_own() { return (int)(++own_n * 7919 % 11); }
  void move(int m, double s) override { add(" move %d %.9g", m, m == 7 ? 0 : fl(std::fabs(s))); }   // (the engines take a speed without its sign, and none to hover)
  void gravity(bool on) override { add(" gravity %d", on); }
  void walls(bool on) override { add(" walls %d", on); }
  void leash(double v) override { add(" leash %.9g", fl(v)); }
  void face(int to) override { add(" face %d", to), yes[6] = to == 0; }
  void turn() override { add(" turn"), yes[6] = !yes[6]; }
  void jump(double h) override { add(" jump %.9g", fl(h)); }
  void anim(int n) override {   // (below 0: the engines play nothing)
    if (n >= 0) add(" anim %d", n), yes[13] = false;
  }
  void attack(int n) override {
    if (n >= 0) add(" attack %d", n), yes[13] = false;
  }
  void attack_own(int n) override { add(" own_attack %d", n); }
  void shoot(const char* key, double s, double a) override {   // "type:id:name@x,y", "own:name~seconds@x,y"
    std::string k = key;
    double x = 0, y = 0;
    const size_t at = k.find('@');
    if (at != std::string::npos) sscanf(k.c_str() + at, "@%lf,%lf", &x, &y), k.resize(at);
    if (!k.compare(0, 4, "own:")) k = k.substr(4);
    else if (sscanf(k.c_str(), "%*d:%*d:%*c") == 0 && own.count(k.substr(k.find(':', k.find(':') + 1) + 1))) k = k.substr(k.find(':', k.find(':') + 1) + 1);
    add(" shoot %s %d %.4f %.4f %.9g %.9g", k.c_str(), at != std::string::npos, x, y, fl(s), fl(a));   // (below 0: backwards)
  }
  const std::set<std::string>* own_names = nullptr;
  struct {
    const std::set<std::string>** p;
    size_t count(const std::string& s) const { return *p ? (*p)->count(s) : 0; }
  } own = {&own_names};
  void spawn(const char* n, double, double) override { add(" spawn %s", n); }
  void say(const char* t) override {   // (the old bytecode kept ASCII, 63 letters)
    std::string s;
    for (const char* p = t; *p; p++)
      if (((unsigned char)*p & 0xC0) != 0x80) s += (unsigned char)*p < 0x80 ? *p : '?';
    add(" say %s", s.substr(0, 63).c_str());
  }
  double random01() override {
    draw = (draw * 1103515245u + 12345u) & 0x7FFFFFFFu;
    return draw / 2147483648.0;
  }
  void time_in_state(double t) override { in_state = t; }
};

struct Case {
  std::string name, hai;
  EnemyScriptDef def;
  struct S { std::string name; bool enter; };
  std::map<int, S> states;
  struct V { int n; std::string name, kind; };
  std::vector<V> values;
  std::set<std::string> own_shots;
};
// A frame of the old side on a tape: its calls, how far its random numbers are, its state and values when they are other ones
struct Taped {
  std::string calls;
  uint32_t draw = 0;
  int state = -1;
  std::map<int, double> values;   // (by the old language's number of it)
#if HOD_OLD_AI
  void write(Tape* t, const Case& c, const std::string& said, uint32_t drawn, const hodai::State& st) {
    t->text(said);
    std::vector<int> changed;
    for (const Case::V& v : c.values) {
      const auto it = values.find(v.n);
      if (it == values.end() || memcmp(&it->second, &st.vars[v.n], 8)) changed.push_back(v.n), values[v.n] = st.vars[v.n];
    }
    t->num((drawn != draw) | (st.state != state) << 1 | changed.size() << 2);
    if (drawn != draw) t->raw(draw = drawn);
    if (st.state != state) t->num((uint64_t)(state = st.state));
    for (int n : changed) t->num((uint64_t)n), t->raw(values[n]);
  }
#endif
  bool read(Tape* t) {
    calls = t->text();
    const uint64_t what = t->num();
    if (what & 1) draw = t->raw<uint32_t>();
    if (what & 2) state = (int)t->num();
    for (uint64_t k = what >> 2; k && !t->bad; k--) {
      const int n = (int)t->num();
      values[n] = t->raw<double>();
    }
    return !t->bad;
  }
};
static std::string g_log;
static void keep_log(const char* line) {
  if (g_log.size() < 4000) g_log += line, g_log += "\n";
}
// The value of kind the test starts a state with
static double some_value(Rng& r, const std::string& kind) {
  if (kind == "yesno") return r.upto(2);
  const bool whole = kind.compare(0, 5, "whole") == 0, good = kind.back() == '+';
  static const double kFew[] = {0, 1, 2, 3, 5, 10, 60, 200};
  double v = r.chance(0.6) ? kFew[r.upto(8)] : whole ? r.upto(300) : (double)(float)(r.unit() * (r.chance(0.5) ? 3 : 300));
  if (!good && r.chance(0.4)) v = -v;
  return v;
}
#if HOD_OLD_AI
// One life: from the start (state -1) or from old state `state` with random values. "" or what differs first
static std::string life(const Case& c, const hodai::Program& prg, EnemyScript* es, int state, uint32_t seed, int frames,
                        std::set<int>* seen, size_t* acted, Tape* tape) {
  Fuzz a(seed), b(seed);
  a.draw0 = b.draw0 = seed;
  a.old = true;
  a.own_names = b.own_names = &c.own_shots;
  hodai::State st;
  hodai::start(prg, st);
  lua_State* L = es->lua->L;
  const uint64_t me = (uint64_t)seed * 1000 + (uint64_t)(state + 1) + 1;
  std::map<std::string, double> was;
  lua_rawgeti(L, LUA_REGISTRYINDEX, es->values_ref);
  const auto put = [&](const Case::V& v, double x) {
    if (v.kind == "yesno") lua_pushboolean(L, x != 0);
    else lua_pushnumber(L, x);
    lua_setfield(L, -2, v.name.c_str());
  };
  std::vector<double> begin;   // (the start values as the script has them, for the next life)
  for (const Case::V& v : c.values) {
    const int type = lua_getfield(L, -1, v.name.c_str());
    begin.push_back(type == LUA_TBOOLEAN ? lua_toboolean(L, -1) : type == LUA_TNUMBER ? lua_tonumber(L, -1) : NAN);
    lua_pop(L, 1);
  }
  if (state >= 0) {
    const auto it = c.states.find(state);
    if (it == c.states.end()) return lua_pop(L, 1), "";   // (nothing leads there: it was left out)
    hodai::enter(prg, st, state);
    Rng r{seed * 31 + 5};
    for (const Case::V& v : c.values) {
      const double x = some_value(r, v.kind);
      st.vars[v.n] = x;
      put(v, x);
    }
    auto rec = std::make_unique<EnemyRec>();
    rec->instance = me;
    for (size_t i = 0; i < es->states.size(); i++)
      if (es->states[i].name == it->second.name) rec->state = (int)i;
    rec->entering = it->second.enter;
    es->recs[me] = std::move(rec);
  }
  lua_pop(L, 1);
  std::string bad;
  char why[400];
  Taped was_told;
  for (int f = 0; f < frames && bad.empty(); f++) {
    budget_new_frame();
    a.calls.clear(), b.calls.clear();
    a.new_frame(), b.new_frame();
    seen->insert(st.state);
    const int before = st.state;
    hodai::step(prg, st, a);
    const EnemyThink t = enemy_script_think(es, me, b, 1.0 / 60);
    *acted += !a.calls.empty();
    if (st.dead) bad = "the old one is dead";
    if (t == EnemyThink::DEAD || t == EnemyThink::SKIPPED) bad = std::string(t == EnemyThink::DEAD ? "the new one is off: " : "the new one found no room: ") + g_log.substr(g_log.size() > 300 ? g_log.size() - 300 : 0);
    if (!bad.empty()) break;
    const EnemyRec& r = *es->recs[me];
    if (a.calls != b.calls) bad = "calls";
    else if (a.draw != b.draw) bad = "random numbers";
    else {
      const auto it = c.states.find(st.state);
      if (it == c.states.end() || es->states[(size_t)r.state].name != it->second.name || r.entering != it->second.enter) bad = "state";
    }
    if (bad.empty()) {
      lua_rawgeti(L, LUA_REGISTRYINDEX, r.me_ref);
      for (const Case::V& v : c.values) {
        const int type = lua_getfield(L, -1, v.name.c_str());
        const double x = type == LUA_TBOOLEAN ? lua_toboolean(L, -1) : lua_tonumber(L, -1), y = st.vars[v.n];
        lua_pop(L, 1);
        if (std::fabs(x - y) > 1e-9 * (1 + std::fabs(y)) || (type != LUA_TBOOLEAN && type != LUA_TNUMBER && !(type == LUA_TNIL && y == 0))) {
          snprintf(why, sizeof why, "value %s: %.17g, new %.17g", v.name.c_str(), y, x);
          bad = why;
        }
      }
      lua_pop(L, 1);
    }
    if (!bad.empty()) {
      snprintf(why, sizeof why, " (life from %d, seed %u, frame %d, old state %d -> %d, new state %s%s)\n  old", state, seed, f, before, st.state,
               es->states[(size_t)r.state].name.c_str(), r.entering ? " on_enter" : "");
      bad += why + a.calls + "\n  new" + b.calls;
    } else if (tape->on) was_told.write(tape, c, a.calls, a.draw, st);
  }
  lua_rawgeti(L, LUA_REGISTRYINDEX, es->values_ref);
  for (size_t i = 0; i < begin.size(); i++) {
    if (std::isnan(begin[i])) lua_pushnil(L), lua_setfield(L, -2, c.values[i].name.c_str());
    else put(c.values[i], begin[i]);
  }
  lua_pop(L, 1);
  enemy_script_gone(es, me);
  return bad;
}
#endif
// The same life of the Lua alone, against a tape
static std::string replay(const Case& c, EnemyScript* es, int state, uint32_t seed, int frames, Tape* tape) {
  Fuzz b(seed);
  b.draw0 = seed;
  b.own_names = &c.own_shots;
  lua_State* L = es->lua->L;
  const uint64_t me = (uint64_t)seed * 1000 + (uint64_t)(state + 1) + 1;
  const auto put = [&](const Case::V& v, double x) {
    if (v.kind == "yesno") lua_pushboolean(L, x != 0);
    else lua_pushnumber(L, x);
    lua_setfield(L, -2, v.name.c_str());
  };
  lua_rawgeti(L, LUA_REGISTRYINDEX, es->values_ref);
  std::vector<double> begin;
  for (const Case::V& v : c.values) {
    const int type = lua_getfield(L, -1, v.name.c_str());
    begin.push_back(type == LUA_TBOOLEAN ? lua_toboolean(L, -1) : type == LUA_TNUMBER ? lua_tonumber(L, -1) : NAN);
    lua_pop(L, 1);
  }
  if (state >= 0) {
    const auto it = c.states.find(state);
    if (it == c.states.end()) return lua_pop(L, 1), "";
    Rng r{seed * 31 + 5};
    for (const Case::V& v : c.values) put(v, some_value(r, v.kind));
    auto rec = std::make_unique<EnemyRec>();
    rec->instance = me;
    for (size_t i = 0; i < es->states.size(); i++)
      if (es->states[i].name == it->second.name) rec->state = (int)i;
    rec->entering = it->second.enter;
    es->recs[me] = std::move(rec);
  }
  lua_pop(L, 1);
  std::string bad;
  char why[400];
  Taped old;
  for (int f = 0; f < frames && bad.empty(); f++) {
    budget_new_frame();
    b.calls.clear(), b.new_frame();
    const EnemyThink t = enemy_script_think(es, me, b, 1.0 / 60);
    if (!old.read(tape)) return "the tape ends or is damaged";
    if (t == EnemyThink::DEAD || t == EnemyThink::SKIPPED) {
      bad = std::string(t == EnemyThink::DEAD ? "it is off: " : "it found no room: ") + g_log.substr(g_log.size() > 300 ? g_log.size() - 300 : 0);
      break;
    }
    const EnemyRec& r = *es->recs[me];
    const auto it = c.states.find(old.state);
    if (old.calls != b.calls) bad = "calls";
    else if (old.draw != b.draw) bad = "random numbers";
    else if (it == c.states.end() || es->states[(size_t)r.state].name != it->second.name || r.entering != it->second.enter) bad = "state";
    if (bad.empty()) {
      lua_rawgeti(L, LUA_REGISTRYINDEX, r.me_ref);
      for (const Case::V& v : c.values) {
        const int type = lua_getfield(L, -1, v.name.c_str());
        const double x = type == LUA_TBOOLEAN ? lua_toboolean(L, -1) : lua_tonumber(L, -1), y = old.values.count(v.n) ? old.values[v.n] : NAN;
        lua_pop(L, 1);
        if (!(x == y || std::fabs(x - y) <= 1e-9 * (1 + std::fabs(y))) || (type != LUA_TBOOLEAN && type != LUA_TNUMBER && !(type == LUA_TNIL && y == 0))) {
          snprintf(why, sizeof why, "value %s: %.17g, new %.17g", v.name.c_str(), y, x);
          bad = why;
        }
      }
      lua_pop(L, 1);
    }
    if (!bad.empty()) {
      snprintf(why, sizeof why, " (life from %d, seed %u, frame %d, old state %d, new state %s%s)\n  old", state, seed, f, old.state, es->states[(size_t)r.state].name.c_str(), r.entering ? " on_enter" : "");
      bad += why + old.calls + "\n  new" + b.calls;
    }
  }
  lua_rawgeti(L, LUA_REGISTRYINDEX, es->values_ref);
  for (size_t i = 0; i < begin.size(); i++) {
    if (std::isnan(begin[i])) lua_pushnil(L), lua_setfield(L, -2, c.values[i].name.c_str());
    else put(c.values[i], begin[i]);
  }
  lua_pop(L, 1);
  enemy_script_gone(es, me);
  return bad;
}
// A case's row "replay ..", for each of the three programs: "" or what is wrong with its tape
static std::string read_tape(const std::string& path, Tape* t) { return read_file(path, &t->data) ? "" : "can't read its tape"; }
static std::string tape_end(const std::vector<std::string>& r, const Tape& t) { return t.at == t.data.size() || (r.size() > 6 && r[6] == "part") ? "" : "the tape goes on"; }
static int compare(const std::string& path) {
  Case c;
  std::string tape_to;
  int failed = 0, cases = 0;
  size_t frames = 0;
  for (const auto& r : read_rows(path)) {
    if (r[0] == "soundnames") read_sounds(r[1]);
    else if (r[0] == "case") c = Case(), c.name = r[1], tape_to.clear();
    else if (r[0] == "tape") tape_to = r[1];
    else if (r[0] == "hai") {
      if (!read_file(r[1], &c.hai)) return fprintf(stderr, "can't read %s\n", r[1].c_str()), 2;
    } else if (r[0] == "state") c.states[atoi(r[1].c_str())] = {r[2], r[3] == "1"};
    else if (r[0] == "value") c.values.push_back({atoi(r[1].c_str()), r[2], r[3]});
    else if (r[0] == "ownshot") c.own_shots.insert(r[1]), c.def.shots.push_back(r[1]);
    else if (r[0] == "replay") {   // (its states: how many the old one had)
      cases++;
      g_log.clear();
      Tape tape;
      std::string bad = read_tape(r[4], &tape);
      auto es = enemy_script_load(c.def, keep_log);
      if (bad.empty() && !es->error.empty()) bad = es->error;
      if (bad.empty() && !es->lua) bad = "no Lua";
      const int seeds = atoi(r[1].c_str()), n = atoi(r[2].c_str()), each = atoi(r[3].c_str()), states = atoi(r[5].c_str());
      for (int s = -1; s < states && bad.empty(); s++)
        for (int k = 0; k < (s < 0 ? seeds * 4 : each) && bad.empty(); k++) {
          const int len = s < 0 ? n * 3 : n;
          bad = replay(c, es.get(), s, (uint32_t)(k + 1 + (s + 1) * 100), len, &tape);
          frames += (size_t)len;
        }
      if (bad.empty()) bad = tape_end(r, tape);
      failed += !bad.empty();
      printf("%s\t%s\t%s\n", bad.empty() ? "same" : "DIFFERENT", c.name.c_str(), bad.c_str());
      fflush(stdout);
    }
#if HOD_OLD_AI
    else if (r[0] == "run") {
      cases++;
      g_log.clear();
      hodai::Program prg;
      std::string bad;
      std::set<int> seen;
      size_t acted = 0;
      Tape tape;
      tape.on = !tape_to.empty();
      const int seeds = atoi(r[1].c_str()), n = atoi(r[2].c_str()), each = r.size() > 3 ? atoi(r[3].c_str()) : seeds;
      if (!prg.load((const uint8_t*)c.hai.data(), (uint32_t)c.hai.size())) bad = "its bytecode does not load";
      auto es = enemy_script_load(c.def, keep_log);
      if (bad.empty() && !es->error.empty()) bad = es->error;
      if (bad.empty() && !es->lua) bad = "no Lua";
      for (int s = -1; s < prg.nstates && bad.empty(); s++)
        for (int k = 0; k < (s < 0 ? seeds * 4 : each) && bad.empty(); k++) {
          const int len = s < 0 ? n * 3 : n;
          bad = life(c, prg, es.get(), s, (uint32_t)(k + 1 + (s + 1) * 100), len, &seen, &acted, &tape);
          frames += (size_t)len;
        }
      if (bad.empty() && tape.on && !write_file(tape_to, tape.data)) bad = "can't write its tape";
      failed += !bad.empty();
      printf("%s\t%s\t%zu of %d states\t%zu frames with calls\t%s\n", bad.empty() ? "same" : "DIFFERENT", c.name.c_str(), seen.size(), prg.nstates, acted, bad.c_str());
      fflush(stdout);
    }
#endif
    else if (!def_row(r, &c.def)) return fprintf(stderr, "unknown row %s\n", r[0].c_str()), 2;
  }
  printf("%d scripts, %d different, %zu frames\n", cases, failed, frames);
  return failed ? 1 : 0;
}

#include "copies.h"   // (the proof for copies of base-game enemies)

int main() {
  int n = 0;
  LPWSTR* w = CommandLineToArgvW(GetCommandLineW(), &n);
  std::vector<std::string> args;
  for (int i = 1; i < n; i++) {
    char b[8192] = "";
    WideCharToMultiByte(CP_UTF8, 0, w[i], -1, b, sizeof b, nullptr, nullptr);
    args.push_back(b);
  }
  _setmode(_fileno(stdout), _O_BINARY), _setmode(_fileno(stdin), _O_BINARY);
  if (args.size() != 2 || (args[0] != "serve" && args[0] != "compare" && args[0] != "copies")) return fprintf(stderr, "hodenemy_run.exe serve|compare|copies FILE\n"), 2;
  if (!enemy_engine_ready()) return fprintf(stderr, "the engine did not start\n"), 2;
  return args[0] == "serve" ? serve(args[1]) : args[0] == "copies" ? copies::run(args[1]) : compare(args[1]);
}
#include "../hodproxy/tests/harness/fork_stubs.inc"
