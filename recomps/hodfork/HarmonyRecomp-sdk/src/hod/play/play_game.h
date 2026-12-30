// OpenHoD direct play in the running game (play.h): the direct-play entries of the boot and menu state machines.
#pragma once

#include <rex/ppc/context.h>

#include "../ids/uuid.h"

#include <string>

#include "play.h"

namespace hod::play {

// The launch request from the command line (play.chapter etc.); chapter "" = none.
struct LaunchArgs {
  std::string chapter, character, difficulty;
};

// At title launch (OnTitleLaunch), after online::game::Startup. The entries are compiled for title update 2 only:
// without it every request is refused. `online`: this start asked for online (online::game::StartRequested()); every
// request, the launch one and the API's, is then refused. A launch request is checked and posted here (the boot's
// logos are skipped for it).
// `restarted`: the title was started again in this process ("Restart" after Exit Game). The launch request belongs to the
// process's first start only (B-fork-exit-game-replays-direct-play): this start goes to the title, and a request the last
// start left unfinished is refused.
void Arm(bool title_update, bool online, const LaunchArgs& launch, bool restarted = false);
// Game-sense kits only (HOD_TEST_SIGNIN_FRAMES=N, harmonyrecomp_app.h): player 1 counts as not signed in for the first N
// title frames a request waits there (kSignInFrames or more: the request is refused). 0, the default: no delay.
void SetTestSignInDelay(uint32_t frames);

// Posts a request from the game API's stage.play / restart / reload: "" when posted (*serial set), else why not.
std::string PostFromApi(const Request& r, uint64_t* serial);

// A chapter that leads into another (../nextchapter/nextchapter.h): the results page's way out starts it (a single-player
// game). `fn` is told, on the game thread, that the chapter that follows can't be started here: the menus open as always.
void SetNextChapterMissing(void (*fn)());
// The same for the room's host online, as the results page leaves for the preparation page (online/game/chain_game.cpp): on the game
// thread; null, the default: the room doesn't go on.
void SetNextChapterOnline(void (*fn)(const ::hod::ids::Uuid& next, uint8_t* base));
// The results page's help line (a text widget of the game's, empty and hidden as it comes) says that B goes back to the menus while a
// next chapter waits: `fn` writes it. Null, the default: no hint.
void SetNextChapterHint(void (*fn)(PPCContext& ctx, uint8_t* base, uint32_t widget));
// Tests: other rules than nextchapter::kRules
void SetNextChapterRulesForTest(bool straight_on, bool full_hp);

}  // namespace hod::play
