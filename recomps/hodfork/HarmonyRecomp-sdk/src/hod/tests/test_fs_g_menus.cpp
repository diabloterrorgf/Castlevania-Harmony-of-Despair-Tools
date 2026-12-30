// openhod: the copy-ports of the menus' and the camera's steps (src/hod/ports/fs_g_menus.cpp, .inc) against the game's
// generated originals (gen/fs_g_menus.inc), and their rate (framestep.h). fs_g_test.h says what is checked. The menu
// book's cards are test_book_cards.cpp's.
#include "fs_g_test.h"

#include "../ports/fs_g_menus.h"

#define DECL(a) extern "C" REX_FUNC(a);
DECL(__savegprlr_25) DECL(__restgprlr_25) DECL(__savegprlr_27) DECL(__restgprlr_27) DECL(__savefpr_25) DECL(__restfpr_25)
DECL(sub_82223348) DECL(sub_8222EA00) DECL(sub_82340028) DECL(sub_823D2520) DECL(sub_823DCB20) DECL(sub_82445318)
DECL(sub_82445380) DECL(sub_82454930) DECL(sub_8245CCE8) DECL(sub_8245CD58) DECL(sub_82472740) DECL(sub_82472E40)
DECL(sub_82597138) DECL(sub_82598150) DECL(sub_825981C0) DECL(sub_82598780) DECL(sub_82598BB8) DECL(sub_82598EE8)
DECL(sub_825C01B8) DECL(sub_825C1030) DECL(sub_825C43C8)
#include "gen/fs_g_menus.inc"
DECL(sub_823D8E40) DECL(sub_8240DFB8) DECL(sub_8239A828) DECL(sub_823983F8) DECL(sub_82597678)  // the hooks

using namespace fs_g_test;

OBJTEST_SAVE(25)
OBJTEST_SAVE(27)
OBJTEST_SAVEF(25)
OBJTEST_FAKE(823DCB20)
OBJTEST_FAKE(82472740)
OBJTEST_FAKE(82472E40)
OBJTEST_FAKE(82597138)
OBJTEST_FAKE(82598150)
OBJTEST_FAKE(82598780)
OBJTEST_FAKE(82598BB8)
OBJTEST_FAKE(82598EE8)
constexpr u32 kApp = kObj + 0x8000;  // the program's object: +4 this player's number, +19228 the save model
FSG_INT(82223348, kApp, kApp)
FSG_INT(823D2520, 0, Draw() % 2)  // a sprite's animation is over
FSG_INT(8245CCE8, 0, Draw() % 2 ? kGame : 0)
FSG_INT(8245CD58, 0, Draw() % 2 ? kGame : 0)
FSG_INT(825C1030, 1, Draw() % 2)
FSG_POINT(825981C0, ctx.r3.u32, 100.0f, 50.0f)
extern "C" REX_FUNC(sub_8222EA00) {  // (out, a curve, f1 how far): a point of a turning page
  Record(0x8222EA00, ctx);
  const float at = static_cast<float>(ctx.f1.f64);
  const u32 out = ctx.r3.u32, n = ctx.r4.u32 / 4 % 16;
  Fw(g_w->m, out, 100.0f * at + static_cast<float>(10 * n));
  Fw(g_w->m, out + 4, 40.0f - 5.0f * static_cast<float>(n));
}
double g_dt = 0;  // the frame time (sub_825C01B8)
extern "C" REX_FUNC(sub_825C01B8) { Record(0x825C01B8, ctx); ctx.f1.f64 = static_cast<float>(g_dt); }
float g_push = 1.0f;  // how far the right stick is pushed, in the rate runs
extern "C" REX_FUNC(sub_825C43C8) {
  Record(0x825C43C8, ctx);
  ctx.f1.f64 = g_w->fixed ? g_push : Draw() % 100 / 80.0f;
}
extern "C" REX_FUNC(sub_82445318) { Record(0x82445318, ctx); ctx.f1.f64 = g_w->fixed ? 0.8f : Draw() % 200 / 100.0f - 1; }
extern "C" REX_FUNC(sub_82445380) { Record(0x82445380, ctx); ctx.f1.f64 = g_w->fixed ? 0.1f : Draw() % 200 / 100.0f - 1; }
FSG_NORMALIZE()
FSG_SUB()

// The page's points are asked for with r4 (1: at their places at once), here the byte +200; the camera asks for its dt.
#define TURN(name, fn) extern "C" REX_FUNC(name) { ctx.r4.u64 = g_w->m.R8(kObj + 200); fn(ctx, base); }
TURN(g_turn, gen_sub_823D8E40) TURN(h_turn, sub_823D8E40)
#define LOOK(name, fn) extern "C" REX_FUNC(name) { g_dt = ctx.f1.f64; fn(ctx, base); }
LOOK(g_look, gen_sub_82597678) LOOK(h_look, sub_82597678)

