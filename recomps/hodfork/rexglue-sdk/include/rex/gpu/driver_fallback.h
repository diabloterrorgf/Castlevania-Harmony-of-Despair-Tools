/**
 * @file        gpu/driver_fallback.h
 * @brief       The safe way back from a graphics driver that fails (OpenHoD fork)
 *
 * With gpu.driver_fallback set, a run on another driver is a trial. It keeps one small file
 * ("gpu-trial-DRIVER-PID-TIME.txt") beside the config file and holds a lock of the same name for
 * as long as the process lives. The file goes away once the driver has shown frames for a while,
 * and at every orderly end. A file whose lock is free was left by a process that died: two of
 * them, or one that says the device was lost, and the next start uses the fallback. The setting
 * itself is never written. A driver that cannot start hands over to the next one of the list, in the
 * same start, and a driver passed over for its record comes last: a PC on which only that one works
 * still gets a start. Design: HoD Tools docs/research/OPENHOD_VULKAN_PLAN.md, A.5 "A6".
 *
 * One trial per process. The functions live in rexbase (REX_API): the app, the graphics module
 * and the driver libraries, which are loaded at run time, all report to the same trial.
 */

#pragma once

#include <chrono>
#include <filesystem>
#include <string>
#include <string_view>

#include <rex/platform.h>
#include <rex/types.h>

namespace rex::gpu {

/** A driver has proven itself after this many title frames and this much time, both. */
inline constexpr u64 kDriverTrialFrames = 300;
inline constexpr std::chrono::seconds kDriverTrialTime{10};

/** Starts in a row that died before that, after which the fallback is used. */
inline constexpr u32 kDriverTrialFailures = 2;

enum class DriverFallbackReason : u8 {
  kNone,
  kCannotStart,  /**< It refused to start, in this run. */
  kFailedStarts, /**< The last starts with it ended without an orderly end. */
  kDeviceLost,   /**< The device was lost in an earlier run. */
  /** It has such a record, but nothing else starts here, so this run uses it all the same. */
  kOnlyOneLeft,
};

struct DriverFallback {
  DriverFallbackReason reason = DriverFallbackReason::kNone;
  std::string wanted; /**< The driver the setting names. */
  std::string used;   /**< The driver this run uses, empty while no choice was made. */
  std::string detail; /**< For the log. */
  /** An earlier start with it failed: what it keeps compiled on disk may be why, so not to be used. */
  bool distrust_stored = false;
  bool none_starts = false; /**< No driver started, `detail` says why for each: there is no run. */
};

/**
 * Chooses the driver of this run and begins its trial.
 *
 * @param folder Where the trial files are, the config file's folder.
 * @param wanted The driver the setting names.
 * @param fallback The driver to use instead when it fails. More names after a comma are tried when
 *        those before them cannot start. Empty: no trial and no other driver. The first name the same
 *        as `wanted`: no trial, and nothing is read or written.
 * @return The driver to start.
 */
REX_API std::string BeginDriverTrial(const std::filesystem::path& folder, std::string_view wanted,
                                     std::string_view fallback);

/** Returns the driver to try when this run's driver cannot start, empty for none. */
REX_API std::string GetTrialFallback();

/** Returns every driver that may still be tried in this run, separated by commas. */
REX_API std::string GetTrialFallbacks();

/**
 * This run's driver refused to start: from now on the run uses GetTrialFallback()'s. No failed start.
 * With none left it only notes DriverFallback::none_starts.
 */
REX_API void ReportDriverCannotStart(std::string_view detail);

/**
 * The driver connected to the window, or failed to. A run that only ever failed shows nothing:
 * its frames prove nothing, and its orderly end counts as a failed start. Any thread.
 */
REX_API void ReportDriverSurface(bool connected);

/**
 * The driver gave the window a picture. Only a run with kDriverTrialFrames of them proves the driver;
 * one that never showed any, the app's own included, is a failed start. Any thread.
 */
REX_API void ReportDriverPresented();

/** The device was lost and the process is about to end: the next start uses the fallback. */
REX_API void ReportDriverLost();

/**
 * Ends the trial well once the driver has shown enough. The app's main loop calls it at every
 * pass, so it also sees when the frames stop.
 *
 * @param frames Title frames since the start.
 * @param now The time, a parameter for the tests.
 */
REX_API void UpdateDriverTrial(
    u64 frames, std::chrono::steady_clock::time_point now = std::chrono::steady_clock::now());

/**
 * The end of the app. Forgets the choice too.
 *
 * @param crashed The process is going down behind its crash message: a failed start, although the
 *        app still ended in order because the player closed the window.
 * @param now The time, a parameter for the tests. No new frame in the main loop's last
 *        kDriverTrialTime is a failed start too: the picture froze and the player closed the window.
 *        Time without a pass of the main loop does not count: Windows holds it while the title bar
 *        is dragged.
 */
REX_API void EndDriverTrial(
    bool crashed,
    std::chrono::steady_clock::time_point now = std::chrono::steady_clock::now());

/** The end of the app, crashed when a crash report has begun. */
REX_API void EndDriverTrial();

/** Returns what BeginDriverTrial and ReportDriverCannotStart decided. Any thread. */
REX_API DriverFallback GetDriverFallback();

/**
 * The player chose a driver again: deletes what dead runs with it left, so the next start tries it.
 * This run's driver stays. Works on every driver, also in a run that is no trial. If there was
 * anything, the next start has DriverFallback::distrust_stored.
 */
REX_API void ForgetDriverFailures(std::string_view driver);

}  // namespace rex::gpu
