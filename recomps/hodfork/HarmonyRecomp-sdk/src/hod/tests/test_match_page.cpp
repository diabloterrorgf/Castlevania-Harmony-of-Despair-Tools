// openhod: the page after Co-op or Survival with Join Lobby and Host Lobby (ports/match_page.h) on a fake page: the texts asked for,
// Custom Match hidden after each draw, Host Lobby and the hand in its place, and the page's own update (its port out of
// chapters_gen.cpp), which steps over the row that is gone and opens the pages the game opened.
#include "gen_harness.h"

#include <cmath>
#include <cstdio>
#include <cstring>
#include <vector>

#include "../ports/match_page.h"

namespace mp = hod::matchpage;
namespace tk = hod::textkeys;

namespace {

constexpr u32 kPage = 0x40010000, kData = 0x40011000, kWidgets = 0x40012000, kTexts = 0x40013000, kHand = 0x40014000, kHandRec = 0x40014100;
constexpr u32 kVtable = 0x40015000, kPlaceFn = 0x82370000, kStack = 0x40100000, kStackSize = 0x10000, kGame = 0x82933588;
constexpr u32 kPlaces = 0x828FB688, kScale = 0x821DB770;

int g_failures = 0;
#define CHECK(x) ((x) ? void() : (++g_failures, void(std::printf("FAIL line %d: %s\n", __LINE__, #x))))

gen_harness::GuestMem* g_m = nullptr;
u32 g_row = 99, g_pressed = 0;
bool g_up = false, g_down = false;
std::vector<u32> g_sounds;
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
u32 Widget(u32 i) { return kWidgets + 32 * i; }
PPCContext Ctx(u32 r3, u32 r4 = 0) {
  PPCContext c = gen_harness::NewContext(kStack + kStackSize - 0x100);
  c.r3.u64 = r3, c.r4.s64 = i32(r4);
  return c;
}

}  // namespace

#define FAKE(name) extern "C" REX_FUNC(name)
FAKE(__imp__sub_8240D3C8) { CHECK(ctx.r3.u32 == kData), ctx.r3.u64 = 0x99; }
FAKE(__imp__sub_8240D1C8) {
  CHECK(ctx.r3.u32 == kData);
  for (u32 i = 0; i < 12; ++i) g_m->W8(Widget(i) + 14, 1);
  ctx.r3.u64 = 0x99;
}
FAKE(__imp__sub_8240D620) { CHECK(ctx.r3.u32 == kData), g_row = ctx.r4.u32; }
FAKE(sub_8240D3C8);
FAKE(sub_8240D1C8);
FAKE(sub_8240D620);
FAKE(__savegprlr_29) {}
FAKE(__restgprlr_29) {}
FAKE(sub_82223348) { ctx.r3.u64 = kGame; }
FAKE(sub_82445228) { ctx.r3.u64 = ctx.r3.u32 == g_pressed; }
FAKE(sub_824451B0) { ctx.r3.u64 = g_up; }
FAKE(sub_824452A0) { ctx.r3.u64 = g_up; }
FAKE(sub_823DC490) { ctx.r3.u64 = g_down; }
FAKE(sub_823DC528) { ctx.r3.u64 = g_down; }
FAKE(sub_823DC270) { g_sounds.push_back(ctx.r3.u32); }
FAKE(sub_823DCA50) { CHECK(ctx.r3.u32 == kHand); }
FAKE(FakePlace) { g_placed.push_back({ctx.r3.u32, ctx.f1.f64, ctx.f2.f64}); }

#include "match_ports.inc"  // (chapters_gen.cpp's 8240CFD0)

