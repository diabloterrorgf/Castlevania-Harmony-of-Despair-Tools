// openhod: the game's per-frame render command lists are made big enough for the grown entity table
// (T-recomp-fork-entity-rows; C-fork-entity-rows ER2: a stage with 6000 candles hung on its load page).
//
// The game records each frame's drawing as command lists that a render worker plays back (sub_826252B0: an entry is
// a u32 header, opcode << 16 | size in bytes, then its data; next = entry + size; opcode 78 calls another list by
// handle + offset, 79 returns, 80 ends). A list is a block from the game's CRT-backed allocator ([0x828F5778+0x24])
// with a handle in the table at [0x8291CFCC] (32-byte entries: +0 handle, +4 capacity in bytes, +8 bytes used, +24
// the memory object). The renderer's setup (sub_82623F78, called once at boot by sub_825C6378) makes, per frame
// (two, double buffered), one main list of cfg+204 bytes and cfg+216 sub-lists of cfg+208 bytes each. The boot config
// has 512 KiB and 4 x 1 MiB.
//
// Every recorder appends inline (cursor += size, then the header and data written) and nothing checks the capacity.
// Past its block the frame's commands run into whatever the allocator placed next; that memory is changed under them
// and the worker meets an all-zero entry (opcode 0 Clear, size 0) and plays it forever: the main thread then waits
// for the worker for good (hs stacks: 826252B0 > 826465B8 in every sample).
//
// Here:
// - the setup's port runs the game's setup with the main list's size multiplied by kScale and the sub-lists' by
//   kSubScale; the config is put back after. The sub-lists record the scene layers' pictures: ER2 recorded 1,437,224
//   bytes in one with a layer at the stock 4096 (about 350 bytes a picture). 8 MiB each hold about 20,000 pictures;
//   a frame with more goes on in further lists (listchain.h), so this size is where that starts, not a limit. The
//   table of list handles gets places for those (kMoreLists);
// - the unlock's port (sub_8261ADC8(handle, used), which stores a list's bytes used when its recording closes)
//   checks used against the list's capacity before the game's unlock: a frame list past it stops the game with a
//   log line (the stock game silently corrupted memory and hung); any other list past it is logged once. It also logs, once per size, when a frame list first
//   passes the stock size (the bytes a big stage really records, for tuning kScale).
#pragma once

#include <cstdint>

namespace hod::renderlists {

inline constexpr uint32_t kTableGlobal = 0x8291CFCC;  // the list handle table's base
inline constexpr uint32_t kEntry = 32, kEntryCap = 4, kEntryUsed = 8;
inline constexpr uint32_t kCfgMain = 204, kCfgSub = 208;  // the setup's config: main and sub-list sizes in bytes
// the setup's results: 2 frames of {main list handle, pointer to the sub-list handles}; the sub-list count
inline constexpr uint32_t kFramesGlobal = 0x8291D294, kSubCountGlobal = 0x8291D29C;
inline constexpr uint32_t kStockMain = 0x80000, kStockSub = 0x100000;  // the boot config's sizes
inline constexpr uint32_t kScale = 4;     // the main list holds the passes only, no pictures
inline constexpr uint32_t kSubScale = 8;  // the sub-lists: the scene layers' pictures; past it listchain.h
// The handle table's places (cfg+0, 64 at boot; the setup sizes the memory object table behind it from the same field):
// as many more as lists of listchain.h's smallest size (2 MiB) fit the game's address range 0x40000000-0x6FFFFFFF, for
// both sets of frame lists. 32 + 64 bytes each.
inline constexpr uint32_t kCfgLists = 0, kMoreLists = 2 * (0x30000000 / 0x200000);  // 768
inline constexpr uint32_t kMaxBytes = 0x4000000;  // a size past this (64 MiB) is left as it is
// The setup's per-frame scratch arena (+176, 1 MiB at boot; start/end at 0x8291CF54/58, reset each frame by
// sub_82624AB0). Its bump allocator sub_826152A0 has no bounds check (ours has: scratch.h). The draw path takes each scene layer's sorted
// copy from it (sub_8262AF28: 4 bytes a picture): stock at most 11 x 4096 x 4 = 176 KiB. x2 leaves room for 262,144
// pictures on top of the stock 1 MiB (T-recomp-fork-limit-draw-layer review).
inline constexpr uint32_t kCfgArena = 176, kStockArena = 0x100000, kArenaScale = 2;

// The size the setup gets for a configured main list size, and for a sub-list size (0 and very big sizes unchanged).
uint32_t Scaled(uint32_t bytes);
uint32_t ScaledSub(uint32_t bytes);
uint32_t ScaledArena(uint32_t bytes);

// The table entry of a list handle, or 0 when the handle is 0 or stale (the game's own check: entry +0 == handle).
uint32_t Entry(uint8_t* base, uint32_t handle);

// A frame list closed with more bytes recorded than its capacity: logs "render list overflow" and stops the game.
// Tests replace it.
using OverflowHandler = void (*)(uint32_t handle, uint32_t used, uint32_t cap);
void SetOverflowHandler(OverflowHandler h);

// The most bytes a frame list (a list of a scaled size) has closed with, main and sub (for logs and tools).
uint32_t HighWaterMain();
uint32_t HighWaterSub();

// The unlock's check, without the game's unlock: the overflow handler when a frame list's used > capacity (another
// list: one log line), the high-water marks and the one-time log lines. Returns false on an overflow.
bool CheckClose(uint8_t* base, uint32_t handle, uint32_t used);

}  // namespace hod::renderlists
