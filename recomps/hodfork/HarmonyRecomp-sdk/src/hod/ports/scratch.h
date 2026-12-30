// openhod: the end of the frame's scratch memory is checked (T-recomp-fork-enemy-list-past-500).
//
// The render workers take short-lived memory (the layers' sorted copies, 4 bytes a picture) from one block by moving a
// cursor (sub_826152A0; the block's start, end and cursor at 0x8291CF54 / 58 / 5C, set back at every frame's start by
// sub_82624AB0). The game never looks at the end: past it the copies run into whatever lies behind. The block is 2 MiB
// (renderlists.h), which 524,288 pictures fill. Here a piece past the end is a block of its own: from the renderer's
// allocator, or from memory the game never uses (guestroom.h). They are freed at the next frame's start. With no memory
// for a layer's copy its pictures are left out and counted (leftout.h).
// The four other takers (the effect recorder sub_8261C550's vectors) have no way to do without; they ask for a few KiB.
#pragma once

#include <cstdint>

struct PPCContext;

namespace hod::scratch {

inline constexpr uint32_t kStartGlobal = 0x8291CF54, kEndGlobal = 0x8291CF58;

// The main thread, the workers asleep: the last frame's own blocks are freed.
void FrameBegin(PPCContext& ctx, uint8_t* base);
// The blocks of this frame (tests)
uint32_t Blocks();
// A new launch of the title in this process (the SDK's "Restart"): its guest memory is new, so every address kept from the
// last one is forgotten, nothing is freed.
void NewLaunch();

}  // namespace hod::scratch
