// OpenHoD: weapon category pages in the running game (wcat_game.h).
//
// [code] menus_re_findings.md §2.2, §5: the equipment page (r3 of sub_823EAC40): +348 the row (slot =
// 0x821D3C80[row]), +420 the row's list (a vector: +4 begin, +8 end; sub_823E0D30's r4), +484 the current page id,
// +488 the page count, +473 u8 "more than one page" (X opens the popup), +496 the page vector (+4 begin, +8 end; push
// sub_823EC158(vector, &page)). The selected page per slot is the save model's byte +9528 + (c - 1) * 15 + slot (wcat_page.h). The
// build ends with sub_823EB2E0(page, 0), which applies +484.
//
// Nothing of the game is rewritten: the pages are the page's own data, pushed and applied through its own functions.
#include "wcat_game.h"

#include <algorithm>
#include <cstring>
#include <set>
#include <string>
#include <vector>

#include <rex/logging/log_category.h>
#include <rex/ppc/context.h>
#ifndef REX_HOOK_RAW  // (the port fuzzer names the hooks itself: port_fuzz.h)
#include <rex/ppc/hook.h>
#endif
#include <rex/ppc/recompiled_code.h>

#include "../chars/chars.h"
#include "../ports/guest_ui.h"
#include "items.h"
#include "wcat.h"
#include "wcat_page.h"

extern "C" REX_FUNC(sub_8246C700);  // weapon index -> category (param table 150, row +4)
extern "C" REX_FUNC(sub_823E0D30);  // (page, list) -> u8: the list holds a weapon of the page's category
extern "C" REX_FUNC(sub_823EC158);  // (vector, &u32): push
extern "C" REX_FUNC(sub_823EB2E0);  // (page, u8 jump): apply the current page
extern "C" REX_FUNC(openhod_wide_sub_823EF520);  // (its row port: chars_wide_gen.cpp)
REX_EXTERN(__imp__sub_823E0A98);
REX_EXTERN(__imp__sub_823E0B50);

