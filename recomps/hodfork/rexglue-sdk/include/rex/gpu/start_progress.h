/**
 * @file        rex/gpu/start_progress.h
 * @brief       How far the graphics driver is with what it needs before the title's first picture
 *              (OpenHoD fork): its own fixed pipelines. A phone's driver may take many seconds for
 *              them at the first start; the host can show that it is working.
 */

#pragma once

#include <rex/platform.h>
#include <rex/types.h>

namespace rex::gpu {

struct StartProgress {
  /** Pipelines ready. */
  u32 done = 0;
  /** All of them, or 0 while the driver does not know how many it needs. */
  u32 total = 0;
  /** They come from the file an earlier start left, not from the driver's compiler. */
  bool stored = false;
  /** The driver has all it needs (also when some could not be built). */
  bool finished = false;
};

/** Any thread. All zero before a driver reports, and always with a driver that does not. */
REX_API StartProgress GetStartProgress();

/** Driver side, one thread at a time: a new start, nothing done yet. */
REX_API void BeginStartProgress(bool stored);
/** Driver side: how many there are in all. */
REX_API void SetStartProgressTotal(u32 total);
/** Driver side, any thread: one more is ready. Returns how many are. */
REX_API u32 AddStartProgress();
/** Driver side: nothing is left to do. */
REX_API void EndStartProgress();

}  // namespace rex::gpu
