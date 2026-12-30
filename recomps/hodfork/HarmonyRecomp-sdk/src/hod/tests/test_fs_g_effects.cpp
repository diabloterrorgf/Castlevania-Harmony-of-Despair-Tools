// openhod: the copy-ports of effects' steps (src/hod/ports/fs_g_effects.cpp, .inc) against the game's generated originals
// (gen/fs_g_effects.inc), and their rate (framestep.h). fs_g_test.h says what is checked. The ash's colours and the picture
// that changes go in whole steps and are checked frame by frame.
#include "fs_g_test.h"

#include "../ports/fs_g_effects.h"

#define DECL(a) extern "C" REX_FUNC(a);
DECL(__savegprlr_23) DECL(__restgprlr_23) DECL(__savegprlr_25) DECL(__restgprlr_25) DECL(__savegprlr_26)
DECL(__restgprlr_26) DECL(__savegprlr_28) DECL(__restgprlr_28) DECL(__savegprlr_29) DECL(__restgprlr_29)
DECL(__savefpr_14) DECL(__restfpr_14) DECL(__savefpr_18) DECL(__restfpr_18) DECL(__savefpr_26) DECL(__restfpr_26)
DECL(__savefpr_28) DECL(__restfpr_28) DECL(HodCellRead_Enemy)
DECL(sub_822328E8) DECL(sub_82233740) DECL(sub_82233840) DECL(sub_822338E0) DECL(sub_8225CEC0) DECL(sub_822D2870)
DECL(sub_8238EE78) DECL(sub_823A7228) DECL(sub_823C2D80) DECL(sub_823C37D0) DECL(sub_823D3330) DECL(sub_824827F0)
DECL(sub_824CA438) DECL(sub_825C0408) DECL(sub_825C0958) DECL(sub_825FC4B0) DECL(sub_82755778)
#include "gen/fs_g_effects.inc"
DECL(sub_82271C80) DECL(sub_8228DCB8) DECL(sub_822D6800) DECL(sub_8249D950) DECL(sub_823A6DF8)  // the hooks
DECL(sub_8238E498) DECL(sub_824D5630) DECL(sub_824C2868) DECL(sub_824C6F88) DECL(sub_824C9F08)

using namespace fs_g_test;

OBJTEST_SAVE(23)
OBJTEST_SAVE(25)
OBJTEST_SAVE(26)
OBJTEST_SAVE(28)
OBJTEST_SAVE(29)
OBJTEST_SAVEF(14)
OBJTEST_SAVEF(18)
OBJTEST_SAVEF(26)
OBJTEST_SAVEF(28)
OBJTEST_FAKE(822338E0)
OBJTEST_FAKE(8225CEC0)
OBJTEST_FAKE(823A7228)
OBJTEST_FAKE(823D3330)
OBJTEST_FAKE(824827F0)
FSG_INT(822328E8, kBuf, kBuf)
FSG_INT(82233740, 1, Draw() % 2)  // the effect's base update: does it live
FSG_INT(82233840, kEffect, Draw() % 3 ? kEffect : 0)
FSG_INT(8238EE78, 0, Draw() % 2)
FSG_INT(823C2D80, 0, Draw() % 2)
FSG_INT(823C37D0, 0, Draw() % 2)
FSG_INT(824CA438, 0, Draw() % 2)
FSG_INT(825FC4B0, 0, Draw() % 3 ? kEffect : 0)  // an allocation
extern "C" REX_FUNC(HodCellRead_Enemy) {
  Record(0x823C31D8, ctx);
  ctx.r3.u64 = g_w->fixed ? 0 : Draw() % 256;
}
extern "C" REX_FUNC(sub_822D2870) { Record(0x822D2870, ctx); ctx.f1.f64 = static_cast<float>(std::sin(ctx.f1.f64)); }
extern "C" REX_FUNC(sub_825C0408) { Record(0x825C0408, ctx); ctx.f1.f64 = static_cast<float>(std::atan2(ctx.f1.f64, ctx.f2.f64)); }
extern "C" REX_FUNC(sub_82755778) { Record(0x82755778, ctx); ctx.f1.f64 = std::pow(std::fabs(ctx.f1.f64), 2.0); }
FSG_RANDFLOAT()

