/**
 * @file        gpu/graphics_system.h
 *
 * @copyright   Copyright (c) 2026 Tom Clay <tomc@tctechstuff.com>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#pragma once

#include <string>

#include <rex/module.h>
#include <rex/platform.h>
#include <rex/setting.h>
#include <rex/settings_registry.h>
#include <rex/types.h>

namespace rex::gpu {

struct FrameStats {
  f64 frame_time_ms = 0.0; /**< Average time between title frames over the last second. */
  f64 fps = 0.0;
  u64 frame_count = 0; /**< Title frames since launch. */
};

class REX_GPU_API GraphicsSettings final : public SettingOwner {
 public:
  GraphicsSettings();

  REX_SETTING(
      std::string, driver, "any",
      "Graphics driver within the title's family. Values are d3d12, vulkan, null, none for no "
      "driver in an app that does not require one, or any for d3d12 on Windows and vulkan "
      "elsewhere",
      kRequiresRestart);
  // OpenHoD fork: the safe way back (gpu/driver_fallback.h).
  REX_SETTING(std::string, driver_fallback, "",
              "Graphics driver to use when gpu.driver cannot start, ended two starts in a row "
              "early or lost the device. Names after a comma are tried when those before them "
              "cannot start. Empty for none",
              kRequiresRestart);
  REX_SETTING(bool, vsync, true, "Wait for vertical blank when presenting");
  REX_SETTING(f64, frame_limit, 0.0, "Most presents per second, 0 for no limit",
              Range{0.0, 1000.0});
  REX_SETTING(f64, vblank_rate, 0.0,
              "Guest vblank rate in Hz: the title's frame rate, with vsync on or off. 0 for the "
              "refresh rate of the title's video mode with vsync on, and 1000 (unlimited) with "
              "vsync off",
              Range{0.0, 1000.0});
  REX_SETTING(i32, resolution_scale_x, 1, "Draw resolution scale X", Range{1, 8}, kRequiresRestart);
  REX_SETTING(i32, resolution_scale_y, 1, "Draw resolution scale Y", Range{1, 8}, kRequiresRestart);
  REX_SETTING(i32, anisotropic_override, 3,
              "Anisotropic filtering, -1 for the title's choice, 0 for off, 1 to 5 for 1x to 16x",
              Range{-1, 5});
  REX_SETTING(std::string, texture_filter, "game",
              "Filter for the title's art (2D textures with one mip level, not copies of rendered "
              "frames): game keeps the title's choice, nearest gives crisp pixels, bilinear smooths",
              Allowed("game", "nearest", "bilinear"));
  // OpenHoD fork: the shader pre-compile at launch (gpu/shader_precompile.h).
  REX_SETTING(bool, precompile_shaders, true,
              "Build every known shader pipeline at the start on background threads and keep the "
              "built pipelines on disk, so later starts load them. Off: the stock shader storage",
              kRequiresRestart);
  REX_SETTING(bool, precompile_overlay, true,
              "Show the pre-compile's progress line and bar in the top-left corner");
  REX_SETTING(i32, precompile_threads, -2,
              "CPU threads for the pre-compile: -2 all but the game's three busy ones, -1 all, 0 "
              "half, or a count",
              Range{-2, 256}, kRequiresRestart);
  REX_SETTING(i32, precompile_priority, 3,
              "Pre-compile thread priority, 0 (lowest) to 5 (highest), 3 normal", Range{0, 5},
              kRequiresRestart);
  // OpenHoD fork: for comparisons (gpu/frame_spacing.h); applies at once.
  REX_SETTING(bool, log_frame_times, false,
              "Write to the log every 10 seconds how evenly the pictures came");
};

/**
 * Runs the present thread when a driver exists and routes the guest kernel's
 * Vd calls and GPU register accesses to a Xenos driver. With no driver a project that presents
 * itself calls ReportFrame and UISystem::DrawOverlays from its own present.
 */
REX_DECLARE_INTERFACE(IGraphicsSystem, 4)
  virtual GraphicsSettings& GetSettings() = 0;

  virtual bool HasDriver() const = 0;

  /**
   * Returns the name of the driver this run uses, with any resolved to d3d12 or vulkan, or none.
   * It is the fallback's name when gpu.driver_fallback took over (gpu/driver_fallback.h).
   */
  virtual std::string GetDriverName() const = 0;

  /**
   * Counts one title frame, for a project that presents with its own renderer. Any thread.
   */
  virtual void ReportFrame() = 0;

  /** Returns the frame counters. Any thread. The result is a snapshot. */
  virtual FrameStats GetFrameStats() const = 0;
};

}  // namespace rex::gpu

/**
 * Returns the graphics system of the running app, the pointer
 * REX_INTERFACE(::rex::gpu::IGraphicsSystem) returns.
 *
 * @return The system, or null when the app has none.
 *
 * @code
 * if (rex::gpu::IGraphicsSystem* graphics = REX_GRAPHICS()) {
 *   const rex::gpu::FrameStats stats = graphics->GetFrameStats();
 * }
 * @endcode
 */
#define REX_GRAPHICS() REX_INTERFACE(::rex::gpu::IGraphicsSystem)
