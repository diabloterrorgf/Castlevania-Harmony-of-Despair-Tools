// openhod: the START menu of a stage with its rows as a list (T-recomp-fork-quit-stage): the game's but for
// "Download Content" (there is no Marketplace to open; T-recomp-fork-hide-download-content) and "Leaderboards" (there are
// none; T-recomp-fork-leaderboards-row), "Exit Game" shown as
// "Return to Titlescreen", and "Quit Stage" (hod/quitstage) above it.
//
// The window (vtable 0x821F4470, 140 bytes) keeps its rows' text widgets in two arrays of 6 inside the object, +20
// (labels) and +44 (the red copies over the cursor's row), and takes the cursor's number for the row's meaning. The
// copy-ports (gen_copyport.py "sm_*") keep the game's code and read the rows from a tail after the object instead:
//   +140                 u32 the room (rows the tail can hold: every row there is)
//   +144                 u32 labels[room], copies[room], actions[room] (Action)
// The game's own count +124 stays the number of rows shown; the old arrays stay zero. The panel, the prompts and the
// cursor take their height from the count. The game's two-row mode (+128; nothing in the game sets it) keeps its own
// texts and places.
//
// A replay has no player: no Quit Stage row.
// Where this PC doesn't decide the result (an online guest) the row is grey, the cursor passes over it and a press is
// refused; asked each time, so a new host gets the row at once.
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

namespace hod::sysmenu {

// A row's meaning. 0-5 are the game's cursor numbers (825AB6A8, 825AB918).
enum Action : uint32_t {
  kResume = 0, kHelp, kAchievements, kLeaderboards, kDownload, kExit,
  kQuitStage,
};

inline constexpr uint32_t kObjectBytes = 140;   // the game's
inline constexpr uint32_t kRoomAt = 140, kTailAt = 144;
inline constexpr uint32_t kCursorAt = 112, kRowsAt = 124, kTwoRowAt = 128;

// The window's size with room for every row (the allocation in 82592B18).
uint32_t Bytes();
// The end of the constructor's own set-up: the tail, and the rows of this stage.
void Init(uint8_t* base, uint32_t obj);

uint32_t Room(uint8_t* base, uint32_t obj);
uint32_t Labels(uint8_t* base, uint32_t obj);   // guest address of labels[0]
uint32_t Copies(uint8_t* base, uint32_t obj);
// copies[i] - 4 to labels[i]: what the game's loops have as -20.
int32_t LabelBack(uint8_t* base, uint32_t obj);
// What row `row` does; the number itself in the two-row mode.
uint32_t ActionAt(uint8_t* base, uint32_t obj, uint32_t row);
uint32_t CursorAction(uint8_t* base, uint32_t obj);
// The text id of row `row`; `table` the game's table of the mode.
uint32_t TextId(uint8_t* base, uint32_t obj, uint32_t row, uint32_t table);

// The menu's growth: half the added height (0 with the game's six rows, less with fewer), and the added rows' half count (the centre's shift).
float HalfGrowth(uint8_t* base, uint32_t obj);
float CentreShift(uint8_t* base, uint32_t obj);

// Frees the labels and copies (the destructor).
void Release(PPCContext& ctx, uint8_t* base, uint32_t obj);
// A row that can't be used is grey, any other white. (The game colours the copies only.)
void Colour(PPCContext& ctx, uint8_t* base, uint32_t obj);
// After a cursor step of `step` (-1 or 1): on to the next row that can be used.
void PassOver(PPCContext& ctx, uint8_t* base, uint32_t obj, int32_t step);
// A press on the cursor's row: the game's number for what to do. Quit Stage: 0 (close the menu) when the stage ends now,
// kNothing when it can't.
inline constexpr uint32_t kNothing = 0xFF;
uint32_t Press(PPCContext& ctx, uint8_t* base, uint32_t obj);

}  // namespace hod::sysmenu
