// OpenHoD online: grabbed and thrown enemies on the game (grabsync.h has the rules, hod/grab the table and the steps).
// Everything here runs on the game thread: in the stage task's update (desync_game.cpp) and in a grab made at
// hod::grab's drain, but for the question whether an enemy may be grabbed (any thread). Log lines: "[online] grab: ...".
#pragma once

#include <cstddef>
#include <cstdint>

namespace online::game::grabsync {

// startup.cpp, with the desync check: hod::grab asks here from now on when online
void Arm(bool title_update);
void Disarm();

// desync_game.cpp:
void StageEnter();                                                     // (the entries go with hod::grab's own stage hooks)
void OnMessage(uint32_t from, const uint8_t* data, size_t size);       // from the drain, in any stage state: kept
void Update(bool r1);   // each stage frame once the net frame runs, after the owners; r1: every member has it
bool Known(uint16_t net_id);   // in a hand or thrown: its owner keeps it, no places are sent

}  // namespace online::game::grabsync
