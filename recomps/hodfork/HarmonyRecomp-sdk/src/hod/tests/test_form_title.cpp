// openhod: the chapter's title on Host Lobby's form (ports/form_title.h): how a title is laid in one line or two, and the page: made,
// drawn, stepped to another chapter, without a title, hidden in Survival, two pages at once, ended.
#include "gen_harness.h"

#include <cstring>
#include <map>
#include <string>
#include <vector>

#include "../ports/form_title.h"
#include "../ports/looks_label.h"
#include "../survivalarena.h"

namespace ft = hod::formtitle;
using ft::Lay;
using ft::Lines;

namespace {

constexpr u32 kPage = 0x40010000, kData = 0x40011000, kPage2 = 0x40012000, kData2 = 0x40013000, kRoom = 0x40014000, kHeap = 0x40020000;
constexpr u32 kMgr = 0x40030000, kList = 0x40030400, kEntries = 0x40031000, kTitles = 0x40032000, kStack = 0x40100000, kStackSize = 0x10000;
constexpr u32 kGame = 0x82933588, kVtable = 0x40034000, kPlaceFn = 0x82370000, kColourFn = 0x82370004, kTextFn = 0x82370008;

int g_failures = 0;
#define CHECK(x) ((x) ? void() : (++g_failures, void(std::printf("FAIL line %d: %s\n", __LINE__, #x))))

gen_harness::GuestMem* g_m = nullptr;
u32 g_next = kHeap;
bool g_any = false;
std::map<u32, std::string> g_text;  // by a widget's text object
int g_sets = 0, g_ended = 0;
std::vector<u32> g_released;

u32 Alloc(u32 n) {
  const u32 at = g_next;
  g_next += (n + 15) & ~15u;
  return at;
}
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
std::string Str(u32 at) { return reinterpret_cast<const char*>(g_m->At(at)); }
u32 Record(u32 w) { return g_m->R32(g_m->R32(g_m->R32(w + 16)) + 4); }
u32 Object(u32 w) { return g_m->R32(g_m->R32(w + 16)); }
u32 NewWidget() {  // +16 -> +0 -> its text object, whose +4 is the record
  const u32 w = Alloc(32), p = Alloc(16), o = Alloc(16), r = Alloc(160);
  g_m->W32(w, kVtable), g_m->W32(w + 16, p), g_m->W32(p, o), g_m->W32(o, kVtable), g_m->W32(o + 4, r);
  return w;
}

}  // namespace

#define FAKE(name) extern "C" REX_FUNC(name)
FAKE(FakePlace) { WF(Record(ctx.r3.u32) + 48, float(ctx.f1.f64)), WF(Record(ctx.r3.u32) + 52, float(ctx.f2.f64)); }
FAKE(FakeColour) {}
FAKE(FakeText) { ++g_sets, g_text[ctx.r3.u32] = Str(ctx.r4.u32); }
FAKE(sub_82370628) {
  const std::string text = Str(ctx.r3.u32);
  CHECK(ctx.r4.u32 == 1);
  const u32 w = NewWidget();
  g_text[Object(w)] = text, ctx.r3.u64 = w;
}
FAKE(sub_82370798) { g_released.push_back(ctx.r3.u32); }
FAKE(sub_823DC5C0) { ctx.f1.f64 = 1; }
#define UNUSED(n) FAKE(n) { CHECK(false); }
UNUSED(sub_825FC4B0) UNUSED(sub_823DC188) UNUSED(sub_823DC740) UNUSED(sub_823DC8B8) UNUSED(sub_823DC940) UNUSED(sub_823DC9A0) UNUSED(sub_823DC270)
UNUSED(sub_823DC490) UNUSED(sub_823DC528) UNUSED(sub_82223348) UNUSED(sub_82445228) UNUSED(sub_82400CF0)
FAKE(__imp__sub_824031D8) { ctx.r3.u64 = ctx.r3.u32; }
FAKE(__imp__sub_824032C0) { CHECK(ctx.r4.u32 == 1), ++g_ended; }
FAKE(sub_824031D8);
FAKE(sub_824032C0);

