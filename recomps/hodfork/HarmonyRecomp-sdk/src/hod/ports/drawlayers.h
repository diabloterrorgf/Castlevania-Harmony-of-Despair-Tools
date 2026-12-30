// openhod: the renderer's scene layers hold as many pictures as guest memory allows
// (T-recomp-fork-limit-draw-layer, T-recomp-fork-enemy-list-past-500; C-fork-entity-rows ER2: 6009 candles live, only the newest ~2,048 drawn).
//
// The renderer [0x8291D9B8] has 11 scene layers (48 bytes each from +136: an MSVC vector of pointers to 8-byte
// entries {+0 picture, +4 release flag} at +136, +140 begin, +144 end, +148 capacity; +152 a critical section, used when +180 is
// set) and, per layer, a draw vector of picture pointers at [+88 + 4 * layer] (+4 begin, +8 end, +12 capacity) that the
// layer's draw (sub_8261AE30 on the render worker) copies, sorts by depth and records. Every frame (sub_82222C08):
// - the clear sub_82472688(renderer, layer list, layer) takes each entry's picture out of the draw vector
//   (sub_8261BF30: find, then shift the rest down), releases the picture when the entry's flag is set, frees the entry
//   and empties the list;
// - objects add their pictures through sub_82472DC8 > sub_82472478(picture, layer, flag): stock drops the picture
//   when the layer already holds 4096 (a candle has 2 pictures: 2,048 candles);
// - sub_82472C88 > sub_82472548 pushes each layer's pictures onto its draw vector (sub_8261BE98: drops past capacity,
//   never grows); the setup sub_82471B10 reserves each draw vector for 4096 pictures once.
//
// Here:
// - the add has no count to stop at: an entry is 8 bytes, and the list grows as the game's own does. The list is only
//   touched under the layer's lock (sub_82472DC8 and sub_82222C08 take it); no render worker reads it;
// - the push grows a full draw vector instead of dropping the picture, so the setup's reserve stays the game's 4096.
//   Why that is safe: the render workers read a draw vector only in sub_82471A18 > sub_8261AE30, a job of the frame, and
//   only between the semaphore release in sub_82631A50 and the end of sub_82631B20, which waits until every worker has
//   answered. The clear, the push and sub_82624AB0, which holds both of those calls, are made one after the other by the
//   same function, sub_82222C08, and nothing else calls them in a running game. A job holds the vector's object, never
//   its data pointer;
// - the clear's port runs the game's clear on a layer of up to 4096 pictures; past that it takes the layer's pictures
//   out of the draw vector in one pass (the stock one-at-a-time removal costs n * n / 2 moves: 72 million a frame at
//   12,000 pictures), then releases and frees the entries in the stock order. The draw vector ends as stock leaves it,
//   except for a picture that is in it twice: the stock takes every copy out but shortens the vector by one, which
//   leaves stale pointers at its end; here they are gone.
// A layer of up to 4096 pictures ends with the bytes the game's code gives. Without memory a picture is left out and
// counted (leftout.h). The frames' command lists take the extra drawing (renderlists.h).
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

namespace hod::drawlayers {

inline constexpr uint32_t kRendererGlobal = 0x8291D9B8;
inline constexpr uint32_t kLayers = 11, kLayerFirst = 136, kLayerSize = 48;  // the list: +4 begin, +8 end
inline constexpr uint32_t kDrawVecFirst = 88;                               // [renderer + 88 + 4 * layer]
inline constexpr uint32_t kStockCap = 4096;
inline constexpr uint32_t kEntryHeapGlobal = 0x828F5778 + 44;  // the heap of the entries and the lists
inline constexpr uint32_t kMostEntries = 0x3FFFFFFF;  // what the game's vector of 4-byte values can count

// Takes every copy of every nonzero picture of `pics` out of the draw vector [begin, end), in place, the others kept in
// order. Returns the new end.
uint32_t RemoveAll(uint8_t* base, uint32_t begin, uint32_t end, const uint32_t* pics, uint32_t count);

// The most pictures a layer's clear has seen (for logs and tools).
uint32_t HighWater();
// Adds a stand-in for a picture that is not built (offscreen.h): a list entry with the fields the filter, the sort and the
// record job read. `depth` is the picture's +412 as it stands in memory. False, nothing added: no memory.
// - Its place in the list is where the picture's would be: one host lock per layer gives out the place and the stand-in's
//   slot together, and sub_82472478 takes the same lock, so the list has the order in which the pictures came.
// - Slots (64 bytes, one cache line) come from blocks of the entries' heap that a layer keeps from frame to frame. Its clear
//   makes them free again without a look at each; a list grows and a block is taken only while a frame has more than any before.
// - It does not take the game's lock of the layer (sub_82472DC8), which the clear and the push hold: both run on the main
//   thread while no object draws, and only objects' draws add stand-ins.
bool AddStandIn(PPCContext& ctx, uint8_t* base, uint32_t layer, uint32_t depth, float x, float y, float z, float r);
// A new launch of the title in this process (the SDK's "Restart"): its guest memory is new, so every address kept from the
// last one is forgotten, nothing is freed.
void NewLaunch();

}  // namespace hod::drawlayers
