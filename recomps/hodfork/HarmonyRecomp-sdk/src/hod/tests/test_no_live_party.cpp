// openhod: "Xbox LIVE Party" out of the menus (ports/no_live_party.cpp), on fake pages: the game's own draw, make and row
// functions are fakes that do what the real ones do to the labels and the hand.
#include "gen_harness.h"

#include <cmath>
#include <cstdio>
#include <cstring>
#include <vector>

namespace {

constexpr u32 kPage = 0x40010000, kData = 0x40011000, kWidgets = 0x40012000, kHand = 0x40014000, kHandRec = 0x40014100;
constexpr u32 kText = 0x40016000;  // the label's text: [widget + 16] -> [+0] -> [+4] its record (place at +48, +52)
constexpr u32 kVtable = 0x40015000, kPlaceFn = 0x82370000, kStack = 0x40100000, kStackSize = 0x10000;

int g_failures = 0;
#define CHECK(x) ((x) ? void() : (++g_failures, void(std::printf("FAIL line %d: %s\n", __LINE__, #x))))

gen_harness::GuestMem* g_m = nullptr;
int g_widgets = 0;             // how many labels the page has
u32 g_row = 99;                // what the game's row function was given
u32 g_hand_at = 0;             // the hand's place it sets (its offset in the data block), 0: none
float g_hand_y = 0;
int g_hand_put = 0;
struct Placed {
  u32 widget;
  double x, y;
};
std::vector<Placed> g_placed;

void WF(u32 a, float f) {
  u32 u;
  std::memcpy(&u, &f, 4);
  g_m->W32(a, u);
}
float RF(u32 a) {
  const u32 u = g_m->R32(a);
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}
u32 Widget(int i) { return kWidgets + 32 * u32(i); }
bool Shown(int i) { return g_m->R8(Widget(i) + 14) != 0; }

void ShowAll(PPCContext& ctx) {
  CHECK(ctx.r3.u32 == kData);
  for (int i = 0; i < g_widgets; ++i) g_m->W8(Widget(i) + 14, 1);
  ctx.r3.u64 = 0x99;  // (the draw keeps nothing of r3)
}
void Row(PPCContext& ctx) {
  g_row = ctx.r4.u32;
  if (g_hand_at && ctx.r4.s32 >= 0 && ctx.r4.s32 < 2) WF(kHandRec + 4, g_hand_y);
  ctx.r3.u64 = 0x99;
}

}  // namespace

extern "C" REX_FUNC(__imp__sub_82409800) { ShowAll(ctx); }
extern "C" REX_FUNC(__imp__sub_8240C088) { ShowAll(ctx); }
extern "C" REX_FUNC(__imp__sub_8240AA30) { ShowAll(ctx); }
extern "C" REX_FUNC(__imp__sub_8240B2A0) { ctx.r3.u64 = kPage; }
extern "C" REX_FUNC(__imp__sub_82409DD0) { ctx.r3.u64 = kPage; }
extern "C" REX_FUNC(__imp__sub_8240C8B0) { Row(ctx); }
extern "C" REX_FUNC(__imp__sub_8240B000) { Row(ctx); }
extern "C" REX_FUNC(sub_823DC940) {
  CHECK(ctx.r3.u32 == kHandRec);
  ++g_hand_put;
}
extern "C" REX_FUNC(FakePlace) { g_placed.push_back({ctx.r3.u32, ctx.f1.f64, ctx.f2.f64}); }

PPCFunc* TestResolve(uint32_t guest) {
  CHECK(guest == kPlaceFn);
  return &FakePlace;
}

extern "C" REX_FUNC(sub_82409800);
extern "C" REX_FUNC(sub_8240C088);
extern "C" REX_FUNC(sub_8240AA30);
extern "C" REX_FUNC(sub_8240B2A0);
extern "C" REX_FUNC(sub_82409DD0);
extern "C" REX_FUNC(sub_8240C8B0);
extern "C" REX_FUNC(sub_8240B000);

