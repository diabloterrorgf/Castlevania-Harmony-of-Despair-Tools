// openhod: the copy-ports of skills' and shots' steps (src/hod/ports/fs_g_skills.cpp, .inc) against the game's generated
// originals (gen/fs_g_skills.inc), and their rate (framestep.h). fs_g_test.h says what is checked.
#include "fs_g_test.h"

#include "../ports/fs_g_skills.h"

#define DECL(a) extern "C" REX_FUNC(a);
DECL(__savegprlr_23) DECL(__restgprlr_23) DECL(__savegprlr_25) DECL(__restgprlr_25) DECL(__savegprlr_27)
DECL(__restgprlr_27) DECL(__savegprlr_28) DECL(__restgprlr_28) DECL(__savegprlr_29) DECL(__restgprlr_29)
DECL(__savefpr_25) DECL(__restfpr_25)
DECL(sub_822269F0) DECL(sub_82226B70) DECL(sub_82227048) DECL(sub_82227110) DECL(sub_82250AD8) DECL(sub_82367E00)
DECL(sub_82371AF8) DECL(sub_823C2720) DECL(sub_823C2D80) DECL(sub_823C3150) DECL(sub_82448730) DECL(sub_82454930)
DECL(sub_8245CD58) DECL(sub_824B9AB0) DECL(sub_824D3CB8) DECL(sub_824DE400) DECL(sub_82525018) DECL(sub_82525D88)
DECL(sub_82541C60) DECL(sub_8254D568) DECL(sub_8254EC18) DECL(sub_825C0368) DECL(sub_825C08C8) DECL(sub_825C0958)
DECL(sub_825FC4B0) DECL(sub_825FC588) DECL(sub_82755380) DECL(sub_82755460)
#include "gen/fs_g_skills.inc"
DECL(sub_824DB270) DECL(sub_82524380) DECL(sub_8254CE38) DECL(sub_825170B8)  // the hooks
DECL(sub_82540A90) DECL(sub_82526760) DECL(sub_824DD928) DECL(sub_8258D628)

using namespace fs_g_test;

OBJTEST_SAVE(23)
OBJTEST_SAVE(25)
OBJTEST_SAVE(27)
OBJTEST_SAVE(28)
OBJTEST_SAVE(29)
OBJTEST_SAVEF(25)
OBJTEST_FAKE(822269F0)
OBJTEST_FAKE(82226B70)
OBJTEST_FAKE(82227048)
OBJTEST_FAKE(82227110)
OBJTEST_FAKE(82250AD8)  // a sound
OBJTEST_FAKE(82367E00)
OBJTEST_FAKE(82371AF8)
OBJTEST_FAKE(824DE400)  // an afterimage
OBJTEST_FAKE(82525018)
OBJTEST_FAKE(82525D88)  // the union's effect
OBJTEST_FAKE(82541C60)  // a splash
OBJTEST_FAKE(8254D568)
OBJTEST_FAKE(825FC588)
FSG_INT(823C2720, -2, static_cast<i64>(Draw() % 20) - 10)  // how deep in a wall, across
FSG_INT(823C2D80, 0, static_cast<i64>(Draw() % 20) - 10)   // ... and down
FSG_INT(823C3150, 0, Draw() % 2)
FSG_INT(8245CD58, kGame, Draw() % 4 ? kGame : 0)
FSG_INT(8254EC18, kEffect, kEffect)  // the strike's constructor
FSG_INT(825FC4B0, ctx.r4.u32 == 424 ? kEffect : 0, ctx.r4.u32 == 424 ? kEffect : 0)  // an allocation: the strike, which
// the game takes untested; none for the trail (its list is the game's own memory work)
FSG_POINT(82448730, ctx.r4.u32, 300.0f, -200.0f)  // where the player is
extern "C" REX_FUNC(sub_825C0368) { Record(0x825C0368, ctx); ctx.f1.f64 = g_w->fixed ? 0.5 : Draw() % 100 / 50.0; }
extern "C" REX_FUNC(sub_824B9AB0) {  // a turn about an axis, 4 x 4
  Record(0x824B9AB0, ctx);
  for (u32 i = 0; i < 16; ++i)
    Fw(g_w->m, ctx.r3.u32 + 4 * i, g_w->fixed ? 0.1f * static_cast<float>(i % 5) : static_cast<float>(Draw() % 200) / 100 - 1);
}
FSG_NORMALIZE()
FSG_RANDFLOAT()
FSG_SINE()
PARTTEST_ADD()
PARTTEST_RANDINT()