namespace {
#define CONSTS kMenus, std::size(kMenus)
constexpr u32 kEntries = kAux + 0x2000, kCam = kObj, kPad = kAux + 0x1C00, kKeys = kAux + 0x1D00, kCamera = kAux + 0x3000;
void RunTurn(PPCContext& c, uint8_t* b, float frames) {
  c.r4.u64 = g_w->m.R8(kObj + 200);
  hod::fs_g::RunTurn(c, b, frames);
}
void RunLook(PPCContext& c, uint8_t* b, float) {  // (works its frames out itself: at 1 that is the setting 60)
  g_dt = c.f1.f64;
  hod::framestep::SetOriginalStepNow(true);
  hod::fs_g::RunLook(c, b);
  hod::framestep::SetOriginalStepNow(false);
}
u32 NoState(const World&) { return 0; }
const Fn kTurn{"the turning page 823D8E40", CONSTS, &g_turn, &RunTurn, &h_turn,
               [](World& w, std::mt19937& r) {
                 Fill(w, r, 0, 0x100);
                 w.m.W8(kObj + 200, r() % 2);
                 w.m.W32(kObj + 52, r() % 3);
                 Fw(w.m, kObj + 44, static_cast<float>(r() % 101) / 100);
                 w.m.W32(0x8291D944, 0x40), w.m.W32(0x8291D948, 0x54);
               },
               [](const World& w) { return static_cast<u32>(w.m.R8(kObj + 200)); }, {}};

// the list: seven entries (a pointer to one that points to the entry), the one under the cursor +136, the first shown +140
void Entries(World& w) {
  Links(w, 48, 2);
  for (u32 i = 0; i < 7; ++i) {
    Ptr(w, kObj + 76 + 4 * i, kEntries + 0x20 * i);
    Ptr(w, kEntries + 0x20 * i, kEntries + 0x200 + 0x40 * i);
  }
  Ptr(w, kObj + 148, kEffect);  // the book
  Ptr(w, kEffect + 8, kSprite);
  Ptr(w, kEffect + 64, kSprite);
  Ptr(w, kObj + 52, kSprite + 0x100);
  Ptr(w, kApp + 19228, kGame);
}
constexpr u32 Entry(u32 i) { return kEntries + 0x200 + 0x40 * i; }
const Fn kListFn{"the list 8240DFB8", CONSTS, &gen_sub_8240DFB8, &hod::fs_g::RunList, &sub_8240DFB8,
               [](World& w, std::mt19937& r) {
                 Fill(w, r, 0, 0x100);
                 for (u32 o = 0; o < kAuxSize; o += 4) Fw(w.m, kAux + o, RandomField(r));
                 Entries(w);
                 w.m.W32(kObj + 104, r() % 4);
                 w.m.W32(kObj + 144, r() % 20);
                 w.m.W32(kObj + 140, r() % 4);
                 w.m.W32(kObj + 136, r() % 8);
                 w.m.W32(kObj + 168, r() % 4 == 0);
                 for (u32 i = 0; i < 7; ++i) {
                   w.m.W8(Entry(i) + 16, r() % 2);
                   Fw(w.m, Entry(i) + 12, static_cast<float>(r() % 100) / 2);
                 }
               },
               [](const World& w) { return w.m.R32(kObj + 104); }, {}};
const Fn kStageMenu{"the menu in a stage 8239A828", CONSTS, &gen_sub_8239A828, &hod::fs_g::RunStageMenu, &sub_8239A828,
                    [](World& w, std::mt19937& r) {
                      Fill(w, r, 0, 0x100);
                      w.m.W32(kObj + 20, r() % 9);
                      w.m.W32(kObj + 24, r() % 4);
                      w.m.W32(kObj + 40, r() % 3 ? kSprite : 0);
                    },
                    [](const World& w) { return w.m.R32(kObj + 20); }, {}};
const Fn kIcons{"the icons 823983F8", CONSTS, &gen_sub_823983F8, &hod::fs_g::RunIcons, &sub_823983F8,
                [](World& w, std::mt19937& r) {
                  Fill(w, r, 0, 0x200);
                  w.m.W8(kObj + 244, r() % 3);
                  Fw(w.m, kObj + 240, static_cast<float>(r() % 100) / 5);
                  for (u32 i = 0; i < 6; ++i)
                    if (r() % 2) Fw(w.m, kObj + 336 + 8 * i, static_cast<float>(r() % 2600));
                },
                [](const World& w) { return static_cast<u32>(w.m.R8(kObj + 244)); }, {}};
void Camera(World& w) {
  w.m.W32(0x8291D9CC, kCam), w.m.W32(0x8291D9C8, kPad), w.m.W32(0x8291D964, kKeys), w.m.W32(0x8291D9B8, kCamera);
  w.m.W32(kCam + 4, 2);
  w.m.W8(kCam + 16, 0);
  w.m.W32(kPad + 8, 0x40);
  w.m.W32(kApp + 4, 0);
}
const Fn kLook{"looking round 82597678", CONSTS, &g_look, &RunLook, &h_look,
               [](World& w, std::mt19937& r) {
                 Fill(w, r, 0, 0x100);
                 for (u32 o = 0; o < kAuxSize; o += 4) Fw(w.m, kAux + o, RandomField(r));
                 Camera(w);
                 w.m.W32(0x8291D9B8, r() % 2 ? kCamera : 0);
                 w.m.W32(kCam + 4, r() % 4 ? 2 : r() % 4);
                 w.m.W8(kCam + 16, r() % 4 == 0);
                 w.m.W32(kPad + 8, r() % 4 ? 0x40 : 0);
                 w.m.W32(kGame + 2380, r() % 2);
                 Fw(w.m, kKeys + 44, static_cast<float>(r() % 100) / 80);
                 Fw(w.m, kCam + 88, static_cast<float>(r() % 100) / 100);
                 if (r() % 2) Fw(w.m, kCam + 40, 0);
               },
               [](const World& w) { return w.m.R32(kCam + 4); }, {}};
Life Lives(const char* what, const Fn& f, double secs) { return {what, f.consts, f.nconsts, f.hook, secs}; }
}  // namespace