// An effect gets its dt in its field +8, and a draw only from the object manager's: the calls below put it there first.
#define WITH_DT(name, fn, where)                                   \
  extern "C" REX_FUNC(name) {                                      \
    where(static_cast<float>(ctx.f1.f64));                         \
    fn(ctx, base);                                                 \
  }
namespace {
void Dt8(float dt) { Fw(g_w->m, kObj + 8, dt); }
void DtGlobal(float dt) { Fw(g_w->m, 0x8291CC50, dt), Fw(g_w->m, 0x8291CC38, 1.0f); }
}  // namespace
WITH_DT(g_stretch_a, gen_sub_82271C80, Dt8) WITH_DT(h_stretch_a, sub_82271C80, Dt8)
WITH_DT(g_stretch_b, gen_sub_8228DCB8, Dt8) WITH_DT(h_stretch_b, sub_8228DCB8, Dt8)
WITH_DT(g_puff, gen_sub_822D6800, Dt8) WITH_DT(h_puff, sub_822D6800, Dt8)
WITH_DT(g_paint, gen_sub_8249D950, Dt8) WITH_DT(h_paint, sub_8249D950, Dt8)
WITH_DT(g_feathers, gen_sub_824D5630, DtGlobal) WITH_DT(h_feathers, sub_824D5630, DtGlobal)

namespace {
#define CONSTS kEffects, std::size(kEffects)
// the runs at frames = 1 put dt where the calls above do
template <void (*F)(PPCContext&, uint8_t*, float), void (*Put)(float)>
void WithDt(PPCContext& c, uint8_t* b, float frames) {
  Put(static_cast<float>(c.f1.f64));
  F(c, b, frames);
}
u32 NoState(const World&) { return 0; }
void Base(World& w, std::mt19937& r) {
  Fill(w, r, 0, 0x1000);
  for (u32 o = 0; o < kAuxSize; o += 4) Fw(w.m, kAux + o, RandomField(r));
  Links(w, 200, 4);
  w.m.W32(kObj + 60, r() % 4 ? kSprite : 0);
}
void Linked(World& w) {  // an effect with its sprite
  Links(w, 200, 4);
  w.m.W32(kObj + 60, kSprite);
}
// Both take the sprite's pointer before they test it (it is always there in the game).
void Sprited(World& w, std::mt19937& r) { Base(w, r), w.m.W32(kObj + 60, kSprite); }
const Fn kStretchA{"the stretch 82271C80", CONSTS, &g_stretch_a, &WithDt<hod::fs_g::RunStretchA, Dt8>, &h_stretch_a, &Sprited, &NoState, {}};
const Fn kStretchB{"the stretch 8228DCB8", CONSTS, &g_stretch_b, &WithDt<hod::fs_g::RunStretchB, Dt8>, &h_stretch_b, &Sprited, &NoState, {}};
const Fn kPuff{"the puff 822D6800", CONSTS, &g_puff, &WithDt<hod::fs_g::RunPuff, Dt8>, &h_puff, &Base, &NoState, {}};
const Fn kPaint{"the paint 8249D950", CONSTS, &g_paint, &WithDt<hod::fs_g::RunPaint, Dt8>, &h_paint, &Base, &NoState, {}};
const Fn kMotes{"the motes 823A6DF8", CONSTS, &gen_sub_823A6DF8, &hod::fs_g::RunMotes, &sub_823A6DF8,
                [](World& w, std::mt19937& r) {
                  Base(w, r);
                  w.m.W32(kObj + 180, r() % 4);
                  w.m.W32(kObj + 16, r() % 4);
                  w.m.W32(0x8291D9B8, r() % 2 ? kGame : 0);
                },
                [](const World& w) { return w.m.R32(kObj + 16); }, {}};
const Fn kSwing{"the swinging piece 8238E498", CONSTS, &gen_sub_8238E498, &hod::fs_g::RunSwing, &sub_8238E498,
                [](World& w, std::mt19937& r) {
                  Base(w, r);
                  w.m.W32(kObj, kSprite);
                  Fw(w.m, kObj + 40, r() % 8 ? 1000 : 0);
                  w.m.W32(kObj + 4, r() % 2);
                  for (u32 o : {64u, 68u, 72u}) Fw(w.m, kObj + o, static_cast<float>(r() % 200) / 100 - 1);
                },
                &NoState, {}};
const Fn kFeathers{"the feathers 824D5630", CONSTS, &g_feathers, &WithDt<hod::fs_g::RunFeathers, DtGlobal>, &h_feathers,
                   [](World& w, std::mt19937& r) {
                     Base(w, r);
                     Links(w, 216, 1);
                     Links(w, 200, 4);
                     w.m.W8(kObj + 1705, r() % 4 != 0);
                     w.m.W8(kObj + 1706, r() % 2);
                     for (u32 i = 0; i < 6; ++i) Fw(w.m, kObj + 1104 + 44 * i, static_cast<float>(r() % 255));
                   },
                   [](const World& w) { return static_cast<u32>(w.m.R8(kObj + 1705)); }, {}};
const Fn kRayEnd{"the ray's end 824C2868", CONSTS, &gen_sub_824C2868, &hod::fs_g::RunRayEnd, &sub_824C2868,
                 [](World& w, std::mt19937& r) {
                   Base(w, r);
                   Links(w, 216, 1);
                   w.m.W32(kObj + 364, r() % 3 ? 3 : 1 + r() % 4);
                   w.m.W32(kObj + 396, r() % 256);
                   w.m.W32(kObj + 324, r() % 32);
                   w.m.W32(kEffect, kVt);
                 },
                 [](const World& w) { return w.m.R32(kObj + 364); }, {}};
void Ash(World& w, std::mt19937& r) {
  Base(w, r);
  w.m.W32(kObj + 460, r() % 4 ? 2 : r() % 4);
  Fw(w.m, kObj + 424, static_cast<float>(r() % 100) / 50);
  for (u32 i = 0; i < 3; ++i) {
    w.m.W32(kObj + 464 + 4 * i, r() % 4);
    for (u32 c = 0; c < 3; ++c) w.m.W8(kObj + 396 + 4 * i + c, 5 * (r() % 52));
  }
}
const Fn kAsh{"the ash 824C6F88", CONSTS, &gen_sub_824C6F88, &hod::fs_g::RunAsh, &sub_824C6F88, &Ash,
              [](const World& w) { return w.m.R32(kObj + 460); }, {}};
const Fn kFlicker{"the flickering picture 824C9F08", CONSTS, &gen_sub_824C9F08, &hod::fs_g::RunFlicker, &sub_824C9F08,
                  [](World& w, std::mt19937& r) {
                    Base(w, r);
                    Fw(w.m, kObj + 360, static_cast<float>(r() % 100) / 150);
                    w.m.W8(kObj + 389, r() % 4);
                  },
                  &NoState, {}};
Life Lives(const char* what, const Fn& f, double secs) { return {what, f.consts, f.nconsts, f.hook, secs}; }
}  // namespace

