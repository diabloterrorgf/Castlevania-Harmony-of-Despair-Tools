// openhod: book pages the fork adds (OPENHOD_GRAPHICS_MENU.md §6.2).
//
// The game's menus are pages of one "book" object; the page factory sub_82417E48 builds a page by its type, and every
// type 2-63 already has a case (no free id). The factory's copy-port (page_factory.inc, settings_pages.cpp) asks this
// registry first: a type 64 or above with a registered builder is built by it, then joins the stock cases at their
// common tail (references released, the page put in its book slot). Later fork pages (the Controls page) register
// here too.
//
// Settings page 56 (Help & Options -> Settings, reached from the title and through START in a stage) gets a sixth row,
// "Graphics", that opens kGraphicsType, and a seventh, "Online" (kOnlineType). Its data block (stock: 80 bytes, 14 widget
// pointers at +0, the hand cursor at +56, the book slot at +60, the cursor row at +68, flags at +72-74, the page at +76)
// grows by the label and the highlight copy of each.
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

namespace hod::pages {

inline constexpr uint32_t kFirstForkType = 64;
inline constexpr uint32_t kForkTypeCount = 16;   // 64-79
inline constexpr uint32_t kGraphicsType = 64;
inline constexpr uint32_t kControlsType = 65;    // (reserved: a page of its own, if page 23 runs out of room)
inline constexpr uint32_t kOnlineType = 66;

inline constexpr uint32_t kSettingsType = 56;
inline constexpr int32_t kSettingsStockRows = 5;
inline constexpr uint32_t kSettingsRowTypes[] = {kGraphicsType, kOnlineType};  // our rows' pages, from the sixth row on
inline constexpr int32_t kSettingsOurRows = static_cast<int32_t>(sizeof kSettingsRowTypes / sizeof *kSettingsRowTypes);
inline constexpr int32_t kSettingsLastRow = kSettingsStockRows + kSettingsOurRows - 1;  // (0-based)
inline constexpr uint32_t kSettingsRowWidgets = 80;      // stock size: our rows' {label, highlight copy} pointers follow
inline constexpr uint32_t kSettingsDataBytes = kSettingsRowWidgets + 8 * kSettingsOurRows;
// Our row `i`'s label pointer in the block; its copy is 4 bytes on.
inline constexpr uint32_t SettingsLabelAt(int32_t i) { return kSettingsRowWidgets + 8 * static_cast<uint32_t>(i); }
// The page a row of page 56 opens when it is one of ours, else 0.
inline constexpr uint32_t SettingsPageOf(uint32_t row) {
  const int32_t i = static_cast<int32_t>(row) - kSettingsStockRows;
  return i >= 0 && i < kSettingsOurRows ? kSettingsRowTypes[i] : 0;
}
// The row that opens a page of ours, else -1.
inline constexpr int32_t SettingsRowOf(uint32_t type) {
  for (int32_t i = 0; i < kSettingsOurRows; ++i)
    if (kSettingsRowTypes[i] == type) return kSettingsStockRows + i;
  return -1;
}

// Controller Settings page 23 (title Options and START -> Settings -> Controller Settings; the gear menu's page 17)
// gets a tenth action row, "Next skill set" (controls.h). Its cursor index is 12 and it is drawn between row 8 and
// Vibration (on-screen order 0-8, 12, 9, 10, 11), so every stock test of the cursor (<= 8 remap, == 9 Vibration,
// == 10 Reset, == 11 Done, < 12 help and highlight) leaves it alone. The data block (stock: 164 bytes, 27 widget
// pointers at +0, the frame at +108, the arrows at +112, the hand at +116, the layer at +120, the cursor at +128, the
// shown byte at +132, the open-time snapshot of the 9 map bytes at +148 and Vibration at +157, the page at +160) grows
// by the row's label, its highlight copy and the open-time snapshot of the binding.
inline constexpr uint32_t kControlsPageType = 23;
inline constexpr int32_t kControlsRow = 12;
inline constexpr uint32_t kControlsDataBytes = 176;  // stock 164
inline constexpr uint32_t kControlsRowLabel = 164;
inline constexpr uint32_t kControlsRowCopy = 168;
inline constexpr uint32_t kControlsSnapshot = 172;   // byte: the binding when the page opened

// What the factory hands every page constructor: the book, the type of the page being left (its +128), the book slot
// the new page takes, and the two transition objects.
struct BuildArgs {
  uint32_t book;
  uint32_t prev_type;
  uint32_t slot;
  uint32_t trans_a;
  uint32_t trans_b;
};

// Builds the page (the game's heap, the base page constructor sub_823D9DE8, its own vtable) and returns its guest
// address, 0 when it could not (as a stock case whose allocation failed). Runs on the game's thread inside the
// factory: it may call the game's functions with ctx and must leave r1 and the non-volatile registers as it found
// them.
using Builder = uint32_t (*)(PPCContext& ctx, uint8_t* base, const BuildArgs& args);

// Registers a builder for a fork type (kFirstForkType .. +kForkTypeCount-1). False for a type outside that range.
bool Register(uint32_t type, Builder builder);
// The builder of a fork type; null for every stock type and unregistered fork types.
Builder Find(uint32_t type);
// A new launch: forget the page 56 data blocks of the last one (its guest memory is gone).
void ForgetSettingsBlocks();

}  // namespace hod::pages

// Page 23's host side (controls_page.cpp), called from its copy-ports.
namespace hod::controls_page {
// The cursor after one step up (-1) or down (+1) in the on-screen order 0-8, 12, 9, 10, 11, wrapping.
int32_t Step(int32_t cursor, int dir);
// Row 12 with no stock key consumed this frame: a press of one of the 9 buttons binds it (A or B included, as rows
// 0-8). True when it bound (the caller plays the remap sound).
bool Remap(PPCContext& ctx, uint8_t* base, uint32_t data);
// Reset to default: the binding back to its default (with the stock map).
void Reset();
// Done: the binding differs from its snapshot (the page then saves as for a stock change).
bool Changed(uint8_t* base, uint32_t data);
// The draw: the pad picture's cursor test and button (row 12 shows its binding's button; unbound shows none).
int32_t PadRow(int32_t cursor);
uint32_t PadButton(uint8_t* base, uint32_t map, int32_t cursor);
// The draw: row 12's glyph y before the draw's offset (the glyph table's row 8 plus one row pitch).
float GlyphY(uint8_t* base);
// A new launch: forget the page 23 data blocks of the last one (its guest memory is gone).
void Forget();
}  // namespace hod::controls_page

namespace rex::kernel {
class TitleRuntime;
}

namespace hod::gfxpage {
// Each launch (OnTitleLaunch): the Graphics page's thunks, and its builder registered as type 64 (graphics_page_game.cpp).
void Install(rex::kernel::TitleRuntime& title);
// The app closes (the guest is stopped, so the page's destructor never runs): a display change still waiting for its
// answer is undone. Before the settings are saved.
void Shutdown();
}  // namespace hod::gfxpage

namespace hod::onlinepage {
// The Online page, type 66 (online_page_game.cpp): as the Graphics page's.
void Install(rex::kernel::TitleRuntime& title);
void Shutdown();
}  // namespace hod::onlinepage
