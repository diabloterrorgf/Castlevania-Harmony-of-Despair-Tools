// openhod: the team lobby's own invite entries do something on a PC and a phone (HoD Tools T-recomp-fork-invite-button).
//
// "Invite to Team" opens a list: "Invite a Friend" (sub_826564D8, XamShowFriendsUI), and in the original above it "Xbox LIVE
// Party" (sub_827548B8, XamShowPartyUI by its number 773), which is taken out (no_live_party.cpp). Both only asked the console
// for a window of its own, so here neither did anything. Now "Invite a Friend" copies what a friend needs to join, the
// Steam room's number or else the direct code (../../online_page.h InviteOf), and the game's own message window says what
// was copied. Nothing is sent anywhere.
//
// The same list is in the host's lobby (page 14, sub_8240B700) and in a guest's (sub_8240A1F0); make_ports.py calls these
// from both. The window stands in the page's own place for one, which is empty while the list is open: there the page
// updates and draws it, hides it when the stage starts, and frees it at its end. So "the list is open and there is a
// window" is all that has to be known, and it is read from the page. Game thread only.
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

namespace hod::invite {

// A lobby page's fields (its data block), as its update has them.
struct Lobby {
  uint32_t state;   // 0 the page's rows, 1 the invite list, 2 a question of the page's own
  uint32_t window;  // the page's message window (sub_823DDBA0), 0: none
  uint32_t scene;   // what the window is drawn with (sub_8240CA08 / sub_8240B158 store it at the window's +12)
  uint32_t hand;    // the invite list's hand
};
inline constexpr Lobby kHost = {88, 112, 72, 68}, kGuest = {68, 88, 52, 48};

// A on the entry: copies, and opens the window.
void Press(PPCContext& ctx, uint8_t* base, uint32_t page, const Lobby& lobby);
// While the list is open, each frame: true while the window is up (the list reads no buttons then); A closes it.
bool Window(PPCContext& ctx, uint8_t* base, uint32_t page, const Lobby& lobby);
// The list has one row, 0: whatever up or down made of it (the row stands 4 bytes before the state).
void OnlyRow(uint8_t* base, uint32_t page, const Lobby& lobby);
// The page's state as the players' bar may see it: with our window up it is 2, as with the page's own, and the bar, which
// has buttons of its own, stays shut.
uint32_t StateForBar(uint8_t* base, uint32_t page, const Lobby& lobby);

}  // namespace hod::invite
