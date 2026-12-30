// OpenHoD: the Monster Compendium with no fixed slots (HoD Map Editor docs/research/OPENHOD_UUID_CONTENT.md §3;
// row T-recomp-fork-uuid-bestiary).
//
// The stock game keeps kills in a u32[256] array in the save model (+0x3700) indexed by enemy record index, and counts
// only records below 256. Here the Compendium is a table {enemy UUID, kills, flags, first kill time} of any length,
// in host memory, keyed by the enemy's UUID (the identity registry, src/hod/ids). The ports in
// src/hod/ports/bestiary_ports.cpp and compendium_page.cpp count and read through it; after them no generated code
// reads the array (the rescan in OPENHOD_UUID_CONTENT.md §3.2 as built).
//
// The stock array stays a mirror for indexes below 256: each count writes the entry's total there too, and the save
// write rebuilds it in full from the table (an enemy in several packages: the total at its first record, 0 at the others), so the save's stock block stays a valid stock save in this run's
// numbering (the converter needs that) and any reader the rescan missed still sees stock values.
//
// Thread safety: every function takes the table's lock. The game calls the ports on its own thread; the save runs on
// another.
#pragma once

#include <cstddef>
#include <cstdint>
#include <vector>

#include "ids/uuid.h"

namespace hod::bestiary {

inline constexpr uint32_t kKillCap = 999999;  // the game's cap (lis 15; ori 16959)
inline constexpr uint32_t kStockSlots = 256;  // the stock array's length
inline constexpr uint32_t kKillsOffset = 14080;  // the array in the save model (gamestate + 4120 + 0x3700)
inline constexpr uint32_t kFlagSeen = 1u << 0;
inline constexpr uint32_t kFlagHard = 1u << 1;  // killed at least once on hard (GameData+0xFC4 = 1 at the kill)
inline constexpr uint32_t kOhenEntryBytes = 28;  // uuid[16], kills u32, flags u32, first_kill_time u32 (big-endian)
inline constexpr uint16_t kOhenVersion = 1;

struct Entry {
  ids::Uuid uuid;
  uint32_t kills = 0;
  uint32_t flags = 0;  // kFlag*; bits 2-31 reserved and kept as read
  uint32_t first_kill_time = 0;  // UTC seconds of the first counted kill, 0 = none
};

// Where record indexes and UUIDs meet: the registry by default; tests set their own.
struct Resolver {
  bool (*uuid_of)(uint32_t record, ids::Uuid* out);
  bool (*index_of)(const ids::Uuid& u, uint32_t* record);
  bool (*official)(uint32_t record);
};
void SetResolver(const Resolver* r);  // nullptr: the registry
void SetClock(uint32_t (*now)());     // nullptr: the system clock

// ---- the game side (the ports). `kills_array` is the guest address of the stock array (model + kKillsOffset).

// One kill of record `record` (sub_8224B910's result; 0xFFFFFFFF = not found: not counted, as stock). Adds 1 to the
// entry (capped), sets seen and the first kill time, mirrors below 256. With no UUID for the record (the registry not
// built yet) it counts as stock: the array only, below 256. `hard`: the game's difficulty was hard (sets kFlagHard).
// Returns the new count (0 when not counted).
uint32_t CountKill(uint8_t* base, uint32_t kills_array, uint32_t record, bool hard = false);
// The kills the Compendium shows for record `record` (stock: kills[r] for r < 256, else 0).
uint32_t KillsOf(uint8_t* base, uint32_t kills_array, uint32_t record);
// Seen (an enemy of the record shared a room with a local player: bestiary_seen.cpp). Counted kills set it too. Seeds
// the table first like the other game-side calls, so a mark before the first kill is kept. No UUID: not recorded.
void MarkSeen(uint8_t* base, uint32_t kills_array, uint32_t record);
// The entry's flags for record `record` (0: no entry or no UUID).
uint32_t FlagsOf(uint8_t* base, uint32_t kills_array, uint32_t record);
// The list shows a seen entry that was never defeated by name (harmony.compendium_seen, off by default: stock's look).
// The app gives the setting's reader (nullptr: off); the Compendium list port asks each time it builds the list.
void SetShowSeenSource(bool (*source)());
bool ShowSeen();

// ---- the save side (the save port's load and write; the OHEN chunk, OPENHOD_UUID_CONTENT.md §4.3 step 5).

// Until a save port drives these, CountKill / KillsOf seed the table from the array the same way whenever the array
// is not what the table last read or wrote (another save loaded, a new game): the stock load's counts are never
// overwritten.
// Load, after the stock block is in the model: clears the table and seeds one entry per official record with
// kills from the array. A non-official slot below 256 with a count is kept where it is ("legacy": the numbering of the
// run that wrote the save) until a chunk or a resolved use claims it.
void LoadBegin(const uint8_t* base, uint32_t kills_array);
// The OHEN chunk: official UUIDs take the larger kill count of chunk and array, flags and time from the chunk; any
// other UUID is taken as it is (dormant until its record is installed). false: malformed (the chunk is required, so
// the save is refused).
bool LoadChunk(const uint8_t* data, size_t size);
// Load step 7 (OHMT.numbers): the count at old number `slot` (< 256) in the stock block belongs to `u`. Taken at
// LoadEnd only when this load's OHEN had no entry for `u` (the chunk's entry wins: they were written together).
void LoadLegacy(uint32_t slot, const ids::Uuid& u);
// The package slot `slot`'s record was in when the save was written isn't there now, or isn't known: its count may be
// another enemy's, so it is not added to an entry (the larger one counts, as ever). Before LoadEnd.
void LoadMoved(uint32_t slot);
// End of load: the claimed slots (LoadLegacy) are counted into their entries; every legacy slot left stays at its
// number, as on the proxy route, with or without `numbered` (the save has OHMT): a number OHMT does not name had no
// UUID when the file was written, so the game read the count at its number. Such a slot's count is added to the entry of
// its record's UUID once that is known (an enemy in two packages: an older build counted the second one apart). Then the
// array is rebuilt (RebuildStock).
void LoadEnd(uint8_t* base, uint32_t kills_array, bool numbered);

// Write step 1: the array below 256 from the table (zero where no resolved entry; legacy slots kept).
void RebuildStock(uint8_t* base, uint32_t kills_array);
// Write step 3/4: the OHEN chunk's data, every entry with any state (resolved and dormant), in table order.
std::vector<uint8_t> EncodeChunk();

// ---- a replay (its start puts the recording's kill array into the model, its end the player's back: items_replay.cpp).
// Hold, before the start: the table as it is, put aside. Meanwhile the table is the recording's. Release, after the end: the
// held table again. Without them the changed array would look like another save, and every count the array has no room
// for (enemies past record 255, enemies not installed), with every "seen" and first kill time, would be gone from the next
// save. Held twice: the first stays. Release with nothing held does nothing.
void Hold();
void Release();
// The last Release's table once more (the array too, first): what was counted between the replay's end and its stage's end
// goes (items_replay.h PutBackAgain). Until Hold, ForgetReleased or a load; else it does nothing.
void ReleaseAgain();
void ForgetReleased();

// ---- reads (tests, the game API)
std::vector<Entry> Snapshot();
// Entries whose UUID no installed record has (kept in the save, not listed).
size_t DormantCount();
// Empty table, no legacy slots, not seeded: the next game-side use seeds it from the array again (a new game's reset
// zeroes the array first).
void Reset();

}  // namespace hod::bestiary
