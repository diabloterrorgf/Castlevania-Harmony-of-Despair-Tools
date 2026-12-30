// openhod: the copy-ports of batch G inside four DLLs (src/hod/ports/fs_g_dllgaibonsoul, _dlldracula, _dllukofire,
// _dllberrigan) against the game's generated originals (gen/fs_g_dll*.inc, from each module's own codegen), and their rate.
// fs_f_dlltest.h: the world and the checks.
//
// 1. Equal at frames = 1 on random objects, and through the port's entry at the setting 60 with jittering frame times.
// 2. At 30, 90, 120, 144 and 240 FPS and with the rate switched at every call: the soul's Gaibon turning each way round,
//    Dracula's part falling, Ukoback's fire going out, Berigan's effect every 20th frame.
#include "fs_f_dlltest.h"

#include "fs_g_consts.h"

#define DECL(a) extern "C" REX_FUNC(a);
DECL(__savegprlr_28) DECL(__restgprlr_28) DECL(__savegprlr_29) DECL(__restgprlr_29) DECL(__savefpr_27) DECL(__restfpr_27)
DECL(sub_84E12008) DECL(sub_84E18EF0) DECL(sub_8BF113E8) DECL(sub_88D14220)
DECL(sub_84E12120) DECL(sub_8BF12380) DECL(sub_83C11C50) DECL(sub_88D12B30)  // the ports

#include "gen/fs_g_dllgaibonsoul.inc"
#include "gen/fs_g_dlldracula.inc"
#include "gen/fs_g_dllukofire.inc"
#include "gen/fs_g_dllberrigan.inc"

#define RUN(n) namespace hod::n { void Run(PPCContext& __restrict ctx, uint8_t* base, float frames); }
RUN(fs_g_dllgaibonsoul) RUN(fs_g_dlldracula) RUN(fs_g_dllukofire) RUN(fs_g_dllberrigan)

using namespace dlltest;
using namespace fs_g_test;

OBJTEST_SAVE(28)
OBJTEST_SAVE(29)
OBJTEST_SAVEF(27)
OBJTEST_FAKE(8BF113E8)
int g_effects = 0;
extern "C" REX_FUNC(sub_88D14220) { Record(0x88D14220, ctx); ++g_effects; }
extern "C" REX_FUNC(sub_84E12008) {  // is he back
  Record(0x84E12008, ctx);
  ctx.r3.u64 = g_w->fixed ? 0 : Draw() % 2;
}
extern "C" REX_FUNC(sub_84E18EF0) { Record(0x84E18EF0, ctx); ctx.f1.f64 = std::acos(std::max(-1.0, std::min(1.0, ctx.f1.f64))); }

namespace {
const Port kSoul{"the Gaibon soul", kGaibonSoul, std::size(kGaibonSoul), &gen_sub_84E12120, &hod::fs_g_dllgaibonsoul::Run,
                 &sub_84E12120, 832, 92, 100, 0x400, {0},
                 [](World& w, std::mt19937& r) {
                   w.m.W32(kObj + 832, r() % 2 << 24);
                   if (r() % 2) Fw(w.m, kObj + 820, static_cast<float>(r() % 628) / 100.0f - 3.14f);
                   if (r() % 3 == 0) w.m.W32(kObj + 92, w.m.R32(kObj + 72));
                 }};
const Port kThrown{"Dracula's part", kDracula, std::size(kDracula), &gen_sub_8BF12380, &hod::fs_g_dlldracula::Run, &sub_8BF12380,
                 17752, 164, 172, 0x4600, {0, 628, 696, 17456, 17624, 17700, 17732, 17736, 17740, 17744, 17752, 17756, 17764},
                 [](World& w, std::mt19937& r) {
                   w.m.W32(kObj + 696, dlltest::kPart);
                   for (u32 o : {628u, 17700u, 17764u}) w.m.W32(kObj + o, (r() % 4 != 0) << 24);
                   w.m.W32(kObj + 628, (r() % 4 == 0) << 24);
                   w.m.W32(kObj + 17752, r() % 3 ? 1 : 4);
                   w.m.W32(kObj + 17624, r() % 2);
                   for (u32 o : {17732u, 17736u, 17740u, 17744u}) w.m.W32(kObj + o, r() % 800 - 400);
                 }};
const Port kFire{"Ukoback's fire", kUkoFire, std::size(kUkoFire), &gen_sub_83C11C50, &hod::fs_g_dllukofire::Run, &sub_83C11C50,
                 792, 164, 172, 0x400, {0, 792},
                 [](World& w, std::mt19937& r) {
                   w.m.W32(kObj + 792, r() % 3 ? 1 : r() % 3);
                   if (r() % 2) Fw(w.m, kObj + 808, static_cast<float>(r() % 100) / 50.0f);
                 }};
const Port kBeri{"Berigan's effect", kBerrigan, std::size(kBerrigan), &gen_sub_88D12B30, &hod::fs_g_dllberrigan::Run,
                 &sub_88D12B30, 17640, 164, 172, 0x4600, {0},
                 [](World& w, std::mt19937& r) { Fw(w.m, kObj + 17640, static_cast<float>(r() % 400) / 100.0f); }};

std::function<void(World&)> Chase(float px, float py, float heading) {
  return [=](World& w) {
    Fw(w.m, kObj + 72, px);
    Fw(w.m, kObj + 76, py);
    Fw(w.m, kObj + 820, heading);
    Fw(w.m, kObj + 812, 100);
    Fw(w.m, kObj + 808, 1);
  };
}
}  // namespace

