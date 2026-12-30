// OpenHoD: the mods' item declarations (HoD Map Editor docs/research/OPENHOD_MOVE_SLOTS.md §4.2; row
// T-recomp-fork-moveslots-rules).
//
// The Mod Loader writes <exe folder>\hodmods\items.json at each start, for the items of the mods that are on:
//   {"version": 1,
//    "items": [{"uuid": "...", "id": <this start's item id>, "kind": "glyph",
//               "slot": "skill" | "special" | "enchant",   (optional)
//               "shot": {...}, "motion": ...}],             (other rows: -moveslots-shots; ignored here)
//    "layouts": [...]}                                      (-moveslots-layout; ignored here)
// An item's equipment-slot category comes from the game's sub_823C96C8 (ported in items_ports.cpp), which knows the
// stock rules: subweapons, spells, glyphs and the like go to the skill slots (category 8), and a few by their index to
// the special slot 12 (glyph 4 Magnes, beast 3, martial arts 2 and 10), souls by their row's group (12 or the enchant
// slot 13). A declared "slot" replaces that rule for one item id: a mod glyph can be a back glyph (skill) or a
// special-slot glyph, whatever its index. Items without a declaration, official items included, keep the game's rule.
// The equip check sub_8245A000 (the stage start, hod.equip, player.equip, skill sets, slot groups) has the stock rule a
// second time, by kind and index: for a declared item its port (items_walks.cpp) asks the category's rule instead, so the
// declared slot wins over the kind there too. Owned and "may this character use it" (sub_823C98B0) still apply.
//
// "slot" is accepted on the skill kinds only (glyph, spell, subweapon, soul, spirit, beast, dark magic, martial arts:
// types 5-12); weapons, armour, consumables and specials keep their row's category, and the entry is refused (logged).
// The id's own kind must match "kind".
#pragma once

#include <cstdint>
#include <string>
#include <string_view>
#include <vector>

#include "items_shots.h"

namespace hod::items::decl {

inline constexpr int32_t kNone = -1;
inline constexpr int32_t kSkill = 8;     // slots 8-11
inline constexpr int32_t kSpecial = 12;  // slot 12
inline constexpr int32_t kEnchant = 13;  // slot 13

struct Decl {
  uint32_t id = 0;
  int32_t category = kNone;  // kNone: no "slot" (the game's rule)
  int32_t shot_type = -1;    // "shot": the shot factory's type of the item's kind (items_shots.h), -1: none
  std::string shot_file;     // "shot"."file": the shot module the item fires ("dllshot<name>.dll", no folder)
};

// Parses items.json's text. An entry is kept when it has a valid "slot" or "shot" ("shot": {"file", "type"?, "module"?}:
// the file a "dllshot*.dll" name with no folder, on a kind with a shot launcher, "type" if given its kind's shot type;
// "motion" is not read: a mod skill uses the generic cast motion, OPENHOD_MOVE_SLOTS.md §5.1). Entries that are not
// valid (no id, a kind that doesn't match the id, a "slot" on a kind that can't have one, an unknown "slot", a bad
// "shot") are left out with a line in *log; a file that isn't valid JSON, or of
// another version, gives false (nothing declared).
bool Parse(std::string_view text, std::vector<Decl>* out, std::vector<std::string>* log);

// Sets the declarations this start uses (an empty list: none). Called once at launch, before the game runs.
void Set(const std::vector<Decl>& decls);

// The shot bindings of the declarations ("shot": the kind's shot type, the item's index within its kind this start,
// the file), for items_shots::Set.
std::vector<hod::items::shots::Binding> ShotBindings(const std::vector<Decl>& decls);

// The declared category of an item id, or kNone. Read from the game thread (the ports of sub_823C96C8 and sub_8245A000).
int32_t SlotCategory(uint32_t id);

}  // namespace hod::items::decl
