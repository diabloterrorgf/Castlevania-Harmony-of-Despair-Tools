// openhod: 300 mod weapon categories in the equipment menu, on a fake guest memory (T-recomp-fork-nolimit-weapon-categories;
// src/hod/items/wcat_page.h). The page popup's choice (sub_823EB730) and the page's opening (sub_823EF520) are the ports'
// own code (extract_ports.py), the row build's end is wcat_game.cpp's; the game's part of the row build is modelled.
// Every page can be chosen and stays while the menu is open, also after the row changed; the save's byte holds a page
// that fits, else 0, never another page; the next opening, a save read again, mods off and on, an old save's byte.
#include "gen_harness.h"

#include <string>
#include <vector>

#include "../chars/rowblocks.h"
#include "../items/items.h"
#include "../items/wcat.h"
#include "../items/wcat_page.h"

namespace ch = hod::chars;
namespace w = hod::items::wcat;
using gen_harness::GuestMem;
using gen_harness::NewContext;

namespace hod::items::wcat {
void AfterRowBuild(PPCContext& ctx, uint8_t* base, uint32_t menu);
}

namespace {
#define CHECK(c) EXPECT(c, "%s", #c)

constexpr u32 kTypes[17] = {0, 1, 41, 51, 551, 1551, 1651, 1851, 1861, 2061, 2161, 2211, 2221, 2321, 7321, 8321, 8331};
constexpr u32 kRowSlot = 0x821D3C80, kMenu = 0x40000000, kPages = 0x40010000, kList = 0x40020000, kCopy = 0x40030000;
constexpr u32 kStack = 0x70000000, kBytes = ch::kSaveModel + 9528;
constexpr u32 kCats = 300;
int g_button = 0;  // the button pressed (13 A, 14 B)

u32 IdAt(u32 k) { return 0x10000 + (3u << 20) + k; }
}  // namespace

extern "C" {
REX_FUNC(__savegprlr_27) {
  for (int i = 0; i < 5; ++i) REX_STACK_STORE_U64(ctx.r1.u32 - 48 + 8 * i, (&ctx.r27)[i].u64);
}
REX_FUNC(__restgprlr_27) {
  for (int i = 0; i < 5; ++i) (&ctx.r27)[i].u64 = REX_STACK_LOAD_U64(ctx.r1.u32 - 48 + 8 * i);
}
REX_FUNC(sub_82223348) { ctx.r3.u64 = ch::kGameData; }
REX_FUNC(sub_82445228) { ctx.r3.u64 = ctx.r3.s32 == g_button; }
REX_FUNC(sub_823EC158) {  // push
  const u32 v = ctx.r3.u32, end = REX_LOAD_U32(v + 8);
  REX_STORE_U32(end, REX_LOAD_U32(ctx.r4.u32));
  REX_STORE_U32(v + 8, end + 4);
}
REX_FUNC(sub_823EB2E0) {  // apply: a page past the bound is page 0
  const u32 p = REX_LOAD_U32(ctx.r3.u32 + 484);
  if (w::PageBound(p) >= 21) REX_STORE_U32(ctx.r3.u32 + 484, 0);
}
REX_FUNC(sub_823E0D30) { ctx.r3.u64 = 0; }  // (no stock page has a weapon here)
#define NOTHING(n) \
  REX_FUNC(n) { ctx.r3.u64 = 0; }
NOTHING(sub_8246C700) NOTHING(sub_823DC188) NOTHING(sub_823EA728) NOTHING(sub_823EA0C8) NOTHING(sub_823DC270)
NOTHING(sub_824451B0) NOTHING(sub_824452A0) NOTHING(sub_823EBB80) NOTHING(sub_823DC490) NOTHING(sub_823DC528)
NOTHING(sub_823DC3F8) NOTHING(__imp__sub_823E0A98) NOTHING(__imp__sub_823E0B50)
#undef NOTHING
REX_FUNC(sub_823EF520);
}
#include "wcat_menu_ports.inc"
extern "C" REX_FUNC(openhod_wide_sub_823EF520) { port_sub_823EF520(ctx, base); }

