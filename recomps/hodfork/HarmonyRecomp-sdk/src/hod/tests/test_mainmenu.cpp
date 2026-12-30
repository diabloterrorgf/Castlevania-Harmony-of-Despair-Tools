// openhod: the main menu without "Leaderboards", "Storage Device" and "Download Content" (src/hod/ports/mainmenu.h,
// T-recomp-fork-leaderboards-row, T-recomp-fork-hide-download-content).
//
// The generated originals (gen/mainmenu.inc, gen/mainmenu_update.inc) run alone on one fake guest memory and under the
// hooks on another: the same widgets but for the places of the rows that close up, the same rows shown but for the three
// hidden rows', the cursor up and down with one sound a step and never on row 2, 6 or 7, the hand beside its row, the help line of the row, and a
// press of A that does what the game's own does on every row left.
#include "gen_harness.h"

#include <cmath>
#include <map>
#include <memory>
#include <string>
#include <vector>

#include "../ports/mainmenu.h"

#define DECL(n) extern "C" REX_FUNC(n);
#define HELPERS(X)                                                                                              \
  X(__savegprlr_19) X(__restgprlr_19) X(__savegprlr_25) X(__restgprlr_25) X(__savegprlr_28) X(__restgprlr_28)   \
  X(__savefpr_27) X(__restfpr_27)
// the game's functions they call: name, arguments logged, the answer
#define CALLS(X)                                                                                                \
  X(sub_82223E18, 1, 0) X(sub_822290B8, 3, 1) X(sub_823DA0C8, 0, 0) X(sub_823DA2D0, 0, 0) X(sub_823DBB88, 1, 0) \
  X(sub_823DBC00, 1, 0) X(sub_823DC270, 1, 0) X(sub_823DC628, 1, 0) X(sub_823DC740, 1, 0) X(sub_823DC8B8, 1, 0) \
  X(sub_823DC940, 0, 0) X(sub_823DCA50, 1, 0) X(sub_823DCBC0, 1, 0) X(sub_823DDC70, 1, 0) X(sub_8243EFC8, 4, 0) \
  X(sub_824420F0, 0, 1) X(sub_8259E438, 0, 0) X(sub_8259E7B8, 3, 0) X(sub_825A2398, 0, 0) X(sub_825A2540, 0, 0) \
  X(sub_825A6A08, 0, 0) X(sub_825A6AF8, 0, 0) X(sub_825AE938, 0, 0) X(sub_825AEE60, 0, 0) X(sub_82655A70, 1, 0) \
  X(sub_82655E78, 2, 0) X(sub_82656208, 1, 0) X(sub_82656210, 2, 0) X(sub_826564E8, 1, 0) X(sub_826564F0, 2, 0)
#define DECL3(n, k, a) DECL(n)
HELPERS(DECL) CALLS(DECL3)
DECL(sub_82223348) DECL(sub_82370628) DECL(sub_823DC188) DECL(sub_823DC490) DECL(sub_823DC528) DECL(sub_823DC5C0)
DECL(sub_824451B0) DECL(sub_82445228) DECL(sub_824452A0)
DECL(widget_place) DECL(widget_colour) DECL(text_set)
#include "gen/mainmenu.inc"
// the hooks (mainmenu.cpp built with HOD_PORT_TEST)
DECL(sub_8243EAD0) DECL(sub_8243E8F8) DECL(sub_8243EE30)
// the update: one copy that calls the hook of 8243EE30, one that calls the game's
#include "gen/mainmenu_update.inc"
#define sub_8243EE30 gen_sub_8243EE30
#define gen_sub_8243DEE8 stock_sub_8243DEE8
#include "gen/mainmenu_update.inc"
#undef sub_8243EE30
#undef gen_sub_8243DEE8
// what the hooks run inside
#define IMP(n) extern "C" REX_FUNC(__imp__##n) { gen_##n(ctx, base); }
IMP(sub_8243EAD0) IMP(sub_8243E8F8) IMP(sub_8243EE30)

namespace mm = hod::mainmenu;
using gen_harness::GuestMem;
using gen_harness::NewContext;

#define CHECK(c) EXPECT(c, "%s", #c)

