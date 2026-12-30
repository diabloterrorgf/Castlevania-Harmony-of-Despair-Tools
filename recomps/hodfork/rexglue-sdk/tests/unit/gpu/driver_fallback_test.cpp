/**
 * @file        tests/unit/gpu/driver_fallback_test.cpp
 * @brief       The trial of a graphics driver and its fallback (OpenHoD fork)
 */

#include "rex_test.h"

#include <catch2/generators/catch_generators.hpp>

#include <chrono>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

#include <rex/gpu/driver_fallback.h>
#include <rex/platform/process.h>

#include "temp_folder.h"

namespace {

using namespace std::chrono_literals;
using namespace rex::gpu;
using Reason = DriverFallbackReason;

struct Fixture {
  ~Fixture() { EndDriverTrial(); }

  std::string Begin(std::string_view wanted = "vulkan", std::string_view fallback = "d3d12") {
    return BeginDriverTrial(folder.path, wanted, fallback);
  }

  /** What a dead run leaves: its file, and no lock. */
  void Leave(const std::string& name, const std::string& text = "trying") {
    std::ofstream(folder.path / (name + ".txt")) << text << "\n";
  }

  std::vector<std::string> Files() {
    std::vector<std::string> names;
    for (const auto& entry : std::filesystem::directory_iterator(folder.path)) {
      names.push_back(entry.path().filename().string());
    }
    return names;
  }

  static std::string Read(const std::filesystem::path& file) {
    std::ifstream in(file);
    std::string line;
    std::getline(in, line);
    return line;
  }

  static void Present(rex::u64 pictures = kDriverTrialFrames) {
    for (rex::u64 i = 0; i < pictures; ++i) {
      ReportDriverPresented();
    }
  }

  static auto Later() { return std::chrono::steady_clock::now() + kDriverTrialTime + 1s; }

  rex::test::TempFolder folder{"rex_driver_trial_"};
};

}  // namespace

REX_TEST_CASE_METHOD(Fixture, "a driver trial leaves nothing after an orderly end",
                     "[gpu][driver_fallback]") {
  CHECK(Begin() == "vulkan");
  CHECK(GetDriverFallback().reason == Reason::kNone);
  CHECK(GetTrialFallback() == "d3d12");
  REQUIRE(Files().size() == 1);
  CHECK(Files()[0].starts_with("gpu-trial-vulkan-"));
  EndDriverTrial();
  CHECK(Files().empty());
  CHECK(GetDriverFallback().used.empty());
}

REX_TEST_CASE_METHOD(Fixture, "without a fallback, or on the fallback itself, there is no trial",
                     "[gpu][driver_fallback]") {
  Leave("gpu-trial-vulkan-1-1");
  Leave("gpu-trial-vulkan-2-2", "lost");
  CHECK(Begin("vulkan", "") == "vulkan");
  CHECK(GetTrialFallback().empty());
  ReportDriverCannotStart("x");
  CHECK(GetDriverFallback().reason == Reason::kNone);
  ReportDriverLost();
  CHECK(Files().size() == 2);
  CHECK(Begin("d3d12", "d3d12") == "d3d12");
  CHECK(Files().size() == 2);
}

REX_TEST_CASE_METHOD(Fixture, "two dead starts use the fallback, one does not",
                     "[gpu][driver_fallback]") {
  Leave("gpu-trial-vulkan-1-1");
  CHECK(Begin() == "vulkan");
  EndDriverTrial();
  CHECK(Files().size() == 1);  // an early orderly end changes nothing
  Leave("gpu-trial-vulkan-2-2");
  CHECK(Begin() == "d3d12");
  const DriverFallback choice = GetDriverFallback();
  CHECK(choice.reason == Reason::kFailedStarts);
  CHECK(choice.wanted == "vulkan");
  CHECK(choice.used == "d3d12");
  CHECK(GetTrialFallback() == "vulkan");  // only if Direct3D 12 cannot start
  // The fallback's run is no trial, whatever happens in it, and the next start stays on it.
  ReportDriverSurface(true);
  UpdateDriverTrial(100000, Later());
  ReportDriverLost();
  EndDriverTrial();
  CHECK(Files().size() == 2);
  CHECK(Begin() == "d3d12");
}

REX_TEST_CASE_METHOD(Fixture, "another driver's files and other files do not count",
                     "[gpu][driver_fallback]") {
  Leave("gpu-trial-metal-1-1");
  Leave("gpu-trial-metal-2-2", "lost");
  Leave("notes");
  CHECK(Begin() == "vulkan");
}

