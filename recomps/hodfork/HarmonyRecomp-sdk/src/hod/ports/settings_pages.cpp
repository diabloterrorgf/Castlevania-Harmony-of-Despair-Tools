// openhod: the book's page factory with a fork page-type registry, and Settings page 56 with two rows more, "Graphics" and
// "Online" (page_types.h; OPENHOD_GRAPHICS_MENU.md §6.2, OPENHOD_ONLINE_PAGE.md §2).
//
// - The factory sub_82417E48 and page 56's constructor sub_82428B20 and update sub_82428E28 are copy-ports
//   (gen_copyport.py: their generated bodies with named edits).
// - Page 56's builder, help, draw and destructor are the game's own functions with our rows added around them: the
//   builder makes each row's label and highlight copy after the stock 14 widgets, help places the hand and the help line
//   for our rows, draw shows their widgets as the stock draw shows rows 0-4, and the destructor releases them before the
//   stock one frees the block.
// - Seven rows don't fit between the frame's top and its button prompts at the stock pitch of 64: they stand closer and
//   begin higher, the game's five too (their widgets are moved once they are made, and the hand follows).
// Page 17 (the gear menu's copy of the five rows) is unchanged: the title and START routes both reach page 56.
#include "page_types.h"

#include <array>
#include <atomic>
#include <mutex>
#include <vector>

#include <rex/ppc/hook.h>

#include "guest_ui.h"
#include "harmonyrecomp_funcs.h"
#include "../texts.h"
#include "stagelist.h"  // (the factory's Select a Chapter allocation: a slot per stage)

#define PORT_FUNC(name) REX_HOOK_RAW(name)

namespace hod::pages {

namespace {

std::array<std::atomic<Builder>, kForkTypeCount> g_builders{};

// Page 56 data blocks alive now (the grown ones: built by the copy-port). Only the book's thread touches pages; the
// lock is for the rare second book object (none known) and costs nothing at menu rates.
std::mutex g_settings_mu;
std::vector<uint32_t> g_settings;

bool IsSettingsData(uint32_t data) {
  std::lock_guard lock(g_settings_mu);
  for (uint32_t d : g_settings)
    if (d == data) return true;
  return false;
}

// The rows' places. Row 0 and the last one stand as far from the frame's top and the prompts as they fit: the last where
// Graphics stood as the only sixth row (one stock pitch, 64, below row 4).
constexpr int kLabelTmpl = 2, kCopyTmpl = 7;
constexpr float kFirstRowUp = 40.0f, kRowPitch = 60.0f;

void RowPos(uint8_t* b, int tmpl, int32_t row, float& x, float& y) {
  x = gui::LF(b, gui::kTblPos + 8 * tmpl);  // (tmpl: row 0's label or copy)
  y = gui::LF(b, gui::kTblPos + 8 * tmpl + 4) - kFirstRowUp + kRowPitch * static_cast<float>(row);
}

struct OurRow {
  texts::Msg label, help;
};
constexpr OurRow kOurRows[] = {{texts::Msg::kGraphicsRow, texts::Msg::kGraphicsRowHelp},
                               {texts::Msg::kOnlineRow, texts::Msg::kOnlineRowHelp}};
static_assert(sizeof kOurRows / sizeof *kOurRows == kSettingsOurRows);

}  // namespace

bool Register(uint32_t type, Builder builder) {
  if (type < kFirstForkType || type >= kFirstForkType + kForkTypeCount) return false;
  g_builders[type - kFirstForkType].store(builder, std::memory_order_release);
  return true;
}

Builder Find(uint32_t type) {
  if (type < kFirstForkType || type >= kFirstForkType + kForkTypeCount) return nullptr;
  return g_builders[type - kFirstForkType].load(std::memory_order_acquire);
}

void ForgetSettingsBlocks() {
  std::lock_guard lock(g_settings_mu);
  g_settings.clear();
}

}  // namespace hod::pages

// ---- the page factory: stock types as the game, fork types by the registry, Select a Chapter sized per stage
PORT_FUNC(sub_82417E48) {
#include "page_factory.inc"
}

// ---- Settings page 56
PORT_FUNC(sub_82428B20) {
#include "settings_page_ctor.inc"
}

PORT_FUNC(sub_82428E28) {
#include "settings_page_update.inc"
}

REX_EXTERN(__imp__sub_82429270);
REX_EXTERN(__imp__sub_82429460);
REX_EXTERN(__imp__sub_82429070);
REX_EXTERN(__imp__sub_82428C90);

