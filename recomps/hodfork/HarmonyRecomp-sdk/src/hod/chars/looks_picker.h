// OpenHoD: the color picker of Character Select with looks in it (HoD Tools docs/research/OPENHOD_LOOKS.md §4; row
// T-recomp-fork-looks). Entries: the game's 8 colors, the character's installed looks (looks.h), its saved custom palettes
// and "Custom" (OPENHOD_CUSTOM_PALETTES.md section 2; row T-recomp-fork-palette), eight to a row. Every character has
// more than 8 entries now, so this picker is used for all of them.
//
// This file: the entries, the steps, the rows in view, and every place and size on the screen. The game calls are in
// ports/looks_picker_game.cpp. No SDK headers: unit-tested natively (src/hod/tests/test_looks_picker.cpp).
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <utility>
#include <vector>

#include "../ids/uuid.h"

namespace hod::chars::looks::picker {

using ids::Uuid;

inline constexpr uint32_t kColumns = 8;      // as the game's one row
inline constexpr uint32_t kRowsShown = 4;    // rows in view; more scroll
inline constexpr uint32_t kRowsKept = 1;     // rows above and below the view whose sprites stay made

enum class Dir { kUp = 1, kDown = 2, kLeft = 3, kRight = 4 };  // the game's numbers (823DC490)

inline uint32_t Rows(uint32_t count) { return (count + kColumns - 1) / kColumns; }
// The entry a step leads to (the same one: no step). Left and right go through all entries, up and down one row (a short
// last row: its last entry). Past an end only on a fresh press, as the game's picker and its character list do.
uint32_t Step(uint32_t count, uint32_t at, Dir dir, bool fresh);
// The first row in view for a cursor on entry `at`, from the first row in view before.
uint32_t Scroll(uint32_t count, uint32_t at, uint32_t first);
// The entries with a sprite while `first` is the first row in view: [lo, hi).
struct Span {
  uint32_t lo = 0, hi = 0;
  bool Has(uint32_t e) const { return e >= lo && e < hi; }
};
Span Shown(uint32_t count, uint32_t first);
Span Kept(uint32_t count, uint32_t first);

// ---- the entries (OPENHOD_CUSTOM_PALETTES.md section 2) ----

enum class Kind : uint8_t {
  kColor,   // one of the game's 8 colors
  kLook,    // an installed look
  kSaved,   // a saved custom palette of the character
  kCustom,  // the last entry, always there: a new palette in the editor
};
struct Entry {
  Kind kind = Kind::kColor;
  uint8_t base = 0;  // the game's color that stands in for it (kCustom: none)
  Uuid look;         // kLook: its UUID; kSaved: its content UUID, the look it is now; else nil
  Uuid palette;      // kSaved: the palette's own UUID (the save and OHLK name it); else nil
  std::string name;  // kSaved: its own name (two equal palettes are one look, with the first one's name)
};
struct Saved {
  Uuid palette, content;
  uint8_t base = 0;
  std::string name;
};
// The game's 8 colors, then `looks` (UUID and base each), then `saved`, then Custom.
std::vector<Entry> Entries(const std::vector<std::pair<Uuid, uint8_t>>& looks, const std::vector<Saved>& saved);
// The entry the picker opens on: the saved palette `chosen` names (OHLK keeps its own UUID), else the look with the UUID
// `worn`, else the color `color` (one past 7: the first).
uint32_t Opening(const std::vector<Entry>& entries, const Uuid& chosen, const Uuid& worn, uint32_t color);
// The entry of a saved palette; entries.size(): none.
uint32_t IndexOf(const std::vector<Entry>& entries, const Uuid& palette);

// The buttons the picker reads besides the directions, by the game's codes (controls.h).
enum class Button : uint32_t { kA = 13, kX = 15, kY = 16 };
enum class Act : uint8_t {
  kGame,    // the game's own: A picks the entry
  kNone,    // nothing
  kNew,     // the editor with a new palette that starts from this entry (A on Custom: from the entry worn)
  kEdit,    // the editor on this saved palette
  kDelete,  // the game's yes/no window, then this saved palette is deleted
};
// A on an entry picks it, on Custom opens the editor. X opens the editor: on a saved palette with it, on anything else with
// a new palette that starts from it. Y deletes a saved palette.
Act ActOf(Kind kind, Button button);

// ---- places (the menu's 1920x1080 units) ----

// The game's picker: the panel picture data/menu/col_card.dds (1120x416, its shadow in it) at (635, 413); cells at x =
// 753 + 120 i, the cursor's foot at y = 639 (its sprite reaches from 120 above to it and 44 to each side).
inline constexpr int kPanelX = 635, kPanelY = 413, kPanelWidth = 1120, kPanelHeight = 416;
inline constexpr int kFirstX = 753, kCellStep = 120, kCursorY = 639, kCursorHeight = 120, kCursorHalf = 44;
inline constexpr int kRowStep = 122;
inline constexpr int kMiddleX = kFirstX + kCellStep * 7 / 2;  // the cells' middle
inline constexpr int kArrow = 32;                             // the list's up and down arrow pictures
inline constexpr int kTitleY = 53;                            // the title's foot in the panel (the game's own place)
inline constexpr int kNameBelow = 38;                         // the name's foot under the last row's
inline constexpr int kNameWidth = 800;                        // room for the name between the panel's sun and moon

struct Layout {
  uint32_t rows = 1;    // in view
  bool scrolls = false;
  int extra = 0;        // how much taller than the game's panel (even)
  int top = kPanelY;    // the panel's top
  int first_y = kCursorY;  // the first row's cursor foot
  int RowY(uint32_t r) const { return first_y + int(r) * kRowStep; }
  int NameY() const { return RowY(rows - 1) + kNameBelow; }
  int UpY() const { return first_y - kCursorHeight - 30; }      // the arrows' top edges
  int DownY() const { return RowY(rows - 1) + 44; }
  int HeadMove() const { return top - kPanelY; }                // the title's move from the game's place
  int FootMove() const { return top - kPanelY + extra; }        // the buttons' and their texts'
};
Layout Place(uint32_t count);

// The panel, `extra` taller, as pieces of its picture. Three columns (the sun's side, the middle, the moon's side), each:
// its top part, then a plain strip of the picture up and down again (upside down, then upright) as often as needed, then
// the rest. Every seam has the same picture row on both sides, so none shows.
struct Piece {
  int x = 0, y = 0, w = 0, h = 0;  // in the panel
  int u0 = 0, v0 = 0, u1 = 0, v1 = 0;  // the picture's corners (v0 > v1: upside down)
};
std::vector<Piece> Panel(int extra);

// ---- the name ----

// The text's code points; broken bytes are left out and control characters become spaces.
std::vector<uint32_t> Decode(const std::string& utf8);
// `widths`: each code point's advance at scale 1 in the panel's units; a negative one: the font hasn't got it (left out:
// the game's text draw would keep a place for it that is never filled). Too wide: smaller, down to kSmallest, then cut with
// dots (`dot`: the width of one; negative: no dots). Never more than `bytes` bytes.
struct Fitted {
  std::string text;  // empty: nothing to draw
  float scale = 1;
};
inline constexpr float kSmallest = 0.6f;
Fitted Fit(const std::vector<uint32_t>& points, const std::vector<int>& widths, int dot, float room, size_t bytes);

// ---- the open picker, for the game API (any thread) ----
struct View {
  bool open = false;
  uint32_t index = 0;
  std::vector<Uuid> entries;  // nil: one of the game's 8 colors, or Custom (the last). A saved palette: its content UUID
};
View Current();
void SetCurrent(View v);
void MoveCurrent(uint32_t index);

}  // namespace hod::chars::looks::picker