namespace {
struct Menu {
  GuestMem mem;
  PPCContext ctx{};
  Menu() {
    mem.Map(0x821D0000, 0x10000);
    mem.Map(ch::kGameData & ~0xFFFFu, 0x20000);
    mem.Map(0x8291D000, 0x1000);
    mem.Map(kMenu, 0x40000);
    mem.Map(kStack, 0x10000);
    for (u32 k = 0; k < 17; ++k) mem.W32(hod::items::kTypeTable + 4 * k, kTypes[k]);
    for (u32 r = 0; r < 15; ++r) mem.W32(kRowSlot + 4 * r, r);
    mem.W32(kMenu + 288, kCopy);
    Character(1);
  }
  void Character(u32 c) { ch::SetCurrentId(mem.base(), ch::kGameData, c); }
  void Fresh() {
    ctx = PPCContext{};
    ctx.r1.u64 = kStack + 0x8000;
  }
  u8 Byte(u32 c, u32 slot) const { return mem.R8(kBytes + (c - 1) * 15 + slot); }
  u32 Page() const { return mem.R32(kMenu + 484); }
  // The equipment page is opened: the game's copy of the bytes, then the first row.
  void Open() {
    Fresh();
    ctx.r3.u64 = kMenu;
    sub_823EF520(ctx, mem.base());
    Row(0);
  }
  // sub_823EAC40: the pages All and Other, the page the byte names when it is one of them, then OpenHoD's part.
  void Row(u32 row) {
    Fresh();
    mem.W32(kMenu + 348, row);
    mem.W32(kMenu + 424, kList);
    mem.W32(kMenu + 428, kList + 4 * weapons);
    for (u32 k = 0; k < weapons; ++k) mem.W32(kList + 4 * k, IdAt(k));
    mem.W32(kPages, 0);
    mem.W32(kPages + 4, 1);
    mem.W32(kMenu + 500, kPages);
    mem.W32(kMenu + 504, kPages + 8);
    const u32 c = ch::CurrentId(mem.base(), ch::kGameData);
    mem.W32(kMenu + 484, Byte(c, row) == 1 ? 1 : 0);
    w::AfterRowBuild(ctx, mem.base(), kMenu);
  }
  // The popup is open with the hand on `page`; A. False: the page isn't in the list.
  bool Choose(u32 page) {
    const u32 n = (mem.R32(kMenu + 504) - kPages) / 4;
    for (u32 i = 0; i < n; ++i) {
      if (mem.R32(kPages + 4 * i) != page) continue;
      Fresh();
      mem.W32(kMenu + 488, n);
      mem.W32(kMenu + 476, i);
      mem.W8(kMenu + 472, 1);
      g_button = 13;
      ctx.r3.u64 = kMenu;
      port_sub_823EB730(ctx, mem.base());
      g_button = 0;
      return mem.R8(kMenu + 472) == 0;
    }
    return false;
  }
  u32 weapons = kCats;
};

void Declare(u32 n) {
  w::Data d;
  for (u32 k = 0; k < n; ++k) {
    d.categories.push_back("Kind " + std::to_string(k));
    d.items.emplace_back(IdAt(k), int32_t(w::kModCategoryBase + k));
  }
  w::Set(d);
}

// The save's 240 page bytes, as the file has them.
std::vector<u8> Save(const Menu& m) { return {m.mem.At(kBytes), m.mem.At(kBytes) + 240}; }
void Load(Menu& m, const std::vector<u8>& s) { std::memcpy(m.mem.At(kBytes), s.data(), s.size()); }
}  // namespace

int main() {
  Declare(kCats);
  Menu m;
  m.Open();
  CHECK(m.Page() == 0);
  CHECK((m.mem.R32(kMenu + 504) - kPages) / 4 == 2 + kCats && m.mem.R32(kMenu + 488) == 2 + kCats);
  int bad = 0;
  for (u32 k = 0; k < kCats; ++k) {
    const u32 page = 32 + k;
    bad += !m.Choose(page) || m.Page() != page;                      // the page is open
    bad += m.Byte(1, 0) != (page < 256 ? page : 0);                  // never a cut-off number
    m.Row(1);
    bad += m.Page() != 0;                                            // the other hand has its own
    m.Row(0);
    bad += m.Page() != page;                                         // and back
  }
  CHECK(bad == 0);
  // the menu opened again, and a save read by a fresh game: a page that fits is remembered, one past it is the first
  for (u32 page : {40u, 255u, 256u, 296u, 331u}) {
    CHECK(m.Choose(page));
    const std::vector<u8> save = Save(m);
    const u32 want = page < 256 ? page : 0;
    m.Open();
    CHECK(m.Page() == want);
    w::ForgetOpenPages();
    Menu next;
    Load(next, save);
    next.Open();
    CHECK(next.Page() == want);
  }
  // a stock choice after one past the byte, and the byte of another character
  CHECK(m.Choose(300) && m.Choose(1) && m.Byte(1, 0) == 1);
  m.Row(0);
  CHECK(m.Page() == 1);
  CHECK(m.Choose(300) && m.Choose(0));
  m.Row(0);
  CHECK(m.Page() == 0);
  CHECK(m.Choose(300));
  m.Character(2);
  m.Row(0);
  CHECK(m.Page() == 0);
  m.Character(1);
  // the mods off: the first page, the save's byte untouched; on again: remembered as before
  CHECK(m.Choose(40));
  Declare(0);
  m.weapons = 0;
  m.Open();
  CHECK(m.Page() == 0 && m.Byte(1, 0) == 40);
  Declare(kCats);
  m.weapons = kCats;
  m.Open();
  CHECK(m.Page() == 40);
  // B leaves the page and the byte
  m.mem.W8(kMenu + 472, 1);
  m.mem.W32(kMenu + 476, 200);
  g_button = 14;
  m.Fresh();
  m.ctx.r3.u64 = kMenu;
  port_sub_823EB730(m.ctx, m.mem.base());
  CHECK(m.mem.R8(kMenu + 472) == 0 && m.Page() == 40 && m.Byte(1, 0) == 40);
  std::printf(g_fail ? "test_wcat_menu: %d FAILED\n" : "test_wcat_menu: ok\n", g_fail);
  return g_fail ? 1 : 0;
}