namespace {

void Update(u32 button, bool up = false, bool down = false) {
  g_pressed = button, g_up = up, g_down = down, g_row = 99;
  PPCContext c = Ctx(kData);
  port_sub_8240CFD0(c, g_m->base());
}
u32 Cursor() { return g_m->R32(kData + 60); }

void Texts() {
  using F = tk::ForkText;
  CHECK(mp::TextId(0x100079) == tk::ForkId(F::kJoinLobby) && mp::TextId(0x100072) == tk::ForkId(F::kHostLobby));
  CHECK(mp::TextId(0x10003F) == tk::ForkId(F::kJoinLobbyHelp));
  CHECK(mp::TextId(0x10003E) == tk::ForkId(F::kHostLobbyHelp) && mp::TextId(0x10003A) == tk::ForkId(F::kHostLobbyHelp));
  CHECK(mp::TextId(0x100064) == tk::ForkId(F::kOpenLobby) && mp::TextId(0x10027E) == tk::ForkId(F::kOpenLobbyHelp));
  for (const u32 id : {0x100063u, 0x100077u, 0x10007Au, 0xFFFD0000u, 0x400079u, 0u}) CHECK(mp::TextId(id) == id);  // (also a package's own)
  CHECK(tk::ForkString(F::kJoinLobby, tk::kEn) == "Join Lobby" && tk::ForkString(F::kHostLobby, tk::kEn) == "Host Lobby" &&
        tk::ForkString(F::kOpenLobby, tk::kEn) == "Open Lobby");
}

void Widgets() {
  g_m->W32(kVtable, kPlaceFn);
  WF(kScale, 0.5f);
  for (u32 i = 0; i < 12; ++i) {
    g_m->W32(kData + 4 * i, Widget(i)), g_m->W32(Widget(i), kVtable);
    const u32 text = kTexts + 128 * i;
    g_m->W32(Widget(i) + 16, text), g_m->W32(text, text + 16), g_m->W32(text + 20, text + 32);
    WF(text + 32 + 48, 632), WF(text + 32 + 52, 300);
    WF(kPlaces + 8 * i, 1264), WF(kPlaces + 8 * i + 4, 0);
  }
  WF(kPlaces + 8 * 5 + 4, 517), WF(kPlaces + 8 * 6 + 4, 588), WF(kPlaces + 8 * 8 + 4, 516), WF(kPlaces + 8 * 9 + 4, 587);
  PPCContext c = Ctx(kData);
  sub_8240D3C8(c, g_m->base());
  CHECK(g_placed.size() == 2);
  for (size_t i = 0; i < g_placed.size() && i < 2; ++i)
    CHECK(g_placed[i].widget == Widget(i ? 9 : 6) && std::fabs(g_placed[i].x - 632) < 0.01 && std::fabs(g_placed[i].y - 264.5) < 0.01);
  c = Ctx(kData);
  sub_8240D1C8(c, g_m->base());
  for (u32 i = 0; i < 12; ++i) CHECK((g_m->R8(Widget(i) + 14) == 0) == (i == 5 || i == 8));
  for (const auto& [row, game] : {std::pair{0u, 0u}, {1u, 1u}, {2u, 1u}, {u32(-1), u32(-1)}}) {
    c = Ctx(kData, row);
    sub_8240D620(c, g_m->base());
    CHECK(g_row == game);
  }
}

void Pressed() {
  g_m->W32(kData + 48, kHand), g_m->W32(kHand, kHandRec), g_m->W32(kData + 68, kPage), g_m->W32(kData + 60, 0);
  // up and down between the two, round both ways, the row that is gone never stood on
  for (const bool up : {true, false}) {
    Update(0, up, !up);
    CHECK(Cursor() == 2 && g_row == 1);
    Update(0, up, !up);
    CHECK(Cursor() == 0 && g_row == 0);
  }
  g_sounds.clear();
  Update(0);
  CHECK(Cursor() == 0 && g_row == 99 && g_sounds.empty());
  // A: the pages as before; B: back to Multiplayer
  for (const auto& [row, page] : {std::pair{0u, 5u}, {2u, 7u}}) {
    g_m->W32(kData + 60, row), g_m->W8(kData + 66, 0);
    Update(13);
    CHECK(g_m->R32(kPage + 136) == page && g_m->R8(kData + 66) == 1 && Cursor() == row);
  }
  g_m->W8(kData + 66, 0);
  Update(14);
  CHECK(g_m->R32(kPage + 136) == 2 && g_m->R8(kPage + 153) == 1);
}

}  // namespace

int main() {
  gen_harness::GuestMem mem;
  g_m = &mem;
  mem.Map(kPage, 0x10000), mem.Map(kStack, kStackSize), mem.Map(0x82000000, 0xA00000);
  gen_harness::g_resolve = [](u32 guest) -> PPCFunc* { return guest == kPlaceFn ? &FakePlace : nullptr; };
  Texts(), Widgets(), Pressed();
  std::printf(g_failures ? "test_match_page: %d FAILED\n" : "test_match_page: ok\n", g_failures);
  return g_failures ? 1 : 0;
}