int main() {
  SetUnhandledExceptionFilter(&Fault);
  gen_harness::g_resolve = &TestResolve;
  Same60(kTurn, 20000, 1);
  Same60(kListFn, 20000, 3);
  Same60(kStageMenu, 20000, 1);
  Same60(kIcons, 40000, 0);
  Same60(kLook, 20000, 8);

  Life turn = Lives("a page turns", kTurn, 0.4);
  turn.windows = {{4, 40}};
  turn.start = [](World& w) { w.m.W32(kObj + 52, 1), Fw(w.m, kObj + 44, 0.7f), w.m.W32(0x8291D944, 0x40), w.m.W32(0x8291D948, 0x54); };
  turn.over = Never;
  turn.rules = {{4, 10, 4, Tol(9)}};  // (a power is not on the line between two frames; 200 pixels to go)
  Rates(turn, 0.3);
  Life list = Lives("the cursor moves in the list", kListFn, 0.5);
  list.windows = {{Entry(0) - kObj + 12, 4}, {Entry(3) - kObj + 12, 4}};
  list.start = [](World& w) {
    Entries(w);
    w.m.W32(kObj + 104, 2);
    w.m.W32(kObj + 136, 3);
    w.m.W8(Entry(3) + 16, 0);
    for (u32 i = 0; i < 7; ++i) w.m.W8(Entry(i) + 16, i != 3), Fw(w.m, Entry(i) + 12, i == 3 ? 0.0f : 40.0f);
  };
  list.over = Never;
  list.rules = {{Entry(0) - kObj + 12, 1, 4, Tol(1.5)}, {Entry(3) - kObj + 12, 1, 4, Tol(1.5)}};  // (as above; and the snap at 1)
  Rates(list, 0.3);
  Life menu = Lives("the menu in a stage moves", kStageMenu, 0.5);
  menu.windows = {{80, 16}};
  menu.start = [](World& w) {
    w.m.W32(kObj + 20, 2);
    w.m.W32(kObj + 24, 3);
    for (u32 i = 0; i < 4; ++i) Fw(w.m, kObj + 96 + 4 * i, -1.5f + static_cast<float>(i));
  };
  menu.over = Never;
  Rates(menu, 0.3);
  for (const u32 on : {1u, 0u}) {
    Life icons = Lives(on ? "the icons come" : "the icons go", kIcons, 0.8);
    icons.windows = {{336, 8}, {352, 8}, {368, 8}};
    icons.start = [on](World& w) {
      w.m.W8(kObj + 244, static_cast<u8>(on));
      for (u32 i = 0; i < 3; ++i) Fw(w.m, kObj + 336 + 16 * i, 1200), Fw(w.m, kObj + 340 + 16 * i, 400);
    };
    icons.over = Never;
    icons.rules = {{336, 6, 8, Tol(0.02)}, {340, 6, 8, Tol(0.02)}};
    Rates(icons, 0.3);
  }
  for (const float push : {1.1f, 0.0f}) {
    g_push = push;
    Life look = Lives(push > 0 ? "the stick is pushed" : "the stick is let go", kLook, 0.4);
    look.windows = {{88, 4}};
    look.start = [push](World& w) {
      Camera(w);
      Fw(w.m, kKeys + 44, push);
      Fw(w.m, kCam + 88, push > 0 ? 0.0f : 1.0f);
      w.m.W32(kCam + 4, 2);
    };
    look.over = Never;
    look.rules = {{88, 1, 4, Tol(0.125)}};  // (the step that reaches the goal is cut to it: a frame's more or less)
    Rates(look, 0.3);
  }
  return Finish("the menus' and the camera's steps");
}
