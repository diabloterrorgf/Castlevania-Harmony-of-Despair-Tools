// OpenHoD: extra slot groups for a mod's own characters (HoD Map Editor docs/research/OPENHOD_MOVE_SLOTS.md §4.1 and
// §4.3b; row T-recomp-fork-moveslots-groups).
//
// A mod character's layout may add groups of extra slots (items.json "layouts": {"character", "sets", "groups": [{"name",
// "slots" 1 and up, "accepts", "title" {lang: text}}]}, the Mod Loader's tools/hodlib/charlayout.py). Swap on switch, as the
// skill sets (sets.h): no Loadout tail and no port of the stock slot readers.
//   - Each group has a HOST: the stock slot of its first accept's kind ("weapon" 0, "armor" 6 (accessories),
//     "<kind>:special" 12, "<kind>:enchant" 13). A group whose first accept has no host (skill items: the skill sets
//     cover those; consumables: their quantity byte; martial arts; special items) is left out with a log line, and an
//     accept that would need another host is logged as not supported (the game's own equip check of the host slot
//     decides what a group holds).
//   - A host slot and its groups' slots form a RING of positions: position 0 is the stock slot itself, then each group
//     with that host, its slots in order. One position, the FRONT, holds its item in the stock slot (the save words and
//     the Loadout); the others live here, keyed by character UUID and position (group name + index: a group renamed or
//     shortened keeps its saved items, out of the ring).
//   - The equipment menu's host row: left / right move the front (Rotate: the game's own clear, check and set, as a
//     skill set switch). Equipping into a group slot = rotate to it, then equip as stock. The row title names the
//     front's group and its place, "<title> < k/n >".
//   - Every item of the ring is LIVE: the stat rebuild (sub_8245ABE8's port: gen_items_walks.py GATE) adds the stored
//     items of the local player's character through the game's per-item stat function sub_8245DF78 (weapon, armour
//     and soul kinds give stats there), and the copy count (sub_82224F48) counts them, so one owned ring can't sit in
//     two slots. Items stored at a position the layout no longer has (a mod off) are kept and saved, not live.
//   - An item whose UUID does not resolve this run (its mod is off) is never lost: rotated in, the slot stays empty and
//     the item is remembered as the front's dormant item; rotated out with the slot still empty, it goes back.
//
// The save: chunk OHGR of the OHSV area (groups_save.cpp), required (a build that doesn't know it would drop the
// stored items and read a group item in the stock slot as the slot's own):
//   u16 count, then per character: uuid[16], u8 rings, u8 0 x3,
//     per ring: u8 host, u8 entries, u8 0 x2, entries x {u8 what (0 front, 1 stored, 2 dormant front item), u8 index,
//     u8 name length (0: the stock position), u8 0, name bytes, item uuid[16] (what 1/2; none for 0)}.
// That is version 1, still written while every index and every ring's entries fit a u8. Version 2 differs in
//     per ring: u8 host, u8 0 x3, u32 entries, entries x {u8 what, u8 name length, u16 index, name bytes, item uuid[16]}.
// Written only when some character has a front other than position 0, a stored item or a dormant item.
//
// No SDK headers: unit-tested natively (src/hod/tests/test_slot_groups.cpp).
#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <functional>
#include <map>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

#include "../ids/uuid.h"

