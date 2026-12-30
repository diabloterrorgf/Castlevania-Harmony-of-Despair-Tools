/**
 * @file        gpu/xenos/host/present_policy.h
 * @brief       Present timing, placement and filter decisions that need no GPU
 *
 * @copyright   Copyright (c) 2026 Tom Clay <tomc@tctechstuff.com>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#pragma once

#include <algorithm>
#include <charconv>
#include <chrono>
#include <condition_variable>
#include <mutex>
#include <string_view>

#include <rex/types.h>

namespace rex::gpu {

/** Overlay only paints, which draw no new guest frame, run at most this often. */
inline constexpr std::chrono::nanoseconds kOverlayPaintInterval{16'666'667};

/** The sync interval and tearing choice of one DXGI Present. */
struct PresentSync {
  u32 sync_interval;
  bool allow_tearing;
};

/**
 * @return Sync interval 1 without tearing for vsync, otherwise interval 0 with tearing when the
 * swap chain allows it.
 */
constexpr PresentSync ChoosePresentSync(bool vsync, bool tearing_supported) {
  return vsync ? PresentSync{1, false} : PresentSync{0, tearing_supported};
}

/** Reports whether a present with this sync choice waits for the vertical blank. */
constexpr bool IsVsyncImplicit(const PresentSync& sync) {
  return sync.sync_interval != 0;
}

/** Reports whether a connection made for one vsync value no longer matches the requested value. */
constexpr bool IsPaintConnectionVsyncStale(bool connected_vsync, bool requested_vsync) {
  return connected_vsync != requested_vsync;
}

enum class VulkanPresentMode : u8 {
  kImmediate,
  kMailbox,
  kFifoRelaxed,
  kFifo,
};

/** Which non FIFO modes the surface and the cvars allow. */
struct VulkanPresentModeSupport {
  bool immediate;
  bool mailbox;
  bool fifo_relaxed;
};

/**
 * @return For vsync, mailbox when allowed, otherwise FIFO: never immediate, which tears. Without vsync,
 * the first allowed of immediate, mailbox and relaxed FIFO, and FIFO when none is allowed.
 */
constexpr VulkanPresentMode ChooseVulkanPresentMode(bool vsync,
                                                    const VulkanPresentModeSupport& support) {
  if (vsync) {
    if (support.mailbox) {
      return VulkanPresentMode::kMailbox;
    }
    return VulkanPresentMode::kFifo;
  }
  if (support.immediate) {
    return VulkanPresentMode::kImmediate;
  }
  if (support.mailbox) {
    return VulkanPresentMode::kMailbox;
  }
  if (support.fifo_relaxed) {
    return VulkanPresentMode::kFifoRelaxed;
  }
  return VulkanPresentMode::kFifo;
}

/** The largest term of a gpu.xenos.present_aspect ratio, the largest video mode size. */
inline constexpr u32 kMaxPresentAspectTerm = 0x0FFF;

/** How far gpu.xenos.present_aspect may be from square, 16:1 to 1:16. */
inline constexpr u32 kMaxPresentAspectSkew = 16;

/**
 * Parses gpu.xenos.present_aspect, the aspect ratio to present at, into the display size that
 * Presenter::RefreshGuestOutput takes, which accepts a ratio such as 16:9 as a size.
 *
 * @param aspect W:H with two integers from 1 to kMaxPresentAspectTerm, no further from square
 * than kMaxPresentAspectSkew, such as 16:9.
 * @return True with the ratio in width_out and height_out, false with both unchanged when aspect
 * is empty or not such a ratio.
 */
inline bool TryParsePresentAspect(std::string_view aspect, u32& width_out, u32& height_out) {
  const size_t colon = aspect.find(':');
  if (colon == std::string_view::npos) {
    return false;
  }
  const char* begin = aspect.data();
  const char* end = begin + aspect.size();
  u32 x = 0;
  u32 y = 0;
  const auto x_result = std::from_chars(begin, begin + colon, x);
  const auto y_result = std::from_chars(begin + colon + 1, end, y);
  if (x_result.ec != std::errc() || x_result.ptr != begin + colon || y_result.ec != std::errc() ||
      y_result.ptr != end) {
    return false;
  }
  if (x < 1 || x > kMaxPresentAspectTerm || y < 1 || y > kMaxPresentAspectTerm ||
      x > y * kMaxPresentAspectSkew || y > x * kMaxPresentAspectSkew) {
    return false;
  }
  width_out = x;
  height_out = y;
  return true;
}

