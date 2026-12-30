// openhod: the form behind Host Lobby (book page 7, the game's Create a Team) without "Private Slots" and "Country"
// (T-recomp-fork-lobby-form). A private place was kept for somebody invited over Xbox LIVE: nobody can take one here, so each only
// took a place away. Country compared the players' Xbox regions, which are all 0 here: it let everybody in, whatever it said.
//
// The page's data (page +156; sub_824033C8) has 24 text widgets at +0: 5 + 3 r the label of row r, 6 + 3 r its red copy, 7 + 3 r its
// value (row 5, the button, has none); the hand at +96, row r's two arrows at +100 + 4 r, the cursor at +128, the values from +136
// (players - 2, private places, 1 any country, 1 Normal, the chapter's place in the list). The rows: 0 Player Max, 1 Private Slots,
// 2 Country, 3 Difficulty, 4 Chapter, 5 the button. The numbers stay as they are, so whatever knows them (the game API's page.form,
// Game-sense, kits) goes on working: rows 1 and 2 are left out, and 3 and 4 stand in their places.
//   sub_824033C8  the page's data (make_ports.py): no private places and any country, whatever the last team had -> what the button writes
//   sub_82403D68  makes the widgets     -> those of rows 3 and 4 two rows up
//   sub_82404110  makes the arrows      -> the same
//   sub_82403FE0  the cursor's new row  -> the hand the same
//   sub_82403AF8  the draw (make_ports.py): the two rows' widgets and arrows are left out
//   sub_82403560  the update (make_ports.py): a step onto row 1 or 2 goes on
#pragma once

#include <cstdint>

namespace hod::hostform {

inline constexpr uint32_t kPlayers = 0, kPrivate = 1, kCountry = 2, kDifficulty = 3, kChapter = 4;
inline constexpr uint32_t kGone = 2;  // rows left out: how far the rows after them go up
inline constexpr uint32_t kAnyCountry = 1;
inline constexpr uint32_t kWidgetsOfRow = 3;
constexpr uint32_t Label(uint32_t row) { return 5 + kWidgetsOfRow * row; }  // then its red copy and its value

constexpr bool Gone(uint32_t row) { return row == kPrivate || row == kCountry; }
constexpr bool GoneWidget(uint32_t i) { return i >= Label(kPrivate) && i < Label(kDifficulty); }
constexpr bool Raised(uint32_t row) { return row == kDifficulty || row == kChapter; }
// The row to stand on after the game's step from `was` to `now`.
constexpr uint32_t Step(uint32_t was, uint32_t now) { return !Gone(now) ? now : was == kPlayers ? kDifficulty : kPlayers; }

}  // namespace hod::hostform