REX_TEST_CASE_METHOD(Fixture, "the file of a running process does not count",
                     "[gpu][driver_fallback]") {
  Leave("gpu-trial-vulkan-1-1");
  Leave("gpu-trial-vulkan-2-2");
  {
    auto running = rex::platform::InstanceLock::Acquire("gpu-trial-vulkan-2-2");
    REQUIRE(running);
    CHECK(Begin() == "vulkan");
    ReportDriverSurface(true);
    Present();
    UpdateDriverTrial(kDriverTrialFrames, Later());
    // Our own and the dead one are gone, the running copy keeps its file.
    REQUIRE(Files() == std::vector<std::string>{"gpu-trial-vulkan-2-2.txt"});
    EndDriverTrial();
  }
  Leave("gpu-trial-vulkan-3-3");
  CHECK(Begin() == "d3d12");
}

REX_TEST_CASE_METHOD(Fixture, "a trial needs the frames, the time and a connected window",
                     "[gpu][driver_fallback]") {
  Leave("gpu-trial-vulkan-1-1");
  CHECK(Begin() == "vulkan");
  UpdateDriverTrial(kDriverTrialFrames, Later());
  CHECK(Files().size() == 2);
  ReportDriverSurface(true);
  UpdateDriverTrial(kDriverTrialFrames - 1, Later());
  CHECK(Files().size() == 2);
  UpdateDriverTrial(kDriverTrialFrames);
  CHECK(Files().size() == 2);
  UpdateDriverTrial(kDriverTrialFrames, Later());  // the time alone: the picture may be frozen
  CHECK(Files().size() == 2);
  UpdateDriverTrial(kDriverTrialFrames + 1, Later());
  CHECK(Files().size() == 2);  // no picture reached the window
  Present(kDriverTrialFrames - 1);
  UpdateDriverTrial(kDriverTrialFrames + 2, Later());
  CHECK(Files().size() == 2);
  Present(1);
  UpdateDriverTrial(kDriverTrialFrames + 3, Later());
  CHECK(Files().empty());
}

REX_TEST_CASE_METHOD(Fixture, "a run whose frames never reached the window is a failed start",
                     "[gpu][driver_fallback]") {
  CHECK(Begin() == "vulkan");
  ReportDriverSurface(true);
  UpdateDriverTrial(kDriverTrialFrames, Later());
  EndDriverTrial(false, Later());
  CHECK(Files().size() == 1);
  // One picture is enough not to blame the driver, and so is an early end.
  CHECK(Begin() == "vulkan");
  ReportDriverSurface(true);
  Present(1);
  UpdateDriverTrial(kDriverTrialFrames, Later());
  EndDriverTrial(false, Later());
  CHECK(Files().size() == 1);
  CHECK(Begin() == "vulkan");
  ReportDriverSurface(true);
  UpdateDriverTrial(kDriverTrialFrames);
  EndDriverTrial(false);
  CHECK(Files().size() == 1);
}

REX_TEST_CASE_METHOD(Fixture,
                     "a main loop that was held, as by the title bar, is no frozen picture",
                     "[gpu][driver_fallback]") {
  CHECK(Begin() == "vulkan");
  ReportDriverSurface(true);
  Present(5);
  UpdateDriverTrial(5);
  EndDriverTrial(false, Later());
  CHECK(Files().empty());
}

REX_TEST_CASE_METHOD(Fixture, "after a failed start what the driver keeps on disk is not trusted",
                     "[gpu][driver_fallback]") {
  CHECK(Begin() == "vulkan");
  CHECK_FALSE(GetDriverFallback().distrust_stored);
  EndDriverTrial(true);
  CHECK(Begin() == "vulkan");
  CHECK(GetDriverFallback().distrust_stored);
  EndDriverTrial();
  // Chosen again after a lost device: once, for that driver only.
  for (const auto& entry : std::filesystem::directory_iterator(folder.path)) {
    std::filesystem::remove(entry.path());
  }
  Leave("gpu-trial-vulkan-1-1", "lost");
  CHECK(Begin() == "d3d12");
  ForgetDriverFailures("vulkan");
  EndDriverTrial();
  CHECK(Begin("metal") == "metal");
  CHECK_FALSE(GetDriverFallback().distrust_stored);
  EndDriverTrial();
  CHECK(Begin() == "vulkan");
  CHECK(GetDriverFallback().distrust_stored);
  EndDriverTrial();
  CHECK(Files().empty());
  CHECK(Begin() == "vulkan");
  CHECK_FALSE(GetDriverFallback().distrust_stored);
}

REX_TEST_CASE_METHOD(Fixture, "a run whose window never connected is a failed start",
                     "[gpu][driver_fallback]") {
  for (int run = 0; run < 2; ++run) {
    CHECK(Begin() == "vulkan");
    ReportDriverSurface(false);
    UpdateDriverTrial(100000, Later());
    EndDriverTrial();
    CHECK(Files().size() == static_cast<size_t>(run + 1));
  }
  CHECK(Begin() == "d3d12");
}