/** A rectangle in surface pixels. */
struct PresentRect {
  i32 x;
  i32 y;
  u32 width;
  u32 height;
};

/**
 * Scales an unsigned value by new_scale / old_scale, rounding to nearest.
 *
 * @param value The value to scale.
 * @param new_scale The numerator.
 * @param old_scale The denominator, not zero.
 * @return The scaled value.
 */
constexpr u32 RescaleUnsigned(u32 value, u32 new_scale, u32 old_scale) {
  return static_cast<u32>((static_cast<u64>(value) * new_scale + (old_scale >> 1)) / old_scale);
}

/**
 * Scales a signed value by new_scale / old_scale, rounding to nearest away from zero.
 *
 * @param value The value to scale.
 * @param new_scale The numerator.
 * @param old_scale The denominator, not zero.
 * @return The scaled value.
 */
constexpr i32 RescaleSigned(i32 value, u32 new_scale, u32 old_scale) {
  return static_cast<i32>((static_cast<i64>(value) * new_scale +
                           static_cast<i64>(old_scale >> 1) * (value < 0 ? -1 : 1)) /
                          old_scale);
}

/**
 * Returns where the guest output sits in the surface for a display aspect ratio.
 *
 * @param surface_width The surface width, not zero.
 * @param surface_height The surface height, not zero.
 * @param aspect_x The display aspect ratio width term, not zero.
 * @param aspect_y The display aspect ratio height term, not zero.
 * @param safe_area_x The horizontal safe area percent, used when allow_overscan_cutoff is set.
 * @param safe_area_y The vertical safe area percent, used when allow_overscan_cutoff is set.
 * @param allow_overscan_cutoff True to cut the output off at the safe area.
 * @param letterbox True to keep the aspect ratio with bars, false to fill the surface.
 * @return The output rectangle, which may extend past the surface when the cutoff applies.
 */
constexpr PresentRect ComputePresentRect(u32 surface_width, u32 surface_height, u32 aspect_x,
                                         u32 aspect_y, u32 safe_area_x, u32 safe_area_y,
                                         bool allow_overscan_cutoff, bool letterbox) {
  PresentRect rect{};
  if (static_cast<u64>(surface_width) * aspect_y > static_cast<u64>(surface_height) * aspect_x) {
    u32 safe_area = 100;
    if (allow_overscan_cutoff && safe_area_y > 0 && safe_area_y < 100) {
      safe_area = safe_area_y;
    }
    rect.height = RescaleUnsigned(surface_width, aspect_y, aspect_x);
    bool bars = false;
    if (rect.height * safe_area > surface_height * 100) {
      rect.height = RescaleUnsigned(surface_height, 100, safe_area);
      bars = true;
    }
    if (bars && letterbox) {
      rect.width = RescaleUnsigned(surface_height * 100, aspect_x, aspect_y * safe_area);
      rect.x = (static_cast<i32>(surface_width) - static_cast<i32>(rect.width)) / 2;
    } else {
      rect.width = surface_width;
    }
    rect.y = (static_cast<i32>(surface_height) - static_cast<i32>(rect.height)) / 2;
  } else {
    u32 safe_area = 100;
    if (allow_overscan_cutoff && safe_area_x > 0 && safe_area_x < 100) {
      safe_area = safe_area_x;
    }
    rect.width = RescaleUnsigned(surface_height, aspect_x, aspect_y);
    bool bars = false;
    if (rect.width * safe_area > surface_width * 100) {
      rect.width = RescaleUnsigned(surface_width, 100, safe_area);
      bars = true;
    }
    if (bars && letterbox) {
      rect.height = RescaleUnsigned(surface_width * 100, aspect_y, aspect_x * safe_area);
      rect.y = (static_cast<i32>(surface_height) - static_cast<i32>(rect.height)) / 2;
    } else {
      rect.height = surface_height;
    }
    rect.x = (static_cast<i32>(surface_width) - static_cast<i32>(rect.width)) / 2;
  }
  return rect;
}

