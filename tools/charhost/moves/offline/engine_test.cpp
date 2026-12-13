// The move library in the real behaviour engine (CHARACTER_PARTS_LATER_STEPS.md §3): write_mod.py writes a test mod
// with all seven moves on the Simon frame (seat 13) as the Mod Loader writes it at Start; this loads it with the
// engine's own load_mods against a mock game and drives each move as charhost.h does (input, char_state, hurt).
// Players: 0x1000 this machine's (seat 13), 0x2000 a remote copy. usage: engine_test.exe <folder with behaviour\movetest>
#define NOMINMAX
#include <windows.h>
#include <cmath>
#include <cstdio>
#include <map>
#include <string>
#include <vector>
#include "../../../hodproxy/behaviour/bh_thread.h"
#include "../../../hodproxy/behaviour/bh_engine.h"

using namespace bh;
static int g_fail = 0, g_ok = 0;
#define CHECK(c, what)                                \
  do {                                                \
    if (c) {                                          \
      g_ok++;                                         \
      printf("ok    %s\n", what);                     \
    } else {                                          \
      g_fail++;                                       \
      printf("FAIL  %s (line %d)\n", what, __LINE__); \
    }                                                 \
  } while (0)

static std::string g_log;
static void sink(const char* line) {
  g_log += line;
  g_log += "\n";
}
static uint8_t g_fake_base[16];
static int g_ctx_tag;
static double g_atk = 50;
static int32_t g_floor = 0;   // the floor push-out the mock answers (< 0: in the floor)

struct FakeP {
  uint32_t guest;
  bool local;
  int index, seat;
  std::map<uint64_t, double> mem;
};
static FakeP g_p[2];
static FakeP* fake(uint32_t g) {
  for (auto& p : g_p)
    if (p.guest == g) return &p;
  return nullptr;
}
static double& at(FakeP& p, int obj, uint32_t off) { return p.mem[((uint64_t)obj << 32) | off]; }
static bool mock_call(void*, uint8_t*, GameFn fn, const uint64_t* a, int n, const double*, uint64_t* r3, double* f1) {
  if (fn == GF_SPAWN_EVENT && n == 8) return true;
  if (fn == GF_ITEM_ROW) return g_atk >= 0 && r3 && (*r3 = 143, true);
  if (fn == GF_WEAPON_ATK) return g_atk >= 0 && f1 && (*f1 = g_atk, true);
  if (fn == GF_FLOOR_PUSH) return r3 && (*r3 = (uint32_t)g_floor, true);
  return false;
}
static bool mock_field(uint8_t* base, uint32_t g, int f, double* out) {
  FakeP* p = base == g_fake_base ? fake(g) : nullptr;
  if (!p) return false;
  switch (f) {
    case PF_HP: *out = 100; return true;
    case PF_HP_MAX: *out = 200; return true;
    case PF_MP: *out = 50; return true;
    case PF_LOCAL: *out = p->local; return true;
    case PF_ALIVE: *out = 1; return true;
    case PF_NUMBER: *out = p->index; return true;
    case PF_X: case PF_FEET_X: *out = 100; return true;
    case PF_Y: *out = 200; return true;
    case PF_FEET_Y: *out = 222; return true;
    case PF_FACING: *out = at(*p, charhost::FO_CTRL, 592) ? -1 : 1; return true;
    case PF_CHARACTER: *out = p->seat; return true;
    case PF_EQUIP0: *out = 0xC2; return true;
    default: return false;
  }
}
static int mock_players(uint8_t* base, uint32_t* out, int max) {
  int n = 0;
  for (auto& p : g_p)
    if (base == g_fake_base && n < max) out[n++] = p.guest;
  return n;
}
static std::vector<StrikeReq> g_hits;
static int mock_strike(void*, uint8_t* base, const StrikeReq& r) { return base == g_fake_base ? (g_hits.push_back(r), 1) : 0; }
static bool mock_host_rd(uint8_t* base, uint32_t g, int obj, uint32_t off, int, double* out) {
  FakeP* p = base == g_fake_base ? fake(g) : nullptr;
  if (!p) return false;
  *out = at(*p, obj, off);
  return true;
}
static bool mock_host_wr(uint8_t* base, uint32_t g, int obj, uint32_t off, int, double v) {
  FakeP* p = base == g_fake_base ? fake(g) : nullptr;
  if (!p) return false;
  at(*p, obj, off) = v;
  return true;
}
static void players_reset() {
  for (int i = 0; i < 2; i++) {
    g_p[i].guest = 0x1000u * (i + 1);
    g_p[i].local = i == 0;
    g_p[i].index = i;
    g_p[i].seat = 13;
    g_p[i].mem.clear();
    at(g_p[i], charhost::FO_CTRL, 572) = 1;   // state: stand
    at(g_p[i], charhost::FO_CTRL, 580) = 1;   // next state
    at(g_p[i], charhost::FO_CTRL, 308) = 0;   // air_mode: ground
    at(g_p[i], charhost::FO_BODY, 316) = 90;  // walk_base
    at(g_p[i], charhost::FO_JUMP, 28) = -290;
    at(g_p[i], charhost::FO_CTRL, 708) = 313.6;
  }
}
static void frame(double dt = 1.0 / 60) {
  ev_frame_mark();
  for (auto& p : g_p) {
    GameScope s(&g_ctx_tag, g_fake_base);
    ev_before_update(dt, p.guest, p.index);
    ev_player_update(dt, p.guest, p.index, 100.f);
  }
}
static void frames(int n) {
  for (int i = 0; i < n; i++) frame();
}
static LoadedMod* find(const char* id) {
  for (int i = 0; i < g_nmods; i++)
    if (!strcmp(g_mods[i]->mod.id, id)) return g_mods[i];
  return nullptr;
}
static CharRun state(int phase, int base, int other = 0) {
  GameScope s(&g_ctx_tag, g_fake_base);
  return char_state(g_p[0].guest, g_p[0].index, g_p[0].seat, phase, base, other, 1.0 / 60);
}
static void spawn(int who) {
  GameScope s(&g_ctx_tag, g_fake_base);
  char_spawn(g_p[who].guest, g_p[who].index, g_p[who].seat);
}
struct In {
  uint32_t held, pressed;
};
static In input(uint32_t held, uint32_t pressed) {   // this machine's player's input read; the words the game gets
  GameScope s(&g_ctx_tag, g_fake_base);
  uint32_t released = 0;
  bool consume = false;
  ev_input(g_p[0].guest, g_p[0].index, &held, &pressed, &released, &consume);
  return {held, pressed};
}
static bool hurt(double* amount) {   // a hit on this machine's player: true when a mod cancelled it
  GameScope s(&g_ctx_tag, g_fake_base);
  uint32_t bits = 0;
  bool cancel = false;
  ev_hurt(g_p[0].guest, K_PLAYER, 0, K_NONE, amount, &bits, &cancel);
  return cancel;
}
static double& st(int who = 0) { return at(g_p[who], charhost::FO_CTRL, 572); }
static double& next() { return at(g_p[0], charhost::FO_CTRL, 580); }
static double vx() { return at(g_p[0], charhost::FO_BODY, 336); }
static double vy() { return at(g_p[0], charhost::FO_BODY, 340); }
static void enter(int base) {   // the game takes the next state: the enter thunk, then the engine's enter
  st() = base;
  next() = base;
  state(0, base, 1);
}
static int run(int base, int max = 300) {   // updates until the move asks for another state; the count
  int n = 0;
  for (; n < max && next() == base; n++) {
    state(1, base);
    frame();
  }
  return n;
}
static void leave(int base) {
  state(2, base, (int)next());
  st() = next();
}

