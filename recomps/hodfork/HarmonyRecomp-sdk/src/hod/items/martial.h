// OpenHoD: the Martial Arts page past 5 arts (OPENHOD_MOVE_SLOTS.md §4.4a (c); row T-recomp-fork-moveslots-menus).
//
// The page (ctor sub_823EC468, content init sub_823EC7A0, update sub_823EC8C8) has 5 fixed rows: its content object
// keeps a u32[5] of art ids at +196 and their count at +184, which the walker sub_823E42B0 fills and stops at 5. The
// game has 11 arts with a command line, so a character owning 6 or more lost the rest. OpenHoD keeps the full list in
// source and the 5 rows as a window over it: the game's update moves the cursor and wraps it at the window's ends as
// always; when it wrapped and the list goes on past that end, the window moves one art instead (martial_game.cpp).
#pragma once

#include <cstdint>

namespace hod::items::martial {

inline constexpr uint32_t kRows = 5;  // the page's row widgets

struct Window {
  uint32_t top = 0;     // the list index of row 0
  uint32_t cursor = 0;  // the row the cursor is on (0..kRows-1)
};

// The window after the game's update moved the cursor from row `before` to row `after` over a list of `n` arts shown
// from `top`. With n <= kRows nothing changes but the cursor. A wrap from row 0 to the last row (up at the top) moves
// the window up one art and keeps the cursor on row 0, or at the list's first art goes to its last (the window at the
// list's end, cursor on the last row). A wrap from the last row to row 0 (down at the bottom) moves the window down
// one art, or at the list's last art goes back to the first.
Window Scroll(uint32_t n, uint32_t top, uint32_t before, uint32_t after);

}  // namespace hod::items::martial
