// OpenHoD: which items a non-official character may use, by its declaration (HoD Tools
// docs/research/OPENHOD_UUID_CONTENT.md §4a.3 "Equipment permission", §4c.2 "Equipment"; rows
// T-recomp-fork-uuid-char-equip, T-recomp-fork-chars-unlimited-table).
//
// The game asks sub_823C98B0 (r3 the item id, r4 the character id) whether a character may use an item. By the item's
// type (the type table at 0x821D4878; items.h):
//   - types 0-2 and 14 (special): always; type 15 and past: never;
//   - types 3-12 (weapon .. martial): bit (id - 1) of the item row's u32 mask;
//   - type 13 (consumable): always, except index 62, which only characters 8 and 9 may use (no mask).
// A mod character's run id (0x120 and up: chars.h) has no mask bit, so the game's own test is never asked for one: the
// port items_ports.cpp asks DecideMask / DecideRestricted, which always decide for a run id. A character that declares
// "equips" in its package's openhod_ids.json is decided by that declaration:
//
//   "equips": {"like": "<official character UUID>", "items": ["<item UUID>", ...], "kinds": ["weapon", ...]}
//
//   like   the official character's own test: its mask bit, and for consumable 62 whether it is 8 or 9;
//   items  these items, whatever their masks (each matched by the item id's UUID: hod::ids);
//   kinds  every item of these kinds (weapon armor subweapon soul darkmagic spell glyph spirit beast martial
//          consumable; special is allowed for everyone anyway), whatever their masks.
// Any one of them allowing is enough. A declaration with none of them allows only what every character may use.
// A character with no "equips" whose def id is a Mod Loader seat (12-15) has that seat's mask bit: the items made for
// the seat name it. One with neither may use only what every character may (logged once, asking for "equips").
// Types 0-2, 14 and 15+ stay as the game decides them, for everyone. Official ids, and the id 12-15 of a record that
// no package declares, keep the game's own test.
//
// No SDK headers: unit-tested natively (src/hod/tests/test_char_equip.cpp; the port in test_items.cpp).
#pragma once

#include <cstdint>
#include <map>
#include <set>
#include <string>
#include <vector>

#include "../ids/registry.h"
#include "../ids/uuid.h"

namespace hod::chars::equip {

using ids::Uuid;

inline constexpr uint32_t kFirstMaskType = 3, kLastMaskType = 12;  // the types sub_823C98B0 tests a mask for
inline constexpr uint32_t kConsumableType = 13, kRestrictedIndex = 62;
inline constexpr uint32_t kRestrictedIdA = 8, kRestrictedIdB = 9;  // the only ids consumable 62 allows

// A declaration made ready for the port: `like` as its official id (0: none).
struct Rule {
  uint32_t like_id = 0;
  std::set<Uuid> items;
  uint32_t kinds = 0;  // bit t: every item of type t
};

// A character's declaration -> its rule. A `like` that is not an official character's UUID is dropped (*why says so;
// the rest of the declaration still holds).
Rule RuleFrom(const ids::EquipsDecl& d, std::string* why);

// The decisions (pure). item_listed: the item's UUID is in rule.items.
// Types 3-12: may the character with this rule use an item of `type` whose row mask is `mask`?
bool AllowedByMask(const Rule& r, uint32_t type, uint32_t mask, bool item_listed);
// Type 13: index 62 (the game's only unmasked restriction); every other index is allowed, as for everyone.
bool AllowedRestricted(const Rule& r, uint32_t type, uint32_t index, bool item_listed);

// ---- the running game's rules (any thread) ----
// Run id -> character UUID (chars::Global().UuidOfRun), item id -> item UUID (hod::ids), run id -> the seat of its def
// id (chars::Global().SeatOfRun: 12-15, else 0). Unset: no rule, no listed item, no seat.
using RunUuidFn = bool (*)(uint32_t run, Uuid* out);
using ItemUuidFn = bool (*)(uint32_t item, Uuid* out);
using SeatFn = uint32_t (*)(uint32_t run);
void SetResolvers(RunUuidFn run_uuid, ItemUuidFn item_uuid, SeatFn seat_of_run = nullptr);
// Where the "declares no equips" line goes ("chars: ...", once per character; nullptr: nowhere).
void SetLogSink(void (*fn)(const char*));
// The rules by character UUID (replaces the previous set).
void SetRules(std::map<Uuid, Rule> rules);
size_t RuleCount();
// The official id of a character's "equips" "like" (0: none).
uint32_t LikeIdOf(const Uuid& character);

// The port's questions (sub_823C98B0's mask test and its consumable-62 test). True when decided here (*allow is the
// answer): every run id. False: the game's own test runs (ids 1-16).
bool DecideMask(uint32_t id, uint32_t type, uint32_t item, uint32_t mask, bool* allow);
bool DecideRestricted(uint32_t id, uint32_t type, uint32_t item, uint32_t index, bool* allow);

// ---- the game's own characters (openhod_ids.json "game_characters"; T-recomp-fork-mod-packages-unlimited F4) ----
//
//   "game_characters": [{"uuid": "<official character UUID>",
//                        "equips": {"items": ["<item UUID>", ...], "kinds": ["soul", ...], "rows": ["enchanted"]}}]
//
// This only ever adds to the game's own test: an official character may use an item when that test passes, or the item
// is listed, or its kind is. Every package's entries for a character are added together. "like" is ignored here.
//   rows   equipment rows switched on for the character. Its record has a byte per slot (+712), made from the def's
//          permission bits: clear, and the equipment menu doesn't let the slot be changed (sub_823E49A8).
inline constexpr uint32_t kRowCount = 15;       // the equipment slots
inline constexpr uint32_t kRecordRowsAt = 712;  // u8[15] in a character's record, written by sub_8245D4A8
// The slots' names in the game's order, as the Mod Loader writes them (HoD Tools tools/hodlib/hodmod2.py SLOTS).
inline constexpr const char* kRowNames[kRowCount] = {
    "main_hand", "off_hand", "head",    "body",    "arms",    "feet",      "accessory_1", "accessory_2",
    "skill",     "skill_2",  "skill_3", "skill_4", "special", "enchanted", "item"};

// What the packages add for one official character.
struct Added {
  std::set<Uuid> items;
  uint32_t kinds = 0;  // bit t: every item of type t
  uint32_t rows = 0;   // bit n: slot n's row
};

// All packages' entries -> what is added, by official id. Skipped, with a line each in *log: an entry for a character
// that isn't official, and a row name that doesn't exist (once per name).
std::map<uint32_t, Added> GameAddedFrom(const std::vector<ids::GameCharacterDecl>& decls,
                                        std::vector<std::string>* log);
// The running game's (any thread; replaces the previous ones). Items are matched through SetResolvers' item UUIDs.
void SetGameAdded(std::map<uint32_t, Added> added);

// sub_823C98B0's port asks this before its mask test and its consumable-62 test. True: the packages let this official
// character use the item. False: the test goes on as it would have. One atomic load when the character has no entry.
bool GameAdds(uint32_t id, uint32_t type, uint32_t item);
// The rows to switch on for a character (bit n: slot n; 0 for every other id).
uint32_t GameRows(uint32_t id);
// A record just made by sub_8245D4A8 (its first byte at `record`): the added rows' bytes set to 1. Returns the bits set.
uint32_t SwitchRowsOn(uint32_t id, uint8_t* record);

}  // namespace hod::chars::equip
