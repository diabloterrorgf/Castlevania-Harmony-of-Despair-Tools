/**
 * @file        gpu/driver_fallback.cpp
 * @brief       The safe way back from a graphics driver that fails (OpenHoD fork)
 */

#include <rex/gpu/driver_fallback.h>

#include <algorithm>
#include <cctype>
#include <format>
#include <fstream>
#include <iterator>
#include <mutex>
#include <optional>
#include <system_error>
#include <utility>
#include <vector>

#include <rex/logging/log_category.h>
#include <rex/platform/process.h>
#include <rex/string/text.h>

#include "crash_report.h"
#include "platform/host_file_sync.h"

namespace rex::gpu {

namespace {

constexpr std::string_view kLostMark = "lost";

struct Trial {
  std::mutex mutex;
  DriverFallback choice;
  std::vector<std::string> rest;               // the drivers not tried yet, the next one first
  std::filesystem::path folder;
  std::string prefix;                          // the trial files of the wanted driver
  std::filesystem::path file;                  // ours, empty without a trial
  std::optional<platform::InstanceLock> lock;  // held as long as `file` is ours
  std::chrono::steady_clock::time_point started;
  u64 frames = 0;                                        // at the last update
  std::chrono::steady_clock::time_point last_new_frame;  // or the main loop's first pass
  std::chrono::steady_clock::time_point last_pass;       // of the main loop
  bool looping = false;                                  // the main loop runs
  u64 presented = 0;                                     // pictures that reached the window
  bool proven = false;
  bool lost = false;
  bool surface_failed = false;
  bool surface_ready = false;
};

Trial& GetTrial() {
  static Trial trial;
  return trial;
}

/** The driver's name as a part of a file name: the setting is free text. */
std::string FileNamePart(std::string_view driver) {
  std::string part(driver.substr(0, 32));
  std::ranges::replace_if(
      part, [](unsigned char c) { return std::isalnum(c) == 0; }, '_');
  return part;
}

std::string TrialPrefix(std::string_view driver) {
  return std::format("gpu-trial-{}-", FileNamePart(driver));
}

/** Says that the player chose the driver again after it failed. Read once, at the next start. */
std::filesystem::path FreshFile(const std::filesystem::path& folder, std::string_view driver) {
  return folder / std::format("gpu-fresh-{}.txt", FileNamePart(driver));
}

/** The trial files of `prefix` whose process is gone. */
std::vector<std::filesystem::path> FindDead(const std::filesystem::path& folder,
                                            std::string_view prefix) {
  std::vector<std::filesystem::path> dead;
  std::error_code error;
  std::filesystem::directory_iterator it(folder, error);
  for (; !error && it != std::filesystem::directory_iterator(); it.increment(error)) {
    const std::string name = string::PathToUTF8(it->path().filename());
    if (!name.starts_with(prefix) || !name.ends_with(".txt")) {
      continue;
    }
    if (platform::InstanceLock::Acquire(std::string_view(name).substr(0, name.size() - 4))) {
      dead.push_back(it->path());
    }
  }
  return dead;
}

bool SaysLost(const std::filesystem::path& file) {
  std::ifstream in(file);
  std::string line;
  return std::getline(in, line) && line.starts_with(kLostMark);
}

bool WriteMark(const std::filesystem::path& file, std::string_view mark) {
  std::ofstream out(file, std::ios::trunc);
  out << mark << "\n";
  out.close();
  return !out.fail();
}

void RemoveFile(const std::filesystem::path& file) {
  std::error_code error;
  std::filesystem::remove(file, error);
  if (error) {
    REXLOG_WARN("graphics driver trial: a file stays behind, {}", error.message());
  }
}

/** Removes our file and frees its lock. The mutex is held. */
void DropOwn(Trial& trial) {
  if (!trial.file.empty()) {
    RemoveFile(trial.file);
    trial.file.clear();
  }
  trial.lock.reset();
}

void Reset(Trial& trial) {
  trial.lock.reset();
  trial.choice = {};
  trial.rest.clear();
  trial.folder.clear();
  trial.prefix.clear();
  trial.file.clear();
  trial.frames = 0;
  trial.presented = 0;
  trial.looping = false;
  trial.proven = false;
  trial.lost = false;
  trial.surface_failed = false;
  trial.surface_ready = false;
}

std::vector<std::string> SplitNames(std::string_view names) {
  std::vector<std::string> list;
  while (!names.empty()) {
    const size_t comma = names.find(',');
    const std::string_view name = string::Trim(names.substr(0, comma));
    if (!name.empty() && std::ranges::find(list, name) == list.end()) {
      list.emplace_back(name);
    }
    names = comma == std::string_view::npos ? std::string_view() : names.substr(comma + 1);
  }
  return list;
}

/** Whether what `driver` keeps on disk may be why it failed: a dead run's file, or chosen again after one. */
bool Distrusted(const std::filesystem::path& folder, std::string_view driver) {
  std::error_code error;
  return !FindDead(folder, TrialPrefix(driver)).empty() ||
         std::filesystem::exists(FreshFile(folder, driver), error);
}

/** Begins the trial of trial.choice.used: its file and its lock. The mutex is held. */
void StartTrial(Trial& trial) {
  const std::string driver = trial.choice.used;
  trial.prefix = TrialPrefix(driver);
  trial.choice.distrust_stored = Distrusted(trial.folder, driver);
  // (a driver tried before this one may have had the window for a moment)
  trial.surface_failed = false;
  trial.surface_ready = false;
  trial.presented = 0;
  trial.started = std::chrono::steady_clock::now();
  const std::string name =
      std::format("{}{}-{}", trial.prefix, platform::detail::GetHostProcessId(),
                  std::chrono::system_clock::now().time_since_epoch().count());
  // The lock before the file, so nobody sees the file of a living process with its lock free.
  auto own = platform::InstanceLock::Acquire(name);
  if (!own) {
    REXLOG_WARN("graphics driver '{}' runs without crash protection, {}", driver,
                own.error().message);
    return;
  }
  trial.lock.emplace(std::move(*own));
  trial.file = trial.folder / (name + ".txt");
  const std::filesystem::path fresh = FreshFile(trial.folder, driver);
  std::error_code error;
  if (!WriteMark(trial.file, "trying")) {
    REXLOG_WARN("graphics driver '{}' runs without crash protection, no file can be written in "
                "the settings folder",
                driver);
    DropOwn(trial);
  } else if (std::filesystem::exists(fresh, error)) {
    // (from here on a death leaves the trial file, which says the same)
    RemoveFile(fresh);
  }
}

}  // namespace

std::string BeginDriverTrial(const std::filesystem::path& folder, std::string_view wanted,
                             std::string_view fallback) {
  Trial& trial = GetTrial();
  std::lock_guard lock(trial.mutex);
  Reset(trial);
  trial.choice.wanted = wanted;
  trial.choice.used = wanted;
  trial.folder = folder.empty() ? std::filesystem::path(".") : folder;
  const std::vector<std::string> list = SplitNames(fallback);
  std::ranges::copy_if(list, std::back_inserter(trial.rest),
                       [wanted](const std::string& name) { return name != wanted; });
  if (list.empty() || list.front() == wanted) {
    return trial.choice.used;
  }
  trial.prefix = TrialPrefix(wanted);

  const std::vector<std::filesystem::path> dead = FindDead(trial.folder, trial.prefix);
  if (std::ranges::any_of(dead, SaysLost)) {
    trial.choice.reason = DriverFallbackReason::kDeviceLost;
    trial.choice.detail = "the graphics device was lost in an earlier run";
  } else if (dead.size() >= kDriverTrialFailures) {
    trial.choice.reason = DriverFallbackReason::kFailedStarts;
    trial.choice.detail =
        std::format("{} starts with it ended without an orderly end", dead.size());
  }
  if (trial.choice.reason != DriverFallbackReason::kNone) {
    trial.choice.used = trial.rest.front();
    trial.rest.erase(trial.rest.begin());
    // Last of all: a driver that failed before is better than no start.
    trial.rest.emplace_back(wanted);
    REXLOG_WARN("graphics driver '{}' is not used, {}: using '{}'", wanted, trial.choice.detail,
                trial.choice.used);
    return trial.choice.used;
  }
  StartTrial(trial);
  return trial.choice.used;
}

std::string GetTrialFallback() {
  Trial& trial = GetTrial();
  std::lock_guard lock(trial.mutex);
  return trial.rest.empty() ? std::string() : trial.rest.front();
}

std::string GetTrialFallbacks() {
  Trial& trial = GetTrial();
  std::lock_guard lock(trial.mutex);
  std::string names;
  for (const std::string& name : trial.rest) {
    names += (names.empty() ? "" : ",") + name;
  }
  return names;
}

void ReportDriverCannotStart(std::string_view detail) {
  Trial& trial = GetTrial();
  std::lock_guard lock(trial.mutex);
  // The rest of the run is another driver's: it must not count for or against this one.
  DropOwn(trial);
  if (trial.rest.empty()) {
    trial.choice.none_starts = true;
    trial.choice.detail = detail;
    return;
  }
  const std::string failed = std::exchange(trial.choice.used, trial.rest.front());
  trial.rest.erase(trial.rest.begin());
  REXLOG_WARN("graphics driver '{}' cannot start, {}: using '{}'", failed, detail,
              trial.choice.used);
  trial.choice.detail = detail;
  if (trial.choice.used == trial.choice.wanted) {
    // Back on the driver with the record, on trial again: once it runs well its record goes.
    trial.choice.reason = DriverFallbackReason::kOnlyOneLeft;
    StartTrial(trial);
    return;
  }
  if (trial.choice.reason == DriverFallbackReason::kNone) {
    trial.choice.reason = DriverFallbackReason::kCannotStart;
  }
  trial.choice.distrust_stored = Distrusted(trial.folder, trial.choice.used);
}

void ReportDriverSurface(bool connected) {
  Trial& trial = GetTrial();
  std::lock_guard lock(trial.mutex);
  (connected ? trial.surface_ready : trial.surface_failed) = true;
}

void ReportDriverPresented() {
  Trial& trial = GetTrial();
  std::lock_guard lock(trial.mutex);
  ++trial.presented;
}

void ReportDriverLost() {
  Trial& trial = GetTrial();
  std::lock_guard lock(trial.mutex);
  // (without our lock the file could not be written at the start either)
  if (!trial.lock || trial.file.empty()) {
    return;
  }
  // The process may live on for a while behind the crash message, and its window can still be closed:
  // from here on nothing takes the file away.
  trial.lost = true;
  if (!WriteMark(trial.file, kLostMark)) {
    REXLOG_WARN("graphics driver trial: the lost device could not be noted");
  }
}

void UpdateDriverTrial(u64 frames, std::chrono::steady_clock::time_point now) {
  Trial& trial = GetTrial();
  std::lock_guard lock(trial.mutex);
  const bool new_frame = frames != trial.frames;
  if (new_frame || !trial.looping) {
    trial.last_new_frame = now;
  }
  trial.frames = frames;
  trial.last_pass = now;
  trial.looping = true;
  // (a new frame: one that froze must not become proven by the time alone)
  if (!new_frame || trial.file.empty() || trial.proven || trial.lost || platform::detail::IsReporting() || !trial.surface_ready || frames < kDriverTrialFrames || trial.presented < kDriverTrialFrames ||
      now - trial.started < kDriverTrialTime) {
    return;
  }
  trial.proven = true;
  // The lock and the name stay ours: a device lost later writes the file again.
  RemoveFile(trial.file);
  for (const std::filesystem::path& file : FindDead(trial.folder, trial.prefix)) {
    RemoveFile(file);
  }
  REXLOG_INFO("graphics driver '{}' runs well", trial.choice.used);
}

void EndDriverTrial() {
  EndDriverTrial(platform::detail::IsReporting());
}

void EndDriverTrial(bool crashed, std::chrono::steady_clock::time_point now) {
  Trial& trial = GetTrial();
  std::lock_guard lock(trial.mutex);
  if (trial.lost || (crashed && !trial.proven)) {
    // The file stays, Reset frees its lock.
  } else if (trial.surface_failed && !trial.surface_ready && !trial.file.empty()) {
    REXLOG_WARN("graphics driver '{}' never showed a picture: a failed start", trial.choice.used);
  } else if (!trial.proven && trial.surface_ready && !trial.file.empty() && !trial.presented &&
             trial.frames >= kDriverTrialFrames && now - trial.started >= kDriverTrialTime) {
    REXLOG_WARN("graphics driver '{}' brought none of {} frames to the window: a failed start",
                trial.choice.used, trial.frames);
  } else if (!trial.proven && trial.surface_ready && trial.looping && !trial.file.empty() &&
             trial.last_pass - trial.last_new_frame >= kDriverTrialTime) {
    REXLOG_WARN("graphics driver '{}' showed no new frame for {} s before the end: a failed start",
                trial.choice.used,
                std::chrono::duration_cast<std::chrono::seconds>(trial.last_pass -
                                                                 trial.last_new_frame)
                    .count());
  } else {
    DropOwn(trial);
  }
  Reset(trial);
}

DriverFallback GetDriverFallback() {
  Trial& trial = GetTrial();
  std::lock_guard lock(trial.mutex);
  return trial.choice;
}

void ForgetDriverFailures(std::string_view driver) {
  Trial& trial = GetTrial();
  std::lock_guard lock(trial.mutex);
  if (trial.folder.empty()) {
    return;
  }
  const std::vector<std::filesystem::path> dead = FindDead(trial.folder, TrialPrefix(driver));
  for (const std::filesystem::path& file : dead) {
    RemoveFile(file);
  }
  if (!dead.empty()) {
    WriteMark(FreshFile(trial.folder, driver), "chosen again after it failed");
  }
  if (driver != trial.choice.wanted || trial.choice.used == trial.choice.wanted) {
    return;
  }
  trial.choice.reason = DriverFallbackReason::kNone;
  trial.choice.detail.clear();
}

}  // namespace rex::gpu
