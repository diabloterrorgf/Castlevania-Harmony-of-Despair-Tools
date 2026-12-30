// openhod: the copy-ports inside two DLC enemies' DLLs (src/hod/ports/fs_f_dllgaibon, fs_f_dllukoback) against the game's
// generated originals (gen/fs_f_dll*.inc, from each module's own codegen), and their rate. fs_f_dlltest.h: the world and
// the checks.
//
// 1. Equal at frames = 1 on random objects, and through the port's entry at the setting 60 with jittering frame times.
// 2. In flight at 30, 90, 120, 144 and 240 FPS and with the rate switched at every call: Gaibon turning each way round to
//    fly to the player's side, and slowing down; Ukoback sliding to his stop, bursting and fading.
#include "fs_f_dlltest.h"

#define DLL_FN(a) extern "C" REX_FUNC(sub_##a);
DLL_FN(88D91A08) DLL_FN(88D91A80) DLL_FN(88D96990) DLL_FN(88D96998) DLL_FN(88D96A78)  // Gaibon
DLL_FN(88790000) DLL_FN(88793F88) DLL_FN(88794370) DLL_FN(88798820)                   // Ukoback
DLL_FN(88D91BF8) DLL_FN(88791F60)                                                     // the ports
extern "C" REX_FUNC(__savegprlr_27);
extern "C" REX_FUNC(__restgprlr_27);

#include "gen/fs_f_dllgaibon.inc"
#include "gen/fs_f_dllukoback.inc"

namespace hod {
namespace fs_f_dllgaibon { void Run(PPCContext& __restrict ctx, uint8_t* base, float frames); }
namespace fs_f_dllukoback { void Run(PPCContext& __restrict ctx, uint8_t* base, float frames); }
}  // namespace hod

using namespace dlltest;

