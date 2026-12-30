// openhod: the game's two waits at full speed sleep instead (T-recomp-fork-busy-waits; harmony.quiet_waits).
//
// - The graphics chip: sub_82643A38(device, number) comes back once the chip has done the frame's commands up to `number`.
//   It reads the chip's counter over and over; the console's pause instructions in that loop (db16cyc) are nothing in the
//   translation, so the main thread kept a core busy (a PC: 93 to 97 % of one; a Galaxy Z Fold4: 72 to 83 % of what it did).
//   Now it sleeps, and the SDK's thread that writes the counter wakes it (rex/gpu/gpu_write_wait.h). Its first moments it
//   looks as before: a wait that short is over sooner than a sleep. The game's own look follows every sleep, so its other
//   ways out (a lost device, its check for a chip that hangs) stay as they are, at most kMostSleep later.
// - A worker without a job: the loop of the four workers, sub_82609A58, gives its core away (Sleep(0)) and looks again. On
//   Windows that takes little. Elsewhere it is a system call after the other; after kLooks of them the worker sleeps kNap.
#pragma once

#include <chrono>
#include <cstdint>

namespace hod::quietwait {

inline constexpr std::chrono::microseconds kLookFirst{30}, kMostSleep{2000}, kNap{50};
inline constexpr uint32_t kLooks = 32;

// Any thread; read at every wait.
void SetOption(bool on);

// sub_82643A38's loop, before each look: device and number are its own two arguments.
void Chip(uint8_t* base, uint32_t device, uint32_t number);

// The game's own test: the chip has not come to `number` yet. issued: the last number handed out, counter: the chip's.
constexpr bool Behind(uint32_t issued, uint32_t number, uint32_t counter) { return issued - number < issued - counter; }

// Whether a worker that found no job this many times in a row sleeps kNap before it looks again (not on Windows).
constexpr bool NapAfter(uint32_t looks) { return looks >= kLooks; }

// sub_82609A58: a new round of jobs; no job just now.
void JobsBegin();
void NoJob();

}  // namespace hod::quietwait
