// openhod: guest memory for the object heaps' extra blocks that the game itself never uses
// (T-recomp-fork-enemy-list-past-500).
//
// The game takes all its memory from 0x40000000-0x6FFFFFFF (the runtime's 64 KiB page heap) and every commit of it
// counts against the title memory budget, when there is one (title_memory_mb: 480 MiB in the SDK, none in OpenHoD since the
// crash of 2026-12-16, harmonyrecomp_app.h). The 4 KiB page heap below it is free but for a small
// runtime workspace. A mod chapter's extra object blocks come from here, outside that budget, in this order:
//   1. 0x01000000-0x2FFFFFFF. Not below 16 MiB: a write through a null pointer plus an offset keeps faulting there
//      instead of landing in a live object;
//   2. 0x77000000-0x7EFEFFFF, the top 128 MiB of the guest thread-stack range 0x70000000-0x7EFFFFFF but its last 64 KiB
//      (T-recomp-fork-objheap-stack-range): 0x7F000000 up is the writable view of the GPU's physical memory, so an
//      overrun past a block faults there instead. The SDK takes stacks bottom-up from 0x70000000 (guest_stack.cpp, first
//      fit) and this range is taken top-down, in one page table, so the two never overlap, and stacks keep the 112 MiB
//      below 0x77000000 whatever is taken here. The game's 13 thread starts and the runtime's host threads need about
//      7 MiB of stacks by their sizes (the highest stack pointer seen in a run: 0x7026F770, 2.4 MiB in). Not for
//      modules: code stays out of the stack range;
//   3. 0x40000000-0x6FFFFFFF, leaving Floor() bytes for the game's own heap (the renderer's packets, names, textures);
//   4. 0x34000000-0x3FFFFFFF last: the runtime's system heap (kernel objects) grows upward from 0x30000000 and keeps
//      at least 64 MiB.
// These are the bounds of the guest's address space as the runtime divides it, not a count of anything.
//
// The policy is plain code over Host, so the tests run it on a fake address space. All calls are thread-safe.
#pragma once

#include <cstdint>

namespace hod::guestroom {

struct Range {
  uint32_t lo, hi;  // [lo, hi)
  bool game;        // the game's own heap: Floor() stays free
  bool modules = true;  // modules that run at any address may be placed here too (host.cpp)
};
inline constexpr Range kRanges[] = {{0x01000000, 0x30000000, false},
                                    {0x77000000, 0x7EFF0000, false, false},
                                    {0x40000000, 0x70000000, true},
                                    {0x34000000, 0x40000000, false}};
inline constexpr uint32_t kUnit = 0x10000;            // block sizes and places: whole 64 KiB pages
inline constexpr uint32_t kGameFloor = 128u << 20;    // what the game's own heap keeps at most (less when its budget is)
inline constexpr uint32_t kLeastPiece = 1u << 20;     // a smaller free piece is not counted as room

struct Host {
  // one committed, readable and writable block inside [lo, hi), outside the title budget, from the top down
  bool (*take)(uint32_t lo, uint32_t hi, uint32_t bytes, uint32_t* out);
  void (*give)(uint32_t address);
  // the run of same-state pages at `address`: its size from there, and whether it is free. False: not readable
  bool (*region)(uint32_t address, uint32_t* bytes, bool* free);
  // the bytes the game may still commit under its budget (UINT32_MAX: no budget)
  uint32_t (*budget_left)();
  // the same block at exactly `address` (whole kUnits), when all of it is free
  bool (*take_at)(uint32_t address, uint32_t bytes) = nullptr;
};
void SetHost(const Host& h);  // (tests; the game's own is set by guestroom_game.cpp)

uint32_t Floor();
// A block of `bytes` (rounded up to kUnit), or 0.
uint32_t Take(uint32_t bytes);
void Give(uint32_t address);

// Two tables the game indexes with the same number, record k at base + k * size in each, get `count` more records from
// one number on, without moving: a number k >= first at which count * size bytes are free in both (the sums are the
// guest's, 32 bits, so they may wrap; k + count stays under 2^31). The low third of the first range is tried first,
// then every range the game does not use, then the game's own too, over its floor. The units under both are taken
// (blocks: their starts, for Give; what is in them is not said). kNoPlace: none.
struct Table {
  uint32_t base, size;
};
inline constexpr uint32_t kNoPlace = 0xFFFFFFFFu;
uint32_t TakePlaces(const Table (&tables)[2], uint32_t first, uint32_t count, uint32_t (&blocks)[2]);
// The bytes Take can still give in pieces of kLeastPiece or more. Cached: worked out again after a Take or Give and
// on `fresh` (the page tables are long to walk).
uint64_t Left(bool fresh = false);
// What is free now, in bytes: outside the game's range (pieces of kLeastPiece or more), in it (everything, and the pieces
// of kLeastPiece or more), what of it stays the game's, and its budget's rest (UINT32_MAX: no budget). Walks the page tables.
struct Free {
  uint64_t outside = 0, game = 0, game_pieces = 0;
  uint32_t floor = 0, budget = 0;
};
Free Look();
// A new launch of the title in this process (the SDK's "Restart"): its guest memory is new, so every address kept from the
// last one is forgotten, nothing is freed.
void NewLaunch();

}  // namespace hod::guestroom
