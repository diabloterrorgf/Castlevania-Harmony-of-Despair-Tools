/**
 * @file        gpu/frame_picture.h
 * @brief       The title's own finished picture, on request (OpenHoD fork)
 *
 * A title asks for the next picture its graphics driver finishes: the guest output as the driver hands it to the
 * presenter, before it is scaled to the window, filtered for the window or drawn over by the overlay. Both Xenos
 * drivers answer with the same bits layout, so pictures of two drivers can be compared pixel by pixel. Design: HoD
 * Tools docs/research/OPENHOD_VULKAN_PLAN.md A.8. The functions live in rexbase (REX_API), which the title links,
 * while the graphics module that answers is loaded at run time.
 */

#pragma once

#include <string>
#include <vector>

#include <rex/platform.h>
#include <rex/types.h>
#include <rex/utility.h>

namespace rex::gpu {

struct FramePicture {
  u32 width = 0;
  u32 height = 0;
  /** width * height pixels, rows from the top: red in bits 0-9, green 10-19, blue 20-29, the rest 0. */
  std::vector<u32> pixels;
  /** The driver finished the picture with 8 bits a channel (widened to 10 here). */
  bool is_8bpc = false;
  /** "d3d12" or "vulkan". */
  std::string driver;
  /** Why there is no picture (then pixels is empty), else empty. */
  std::string error;
};

using FramePictureCallback = MoveOnlyFunction<void(FramePicture picture)>;

/**
 * Asks for the next finished picture. Any thread. `callback` runs once, on the graphics driver's thread, which waits
 * for it: hand the picture on (a file belongs on another thread). It stays pending while no frame is finished.
 */
REX_API void RequestFramePicture(FramePictureCallback callback);

/** Driver side: is a picture asked for (cheap, once per frame)? */
REX_API bool IsFramePictureRequested();

/** Driver side: gives `picture` to everyone who asked so far. */
REX_API void DeliverFramePicture(FramePicture picture);

}  // namespace rex::gpu
