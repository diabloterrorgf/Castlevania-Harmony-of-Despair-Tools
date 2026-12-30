// openhod: the game's file table grows while the game runs (T-recomp-fork-limit-file-table,
// T-recomp-fork-nolimit-file-table; FORK_HEAP_AND_CHAPTERS_DESIGN.md §1.6; RE notes FORK_FILE_TABLE_RE.md).
//
// The game makes one file table at boot (sub_82221030 calls sub_825B45E0(table, 0x800) and keeps it at 0x8291D9E8):
// two record vectors in heap A, 52 and 144 bytes per record, and a free list that hands out record ids in order. A
// stage that loads more than 2048 files gets no record (id -1) and the game's take-a-record paths then wrote records
// at index -1, before the vectors.
//
// The vectors can't move: the table's own loader and release workers keep record pointers across an unlock. And about
// 165 functions find a record as `begin + id * 52` (its name: `begin + id * 144`), so a record must be where that sum
// says. Further blocks can be: an id is any number (32 bits wherever the game keeps one, and only -1 means something),
// and the sum wraps at 32 bits. So when the free list is empty, More looks for a number k from which kMore records fit
// into free guest memory at both sums (guestroom::TakePlaces), takes that memory and puts k .. k + kMore - 1 on the free
// list. Nothing that exists moves and no reader changes; a block's ids just don't follow the last one's.
//
// The first kRecords are made at boot as before (the constructor port), so a stage with fewer files never comes here.
// Blocks stay for the next stages (their records come back to the free list, as all do). When no memory is left either,
// the take-a-record copies (chapters_gen.cpp, make_ports.py) return -1 without the stray writes: that file isn't loaded.
#pragma once

#include <cstdint>

namespace hod::filetable {

inline constexpr uint32_t kStockRecords = 0x800;
inline constexpr uint32_t kRecords = 0x4000;  // made at boot: 196 bytes each, about 3 MiB of heap A
inline constexpr uint32_t kMore = 0x1000;     // a further block: about 0.8 MiB
inline constexpr uint32_t kTableGlobal = 0x8291D9E8;  // the table object; its +0 is the record count (all blocks)

// the table's fields: the records' and the names' first element, the free list's head (an id, -1: none)
inline constexpr uint32_t kBegin = 8, kNames = 24, kFreeHead = 120;
inline constexpr uint32_t kRecord = 52, kName = 144;
inline constexpr uint32_t kNextFree = 44;  // a record's

// The count the table is made with: the game's, raised to kRecords.
uint32_t RecordsFor(uint32_t game_count);

// The free list is empty: one more block. Takes its first record off the list and returns its id; -1 (counted, one log
// line) when no memory is left. Under the table's lock, as every use of the free list.
int32_t More(uint8_t* base, uint32_t table);
uint32_t FullCount();

}  // namespace hod::filetable