REX_TEST_CASE_METHOD(Fixture, "a window that connects at the second try is no failure",
                     "[gpu][driver_fallback]") {
  CHECK(Begin() == "vulkan");
  ReportDriverSurface(false);
  ReportDriverSurface(true);
  EndDriverTrial();
  CHECK(Files().empty());
}

REX_TEST_CASE_METHOD(Fixture, "a crash behind its message box is a failed start, unless proven",
                     "[gpu][driver_fallback]") {
  for (int run = 0; run < 2; ++run) {
    CHECK(Begin() == "vulkan");
    EndDriverTrial(true);
    CHECK(Files().size() == static_cast<size_t>(run + 1));
  }
  CHECK(Begin() == "d3d12");
  ForgetDriverFailures("vulkan");
  EndDriverTrial();
  CHECK(Begin() == "vulkan");
  ReportDriverSurface(true);
  Present();
  UpdateDriverTrial(kDriverTrialFrames, Later());
  EndDriverTrial(true);
  CHECK(Files().empty());
}

REX_TEST_CASE_METHOD(Fixture, "a picture that froze before the window was closed is a failed start",
                     "[gpu][driver_fallback]") {
  const rex::u64 frames = GENERATE(0, 100);
  for (int run = 0; run < 2; ++run) {
    CHECK(Begin() == "vulkan");
    ReportDriverSurface(true);
    UpdateDriverTrial(frames);
    UpdateDriverTrial(frames, Later());
    EndDriverTrial(false, Later());
    CHECK(Files().size() == static_cast<size_t>(run + 1));
  }
  CHECK(Begin() == "d3d12");
}

REX_TEST_CASE_METHOD(Fixture,
                     "an early end with a moving picture, or before the main loop, is none",
                     "[gpu][driver_fallback]") {
  CHECK(Begin() == "vulkan");
  ReportDriverSurface(true);
  UpdateDriverTrial(1);
  UpdateDriverTrial(100, Later());
  EndDriverTrial(false, Later());
  CHECK(Files().empty());
  // A message box in OnInit may stand for minutes.
  CHECK(Begin() == "vulkan");
  ReportDriverSurface(true);
  EndDriverTrial(false, Later());
  CHECK(Files().empty());
}

REX_TEST_CASE_METHOD(Fixture, "a lost device uses the fallback at the next start",
                     "[gpu][driver_fallback]") {
  const bool proven = GENERATE(false, true);
  CHECK(Begin() == "vulkan");
  if (proven) {
    ReportDriverSurface(true);
    Present();
    UpdateDriverTrial(kDriverTrialFrames, Later());
    REQUIRE(Files().empty());
  }
  ReportDriverLost();
  REQUIRE(Files().size() == 1);
  CHECK(Read(folder.path / Files()[0]) == "lost");
  // Behind the crash message the app runs on, and the player closes the window: the file stays.
  ReportDriverSurface(true);
  UpdateDriverTrial(100000, Later());
  CHECK(Files().size() == 1);
  EndDriverTrial();
  REQUIRE(Files().size() == 1);
  CHECK(Begin() == "d3d12");
  CHECK(GetDriverFallback().reason == Reason::kDeviceLost);
}

REX_TEST_CASE_METHOD(Fixture, "a driver that cannot start is no failed start",
                     "[gpu][driver_fallback]") {
  Leave("gpu-trial-vulkan-1-1");
  CHECK(Begin() == "vulkan");
  ReportDriverCannotStart("no device");
  const DriverFallback choice = GetDriverFallback();
  CHECK(choice.reason == Reason::kCannotStart);
  CHECK(choice.used == "d3d12");
  CHECK(choice.detail == "no device");
  // Direct3D 12's frames neither clear nor add to Vulkan's record.
  ReportDriverSurface(true);
  UpdateDriverTrial(100000, Later());
  ReportDriverLost();
  CHECK(Files() == std::vector<std::string>{"gpu-trial-vulkan-1-1.txt"});
  EndDriverTrial();
  CHECK(Begin() == "vulkan");
}