namespace {

constexpr u32 kObj = 0x70000000, kPage = 0x70001000, kHand = 0x70002000, kHandQuad = 0x70002100, kBox = 0x70003000;
constexpr u32 kPics = 0x70004000, kPicList = 0x70004100;
constexpr u32 kHeap = 0x71000000, kHeapSize = 0x40000, kStack = 0x7F000000, kStackSize = 0x40000;
constexpr u32 kGd = 0x82933588, kVt = 0x90000000, kTextVt = 0x90000100;
constexpr u32 kA = 13, kB = 14;

struct Place {
  float x, y;
  bool operator==(const Place&) const = default;
};
struct World {
  GuestMem m;
  u32 next = kHeap;
  std::map<u32, u32> text;    // widget (or its record) -> text id
  std::vector<std::string> log;
  u32 last_text = 0, button = 0;
  int step = 0;               // -1 up, 1 down
  const bool port;
  explicit World(bool p) : port(p) {}
};
World* g_w = nullptr;

void Log(std::string s) { g_w->log.push_back(std::move(s)); }
std::string Str(const char* f, auto... a) {
  char b[160];
  std::snprintf(b, sizeof b, f, a...);
  return b;
}

PPCFunc* Resolve(u32 a) {
  if (a == kVt + 0) return &widget_place;
  if (a == kVt + 12) return &widget_colour;
  if (a == kTextVt + 8) return &text_set;
  return nullptr;
}

struct Word {
  u32 at, v;
};
const Word kWords[] = {
#include "mainmenu_consts.inc"
};

float F(World& w, u32 at) {
  const u32 u = w.m.R32(at);
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}

void Run(World& w, PPCFunc* stock, PPCFunc* port, u32 r4 = 0) {
  g_w = &w;
  PPCContext c = NewContext(kStack + kStackSize - 0x1000);
  c.r3.u64 = kObj;
  c.r4.u64 = r4;
  (w.port ? port : stock)(c, w.m.base());
}
void Make(World& w) { Run(w, &gen_sub_8243EAD0, &sub_8243EAD0); }
void Draw(World& w) { Run(w, &gen_sub_8243E8F8, &sub_8243E8F8); }
void Show(World& w, u32 row) { Run(w, &gen_sub_8243EE30, &sub_8243EE30, row); }
void Update(World& w) { Run(w, &stock_sub_8243DEE8, &gen_sub_8243DEE8); }
void Step(World& w, int dir) {
  w.step = dir;
  Update(w);
  w.step = 0;
}

// A new page with the cursor on `row`.
void Setup(World& w, u32 row = 0, bool trial = false) {
  GuestMem& m = w.m;
  m.Map(0x820F0000, 0x110000);
  m.Map(0x828F0000, 0x60000);
  m.Map(kObj, 0x20000);
  m.Map(kHeap, kHeapSize);
  m.Map(kVt, 0x1000);
  m.Map(kStack, kStackSize);
  for (const Word& k : kWords) m.W32(k.at, k.v);
  for (u32 i = 0; i < 0x40; i += 4) m.W32(kVt + i, kVt + i), m.W32(kTextVt + i, kTextVt + i);
  m.W32(0x8291D8F8, 1);        // the text system is up
  m.W32(0x8291D8EC, kBox);     // the message box
  m.W32(0x8291D954, kPics);    // the menus' pictures
  m.W32(kPics, kPicList);
  m.W32(kPicList + 428, 0x70005000);
  m.W32(kObj + 84, kHand);
  m.W32(kHand, kHandQuad);
  m.W32(kObj + 96, row);
  m.W8(kObj + 104, 1);
  m.W32(kObj + 136, kPage);
  m.W8(kGd + 19280, trial ? 1 : 0);
  Make(w);
  Show(w, row);
}

u32 Widget(World& w, u32 i) { return w.m.R32(kObj + 4 * i); }
Place PlaceOf(World& w, u32 i) {
  const u32 rec = Widget(w, i) + 0x80;
  return {F(w, rec + 48), F(w, rec + 52)};
}
Place HandOf(World& w) { return {F(w, kHandQuad), F(w, kHandQuad + 4)}; }
u32 Cursor(World& w) { return w.m.R32(kObj + 96); }
bool Shown(World& w, u32 i) { return w.m.R8(Widget(w, i) + 14) != 0; }
bool Near(float a, float b) { return std::fabs(a - b) < 0.01f; }
int Count(World& w, const std::string& s) {
  int n = 0;
  for (const std::string& l : w.log) n += l == s;
  return n;
}

void TestPlaces(bool trial) {
  auto a = std::make_unique<World>(false), b = std::make_unique<World>(true);
  Setup(*a, 0, trial);
  Setup(*b, 0, trial);
  for (u32 i = 0; i < 21; ++i) {
    CHECK(a->text[Widget(*a, i)] == b->text[Widget(*b, i)]);
    // (the game's own row whose place it takes: 3, 4 and 5 go up by one, 8 by three)
    const u32 up[9] = {0, 0, 0, 1, 1, 1, 0, 0, 3};
    const Place want = PlaceOf(*a, i >= 1 && i <= 18 ? i - up[(i - 1) % 9] : i), got = PlaceOf(*b, i);
    CHECK(Near(got.x, want.x) && Near(got.y, want.y));
  }
  // one row pitch from each row to the next
  const u32 shown[6] = {0, 1, 3, 4, 5, 8};
  for (u32 k = 1; k < 6; ++k)
    for (const u32 first : {mm::kLabel0, mm::kCopy0})
      CHECK(Near(PlaceOf(*b, first + shown[k]).y - PlaceOf(*b, first + shown[k - 1]).y, 71.0f * 2.0f / 3.0f));
  // the texts by row
  const u32 want[9] = {0x1000EE, 0x1000EF, 0x100117, 0x100118, 0x100116, 0x100111, 0x1001BE, 0x1001B0, 0x100113};
  if (!trial)
    for (u32 r = 0; r < 9; ++r)
      CHECK(b->text[Widget(*b, 1 + r)] == want[r] && b->text[Widget(*b, 10 + r)] == want[r]);
}

void TestRows(bool trial) {
  auto a = std::make_unique<World>(false), b = std::make_unique<World>(true);
  Setup(*a, 0, trial);
  Setup(*b, 0, trial);
  for (u32 row : {0u, 1u, 3u, 4u, 5u, 8u}) {
    for (World* w : {a.get(), b.get()}) {
      w->m.W32(kObj + 96, row);
      Show(*w, row);
      Draw(*w);
    }
    CHECK(Cursor(*b) == row);
    CHECK(a->text[Widget(*a, 0)] == b->text[Widget(*b, 0)]);   // the help line
    for (u32 i = 0; i < 21; ++i) {
      const bool gone = i == 3 || i == 7 || i == 8 || i == 12 || i == 16 || i == 17;
      CHECK(Shown(*b, i) == (!gone && Shown(*a, i)));
      if (i >= mm::kCopy0 && i < mm::kCopy0 + mm::kRows) CHECK(Shown(*b, i) == (i - mm::kCopy0 == row));
    }
    const Place hand = HandOf(*b);
    if (row > 2) {   // (the hand where the game has it at the row whose place this one took)
      const u32 place = row == mm::kExit ? 5 : row - 1;
      a->m.W32(kObj + 96, place);
      Show(*a, place);
    }
    CHECK(hand == HandOf(*a));
  }
  // a page that is turning shows nothing
  b->m.W8(kObj + 104, 0);
  Draw(*b);
  for (u32 i = 0; i < 21; ++i) CHECK(!Shown(*b, i));
}

void TestWalk() {
  auto b = std::make_unique<World>(true);
  Setup(*b);
  const std::vector<u32> down = {1, 3, 4, 5, 8, 0, 1}, up = {0, 8, 5, 4, 3, 1, 0, 8};
  const auto walk = [&](const std::vector<u32>& rows, int dir) {
    for (const u32 want : rows) {
      b->log.clear();
      Step(*b, dir);
      CHECK(Cursor(*b) == want);
      CHECK(Count(*b, "sub_823DC270 00000001") == 1);   // one step, one sound
      const Place hand = HandOf(*b);
      Show(*b, want);
      CHECK(hand == HandOf(*b));
    }
  };
  walk(down, 1);
  walk(up, -1);
  // down onto the last row and straight back, again and again
  for (int i = 0; i < 3; ++i) {
    Step(*b, -1);
    CHECK(Cursor(*b) == mm::kHelp);
    Step(*b, 1);
    CHECK(Cursor(*b) == mm::kExit);
  }
  // no button: nothing moves, no sound
  b->log.clear();
  Update(*b);
  CHECK(Cursor(*b) == mm::kExit && Count(*b, "sub_823DC270 00000001") == 0);
  // a new page at the old one's address opens on its own row, and the step down from Help & Options still passes
  Setup(*b, 5);
  Step(*b, 1);
  CHECK(Cursor(*b) == mm::kExit);
  // the same over Leaderboards, both ways, and at once back
  for (int i = 0; i < 3; ++i) {
    Setup(*b, 1);
    Step(*b, 1);
    CHECK(Cursor(*b) == mm::kReplays);
    Step(*b, -1);
    CHECK(Cursor(*b) == mm::kMultiplayer);
  }
  // a page that opens on a hidden row stands on the next one
  Setup(*b, 2);
  CHECK(Cursor(*b) == mm::kReplays);
}

void TestPress() {
  for (u32 row : {0u, 1u, 3u, 4u, 5u, 8u})
    for (const u32 button : {kA, kB}) {
      std::vector<std::string> log[2];
      u32 state[2], next[2], chosen[2];
      for (int p : {0, 1}) {
        auto w = std::make_unique<World>(p == 1);
        Setup(*w, row);
        w->log.clear();
        w->button = button;
        Update(*w);
        log[p] = w->log;
        state[p] = w->m.R32(kObj + 100), next[p] = w->m.R32(kPage + 136), chosen[p] = w->m.R8(kObj + 106);
        CHECK(Cursor(*w) == row);
      }
      CHECK(log[0] == log[1] && !log[0].empty());
      CHECK(state[0] == state[1] && next[0] == next[1] && chosen[0] == chosen[1]);
      const u32 page[9] = {40, 2, 48, 45, 0, 52, 0, 0, 0};
      if (button == kA && row != 1) CHECK(next[1] == page[row]);   // (row 1 asks for the privilege first)
      if (button == kA && row == mm::kExit) {                      // Exit Game's question
        CHECK(state[1] == 4 && log[1].front() == "sub_822290B8 00000001 00100191 00000003");
      }
      for (const std::string& l : log[1]) CHECK(l.find("sub_826564F0") == std::string::npos);   // (the Marketplace)
    }
}

}  // namespace

