// openhod: the START menu's rows (src/hod/ports/sysmenu.h, T-recomp-fork-quit-stage).
//
// - Equivalence with stock: with the game's six rows (a replay, Download Content put back by the test) the generated
//   originals (gen/sysmenu.inc) run on one fake guest memory and the ports on another: made, opened, every row walked both ways and pressed, drawn, freed.
//   The same calls in the same order with the same floats, and the same object, but for the exit row's text and where
//   the widgets' handles are kept.
// - The stage's five rows (Quit Stage, no Download Content or Leaderboards) and a replay's four: the places (a panel, cursor and prompts that grow with the rows), the texts, what each press does, the
//   exit state's question; a guest's grey row, passed over and refused; the new host's.
#include "gen_harness.h"

#include <cmath>
#include <map>
#include <memory>
#include <string>
#include <vector>

#include "../ports/sysmenu.h"
#include "../quitstage/quitstage_game.h"
#include "../textkeys.h"

#define DECL(n) extern "C" REX_FUNC(n);
#define HELPERS(X)                                                                                              \
  X(__savegprlr_23) X(__restgprlr_23) X(__savegprlr_24) X(__restgprlr_24) X(__savegprlr_27) X(__restgprlr_27)   \
  X(__savegprlr_28) X(__restgprlr_28) X(__savegprlr_29) X(__restgprlr_29) X(__savefpr_21) X(__restfpr_21)       \
  X(__savefpr_24) X(__restfpr_24)
// the game's functions they call: name, arguments logged
#define CALLS(X)                                                                                                \
  X(sub_82222A60, 1) X(sub_822290B8, 3) X(sub_823DC270, 1) X(sub_82419DC0, 1) X(sub_82419F88, 1)                \
  X(sub_824420F0, 0) X(sub_824760C0, 0) X(sub_82476198, 0) X(sub_824768E8, 0) X(sub_825A83C8, 0)                \
  X(sub_825A8498, 0) X(sub_825AC890, 0) X(sub_826564E8, 1) X(sub_826564F0, 1)
#define DECL2(n, k) DECL(n)
HELPERS(DECL) CALLS(DECL2)
DECL(sub_82223348) DECL(sub_8223CFE8) DECL(sub_8223D228) DECL(sub_82370628) DECL(sub_82370798) DECL(sub_823D31C8)
DECL(sub_823DC188) DECL(sub_8243F6D0) DECL(sub_82445228) DECL(sub_824452A0) DECL(sub_82476250) DECL(sub_825AC420)
DECL(widget_place) DECL(widget_colour)
#include "gen/sysmenu.inc"
// the ports (sysmenu.cpp built with HOD_PORT_TEST)
DECL(sub_825AB0B0) DECL(sub_825AB230) DECL(sub_825AC4C0) DECL(sub_825AB540) DECL(sub_825ABCA0) DECL(sub_825ABE70)
DECL(sub_825AC0F8) DECL(sub_825ACA38) DECL(sub_825AB6A8) DECL(sub_825AB918)

namespace hod::sysmenu {
extern const std::vector<Action>* g_test_rows;   // (sysmenu.cpp, test builds)
}
namespace sm = hod::sysmenu;
namespace tk = hod::textkeys;
using gen_harness::GuestMem;
using gen_harness::NewContext;

#define CHECK(c) EXPECT(c, "%s", #c)

