// openhod: the stage's part of a chapter that leads into another (nextchapter.h): the level's own choice as its stage starts.
// The way on from the results page is direct play's (../play/play_game.cpp).
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

namespace hod::nextchapter {

// The stage's chapter is known (stagekind's Chosen), before its scripts run.
void StageChosen(uint8_t* base);

// The results page's help line while a next chapter waits (play::SetNextChapterHint), in the game's own font and place.
void WriteHint(PPCContext& ctx, uint8_t* base, uint32_t widget);

}  // namespace hod::nextchapter