#define LOGGED(n, k, a)                                                                                  \
  extern "C" REX_FUNC(n) {                                                                               \
    const u32 r[4] = {ctx.r3.u32, ctx.r4.u32, ctx.r5.u32, ctx.r6.u32};                                   \
    std::string s = #n;                                                                                  \
    for (int i = 0; i < k; ++i) s += Str(" %08X", r[i]);                                                 \
    Log(s);                                                                                              \
    ctx.r3.u64 = a;                                                                                      \
  }
CALLS(LOGGED)
#define SAME(n) extern "C" REX_FUNC(n) { gen_##n(ctx, base); }
HELPERS(SAME)
extern "C" REX_FUNC(sub_82223348) { ctx.r3.u64 = kGd; }
extern "C" REX_FUNC(sub_82445228) { ctx.r3.u64 = ctx.r3.u32 == g_w->button; }
extern "C" REX_FUNC(sub_824451B0) { ctx.r3.u64 = ctx.r3.u32 == 1 && g_w->step < 0; }
extern "C" REX_FUNC(sub_824452A0) { ctx.r3.u64 = ctx.r3.u32 == 1 && g_w->step < 0; }
extern "C" REX_FUNC(sub_823DC490) { ctx.r3.u64 = ctx.r3.u32 == 2 && g_w->step > 0; }
extern "C" REX_FUNC(sub_823DC528) { ctx.r3.u64 = ctx.r3.u32 == 2 && g_w->step > 0; }
extern "C" REX_FUNC(sub_823DC5C0) { ctx.f1.f64 = 1.0; }
extern "C" REX_FUNC(sub_823DC188) {
  Log(Str("text %08X", ctx.r5.u32));
  g_w->last_text = ctx.r5.u32;
  ctx.r3.u64 = 1;
}
extern "C" REX_FUNC(sub_82370628) {
  World& w = *g_w;
  const u32 o = w.next;   // the widget, its [+16] chain (a text object) and the draw record
  w.next += 0x200;
  w.m.W32(o, kVt);
  w.m.W32(o + 16, o + 0x40);
  w.m.W32(o + 0x40, o + 0x60);
  w.m.W32(o + 0x60, kTextVt);
  w.m.W32(o + 0x64, o + 0x80);
  w.text[o] = w.last_text;
  ctx.r3.u64 = o;
}
extern "C" REX_FUNC(text_set) { g_w->text[ctx.r3.u32 - 0x60] = g_w->last_text; }
extern "C" REX_FUNC(widget_place) {
  const u32 rec = ctx.r3.u32 + 0x80;
  for (const auto& [at, v] : {std::pair{rec + 48, float(ctx.f1.f64)}, {rec + 52, float(ctx.f2.f64)}}) {
    u32 u;
    std::memcpy(&u, &v, 4);
    g_w->m.W32(at, u);
  }
}
extern "C" REX_FUNC(widget_colour) {}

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
  for (const bool trial : {false, true}) {
    TestPlaces(trial);
    TestRows(trial);
  }
  TestWalk();
  TestPress();
  std::printf("test_mainmenu: %s\n", g_fail ? "FAILED" : "OK");
  return g_fail ? 1 : 0;
}