// The builder (r3 = the data block): the game's 14 widgets, its five rows moved, then our rows' labels and highlight copies
// made as rows 0-4's.
REX_HOOK_RAW(sub_82429270) {
  namespace gui = hod::gui;
  using namespace hod::pages;
  const uint32_t data = ctx.r3.u32;
  __imp__sub_82429270(ctx, base);
  {
    std::lock_guard lock(g_settings_mu);
    g_settings.push_back(data);
  }
  float x, y;
  for (int32_t row = 0; row < kSettingsStockRows; ++row) {
    for (const int tmpl : {kLabelTmpl, kCopyTmpl}) {
      RowPos(base, tmpl, row, x, y);
      gui::Move(ctx, base, gui::L32(base, data + 4 * static_cast<uint32_t>(tmpl + row)), x, y);
    }
  }
  for (int32_t i = 0; i < kSettingsOurRows; ++i) {
    const std::string text = hod::texts::Say(kOurRows[i].label);
    RowPos(base, kLabelTmpl, kSettingsStockRows + i, x, y);
    const uint32_t label = gui::MakeText(ctx, base, kLabelTmpl, x, y, text.c_str());
    RowPos(base, kCopyTmpl, kSettingsStockRows + i, x, y);
    const uint32_t copy = gui::MakeText(ctx, base, kCopyTmpl, x, y, text.c_str());
    gui::Colour(ctx, base, copy, 0xFF0000FFu);  // as the builder colours rows 0-4's copies
    gui::S32(base, data + SettingsLabelAt(i), label);
    gui::S32(base, data + SettingsLabelAt(i) + 4, copy);
  }
}

// Help (r3 = data, r4 = row): the help line of rows 0-4 is the game's, ours is set the same way; the hand goes where the
// rows stand now.
REX_HOOK_RAW(sub_82429460) {
  namespace gui = hod::gui;
  using namespace hod::pages;
  const uint32_t data = ctx.r3.u32;
  const int32_t row = ctx.r4.s32;
  const int32_t ours = row - kSettingsStockRows;
  if (!IsSettingsData(data) || row < 0 || ours >= kSettingsOurRows) return __imp__sub_82429460(ctx, base);
  if (ours < 0) {
    __imp__sub_82429460(ctx, base);
  } else {
    const uint32_t help = gui::L32(base, data + 0);
    gui::SetText(ctx, base, help, hod::texts::Say(kOurRows[ours].help));
    if (help) gui::Call(ctx, base, sub_823DC8B8, help);
  }
  float x, y;
  RowPos(base, kLabelTmpl, row, x, y);
  gui::PlaceHand(ctx, base, gui::L32(base, data + 56), x, y);
}

// Draw (r3 = data): the game's draw, then our labels shown with the page and a copy only while its row is chosen (the stock
// draw does the same for rows 0-4: +72 the page is shown, +68 the cursor row).
REX_HOOK_RAW(sub_82429070) {
  namespace gui = hod::gui;
  using namespace hod::pages;
  const uint32_t data = ctx.r3.u32;
  __imp__sub_82429070(ctx, base);
  if (!IsSettingsData(data)) return;
  const bool shown = gui::L8(base, data + 72) != 0;
  const int32_t cursor = static_cast<int32_t>(gui::L32(base, data + 68));
  for (int32_t i = 0; i < kSettingsOurRows; ++i) {
    gui::Show(base, gui::L32(base, data + SettingsLabelAt(i)), shown);
    gui::Show(base, gui::L32(base, data + SettingsLabelAt(i) + 4), shown && cursor == kSettingsStockRows + i);
  }
}

// Destructor (r3 = the page, r4 = flags): our rows' widgets released before the game's destructor frees the block.
REX_HOOK_RAW(sub_82428C90) {
  namespace gui = hod::gui;
  using namespace hod::pages;
  const uint32_t page = ctx.r3.u32;
  const uint64_t flags = ctx.r4.u64;
  const uint32_t data = gui::L32(base, page + 156);
  if (data && IsSettingsData(data)) {
    for (uint32_t off = kSettingsRowWidgets; off < kSettingsDataBytes; off += 4) {
      gui::Release(ctx, base, gui::L32(base, data + off));
      gui::S32(base, data + off, 0);
    }
    std::lock_guard lock(g_settings_mu);
    std::erase(g_settings, data);
  }
  ctx.r3.u64 = page;
  ctx.r4.u64 = flags;
  __imp__sub_82428C90(ctx, base);
}
