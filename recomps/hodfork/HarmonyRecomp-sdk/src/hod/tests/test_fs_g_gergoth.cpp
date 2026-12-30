// openhod: the copy-ports of Gergoth's steps (src/hod/ports/fs_g_gergoth.cpp, .inc) against the game's generated originals
// (gen/fs_g_gergoth.inc), and their rate (framestep.h). fs_g_test.h says what is checked.
#include "fs_g_test.h"

#include "../ports/fs_g_gergoth.h"

#define DECL(a) extern "C" REX_FUNC(a);
DECL(__savegprlr_15) DECL(__restgprlr_15) DECL(__savegprlr_20) DECL(__restgprlr_20) DECL(__savegprlr_21)
DECL(__restgprlr_21) DECL(__savegprlr_22) DECL(__restgprlr_22) DECL(__savegprlr_23) DECL(__restgprlr_23)
DECL(__savefpr_27) DECL(__restfpr_27) DECL(HodFloorProbe_Enemy)
DECL(sub_82223348) DECL(sub_8224E890) DECL(sub_8228E530) DECL(sub_82290B58) DECL(sub_8229A038) DECL(sub_8229C2B0)
DECL(sub_822B9BC8) DECL(sub_82340028) DECL(sub_823C37D0) DECL(sub_823CF6F8) DECL(sub_823CF748) DECL(sub_82454930)
DECL(sub_824D3CB8) DECL(sub_824E1558) DECL(sub_824E1620) DECL(sub_824E16E0) DECL(sub_82591AB8) DECL(sub_82599310)
DECL(sub_825993B0) DECL(sub_825C0958)
#include "gen/fs_g_gergoth.inc"
DECL(sub_82292760) DECL(sub_82293218) DECL(sub_8229A268) DECL(sub_8229B640) DECL(sub_82297470)  // the hooks

using namespace fs_g_test;

OBJTEST_SAVE(15)
OBJTEST_SAVE(20)
OBJTEST_SAVE(21)
OBJTEST_SAVE(22)
OBJTEST_SAVE(23)
OBJTEST_SAVEF(27)
OBJTEST_FAKE(8224E890)
OBJTEST_FAKE(82290B58)
OBJTEST_FAKE(8229A038)  // a puff of dust
OBJTEST_FAKE(8229C2B0)
OBJTEST_FAKE(823CF748)
OBJTEST_FAKE(824E1558)
OBJTEST_FAKE(824E1620)
OBJTEST_FAKE(824E16E0)
OBJTEST_FAKE(82591AB8)
OBJTEST_FAKE(82599310)
OBJTEST_FAKE(825993B0)
FSG_INT(82223348, kGame, kGame)
FSG_INT(822B9BC8, 0, Draw() % 4 == 0)   // is this point 0
FSG_INT(823C37D0, 0, Draw() % 2)
FSG_INT(823CF6F8, 0, Draw() % 4)
extern "C" REX_FUNC(HodFloorProbe_Enemy) {
  Record(0x823C2D80, ctx);
  ctx.r3.s64 = g_w->fixed ? 0 : Draw() % 2 ? 0 : -static_cast<i64>(Draw() % 10);
}
extern "C" REX_FUNC(sub_8228E530) {  // the length of a vector, in v1
  Record(0x8228E530, ctx);
  const float x = Fr(g_w->m, ctx.r3.u32), y = Fr(g_w->m, ctx.r3.u32 + 4), l = std::sqrt(x * x + y * y);
  for (int i = 0; i < 4; ++i) ctx.v1.f32[i] = l;
}
FSG_NORMALIZE()
FSG_RANDFLOAT()
FSG_SUB()
PARTTEST_ADD()

