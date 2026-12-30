// OpenHoD online: one enemy count for every PC, the game side (countsync.h for the rules; countsync_game.cpp).
#pragma once

#include <cstdint>

namespace online::game::countsync {

// startup.cpp: after side::Enable() (title update 2 builds only, as the rest of the side channel's users), and at shutdown
// before side::Disable().
void Arm(bool title_update);
void Disarm();
// A new launch of the title in this process: what the last one's stage settled is forgotten (online goes on).
void NewLaunch();
// Online is on and this is no single-player game (hod::stagekind::SetOnline): the stage's enemies must be the same on every
// PC. Any thread.
bool InNetGame();

// chsync_game.cpp, for each message of the game's (a guest thread). True: drop it: the host's go for a stage that
// this PC still loads. The host has left it out, and it leaves the room (as on a GONE).
bool OnDispatch(uint8_t sender, uint32_t type);

}  // namespace online::game::countsync
