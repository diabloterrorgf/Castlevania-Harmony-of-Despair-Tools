// openhod: Host Lobby's form without Private Slots and Country (ports/host_form.h): the page's own functions (their ports out of
// chapters_gen.cpp) on a fake page: the cursor over the rows that are left, their widgets, arrows and hand, and that a private place or a
// country left over from before counts for nothing when the lobby is opened.
#include "gen_harness.h"

#include <cmath>
#include <cstring>
#include <vector>

#include "../chars/current.h"
#include "../ports/form_title.h"
#include "../ports/host_form.h"
#include "../ports/port_common.h"
#include "../survivalarena.h"

namespace hf = hod::hostform;

namespace {

constexpr u32 kPage = 0x40010000, kData = 0x40011000, kWidgets = 0x40012000, kTexts = 0x40013000, kArrows = 0x40015000;
constexpr u32 kHand = 0x40016000, kHandRec = 0x40016100, kVtable = 0x40016200, kRoom = 0x40018000, kPlaceFn = 0x82370000;
constexpr u32 kStack = 0x40100000, kStackSize = 0x10000, kGame = 0x82933588, kPlaces = 0x828FACB0, kScale = 0x821DB770;

int g_failures = 0;
#define CHECK(x) ((x) ? void() : (++g_failures, void(std::printf("FAIL line %d: %s\n", __LINE__, #x))))

gen_harness::GuestMem* g_m = nullptr;
u32 g_pressed = 0, g_row = 99;
bool g_up = false, g_down = false, g_any = false;
std::vector<u32> g_arrows;  // the arrows drawn
struct Placed {
  u32 widget;
  double y;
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
u32 Widget(u32 i) { return kWidgets + 32 * i; }
PPCContext Ctx(u32 r3, u32 r4 = 0) {
  PPCContext c = gen_harness::NewContext(kStack + kStackSize - 0x400);
  c.r3.u64 = r3, c.r4.s64 = i32(r4);
  return c;
}

}  // namespace

namespace hod::survivalarena {
bool Any(uint8_t*) { return g_any; }
bool Chose(uint8_t*, uint32_t) { return false; }
uint32_t FormNumber(uint8_t*, uint32_t, uint32_t number) { return number; }
}  // namespace hod::survivalarena

namespace hod::formtitle {
void Draw(PPCContext&, uint8_t*, uint32_t data) { CHECK(data == kData); }  // (test_form_title.cpp)
}  // namespace hod::formtitle

#define FAKE(name) extern "C" REX_FUNC(name)
FAKE(__savegprlr_21) {} FAKE(__restgprlr_21) {} FAKE(__savegprlr_25) {} FAKE(__restgprlr_25) {} FAKE(__savegprlr_27) {} FAKE(__restgprlr_27) {}
FAKE(__savegprlr_28) {} FAKE(__restgprlr_28) {}
FAKE(sub_82223348) { ctx.r3.u64 = kGame; }
FAKE(sub_82445228) { ctx.r3.u64 = ctx.r3.u32 == g_pressed; }
FAKE(sub_824451B0) { ctx.r3.u64 = g_up; }
FAKE(sub_824452A0) { ctx.r3.u64 = g_up; }
FAKE(sub_823DC490) { ctx.r3.u64 = g_down; }
FAKE(sub_823DC528) { ctx.r3.u64 = g_down && ctx.r3.u32 == 2; }
FAKE(sub_823DC270) {}
FAKE(sub_823DCA50) {}
FAKE(sub_823DCBC0) {}
FAKE(sub_823DA0C8) {}
FAKE(sub_823DA2D0) {}
FAKE(sub_823DBAE8) { g_arrows.push_back(ctx.r3.u32); }
FAKE(sub_82592710) { ctx.r3.u64 = ctx.r3.u32 + 1; }
FAKE(sub_825926B0) { ctx.r3.u64 = ctx.r3.u32 - 1; }
FAKE(sub_822251E0) { ctx.r3.u64 = 1; }
FAKE(sub_82225238) { ctx.r3.u64 = 1; }
FAKE(sub_824043D8) { ctx.r3.u64 = 0; }
FAKE(sub_82404280) {}
FAKE(__imp__sub_82403D68) { ctx.r3.u64 = 0x99; }
FAKE(__imp__sub_82404110) { ctx.r3.u64 = 0x99; }
FAKE(__imp__sub_82403FE0) {
  g_row = ctx.r4.u32;
  if (g_row < 6) WF(kHandRec + 4, RF(kPlaces + 8 * hf::Label(g_row) + 4) - 19);
  ctx.r3.u64 = 0x99;
}
FAKE(sub_82403D68);
FAKE(sub_82404110);
FAKE(sub_82403FE0);
FAKE(FakePlace) { g_placed.push_back({ctx.r3.u32, ctx.f2.f64}); }

#include "form_rows_ports.inc"  // (chapters_gen.cpp's 82403560, 82403AF8 and 824033C8)

namespace {

u32 Cursor() { return g_m->R32(kData + 128); }
void Update(u32 button, bool up = false, bool down = false) {
  g_pressed = button, g_up = up, g_down = down, g_row = 99;
  PPCContext c = Ctx(kData);
  port_sub_82403560(c, g_m->base());
}

void Setup() {
  WF(kScale, 0.5f);
  for (u32 r = 0; r < 6; ++r) g_m->W32(0x821D18E8 + 4 * r, hf::Label(r) + 1);  // (the game's table of the red copies)
  g_m->W32(kVtable, kPlaceFn);
  for (u32 i = 0; i < 24; ++i) {
    g_m->W32(kData + 4 * i, Widget(i)), g_m->W32(Widget(i), kVtable);
    const u32 text = kTexts + 128 * i;
    g_m->W32(Widget(i) + 16, text), g_m->W32(text, text + 16), g_m->W32(text + 20, text + 32);
    // (as the game's table: 122 from row to row for labels, 124 for values)
    const float y = i < 5 || i > 21 ? 0.0f : (i - 5) % 3 == 2 ? 286.0f + 124 * ((i - 5) / 3) : 253.0f + 122 * ((i - 5) / 3);
    WF(kPlaces + 8 * i + 4, y), WF(text + 32 + 48, 600), WF(text + 32 + 52, y / 2 - 10);
  }
  g_m->W32(kData + 96, kHand), g_m->W32(kHand, kHandRec);
  for (u32 r = 0; r < 5; ++r) {
    const u32 pair = kArrows + 0x100 * r;
    g_m->W32(kData + 100 + 4 * r, pair);
    for (u32 s = 0; s < 2; ++s) g_m->W32(pair + 4 * s, pair + 16 + 16 * s), g_m->W32(pair + 16 + 16 * s, pair + 64 + 32 * s), WF(pair + 64 + 32 * s + 4, 258.0f + 124 * r);
  }
  g_m->W32(kData + 160, kPage), g_m->W8(kData + 132, 1);
}

void Places() {
  PPCContext c = Ctx(kData);
  sub_82403D68(c, g_m->base());
  CHECK(g_placed.size() == 6);
  for (const auto& p : g_placed) {
    const u32 i = (p.widget - kWidgets) / 32;
    CHECK(i >= 14 && i <= 19 && std::fabs(p.y - (RF(kPlaces + 8 * (i - 6) + 4) / 2 - 10)) < 0.01);  // (as if it had been made there)
  }
  c = Ctx(kData);
  sub_82404110(c, g_m->base());
  for (u32 r = 3; r < 5; ++r)
    for (u32 s = 0; s < 2; ++s) CHECK(RF(kArrows + 0x100 * r + 64 + 32 * s + 4) == 258.0f + 124 * (r - 2));
  CHECK(RF(kArrows + 64 + 4) == 258.0f);
  for (u32 r = 0; r < 6; ++r) {
    c = Ctx(kData, r);
    sub_82403FE0(c, g_m->base());
    CHECK(g_row == r && RF(kHandRec + 4) == RF(kPlaces + 8 * hf::Label(hf::Raised(r) ? r - 2 : r) + 4) - 19);  // (the row's own help line)
  }
}

void Draw(bool coop, bool level, std::vector<u32> rows) {
  g_m->W8(kRoom + 4, coop), g_any = level, g_arrows.clear();
  g_m->W32(kData + 128, 3);
  PPCContext c = Ctx(kData);
  port_sub_82403AF8(c, g_m->base());
  const bool chapter = coop || level;
  for (u32 i = 0; i < 24; ++i) {
    const u32 row = i < 5 || i > 21 ? 99 : (i - 5) / 3;
    const bool copy = row != 99 && (i - 5) % 3 == 1;
    CHECK((g_m->R8(Widget(i) + 14) != 0) == (row == 99 ? true : row == 1 || row == 2 ? false : copy ? row == 3 : row != 4 || chapter));
  }
  std::vector<u32> want;
  for (const u32 r : rows) want.push_back(kArrows + 0x100 * r);
  CHECK(g_arrows == want);
}

void Steps() {
  for (const bool coop : {true, false}) {
    g_m->W8(kRoom + 4, coop), g_any = false;
    const std::vector<u32> down = coop ? std::vector<u32>{3, 4, 5, 0} : std::vector<u32>{3, 5, 0};
    g_m->W32(kData + 128, 0);
    for (const u32 to : down) Update(0, false, true), CHECK(Cursor() == to && g_row == to);
    for (size_t i = down.size() - 1; i-- > 0;) Update(0, true), CHECK(Cursor() == down[i]);
    Update(0, true);
    CHECK(Cursor() == 0);
  }
  Update(0);
  CHECK(Cursor() == 0 && g_row == 99);
}

void Settings() {
  // a form made where the last lobby had 5 places, 3 of them private, and players of one's own country only
  g_m->W8(kRoom + 4, 1), g_m->W32(kRoom + 212, 5), g_m->W32(kRoom + 216, 2), g_m->W32(kRoom + 220, 3), g_m->W8(kRoom + 2354, 0);
  g_m->W8(kRoom + 2353, 1), g_m->W8(kRoom + 2356, 2), g_m->W32(kRoom, 0);
  PPCContext c = Ctx(kData, kPage);
  port_sub_824033C8(c, g_m->base());
  CHECK(g_m->R32(kData + 136) == 3 && g_m->R32(kData + 140) == 0 && g_m->R32(kData + 144) == 1);
  Setup();
  g_m->W32(kData + 128, 5);
  Update(13);
  CHECK(g_m->R32(kPage + 136) == 11 && g_m->R32(kRoom + 212) == 5 && g_m->R32(kRoom + 216) == 5 && g_m->R32(kRoom + 220) == 0);
  CHECK(g_m->R8(kRoom + 2354) == 1 && g_m->R8(kRoom + 2353) == 1);
}

}  // namespace

int main() {
  gen_harness::GuestMem mem;
  g_m = &mem;
  mem.Map(0, 0x1000);  // (the pictures of the page, which the game keeps: none here)
  mem.Map(kPage, 0x10000), mem.Map(kStack, kStackSize), mem.Map(0x82000000, 0xA00000);
  mem.W32(kGame + 19228, kRoom), mem.W32(kGame + 4, 0);
  gen_harness::g_resolve = [](u32 guest) -> PPCFunc* { return guest == kPlaceFn ? &FakePlace : nullptr; };
  Setup(), Places(), Draw(true, false, {0, 3, 4}), Draw(false, false, {0, 3}), Draw(false, true, {0, 3, 4}), Steps(), Settings();
  std::printf(g_failures ? "test_host_form: %d FAILED\n" : "test_host_form: ok\n", g_failures);
  return g_failures ? 1 : 0;
}
