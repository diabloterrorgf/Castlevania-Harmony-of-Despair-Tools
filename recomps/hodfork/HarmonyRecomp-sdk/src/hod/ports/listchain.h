// openhod: a frame's command lists go on in more lists when one is full (T-recomp-fork-enemy-list-past-500).
//
// Four render workers record the frame's jobs, each into its own sub-list (renderlists.h: 8 MiB). A worker takes whole
// jobs from one queue, so one of them may record the biggest layer alone: at 360-370 bytes a picture a list is full at
// about 22,800. Here a worker that comes near the end goes on in another list, and the first one calls it.
//
// - How playback follows. The list format has a call (op 78 {handle, offset}) and a return (op 79). Playback
//   (sub_82624F00) keeps its calls in 8 places with no check: 1 guard, the main list, the job's list, so 5 more. That
//   would only bound lists that call each other in a row. They do not have to: the list a job starts in (its trunk)
//   calls every further list of that job itself, and each returns to it. The depth is the main list + the trunk + one,
//   whatever the number of lists. A call is 12 bytes in the trunk's reserve, so about 87,000 lists: memory ends first.
// - The reserve. A worker leaves a list when less than kReserve is left, and takes a new one at a job's start by the
//   same test. Recorders other than the pictures' write into the list without looking at its end, and the game gave a
//   worker 1 MiB for a whole frame; so that is what they always find. Without another list a worker's pictures stop at
//   the reserve and are counted (leftout.h); the rest of the frame is drawn.
// - Who makes the lists: the main thread, in the frame's start (sub_82631A50, before it wakes the workers). The game's
//   list maker frees graphics resources when its table is empty, which no worker may do. How many: from the frame's
//   own jobs. The exact upper bound of every picture's commands is added up; the lists a worker leaves are full up to
//   the reserve, so the frame cannot run out while H + sum(Hi) covers it (H, Hi: what a list holds before the reserve).
// - Reuse. The game has two sets of frame lists and records into the set whose playback is over (sub_82624928 waits for
//   its fence before it changes sets). The further lists are kept per set in the same way. They go back to the game
//   when the stage is over and a frame does not need them.
// - Threads: the workers sleep from the end of sub_82631B20 to the semaphore release at the end of sub_82631A50. The
//   main thread makes, resets and releases lists only in between; in the frame a worker only takes the next ready one.
// A frame that fits the game's lists records the same bytes as before.
#pragma once

#include <cstdint>

struct PPCContext;

namespace hod::listchain {

inline constexpr uint32_t kReserve = 0x100000;  // the game's sub-list size: what its unchecked recorders may use
inline constexpr uint32_t kLeastList = 2 * kReserve;
// a recorder: its state's writer at +436 {begin, end, cursor, handle}, +480 to the next worker's
inline constexpr uint32_t kWriter = 436, kRecorderSize = 480;
inline constexpr uint32_t kRecordersGlobal = 0x8291DEF4, kWorkersGlobal = 0x8291DEF8;
inline constexpr uint32_t kFrameIndexGlobal = 0x8291D07C;  // 0 / 1: the set being recorded
inline constexpr uint32_t kFrameListsGlobal = 0x8291D298;  // -> {main list, -> the sub-lists' handles}
inline constexpr uint32_t kPassesGlobal = 0x8291DED4;      // the pass table: +52 / +56 the pass entries
// the free places of the list table and of the memory object table behind it: list heads, empty when +4 is the head
inline constexpr uint32_t kFreeLists = 0x8291CFD0, kFreeObjects = 0x8291D1B8;
inline constexpr uint32_t kLayerJob = 0x82471A18;  // a job's method (vtable +0) that draws a vector of pictures (+172)

// The free pages of the game's memory in bytes, where a further list comes from (guestroom_game.cpp; null in the tests: not
// asked). A list is only made when kLeavePages stay: the game's own big blocks come from the same pages.
inline uint64_t (*g_free_pages)() = nullptr;
inline constexpr uint64_t kLeavePages = 32u << 20;

// The most command bytes sub_8261B508 records for a picture.
uint32_t PictureBytes(uint8_t* base, uint32_t picture);

// The main thread, with the passes of the frame final and the workers asleep
void FrameBegin(PPCContext& ctx, uint8_t* base);
// The main thread, the frame recorded
void FrameEnd();
// A worker, before a job is put into its list: false when it has no list at all (the job is left out)
bool JobStart(PPCContext& ctx, uint8_t* base, uint32_t recorder);
// A worker, the job and its return recorded
void JobEnd(PPCContext& ctx, uint8_t* base, uint32_t recorder);
// A worker in a job, before a picture: true when its list has room for it (perhaps another list now)
bool Room(PPCContext& ctx, uint8_t* base, uint32_t recorder, uint32_t picture);
// The stage is over: the further lists go back to the game once a frame does not need them
void StageEnd();
// A stage begins: the lists not given back by now stay for it
void StageStart();
// A new launch of the title in this process (the SDK's "Restart"): its guest memory is new, so every address kept from the
// last one is forgotten, nothing is freed.
void NewLaunch();

// (logs, tools and tests) the further lists of a set, and the most pictures and command bytes a frame had
uint32_t Lists(uint32_t set);
uint32_t MostPictures();
uint64_t MostBytes();
// The frame last recorded: its pictures and the bound of their command bytes; the bytes of both sets' further lists
uint32_t LastPictures();
uint64_t LastBytes();
uint64_t ListBytes();
// The command bytes of pictures a frame can record without a new list: the smaller of the two sets, with one worker's own
uint64_t ReadyBytes();
// The bytes of the vertex buffers the last frame's pictures asked for, those left out too
uint64_t LastVertexBytes();
// The frames recorded so far
uint32_t Frames();

}  // namespace hod::listchain
