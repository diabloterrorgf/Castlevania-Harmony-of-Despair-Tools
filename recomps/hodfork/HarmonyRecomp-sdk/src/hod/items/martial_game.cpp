// OpenHoD: the Martial Arts page past 5 arts in the running game (martial.h; OPENHOD_MOVE_SLOTS.md §4.4a (c)).
//
// [code] the page's content object (r3 of sub_823EC7A0 / sub_823EC8C8; menus_re_findings.md §6): +168 the hand
// cursor, +180 the cursor row, +184 the row count (the walker's, at most 5), +196 u32[5] the rows' art ids. Row k's
// name widgets are the object's widget words 0x821D3344[k] and 0x821D3344[46 + k] (sub_823ECD20 @823ECF44), its
// command line is set by sub_823ED2E0, the cursor detail (description, cost) by sub_823ED1C8, and the hand sits at
// the position table 0x828F91A8 entry 0x821D3344[k] (sub_823EC8C8 @823ECA64-823ECAC4).
//
// The init's wrapper keeps the full list (the walker's walk without its stop at 5); the update's port moves the window
// when the game wrapped the cursor and the list goes on (martial::Scroll), then writes the 5 rows, their names and
// commands, the cursor and the hand again, as the game's own init and update do. Nothing of the game is rewritten:
// the rows are the page's own data, set through the page's own functions.
#include "martial.h"

#include <map>
#include <mutex>
#include <vector>

#include <rex/logging/log_category.h>
#include <rex/ppc/context.h>
#include <rex/ppc/hook.h>
#include <rex/ppc/recompiled_code.h>

#include "../chars/current.h"
#include "../ports/guest_ui.h"

extern "C" REX_FUNC(sub_823C98B0);  // (art id, character) -> u8: the character can use the art
extern "C" REX_FUNC(sub_823C8D50);  // (item id) -> its name's text id
extern "C" REX_FUNC(sub_823ED2E0);  // the page's command lines (the behaviour features' Martial Arts page hook)
extern "C" REX_FUNC(sub_823ED1C8);  // the page's cursor detail
REX_EXTERN(__imp__sub_823EC7A0);
REX_EXTERN(__imp__sub_823EC8C8);