namespace {
#define CONSTS kSkills, std::size(kSkills)
constexpr u32 kSporesState = 372, kUnionState = 656, kSplashState = 368, kHumState = 376;
void Base(World& w, std::mt19937& r) {
  Fill(w, r, 0, 0x2800);
  for (u32 o = 0; o < kAuxSize; o += 4) Fw(w.m, kAux + o, RandomField(r));
  Links(w, 216, 4);
  Links(w, 200, 4);
}
void Linked(World& w) { Links(w, 216, 4), Links(w, 200, 4); }
std::function<u32(const World&)> At(u32 f) {
  return [f](const World& w) { return w.m.R32(kObj + f); };
}
const Fn kSpores{"the spores 824DB270", CONSTS, &gen_sub_824DB270, &hod::fs_g::RunSpores, &sub_824DB270,
                 [](World& w, std::mt19937& r) {
                   Base(w, r);
                   w.m.W32(kObj + kSporesState, r() % 4 ? 1 : r() % 4);
                   w.m.W32(kObj + 380, r() % 4 == 0);
                   w.m.W32(kObj + 396, r() % 60);
                   w.m.W32(kObj + 164, 5);
                   w.m.W32(0x8291D9F0, kBuf);
                   Ptr(w, kBuf + 172, kTable);
                   w.m.W32(kTable + 80, 5);
                   w.m.W32(kTable + 84, r() % 2 ? kGame : 0);
                 },
                 At(kSporesState), {}};
const Fn kUnion{"the union's object 82524380", CONSTS, &gen_sub_82524380, &hod::fs_g::RunUnion, &sub_82524380,
                [](World& w, std::mt19937& r) {
                  Base(w, r);
                  w.m.W32(kObj + kUnionState, r() % 6);
                  w.m.W32(kObj + 684, r() % 9);
                  for (u32 i = 0; i < 8; ++i) w.m.W32(kObj + 724 + 4 * i, r() % 2 ? 5 : 0);
                  Fw(w.m, kObj + 664, static_cast<float>(r() % 200) / 50);
                  w.m.W32(0x8291D9F0, kBuf);
                  Ptr(w, kBuf + 172, kTable);
                  w.m.W32(kTable + 80, r() % 4 ? 5 : 4);
                  w.m.W32(kTable + 84, r() % 3 ? kGame : 0);
                },
                At(kUnionState), {}};
const Fn kThunder{"the thunder 8254CE38", CONSTS, &gen_sub_8254CE38, &hod::fs_g::RunThunder, &sub_8254CE38,
                  [](World& w, std::mt19937& r) {
                    Base(w, r);
                    w.m.W8(kObj + 23, r() % 8 == 0);
                    w.m.W8(kObj + 488, r() % 3 == 0);
                    w.m.W8(kObj + 532, r() % 2);
                    w.m.W32(kObj + 9964, r() % 5);  // (its trail's list is not full)
                    if (r() % 2) Fw(w.m, kObj + 480, static_cast<float>(r() % 100) / 100);
                    w.m.W32(0x828F5778, kBuf), w.m.W32(0x828F57A4, kBuf);
                  },
                  [](const World& w) { return static_cast<u32>(w.m.R8(kObj + 532)); }, {}};
const Fn kFlames{"the flames 825170B8", CONSTS, &gen_sub_825170B8, &hod::fs_g::RunFlames, &sub_825170B8,
                 [](World& w, std::mt19937& r) {
                   Base(w, r);
                   w.m.W8(kObj + 23, r() % 8 == 0);
                   w.m.W32(kObj + 164, r() % 8);
                   w.m.W32(kObj + 408, r() % 3);
                   w.m.W32(kGame + 2340, r() % 2 ? kEffect : 0);
                   w.m.W32(kEffect, kVt);
                 },
                 [](const World& w) { return static_cast<u32>(w.m.R8(kObj + 23)); }, {}};
const Fn kSplash{"the splash 82540A90", CONSTS, &gen_sub_82540A90, &hod::fs_g::RunSplash, &sub_82540A90,
                 [](World& w, std::mt19937& r) {
                   Base(w, r);
                   w.m.W32(kObj + kSplashState, 4);
                   Fw(w.m, kObj + 388, static_cast<float>(r() % 1000) / 200);
                 },
                 At(kSplashState), {}};
const Fn kHum{"the sound 82526760", CONSTS, &gen_sub_82526760, &hod::fs_g::RunHum, &sub_82526760,
              [](World& w, std::mt19937& r) {
                Base(w, r);
                w.m.W32(kObj + kHumState, r() % 4 ? 2 : r() % 5);
                Fw(w.m, kObj + 384, static_cast<float>(r() % 1000) / 200);
                for (u32 o : {408u, 410u, 411u}) w.m.W8(kObj + o, r() % 2);
                w.m.W32(kObj + 420, r() % 2);
              },
              At(kHumState), {}};
const Fn kHellfire{"the afterimages 824DD928", CONSTS, &gen_sub_824DD928, &hod::fs_g::RunHellfire, &sub_824DD928,
                   [](World& w, std::mt19937& r) {
                     Base(w, r);
                     w.m.W32(kObj + kHumState, r() % 4 ? 2 : 1 + r() % 5);
                     Fw(w.m, kObj + 380, static_cast<float>(r() % 1000) / 500);
                     if (r() % 2) Fw(w.m, kObj + 392, static_cast<float>(r() % 100));
                   },
                   At(kHumState), {}};
const Fn kSpin{"the spin 8258D628", CONSTS, &gen_sub_8258D628, &hod::fs_g::RunSpin, &sub_8258D628,
               [](World& w, std::mt19937& r) {
                 Base(w, r);
                 w.m.W8(kObj + 23, r() % 8 == 0);
                 w.m.W32(kObj + 388, r() % 3);
               },
               At(388), {}};
Life Lives(const char* what, const Fn& f, double secs) { return {what, f.consts, f.nconsts, f.hook, secs}; }
std::function<void(const World&, std::map<std::string, double>&)> Counts(const char* name, u32 fn) {
  return [=](const World& w, std::map<std::string, double>& n) { n[name] += Count(w, fn); };
}
}  // namespace