namespace hod::items::wcat {
namespace {

using gui::L32;
using gui::L8;
using gui::S32;
using gui::S8;

constexpr uint32_t kRowSlot = 0x821D3C80;  // u32[15]: row -> slot
constexpr uint32_t kMenuRow = 348;
constexpr uint32_t kMenuList = 420;
constexpr uint32_t kMenuPage = 484;
constexpr uint32_t kMenuPageCount = 488;
constexpr uint32_t kMenuPages = 496;
constexpr uint32_t kMenuMultiPage = 473;
constexpr uint32_t kOwnerModel = 4120;
constexpr uint32_t kModelPageByte = 9528;
constexpr uint32_t kTextCategoryPrefix = 0x1001AE;  // sub_823E0B50: a category page's name = this text + the category's

}  // namespace

void MenuCategoryCall(PPCContext& ctx, uint8_t* base) {
  if (Any()) {
    uint32_t t[17];
    for (uint32_t k = 0; k < 17; ++k) t[k] = L32(base, kTypeTable + 4 * k);
    uint32_t id = 0;
    if (IdOf(t, 3, ctx.r3.u32, &id)) {
      const int32_t c = MenuCategory(id);
      if (c != kNone) {
        ctx.r3.u64 = static_cast<uint32_t>(c);
        return;
      }
    }
  }
  sub_8246C700(ctx, base);
}

void AfterRowBuild(PPCContext& ctx, uint8_t* base, uint32_t menu) {
  if (!menu || !Any()) return;
  const uint32_t row = L32(base, menu + kMenuRow);
  if (row >= 2) return;
  const uint32_t owner = gui::Call(ctx, base, sub_82223348);
  if (!owner) return;
  const uint32_t c = chars::CurrentId(base, owner);  // (wide: chars/current.h)
  if (!c) return;  // (the game's gate @823EB034)
  ids::Uuid uuid;
  const bool paged = chars::Bound(base, c, 0) < 16 && chars::Global().UuidOfRun(c, &uuid) && Paged(uuid);
  const std::vector<uint32_t> pages = ExtraPages(row, c <= 2, paged);
  if (pages.empty()) return;
  // (a mod page's weapons are declared ones: found in one walk; sub_823E0D30 walks the list once per page)
  std::vector<uint32_t> ids;
  for (uint32_t a = L32(base, menu + kMenuList + 4), end = L32(base, menu + kMenuList + 8); a < end; a += 4)
    ids.push_back(L32(base, a));
  const std::set<uint32_t> listed = ModPagesOf(ids);
  std::vector<uint32_t> added;
  {
    gui::StackRoom room(ctx, base, 16);
    for (uint32_t p : pages) {
      if (IsModPage(p) ? !listed.count(p) : !(gui::Call(ctx, base, sub_823E0D30, p, menu + kMenuList) & 0xFF)) continue;
      S32(base, room.at(), p);
      gui::Call(ctx, base, sub_823EC158, menu + kMenuPages, room.at());
      added.push_back(p);
    }
  }
  if (added.empty()) return;
  std::string list;
  for (uint32_t p : added) list += (list.empty() ? "" : ",") + std::to_string(p);
  REXLOG_INFO("openhod: weapon categories: character {} row {}: page(s) {} added", c, row, list);
  const uint32_t count = (L32(base, menu + kMenuPages + 8) - L32(base, menu + kMenuPages + 4)) / 4;
  S32(base, menu + kMenuPageCount, count);
  S8(base, menu + kMenuMultiPage, count > 1 ? 1 : 0);
  // the saved page (the game looked for it among its own pages only, @823EB0D0)
  const uint32_t slot = L32(base, kRowSlot + 4 * row);
  const uint32_t at = owner + kOwnerModel + kModelPageByte + (c - 1) * 15 + slot;
  const uint32_t saved = PageOf(at, L8(base, chars::RowEA(base, at, chars::kRowMenu)));
  for (uint32_t p : added) {
    if (p != saved) continue;
    S32(base, menu + kMenuPage, p);
    gui::Call(ctx, base, sub_823EB2E0, menu, 0);
    REXLOG_INFO("openhod: weapon categories: saved page {} selected", p);
    break;
  }
}

}  // namespace hod::items::wcat

// The equipment page is opened (it keeps a copy of the equipment and the page bytes, for "has anything changed"): the
// pages kept past the bytes are the last opening's.
REX_HOOK_RAW(sub_823EF520) {
  hod::items::wcat::ForgetOpenPages();
  openhod_wide_sub_823EF520(ctx, base);
}

// Page -> category: a mod page's category, else the game's table.
REX_HOOK_RAW(sub_823E0A98) {
  if (hod::items::wcat::IsModPage(ctx.r3.u32)) {
    ctx.r3.u64 = hod::items::wcat::PageCategory(ctx.r3.u32);
    return;
  }
  __imp__sub_823E0A98(ctx, base);
}

// A page's name into r3's 256-byte buffer: a mod page's is the category prefix's text and the category's name, as the
// game builds a stock category page's (@823E0CB0-823E0D08); every other page the game's.
REX_HOOK_RAW(sub_823E0B50) {
  const std::string* name = hod::items::wcat::ModPageName(ctx.r4.u32);
  if (!name) {
    __imp__sub_823E0B50(ctx, base);
    return;
  }
  const uint32_t buf = ctx.r3.u32;
  hod::gui::Call(ctx, base, sub_823DC188, buf, 256, hod::items::wcat::kTextCategoryPrefix);
  char* t = reinterpret_cast<char*>(base + buf);
  const size_t n = strnlen(t, 255);
  const size_t m = std::min(name->size(), static_cast<size_t>(255 - n));
  std::memcpy(t + n, name->data(), m);
  t[n + m] = 0;
}
