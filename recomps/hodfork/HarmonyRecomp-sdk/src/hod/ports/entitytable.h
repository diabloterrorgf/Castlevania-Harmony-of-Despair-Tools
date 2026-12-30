// openhod: the game's entity handle table grows in place (T-recomp-fork-entity-rows; HoD Tools
// docs/research/OPENHOD_OBJECT_REGISTRY_RE.md §2-§5).
//
// Every live game object (players, enemies, shots, effects, ...) takes a row of the entity manager's handle table
// (mgr = [0x8291D9F0]; an MSVC vector of 16-byte rows at mgr+168: +172 begin, +176 end, +180 capacity; free list head
// +184 / tail +188, row +0xC the next free row). The game makes 4096 rows at each reset (sub_825BE978) and its take
// (sub_825BEAE8) has no empty check: the 4096th live object wrote guest 0x0000000C and got a garbage handle.
//
// Here the table grows without ever moving:
// - the reset's port reserves kMaxRows rows of capacity once (the first reset runs in the manager's constructor
//   with nothing live: one block of heap A, from the vector's own insert so its destructor frees it), then runs the
//   game's reset (4096 rows, the stock free list; the rows past 4096 are cut off, capacity kept). The give-back
//   (sub_825BE380) frees row `handle & 0xFFFF` with no check, so a row past 4096 is as safe as a stock row: every
//   object is gone before a reset, as in the stock game;
// - the take's port, under the manager's lock, appends kChunkRows rows at `end` (inside the reserved block) when the
//   head is the last free row, links them after the tail and stores the new `end` last (walkers read `end` without
//   the lock), then runs the game's take (its mid-asm hook entity_alloc included).
// Rows 1..4095 are handed out in the stock order, so a stage under 4096 live objects sees the stock handles. A row's
// index is 16 bits in every decoder (453 of 454 exe functions), so 65,536 rows are the ceiling of the game's handles;
// the last one stays unused (its first handle would be 0x0000FFFF, its last 0xFFFFFFFF). The take cannot refuse: none
// of its callers tests the handle, and handle 0 names row 0. So the enemies' admission (levelrules) asks FreeRows
// first and leaves rows for shots and effects; when those use up the rest too, the take stops the game with a log
// line (the stock game silently corrupted memory there).
#pragma once

#include <cstdint>

namespace hod::entitytable {

inline constexpr uint32_t kMgrGlobal = 0x8291D9F0;
inline constexpr uint32_t kStockRows = 0x1000;
inline constexpr uint32_t kMaxRows = 0xFFFF;      // the 16-bit row index, less its last value: 1 MiB of heap A
inline constexpr uint32_t kChunkRows = 256;

// the manager's fields
inline constexpr uint32_t kCs = 136, kLocked = 164, kVec = 168, kBegin = 172, kEnd = 176, kCap = 180, kHead = 184,
                          kTail = 188, kRow = 16, kRowNext = 12;

// The take is about to hand out the last free row (or none is left): appends up to kChunkRows rows at `end`, inside the
// capacity (at most kMaxRows rows), and links them after the tail. Under the manager's lock. False when nothing could
// be appended and the head is the last free row (or none).
bool Grow(uint8_t* base, uint32_t mgr);

// The table's rows now (end - begin) and its capacity in rows.
uint32_t Rows(uint8_t* base, uint32_t mgr);
uint32_t CapacityRows(uint8_t* base, uint32_t mgr);

// The rows still to be had: kMaxRows without row 0 and the live objects' rows (counted by the take and the give-back).
uint32_t LiveRows();
uint32_t FreeRows();

// The table is used up (Grow false): logs "entity table full" and stops the game. Tests replace it.
using FullHandler = void (*)(uint32_t rows);
void SetFullHandler(FullHandler h);
void Full(uint32_t rows);

// How many rows the high-water mark reached (for logs and tools).
uint32_t HighWater();

}  // namespace hod::entitytable