namespace {

constexpr u32 kObj = 0x70000000, kHeap = 0x71000000, kHeapSize = 0x40000, kStack = 0x7F000000, kStackSize = 0x40000;
constexpr u32 kGd = 0x82933588, kVt = 0x90000000, kManager = 0x70010000, kBox = 0x70011000, kQuad = 0x70012000;

struct Place {
  float x, y;
};
struct World {
  GuestMem m;
  u32 next = kHeap;
  std::map<u32, u32> text;       // widget -> its text id
  std::map<u32, Place> at;       // widget -> its last place
  std::map<u32, u32> colour;     // widget -> its last colour
  std::map<u32, int> live;
  std::vector<std::string> log;
  std::vector<float> sprites;    // 823D31C8: x, y of each
  float panel[4] = {};
  u32 last_text = 0;
  int button = 0;                // the one pressed
  int step = 0;                  // -1 up, 1 down
};
World* g_w = nullptr;
bool g_may = true;               // this PC decides
bool g_over = false;
int g_quits = 0;

void Log(std::string s) { g_w->log.push_back(std::move(s)); }
std::string Str(const char* f, auto... a) {
  char b[160];
  std::snprintf(b, sizeof b, f, a...);
  return b;
}

PPCFunc* Resolve(u32 a) {
  if (a == kVt + 0) return &widget_place;
  if (a == kVt + 12) return &widget_colour;
  return nullptr;
}

struct Fns {
  PPCFunc *ctor, *dtor, *make, *draw, *cursor, *press, *exit;
};
const Fns kGen = {&gen_sub_825AB0B0, &gen_sub_825AB230, &gen_sub_825AC4C0, &gen_sub_825AB540,
                  &gen_sub_825ACA38, &gen_sub_825AB6A8, &gen_sub_825AB918};
const Fns kPort = {&sub_825AB0B0, &sub_825AB230, &sub_825AC4C0, &sub_825AB540,
                   &sub_825ACA38, &sub_825AB6A8, &sub_825AB918};

// The game's constants the functions read (the exe's values; see rd.py in the task's notes)
struct Word {
  u32 at, v;
};
const Word kWords[] = {
#include "sysmenu_consts.inc"
};

void Setup(World& w, u32 mode) {
  GuestMem& m = w.m;
  m.Map(0x820F0000, 0x110000);
  m.Map(0x82900000, 0x50000);
  m.Map(kObj, 0x20000);
  m.Map(kHeap, kHeapSize);
  m.Map(kVt, 0x1000);
  m.Map(kStack, kStackSize);
  for (const Word& k : kWords) m.W32(k.at, k.v);
  m.W32(0x8291D8F8, 1);                 // the text system is up
  m.W32(0x8291D9C8, kManager);
  m.W32(kManager + 8, 0x40);            // the stage runs
  m.W32(0x8291D8EC, kBox);              // the message box
  m.W32(kGd + 4, 0);
  m.W32(kGd + 4024, mode);
}

u32 Run(World& w, PPCFunc* f, u32 r3) {
  g_w = &w;
  PPCContext c = NewContext(kStack + kStackSize - 0x1000);
  c.r3.u64 = r3;
  c.f1.f64 = 0.0;
  f(c, w.m.base());
  return c.r3.u32;
}

u32 Rows(World& w) { return w.m.R32(kObj + 124); }
u32 Cursor(World& w) { return w.m.R32(kObj + 112); }
u32 Label(World& w, u32 i) { return w.m.R32(sm::Labels(w.m.base(), kObj) + 4 * i); }
u32 Copy(World& w, u32 i) { return w.m.R32(sm::Copies(w.m.base(), kObj) + 4 * i); }

void Make(World& w, const Fns& f) {
  Run(w, f.ctor, kObj);
  // (825AC890 makes the three sprites, the loader of +88 the buttons' picture: fakes)
  for (u32 i = 0; i < 3; ++i) w.m.W32(kObj + 76 + 4 * i, kObj + 0x1000 + 0x100 * i);
}
void Open(World& w, float open = 1.0f) {
  u32 u;
  std::memcpy(&u, &open, 4);
  w.m.W32(kObj + 108, u);
  w.m.W32(kObj + 104, 31);
  w.m.W32(kObj + 12, 3);
}
void Step(World& w, const Fns& f, int step) {
  w.step = step;
  Run(w, f.cursor, kObj);
  w.step = 0;
}
void PressA(World& w, const Fns& f) {
  w.button = 13;
  Run(w, f.press, kObj);
  w.button = 0;
}
void Draw(World& w, const Fns& f) {
  w.sprites.clear();
  Run(w, f.draw, kObj);
}

void TestStock() {
  const std::vector<sm::Action> game = {sm::kResume, sm::kHelp, sm::kAchievements, sm::kLeaderboards, sm::kDownload, sm::kExit};
  sm::g_test_rows = &game;
  auto a = std::make_unique<World>(), b = std::make_unique<World>();
  for (World* w : {a.get(), b.get()}) {
    const Fns& f = w == a.get() ? kGen : kPort;
    Setup(*w, 0);
    w->m.W8(kGd + 4040, 1);
    Make(*w, f);
    CHECK(Rows(*w) == 6);
    for (float open : {0.0f, 0.25f, 1.0f}) {
      Open(*w, open);
      for (int dir : {1, -1})
        for (int i = 0; i < 8; ++i) {
          Draw(*w, f);
          Step(*w, f, dir);
        }
    }
    w->m.W32(kObj + 12, 2);   // closed: everything hidden
    Draw(*w, f);
    for (u32 row = 0; row < 6; ++row) {
      w->m.W32(kObj + 112, row);
      PressA(*w, f);
      Log(Str("state %d %d, cursor %d", w->m.R32(kObj + 12), w->m.R32(kObj + 16), Cursor(*w)));
      if (w->m.R32(kObj + 12) == 7)
        for (int answer : {-2, 0}) {
          w->m.W32(kBox + 40, u32(answer));
          Run(*w, f.exit, kObj);
          Log(Str("exit %d %d %d", w->m.R32(kObj + 12), w->m.R32(kObj + 16), w->m.R8(kManager + 152)));
        }
    }
  }
  std::printf("test_sysmenu: %zu calls compared with the game\n", a->log.size());
  CHECK(a->log.size() > 1000);
  bool same = a->log.size() == b->log.size();
  for (size_t i = 0; i < a->log.size() && i < b->log.size(); ++i) {
    if (a->log[i] == b->log[i]) continue;
    if (a->log[i] == "text 001001CB" && b->log[i] == Str("text %08X", tk::ForkId(tk::ForkText::kReturnToTitle))) continue;
    std::printf("call %zu: the game \"%s\", the port \"%s\"\n", i, a->log[i].c_str(), b->log[i].c_str());
    same = false;
    break;
  }
  CHECK(same);
  // the object, but for the old arrays (the port's stay empty)
  for (u32 o = 0; o < 140; o += 4)
    if (o < 20 || o >= 68) CHECK(a->m.R32(kObj + o) == b->m.R32(kObj + o));
  for (u32 i = 0; i < 6; ++i) {
    CHECK(a->m.R32(kObj + 20 + 4 * i) == Label(*b, i) && a->m.R32(kObj + 44 + 4 * i) == Copy(*b, i));
    CHECK(b->m.R32(kObj + 20 + 4 * i) == 0 && b->m.R32(kObj + 44 + 4 * i) == 0);
  }
  CHECK(GuestMem::FirstDiff(a->m, b->m, kHeap, kHeapSize) == 0);
  Run(*a, kGen.dtor, kObj);
  Run(*b, kPort.dtor, kObj);
  CHECK(a->live.empty() && b->live.empty());
  sm::g_test_rows = nullptr;
}

void TestFive() {
  auto w = std::make_unique<World>();
  Setup(*w, 0);
  g_may = true, g_over = false, g_quits = 0;
  CHECK(sm::Bytes() == 144 + 5 * 12);
  Make(*w, kPort);
  CHECK(Rows(*w) == 5);
  const u32 want[5] = {0x10024D, 0x100111, 0x100116, tk::ForkId(tk::ForkText::kQuitStage),
                       tk::ForkId(tk::ForkText::kReturnToTitle)};
  for (u32 i = 0; i < 5; ++i) CHECK(w->text[Label(*w, i)] == want[i] && w->text[Copy(*w, i)] == want[i]);
  CHECK(w->live.size() == 12);   // 5 labels, 5 copies, 2 prompts
  Open(*w);
  Draw(*w, kPort);
  // rows 48 apart, as the game's six, half a row nearer to the middle, the panel and the prompts too
  const float s = 2.0f / 3.0f;
  for (u32 i = 0; i < 5; ++i) {
    const float y = 540.0f - 104.0f + 48.0f * float(i);
    CHECK(std::fabs(w->at[Label(*w, i)].y - y * s) < 0.01f);
    CHECK(std::fabs(w->at[Copy(*w, i)].y - (y - 1.0f) * s) < 0.01f);
  }
  CHECK(std::fabs(w->at[w->m.R32(kObj + 68)].y - (540.0f + 152.0f) * s) < 0.01f);
  CHECK(std::fabs(w->panel[1] - (540.0f + 200.0f)) < 0.01f && std::fabs(w->panel[3] - (540.0f - 200.0f)) < 0.01f);
  CHECK(w->sprites.size() == 6 && w->sprites[1] == 540 - 200 && w->sprites[3] == 540 + 200);
  const float first = w->sprites[5];   // the cursor: one row pitch a row
  for (u32 i = 1; i < 5; ++i) {
    Step(*w, kPort, 1);
    Draw(*w, kPort);
    CHECK(Cursor(*w) == i && w->sprites[5] == first + 48.0f * float(i));
    CHECK(w->m.R32(kObj + 132) == (i >= 2 ? 5u : 4u));   // (the frame flips between the two groups, the last row too)
  }
  Step(*w, kPort, 1);
  CHECK(Cursor(*w) == 0);
  Step(*w, kPort, -1);
  CHECK(Cursor(*w) == 4);
  CHECK(w->colour[Label(*w, 3)] == 0xFFFFFFFF);
  // the last row asks, as the game's sixth did, and the answer sets the manager's +152
  PressA(*w, kPort);
  CHECK(w->m.R32(kObj + 12) == 7);
  w->log.clear();
  w->m.W32(kBox + 40, u32(-2));
  Run(*w, kPort.exit, kObj);
  CHECK(!w->log.empty() && w->log.front() == "sub_822290B8 00000001 00100191 00000002");
  w->m.W32(kBox + 40, 0);
  Run(*w, kPort.exit, kObj);
  CHECK(w->m.R8(kManager + 152) == 1);
  // Quit Stage: no question, the menu closes
  w->m.W32(kObj + 12, 3);
  w->m.W32(kObj + 16, 0);
  w->m.W32(kObj + 112, 3);
  w->log.clear();
  PressA(*w, kPort);
  CHECK(g_quits == 1 && !w->log.empty() && w->log.back() == "close" && w->m.R32(kObj + 12) == 3);
  // the stage is over already: refused, the menu stays
  g_over = true;
  PressA(*w, kPort);
  CHECK(g_quits == 1 && w->log.back() == "sub_823DC270 00000003");
  g_over = false;
  // a guest: grey, passed over both ways, a press on it refused
  g_may = false;
  w->log.clear();
  PressA(*w, kPort);
  CHECK(g_quits == 1 && w->log.back() == "sub_823DC270 00000003");
  Draw(*w, kPort);
  CHECK(w->colour[Label(*w, 3)] == 0x707070FF);
  w->m.W32(kObj + 112, 2);
  Step(*w, kPort, 1);
  CHECK(Cursor(*w) == 4);
  Step(*w, kPort, -1);
  CHECK(Cursor(*w) == 2);
  // the host left and this PC is the host now: the row is back
  g_may = true;
  Draw(*w, kPort);
  CHECK(w->colour[Label(*w, 3)] == 0xFFFFFFFF);
  Step(*w, kPort, 1);
  CHECK(Cursor(*w) == 3);
  PressA(*w, kPort);
  CHECK(g_quits == 2);
  Run(*w, kPort.dtor, kObj);
  CHECK(w->live.empty());
}

void TestWhere() {
  for (const auto& [mode, replay, rows] : {std::tuple{0u, 0, 5u}, {1u, 0, 5u}, {2u, 0, 5u}, {0u, 1, 4u}, {2u, 1, 4u}}) {
    auto w = std::make_unique<World>();
    Setup(*w, mode);
    w->m.W8(kGd + 4040, u8(replay));
    Make(*w, kPort);
    CHECK(Rows(*w) == rows);
    CHECK(sm::ActionAt(w->m.base(), kObj, rows - 1) == sm::kExit);
    for (u32 i = 0; i < rows; ++i) {
      const u32 a = sm::ActionAt(w->m.base(), kObj, i);
      CHECK(a != sm::kDownload && a != sm::kLeaderboards);
    }
    // centred on the game's six, the panel and the prompts half a row nearer for each row less, the cursor on its row
    Open(*w);
    Draw(*w, kPort);
    const float s = 2.0f / 3.0f, half = 24.0f * float(rows);
    for (u32 i = 0; i < rows; ++i)
      CHECK(std::fabs(w->at[Label(*w, i)].y - (540.0f + 16.0f - half + 48.0f * float(i)) * s) < 0.01f);
    CHECK(std::fabs(w->at[w->m.R32(kObj + 68)].y - (540.0f + 32.0f + half) * s) < 0.01f);
    CHECK(std::fabs(w->panel[1] - (540.0f + 80.0f + half)) < 0.01f && std::fabs(w->panel[3] - (540.0f - 80.0f - half)) < 0.01f);
    const float first = w->sprites[5];
    Step(*w, kPort, -1);
    Draw(*w, kPort);
    CHECK(Cursor(*w) == rows - 1 && w->sprites[5] == first + 48.0f * float(rows - 1));
  }
  // the two-row mode keeps the cursor's own number and the game's table
  auto w = std::make_unique<World>();
  Setup(*w, 0);
  Make(*w, kPort);
  w->m.W8(kObj + 128, 1);
  CHECK(sm::ActionAt(w->m.base(), kObj, 1) == 1 && sm::TextId(w->m.base(), kObj, 1, 0x8210387C) == 0x1001CB);
  CHECK(sm::HalfGrowth(w->m.base(), kObj) == 0.0f);
}

}  // namespace

