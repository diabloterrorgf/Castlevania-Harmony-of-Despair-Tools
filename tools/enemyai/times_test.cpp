// What the enemy engines keep as time lasts as long at 30, 120 and 144 FPS as at 60 (B-em-ai-times-by-calls): the bytecode AI's clock
// (`wait`, `every`, time_in_state, its shots a second), the sounds a second, how long an `attack own` may run and the Dead Warrior's
// kept jump speed (hodai_exe.h), a copy of a DLC enemy's own states, its kept jump and the Fuma trio's wait for a partner (hodai_dlc.h).
// Built and run by times_test.py, a second time with -DOLD: then the engines get no frame time, as before, and it has to fail.
#include <cmath>
#include <cstdio>
#include <vector>
#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include "../enemyrun/dlc_guest.h"
#include "hodai_dlc.h"

static int fails = 0;
static void near_(const char* what, int fps, double got, double want, double tol) {
  const bool ok = std::fabs(got - want) <= tol;
  if (!ok) fails++;
  std::printf("%s%s at %d FPS: %.3f (at 60: %.3f)\n", ok ? "" : "FAIL ", what, fps, got, want);
}

// the game program's answer: the frames of a think at this setting (60: exactly one, whatever the clock measured)
static int g_fps = 60;
static float frames(float dt) { return g_fps == 60 ? 1.0f : dt * 60.0f; }
#ifdef OLD
static constexpr float (*kFrames)(float) = nullptr;
static double steps() { return 1.0; }
#else
static constexpr float (*kFrames)(float) = &frames;
static double steps() { return hodai::frame_steps(frames(float(1.0 / g_fps))); }
#endif

// ---- the bytecode AI
struct Host : hodai::Host {
  double tis = 0;
  int shots = 0, says = 0;
  double sensor(int id) override { return id == 12 ? tis : 0; }
  void move(int, double) override {}
  void gravity(bool) override {}
  void walls(bool) override {}
  void leash(double) override {}
  void face(int) override {}
  void turn() override {}
  void jump(double) override {}
  void anim(int) override {}
  void attack(int) override {}
  void shoot(const char*, double, double) override { shots++; }
  void spawn(const char*, double, double) override {}
  void say(const char*) override { says++; }
  void attack_own(int) override {}
  double ext(int, const double*, int) override { return 0; }
  double random01() override { return 0.5; }
  void time_in_state(double t) override { tis = t; }
};
struct Bytecode { double wait, says, shots, shots1, sounds, tis; };
static Bytecode bytecode(const std::vector<uint8_t>& wait, const std::vector<uint8_t>& every, const std::vector<uint8_t>& shoot) {
  Bytecode out{};
  hodai::Program p;
  if (!p.load(wait.data(), uint32_t(wait.size()))) { std::printf("FAIL program\n"); fails++; return out; }
  hodai::State s;
  Host h;
  hodai::start(p, s);
  int n = 0;
  for (; !h.says && n < 100 * g_fps; n++) hodai::step(p, s, h, steps());   // (wait 1.5, then say)
  out.wait = double(n) / g_fps;
  p.load(every.data(), uint32_t(every.size()));
  s = {}, h = {};
  hodai::start(p, s);
  for (n = 0; n < 10 * g_fps; n++) hodai::step(p, s, h, steps());           // (every 0.7: say)
  out.says = h.says, out.tis = h.tis;
  p.load(shoot.data(), uint32_t(shoot.size()));
  s = {}, h = {};
  hodai::start(p, s);
  for (n = 0; n < 5 * g_fps; n++) {                                         // (a shot in every think: 8 a second pass)
    hodai::step(p, s, h, steps());
    if (n + 1 == g_fps / 2) out.shots1 = h.shots;
  }
  out.shots = h.shots;
  hodai::Rate r;
  hodai::State c;
  for (n = 0; n < 5 * g_fps; n++) c.next_frame(steps()), out.sounds += r.allowed(c.frame, c.at60());
  return out;
}