namespace {

PPCContext Ctx(u32 r3, u32 r4 = 0) {
  PPCContext c = gen_harness::NewContext(kStack + kStackSize - 0x100);
  c.r3.u64 = r3, c.r4.s64 = i32(r4);
  return c;
}
void Labels(int n) {
  g_widgets = n;
  for (int i = 0; i < n; ++i) {
    g_m->W32(kData + 4 * u32(i), Widget(i));
    g_m->W32(Widget(i), kVtable);
    g_m->W8(Widget(i) + 14, 0);
  }
}

void Hidden(PPCFunc* draw, int n, std::vector<int> gone) {
  Labels(n);
  PPCContext c = Ctx(kData);
  draw(c, g_m->base());
  for (int i = 0; i < n; ++i) {
    bool hide = false;
    for (const int g : gone) hide |= g == i;
    CHECK(Shown(i) == !hide);
  }
}

// `party`, `label`: the two labels; `places`: the page's table of places; `hand`: the list's hand in the data block
void List(PPCFunc* make, PPCFunc* row, int n, int party, int label, u32 places, u32 hand) {
  Labels(n);
  WF(places + 8 * u32(party), 1264), WF(places + 8 * u32(party) + 4, 446);
  WF(places + 8 * u32(label), 1264), WF(places + 8 * u32(label) + 4, 588);
  g_m->W32(kData + hand, kHand), g_m->W32(kHand, kHandRec);
  // the maker left it at the table's place in the widgets' units (half of it here), 20 up: the text's height above its baseline
  g_m->W32(Widget(label) + 16, kText), g_m->W32(kText, kText + 16), g_m->W32(kText + 20, kText + 64);
  WF(kText + 64 + 48, 632), WF(kText + 64 + 52, 274);
  g_placed.clear();
  PPCContext c = Ctx(1);
  make(c, g_m->base());
  CHECK(c.r3.u32 == kPage && g_placed.size() == 1);
  if (g_placed.size() == 1)
    CHECK(g_placed[0].widget == Widget(label) && std::fabs(g_placed[0].x - 632) < 0.01 && std::fabs(g_placed[0].y - 238.5) < 0.01);
  // its row 0 is the game's row 1; the hand goes up as far as the label
  for (int again = 0; again < 2; ++again) {
    g_row = 99, g_hand_at = hand, g_hand_y = 568, g_hand_put = 0;
    c = Ctx(kData, 0);
    row(c, g_m->base());
    CHECK(g_row == 1 && RF(kHandRec + 4) == 497 && g_hand_put == 1);
  }
  // no row: as the game's
  g_hand_put = 0;
  c = Ctx(kData, u32(-1));
  row(c, g_m->base());
  CHECK(i32(g_row) == -1 && RF(kHandRec + 4) == 497 && g_hand_put == 0);
}

}  // namespace

int main() {
  gen_harness::GuestMem mem;
  g_m = &mem;
  mem.Map(kPage, 0x10000);
  mem.Map(kStack, kStackSize);
  mem.Map(0x828FB000, 0x1000);
  mem.Map(0x821DB000, 0x1000);
  WF(0x821DB770, 0.5f);
  g_m->W32(kPage + 156, kData);
  g_m->W32(kVtable, kPlaceFn);
  Hidden(&sub_82409800, 11, {5, 8});
  Hidden(&sub_8240C088, 16, {11});
  Hidden(&sub_8240AA30, 11, {6});
  List(&sub_8240B2A0, &sub_8240C8B0, 16, 11, 12, 0x828FB528, 68);
  List(&sub_82409DD0, &sub_8240B000, 11, 6, 7, 0x828FB408, 48);
  // a page that wasn't made
  PPCContext c = Ctx(1);
  g_m->W32(kPage + 156, 0);
  g_placed.clear();
  sub_8240B2A0(c, mem.base());
  CHECK(c.r3.u32 == kPage && g_placed.empty());
  std::printf(g_failures ? "test_no_live_party: %d FAILED\n" : "test_no_live_party: ok\n", g_failures);
  return g_failures ? 1 : 0;
}