REX_TEST_CASE_METHOD(Fixture, "a driver with a record is still there when nothing else starts",
                     "[gpu][driver_fallback]") {
  const bool lost = GENERATE(false, true);
  Leave("gpu-trial-vulkan-1-1", lost ? "lost" : "trying");
  Leave("gpu-trial-vulkan-2-2");
  CHECK(Begin() == "d3d12");
  CHECK(GetTrialFallback() == "vulkan");
  CHECK(Files().size() == 2);
  ReportDriverCannotStart("no adapter");
  const DriverFallback choice = GetDriverFallback();
  CHECK(choice.reason == Reason::kOnlyOneLeft);
  CHECK(choice.used == "vulkan");
  CHECK(choice.distrust_stored);
  CHECK(choice.detail == "no adapter");
  CHECK(GetTrialFallback().empty());
  CHECK(Files().size() == 3);
  SECTION("it dies again: the next start still offers it") {
    EndDriverTrial(true);
    CHECK(Files().size() == 3);
    CHECK(Begin() == "d3d12");
    CHECK(GetTrialFallback() == "vulkan");
  }
  SECTION("it loses the device") {
    ReportDriverLost();
    EndDriverTrial();
    CHECK(Files().size() == 3);
    CHECK(Begin() == "d3d12");
    CHECK(GetTrialFallback() == "vulkan");
  }
  SECTION("it runs well: the next start uses it at once") {
    ReportDriverSurface(true);
    Present();
    UpdateDriverTrial(kDriverTrialFrames, Later());
    CHECK(Files().empty());
    EndDriverTrial();
    CHECK(Begin() == "vulkan");
    CHECK(GetDriverFallback().reason == Reason::kNone);
  }
  SECTION("it cannot start either") {
    ReportDriverCannotStart("both");
    CHECK(GetDriverFallback().none_starts);
    CHECK(GetDriverFallback().detail == "both");
    EndDriverTrial();
    CHECK(Files().size() == 2);
  }
}

REX_TEST_CASE_METHOD(Fixture, "the drivers after the first are only for one that cannot start",
                     "[gpu][driver_fallback]") {
  // On the first one's own setting: no trial, nothing written, the next one is there.
  CHECK(Begin("d3d12", "d3d12, vulkan") == "d3d12");
  CHECK(Files().empty());
  CHECK(GetTrialFallback() == "vulkan");
  EndDriverTrial(true);
  CHECK(Files().empty());
  CHECK(Begin("d3d12", "d3d12,vulkan") == "d3d12");
  ReportDriverCannotStart("no adapter");
  CHECK(GetDriverFallback().reason == Reason::kCannotStart);
  CHECK(GetDriverFallback().used == "vulkan");
  CHECK(GetTrialFallback().empty());
  CHECK(Files().empty());
  EndDriverTrial();
  // Another setting goes down the list.
  CHECK(Begin("metal", "d3d12,vulkan") == "metal");
  CHECK(GetTrialFallbacks() == "d3d12,vulkan");
  ReportDriverCannotStart("x");
  CHECK(GetDriverFallback().used == "d3d12");
  ReportDriverCannotStart("y");
  CHECK(GetDriverFallback().used == "vulkan");
  CHECK(GetDriverFallback().reason == Reason::kCannotStart);
  EndDriverTrial();
  // With a record, the driver comes back once and last.
  Leave("gpu-trial-vulkan-1-1", "lost");
  CHECK(Begin("vulkan", "d3d12,vulkan") == "d3d12");
  CHECK(GetTrialFallbacks() == "vulkan");
}

REX_TEST_CASE_METHOD(Fixture, "choosing the driver again clears its record",
                     "[gpu][driver_fallback]") {
  Leave("gpu-trial-vulkan-1-1", "lost");
  CHECK(Begin() == "d3d12");
  ForgetDriverFailures("vulkan");
  CHECK(Files() == std::vector<std::string>{"gpu-fresh-vulkan.txt"});
  CHECK(GetDriverFallback().reason == Reason::kNone);
  CHECK(GetDriverFallback().used == "d3d12");  // this run stays as it is
  EndDriverTrial();
  CHECK(Begin() == "vulkan");
}

REX_TEST_CASE_METHOD(Fixture, "a run on the fallback's own setting can clear the other's record",
                     "[gpu][driver_fallback]") {
  Leave("gpu-trial-vulkan-1-1");
  Leave("gpu-trial-vulkan-2-2");
  Leave("gpu-trial-metal-3-3");
  CHECK(Begin("d3d12", "d3d12") == "d3d12");
  ForgetDriverFailures("vulkan");
  CHECK(Files() == std::vector<std::string>{"gpu-fresh-vulkan.txt", "gpu-trial-metal-3-3.txt"});
  EndDriverTrial();
  CHECK(Begin() == "vulkan");
}

REX_TEST_CASE_METHOD(Fixture, "a folder that cannot be written starts the driver unprotected",
                     "[gpu][driver_fallback]") {
  CHECK(BeginDriverTrial(folder.path / "missing", "vulkan", "d3d12") == "vulkan");
  CHECK(GetTrialFallback() == "d3d12");
  ReportDriverLost();
  EndDriverTrial();
  CHECK(Files().empty());
}

REX_TEST_CASE_METHOD(Fixture, "a driver name is only a part of the file name",
                     "[gpu][driver_fallback]") {
  CHECK(Begin("../v:k") == "../v:k");
  REQUIRE(Files().size() == 1);
  CHECK(Files()[0].starts_with("gpu-trial-___v_k-"));
}