/** How the guest output is placed in the surface, gpu.xenos.present_scaling. */
enum class PresentScaling : u8 {
  /** Keeps the aspect ratio with bars, ComputePresentRect with letterbox. */
  kFit,
  /** The largest whole multiple of the guest picture that fits, centred, bars around. */
  kInteger,
  /** Fills the surface, ComputePresentRect without letterbox. */
  kStretch,
};

/**
 * Parses gpu.xenos.present_scaling.
 *
 * @param text "fit", "integer" or "stretch". Anything else reads as "fit".
 * @param letterbox gpu.xenos.present_letterbox. When false, "fit" reads as stretch, as files from
 * before present_scaling existed meant by it.
 */
constexpr PresentScaling ParsePresentScaling(std::string_view text, bool letterbox) {
  if (text == "integer") {
    return PresentScaling::kInteger;
  }
  if (text == "stretch") {
    return PresentScaling::kStretch;
  }
  return letterbox ? PresentScaling::kFit : PresentScaling::kStretch;
}

/**
 * Returns the part of one axis of a swap texture that is shown, in the texture's own pixels.
 *
 * Swap textures may be allocation padded, so the size in the swap packet is preferred, scaled the
 * way the texture is.
 *
 * @param packet_unscaled The size in the swap packet in guest pixels, 0 when not given.
 * @param source_unscaled The size of the swap texture in guest pixels, 0 when unknown.
 * @param source_scaled The size of the swap texture on the host. Pass source_unscaled to get the
 * shown part in guest pixels.
 */
constexpr u32 ActiveSwapDimension(u32 packet_unscaled, u32 source_unscaled, u32 source_scaled) {
  if (!source_scaled) {
    return 0;
  }
  u32 active_unscaled = packet_unscaled ? packet_unscaled : source_unscaled;
  if (!active_unscaled) {
    return source_scaled;
  }
  if (source_unscaled) {
    active_unscaled = std::min(active_unscaled, source_unscaled);
    const u64 active_scaled =
        (static_cast<u64>(active_unscaled) * source_scaled + (source_unscaled >> 1)) /
        source_unscaled;
    return static_cast<u32>(std::clamp<u64>(active_scaled, 1, source_scaled));
  }
  return std::min(active_unscaled, source_scaled);
}

/**
 * Says when swaps from unscaled sources are worth a warning while draws are scaled.
 *
 * The first pictures after a start come from memory the title filled itself and are unscaled in
 * every title, so only a run of them counts. Warns once.
 */
class UnscaledSwapWatch {
 public:
  static constexpr u32 kSwapsBeforeWarning = 300;

  /** Notes one swap. Returns true when the warning is due. */
  constexpr bool Note(bool unscaled) {
    if (!unscaled) {
      count_ = 0;
      return false;
    }
    if (count_ >= kSwapsBeforeWarning || warned_) {
      return false;
    }
    warned_ = ++count_ == kSwapsBeforeWarning;
    return warned_;
  }

 private:
  u32 count_ = 0;
  bool warned_ = false;
};

/**
 * Returns the centred rectangle of the largest whole multiple of the guest picture that fits in
 * the surface.
 *
 * The height is guest_height * k and the width that height at the display aspect ratio, so
 * a guest output with square pixels (1280x720 at 16:9) is a whole multiple on both axes.
 *
 * @param guest_height The picture's height in guest pixels, not zero. The guest output image is
 * taller when draws are scaled, and that must not change the size on the screen.
 * @param aspect_x The display aspect ratio width term, not zero.
 * @param aspect_y The display aspect ratio height term, not zero.
 * @param rect_out Receives the rectangle when the multiple is at least 1.
 * @return False with rect_out unchanged when not even one times the guest picture fits.
 */
