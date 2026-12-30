// openhod: the game's sound lists grow (T-recomp-fork-nolimit-sound-lists; OPENHOD_LIMITS.md §6 no. 1).
//
// The game's bank loader keeps two fixed lists under its mutex (*0x82930B10), and its sound engine two more:
// - the request ring, 32 records of 0x10C bytes at 0x8291A2A0 ({type 1 load / 2 unload, step, job, path}), with the
//   loader's state at 0x82902838 ({-, state 0 idle / 1 filling / 2 kicked, requests, write index, read index, ...});
// - the job table, 64 records of 28 bytes at 0x8291C420 ({id -1 free, kind 1 xsb / 2 xwb / 3 streamed, group, data,
//   size, owns data, handle -1}), one per bank file from its load request to its unload;
// - the engine's sound-bank and wave-bank arrays (*0x8291CCF8 / *0x8291CCF0, 0x10C bytes an entry), 64 each.
// A request past the ring or the table was refused. A stage's end queues an unload per file and kicks the loader only
// when every request was taken: with more than 16 banks the loader stayed in state 1 and the next stage state waited
// for it for ever. A bank past the 32nd had no job and was silently missing.
//
// Now none of them refuses while there is memory:
// - requests the ring has no slot for wait in a queue (soundlists.cpp) and go into the ring in order as the loader
//   frees slots. The loader's code is the game's own. The request count at 0x82902840 counts the waiting ones too.
// - the job table gets further blocks of guest memory. The game's 64 come first, so their order is as before, and a
//   record never moves (the loader keeps pointers to them while its mutex is free). The last kKeptFree free ones of
//   those 64 are used only without memory for a block: an enemy module asks for its own bank only when it sees that
//   many free there (hodai_sound.h room_to_queue, built into every module, also into those made before this).
// - a full bank array is copied to one twice its size. Bank handles are indexes, so they stay. The pointer is written
//   before the capacity, and the old array stays as it was: a reader (the audio thread, a mod's cue lookup) that
//   reads the capacity first, or holds either pointer, reads valid entries.
// When a job can't be made (no memory left) the request is refused as in the game, but what waits is kicked.
#pragma once

#include <cstdint>

namespace hod::soundlists {

inline constexpr uint32_t kMutex = 0x82930B10;  // the loader's mutex (a handle)
inline constexpr uint32_t kRing = 0x8291A2A0, kRingSlots = 32, kRequest = 0x10C, kRequestPath = 0xC;
inline constexpr uint32_t kState = 0x8290283C, kRequests = 0x82902840, kWrite = 0x82902844, kRead = 0x82902848;
inline constexpr uint32_t kJobs = 0x8291C420, kStockJobs = 64, kJob = 28, kKeptFree = 4;
inline constexpr uint32_t kWaveCount = 0x8291CCE8, kWaveCap = 0x8291CCEC, kWaves = 0x8291CCF0;
inline constexpr uint32_t kSoundCount = 0x8291CCE4, kSoundCap = 0x8291CCF4, kSounds = 0x8291CCF8;
inline constexpr uint32_t kBank = 0x10C;

// The job records there are (64 and what was added), and the requests waiting outside the ring. Under the mutex.
uint32_t JobRecords();
uint32_t WaitingOutsideRing();
// Forgets the added blocks and the waiting requests (tests: a new fake memory).
void ResetForTest();
// A new launch of the title in this process (the SDK's "Restart"): its guest memory is new, so every address kept from the
// last one is forgotten, nothing is freed.
void NewLaunch();

}  // namespace hod::soundlists