int main() {
  SetUnhandledExceptionFilter(&Fault);
  gen_harness::g_resolve = &TestResolve;
  for (const Fn* f : {&kStretchA, &kStretchB, &kPaint, &kPuff}) Same60(*f, 8000, 1);
  Same60(kMotes, 20000, 1);
  Same60(kSwing, 20000, 5);
  Same60(kFeathers, 4000, 4);
  Same60(kRayEnd, 20000, 5);
  Same60(kAsh, 40000, 0);
  Same60(kFlicker, 20000, 5);

  for (const Fn* f : {&kStretchA, &kStretchB}) {
    Life s = Lives(f->name, *f, 0.6);
    s.windows = {{116, 4}, {124, 4}};
    s.start = Linked;
    s.over = Never;
    s.rules = {{116, 1, 4, Tol(1e-3)}};
    Rates(s, 0.3);
  }
  Life puff = Lives("the puff drifts", kPuff, 0.8);
  puff.windows = {{132, 4}, {100, 4}};
  puff.start = [](World& w) {
    Linked(w);
    Fw(w.m, kObj + 152, 100);
    Fw(w.m, kObj + 184, 0.95f);
    Fw(w.m, kObj + 132, 80);
    Fw(w.m, kObj + 100, 2);
    Fw(w.m, kObj + 196, 1000);
  };
  puff.over = Never;
  puff.rules = {{132, 1, 4, Tol(0.05)}, {100, 1, 4, Tol(1e-3)}};  // (a power is not on the line between two frames)
  Rates(puff, 0.3);
  Life paint = Lives("the paint falls", kPaint, 0.8);
  paint.windows = {{108, 8}};
  paint.start = Linked;
  paint.over = Never;
  Rates(paint, 0.3);
  Life motes = Lives("a mote drifts", kMotes, 0.8);
  motes.windows = {{32, 16}};
  motes.start = [](World& w) {
    w.m.W32(kObj + 180, 2);
    w.m.W32(kObj + 16, 3);
    for (u32 i = 0; i < 4; ++i) Fw(w.m, kObj + 160 + 4 * i, 0.25f * static_cast<float>(i + 1));
  };
  motes.over = Never;
  Rates(motes, 0.3);
  Life swing = Lives("a piece turns", kSwing, 0.8);
  swing.windows = {{68, 4}};
  swing.start = [](World& w) {
    w.m.W32(kObj, kSprite);
    w.m.W32(kObj + 4, 1);
    Fw(w.m, kObj + 40, 100);
    Fw(w.m, kObj + 72, 0.015f);
  };
  swing.over = Never;
  Rates(swing, 0.3);
  Life feathers = Lives("the feathers fade", kFeathers, 0.5);
  feathers.windows = {{1104, 4}, {1148, 4}};
  feathers.start = [](World& w) {
    Links(w, 216, 1);
    Links(w, 200, 4);
    w.m.W8(kObj + 1705, 1);
  };
  feathers.over = Never;
  // (it stops at 255 inside a 60 FPS frame: the line between two frames is up to half a step off there)
  feathers.rules = {{1104, 12, 44, Tol(7)}};
  Rates(feathers, 0.3);
  Life ray = Lives("the ray goes out", kRayEnd, 0.12);
  ray.windows = {{396, 4}};
  ray.start = [](World& w) {
    Links(w, 216, 1);
    w.m.W32(kObj + 364, 3);
    w.m.W32(kObj + 396, 255);
    w.m.W8(kSprite + 73, 1);
  };
  ray.over = Never;
  ray.rules = {{396, 1, 4, Tol(6.5), true}};  // (whole numbers a call: 13 for 13.3 at 144 FPS)
  Rates(ray, 0.1);
  Life ash = Lives("the ash's colours", kAsh, 1.6);
  ash.windows = {{396, 12}, {464, 12}};
  ash.start = [](World& w) {
    w.m.W32(kObj + 460, 2);
    for (u32 i = 0; i < 3; ++i) w.m.W32(kObj + 464 + 4 * i, i), w.m.W8(kObj + 396 + 4 * i, 255);
  };
  ash.over = [](const World& w) { return w.m.R32(kObj + 460) == 3; };
  Stepwise(ash, 1.0);
  Life last = Lives("the ash's last timer", kAsh, 1.0);  // +480 runs out: +489 = 1, whether or not that call has a step
  last.windows = {{424, 4}, {480, 4}};
  last.start = [](World& w) {
    w.m.W32(kObj + 460, 2);
    w.m.W8(kObj + 488, 1);
    Fw(w.m, kObj + 480, 0.4f);
  };
  last.over = [](const World& w) { return w.m.R8(kObj + 489) == 1; };
  Rates(last, 0.5);
  // (one frame later or sooner by where the timer's end falls in a frame)
  for (int i = 0; i < 40 && !g_fail; ++i) {
    last.start = [i](World& w) {
      w.m.W32(kObj + 460, 2);
      w.m.W8(kObj + 488, 1);
      Fw(w.m, kObj + 480, 0.2f + static_cast<float>(i) / 1000);
    };
    const Run k = Live(last, {120, 120, 0});
    EXPECT(k.ended > 0 && k.ended < 0.3, "the ash's last timer %d: ended at %.4f s", i, k.ended);
  }
  // (its picture shows from 0.18 s to 0.42 s; hidden, the number it stopped at says nothing)
  Life flicker = Lives("the picture flickers", kFlicker, 0.41);
  flicker.windows = {{388, 4}};
  flicker.start = [](World& w) { Links(w, 200, 4), w.m.W8(kObj + 388, 1); };
  flicker.over = Never;
  Stepwise(flicker, 0.35);
  return Finish("the effects' steps");
}