constexpr bool ComputeIntegerPresentRect(u32 surface_width, u32 surface_height, u32 guest_height,
                                         u32 aspect_x, u32 aspect_y, PresentRect& rect_out) {
  if (!guest_height || !aspect_x || !aspect_y) {
    return false;
  }
  u32 scale = surface_height / guest_height;
  while (scale) {
    const u64 height = static_cast<u64>(guest_height) * scale;
    const u64 width = (height * aspect_x + (aspect_y >> 1)) / aspect_y;
    if (width && width <= surface_width) {
      rect_out.width = static_cast<u32>(width);
      rect_out.height = static_cast<u32>(height);
      rect_out.x = static_cast<i32>((surface_width - rect_out.width) / 2);
      rect_out.y = static_cast<i32>((surface_height - rect_out.height) / 2);
      return true;
    }
    --scale;
  }
  return false;
}

/** The filter that scales the guest output to the surface, gpu.xenos.present_filter. */
enum class PresentFilter : u8 {
  kBilinear,
  kNearest,
  /** Nearest to the largest whole multiple below the output size, then bilinear to it. */
  kSharpBilinear,
  /** AMD FidelityFX Super Resolution 1: EASU upscaling passes, then RCAS sharpening. */
  kFsr1,
};

/**
 * Parses gpu.xenos.present_filter.
 *
 * @param text "bilinear", "nearest", "sharp_bilinear" or "fsr1". Anything else reads as bilinear.
 */
constexpr PresentFilter ParsePresentFilter(std::string_view text) {
  if (text == "nearest") {
    return PresentFilter::kNearest;
  }
  if (text == "sharp_bilinear") {
    return PresentFilter::kSharpBilinear;
  }
  if (text == "fsr1") {
    return PresentFilter::kFsr1;
  }
  return PresentFilter::kBilinear;
}

/** One draw of the guest output presentation. */
enum class PresentPassKind : u8 {
  kBilinear,
  kNearest,
  /** FSR 1 edge adaptive upscaling, never the last pass. */
  kFsrEasu,
  /** FSR 1 sharpening, output size equal to its input size. */
  kFsrRcas,
};

/** EASU fetches suit up to 2x per pass, so larger factors take several passes. */
inline constexpr u32 kMaxFsrEasuPasses = 4;

/** The longest plan: every EASU pass, RCAS and a closing bilinear stretch. */
inline constexpr u32 kMaxPresentPasses = kMaxFsrEasuPasses + 2;

struct PresentPass {
  PresentPassKind kind;
  u32 width;
  u32 height;
};

/** The passes from the guest output to the output rectangle; all but the last go to images. */
struct PresentPassPlan {
  u32 count = 0;
  PresentPass passes[kMaxPresentPasses] = {};

  constexpr void Add(PresentPassKind kind, u32 width, u32 height) {
    passes[count++] = PresentPass{kind, width, height};
  }
};

/**
 * Plans the passes that scale the guest output to the output rectangle.
 *
 * The last pass draws at the output size, which may exceed the render target limit when overscan
 * is cut off; every earlier pass writes an intermediate image within max_width x max_height.
 *
 * @param input_width The guest output image width, not zero.
 * @param input_height The guest output image height, not zero.
 * @param output_width The output rectangle width, not zero.
 * @param output_height The output rectangle height, not zero.
 * @param max_width The largest intermediate image width, not zero.
 * @param max_height The largest intermediate image height, not zero.
 */
