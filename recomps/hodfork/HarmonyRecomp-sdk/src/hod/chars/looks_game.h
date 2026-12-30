// OpenHoD: looks in the game (looks.h): the installed packages' openhod_looks.json, the guest paths of their files, and
// this PC's look as the game's own data names the character and color.
#pragma once

#include <cstdint>
#include <memory>
#include <string>

#include "looks.h"

namespace hod::chars::looks {

// At every launch, after ids::Arm: reads the packages again and publishes the list; the members, players, the override
// and the guest paths of an earlier launch are forgotten.
void Arm(bool title_update);

// The UUID of a character by its id of this run (the game's 1-11 and 16, or a run id). False: none known.
bool CharacterUuid(uint32_t id, Uuid* out);

// The whole path "<drive>:<file>" of a package's file in guest memory, a string that lives as long as the launch (made
// once per file). 0: the game has no such package open, or no memory; the caller then uses the character's own.
uint32_t GuestPath(uint8_t* base, uint32_t package, const std::string& file);
uint32_t GuestPath(uint8_t* base, const Look& l);  // the look's body; a custom palette's is made here (game thread)

// What this PC's player wears now: its current character (GameData, chars/current.h) and color (GameData+4034).
// nullptr: one of the 8 colors.
std::shared_ptr<const Look> LocalLook(uint8_t* base);
// The same as the UUID the lobby messages and the replay carry; nil: none.
Uuid LocalLookUuid(uint8_t* base);

}  // namespace hod::chars::looks
