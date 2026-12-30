// openhod: the copy-port of the thrown objects' shared gravity (src/hod/ports/fs_objgravity.cpp,
// fs_objgravity_step.inc) against the game's generated original (gen/fs_objgravity.inc), and its rate (framestep.h).
// fs_objtest.h: the world, the fakes, checks 1 and 2.
//
// 1. Equivalence at frames = 1. 2. The hook at the setting 60 with jittering frame times.
// 3. Rate: the hook at 30, 60 and 120 FPS for a second: vy = 588 * the sum of the timer's values * dt.
#include "fs_objtest.h"

#include "../ports/fs_objgravity.h"

#include "gen/fs_objgravity.inc"

extern "C" REX_FUNC(sub_824822B8);  // the hook

using namespace objtest;

namespace {

constexpr u32 kVy = 72, kStill = 180, kFalls = 262, kFallTime = 264, kReady = 328;
constexpr Const kConst[] = {{0x821C9B20, 0x411CCCCD}};

void Randomize(World& w, std::mt19937& r) {
  for (u32 o = 0; o < 0x200; o += 4) Fw(w.m, kObj + o, RandomField(r));
  Links(w, 216, 1);
  w.m.W8(kObj + kReady, r() % 8 != 0);
  w.m.W8(kObj + kFalls, r() % 4 != 0);
  w.m.W8(kObj + kStill, r() % 4 == 0);
}

const Fn kFn{"object gravity 824822B8",
             kConst,
             std::size(kConst),
             &gen_sub_824822B8,
             &hod::fs_objgravity::Run,
             &sub_824822B8,
             &Randomize,
             [](const World& w) { return static_cast<u32>(w.m.R8(kObj + kFalls) != 0 && w.m.R8(kObj + kStill) == 0); },
             {}};

void Fall() {
  for (int fps : {60, 30, 120}) {
    World w;
    Setup(w, kConst, std::size(kConst));
    Links(w, 216, 1);
    w.fixed = true;
    w.answer = 0;  // (vt+72: not held)
    w.m.W8(kObj + kReady, 1);
    w.m.W8(kObj + kFalls, 1);
    g_w = &w;
    double y = 0;
    for (int i = 0; i < fps; ++i) {
      PPCContext c = Ctx(1.0f / static_cast<float>(fps));
      sub_824822B8(c, w.m.base());
      y += static_cast<double>(Fr(w.m, kObj + kVy)) / fps;
    }
    const float vy = Fr(w.m, kObj + kVy), t = Fr(w.m, kObj + kFallTime);
    // the timer is read after its step: 588 (T^2 / 2 + T dt / 2); at 60 FPS 298.9
    const double want = 588.0 * (0.5 + 0.5 / fps);
    std::printf("object gravity %3d FPS: after 1 s vy %.4f, fell %.4f px, the timer %.5f\n", fps, vy, y, t);
    EXPECT(Near(vy, want, 0.02), "gravity %d FPS: vy %.4f, want %.4f", fps, vy, want);
    EXPECT(Near(vy, 298.9, 5.0), "gravity %d FPS: vy %.4f, 60 FPS 298.9", fps, vy);
    EXPECT(Near(t, 1.0, 1e-4), "gravity %d FPS: the timer %.5f", fps, t);
  }
}

}  // namespace

int main() {
  SetUnhandledExceptionFilter(&Fault);
  gen_harness::g_resolve = &TestResolve;
  hod::framestep::SetOriginalStepNow(false);
  Equivalence(kFn, 40000, 2);
  Original60(kFn);
  Fall();
  if (g_fail) {
    std::printf("FAIL: %d\n", g_fail);
    return 1;
  }
  std::printf("PASS: the object gravity's port\n");
  return 0;
}