namespace {
constexpr u32 kState = 62380;

// the model, the list his handle +62504 is looked up in, and random fields around them
void Body(World& w, std::mt19937& r, u32 state) {
  Fill(w, r, 0, kObjSize);
  for (u32 o = 0; o < kAuxSize; o += 4) Fw(w.m, kAux + o, RandomField(r));
  Links(w, 264, 2);
  Model(w, 62488, 12, -30);
  for (u32 o : {40u, 72u, 88u, 136u}) w.m.W32(kModel + o, r() % 3 ? r() % 2 : r() % 16);
  w.m.W32(kObj + kState, state);
  const u32 handle = r() % 3 ? 5 : 0;
  w.m.W32(kObj + 62504, handle);
  w.m.W32(0x8291D9F0, kGame);
  Ptr(w, kGame + 172, kTable);
  w.m.W32(kTable + 16 * 5, r() % 3 ? 5 : 6);
  w.m.W32(kTable + 16 * 5 + 4, r() % 4 ? kEffect : 0);
  w.m.W32(kObj + 62496, r() % 4 ? kBuf : 0);
  w.m.W8(kObj + 62430, r() % 4 != 0);
  w.m.W8(kObj + 62556, r() % 2);
  w.m.W32(kObj + 62580, r() % 40);
  Fw(w.m, kObj + 62540, static_cast<float>(r() % 100) / 100);
}
const Fn kSlide{"the slide 82292760", kGergoth, std::size(kGergoth), &gen_sub_82292760, &hod::fs_g::RunSlide, &sub_82292760,
                [](World& w, std::mt19937& r) { Body(w, r, 2 + r() % 3); },
                [](const World& w) { return w.m.R32(kObj + kState); }, {}};
const Fn kVacuum{"the vacuum attack 82293218", kGergoth, std::size(kGergoth), &gen_sub_82293218, &hod::fs_g::RunVacuum,
                 &sub_82293218, [](World& w, std::mt19937& r) { Body(w, r, 3 + r() % 2); },
                 [](const World& w) { return w.m.R32(kObj + kState); }, {}};
constexpr u32 Drop(u32 i, i32 f) { return 63204 + 40 * i + f; }
const Fn kDrops{"the drops 8229A268", kGergoth, std::size(kGergoth), &gen_sub_8229A268, &hod::fs_g::RunDrops, &sub_8229A268,
                [](World& w, std::mt19937& r) {
                  Body(w, r, 0);
                  for (u32 i = 0; i < 4; ++i) {
                    w.m.W32(kObj + Drop(i, -12), r() % 2 ? 1 : r() % 5);
                    if (r() % 2) Fw(w.m, kObj + Drop(i, 0), static_cast<float>(r() % 100) / 100);
                  }
                },
                [](const World& w) { return w.m.R32(kObj + Drop(0, -12)); }, {}};
constexpr u32 Bit(u32 i, i32 f) { return 64184 + 48 * i + f; }
const Fn kBits{"the bits 8229B640", kGergoth, std::size(kGergoth), &gen_sub_8229B640, &hod::fs_g::RunBits, &sub_8229B640,
               [](World& w, std::mt19937& r) {
                 Body(w, r, 0);
                 for (u32 i = 0; i < 32; ++i) {
                   w.m.W8(kObj + Bit(i, 29), r() % 4 == 0);
                   w.m.W8(kObj + Bit(i, 20), r() % 2);
                   if (r() % 2) Fw(w.m, kObj + Bit(i, 16), static_cast<float>(r() % 100) / 50);
                 }
               },
               [](const World& w) { return static_cast<u32>(w.m.R8(kObj + Bit(0, 29))); }, {}};
const Fn kBrake{"the brake 82297470", kGergoth, std::size(kGergoth), &gen_sub_82297470, &hod::fs_g::RunBrake, &sub_82297470,
                [](World& w, std::mt19937& r) {
                  Body(w, r, r() % 9);
                  w.m.W8(kObj + 62452, r() % 4 != 0);
                  if (r() % 2) Fw(w.m, kObj + 62568, static_cast<float>(r() % 5) - 2.5f);
                },
                [](const World& w) { return static_cast<u32>(w.m.R8(kObj + 62452)); }, {}};
void Dust(const World& w, std::map<std::string, double>& n) { n["dust"] += Count(w, 0x8229A038); }
Life Lives(const char* what, const Fn& f, double secs) { return {what, f.consts, f.nconsts, f.hook, secs}; }
}  // namespace