namespace rex::ppc {
PPCFunc* ResolveFunction(uint32_t guest) { return guest == kPlaceFn ? &FakePlace : guest == kColourFn ? &FakeColour : guest == kTextFn ? &FakeText : nullptr; }
}  // namespace rex::ppc
namespace hod::chars::looks::picker {
int GlyphWidthIn(PPCContext&, uint8_t*, uint32_t font, uint32_t code) { return CHECK(font == 1), code == ' ' || code == 0x2603 ? -1 : 10; }
}  // namespace hod::chars::looks::picker
namespace hod::survivalarena {
bool Any(uint8_t*) { return g_any; }
}  // namespace hod::survivalarena

namespace {

void Layout() {
  const auto w = [](uint32_t c) { return c == 0x2603 ? -1 : c == ' ' ? 5 : 10; };
  CHECK((Lay("Ruins", w, 100) == Lines{"Ruins", "", 1}) && (Lay("", w, 100) == Lines{}) && (Lay(" \n ", w, 100) == Lines{}));
  CHECK((Lay("Two\nwords", w, 100) == Lines{"Two words", "", 1}));                      // (room for one line)
  CHECK((Lay("Two\nwords here", w, 100) == Lines{"Two", "words here", 1}));             // the title's own break
  CHECK((Lay("One two three four", w, 100) == Lines{"One two", "three four", 1}));      // else where they come out most alike
  CHECK((Lay("One\ntwo three four", w, 100) == Lines{"One two", "three four", 1}));     // (its own break is too wide)
  CHECK((Lay("\xE2\x98\x83Snow \xE2\x98\x83", w, 100) == Lines{"Snow", "", 1}) && (Lay("\xE2\x98\x83", w, 100) == Lines{}));  // no such letter
  const Lines narrow = Lay("Abcdefghijkl", w, 100);
  CHECK(narrow.first == "Abcdefghijkl" && narrow.second.empty() && std::abs(narrow.narrow - 100.0f / 120) < 0.001f);
  const Lines cut = Lay("Abcdefghijklmnopqrstuvwxyz abcdefghijklmnopqrstuvwxyz", w, 100);
  CHECK(cut.narrow == ft::kNarrowest && cut.first == "Abcdefghijk..." && cut.second == "abcdefghijk...");
  // Japanese: no spaces, broken between two letters
  const Lines ja = Lay("\xE6\x82\xAA\xE9\xAD\x94\xE5\x9F\x8E\xE3\x81\xAE\xE5\xBA\xAD\xE5\x9C\x92", w, 40);
  CHECK(ja.first == "\xE6\x82\xAA\xE9\xAD\x94\xE5\x9F\x8E" && ja.second == "\xE3\x81\xAE\xE5\xBA\xAD\xE5\x9C\x92" && ja.narrow == 1);
}

void MakePage(u32 page, u32 data, float y) {
  g_m->W32(page + 156, data), g_m->W8(data + 132, 1);
  const u32 value = NewWidget();
  g_m->W32(data + 4 * 19, value), WF(Record(value) + 48, 1000), WF(Record(value) + 52, y);
  PPCContext c = gen_harness::NewContext(kStack + kStackSize - 0x400);
  c.r3.u64 = page;
  sub_824031D8(c, g_m->base());
  CHECK(c.r3.u32 == page);
}
void DrawAt(u32 data, u32 row) {
  g_m->W32(data + 152, row);
  PPCContext c = gen_harness::NewContext(kStack + kStackSize - 0x400);
  ft::Draw(c, g_m->base(), data);
}
void End(u32 page) {
  PPCContext c = gen_harness::NewContext(kStack + kStackSize - 0x400);
  c.r3.u64 = page, c.r4.u64 = 1;
  sub_824032C0(c, g_m->base());
}

void Page() {
  const char* titles[] = {"Come, Sweet Hour\nof Death", "A level with a very long name that needs its two lines", nullptr, ""};
  g_m->W32(hod::survivalarena::kStageManager, kMgr);
  g_m->W32(kMgr + hod::survivalarena::kOffList, kList), g_m->W32(kMgr + hod::survivalarena::kOffListEnd, kList + 16);
  for (u32 i = 0; i < 4; ++i) {
    g_m->W32(kList + 4 * i, kEntries + 64 * i);
    if (!titles[i]) continue;
    std::memcpy(g_m->At(kTitles + 256 * i), titles[i], std::strlen(titles[i]) + 1);
    g_m->W32(kEntries + 64 * i + 12, kTitles + 256 * i);
  }
  g_m->W8(kRoom + 4, 1);
  const u32 before = g_next;
  MakePage(kPage, kData, 356);
  (void)before;
  std::vector<u32> ours;
  for (const auto& [o, t] : g_text) ours.push_back(o);
  CHECK(ours.size() == 2);
  if (ours.size() != 2) return;
  const auto text = [&](int i) { return g_text[ours[size_t(i)]]; };
  const u32 r0 = g_m->R32(ours[0] + 4), r1 = g_m->R32(ours[1] + 4);
  CHECK(RF(r0 + 48) == 1000 && std::abs(RF(r0 + 52) - (356 + 52 * 0.5f)) < 0.01f && std::abs(RF(r1 + 52) - (356 + 94 * 0.5f)) < 0.01f);
  DrawAt(kData, 0);
  CHECK(text(0) == "Come, Sweet Hour of Death" && text(1).empty() && g_sets == 2 && RF(r0 + 60) == 0.75f);
  DrawAt(kData, 0);
  CHECK(g_sets == 2);  // (only when the chapter changes)
  DrawAt(kData, 1);
  CHECK(text(0) == "A level with a very long" && text(1) == "name that needs its two lines" && g_sets == 4);
  for (const u32 none : {2u, 3u, 9u}) DrawAt(kData, none), CHECK(text(0).empty() && text(1).empty());
  DrawAt(kData, 0);
  // Survival: with the row Chapter only
  g_m->W8(kRoom + 4, 0);
  const int sets = g_sets;
  DrawAt(kData, 1);
  CHECK(g_sets == sets);
  g_any = true;
  DrawAt(kData, 1);
  CHECK(g_sets == sets + 2);
  // the next page is made before this one has ended: each has its own
  MakePage(kPage2, kData2, 300);
  CHECK(g_text.size() == 4 && g_released.empty());
  End(kPage);
  CHECK(g_released.size() == 2 && g_ended == 1);
  DrawAt(kData, 0);
  CHECK(g_sets == sets + 2);
  DrawAt(kData2, 0);
  CHECK(g_sets == sets + 4);
  End(kPage2), End(kPage2);
  CHECK(g_released.size() == 4 && g_ended == 3);
}

}  // namespace

int main() {
  gen_harness::GuestMem mem;
  g_m = &mem;
  mem.Map(kPage, 0x30000), mem.Map(kStack, kStackSize), mem.Map(0x82000000, 0xA00000);
  mem.W32(kGame + 19228, kRoom), mem.W32(0x8291D8F8, 1);
  WF(0x821DB770, 0.5f), WF(0x821CBA90, 24), WF(0x828FAD70 + 8 * 19, 1.5f), WF(0x828FAD70 + 8 * 19 + 4, 1.5f);
  mem.W32(0x821D17A8 + 4 * 19, 1), mem.W32(0x821D1808 + 4 * 19, 1);
  mem.W32(kVtable, kPlaceFn), mem.W32(kVtable + 8, kTextFn), mem.W32(kVtable + 12, kColourFn);
  Layout(), Page();
  std::printf(g_failures ? "test_form_title: %d FAILED\n" : "test_form_title: ok\n", g_failures);
  return g_failures ? 1 : 0;
}