// ---- hodai_exe.h
static std::vector<uint8_t> mem(0x20000);
static double g_add = 5.0;
static int g_said = 0;   // (Services::fall_anew calls)
// A hovering copy with gravity on: walls on (the game's gravity follows the think: it has to say so), then off (the
// engine's own, `sink`: the speed it leaves)
static void hover(double* said, double* sink) {
  uint8_t* b = mem.data();
  const uint32_t o = 0x1000;
  std::fill(mem.begin(), mem.end(), uint8_t(0));
  struct Hover final : hodexe::Script {
    std::shared_ptr<void> born() override { return nullptr; }
    bool step(void*, uint8_t*, void*, hodai::Host& h, bool, double, double*, double*) override { return h.move(7, 0), true; }
    void pass(void*, double) override {}
  } ai;
  hodexe::Services sv;
  sv.script = &ai, sv.frames = kFrames;
#ifndef OLD
  sv.fall_anew = [] { g_said++; };
#endif
  sv.ok = [](uint8_t*, uint32_t a, uint32_t n, uint32_t) { return a + n <= mem.size(); };
  hodexe::ClassInfo ci;
  hodai::Program none;
  hodexe::Enemy e;
  e.started = e.lined = true;
  b[o + hodexe::kActivated] = b[o + hodexe::kGravityOn] = b[o + hodexe::kCollide] = 1;
  hodexe::stf(b, o + hodexe::kGravityK, 1.0f);
  g_said = 0;
  for (int n = 0; n < 10; n++) hodexe::think(nullptr, b, o, 1.0 / g_fps, hodexe::MODE_REPLACE, none, e, sv, ci, [] {});
  *said = g_said;
  if (hodexe::ldf(b, o + hodexe::kVelY) != 0) *said = -1;
  e.gravity = 0;   // (its gravity off: nothing to say)
  hodexe::think(nullptr, b, o, 1.0 / g_fps, hodexe::MODE_REPLACE, none, e, sv, ci, [] {});
  if (g_said != *said) *said = -2;
  e.gravity = 1, e.walls = 0;
  for (int n = 0; n < 4; n++) hodexe::think(nullptr, b, o, 1.0 / g_fps, hodexe::MODE_REPLACE, none, e, sv, ci, [] {});
  *sink = hodexe::ldf(b, o + hodexe::kVelY);
}
static void exe(double* late, double* vy) {
  uint8_t* b = mem.data();
  const uint32_t o = 0x1000, st = 0xF3A4;
  std::fill(mem.begin(), mem.end(), uint8_t(0));
  struct Idle final : hodexe::Script {
    std::shared_ptr<void> born() override { return nullptr; }
    bool step(void*, uint8_t*, void*, hodai::Host&, bool, double, double*, double*) override { return true; }
    void pass(void*, double) override {}
  } idle;
  hodexe::Services sv;
  sv.script = &idle;
  sv.frames = kFrames;
  sv.ok = [](uint8_t*, uint32_t a, uint32_t n, uint32_t) { return a + n <= mem.size(); };
  hodexe::AttackOwn atk;
  atk.state_off = st, atk.busy = 1u << 4;
  sv.own_atk = &atk, sv.own_atk_n = 1;
  hodexe::ClassInfo ci;
  hodai::Program none;
  {   // (an attack whose state never ends is let go after 5 s)
    hodexe::Enemy e;
    e.started = e.atk_on = true;
    b[o + hodexe::kActivated] = 1;
    hodexe::st32(b, o + st, 4);
    int n = 0;
    for (; e.atk_on && n < 100 * g_fps; n++) hodexe::think(nullptr, b, o, 1.0 / g_fps, hodexe::MODE_EXTEND, none, e, sv, ci, [] {});
    *late = double(n) / g_fps;
  }
  // the Dead Warrior's skid cuts the AI's jump; OpenHoD's code of his think adds the whole 5 to a speed written
  // anew, and the jump goes on with the frame's share of it
  sv.own_atk = nullptr, sv.own_atk_n = 0;
  sv.air_f = 5.0, sv.vy_keep_off = st, sv.vy_keep_states = 1u << 2;
  sv.call = [](void*, uint8_t*, hodexe::GuestFn, const uint64_t*, int, const double*, uint64_t* r3) { return *r3 = 1, true; };
  sv.on_ground = [](void*, uint8_t*) {};
  hodexe::Enemy e;
  e.started = e.flight = true;
  hodexe::st32(b, o + st, 2);
  hodexe::stf(b, o + hodexe::kVelY, -200.0f);
  const float add = 5.0f * (g_fps == 60 ? 1.0f : float(1.0 / g_fps) * 60.0f);
  hodexe::think(nullptr, b, o, 1.0 / g_fps, hodexe::MODE_EXTEND, none, e, sv, ci, [&] { hodexe::stf(b, o + hodexe::kVelY, 0.0f + 5.0f); });
  *vy = hodexe::ldf(b, o + hodexe::kVelY) - add;   // (the speed he had, kept)
}

