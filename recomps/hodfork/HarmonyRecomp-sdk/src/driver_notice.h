// OpenHoD's words to the player about the graphics driver of this run (rex/gpu/driver_fallback.h): which one the game uses
// when it isn't the chosen one, and what to do when none starts. No SDK calls, so the offline test covers it
// (src/hod/tests/test_driver_notice.cpp).
#pragma once

#include <string>

#include <rex/gpu/driver_fallback.h>

#include "hod/texts.h"

namespace harmony {

// The notice in the game, "" for none: the chosen driver runs, with nothing to tell.
inline std::string DriverNotice(const rex::gpu::DriverFallback& choice) {
  using hod::texts::Msg;
  using hod::texts::Say;
  using rex::gpu::DriverFallbackReason;
  switch (choice.reason) {
    case DriverFallbackReason::kNone:
      return {};
    case DriverFallbackReason::kCannotStart:
      return Say(choice.wanted == "vulkan" ? Msg::kVulkanCannotStart : Msg::kD3D12CannotStart);
    case DriverFallbackReason::kFailedStarts:
      return Say(Msg::kVulkanFailedStarts, {Say(Msg::kGraphicsPath)});
    case DriverFallbackReason::kDeviceLost:
      return Say(Msg::kVulkanLostCard, {Say(Msg::kGraphicsPath)});
    case DriverFallbackReason::kOnlyOneLeft:
      return Say(Msg::kD3D12CannotStart);
  }
  return {};
}

// Whether the Graphics page says "Vulkan failed": only when Vulkan was chosen and the run uses another driver. (Not when
// Direct3D 12 was chosen and could not start: then Vulkan runs, and the player may choose it on that page.)
inline bool DriverFailed(const rex::gpu::DriverFallback& choice) {
  return choice.reason != rex::gpu::DriverFallbackReason::kNone && choice.wanted == "vulkan" && choice.used != choice.wanted;
}

// The box in place of the game when no graphics driver starts, "" when that isn't why the start failed.
inline std::string NoDriverMessage(const rex::gpu::DriverFallback& choice) {
  if (!choice.none_starts) return {};
  return hod::texts::Say(hod::texts::Msg::kNoDriverStarts) + "\n\n" + choice.detail;
}

}  // namespace harmony
