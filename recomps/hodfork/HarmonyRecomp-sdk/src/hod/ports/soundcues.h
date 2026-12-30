// openhod: any number of sounds at once (T-recomp-fork-nolimit-cues; OPENHOD_LIMITS.md 8.1).
//
// The game's sound engine keeps two fixed lists, both made at its start (sub_825CD220):
// - the cue slots, 96 records of 868 bytes at *0x8291CCD4, their count at 0x8291CCE0. A play by name (sub_825CE970)
//   takes the first free one; with none it got -1 and wasn't heard: whichever sound came next, music too. No code
//   chooses, and none looks at the -1 to play less: 96 is the pool's size and nothing else. How many of one kind may
//   play is said in the sound files (their categories), which stay as they are;
// - the order ring, 256 records of 400 bytes at *0x8291CCD8 (start, stop, volume, place). The game's threads write at
//   0x8291CCD0 (sub_825CCDE0), the engine takes all of them every 16 ms (sub_825CD368). A 257th wrote over the first:
//   that order was lost, and a lost start left its slot taken until the stage's end (sub_825921F0). The engine goes from
//   place 0 to 255 and not from the oldest order. A play by place is seven orders: start, distance for each of the five
//   views, side. Written over the ring's end, the later ones came before the start, and the distances were dropped, as the
//   slot had no sound yet (the side is kept in the slot): now and then a far sound was as loud as a near one.
//
// Now:
// - with no slot free the slots are copied to an array twice as big, which has room for the numbers a handle can hold
//   (16 bits of slot; the engine's own loops stop below 65535). A slot keeps its number, so handles stay. The game's
//   mutex for the slots is held meanwhile; everything of the game and the mods that looks at one holds it too. Who only
//   reads without it (the game API) reads the count first: it is written last, after the new slots are set up;
// - orders past 256 wait outside the ring and go in, in order, as soon as the engine has emptied it (16 ms later);
// - the ring is written from place 0 again after each step, so no play lies over its end: the engine takes every order in
//   the order it was given (B-game-far-sound-now-and-then-loud).
// Up to 96 sounds and 256 orders the memory is that of the game's code with the ring started anew, byte for byte
// (src/hod/tests/test_soundcues.cpp).
//
// Below the slots each playing wave has a voice, and a compressed one a decoder of the console's 320. When there is none
// left the engine's start of the cue fails and it frees the slot: that sound isn't heard, as before past 96.
#pragma once

#include <cstdint>

namespace hod::soundcues {

inline constexpr uint32_t kRingMutex = 0x82931700, kSlotMutex = 0x82931704;  // (handles; a pump holds both, this order)
inline constexpr uint32_t kSlots = 0x8291CCD4, kSlotCount = 0x8291CCE0, kSlotBytes = 868;
inline constexpr uint32_t kRing = 0x8291CCD8, kWrite = 0x8291CCD0, kRingOrders = 256, kOrderBytes = 400;
inline constexpr uint32_t kMostSlots = 0xFFFF;

// The orders outside the ring now. Under the ring's mutex.
uint32_t WaitingOutsideRing();
// A new launch of the title in this process (the SDK's "Restart"): the waiting orders are of the last one.
void NewLaunch();

}  // namespace hod::soundcues
