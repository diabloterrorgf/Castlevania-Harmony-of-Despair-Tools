// openhod: the copy-port of weapon skill 41's pieces' gravity sub_8255B7E8 (src/hod/ports/fs_f_skill41.cpp, .inc) against
// the game's generated original (gen/fs_f_skill41.inc), and its rate (framestep.h). fs_objtest.h: the world, the fakes,
// checks 1 and 2; fs_f_shottest.h: the flights.
//
// 1. Equivalence at frames = 1. 2. The hook at the setting 60 with jittering frame times.
// 3. A piece falling for a second at 30, 120 and 144 FPS and with the rate switched at every call: every word of the
//    object against the game's fall at 60 FPS.
#include "fs_f_shottest.h"

#include "../ports/fs_f_skill41.h"

extern "C" REX_FUNC(__savegprlr_29);
extern "C" REX_FUNC(__restgprlr_29);
extern "C" REX_FUNC(sub_82223348);
extern "C" REX_FUNC(sub_823C4E00);

#include "gen/fs_f_skill41.inc"

extern "C" REX_FUNC(sub_8255B7E8);  // the hook

using namespace shottest;

namespace {
constexpr u32 kSound = 172, kSoundFlags = 176, kStill = 180, kSoundOn = 192;
constexpr Const kConst[] = {{0x821C9B20, 0x411CCCCD}};
}  // namespace

OBJTEST_SAVE(29)
extern "C" REX_FUNC(sub_82223348) {  // the game object; its +4024 is compared with 2
  Record(0x82223348, ctx);
  g_w->m.W32(kGame + 4024, g_w->fixed ? 0 : Draw() % 4);
  ctx.r3.u64 = kGame;
}
OBJTEST_FAKE(823C4E00)

namespace {

void Randomize(World& w, std::mt19937& r) {
  for (u32 o = 0; o < 0x200; o += 4) Fw(w.m, kObj + o, RandomField(r));
  Links(w, 216, 1);
  w.m.W32(kObj + kSound, r() % 4 ? r() % 100 : 0xFFFFFFFF);
  w.m.W32(kObj + kSoundFlags, r());
  w.m.W8(kObj + kSoundOn, r() % 4 != 0);
  w.m.W8(kObj + kFalls, r() % 4 != 0);
  w.m.W8(kObj + kStill, r() % 4 == 0);
  w.m.W32(0x8291D918, r() % 4 ? kMap : 0);
}

const Fn kFn{"skill 41's gravity 8255B7E8",
             kConst,
             std::size(kConst),
             &gen_sub_8255B7E8,
             &hod::fs_f_skill41::Run,
             &sub_8255B7E8,
             &Randomize,
             [](const World& w) { return static_cast<u32>(w.m.R8(kObj + kFalls) != 0 && w.m.R8(kObj + kStill) == 0); },
             {}};

void Start(World& w) {
  Setup(w, kConst, std::size(kConst));
  Links(w, 216, 1);
  w.fixed = true;
  w.answer = 0;  // (vt+72: not held)
  w.m.W32(kObj + kSound, 0xFFFFFFFF);
  w.m.W8(kObj + kFalls, 1);  // (+328 stays 0: the flight's shared gravity does nothing)
  Fw(w.m, kObj + kVx, 90);
  Fw(w.m, kObj + kVy, -180);
}

}  // namespace

int main() {
  SetUnhandledExceptionFilter(&Fault);
  gen_harness::g_resolve = &TestResolve;
  hod::framestep::SetOriginalStepNow(false);
  Equivalence(kFn, 40000, 4);
  Original60(kFn);
  // the timer is read after its step: vy = 588 (T^2 / 2 + T dt / 2), so 294 T d px/s off, and its sum in y
  Shot s{"a falling piece", &sub_8255B7E8, 0, &Start, 1.0, {}, {}};
  s.words = {{kY, [](double d) { return 100 * d + 0.2; }}, {kVy, [](double d) { return 300 * d + 0.05; }}};
  RatesAndSwitches(s, 1.0);
  return Finish("skill 41's gravity's port");
}