namespace hod::items::martial {
namespace {

using gui::L32;
using gui::L8;
using gui::LF;
using gui::S32;
using gui::SF;

constexpr uint32_t kPageHand = 168;
constexpr uint32_t kPageCursor = 180;
constexpr uint32_t kPageCount = 184;
constexpr uint32_t kPageRows = 196;
constexpr uint32_t kRowTable = 0x821D3344;    // u32 per row: its widget index (names: [k] and [46 + k])
constexpr uint32_t kNameTable2 = 46;          // 0x821D3344 + 184
constexpr uint32_t kCmdTable = 92;            // 0x821D34B4: the command labels (sub_823ED2E0 @823ED37C)
constexpr uint32_t kCmdTable2 = 138;          // 0x821D356C (@823ED3BC)
constexpr uint32_t kHandPos = 0x828F91A8;     // f32 x, y per widget index
constexpr uint32_t kHandInsetX = 0x820F8CDC;  // 20
constexpr uint32_t kHandInsetY = 0x821DF7AC;
constexpr uint32_t kOwnerModel = 4120;        // the save model
constexpr uint32_t kInvOffset = 1000;         // model + 1000 + id: the inventory byte (high nibble: copies)
constexpr uint32_t kFirstArt = 2221, kEndArt = 2321;  // the walker's ids (kind 12 has no extension ids)

struct State {
  std::vector<uint32_t> ids;
  uint32_t top = 0;
};
std::mutex g_mu;
std::map<uint32_t, State> g_pages;  // by content object, while it has more than 5 arts

// The walker sub_823E42B0's walk without its stop at 5.
std::vector<uint32_t> Arts(PPCContext& ctx, uint8_t* base) {
  std::vector<uint32_t> out;
  const uint32_t owner = gui::Call(ctx, base, sub_82223348);
  if (!owner) return out;
  const uint32_t character = chars::CurrentId(base, owner);  // (the walker's r27, wide: chars/current.h)
  const uint32_t model = owner + kOwnerModel;
  for (uint32_t id = kFirstArt; id < kEndArt; ++id) {
    if (!(L8(base, model + kInvOffset + id) >> 4)) continue;
    if (!(gui::Call(ctx, base, sub_823C98B0, id, character) & 0xFF)) continue;
    out.push_back(id);
  }
  return out;
}

void AfterInit(PPCContext& ctx, uint8_t* base, uint32_t page) {
  if (!page) return;
  std::vector<uint32_t> ids = Arts(ctx, base);
  std::lock_guard lock(g_mu);
  if (ids.size() <= kRows || L32(base, page + kPageCount) != kRows) {
    g_pages.erase(page);
    return;
  }
  if (g_pages.size() > 8) g_pages.clear();  // (pages long gone: a page is always built before its update)
  REXLOG_INFO("openhod: martial arts page: {} arts, 5 rows scroll", ids.size());
  g_pages[page] = State{std::move(ids), 0};
}

// The 5 rows from `top`: ids, names (as sub_823ECD20's loop), command lines (sub_823ED2E0).
void WriteRows(PPCContext& ctx, uint8_t* base, uint32_t page, const std::vector<uint32_t>& ids, uint32_t top) {
  {
    gui::StackRoom room(ctx, base, 256);
    for (uint32_t k = 0; k < kRows; ++k) {
      const uint32_t id = ids[top + k];
      S32(base, page + kPageRows + 4 * k, id);
      const uint32_t text = gui::Call(ctx, base, sub_823C8D50, id);
      gui::Call(ctx, base, sub_823DC188, room.at(), 256, text);
      for (uint32_t t : {k, kNameTable2 + k}) {
        const uint32_t widget = L32(base, page + 4 * L32(base, kRowTable + 4 * t));
        const uint32_t holder = widget ? L32(base, widget + 16) : 0;
        const uint32_t label = holder ? L32(base, holder) : 0;
        if (!label) continue;
        if (PPCFunc* set_text = gui::Slot(base, label, 8)) gui::Call(ctx, base, set_text, label, room.at(), 1);
      }
      // the row's two command labels blank first: sub_823ED2E0 sets them only for arts 0-10 (@823ED328), so an art
      // past 10 with no line of its own would keep the line of the art that sat on this row before
      gui::S8(base, room.at(), 0);
      for (uint32_t t : {kCmdTable + k, kCmdTable2 + k}) {
        const uint32_t widget = L32(base, page + 4 * L32(base, kRowTable + 4 * t));
        const uint32_t holder = widget ? L32(base, widget + 16) : 0;
        const uint32_t label = holder ? L32(base, holder) : 0;
        if (!label) continue;
        if (PPCFunc* set_text = gui::Slot(base, label, 8)) gui::Call(ctx, base, set_text, label, room.at(), 1);
      }
    }
  }
  gui::Call(ctx, base, sub_823ED2E0, page);
}

// The hand at row `row`, as the update places it.
void PlaceHand(PPCContext& ctx, uint8_t* base, uint32_t page, uint32_t row) {
  const uint32_t hand = L32(base, page + kPageHand);
  const uint32_t rec = hand ? L32(base, hand) : 0;
  if (!rec) return;
  const uint32_t at = kHandPos + 8 * L32(base, kRowTable + 4 * row);
  SF(base, rec + 0, LF(base, at) - LF(base, kHandInsetX));
  SF(base, rec + 4, LF(base, at + 4) - LF(base, kHandInsetY));
  gui::Call(ctx, base, sub_823DC940, rec);
}

void AfterUpdate(PPCContext& ctx, uint8_t* base, uint32_t page, uint32_t before) {
  std::vector<uint32_t> ids;
  Window w;
  {
    std::lock_guard lock(g_mu);
    auto it = g_pages.find(page);
    if (it == g_pages.end()) return;
    if (L32(base, page + kPageCount) != kRows) return;
    const uint32_t after = L32(base, page + kPageCursor);
    w = Scroll(static_cast<uint32_t>(it->second.ids.size()), it->second.top, before, after);
    if (w.top == it->second.top) return;
    it->second.top = w.top;
    ids = it->second.ids;
  }
  WriteRows(ctx, base, page, ids, w.top);
  S32(base, page + kPageCursor, w.cursor);
  PlaceHand(ctx, base, page, w.cursor);
  gui::Call(ctx, base, sub_823ED1C8, page);
}

}  // namespace
}  // namespace hod::items::martial

// The Martial Arts page's content init (r3 the content object): the game's, then the full list kept in source.
REX_HOOK_RAW(sub_823EC7A0) {
  const uint32_t page = ctx.r3.u32;
  __imp__sub_823EC7A0(ctx, base);
  const uint64_t r3 = ctx.r3.u64;
  hod::items::martial::AfterInit(ctx, base, page);
  ctx.r3.u64 = r3;
}

// The Martial Arts page's update (r3 the content object): the game's, then the window. The behaviour engine's source
// hook sub_823EC8C8 (the Martial Arts page features) runs this as the game's own function: gen_bh_hooks.py PORTED.
extern "C" REX_FUNC(openhod_port_sub_823EC8C8) {
  const uint32_t page = ctx.r3.u32;
  const uint32_t before = hod::gui::L32(base, page + 180);
  __imp__sub_823EC8C8(ctx, base);
  const uint64_t r3 = ctx.r3.u64;
  hod::items::martial::AfterUpdate(ctx, base, page, before);
  ctx.r3.u64 = r3;
}
