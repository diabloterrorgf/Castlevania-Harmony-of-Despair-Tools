// OpenHoD: the mods' copies of the game's skills that fire the original's shot, from items.json (items_shots.h does the
// rest; HoD Map Editor docs/research/OPENHOD_MOVE_SLOTS.md §5.4; row T-recomp-fork-mod2-skill-shots).
//
// hodmods\items.json (the Mod Loader's): "items": [{"id": <item id>, "kind": "<kind>", "shot_of": "<UUID>"}]
//   the item is a copy of the official item with that UUID, of the same kind, and its cast fires that one's shot unless
//   a script takes the cast. Kinds: the skills with a shot of the factory (items_shots.h ShotTypeOf: subweapon, soul,
//   dark magic, spell, glyph, spirit, beast), and weapon for a copy of Lapiste, Pneuma, Dextro Custos or Sinestro
//   Custos. An item with a "shot" of its own keeps that one.
//
// No SDK headers: unit-tested natively (src/hod/tests/test_shotcopies.cpp).
#pragma once

#include <string>
#include <string_view>
#include <vector>

#include "items_shots.h"

namespace hod::items::shots {

// Shanoa's four glyph weapons, the weapons the exe's and the registry's weapon shots know as casts.
inline constexpr uint32_t kGlyphWeapons[4] = {133, 134, 137, 138};

// Parses items.json's text. Bad entries are left out with a line in *log; a file that isn't valid JSON or version 1
// gives false (no copies).
bool ParseCopies(std::string_view text, std::vector<Copy>* out, std::vector<std::string>* log);

// Has the bus tell items_shots.h which object's functions run and which handles come and go (shots_game.cpp). Nothing
// without copies. Called once at launch, after SetCopies.
void SubscribeCopies();

}  // namespace hod::items::shots