OBJTEST_SAVE(27)
#define MATH(a, expr) \
  extern "C" REX_FUNC(sub_##a) { Record(0x##a, ctx); const double x = ctx.f1.f64; ctx.f1.f64 = (expr); }
MATH(88D96990, std::acos(std::max(-1.0, std::min(1.0, x))))
MATH(88D96998, std::sin(x))
MATH(88D96A78, std::cos(x))
extern "C" REX_FUNC(sub_88D91A80) { gen_sub_88D91A80(ctx, base); }  // does he chase: the game's own code on both sides
OBJTEST_FAKE(88D91A08)
OBJTEST_FAKE(88790000)
OBJTEST_FAKE(88793F88)
OBJTEST_FAKE(88794370)
extern "C" REX_FUNC(sub_88798820) {  // memcpy
  Record(0x88798820, ctx);
  std::memcpy(g_w->m.At(ctx.r3.u32), g_w->m.At(ctx.r4.u32), ctx.r5.u32);
}

namespace {

constexpr Const kGaibon[] = {
    {0x88D81CC8, 0x40490FDB}, {0x88D81CCC, 0x3727C5AC}, {0x88D81CE8, 0x3F800000}, {0x88D81CF0, 0x42C80000},
    {0x88D81CF4, 0x43480000}, {0x88D81CF8, 0x42480000}, {0x88D81CFC, 0xC2480000}, {0x88D81D00, 0x41A00000},
    {0x88D81D04, 0x3D4CCCCD}, {0x88D81D08, 0x40400000}, {0x88D81D24, 0x3E99999A}, {0x88D81D3C, 0x00000000},
    {0x88D81D58, 0xBF800000}, {0x88D81D5C, 0xC0490FDB}, {0x88DB11B0, 0x40C90FDB}, {0x88DB11C4, 0x426FC28F},
    {0x88DB11C8, 0xC333D1EB}, {0x88DB11F8, 0x40C90FDB},
};
constexpr Const kUkoback[] = {
    {0x88781CF8, 0x3F800000}, {0x88781D00, 0x00000000}, {0x88781D3C, 0x3F4CCCCD}, {0x88781D40, 0x439F6000},
    {0x88781D44, 0x3F666666}, {0x88781D48, 0x3C23D70B}, {0x88781D4C, 0xC1200000}, {0x88781D50, 0x41200000},
};

// the enemy's two lists: begin, end and the room's end, `n` of `size` bytes in use
void List(World& w, u32 at, u32 mem, u32 size, u32 n, u32 room) {
  w.m.W32(kObj + at + 4, mem);
  w.m.W32(kObj + at + 8, mem + n * size);
  w.m.W32(kObj + at + 12, mem + room * size);
}

const Port kGaibonPort{"Gaibon", kGaibon, std::size(kGaibon), &gen_sub_88D91BF8, &hod::fs_f_dllgaibon::Run,
                       &sub_88D91BF8, 17604, 164, 172, 0x4500, {0, 17596, 17604, 17608},
                       [](World& w, std::mt19937& r) {
                         w.m.W32(kObj + 17604, r() % 3 ? 1 : r() % 5);
                         w.m.W32(kObj + 17596, r() % 5 ? 1 : 0xFFFFFFFFu);
                         w.m.W32(kObj + 17608, r() % 3 ? 1 : r() % 2 ? 2 : 0xFFFFFFFFu);
                         if (r() % 2) Fw(w.m, kObj + 17636, static_cast<float>(r() % 628) / 100.0f - 3.14f);
                       }};
const Port kUkobackPort{"Ukoback", kUkoback, std::size(kUkoback), &gen_sub_88791F60, &hod::fs_f_dllukoback::Run,
                        &sub_88791F60, 17604, 164, 172, 0x4500, {0, 236, 240, 244, 248, 348, 352, 356, 360, 17396, 17400, 17404, 17604},
                        [](World& w, std::mt19937& r) {
                          w.m.W32(kObj + 17604, r() % 3 ? 1 : r() % 5);
                          w.m.W32(kObj + 17396, r() % 4 ? kFnRandInt : 0);
                          w.m.W32(kObj + 17400, r() % 4 ? kFnRandFloat : 0);
                          w.m.W32(kObj + 17404, r() % 4 ? r() % 4 : 0xFFFFFFFFu);
                          List(w, 348, kAux + 0x1000, 100, r() % 4, 4 + r() % 12);
                          List(w, 236, kAux + 0x2000, 12, r() % 3, 2 + r() % 3);
                          if (r() % 3 == 0) Fw(w.m, kObj + 17624, static_cast<float>(r() % 200) / 100.0f);
                        }};

std::function<void(World&)> Chase(u32 state, float px, float py, float heading, float speed) {
  return [=](World& w) {
    w.m.W32(kObj + 17596, 1);
    w.m.W32(kObj + 17608, 1);
    w.m.W32(kObj + 17604, state);
    Fw(w.m, kObj + 156, px);
    Fw(w.m, kObj + 160, py);
    Fw(w.m, kObj + 164, 1000);
    Fw(w.m, kObj + 168, 1000);
    Fw(w.m, kObj + 17632, 200);
    Fw(w.m, kObj + 17628, speed);
    Fw(w.m, kObj + 17636, heading);
  };
}

}  // namespace

int main() {
  SetUnhandledExceptionFilter(&Fault);
  gen_harness::g_resolve = &DResolve;
  hod::framestep::SetOriginalStepNow(false);
  Equal(kGaibonPort, 40000, 4);
  // Room: way covered while the speed grows (by dt) and the heading turns; one frame's turn where it crosses pi or ends;
  // +17644, by dt, starts again at 0 when a call finds it above 0.3 s, so at other times (its value is not checked).
  const std::map<u32, double> room{{164, 4.0}, {168, 4.0}, {172, 1.0}, {176, 1.0}, {17636, 0.05}, {17644, 0.3}};
  Rates(kGaibonPort, {"turns to the player", 1.2, Chase(1, 9000, -7000, 1.5f, 100), room, {}, 0});
  Rates(kGaibonPort, {"turns past pi", 1.2, Chase(1, -9000, -6000, 2.2f, 100), room, {}, 0});
  Rates(kGaibonPort, {"turns down past -pi", 1.2, Chase(1, -9000, 8000, -2.2f, 100), room, {}, 0});
  Rates(kGaibonPort, {"slows down", 0.8, Chase(2, 0, 0, 0.5f, 200), room, {}, 0});
  Equal(kUkobackPort, 40000, 10);
  // Room: the way (72 px/s x0.9 a frame, 10.8 px at 60 FPS); the speed at the end (under 1) and when it comes; what follows.
  Rates(kUkobackPort, {"stops, bursts and fades", 1.8,
                       [](World& w) {
                         w.m.W32(kObj + 17604, 1);
                         Fw(w.m, kObj + 17608, 0.8f);
                         Fw(w.m, kObj + 17612, -0.6f);
                         Fw(w.m, kObj + 17624, 72.0f);
                         List(w, 348, kAux + 0x1000, 100, 0, 16);
                         List(w, 236, kAux + 0x2000, 12, 0, 4);
                       },
                       {{164, 0.9}, {168, 0.7}, {17624, 0.12}, {17616, 0.035}}, {}, 0});
  return Finish("the DLC enemies' DLL ports");
}