int main(int argc, char** argv) {
  setvbuf(stdout, nullptr, _IONBF, 0);
  if (argc < 2) {
    printf("usage: engine_test.exe <folder with behaviour\\movetest>\n");
    return 2;
  }
  thread_init();
  clock_calibrate();
  handles_init(g_handles, 1u << 16);
  g_game = {};
  g_game.call = &mock_call;
  g_game.field = &mock_field;
  g_game.players = &mock_players;
  g_game.strike = &mock_strike;
  g_game.host_rd = &mock_host_rd;
  g_game.host_wr = &mock_host_wr;
  players_reset();
  SetEnvironmentVariableA("HOD_BEHAVIOUR", "movetest");
  SetEnvironmentVariableA("HOD_FEATURE_DATA", argv[1]);
  CHECK(load_mods(1, sink) == 1, "load: the builder's mod loads (entry + moves script, moves and motions data)");
  LoadedMod* m = find("movetest");
  CHECK(m && !m->mod.off.load(), "load: the mod is on");
  if (!m || m->mod.off.load()) {
    printf("--- log\n%s---\n", g_log.c_str());
    return 1;
  }
  HostChar& c = m->mod.chars[0];
  const char* ids[] = {"mv-dash-tackle", "mv-slide", "mv-dodge-roll", "mv-uppercut", "mv-ground-pound", "mv-counter"};
  bool order = c.nstates == 6;
  for (int i = 0; order && i < 6; i++) order = !strcmp(c.states[i].id, ids[i]) && c.states[i].slot == i;
  CHECK(order, "states: six script states in the moves' order, slots 37-42");
  CHECK(c.nmotions == 6 && c.states[1].motion >= 193, "motions: six named motions on free ids");
  CHECK(c.states[3].air && c.states[4].air && c.states[5].air && !c.states[0].air && !c.states[1].air,
        "air: uppercut, ground pound and counter are air states");
  spawn(0);
  spawn(1);
  frames(2);

  // slide: Down + Jump on the ground -> 38; Jump taken from the read; a slow-down to a stop; stand
  In r = input(0x8 | 0x10, 0x10);
  CHECK(next() == 38 && !(r.pressed & 0x10) && !(r.held & 0x10) && (r.held & 0x8), "slide: Down + Jump -> state 38, Jump consumed");
  enter(38);
  CHECK(std::fabs(vx() - 270) < 1e-3, "slide: starts at 3 walks (270 px/s)");
  int n = run(38);
  CHECK(n >= 25 && n <= 28 && next() == 1, "slide: 0.45 s, then stand");
  leave(38);
  CHECK(vx() == 0, "slide: exit stops");
  // not from an attack (state 23)
  st() = 23, next() = 23;
  input(0x8 | 0x10, 0x10);
  CHECK(next() == 23, "slide: not while attacking");
  st() = 1, next() = 1;

  // dash tackle: forward twice within 0.25 s
  frames(30);
  input(0x2, 0x2);
  CHECK(next() == 1, "dash: one tap does nothing");
  frames(6);
  input(0x2, 0x2);
  CHECK(next() == 37, "dash: a second tap within 0.25 s -> state 37");
  enter(37);
  g_hits.clear();
  int dash = 0;
  double top = 0;
  for (n = 0; n < 200 && next() == 37; n++) {
    state(1, 37);
    top = std::fmax(top, vx());
    if (vx() > 359) dash++;
  }
  CHECK(std::fabs(top - 360) < 1e-3 && dash >= 20 && dash <= 22, "dash: 0.35 s at 4 walks (360 px/s)");
  CHECK(!g_hits.empty() && g_hits[0].power == 75 && std::fabs(g_hits[0].x - 114) < 1e-3 &&
            std::fabs(g_hits[0].y - 200) < 1e-3, "dash: hits ahead, power floor(50 x 1.5) = 75");
  CHECK(next() == 1, "dash: then stand");
  leave(37);
  frames(30);
  input(0x2, 0x2);
  frames(30);
  input(0x2, 0x2);
  CHECK(next() == 1, "dash: two taps 0.5 s apart do nothing");

  // dodge roll: RB; hits in the first 0.25 s are cancelled with no damage
  r = input(0x100, 0x100);
  CHECK(next() == 39 && !(r.pressed & 0x100), "roll: RB -> state 39, RB consumed");
  enter(39);
  double amt = 30;
  CHECK(hurt(&amt) && amt == 0, "roll: a hit at the start is cancelled, no damage");
  for (int i = 0; i < 18; i++) state(1, 39);
  amt = 30;
  CHECK(!hurt(&amt) && amt == 30, "roll: a hit after 0.3 s lands");
  run(39);
  CHECK(next() == 1, "roll: then stand");
  leave(39);

  // counter: the hit above opened the window; X -> 42 (the window is 1 s)
  r = input(0x20, 0x20);
  CHECK(next() == 42 && !(r.pressed & 0x20), "counter: X after a hit -> state 42");
  enter(42);
  amt = 30;
  CHECK(hurt(&amt) && amt == 0, "counter: untouchable while it lasts");
  g_hits.clear();
  g_floor = -1;   // (on the floor)
  run(42);
  CHECK(!g_hits.empty() && g_hits[0].power == 100 && next() == 1, "counter: hits (power 100), ends in stand on the floor");
  leave(42);
  g_floor = 0;
  frames(70);
  input(0x20, 0x20);
  CHECK(next() == 1, "counter: one per hit (X again does nothing)");

  // uppercut: Up + X -> 40; rises, hits, then the game's fall (15)
  r = input(0x4 | 0x20, 0x20);
  CHECK(next() == 40 && !(r.pressed & 0x20), "uppercut: Up + X -> state 40");
  enter(40);
  CHECK(vy() == -420, "uppercut: take-off at -420 px/s");
  g_hits.clear();
  n = run(40);
  CHECK(next() == 15 && n >= 25 && n <= 30 && !g_hits.empty(), "uppercut: rises ~0.47 s with hits, then fall (15)");
  leave(40);

  // the game's D-pad reaches the input a read after the buttons pressed with it (game check 2026-12-05)
  st() = 1, next() = 1;
  frames(30);
  input(0x10, 0x10);   // Jump alone: the game starts its jump
  st() = 11, next() = 11;
  frame();
  at(g_p[0], charhost::FO_BODY, 340) = -300;   // (the jump's rise)
  r = input(0x8 | 0x10, 0x8);   // Down on the next read
  CHECK(next() == 38 && !(r.held & 0x10), "late Down: Jump, then Down a read later -> slide, Jump consumed");
  enter(38);
  CHECK(vy() == 0, "late Down: the slide stops the jump's rise");
  run(38);
  leave(38);
  st() = 1, next() = 1;
  frames(30);
  input(0x20, 0x20);   // X alone: the game's whip
  st() = 23, next() = 23;
  frames(10);
  input(0x4 | 0x20, 0x4);
  CHECK(next() == 23, "late Up 10 reads after X: no uppercut");
  // held Up is the game's up pose (33): Up first, then X
  st() = 33, next() = 33;
  frames(30);
  r = input(0x4 | 0x20, 0x20);
  CHECK(next() == 40 && !(r.pressed & 0x20), "uppercut from the held-Up pose (33)");
  enter(40);
  run(40);
  leave(40);
  // counter: X during the knockback (28). The engine refuses hod.set_state in a hurt state (the game would send the
  // player straight back), so the press is taken and the counter starts on the first frame after the knockback
  st() = 1, next() = 1;
  frames(70);
  amt = 30;
  hurt(&amt);
  st() = 28, next() = 28;
  frame();
  r = input(0x20, 0x20);
  CHECK(next() == 28 && !(r.pressed & 0x20), "counter: X during the knockback (28) is taken, no state change yet");
  frames(5);
  CHECK(next() == 28, "counter: waits while the knockback lasts");
  st() = 1, next() = 1;
  frame();
  CHECK(next() == 42, "counter: X during the knockback -> state 42 once it ends");
  enter(42);
  g_floor = -1;
  run(42);
  leave(42);
  g_floor = 0;
  st() = 1, next() = 1;
  frames(70);
  amt = 30;
  hurt(&amt);
  st() = 28, next() = 28;
  frame();
  input(0x20, 0x20);
  frames(130);   // (over the runner's 2 s queue life)
  st() = 1, next() = 1;
  frame();
  CHECK(next() == 1, "counter: a press queued in a knockback that outlasts 2 s is dropped");

  // ground pound: Down + X in the air -> 41; hang, drop, land with a wide hit, recover, stand
  st() = 14, next() = 14;
  at(g_p[0], charhost::FO_CTRL, 308) = 2;
  r = input(0x8 | 0x20, 0x20);
  CHECK(next() == 41, "pound: Down + X in the air -> state 41");
  enter(41);
  for (int i = 0; i < 4; i++) state(1, 41);
  CHECK(vy() == 0, "pound: hangs first");
  for (int i = 0; i < 6; i++) state(1, 41);
  CHECK(vy() == 900, "pound: then drops at 900 px/s");
  g_hits.clear();
  g_floor = -2;
  state(1, 41);
  CHECK(g_hits.size() == 1 && g_hits[0].hw == 40 && g_hits[0].power == 100 && vy() == 0, "pound: lands with one wide hit");
  n = run(41);
  CHECK(next() == 1 && n >= 13 && n <= 16, "pound: 0.25 s recovery, then stand");
  leave(41);
  g_floor = 0;
  at(g_p[0], charhost::FO_CTRL, 308) = 0;
  st() = 1, next() = 1;

  // chained backdash: a press in the backdash -> stand + the press again next read; three, then a rest
  st() = 6;
  frame();
  r = input(0x200, 0x200);
  CHECK(next() == 1 && !(r.pressed & 0x200), "backdash: a press in state 6 cancels into stand, press held back");
  r = input(0, 0);
  CHECK((r.pressed & 0x200) && (r.held & 0x200), "backdash: the next read presses backdash again");
  st() = 1;
  frame();
  st() = 6, next() = 6;
  frame();   // (the 2nd)
  r = input(0x200, 0x200);
  input(0, 0);
  st() = 1;
  frame();
  st() = 6, next() = 6;
  frame();   // (the 3rd: the count reached, a rest starts)
  r = input(0x200, 0x200);
  CHECK(next() == 6 && !(r.pressed & 0x200), "backdash: the 4th press is dropped (rest)");
  st() = 1, next() = 1;
  frames(40);
  r = input(0x200, 0x200);
  CHECK((r.pressed & 0x200), "backdash: after the rest the native press goes through");

  CHECK(g_log.find("scripts stopped") == std::string::npos && !m->mod.off.load(), "no fallback: the mod stays on");
  if (g_fail) printf("--- log\n%s---\n", g_log.c_str());
  printf("%d passed, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
