// OpenHoD: another player's custom palette whose colors arrive while the stage runs (HoD Tools docs/research/
// OPENHOD_CUSTOM_PALETTES.md section 6). At the stage's start such a player gets a body of its own slot (chars/looks_stage.h Late,
// chars/palette_game.h LatePath) in the character's own colors; when the colors are there, that body's loaded palette is rewritten
// with the game's own texture function. Only drawing changes: nothing here is sent or saved.
#pragma once

#include <cstdint>

struct PPCContext;

namespace hod::chars::palette::late {

void Arm();  // the stage's update hook, once per process (title update 2 only)

// One frame, game thread: each waiting player's palette written when it is loaded, when its colors came and when the game loaded it
// anew. Called by the hook; public for the test.
void Step(PPCContext& ctx, uint8_t* base);

}  // namespace hod::chars::palette::late
