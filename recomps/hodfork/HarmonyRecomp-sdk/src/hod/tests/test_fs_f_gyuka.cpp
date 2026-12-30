// openhod: the copy-port of the breaking wall `gyuka`'s pieces sub_823B4148 (src/hod/ports/fs_f_gyuka.cpp, .inc)
// against the game's generated original (gen/fs_f_gyuka.inc), and its rate (framestep.h). fs_f_parttest.h: the world
// and checks.
//
// 1. The same as the game's at frames = 1 and through the hook at the setting 60.
// 2. The eleven pieces' fall at 30, 120 and 144 FPS and with the rate switched at every call, until the last one has
//    stopped spinning: every word of the pieces against the game's fall at 60 FPS.
#include "fs_f_parttest.h"

#include "../ports/fs_f_gyuka.h"

extern "C" REX_FUNC(__restgprlr_27);
extern "C" REX_FUNC(__savegprlr_27);
extern "C" REX_FUNC(sub_823B47C0);
extern "C" REX_FUNC(sub_824D3CB8);
#include "gen/fs_f_gyuka.inc"

extern "C" REX_FUNC(sub_823B4148);  // the hook

using namespace parttest;

namespace {
constexpr u32 kPieces = 308, kPieceSize = 60;
constexpr u32 At(u32 i, i32 field) { return 348 + kPieceSize * i + field; }
constexpr Const kConst[] = {
    {0x821030C4, 0x00000000}, {0x821C9B20, 0x411CCCCD},
};
}  // namespace

OBJTEST_SAVE(27)
OBJTEST_FAKE(823B47C0)  // a puff of dust
PARTTEST_ADD()

namespace {
void Randomize(World& w, std::mt19937& r) {
  Fill(w, r, 0, 0x500);
  for (u32 i = 0; i < 11; ++i) {
    Fw(w.m, kObj + At(i, 0), static_cast<float>(r() % 3 ? -0.5 : 0.02 * (r() % 10)));
    if (r() % 2) Fw(w.m, kObj + At(i, -4), static_cast<float>(r() % 200) / 1000 - 0.1f);
    if (r() % 2) Fw(w.m, kObj + At(i, 12), static_cast<float>(r() % 200) / 100);
    w.m.W8(kObj + At(i, 4), r() % 2);
    w.m.W8(kObj + At(i, 16), r() % 3 == 0);
  }
}
const Fn kFn{"the pieces 823B4148",
             kConst,
             std::size(kConst),
             &gen_sub_823B4148,
             &hod::fs_f_gyuka::Run,
             &sub_823B4148,
             &Randomize,
             [](const World& w) { return static_cast<u32>(w.m.R8(kObj + At(0, 16))); },
             {}};
}  // namespace

int main() {
  SetUnhandledExceptionFilter(&Fault);
  gen_harness::g_resolve = &TestResolve;
  Same60(kFn, 20000, 2);
  Life fall{"falling", kConst, std::size(kConst), &sub_823B4148, 2.0, {{kPieces, 11 * kPieceSize}}};
  fall.start = [](World& w) {
    for (u32 i = 0; i < 11; ++i) {
      const float side = i % 2 ? 1.0f : -1.0f, n = static_cast<float>(i);
      Fw(w.m, kObj + At(i, -40), 100 + 10 * n);
      Fw(w.m, kObj + At(i, -36), 50 + 5 * n);
      Fw(w.m, kObj + At(i, -32), side * (20 + 5 * n));
      Fw(w.m, kObj + At(i, -28), -30 - 5 * n);
      Fw(w.m, kObj + At(i, -8), side * (0.1f + 0.01f * n));
      Fw(w.m, kObj + At(i, -4), side * (0.1f + 0.01f * n));
      Fw(w.m, kObj + At(i, 8), 0.04f);
    }
  };
  fall.over = [](const World& w) { return w.m.R8(kObj + At(10, 16)) != 0; };
  // a turn's first and last spin are taken for a call, not a frame; the move is by the speed after its step
  fall.rules = {{At(0, -16), 11, kPieceSize, [](double d) { return 0.2 * 60 * d + 1e-3; }},
                {At(0, -36), 11, kPieceSize, [](double d) { return 150 * d + 0.02; }},
                {At(0, -28), 11, kPieceSize, [](double) { return 0.01; }},
                {At(0, -4), 11, kPieceSize, [](double) { return 0.03; }},  // (one step past 0, then 0)
                {At(0, 12), 11, kPieceSize, [](double d) { return 2 * d + 3e-3; }},    // stops a call after the sign turns
                {At(0, 16), 11, kPieceSize, [](double) { return 0x1000001; }, true}};  // (the stop's byte)
  fall.events = [](const World& w, std::map<std::string, double>& n) { n["dust"] += Count(w, 0x823B47C0); };
  fall.event_tol = 0;
  Rates(fall, 0.9);
  return Finish("the breaking wall's pieces");
}