// ---- hodai_dlc.h: an enemy's object with nothing around it (every check of the game's code fails, so it calls nothing)
static uint8_t* g_mem = nullptr;
constexpr uint32_t kObj = 0x40000000, kObjBytes = 0x20000, kStack = 0x30000000, kStackBytes = 0x10000;
void dlc_call(PPCContext&, uint8_t*, uint32_t) {}
struct Copy {
  const hodlc::Base* b;
  hodlc::Setup setup;
  hodlc::Sounds snd;
  hodlc::State st;
  struct Idle final : hodexe::Script {
    std::shared_ptr<void> born() override { return nullptr; }
    bool step(void*, uint8_t*, void*, hodai::Host&, bool, double, double*, double*) override { return true; }
    void pass(void*, double) override {}
  } idle;
  Copy(const char* name, int mode) : b(&hodlc::kBases[hodlc::base_index(name)]) {
    std::memset(g_mem + kObj, 0, kObjBytes);
    std::memset(g_mem + kStack, 0, kStackBytes);
    setup.mode = mode, setup.script = mode ? &idle : nullptr, setup.box = b->box, setup.walk = b->walk, setup.sounds = &snd;
    dlc_st32(g_mem + kObj + 17404, 77), dlc_st32(g_mem + kObj + 17596, 0xFFFFFFFFu);
  }
  void think() {
    static const hodlc::Env env = {
        [](uint8_t*, uint32_t a, uint32_t n, uint32_t* lo, uint64_t* hi) {
          for (auto [at, size] : {std::pair{kObj, kObjBytes}, {kStack, kStackBytes}})
            if (a >= at && uint64_t(a) + n <= uint64_t(at) + size) return *lo = at, *hi = uint64_t(at) + size, true;
          return false;
        },
        [](uint8_t*, uint32_t, uint32_t) { return false; }, [](uint8_t*, uint32_t) -> const hodlc::Base* { return nullptr; },
        [](uint8_t*, uint32_t) { return false; }, [](bool) {}, kFrames, nullptr, nullptr, nullptr, nullptr, [] { g_said++; }};
    PPCContext ctx;
    ctx.r1.u64 = kStack + 0xE000, ctx.r3.u64 = kObj, ctx.f1.f64 = float(1.0 / g_fps);
    hodlc::think(ctx, g_mem, *b, setup, st, env);
  }
};
static double own_state(const char* name, int n, uint32_t state_at, bool measure = false) {
  Copy c(name, hodlc::MODE_REPLACE);
  c.think(), c.think();
  auto& e = c.st.e;
  e.own_n = n, e.own_auto = measure, e.own_frames = 0;
  dlc_st32(g_mem + kObj + state_at, uint32_t(n));
  if (c.b->own_state == 1) g_mem[kObj + 17617] = 1;   // (his run flag)
  int k = 0;
  for (; e.own_n == n && k < 100 * g_fps; k++) c.think();
  return double(k) / g_fps;
}
static double kept_jump() {
  Copy c("DLL_FCbat", hodlc::MODE_REPLACE);
  c.think(), c.think();
  auto& e = c.st.e;
  e.lift = 1, e.lift_q = -1, e.lift_wait = 1 << 20, e.jump_h = 48, e.jump_age = 0;
  int k = 0;
  for (; e.jump_h > 0 && k < 100 * g_fps; k++) c.think();
  return double(k) / g_fps;
}
static int dlc_hover() {   // (a walker of the DLC, its gravity on: how often it says so in 10 thinks; -1: also with gravity off)
  Copy c("DLL_FCmummy", hodlc::MODE_REPLACE);
  c.think(), c.think();
  auto& e = c.st.e;
  const auto run = [&](uint8_t gravity) {
    g_said = 0;
    for (int k = 0; k < 10; k++) e.move = 7, g_mem[kObj + 553] = gravity, c.think();
    return g_said;
  };
  const int on = run(1);
  return run(0) ? -1 : on;
}
static double alone() {   // (Dokugan's setup looks for a partner that isn't there)
  Copy c("DLL_FuDokugan", hodlc::MODE_NONE);
  dlc_st32(g_mem + kObj + 17604, 2);
  int k = 0;
  for (; dlc_ld32(g_mem + kObj + 17604) == 2 && k < 100 * g_fps; k++) c.think();
  return double(k) / g_fps;
}

