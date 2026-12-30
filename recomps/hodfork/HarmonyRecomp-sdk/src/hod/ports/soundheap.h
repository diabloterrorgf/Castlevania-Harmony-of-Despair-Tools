// openhod: the sound heap grows (T-recomp-fork-heap-expandable; FORK_HEAP_AND_CHAPTERS_DESIGN.md §1.3).
//
// The game's sound heap is one 16 MiB physical block (sub_82221030 allocates it, sub_82590ED0 sets it up) with a
// record at 0x8291CB24 {base, end, region count} and up to 4 region records of 20 bytes from 0x8291CB30 {start, end,
// block count, size, first block}. Each region holds a list of 0x18-byte block headers {prev, next, data, size,
// align, used byte at +20}. The game allocates (sub_82590AC8) from region 0 only and fails when region 0 has no free
// block big enough: a bank that does not fit is not loaded.
//
// This file replaces the game's allocator functions with C++ ports of the same code (REX_HOOK_RAW): region 0 is
// served exactly as the game does, and when it can't serve a request the heap takes one more physical block (the
// game's own XPhysicalAlloc call, sub_826559D0) and serves it from there. Each extra block starts with its own region
// record, then the game's block list (formatted as sub_82590990 formats a region). The free (sub_82590B58) frees in
// the game's regions as the game does, then in the extra blocks, and gives an extra block back (sub_82655A58,
// XPhysicalFree) once it is wholly free. The game's record and region table are never given extra entries.
//
// Replaced: sub_82590AC8 (alloc) and sub_82590B58 (free). sub_82590C98 / sub_82590D98 (carve from the bottom / top)
// read region 0 from the globals; their ports take the region as an argument and are called only by the ported
// alloc (the game calls them from nowhere else). sub_82590990 and sub_82590ED0 are unchanged. Four places where the
// game's own allocator corrupts its heap are fixed (soundheap.cpp); everything else is the game's code.
#pragma once

#include <cstdint>
#include <vector>

namespace hod::soundheap {

inline constexpr uint32_t kRecord = 0x8291CB24;   // {base, end, region count}
inline constexpr uint32_t kRegions = 0x8291CB30;  // 4 x 20 bytes
inline constexpr uint32_t kRegionSize = 20;
inline constexpr uint32_t kHeader = 0x18;
inline constexpr uint32_t kExtraRecord = 0x20;  // an extra block's own region record (20 bytes, padded)
inline constexpr uint32_t kGrowMin = 16u << 20;  // an extra block is at least the stock heap's size
inline constexpr uint32_t kGrowAlign = 2048;     // the alignment the game passes for its own heap block

// The ports, on guest memory at `base` (big-endian). Each returns what the game's function returns in r3.
uint32_t LargestFree(uint8_t* base, uint32_t region);
uint32_t CarveBottom(uint8_t* base, uint32_t region, uint32_t size, uint32_t align);  // sub_82590C98
uint32_t CarveTop(uint8_t* base, uint32_t region, uint32_t size, uint32_t align);     // sub_82590D98
void FormatRegion(uint8_t* base, uint32_t region, uint32_t start, uint32_t end);     // as sub_82590990, count 0

// The size of the extra block a request of `size` bytes at `align` grows the heap by.
uint32_t GrowSize(uint32_t size, uint32_t align);

// The extra blocks in use (their base addresses = their region records), for the log and the tests.
std::vector<uint32_t> ExtraBlocks();
// How many times the port avoided a corruption of the game's allocator (soundheap.cpp's comment).
uint64_t FixCount();
// Forgets every extra block without giving it back (tests: a new fake memory).
void ResetForTest();
// A new launch of the title in this process (the SDK's "Restart"): its guest memory is new, so every address kept from the
// last one is forgotten, nothing is freed.
void NewLaunch();

}  // namespace hod::soundheap
