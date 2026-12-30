// openhod: the copy-port of the drops of Brauner's poison cloud sub_824A5920 (src/hod/ports/fs_f_dokurolls.cpp, .inc)
// against the game's generated original (gen/fs_f_dokurolls.inc), and its rate (framestep.h). fs_objtest.h: the world,
// the fakes, checks 1 and 2.
//
// 1. Equivalence at frames = 1. 2. The hook at the setting 60 with jittering frame times.
// 3. The drops of 50,000 seconds at 30, 60, 120, 144 and 240 FPS and with the rate switched every 7 calls: each puff's
//    drops a second like the game's at 60 FPS, with both puffs showing and with one. No time, no drop.
#include "fs_f_bosstest.h"

#include "../ports/fs_f_dokurolls.h"

REX_EXTERN(__savegprlr_29);
REX_EXTERN(__restgprlr_29);
REX_EXTERN(sub_823C3150);
REX_EXTERN(sub_824A6F68);
REX_EXTERN(sub_825C08C8);

#include "gen/fs_f_dokurolls.inc"

extern "C" REX_FUNC(sub_824A5920);  // the hook

using namespace bosstest;

namespace {
constexpr u32 kState = 356, kPuff2 = 400, kShow1 = 408, kShow2 = 412;
constexpr Const kConst[] = {{0x821EC750, 0x42FF0000}, {0x8291D918, kMap}};
u32 g_drops[2];
}  // namespace

OBJTEST_SAVE(29)
extern "C" REX_FUNC(sub_823C3150) {  // the room of a place
  Record(0x823C3150, ctx);
  ctx.r3.u64 = g_w->fixed ? 1 : Draw() % 3 ? 1 : Draw() % 3;
}
extern "C" REX_FUNC(sub_824A6F68) {  // makes a drop
  Record(0x824A6F68, ctx);
  ++g_drops[ctx.r4.u32 == kObj + kPuff2];
}
extern "C" REX_FUNC(sub_825C08C8) {  // (lo, hi): a random int, as the game makes it of 31 random bits
  Record(0x825C08C8, ctx);
  const u32 n = ctx.r4.u32 - ctx.r3.u32, bits = Draw() >> 1;
  // (checks 1 and 2: the few numbers that matter, often)
  ctx.r3.s64 = ctx.r3.s32 + static_cast<i32>(!g_w->fixed && n == 48 && bits % 2 ? (bits >> 1) % 3 : bits % n);
}

namespace {

void Randomize(World& w, std::mt19937& r) {
  for (u32 o = 0; o < 0x200; o += 4) Fw(w.m, kObj + o, RandomField(r));
  for (u32 o = 0; o < kAuxSize; o += 4) Fw(w.m, kAux + o, RandomField(r));
  Links(w, 216, 3);
  w.m.W32(kObj + kState, r() % 5 ? 5 : r() % 8);
  w.m.W32(0x8291D918, r() % 8 ? kMap : 0);
  Fw(w.m, kObj + kShow1, static_cast<float>(r() % 256));
  Fw(w.m, kObj + kShow2, static_cast<float>(r() % 256));
}
const Fn kFn{"poison cloud 824A5920",
             kConst,
             std::size(kConst),
             &gen_sub_824A5920,
             &hod::fs_f_dokurolls::Run,
             &sub_824A5920,
             &Randomize,
             [](const World& w) { return w.m.R32(kObj + kState); },
             {}};

// the drops a second of each puff, `to` FPS every other 7 calls
struct Drops {
  double one, two;
};
Drops Rain(int from, int to, float show1, float show2, double secs) {
  static World w;
  static bool up = false;
  if (!up) Setup(w, kConst, std::size(kConst)), up = true;
  w.fixed = true;
  w.rng.seed(777);
  Links(w, 216, 3);
  w.m.W32(kObj + kState, 5);
  Fw(w.m, kObj + kShow1, show1);
  Fw(w.m, kObj + kShow2, show2);
  g_drops[0] = g_drops[1] = 0;
  double t = 0;
  for (int i = 0; t < secs; ++i) {
    const int fps = i / 7 % 2 ? to : from;
    hod::framestep::SetOriginalStepNow(fps == 60);
    Call(w, &sub_824A5920, 1.0f / static_cast<float>(fps));
    t += 1.0 / fps;
  }
  hod::framestep::SetOriginalStepNow(false);
  return {g_drops[0] / t, g_drops[1] / t};
}

}  // namespace

int main() {
  SetUnhandledExceptionFilter(&Fault);
  gen_harness::g_resolve = &TestResolve;
  hod::framestep::SetOriginalStepNow(false);
  Equivalence(kFn, 60000, 5);
  Original60(kFn);
  for (auto [s1, s2] : {std::pair{255.0f, 255.0f}, {255.0f, 100.0f}, {100.0f, 255.0f}}) {
    const Drops o = Rain(60, 60, s1, s2, 50000);
    std::printf("puffs %.0f and %.0f: 60 FPS (the game's): %.3f and %.3f drops a second\n", s1, s2, o.one, o.two);
    // (the game's own: 1.25 each, the second only when the first has not hit)
    EXPECT(Near(o.one, s1 > 127 ? 1.25 : 0, 0.03) && Near(o.two, s2 > 127 ? 1.25 : 0, 0.04), "the game's own drops");
    for (auto [from, to] : {std::pair{30, 30}, {120, 120}, {144, 144}, {240, 240}, {120, 60}, {30, 144}}) {
      const Drops k = Rain(from, to, s1, s2, 50000);
      std::printf("  %3d / %3d FPS: %.3f and %.3f\n", from, to, k.one, k.two);
      EXPECT(Near(k.one, o.one, 0.04) && Near(k.two, o.two, 0.05), "%d / %d FPS: the drops are off", from, to);
    }
  }
  {
    World w;
    Setup(w, kConst, std::size(kConst));
    Links(w, 216, 3);
    w.fixed = true;
    w.m.W32(kObj + kState, 5);
    Fw(w.m, kObj + kShow1, 255);
    Fw(w.m, kObj + kShow2, 255);
    g_drops[0] = g_drops[1] = 0;
    for (int i = 0; i < 20000; ++i) Call(w, &sub_824A5920, 0.0f);
    EXPECT(g_drops[0] + g_drops[1] == 0, "drops while no time passes: %u", g_drops[0] + g_drops[1]);
  }
  return Finish("the poison cloud's drops");
}
