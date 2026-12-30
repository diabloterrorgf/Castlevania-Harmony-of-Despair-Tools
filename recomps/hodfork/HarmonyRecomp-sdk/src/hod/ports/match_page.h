// openhod: the page after Co-op or Survival (book page 3) has two rows, "Join Lobby" and "Host Lobby" (T-recomp-fork-lobby-page; the
// user, 27 Dec 2026: "remove custom match and change quick Match to Join Lobby and create team to Host Lobby").
//
// They are the game's Quick Match and Create a Team and do what those did. Custom Match, a search by filters among strangers'
// rooms, is taken out: OpenHoD's rooms are found by a code or an invitation.
//
// The page's data (page +156; sub_8240CF00) has 12 text widgets at +0: 0 the help line, 1-3 the headings, 4-6 the rows, 7-9 the rows'
// red copies, 10 and 11 the prompts; the cursor stands at +60. The numbers stay as they are, so whatever knows them (the switch of the
// update sub_8240CFD0, the game API's menu.screen, kits) goes on working: row 1 is left out, Host Lobby is still row 2 and stands in
// 1's place. The game's own functions run whole; the hooks (match_page.cpp) put right what they leave:
//   sub_8240D3C8  makes the widgets         -> row 2's two in row 1's place
//   sub_8240D1C8  shows them, every frame   -> row 1's two stay hidden
//   sub_8240D620  the cursor's new row: the hand's place and the help line -> row 2 as row 1, whose help line is ours too
//   sub_8240CFD0  the update (make_ports.py): a step onto row 1 goes on
// The words: the game's text ids, answered with ours where every text is looked up (textkeys_game.cpp).
#pragma once

#include <cstdint>

#include "../textkeys.h"

namespace hod::matchpage {

inline constexpr uint32_t kJoin = 0, kCustom = 1, kHost = 2, kRows = 3;
inline constexpr uint32_t kLabel0 = 4, kCopy0 = 7;  // widgets of row 0

// The row to stand on after the game's step from `was` to `now`.
constexpr uint32_t Step(uint32_t was, uint32_t now) { return now != kCustom ? now : was == kHost ? kJoin : kHost; }

// Our id for one of the game's, itself for every other. 0x100072 is Create a Team's form's title as well, and the three help lines
// stand on this page only.
constexpr uint32_t TextId(uint32_t id) {
  using textkeys::ForkId;
  using textkeys::ForkText;
  switch (id) {
    case 0x100079: return ForkId(ForkText::kJoinLobby);      // "Quick Match"
    case 0x100072: return ForkId(ForkText::kHostLobby);      // "Create a Team"
    case 0x10003F: return ForkId(ForkText::kJoinLobbyHelp);  // "Join a Quick Match team."
    case 0x10003A:                                           // "Create a team."
    case 0x10003E: return ForkId(ForkText::kHostLobbyHelp);  // "Join a Custom Match team.": row 1's, whose place row 2 has
    case 0x100064: return ForkId(ForkText::kOpenLobby);      // "Create Team": the button under Create a Team's form, nowhere else
    case 0x10027E: return ForkId(ForkText::kOpenLobbyHelp);  // "Make a team with these settings.": its help line
    default: return id;
  }
}

}  // namespace hod::matchpage
