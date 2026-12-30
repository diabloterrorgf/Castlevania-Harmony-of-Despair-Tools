// openhod: Select a Chapter with room for every stage (T-recomp-fork-stage-list-99; LEVEL_EDITOR_FORK_SOURCE.md §2
// row 10).
//
// The game's Select a Chapter object (the book page factory sub_82417E48 allocates it, ctor sub_824142B0, release
// sub_82414780) is 924 bytes:
//   +120  32 thumbnail slots of 24 bytes, slot i for the stage list's entry i (the release and setup loops walk the
//         stage manager's list, 0x8291D9C8 +204/+208, one slot per entry, with no bound)
//   +884  the two difficulties' lists of {chapter, stage index}: per difficulty 16 bytes (+888 + 16d: +892 begin,
//         +896 end, +900 capacity), then +920 the parent page
// So a stage list of more than 32 entries writes slots over the lists and the parent pointer.
//
// The change: the object has as many slots as the stage list has entries when the page is made (at least the stock
// 32), and everything after the slots moves up by 24 bytes per slot over 32. The functions that read the fields after
// the slots (the 10 below, copy-ports in chapters_gen.cpp by make_ports.py; the allocation in page_factory.inc by
// gen_copyport.py) add Shift(object) to those offsets, and the ctor and release loops count Slots(object). With 32 or
// fewer stages Slots is 32, Shift 0 and the allocation the stock 924 bytes: the layout is the game's.
//   sub_82417E48 (factory: the allocation), 824142B0 (ctor), 82414780 (release), 82414380 (setup), 82414180 (the
//   per-frame step: the parent), 82414908 (update), 82415010 (draw), 82415780 (score panel), 824159E0, 82415AF8 (the
//   lists' build)
// Each slot holds its stage's map picture, and the setup asks for all of them (sub_824760C0), though the draw shows the picked
// row's only, and nothing while it is not here yet. With more than 32 stages the setup asks for none: the per-frame step
// asks for the picked row's and its neighbours', and the ones shown longest ago go (ShowPictures; T-recomp-fork-nolimit-
// chapters step 7), so that hundreds of levels take no more memory than a few.
// The slot count is the object's own (kept here from the ctor until the release), so it never depends on a count read
// later.
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

namespace hod::stagelist {

inline constexpr uint32_t kStockSlots = 32;
inline constexpr uint32_t kSlotBytes = 24;
inline constexpr uint32_t kStockBytes = 924;
// the stage manager (its list of stages: +204 begin, +208 end, u32 entries)
inline constexpr uint32_t kStageMgrGlobal = 0x8291D9C8, kStagesBegin = 204, kStagesEnd = 208;

// Slots for a stage list of `stages` entries (at least 32) and the object's size with them.
uint32_t SlotsFor(uint32_t stages);
uint32_t BytesFor(uint32_t slots);

// The stage list's entry count now (0 when the stage manager does not exist).
uint32_t StageCount(uint8_t* base);

// The page factory's allocation: the size for the stage list now, whose slot count the next Made() takes.
uint32_t Allocating(uint8_t* base);
// The ctor (r3 = the object): the object gets the slot count of the allocation before it (the stock 32 when none).
void Made(uint32_t object);
// The release, at its end: the object's count forgotten.
void Released(uint32_t object);

// The object's slot count (32 for an object this file does not know) and how far its fields after the slots moved.
uint32_t Slots(uint32_t object);
uint32_t Shift(uint32_t object);

// Whether this object's pictures are asked for when they are shown (more slots than the game's 32).
bool PicturesWhenShown(uint32_t object);
inline constexpr uint32_t kPicturesKept = 12;  // the last ones shown
// The per-frame step (its registers stay as they are): the picked row's picture and its neighbours'.
void ShowPictures(const PPCContext& ctx, uint8_t* base, uint32_t object);

// The setup's difficulty (the game's data at `game`, +4036: 1 Hard). A direct start (Play on Hard, --play.difficulty)
// may leave Hard on while the save has not opened it; the page then had an empty list, closed at once, and only the
// open Hard could switch it back. In a local game (+4038) with Hard locked (the object's +112, just set): Normal, also in
// the game's data. A session's difficulty is its host's and stays.
uint32_t OpenDifficulty(uint8_t* base, uint32_t object, uint32_t game);

// Tests: forget every object.
void ResetForTest();

}  // namespace hod::stagelist
