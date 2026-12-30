// OpenHoD: a character's save rows by UUID (HoD Tools docs/research/OPENHOD_UUID_CONTENT.md §4.2, §4.5, §4c.2 "Rows";
// rows T-recomp-fork-uuid-char-rows, T-recomp-fork-chars-unlimited-table).
//
// The save model keeps 9 rows per character id (c = id - 1, below 16): 290 bytes in all.
//   +0x0028 + c*60   15 u32 equipped item ids (row A)
//   +0x2478 + c*4    u32 play time; +0x24B8 + c*4, +0x24F8 + c*4: two counters
//   +0x2538 + c*15   15 bytes of equipment-menu list positions
//   +0x2628 + c      the "equipment initialised" flag (0: the next selection gives default equipment)
//   +0x2638 + c*200  50 u32 mastery words, by an item's index within its kind (row F)
//   +0x32B8 + c      the slot-14 quantity
//   +0x32C9 + c      the colour (0x32C8 + id)
// (SAVE_NUMBER_KEYED_FIELDS.md §3.2; hodlib charsave.FIELDS is the same list in the same order.)
//
// Every character of the roster (chars.h) has a row block of its own in guest memory (rowblocks.h: these 290 bytes, in
// this order), given once and never moved; the game's row accesses for its run id go there. The stock rows are the
// official characters' (and ids 12-15 a record's that no package declares). This file keeps every non-official
// character's rows by UUID (the "store", saved in the OHCR chunk) and moves them in and out of the blocks:
//   - Sync (game thread, after every build of the table and after a load): a run id whose character left the table has
//     its rows kept into the store (and the block cleared), then each new character's block is filled from the store
//     (none stored: zeros, so the game gives it its default equipment);
//   - a save write keeps the table's characters' rows into the store without clearing them, then writes the store: the
//     entries of characters that are not installed too, but not a character that was never played (all zero);
//   - a load (and the game's reset) replaces the store with the file's OHCR entries; the blocks' contents are then
//     the last save's, so nothing is kept from them, and every character is filled again.
// A character without a block (the guest heap had none: chars_game.cpp keeps it out of the table) is not touched here:
// its entry stays as the file had it.
// Item numbers move between runs, so a row's equipped words of non-official items are kept by item UUID (and filled
// back at this run's numbers), and so is the mastery of a non-official item (items::mastery's store, keyed by run
// id): an item that is not installed when filled stays in the entry and is written back. A stage or the character
// select gives an empty hand the bare hand (kBareHand): that is still an empty slot for the kept item.
// Seat rows: a save with no OHCR chunk (a stock save, one from before OHCR) may hold a mod character's rows in the stock
// rows 12-15, by its def id (a Mod Loader seat, as the proxy route kept them). The first Sync after such a load copies
// each of these rows that is in use into the store under a UUID of its own (SeatUuid), items by UUID; the character whose
// def id is that seat takes the entry over the first time it is filled with none of its own. One that is not installed
// yet finds it later: the entry is saved in OHCR as any other. The stock rows stay as they are. A record no package
// declares plays on its stock row: every save write renews that seat's entry, so a package that declares it later
// still brings its rows along. A file whose only entries are seat rows equal to its stock rows gets no OHCR.
// With an OHCR chunk the stock rows 12-15 are never taken (phase 1 of the fork used them as a cache for anyone).
//
// No SDK headers: unit-tested natively (src/hod/tests/test_char_rows.cpp).
#pragma once

#include <cstdint>
#include <functional>
#include <map>
#include <mutex>
#include <string>
#include <utility>
#include <vector>

#include "../ids/uuid.h"

