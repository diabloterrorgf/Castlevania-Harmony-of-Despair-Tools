// openhod: what OpenHoD's own settings pages have in common (the Graphics page, graphics_page_game.cpp, and the Online
// page, online_page_game.cpp): a book page made as the game makes Settings page 56, with six shown rows of a label and a
// value (OPENHOD_GRAPHICS_MENU.md §6.2).
//
// The page is built as the game builds page 56: the game's heap, the base page constructor sub_823D9DE8, a data block with
// page 56's layout (so the base slots it shares with page 56 work on it unchanged), the game's text widgets, its hand cursor
// and draw. Its vtable is a guest block of its own: page 56's slots, with the destructor, update and draw pointing at the
// page's functions through runtime thunks (TitleRuntime::AllocateThunk).
//
// Data block (kDataBytes): +0..+52 widgets 0-13 in page 56's order (help line, title, labels of the six shown rows' first
// five, their highlight copies, the two button prompts), +56 hand, +60 book slot, +64 the slot's texture
// sub_82619BF0(sub_82470C18(slot)) (drawn under the help line by page 56's slot 6), +68 the chosen shown row (0-5, read by
// page 56's draw), +72 shown / +73 taking input (page 56's pre-update slot writes them), +76 the page, then +80.. the rest:
// row 5's label and copy, the six value widgets and their six copies, the scroll hint.
//
// Pages run on the book's thread only.
#pragma once

#include <cstdint>
#include <string>

#include <rex/ppc/context.h>

#include "../texts.h"
#include "guest_ui.h"
#include "page_types.h"

namespace rex::kernel {
class TitleRuntime;
}

namespace hod::rowpage {

inline constexpr int kShown = 6;
// Widget slots: 0 help, 1 title, 2-6 labels of shown rows 0-4, 7-11 their copies, 12-13 prompts (page 56's order);
// then 14 / 15 shown row 5's label / copy, 16-21 values, 22-27 value copies, 28 the scroll hint.
inline constexpr int kHelpSlot = 0, kTitleSlot = 1, kHintSlot = 14 + 2 + 2 * kShown;
inline constexpr int kWidgets = kHintSlot + 1;
inline constexpr uint32_t kExtra = 80;  // the widgets after page 56's 14
inline constexpr uint32_t kDataBytes = kExtra + 4 * (kWidgets - 14);
inline int LabelSlot(int row) { return row < 5 ? 2 + row : 14; }
inline int LabelCopySlot(int row) { return row < 5 ? 7 + row : 15; }
inline int ValueSlot(int row) { return 16 + row; }
inline int ValueCopySlot(int row) { return 22 + row; }

// Layout (1920x1080 units, as the page tables). Rows at page 56's height, pitch and label x (1300: the hand sits inside
// the right page's frame, which runs to about x 1810, as on page 56); labels and values in two columns, narrower than
// page 56's rows (its row scale is 1.2 x 1.4).
inline constexpr float kRowY = 470.0f, kPitch = 64.0f, kLabelX = 1300.0f, kValueX = 1560.0f;

// How a page looks where the pages differ.
struct Look {
  texts::Msg title;
  float row_scale_x, row_scale_y;
  float hint_x, hint_y;  // the scroll hint, centred there
};

// A page's own functions, and its vtable of this launch.
struct Vtable {
  const char* name;  // for the log: "graphics"
  uint32_t dtor = 0, update = 0, draw = 0;  // thunks
  uint32_t vtable = 0;
  // Each launch: new thunks (a new launch has a new dispatcher and guest memory). False: the page can't be opened.
  bool Install(rex::kernel::TitleRuntime& title, PPCFunc* destroy, PPCFunc* update_fn, PPCFunc* draw_fn);
};

// The page with its widgets (empty texts but the title and the prompts). 0: none could be made. `data` 0: no room for the
// widgets (the page draws nothing; the book frees it as any page).
uint32_t Make(PPCContext& c, uint8_t* b, const pages::BuildArgs& a, Vtable& vt, const Look& look, uint32_t* data);
// The rest of a page's destructor (r3 page, r4 flags as it got them): the widgets, then page 56's destructor.
void Destroy(PPCContext& ctx, uint8_t* base, uint32_t page, uint64_t flags);
// The page's draw on this block: page 56's, then the rest the same way. True while the page is shown.
bool Draw(PPCContext& ctx, uint8_t* base, uint32_t data);
// B: back to Settings, whose cursor goes to the row this page was opened from.
void Close(PPCContext& ctx, uint8_t* base, uint32_t page);

uint32_t Widget(uint8_t* b, uint32_t data, int slot);
// A row widget's look: page 56's template `tmpl` (font, alignment, size index), at its own scale.
gui::TextStyle Style(uint8_t* b, int tmpl, float sx, float sy);

// The texts the widgets have: only changed ones are sent.
struct Texts {
  std::string shown[kWidgets];
  bool Set(PPCContext& c, uint8_t* b, uint32_t data, int slot, const std::string& text);
  void SetHelp(PPCContext& c, uint8_t* b, uint32_t data, const std::string& text);
  void SetHint(PPCContext& c, uint8_t* b, uint32_t data, bool above, bool below);
};

// The first shown row so that row `cur` of `n` is among the kShown shown.
int Top(int top, int cur, int n);
// The chosen shown row and the hand at it.
void Choose(PPCContext& c, uint8_t* b, uint32_t data, int slot);

}  // namespace hod::rowpage