int main(int argc, char** argv) {
  std::vector<uint8_t> prog[3];
  for (int i = 0; i < 3 && i + 1 < argc; i++) {
    FILE* f = fopen(argv[i + 1], "rb");
    if (!f) return 2;
    prog[i].resize(1 << 16);
    prog[i].resize(fread(prog[i].data(), 1, prog[i].size(), f));
    fclose(f);
  }
  g_mem = static_cast<uint8_t*>(VirtualAlloc(nullptr, 1ull << 32, MEM_RESERVE, PAGE_READWRITE));
  VirtualAlloc(g_mem + kObj, kObjBytes, MEM_COMMIT, PAGE_READWRITE);
  VirtualAlloc(g_mem + kStack, kStackBytes, MEM_COMMIT, PAGE_READWRITE);
  Bytecode b0{};
  double late0 = 0, count0 = 0, jump0 = 0, alone0 = 0;
  for (int fps : {60, 30, 120, 144}) {
    g_fps = fps;
    const Bytecode b = bytecode(prog[0], prog[1], prog[2]);
    double late, vy;
    exe(&late, &vy);
    double said, sink;
    hover(&said, &sink);
    const double count = own_state("DLL_FcDracula", 4, 17604), jump = kept_jump(), al = alone();
    if (fps == 60) {
      b0 = b, late0 = late, count0 = count, jump0 = jump, alone0 = al;
      near_("(the values at 60) wait 1.5", 60, b.wait, 92 / 60.0, 1e-9);   // (its sums of 1/60 end just under)
      near_("... an own state's limit", 60, count, 30, 1e-9);
      near_("... an attack own's", 60, late, 301 / 60.0, 1e-9);
      near_("... a kept jump's", 60, jump, 31 / 60.0, 1e-9);
      near_("... the wait for a partner", 60, al, 181 / 60.0, 1e-9);
      near_("... shots in 5 s", 60, b.shots, 40, 0);
    }
    // (his room measure goes a cell further in each call: it gets as many calls at every rate)
    near_("(calls of) his room measure", fps, own_state("DLL_FcDracula", 0, 17604, true) * fps, 600, 0.01);
    const double f = 1.0 / 60 + 1.0 / fps + 1e-9;   // (a frame of each)
    near_("wait 1.5", fps, b.wait, b0.wait, f);
    near_("every 0.7, times in 10 s", fps, b.says, b0.says, 1);
    near_("time_in_state after 10 s", fps, b.tis, b0.tis, f);
    near_("shots in 5 s", fps, b.shots, b0.shots, 1);
    near_("shots in the first half second", fps, b.shots1, b0.shots1, 0);
    near_("sounds in 5 s", fps, b.sounds, b0.sounds, 1);
    near_("an attack own that never ends", fps, late, late0, f);
    near_("the Dead Warrior's jump speed", fps, vy, -200, 1e-3);
#ifndef OLD
    const int dlc = dlc_hover();
    if (said != 10 || dlc != 10) fails++, std::printf("FAIL a hovering copy with gravity on says so in 10 thinks of 10: %g, a DLC one %d\n", said, dlc);
#endif
    near_("a hovering copy with walls off sinks, px/s", fps, sink, 10, 0.02);
    near_("R. The Count's own state that never ends", fps, count, count0, f);
    near_("a jump kept while the box check runs", fps, jump, jump0, f);
    near_("the Fuma trio's wait for a partner", fps, al, alone0, 0.5 + f);   // (it looks every 15 thinks)
  }
  std::printf(fails ? "%d failed\n" : "times: all passed\n", fails);
  return fails ? 1 : 0;
}