namespace hod::chars::rows {

using ids::Uuid;

inline constexpr uint32_t kRowBytes = 290;
inline constexpr uint32_t kStockIds = 16;  // ids 1-16 have stock rows
inline constexpr uint32_t kEquipWords = 15;
inline constexpr uint32_t kHands = 2;       // slots 0 and 1: the game puts kBareHand into an empty one (sub_822248A8)
inline constexpr uint32_t kBareHand = 172;  // "Bare Knuckles", a hand with nothing chosen
inline constexpr uint32_t kSelected = 0x32C8;  // the selected character id (u8)

struct Field {
  uint32_t offset;  // id 1's field, off the save model
  uint32_t bytes;   // per id
};
inline constexpr Field kFields[9] = {{0x0028, 60}, {0x2478, 4}, {0x24B8, 4}, {0x24F8, 4}, {0x2538, 15},
                                     {0x2628, 1},  {0x2638, 200}, {0x32B8, 1}, {0x32C9, 1}};
inline constexpr uint32_t kMasteryAt = 60 + 4 + 4 + 4 + 15 + 1;  // row F inside the 290 bytes

// Rows(id): where a character id's 9 stock rows are, off the save model (ids 1-16; false for any other id). out[i] is kFields[i]'s address for this id.
bool Rows(uint32_t id, uint32_t out[9]);
// The 290 bytes of an id's rows, its block's or the stock rows (false: neither).
bool Read(uint8_t* base, uint32_t model, uint32_t id, uint8_t out[kRowBytes]);
bool Write(uint8_t* base, uint32_t model, uint32_t id, const uint8_t in[kRowBytes]);

// The UUID a seat's stock row (12-15) is stored under until its character takes it over (never a character's own).
Uuid SeatUuid(uint32_t seat);

// One character's stored rows.
struct Entry {
  std::vector<uint8_t> rows;                            // kRowBytes; non-official equipped words zero
  std::vector<std::pair<uint8_t, Uuid>> equips;         // (slot, item) of non-official equipped items
  std::vector<std::pair<Uuid, uint32_t>> mastery;       // (item, points) of non-official items
  // an entry of a newer layout: kept as it is and written back (version, payload)
  uint16_t raw_version = 0;
  std::vector<uint8_t> raw;
};

// OHCR v1, not required (a build that doesn't know it keeps it as it is), big-endian; entries:
//   character uuid[16], entry version u16, payload length u32, payload;
//   version 1's payload: rows[290], equip count u8, count x {slot u8, item uuid[16]}, mastery count u16,
//   count x {item uuid[16], points u32}.
// Decode refuses short data and an entry running past the chunk, and a version-1 payload whose counts don't match its
// length; an entry of another version is kept raw. The same character twice keeps the first.
inline constexpr uint16_t kChunkVersion = 1;
inline constexpr uint16_t kEntryVersion = 1;
std::vector<uint8_t> Encode(const std::map<Uuid, Entry>& entries);
bool Decode(const uint8_t* p, size_t n, std::map<Uuid, Entry>* out, std::string* why);

// What the store asks of the rest of the game (set by the game side; tests give fakes).
struct Hooks {
  // A non-official item id -> its UUID (false: an official item, or no UUID this run).
  std::function<bool(uint32_t id, Uuid* out)> item_uuid;
  // An item UUID -> this run's id (false: not installed).
  std::function<bool(const Uuid& u, uint32_t* id)> item_id;
  // item_uuid for an equipped word of the loaded file's stock rows 12-15: the numbering is the run's that wrote the
  // file (OHMT's, save_meta.h), not this one's. Null: item_uuid.
  std::function<bool(uint32_t id, Uuid* out)> file_item_uuid;
  // A record no package declares is in the table with this id (12-15): the stock row is in use. Null: never.
  std::function<bool(uint8_t* base, uint32_t seat)> seat_in_use;
  // An id that is dropped when it has no UUID (an extension id: its number means nothing to another run).
  std::function<bool(uint32_t id)> drop_number;
  // The mastery store (items_mastery.h) of character id `ch`: (item id, points) of every non-zero entry; and a set.
  std::function<std::vector<std::pair<uint32_t, uint32_t>>(uint32_t model, uint32_t ch)> mastery_of;
  std::function<void(uint32_t model, uint32_t ch, uint32_t id, uint32_t points)> mastery_set;
};

class Store {
 public:
  void SetHooks(Hooks h);

  // A load or the game's reset: the store is emptied (the file's OHCR entries follow through Put), the blocks'
  // contents mean nothing any more. `legacy`: the file had no OHCR chunk (its seat rows are taken, above).
  void Reset(bool legacy);
  // The file's entries (after Reset).
  void Put(std::map<Uuid, Entry> entries);

  // The table's characters now (run id -> UUID; a run id with no block is ignored). def_id_of: a character's def id
  // (for taking a seat's rows over; may be null).
  using DefIdOf = std::function<bool(const Uuid& u, uint32_t* def_id)>;
  void Sync(uint8_t* base, uint32_t model, const std::vector<std::pair<uint32_t, Uuid>>& loaded,
            const DefIdOf& def_id_of);
  // The item kept for an equipped slot because its mod is off this run (nil: none), taken out of the character's rows: the
  // skill sets and slot groups call it when they move the slot's content, and keep the item with the set or place it
  // was equipped in. Only while a block holds the character's rows.
  Uuid TakePending(const Uuid& u, uint32_t slot);
  // Keeps such an item for an empty slot. False when no block holds the character's rows.
  bool PutPending(const Uuid& u, uint32_t slot, const Uuid& item);
  // A save write: the characters' rows from their blocks (the blocks stay), then the chunk's data (empty: no entry).
  std::vector<uint8_t> WriteChunk(uint8_t* base, uint32_t model);

  // Tests and the API.
  bool Has(const Uuid& u) const;
  bool Get(const Uuid& u, Entry* out) const;
  size_t Size() const;
  // Which character's rows the run id's block holds now (false: none, or unknown since the last load).
  bool At(uint32_t run, Uuid* out) const;

 private:
  Entry KeepLocked(uint8_t* base, uint32_t model, uint32_t run, const Entry* before, bool clear, bool file_items = false);
  void TakeSeatRowsLocked(uint8_t* base, uint32_t model);
  void FillLocked(uint8_t* base, uint32_t model, uint32_t run, const Uuid& u);

  mutable std::mutex mu_;
  Hooks hooks_;
  std::map<Uuid, Entry> entries_;
  std::map<uint32_t, Uuid> at_;  // run id -> the character whose rows its block holds
  bool legacy_ = false;          // the loaded file's seat rows are not in the store yet
};

Store& Global();

}  // namespace hod::chars::rows
