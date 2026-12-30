// openhod: the object heaps grow (T-recomp-fork-heap-expandable; FORK_HEAP_AND_CHAPTERS_DESIGN.md §1.4).
//
// The game's object heaps are instances of one class (vtable 0x821E0470, constructor sub_825C30F0, built three times
// at boot: 4, 24 and 4 MiB, kept at 0x828F5778 +0x20 / +0x2C / +0x30). Each takes one block from its parent allocator
// ([0x828F5778 + 4], through the game's generic sub_825FC4B0) and builds one inner heap in it (sub_825F3FA0: a dlmalloc
// mspace with a small object of its own at the block's start: vtable 0x821F6428, mspace pointer at +40, tag at +48).
//   class: +12 block size, +24 / +28 / +32 counters (live, allocs, frees), +36 the block, +40 the inner heap.
//   outer methods: alloc sub_825C3310(this, size, align u16, r6) counts and tail-calls the inner heap's vtable +8;
//   free sub_825C3358(this, ptr) calls the inner heap's +20 and counts; the destructor sub_825C31B8 calls the inner
//   heap's +0 and gives the block back (sub_825FC588). Lock / unlock (+16 / +20) are the class's own critical section;
//   the generic sub_825FC4B0 / sub_825FC588 hold it around alloc and free.
// The inner heap's alloc (sub_825F7418, memalign; sub_825F7380, malloc) does not fail: when the mspace has no room it
// calls sub_825F62A8, which formats a message and executes `twi 31` (an unconditional trap): the game stops. So a
// full object heap ends the game today.
//
// This file:
// - ports the inner heap's two allocs with one change: when the mspace has no room they return 0 (no trap). Every
//   other call is the game's code (same mspace call, same header).
// - wraps the class's alloc: the game's own code first (block 0, counters); when it returns 0, the instance's extra
//   inner heaps in turn; when none has room, one more block from the same parent with the same call the constructor
//   makes, and one more inner heap in it built by the game's own sub_825F3FA0. Extra blocks are at least the
//   instance's own block size.
// - wraps the class's free: a pointer inside an extra block is freed by that inner heap (through its vtable, as the
//   game's free does) with the game's counting; any other pointer goes to the game's code. An extra block left with
//   nothing in it is given back as the destructor gives back block 0 (inner +0, then sub_825FC588).
// - wraps the destructor: the instance's extra blocks first, then the game's code.
// In a mod chapter (BeginStage(true) .. EndStage) the extra blocks come from guest memory the game never uses
// (guestroom.h), not from the parent: the parent's memory counts against the title budget, and the renderer needs it.
// Their size grows with the heap, and an empty one is kept until the stage ends (else a block holding one object would
// be given back and made again at every spawn). HasRoom answers whether a heap can still take a given amount, for the
// spawns' admission (levelrules). An official chapter and the menus never reach any of this: the parent, as before.
// The statistics method (sub_825C3248) is unchanged: it reports block 0 (its size and its inner heap's figures).
#pragma once

#include <cstdint>
#include <vector>

struct PPCContext;

namespace hod::objheap {

inline constexpr uint32_t kParentTable = 0x828F5778;  // +4: the parent allocator the constructor uses
inline constexpr uint32_t kHeapA = 0x20, kHeapObjects = 0x2C, kHeapEffects = 0x30;  // [kParentTable + x]: the instances
inline constexpr uint32_t kBlockStep = 128u << 20;    // a mod chapter's extra blocks: a quarter of the heap, up to this
inline constexpr uint32_t kGrowSlack = 0x10000;       // room for the mspace's own records in an extra block

struct Extra {
  uint32_t owner;  // the class instance
  uint32_t block;  // from sub_825FC4B0 (the inner heap's object is at its start)
  uint32_t bytes;
  uint32_t inner;
  uint32_t live;   // allocations from it not yet freed
  bool host = false;  // from guestroom::Take, not from the parent
};

// The size of the extra block a request of `size` at `align` grows an instance with block-0 size `own` by.
uint32_t GrowSize(uint32_t own, uint32_t size, uint32_t align);

// The size of a mod chapter's extra block for an instance that now holds `total` bytes in all its blocks.
uint32_t GrowSizeMod(uint64_t total, uint32_t own, uint32_t size, uint32_t align);

// The stage's start (mod: not an official chapter) and end. The end gives back the empty blocks kept; the others go
// as their last object is freed.
void BeginStage(bool mod);
void EndStage(PPCContext& ctx, uint8_t* base);
bool ModStage();

// Whether the instance at [kParentTable + slot] can take one piece of `piece` bytes and `total` bytes in all, in its
// blocks and in what guestroom can still give. Grows the heap by a block when no block has the piece. Only in a mod
// stage (else true). On the game's thread; every register is put back.
bool HasRoom(PPCContext& ctx, uint8_t* base, uint32_t slot, uint32_t piece, uint64_t total);

// The blocks of the instance at [kParentTable + slot], their bytes in all and its live allocations (the class's own +24).
struct Totals {
  uint64_t bytes = 0;
  uint32_t blocks = 0, live = 0;
};
Totals HeapTotals(uint8_t* base, uint32_t slot);

// The extra blocks in use, for the log and the tests.
std::vector<Extra> Extras();
// How many times an inner heap's alloc found no room and returned 0 instead of the game's trap.
uint64_t NoRoomCount();
// Forgets every extra block without giving it back (tests: a new fake memory).
// A new launch of the title in this process (the SDK's "Restart"): its guest memory is new, so every address kept from the
// last one is forgotten, nothing is freed.
void NewLaunch();

}  // namespace hod::objheap
