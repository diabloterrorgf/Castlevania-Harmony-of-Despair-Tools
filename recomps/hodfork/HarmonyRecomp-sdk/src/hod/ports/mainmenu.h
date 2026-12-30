// openhod: the main menu (book page 39) without "Leaderboards", "Storage Device" and "Download
// Content", always (T-recomp-fork-leaderboards-row, T-recomp-fork-hide-download-content). There are no Xbox LIVE leaderboards
// to show and no Marketplace to open. The device selector has one answer,
// this PC's disk, given at once without a window (the SDK's XamShowDeviceSelectorUI); the title's states ask for it and
// load the save (sub_824802F8: job 1, then 3), and the autosave asks when it has none (sub_823DBCC0), so nobody needs
// the row: it asks again and loads nothing.
//
// The page's data (page +156; sub_8243D938) has 21 text widgets at +0: 0 the help line, 1-9 the rows, 10-18 the rows'
// red copies, 19 and 20 the prompts. Its cursor +96 is the row's meaning (the switch of the update sub_8243DEE8, the
// help texts). The numbers stay as they are, so whatever knows them (direct play, the game API's menu.screen, kits)
// goes on working: 2, 6 and 7 are left out, 8 is still Exit Game, and the rows below a hidden one stand higher (Slot). The game's own functions run whole;
// the hooks here put right what they leave:
//   sub_8243EAD0  makes the widgets        -> each row's two in the place of the row's slot
//   sub_8243E8F8  shows them, every frame  -> the hidden rows' two each stay hidden
//   sub_8243EE30  the cursor's new row: the hand's place and the help line -> never a hidden row, the hand at its row
#pragma once

#include <cstdint>

namespace hod::mainmenu {

// The rows as the game numbers them.
enum Row : uint32_t {
  kSinglePlayer = 0, kMultiplayer, kLeaderboards, kReplays, kAchievements, kHelp, kStorage, kDownload, kExit,
  kRows,
};

inline constexpr uint32_t kWidgets = 0;         // 21 widgets
inline constexpr uint32_t kLabel0 = 1;          // widget of row 0
inline constexpr uint32_t kCopy0 = 1 + kRows;   // its red copy
inline constexpr uint32_t kHandAt = 84, kCursorAt = 96;

constexpr bool Hidden(uint32_t row) { return row == kLeaderboards || row == kStorage || row == kDownload; }
// The place a row stands at, as the row the game gives that place to: the shown rows close up.
constexpr uint32_t Slot(uint32_t row) {
  uint32_t n = 0;
  for (uint32_t r = 0; r < row; ++r) n += !Hidden(r);
  return n;
}
// The row to stand on when the game's step went from `was` to the hidden row `row`: on the way it went (down, if it came
// from neither side).
constexpr uint32_t PastHidden(uint32_t row, uint32_t was) {
  const uint32_t step = was == (row + 1) % kRows ? kRows - 1 : 1;
  while (Hidden(row)) row = (row + step) % kRows;
  return row;
}

}  // namespace hod::mainmenu
