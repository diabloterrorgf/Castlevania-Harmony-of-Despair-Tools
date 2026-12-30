// OpenHoD online: the faults of the game's own network library that netlib_game.cpp mends.
#pragma once

namespace online::game::netlib {

// A new launch of the title in this process (the SDK's "Restart"): its guest memory is new, so the links and messages kept
// from the last one are forgotten, nothing is given back.
void NewLaunch();

}  // namespace online::game::netlib
