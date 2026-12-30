// openhod: the copy-ports inside the soul shots' DLLs (src/hod/ports/fs_f_dllbat, _dllcrow, _dllghost, _dllkillerfish)
// against the game's generated originals (gen/fs_f_dll*.inc, from each module's own codegen), and their rate.
// fs_f_dlltest.h: the world and the checks. The modules' addresses don't overlap, so one program holds all four.
//
// 1. Equal at frames = 1 on random objects, and through the port's entry at the setting 60 with jittering frame times.
// 2. Every per-call step in flight at 30, 90, 120, 144 and 240 FPS and with the rate switched at every call.
// 3. The search roll: its range and what counts as a hit at each rate.
#include "fs_f_dlltest.h"

#define DLL_FN(a) extern "C" REX_FUNC(sub_##a);
DLL_FN(83D94728) DLL_FN(83D98CA8) DLL_FN(83D98D88) DLL_FN(83D98F60)                          // bat
DLL_FN(83E14720) DLL_FN(83E18CA0) DLL_FN(83E18D80) DLL_FN(83E18F58)                          // crow
DLL_FN(83F12920) DLL_FN(83F18CB8) DLL_FN(83F18D98) DLL_FN(83F18E78) DLL_FN(83F190A0)         // ghost
DLL_FN(84810000) DLL_FN(848125D0) DLL_FN(84818B90) DLL_FN(84818B98) DLL_FN(84818C78)         // killer fish
DLL_FN(83D91F88) DLL_FN(83E11F80) DLL_FN(83F11F78) DLL_FN(84811DD0)                          // the ports
#define SAVED(n)                         \
  extern "C" REX_FUNC(__savegprlr_##n); \
  extern "C" REX_FUNC(__restgprlr_##n);
SAVED(21)
SAVED(22)
SAVED(26)
extern "C" REX_FUNC(__savefpr_28);
extern "C" REX_FUNC(__restfpr_28);

#include "gen/fs_f_dllbat.inc"
#include "gen/fs_f_dllcrow.inc"
#include "gen/fs_f_dllghost.inc"
#include "gen/fs_f_dllkillerfish.inc"

namespace hod {
namespace fs_f_dllbat { void Run(PPCContext& __restrict ctx, uint8_t* base, float frames); }
namespace fs_f_dllcrow { void Run(PPCContext& __restrict ctx, uint8_t* base, float frames); }
namespace fs_f_dllghost { void Run(PPCContext& __restrict ctx, uint8_t* base, float frames); }
namespace fs_f_dllkillerfish { void Run(PPCContext& __restrict ctx, uint8_t* base, float frames); }
}  // namespace hod

using namespace dlltest;

OBJTEST_SAVE(21)
OBJTEST_SAVE(22)
OBJTEST_SAVE(26)
OBJTEST_SAVEF(28)
#define MATH(a, expr) \
  extern "C" REX_FUNC(sub_##a) { Record(0x##a, ctx); const double x = ctx.f1.f64; ctx.f1.f64 = (expr); }
#define COPIED(a) extern "C" REX_FUNC(sub_##a) { gen_sub_##a(ctx, base); }  // the game's own code on both sides
const auto Acos = [](double x) { return std::acos(std::max(-1.0, std::min(1.0, x))); };
COPIED(83D94728) MATH(83D98CA8, std::sin(x)) MATH(83D98D88, std::cos(x)) MATH(83D98F60, Acos(x))
COPIED(83E14720) MATH(83E18CA0, std::sin(x)) MATH(83E18D80, std::cos(x)) MATH(83E18F58, Acos(x))
COPIED(83F12920) MATH(83F18CB8, std::sin(x)) MATH(83F18D98, std::cos(x)) MATH(83F190A0, Acos(x))
MATH(83F18E78, std::atan2(x, ctx.f2.f64))
MATH(84818B90, Acos(x)) MATH(84818B98, std::sin(x)) MATH(84818C78, std::cos(x))
OBJTEST_FAKE(84810000)
OBJTEST_FAKE(848125D0)

namespace {

#define BAT(b, c)                                                                                                       \
  {b + 0x1CD8, 0x40490FDB}, {b + 0x1CDC, 0x3727C5AC}, {b + 0x1CF8, 0x00000000}, {b + 0x1CFC, 0x43960000},               \
      {b + 0x1D00, 0x3F000000}, {b + 0x1D20, 0xC0490FDB}, {b + 0x1D24, 0xBF800000}, {b + 0x1D30, 0xC1F00000},           \
      {b + 0x1D34, 0x3E4CCCCD}, {b + 0x1D38, 0x428C0000}, {b + 0x1D3C, 0x42480000}, {b + 0x1D8C, 0x41F00000},           \
      {b + 0x1D90, 0x42C80000}, {b + 0x1D94, 0x3D4CCCCD}, {b + 0x1D98, 0x40400000}, {b + 0x1D9C, 0x3F733333},           \
      {b + 0x1DA0, 0x42200000}, {b + 0x1DA4, 0x43C80000}, {b + 0x1DA8, 0x3F59999A}, {b + 0x1DAC, 0x41A00000},           \
      {b + 0x1DB0, 0x40200000}, {b + 0x1DB4, 0x3F800000}, {b + 0x311E0, 0x40C90FDB}
constexpr Const kBat[] = {BAT(0x83D80000, )};
constexpr Const kCrow[] = {BAT(0x83E00000, )};
constexpr Const kGhost[] = {
    {0x83F01CD8, 0x40490FDB}, {0x83F01CF0, 0x3727C5AC}, {0x83F01CF8, 0x41200000}, {0x83F01CFC, 0x00000000},
    {0x83F01D00, 0x43520000}, {0x83F01D20, 0xBF800000}, {0x83F01D28, 0xC0490FDB}, {0x83F01D2C, 0xC1200000},
    {0x83F01D30, 0x3E4CCCCD}, {0x83F01D34, 0xC1F00000}, {0x83F01D38, 0x42480000}, {0x83F01D8C, 0x41F00000},
    {0x83F01D90, 0x428C0000}, {0x83F01D94, 0x3FD9999A}, {0x83F01D98, 0x3F000000}, {0x83F01D9C, 0x3CF5C28F},
    {0x83F01DA0, 0x40400000}, {0x83F01DA4, 0x40000000}, {0x83F01DA8, 0x42A00000}, {0x83F01DAC, 0x41A00000},
    {0x83F01DB0, 0x3F733333}, {0x83F01DB4, 0x3F800000}, {0x83F312A0, 0x40C90FDB},
};
constexpr Const kFish[] = {
    {0x84801CE8, 0x40490FDB}, {0x84801CEC, 0x3727C5AC}, {0x84801CF8, 0x3A83126F}, {0x84801D08, 0x3E19999A},
    {0x84801D10, 0x3D4CCCCD}, {0x84801D14, 0x3F000000}, {0x84801D18, 0x3F800000}, {0x84801D28, 0x00000000},
    {0x84801D40, 0xC0490FDB}, {0x84801D44, 0xBF800000}, {0x84801D48, 0x3E99999A}, {0x84801D4C, 0x3CA3D70A},
    {0x84801D50, 0xC37F0000}, {0x84801D54, 0x3C75C290}, {0x84801D58, 0x3FECCCCC}, {0x84801D5C, 0xCCCCCCCD},
    {0x84801D60, 0xC0800000}, {0x84801D64, 0x40800000}, {0x84801D68, 0x3C23D70B}, {0x84801D6C, 0xC3FF0000},
    {0x848311B4, 0x40C90FDB}, {0x848311C0, 0x4386DD70}, {0x848311E4, 0x40C90FDB},
};

// the shots' part list, and the fields that are numbers of something
void Part(World& w) {
  w.m.W32(kObj + 600, kPart);
  w.m.W32(kObj + 604, kPart + 132);
}
void HomingFields(World& w, std::mt19937& r) {
  Part(w);
  if (r() % 8 == 0) w.m.W32(kObj + 604, kPart);
  w.m.W32(kObj + 84, r() % 3);
  w.m.W32(kObj + 792, r() % 3 ? 2 + r() % 2 : r() % 6);
  w.m.W32(kObj + 796, r() % 5);
  w.m.W32(kObj + 860, r() % 4);
  w.m.W32(kObj + 864, 1 + r() % 4);
  for (u32 o : {868u, 869u, 870u, 871u, 880u, 881u}) w.m.W8(kObj + o, static_cast<u8>(r() % 2));
  if (r() % 2) Fw(w.m, kObj + 856, -0.01f);
  if (r() % 2) Fw(w.m, kObj + 876, static_cast<float>(r() % 60) / 100.0f);
}
const std::vector<u32> kHomingInts = {0, 84, 600, 604, 792, 796, 848, 860, 864, 868, 872, 880};

const Port kPorts[] = {
    {"bat soul", kBat, std::size(kBat), &gen_sub_83D91F88, &hod::fs_f_dllbat::Run, &sub_83D91F88, 792, 92, 100, 0x380,
     kHomingInts, &HomingFields},
    {"crow soul", kCrow, std::size(kCrow), &gen_sub_83E11F80, &hod::fs_f_dllcrow::Run, &sub_83E11F80, 792, 92, 100, 0x380,
     kHomingInts, &HomingFields},
    {"ghost soul", kGhost, std::size(kGhost), &gen_sub_83F11F78, &hod::fs_f_dllghost::Run, &sub_83F11F78, 792, 92, 100,
     0x380, kHomingInts, &HomingFields},
};
const Port kFishPort{"killer fish soul", kFish, std::size(kFish), &gen_sub_84811DD0, &hod::fs_f_dllkillerfish::Run,
                     &sub_84811DD0, 792, 92, 100, 0x360, {0, 584, 600, 604, 792, 796, 824, 828},
                     [](World& w, std::mt19937& r) {
                       Part(w);
                       w.m.W32(kObj + 584, r() % 4 ? kFnMap : 0);
                       w.m.W32(kObj + 792, r() % 4 ? 2 + r() % 2 : r() % 6);
                       w.m.W8(kObj + 796, static_cast<u8>(r() % 2));
                       w.m.W32(kObj + 824, r() % 3 ? r() % 9 : 0xFFFFFFFFu);
                       w.m.W32(kObj + 828, r() % 3 ? r() % 9 : 0xFFFFFFFFu);
                       if (r() % 2) Fw(w.m, kObj + 812, static_cast<float>(r() % 110) / 100.0f);
                       if (r() % 2) Fw(w.m, kObj + 820, static_cast<float>(r() % 628) / 100.0f - 3.14f);
                     }};

using Put = std::vector<std::pair<u32, float>>;
std::function<void(World&)> Homing(u32 state, u32 step, Put put, bool dying = false) {
  return [=](World& w) {
    Part(w);
    w.m.W32(kObj + 84, 1);
    w.m.W32(kObj + 792, state);
    w.m.W32(kObj + 796, step);
    w.m.W32(kObj + 860, 1);
    w.m.W32(kObj + 864, 2);
    w.m.W32(kObj + 872, 0xFFFFFFFFu);
    w.m.W8(kObj + 869, dying);
    Fw(w.m, kObj + 856, 100.0f);  // (no search: the roll has its own check)
    for (auto [o, v] : put) Fw(w.m, kObj + o, v);
  };
}

void HomingFlights(const Port& p, bool ghost) {
  // Room: a speed that grows or shrinks by its steps covers a little more or less way when it steps more often (the
  // move uses the speed after the step), and what follows from the place follows. A flight that turns or stops at a place
  // between two 60 FPS calls turns or stops up to one frame's step (`turn`) from where that one does.
  const double turn = ghost ? 0.03 : 0.05;
  // braking from the top speed until it is under +836 (by up to one step, so 15 % of it), then back up to it on the
  // circle
  const float top = ghost ? 80.0f : 400.0f;
  Rates(p, {"brakes", 0.6,
            Homing(3, ghost ? 2 : 3, {{832, top}, {836, ghost ? 30.0f : 110.0f}, {816, 0.6f}, {820, -0.8f}, {100, top * 0.6f},
                                      {104, -top * 0.8f}, {92, 300}, {96, -200}, {800, 5000}, {804, -4000}, {72, 5000}, {76, -4000}}),
            {{92, 3.0}, {96, 3.0}, {852, 0.02}, {832, 17.0}, {100, 17.0}, {104, 17.0}}, {}, 0});
  // speeding up toward a target it doesn't reach; 1 s later it brakes
  Rates(p, {"speeds up", 0.9,
            Homing(3, ghost ? 1 : 2, {{836, 50.0f}, {816, 0.6f}, {820, -0.8f}, {808, 6000}, {812, -8000}, {852, -0.9273f}}),
            {{92, 5.0}, {96, 5.0}, {852, 0.001}}, {}, 0});
  if (ghost) {  // ... turning toward it, each way round
    Rates(p, {"turns to its target", 1.2, Homing(3, 1, {{836, 50.0f}, {808, -6000}, {812, 8000}, {852, 1.0f}}),
              {{92, 2.0}, {96, 2.0}, {100, 1.0}, {104, 1.0}}, {}, 0});
    Rates(p, {"turns past pi", 1.2, Homing(3, 1, {{836, 50.0f}, {808, -6000}, {812, 6000}, {852, -2.9f}}),
              {{92, 2.0}, {96, 2.0}, {100, 1.0}, {104, 1.0}, {852, turn}}, {}, 0});
  } else {
    Rates(p, {"drifts", 0.45, Homing(3, 1, {{100, -200}, {104, 100}, {808, 6000}, {812, -8000}}), {{92, 3.0}, {96, 2.0}}, {}, 0});
  }
  // the circle: speed and heading go to their targets, the part appears blinking (0.5 s)
  Rates(p, {"circles, slowing down", 1.2,
            Homing(2, 0, {{832, 150}, {836, 90}, {852, 2.5f}, {92, 3000}, {96, 2000}, {840, 1}}),
            {{92, 3.0}, {96, 3.0}, {100, 2.0}, {104, 2.0}, {852, turn}, {876, 0.02}}, {}, 880});
  Rates(p, {"circles, speeding up, round past pi", 1.2,
            Homing(2, 0, {{832, 50}, {836, 90}, {852, -1.7f}, {92, 3000}, {96, -2000}, {840, 1}}),
            {{92, 3.0}, {96, 3.0}, {100, 2.0}, {104, 2.0}, {852, turn}, {876, 0.02}}, {}, 880});
  Rates(p, {"vanishes", 0.45, Homing(2, 0, {{832, 90}, {836, 90}, {852, 2.5f}, {92, 3000}, {96, 2000}, {876, 0.5f}}, true),
            {{92, 3.0}, {96, 3.0}, {100, 2.0}, {104, 2.0}, {852, turn}}, {}, 880});
  Rates(p, {"has vanished", 0.7, Homing(2, 0, {{832, 90}, {836, 90}, {852, 2.5f}, {92, 3000}, {96, 2000}, {876, 0.5f}}, true),
            {{92, 3.0}, {96, 3.0}, {100, 10.0}, {104, 10.0}, {852, 3 * turn}, {856, 0.055}, {876, 0.035}}, {}, 880});
  if (ghost)
    Rates(p, {"vanishes in its attack", 0.45,
              Homing(3, 1, {{836, 50.0f}, {808, 6000}, {812, -8000}, {852, -0.9273f}, {876, 0.5f}}, true),
              {{92, 2.0}, {96, 2.0}, {852, 0.001}}, {}, 880});
}

// the search roll of state 2: the range asked and whether a roll counts
void Rolls(const Port& p) {
  World w;
  DSetup(w, p);
  w.fixed = true;
  g_answers.clear();
  g_w = &w;
  for (auto [frames, range] : {std::pair{1.0f, 100u}, {2.0f, 50u}, {0.5f, 200u}, {60.0f / 144, 240u}, {0.25f, 400u}, {0.0f, 1000000u}})
    for (u32 roll : {0u, 1u, 99u, 100u, 199u, 200u, 399u}) {
      if (roll >= range) continue;
      std::memset(w.m.At(kObj), 0, kObjSize);
      w.m.W32(kObj, kVt);
      Homing(2, 0, {{832, 90}, {836, 90}, {92, 3000}, {856, -1.0f}})(w);
      w.m.W8(kObj + 868, 1);
      w.log.clear();
      w.saved.clear();
      g_roll = roll;
      PPCContext c = Ctx(frames / 60);
      p.run(c, w.m.base(), frames);
      u32 asked = 0;
      for (const Rec& r : w.log)
        if (r.fn == kSlot + 1228) asked = static_cast<u32>(r.a[2]);
      EXPECT(asked == range && w.m.R8(kObj + 871) == (roll == 0), "%s: at %g frames random(0, %u), want %u; a %u %s", p.name,
             frames, asked, range, roll, w.m.R8(kObj + 871) ? "counts" : "does not count");
    }
  g_roll = 1;
  std::printf("%s: the search roll is 1 in 100 / frames\n", p.name);
}

std::function<void(World&)> Fish(u32 state, u32 kind, u32 target, Put put) {
  return [=](World& w) {
    Part(w);
    w.m.W32(kObj + 584, kFnMap);
    w.m.W32(kObj + 792, state);
    w.m.W8(kObj + 796, static_cast<u8>(kind));
    w.m.W32(kObj + 824, 0xFFFFFFFFu);
    w.m.W32(kObj + 828, target);
    Fw(w.m, kObj + 804, 50.0f);
    for (auto [o, v] : put) Fw(w.m, kObj + o, v);
  };
}
void FishFlights() {
  const std::map<u32, u64> in_water{{0x600, 1}};
  const Port& p = kFishPort;
  Rates(p, {"stops", 1.1, Fish(3, 1, 0xFFFFFFFFu, {{100, 200}, {104, -120}, {820, 0.5f}}), {{92, 2.0}, {96, 1.5}, {100, 0.05}, {104, 0.05}}, {}, 0});
  // +816, the trail's timer, is by dt and starts again at 0 at other times
  Rates(p, {"vanishes, turning up", 0.98, Fish(3, 0, 0xFFFFFFFFu, {{808, 1.0f}, {820, 0.5f}}), {{92, 2.5}, {96, 2.5}, {816, 0.07}}, {}, 0});
  Rates(p, {"vanishes, turning down", 0.98, Fish(3, 0, 0xFFFFFFFFu, {{808, -1.0f}, {820, 0.5f}}), {{92, 2.5}, {96, 2.5}, {816, 0.07}}, {}, 0});
  Rates(p, {"turns to its target", 0.5, Fish(2, 0, 5, {{832, -9000}, {836, 3000}, {820, 0.4f}}), {{92, 4.0}, {96, 4.0}, {100, 1.0}, {104, 1.0}}, in_water, 0});
  Rates(p, {"turns down past -pi", 0.5, Fish(2, 0, 5, {{832, -9000}, {836, 9000}, {820, -1.9f}}), {{92, 4.0}, {96, 4.0}, {100, 1.0}, {104, 1.0}, {820, 0.15}}, in_water, 0});
}

}  // namespace

int main(int argc, char** argv) {  // (a port's name: only that one)
  SetUnhandledExceptionFilter(&Fault);
  gen_harness::g_resolve = &DResolve;
  hod::framestep::SetOriginalStepNow(false);
  const auto wanted = [&](const Port& p) { return argc < 2 || std::string(p.name).starts_with(argv[1]); };
  for (const Port& p : kPorts) {
    if (!wanted(p)) continue;
    Equal(p, 40000, 18);
    HomingFlights(p, &p == &kPorts[2]);
    Rolls(p);
  }
  if (wanted(kFishPort)) {
    Equal(kFishPort, 40000, 18);
    FishFlights();
  }
  return Finish("the soul shots' DLL ports");
}