int main() {
  SetUnhandledExceptionFilter(&Fault);
  gen_harness::g_resolve = &DResolve;
  hod::framestep::SetOriginalStepNow(false);
  Equal(kSoul, 40000, 3);
  const std::map<u32, double> turn{{820, 0.1}};  // (a frame's turn where it crosses pi or ends)
  Rates(kSoul, {"turns", 0.8, Chase(9000, 7000, -1.5f), turn, {}, 0});
  Rates(kSoul, {"turns past pi", 0.8, Chase(-9000, -6000, 2.2f), turn, {}, 0});
  Rates(kSoul, {"turns down past -pi", 0.8, Chase(-9000, 8000, -2.2f), turn, {}, 0});
  Equal(kThrown, 40000, 1);
  rex_moved_by = 0x05340000;   // (another of the big bosses is at his base, whose image isn't mapped here)
  Equal(kThrown, 10000, 1);
  rex_moved_by = 0;
  // Room: half a frame's more or less of the speed after its step, 600 pixels a second at the end
  Rates(kThrown, {"falls", 1.0,
                [](World& w) {
                  w.m.W32(kObj + 696, dlltest::kPart);
                  w.m.W8(kObj + 17700, 1), w.m.W8(kObj + 17764, 1);
                  w.m.W32(kObj + 17752, 1);
                  for (u32 o : {17736u, 17744u}) w.m.W32(kObj + o, 100000);
                  for (u32 o : {17732u, 17740u}) w.m.W32(kObj + o, static_cast<u32>(-100000));
                  Fw(w.m, kObj + 17692, 60);
                  Fw(w.m, kObj + 17696, -200);
                },
                {{17688, 6.0}, {624, 6.0}}, {}, 0});
  Equal(kFire, 40000, 4);
  Rates(kFire, {"goes out", 0.4,
                [](World& w) { w.m.W32(kObj + 792, 1), Fw(w.m, kObj + 800, 100), Fw(w.m, kObj + 808, 1.5f), Fw(w.m, kObj + 812, 1); },
                {}, {}, 0});
  Equal(kBeri, 40000, 4);
  const Flight burns{"burns", 1.45, [](World& w) { Fw(w.m, kObj + 17656, 10); }, {{17648, 0.5}, {17644, 0.5}}, {{1068, 1}}, 0};
  Rates(kBeri, burns);
  for (int fps : {30, 60, 90, 120, 144, 240}) {
    g_effects = 0;
    Fly(kBeri, burns, {fps, fps, 0});
    // (the game's frame number is time * 59.94: its first two calls are both number 0, so one effect more at the start)
    const int want = fps == 60 ? 6 : 5;
    EXPECT(g_effects == want, "Berigan's effect at %d FPS: %d times in 1.45 s, want %d (frames 0, 20, 40, 60, 80)", fps,
           g_effects, want);
  }
  return Finish("batch G's DLL ports");
}