constexpr PresentPassPlan PlanPresentPasses(PresentFilter filter, u32 input_width,
                                            u32 input_height, u32 output_width, u32 output_height,
                                            u32 max_width, u32 max_height) {
  PresentPassPlan plan;
  switch (filter) {
    case PresentFilter::kNearest:
      plan.Add(PresentPassKind::kNearest, output_width, output_height);
      return plan;
    case PresentFilter::kSharpBilinear: {
      const u32 scale_x = std::max<u32>(1, output_width / input_width);
      const u32 scale_y = std::max<u32>(1, output_height / input_height);
      const u64 prescaled_width = static_cast<u64>(input_width) * scale_x;
      const u64 prescaled_height = static_cast<u64>(input_height) * scale_y;
      if (prescaled_width == output_width && prescaled_height == output_height) {
        plan.Add(PresentPassKind::kNearest, output_width, output_height);
      } else if (scale_x == 1 && scale_y == 1) {
        plan.Add(PresentPassKind::kBilinear, output_width, output_height);
      } else {
        plan.Add(PresentPassKind::kNearest,
                 static_cast<u32>(std::min<u64>(prescaled_width, max_width)),
                 static_cast<u32>(std::min<u64>(prescaled_height, max_height)));
        plan.Add(PresentPassKind::kBilinear, output_width, output_height);
      }
      return plan;
    }
    case PresentFilter::kFsr1: {
      // EASU writes intermediate images and RCAS only works 1:1, so both stay within the limit.
      const u32 target_width = std::min(output_width, max_width);
      const u32 target_height = std::min(output_height, max_height);
      u32 width = std::min(input_width, max_width);
      u32 height = std::min(input_height, max_height);
      if (width != input_width || height != input_height) {
        // A guest output beyond the limit cannot be sharpened 1:1; stretch it as is.
        plan.Add(PresentPassKind::kBilinear, output_width, output_height);
        return plan;
      }
      for (u32 i = 0; i < kMaxFsrEasuPasses && (width < target_width || height < target_height);
           ++i) {
        if (width < target_width) {
          width = static_cast<u32>(std::min<u64>(static_cast<u64>(width) * 2, target_width));
        }
        if (height < target_height) {
          height = static_cast<u32>(std::min<u64>(static_cast<u64>(height) * 2, target_height));
        }
        plan.Add(PresentPassKind::kFsrEasu, width, height);
      }
      plan.Add(PresentPassKind::kFsrRcas, width, height);
      if (width != output_width || height != output_height) {
        plan.Add(PresentPassKind::kBilinear, output_width, output_height);
      }
      return plan;
    }
    case PresentFilter::kBilinear:
    default:
      plan.Add(PresentPassKind::kBilinear, output_width, output_height);
      return plan;
  }
}

/**
 * Returns how long an overlay only paint waits so overlay paints keep kOverlayPaintInterval apart.
 * It is zero when the interval has passed.
 *
 * @param last_paint The time the previous paint started.
 */
constexpr std::chrono::nanoseconds GetOverlayPaintDelay(
    std::chrono::steady_clock::time_point now, std::chrono::steady_clock::time_point last_paint) {
  const auto elapsed = now - last_paint;
  return elapsed >= kOverlayPaintInterval ? std::chrono::nanoseconds{0}
                                          : std::chrono::duration_cast<std::chrono::nanoseconds>(
                                                kOverlayPaintInterval - elapsed);
}

/**
 * Holds back overlay only paints so they keep an interval apart, and lets a new guest frame cut the
 * wait short.
 */
class OverlayPaintPacer {
 public:
  /** @param interval The least time between the starts of two overlay only paints. */
  explicit OverlayPaintPacer(std::chrono::nanoseconds interval = kOverlayPaintInterval)
      : interval_(interval) {}

  /** Marks a new guest frame as ready and wakes a waiting paint. Any thread. */
  void SignalGuestOutput() {
    {
      std::lock_guard<std::mutex> lock(mutex_);
      guest_output_pending_ = true;
    }
    condition_.notify_all();
  }

  /**
   * Waits until an overlay only paint is allowed, unless a guest frame is ready or the paint is
   * forced, and consumes the ready flag.
   *
   * @param last_paint The time the previous paint started.
   * @param force True to skip the wait.
   * @return True when a guest frame was ready.
   */
  bool Wait(std::chrono::steady_clock::time_point last_paint, bool force) {
    std::unique_lock<std::mutex> lock(mutex_);
    if (!force && !guest_output_pending_) {
      const auto elapsed = std::chrono::steady_clock::now() - last_paint;
      if (elapsed < interval_) {
        condition_.wait_for(lock, interval_ - elapsed, [this] { return guest_output_pending_; });
      }
    }
    const bool pending = guest_output_pending_;
    guest_output_pending_ = false;
    return pending;
  }

 private:
  std::chrono::nanoseconds interval_;
  std::mutex mutex_;
  std::condition_variable condition_;
  bool guest_output_pending_ = false;
};

}  // namespace rex::gpu