int main() {
  SetUnhandledExceptionFilter(&Fault);
  gen_harness::g_resolve = &TestResolve;
  Same60(kSlide, 20000, 4);
  Same60(kVacuum, 20000, 6);
  Same60(kDrops, 20000, 3);
  Same60(kBits, 8000, 4);
  Same60(kBrake, 20000, 10);

  // The speed is exact at every frame's end; the call that finds it past 0 stops him.
  for (const auto& [fn, state, v0, line] : {std::tuple{&kSlide, 3u, 120.0f, 0.2}, {&kVacuum, 3u, 300.0f, 0.65}}) {
    Life brake = Lives(fn->name, *fn, 1.5);
    brake.windows = {{62540, 8}, {62580, 4}};
    brake.start = [state, v0](World& w) {
      Model(w, 62488, 0, 0);
      w.m.W32(kObj + kState, state);
      w.m.W32(0x8291D9F0, kGame);
      w.m.W32(kObj + 62496, state == 3 ? kBuf : 0);
      w.m.W8(kObj + 62430, 1);
      Fw(w.m, kObj + 62544, v0);
      Fw(w.m, kObj + 62548, v0);
      Fw(w.m, kObj + 128, v0);
      w.m.W32(kModel + 136, 9);
    };
    brake.over = [](const World& w) { return Fr(w.m, kObj + 62544) < 0; };
    // (the speed falls by more each frame: between two 60 FPS frames the line used here is up to 1/8 of the growth off, `line`; a step not
    // scaled would be off by tens)
    brake.rules = {{62544, 1, 4, Tol(line)}, {62580, 1, 4, Tol(1.01), true}};
    brake.events = Dust;
    Rates(brake, 0.5);
  }
  Life drops = Lives("a drop falls", kDrops, 0.6);
  drops.windows = {{Drop(0, -20), 24}};
  drops.start = [](World& w) {
    for (u32 i = 0; i < 4; ++i) w.m.W32(kObj + Drop(i, -12), 2), Fw(w.m, kObj + Drop(i, 16), 100);
    w.m.W32(kObj + Drop(0, -12), 1);
    Fw(w.m, kObj + Drop(0, -4), 0.5f);
  };
  drops.over = Never;
  // (the place moves by the speed after its step, 5 pixels a frame at the end: half a frame's more or less of it)
  // (the speed: the line between two frames again, 1/8 of its growth)
  drops.rules = {{Drop(0, -16), 1, 4, Tol(0.05, 160)}, {Drop(0, -4), 1, 4, Tol(0.004)}};
  Rates(drops, 0.3);
  Life bits = Lives("a bit falls", kBits, 0.8);
  bits.windows = {{Bit(0, -8), 28}};
  bits.start = [](World& w) {
    Model(w, 62488, 0, 0);
    Fw(w.m, kObj + Bit(0, 0), 30);
    Fw(w.m, kObj + Bit(0, 4), -40);
    Fw(w.m, kObj + Bit(0, 12), 50);
  };
  bits.over = Never;
  bits.rules = {{Bit(0, -8), 2, 4, Tol(0.02, 600)}, {Bit(0, 4), 1, 4, Tol(0.2)}};
  Rates(bits, 0.3);
  Life stop = Lives("he brakes", kBrake, 2.0);
  stop.windows = {{88, 4}, {62568, 4}};
  stop.start = [](World& w) {
    Model(w, 62488, 0, 0);
    w.m.W32(kModel + 40, 1);  // (the side his speed points to: any other way it is 0 at once)
    Fw(w.m, kObj + 88, 3300);  // (between the room's ends, 3100 and 3530: past one he stops at once)
    w.m.W32(kObj + kState, 8);
    w.m.W8(kObj + 62452, 1);
    Fw(w.m, kObj + 62568, 90);
  };
  stop.over = [](const World& w) { return Fr(w.m, kObj + 62568) == 0; };
  stop.rules = {{88, 1, 4, Tol(0.05, 100)}, {62568, 1, 4, Tol(0.01)}};
  Rates(stop, 0.5);
  return Finish("Gergoth's steps");
}
