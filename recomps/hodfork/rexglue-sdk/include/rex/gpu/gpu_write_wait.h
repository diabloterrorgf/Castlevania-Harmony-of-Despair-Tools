/**
 * @file        rex/gpu/gpu_write_wait.h
 * @brief       A title thread sleeps until the graphics chip's thread writes to memory (OpenHoD
 *              fork). A console title looks at the chip's progress counter over and over; on a PC or
 *              a phone that keeps a whole core busy. The writer wakes the sleeper at once, so nothing
 *              comes later than with looking.
 */

#pragma once

#include <chrono>

#include <rex/platform.h>
#include <rex/types.h>

namespace rex::gpu {

/**
 * Sleeps until `done(context)` is true, at most `most`. `done` is asked first and after every value
 * a command packet or a scratch register writes to guest memory (not after sample counts and screen
 * extents); it must only read memory. Returns its last answer. Any thread.
 */
REX_API bool WaitForGpuWrite(bool (*done)(void* context), void* context,
                             std::chrono::microseconds most);

/** Driver side, after such a write. Costs a fence when nobody waits. */
REX_API void NoteGpuWrite();

}  // namespace rex::gpu