int main() {
  SetUnhandledExceptionFilter(&Fault);
  gen_harness::g_resolve = &TestResolve;
  Same60(kSpores, 20000, 6);
  Same60(kUnion, 20000, 3);
  Same60(kThunder, 8000, 3);
  Same60(kFlames, 20000, 4);
  Same60(kSplash, 20000, 6);
  Same60(kHum, 20000, 2);
  Same60(kHellfire, 20000, 5);
  Same60(kSpin, 20000, 4);

  Life spores = Lives("the spores, two pixels in a wall", kSpores, 1.0);
  spores.windows = {{388, 4}, {396, 4}, {68, 8}};
  spores.start = [](World& w) {
    Linked(w);
    w.m.W32(kObj + kSporesState, 1);
    Fw(w.m, kObj + 68, 1500);  // (fast enough that the wall does not turn it round)
    Fw(w.m, kObj + 72, 20);
  };
  spores.over = Never;
  // (a wall pushes 16 a frame; above a speed of 500, until about 0.7 s, a drag of 500 a second by dt acts too: it ends one
  // 60 FPS frame sooner or later, 500 / 60)
  spores.rules = {{396, 1, 4, Tol(1.01), true}, {68, 1, 4, Tol(8.4)}};
  spores.events = Counts("pictures", kSlot + 32);
  spores.event_tol = 4.0;  // (one change is four calls)
  Rates(spores, 0.3);
  Life opens = Lives("the union opens", kUnion, 0.8);
  opens.windows = {{664, 4}, {672, 4}};
  opens.start = [](World& w) { Linked(w), w.m.W32(kObj + kUnionState, 3); };
  opens.over = [](const World& w) { return w.m.R32(kObj + kUnionState) != 3; };
  opens.rules = {{672, 1, 4, Tol(1e-3)}};
  Rates(opens, 0.3);
  Life effects = Lives("the union's effects", kUnion, 1.4);
  effects.windows = {{664, 4}};
  effects.start = [](World& w) { Linked(w), w.m.W32(kObj + kUnionState, 2), w.m.W8(kObj + 688, 1); };
  effects.over = Never;
  effects.events = Counts("effects", 0x82525D88);
  Rates(effects, 0.3);
  for (const bool out : {false, true}) {
    Life thunder = Lives(out ? "the thunder goes out" : "the thunder dims", kThunder, 0.4);
    thunder.windows = {{480, 4}};
    thunder.start = [out](World& w) {
      Linked(w);
      w.m.W8(kObj + 488, out);
      w.m.W8(kObj + 532, out);
      Fw(w.m, kObj + 480, 0.9f);
      w.m.W32(0x828F5778, kBuf), w.m.W32(0x828F57A4, kBuf);
    };
    thunder.over = [](const World& w) { return Fr(w.m, kObj + 480) <= 0; };
    // (the dimming stops at 0.5 inside a frame: off the line between two frames there)
    thunder.rules = {{480, 1, 4, Tol(out ? 1e-3 : 0.03)}};
    Rates(thunder, 0.2);
  }
  Life flames = Lives("the flames follow", kFlames, 0.5);
  flames.windows = {{44, 8}};
  flames.start = [](World& w) { Linked(w), w.m.W32(kObj + 164, 1), w.m.W32(kObj + 408, 1); };
  flames.over = Never;
  flames.rules = {{44, 2, 4, Tol(6)}};  // (a power is not on the line between two frames; 300 pixels to go)
  Rates(flames, 0.3);
  Life splash = Lives("the splashes", kSplash, 1.2);
  splash.windows = {{388, 4}};
  splash.start = [](World& w) { Linked(w), w.m.W32(kObj + kSplashState, 4), Fw(w.m, kObj + 68, 1); };
  splash.over = [](const World& w) { return w.m.R32(kObj + kSplashState) != 4; };
  splash.events = Counts("splashes", 0x82541C60);
  Rates(splash, 0.4);
  Life hum = Lives("the sound", kHum, 2.6);
  hum.windows = {{384, 4}};
  hum.start = [](World& w) { w.m.W32(kObj + kHumState, 2), Fw(w.m, kObj + 404, 1e6f); };
  hum.over = [](const World& w) { return w.m.R32(kObj + kHumState) != 2; };
  hum.events = Counts("sounds", 0x82250AD8);
  Rates(hum, 1.0);  // (once more after a switch to 60: a timer off the game's own frames gives it one number twice)
  for (int fps : {30, 60, 90, 120, 144, 240}) {
    Run k = Live(hum, {fps, fps, 0});
    EXPECT(k.events["sounds"] == 4, "the sound at %d FPS: %g times in 2.6 s, want 4", fps, k.events["sounds"]);
  }
  Life fire = Lives("the afterimages", kHellfire, 0.5);
  fire.windows = {{380, 4}};
  fire.start = [](World& w) { Linked(w), w.m.W32(kObj + kHumState, 2); };
  fire.over = [](const World& w) { return w.m.R32(kObj + kHumState) != 2; };
  fire.events = Counts("afterimages", 0x824DE400);
  Rates(fire, 0.4);
  Life spin = Lives("the weapon's object turns", kSpin, 0.5);
  spin.windows = {{376, 4}};
  spin.start = [](World& w) {
    Linked(w);
    w.answer = 0;  // (vt+72: is he gone)
    w.m.W32(kObj + 388, 2);
    Fw(w.m, kObj + 376, 1);
  };
  spin.over = Never;
  spin.after = {};
  spin.events = [](const World& w, std::map<std::string, double>& n) {  // the angle asked for (vt+104) and set (vt+100)
    double was = 0, now = 0;
    for (const Rec& r : w.log) {
      double v;
      std::memcpy(&v, &r.f[0], 8);
      if (r.fn == kSlot + 104) was = v;
      if (r.fn == kSlot + 100) now = v;
    }
    n["angle"] += now - was;
  };
  spin.event_tol = 15.0 * 2;  // (the run's last call may end after it)
  Rates(spin, 0.3);
  return Finish("the skills' steps");
}