namespace hod::chars::groups {

using ids::Uuid;

// A slot's number in its group is a u16 in the save: no other bound on a layout's groups and slots.
inline constexpr uint32_t kMaxGroupSlots = 0xFFFF;
inline constexpr uint32_t kStockSlots = 15;
inline constexpr uint16_t kChunkVersion = 2;  // (the newest layout of the chunk: ChunkVersion)
inline constexpr size_t kMaxName = 24;

struct Group {
  std::string name;
  uint16_t slots = 1;
  uint8_t host = 0;                             // the stock slot (0, 6, 12, 13)
  std::map<std::string, std::string> title;     // lang ("en", "ja", ...) -> text; en always set
};
using Layout = std::vector<Group>;              // a character's groups, in the layout's order

// The host slot of an accept ("weapon", "armor", "<kind>:special", "<kind>:enchant"); -1: none.
int HostOf(std::string_view accept);

// Parses items.json's text for the layouts' "groups" (entries without groups, or for a character a second entry already
// gave groups, are skipped; the second is logged). A bad group is left out with a line in *log. A file that is not valid
// JSON, or not version 1, gives nothing (the item declarations' own parse logs that).
std::map<Uuid, Layout> ParseLayouts(std::string_view text, std::vector<std::string>* log);
void SetLayouts(std::map<Uuid, Layout> layouts);  // once at launch
bool AnyGroups();
bool HasGroups(const Uuid& ch);

// A ring position: the stock slot (name "") or slot `index` of group `name`.
struct Pos {
  std::string name;
  uint16_t index = 0;
  bool Stock() const { return name.empty(); }
  bool operator==(const Pos& o) const { return name == o.name && index == o.index; }
  bool operator<(const Pos& o) const { return name != o.name ? name < o.name : index < o.index; }
};
// The positions of the ring at `host` for character `ch` (position 0 the stock slot); just the stock slot when no group
// has that host.
std::vector<Pos> Ring(const Uuid& ch, uint8_t host);
// The stock slots that host a ring for `ch` (ascending).
std::vector<uint8_t> Hosts(const Uuid& ch);
// The host whose ring the equipment menu row `row` shows (the row's stock slot, 0x821D3C80[row]); -1: none for `ch`.
int HostOfRow(const Uuid& ch, uint32_t row);

// ---- the store (game thread; a mutex for the save's and the menu's readers)

struct Item {
  uint32_t id = 0;  // this run's item id (0: not resolved this run, or empty)
  Uuid uuid;        // nil: empty, or an item with no UUID (kept this run only)
  bool Empty() const { return id == 0 && uuid.IsNil(); }
};

using ItemUuidFn = bool (*)(uint32_t id, Uuid* out);
using ItemIdFn = bool (*)(const Uuid& u, uint32_t* id);
void SetResolvers(ItemUuidFn item_uuid, ItemIdFn item_id);

// The game's calls a rotation makes on the host slot (groups_game.cpp binds them to the Loadout or the save model).
struct Guest {
  std::function<uint32_t(uint32_t slot)> word;
  std::function<void(uint32_t slot)> clear;
  std::function<bool(uint32_t id, uint32_t slot)> check;
  std::function<bool(uint32_t id, uint32_t slot)> set;
  // The item the save's rows keep for the slot because its mod is off (rows.h TakePending; nil: none). May be null.
  std::function<Uuid(uint32_t slot)> pending;
  // The other way (offitems.h): the item, whose mod is off, is kept for the emptied slot, so a load with its mod on equips
  // it. False (or null): not possible, it becomes the dormant item here.
  std::function<bool(uint32_t slot, const Uuid& item)> keep;
  // Whether a table in the game has the item's row (offitems.h HasRow). An item without one can't be equipped however its
  // number resolves (a start without the Mod Loader): kept as one whose mod is off. May be null: every item has.
  std::function<bool(uint32_t id)> row;
};

struct RotateResult {
  bool rotated = false;
  Pos from, to;
  size_t to_place = 0, count = 1;  // the front's place in the ring (0-based) and the ring's size
  bool placed = false;             // the new front's item was equipped
  bool dropped = false;            // the game's check refused it (logged)
  bool dormant = false;            // its UUID does not resolve this run (kept)
};
// The front of `ch`'s ring at `host` (position 0 when none was set).
Pos Front(const Uuid& ch, uint8_t host);
// The front's place in the ring (0-based); the ring's size when the front is not one of its positions (a mod off).
size_t FrontPlace(const Uuid& ch, uint8_t host);
// Moves the front `dir` (-1 / +1) places along the ring, wrapping (from a front the ring no longer has: its last or first
// position): the host's word becomes the stored item of the old front, the slot is cleared, then the new front's stored
// item goes in through the check and the set. Nothing happens for a ring of one position.
RotateResult Rotate(const Uuid& ch, uint8_t host, int dir, const Guest& g);
// The row title: "<text> < k/n >" (k the front's place + 1, "?" for a front the ring no longer has); the text alone for
// a ring of one.
std::string Title(const std::string& text, size_t place, size_t count);
// The title text of a ring position for language `lang` ("en", ...): the group's (its "en" when the language has none),
// with " <index + 1>" after it for a group of 2+ slots; "" for the stock position (the game's own row title).
std::string PosText(const Uuid& ch, const Pos& p, const std::string& lang);

// The live stored items of `ch` (positions the layout has, other than the fronts; resolved this run): {host, id}.
std::vector<std::pair<uint8_t, uint32_t>> Live(const Uuid& ch);
// The copies of item `id` the live stored items of `ch` hold in stock slot `slot`'s duplicate group (sub_82224F48's
// groups: hands 0-1, accessories 6-7, skills 8-11, every other slot alone).
uint32_t Copies(const Uuid& ch, uint32_t slot, uint32_t id);

// While a replay plays: the group items it was recorded with (play/replay_ids_game.cpp), whose stats count in place of the
// live ones. nullopt: none plays, or it doesn't say. Replayed: false when none is set.
void SetReplay(std::optional<std::vector<uint32_t>> items);
bool Replayed(std::vector<uint32_t>* items);

// Every character with state (tests, logs).
std::vector<Uuid> Characters();
// A ring's stored items as ids (tests): position -> id (0 for an unresolved one).
std::map<Pos, uint32_t> Stored(const Uuid& ch, uint8_t host);

// ---- the save (OHGR)
void Clear();
bool NeedsChunk();
// The version the store needs: 1 while every slot's number and every ring's entries fit a u8 (an older build reads that
// save), else 2. Encode writes that one.
uint16_t ChunkVersion();
std::vector<uint8_t> Encode(uint16_t* version = nullptr);  // (version: the layout written)
bool Decode(const uint8_t* p, size_t n, uint16_t version);

}  // namespace hod::chars::groups
