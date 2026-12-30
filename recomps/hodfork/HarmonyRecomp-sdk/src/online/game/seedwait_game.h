// OpenHoD online: a guest's wait for the stage's seed has an end, the game side (seedwait.h for the rules).
#pragma once

#include <cstdint>

namespace online::game::seedwait {

// startup.cpp: once online is up (title update 2 builds only), and at shutdown.
void Arm(bool title_update);
void Disarm();
// For the two-PC kits: HOD_TEST_STAGE_SEED=drop on a guest, and the host's stage start (message type 4) never arrives there.
// True: drop this message. Off without it.
bool TestDrops(uint32_t type);
// This PC can't play the stage the host started, or can't go on with it (chsync_game.cpp Refuse, countsync_game.cpp LeaveGame):
// the game leaves its room (its session), as at a stage's end, and the group's link stays (B-fork-online-refuse-ends-group: the
// group's host can be a guest in the room, and its link is everyone's). No notice of its own: the caller has posted one.
// The stage ends too, whatever its loader does: a wait for the seed at once (Release), a load once it is complete, play and the
// waits before it in the next frame (EndStage). With its session gone alone the loader would wait in state 6 for good
// (sub_8247BE48 gives 0 without one). The leave waits while the loader still makes the players (MakesPlayers), unless
// `at_once`: this PC has made no players yet (loader states 0 to 3), and must not make any: its own files stopped coming, so state 3
// may never end, or the others started without it. Then the stage ends in state 3, once its files are there.
// Any thread. False: not armed (no title update), nothing done.
bool LeaveRoom(bool at_once = false);
// The game's message `type` of `sender` is the host's go for a stage this PC still loads (GoTooEarly): it is left out. A guest
// thread.
bool LeftOut(uint8_t sender, uint32_t type);
// The state of the stage's loader (seedwait.h; 11: play; 0 without a stage). The game's thread.
uint32_t LoaderState();

}  // namespace online::game::seedwait