namespace hod::quitstage {   // (quitstage_game.cpp's)
bool MayQuit(PPCContext& ctx, uint8_t*) {
  for (PPCRegister* r : {&ctx.r3, &ctx.r4, &ctx.r5, &ctx.r6, &ctx.r7, &ctx.r8, &ctx.r9, &ctx.r10, &ctx.r11, &ctx.r12})
    r->u64 = 0xBAD0BAD0BAD0BAD0ull;   // (a game call loses them)
  return g_may;
}
bool Quit(PPCContext& ctx, uint8_t* base) {
  if (!MayQuit(ctx, base) || g_over) return false;
  ++g_quits;
  return true;
}
}  // namespace hod::quitstage

#define LOGGED(n, k)                                                                                     \
  extern "C" REX_FUNC(n) {                                                                               \
    const u32 r[3] = {ctx.r3.u32, ctx.r4.u32, ctx.r5.u32};                                               \
    std::string s = #n;                                                                                  \
    for (int i = 0; i < k; ++i) s += Str(" %08X", r[i]);                                                 \
    Log(s);                                                                                              \
    ctx.r3.u64 = 1;                                                                                      \
  }
CALLS(LOGGED)
#define SAME(n) extern "C" REX_FUNC(n) { gen_##n(ctx, base); }
HELPERS(SAME)
extern "C" REX_FUNC(sub_82223348) { ctx.r3.u64 = kGd; }
extern "C" REX_FUNC(sub_8243F6D0) { ctx.r3.u64 = 0; }
extern "C" REX_FUNC(sub_825AC420) { Log("close"); }
extern "C" REX_FUNC(sub_82445228) { ctx.r3.u64 = int(ctx.r3.u32) == g_w->button; }
extern "C" REX_FUNC(sub_824452A0) { ctx.r3.u64 = ctx.r3.u32 == 1 ? g_w->step < 0 : ctx.r3.u32 == 2 && g_w->step > 0; }
extern "C" REX_FUNC(sub_82476250) { ctx.r3.u64 = 1; }
extern "C" REX_FUNC(sub_823DC188) {
  Log(Str("text %08X", ctx.r5.u32));
  g_w->last_text = ctx.r5.u32;
  ctx.r3.u64 = 1;
}
extern "C" REX_FUNC(sub_82370628) {
  World& w = *g_w;
  const u32 o = w.next;   // the widget, its [+16] chain and the draw record
  w.next += 0x200;
  w.m.W32(o, kVt);
  for (u32 i = 0; i < 0x40; i += 4) w.m.W32(kVt + i, kVt + i);
  w.m.W32(o + 16, o + 0x40);
  w.m.W32(o + 0x40, o + 0x60);
  w.m.W32(o + 0x64, o + 0x80);
  w.text[o] = w.last_text;
  w.live[o] = 1;
  Log(Str("make %08X font %d", o, ctx.r4.u32));
  ctx.r3.u64 = o;
}
extern "C" REX_FUNC(sub_82370798) {
  CHECK(g_w->live.erase(ctx.r3.u32) == 1);
  Log(Str("free %08X", ctx.r3.u32));
}
extern "C" REX_FUNC(widget_place) {
  g_w->at[ctx.r3.u32] = {float(ctx.f1.f64), float(ctx.f2.f64)};
  Log(Str("place %08X %a %a", ctx.r3.u32, ctx.f1.f64, ctx.f2.f64));
}
extern "C" REX_FUNC(widget_colour) {
  g_w->colour[ctx.r3.u32] = g_w->m.R32(ctx.r4.u32);
  Log(Str("colour %08X %08X", ctx.r3.u32, g_w->m.R32(ctx.r4.u32)));
}
extern "C" REX_FUNC(sub_823D31C8) {
  g_w->sprites.push_back(float(ctx.r5.s32));
  g_w->sprites.push_back(float(ctx.r6.s32));
  Log(Str("sprite %08X %d %d %d", ctx.r3.u32, ctx.r4.s32, ctx.r5.s32, ctx.r6.s32));
}
extern "C" REX_FUNC(sub_8223CFE8) {
  float v[4];
  for (u32 i = 0; i < 4; ++i) {
    const u32 u = g_w->m.R32((i < 2 ? ctx.r3.u32 : ctx.r4.u32) + 4 * (i & 1));
    std::memcpy(&v[i], &u, 4);
    g_w->panel[i] = v[i];
  }
  Log(Str("panel %a %a %a %a", v[0], v[1], v[2], v[3]));
}
extern "C" REX_FUNC(sub_8223D228) {
  std::string s = "quad";   // (the one before, as the function left it)
  for (u32 i = 0; i < 160; i += 4) s += Str(" %X", g_w->m.R32(kQuad + i));
  Log(s.substr(0, 400));
  ctx.r3.u64 = kQuad;
}

// A stray access stops the test with its guest address and the last call before it.
LONG WINAPI OnFault(EXCEPTION_POINTERS* e) {
  const auto at = e->ExceptionRecord->ExceptionInformation[1];
  std::printf("FAIL: a fault at guest address %llX, after \"%s\"\n",
              g_w ? (unsigned long long)(at - reinterpret_cast<uintptr_t>(g_w->m.base())) : 0ull,
              g_w && !g_w->log.empty() ? g_w->log.back().c_str() : "");
  std::fflush(stdout);
  return EXCEPTION_EXECUTE_HANDLER;
}

int main() {
  SetUnhandledExceptionFilter(&OnFault);
  gen_harness::g_resolve = &Resolve;
  TestStock();
  TestFive();
  TestWhere();
  std::printf("test_sysmenu: %s\n", g_fail ? "FAILED" : "OK");
  return g_fail ? 1 : 0;
}
