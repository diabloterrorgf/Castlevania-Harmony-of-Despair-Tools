/**
 * @file        tests/unit/gpu/shader_precompile_test.cpp
 * @brief       The shader pre-compile's pure parts (OpenHoD fork): the progress board and its
 *              time-left estimate, the pipeline library file and names, the thread settings, the
 *              source registry and the overlay's progress line.
 */

#include "rex_test.h"

#include <chrono>
#include <filesystem>
#include <fstream>
#include <memory>
#include <string>
#include <vector>

#include <rex/gpu/shader_precompile.h>
#include <rex/platform/file.h>
#include <rex/platform/thread.h>
#include <rex/progress_board.h>

#include "gpu/xenos/d3d12/pipeline_library_file.h"
#include "gpu/xenos/pipeline/shader/stored_ucode.h"
#include "ui/native/native_overlay.h"

using namespace std::chrono_literals;
using rex::ProgressBoard;
using rex::TimeLeftEstimator;
namespace plf = rex::gpu::d3d12::pipeline_library_file;

namespace {

std::vector<rex::u8> Bytes(std::string_view text) {
  return std::vector<rex::u8>(text.begin(), text.end());
}

}  // namespace

// --- Shader storage file -------------------------------------------------------------------------

REX_TEST_CASE("a stored shader's count is held against the file before memory is taken",
              "[gpu][precompile]") {
  const std::filesystem::path path =
      std::filesystem::temp_directory_path() / "rex_stored_ucode_test.xsh";
  std::filesystem::remove(path);
  std::fstream file;
  REQUIRE(rex::platform::OpenStorageFile(file, path));
  const rex::u32 words[4] = {1, 2, 3, 4};
  rex::platform::AppendStorageFile(file, words, sizeof(words));
  file.flush();
  file.seekg(0);
  std::vector<rex::u32> ucode;
  // A damaged count: 8 GB, more than many PCs can give (the game ended at every start).
  CHECK_FALSE(rex::gpu::ReadStoredUcode(file, sizeof(words), 0x7FFFFFFF, ucode));
  CHECK_FALSE(rex::gpu::ReadStoredUcode(file, sizeof(words), 5, ucode));
  CHECK(ucode.capacity() == 0);
  REQUIRE(rex::gpu::ReadStoredUcode(file, sizeof(words), 4, ucode));
  CHECK(ucode == std::vector<rex::u32>{1, 2, 3, 4});
  CHECK(rex::gpu::ReadStoredUcode(file, 0, 0, ucode));
  CHECK(ucode.empty());
  file.close();
  std::filesystem::remove(path);
}

// --- Progress board ----------------------------------------------------------------------------

REX_TEST_CASE("the progress board keeps lines in order and replaces a line by id", "[gpu][precompile]") {
  ProgressBoard& board = ProgressBoard::Get();
  board.Clear();
  REQUIRE_FALSE(board.HasContent());
  board.Set("a", "first", 0.25f);
  board.Set("b", "second", -1.0f);
  board.Set("a", "first again", 2.0f);
  REQUIRE(board.HasContent());
  const auto lines = board.Snapshot();
  REQUIRE(lines.size() == 2);
  CHECK(lines[0].id == "a");
  CHECK(lines[0].text == "first again");
  CHECK(lines[0].fraction == 1.0f);  // clamped
  CHECK(lines[1].fraction < 0.0f);
  board.Remove("b");
  CHECK(board.Snapshot().size() == 1);
  board.Clear();
  CHECK_FALSE(board.HasContent());
}

REX_TEST_CASE("a finished progress line shows its text without a bar until its time ends",
              "[gpu][precompile]") {
  ProgressBoard& board = ProgressBoard::Get();
  board.Clear();
  const auto t0 = ProgressBoard::Clock::now();
  board.Set("shaders", "pre-compiling 1/2", 0.5f);
  board.Finish("shaders", "done (2)", 8.0, t0);
  auto lines = board.Snapshot(t0 + 7s);
  REQUIRE(lines.size() == 1);
  CHECK(lines[0].text == "done (2)");
  CHECK(lines[0].fraction < 0.0f);
  CHECK(board.Snapshot(t0 + 9s).empty());
  CHECK_FALSE(board.HasContent());
}

// --- Time left -----------------------------------------------------------------------------------

REX_TEST_CASE("the time left appears after 6 samples over 5 seconds", "[gpu][precompile]") {
  TimeLeftEstimator eta;
  const auto t0 = TimeLeftEstimator::Clock::now();
  // 10 of 100 per second: 90 left after 1 s ... estimates once 6 samples span 5 s.
  std::string text;
  for (int s = 0; s <= 4; ++s) {
    text = eta.Update(10.0 * s, 100.0, t0 + std::chrono::seconds(s));
    CHECK(text.empty());
  }
  text = eta.Update(50.0, 100.0, t0 + 5s);
  CHECK(text == " - about 00:00:05 left");
  // Within the same second no new sample: the same text.
  CHECK(eta.Update(55.0, 100.0, t0 + 5500ms) == text);
  // Done: nothing.
  CHECK(eta.Update(100.0, 100.0, t0 + 10s).empty());
}

REX_TEST_CASE("a new total starts the estimate over", "[gpu][precompile]") {
  TimeLeftEstimator eta;
  const auto t0 = TimeLeftEstimator::Clock::now();
  for (int s = 0; s <= 5; ++s) {
    eta.Update(10.0 * s, 100.0, t0 + std::chrono::seconds(s));
  }
  CHECK(eta.Update(60.0, 200.0, t0 + 6s).empty());
}

// --- Pipeline library file ---------------------------------------------------------------------

REX_TEST_CASE("the pipeline library file round-trips its blob for the same build", "[gpu][precompile]") {
  const auto blob = Bytes("serialized library bytes");
  const auto file = plf::Make("build-1", blob);
  REQUIRE(file.size() == plf::kHeaderBytes + blob.size());
  const auto parsed = plf::Parse(file, "build-1");
  REQUIRE(parsed.has_value());
  CHECK(std::vector<rex::u8>(parsed->begin(), parsed->end()) == blob);
}

REX_TEST_CASE("the pipeline library file of another build, version or a damaged one is refused",
              "[gpu][precompile]") {
  const auto blob = Bytes("serialized library bytes");
  auto file = plf::Make("build-1", blob);
  CHECK_FALSE(plf::Parse(file, "build-2").has_value());
  auto other_version = file;
  other_version[4] ^= 1;
  CHECK_FALSE(plf::Parse(other_version, "build-1").has_value());
  auto damaged = file;
  damaged.back() ^= 0x40;
  CHECK_FALSE(plf::Parse(damaged, "build-1").has_value());
  auto cut = file;
  cut.pop_back();
  CHECK_FALSE(plf::Parse(cut, "build-1").has_value());
  CHECK_FALSE(plf::Parse(std::span<const rex::u8>(file.data(), 10), "build-1").has_value());
  // An identity longer than the field is cut the same way on both sides.
  const std::string long_id(100, 'x');
  CHECK(plf::Parse(plf::Make(long_id, blob), long_id).has_value());
}

REX_TEST_CASE("a pipeline name changes with any description or bytecode byte", "[gpu][precompile]") {
  std::vector<rex::u8> description(64, 7);
  std::vector<rex::u8> vs(32, 1), ps(16, 2);
  auto name = [&] {
    const std::span<const rex::u8> codes[] = {vs, ps, {}, {}, {}};
    return plf::Name(description, codes);
  };
  const std::wstring base = name();
  CHECK(base.size() == 32);
  CHECK(name() == base);
  description[10] ^= 1;
  CHECK(name() != base);
  description[10] ^= 1;
  ps[3] ^= 1;
  CHECK(name() != base);
  ps[3] ^= 1;
  vs.push_back(0);
  CHECK(name() != base);
  vs.pop_back();
  CHECK(name() == base);
  // The same bytes in another stage give another name.
  const std::span<const rex::u8> moved[] = {vs, {}, ps, {}, {}};
  CHECK(plf::Name(description, moved) != base);
}

// --- Settings ------------------------------------------------------------------------------------

REX_TEST_CASE("gpu.precompile_threads maps to a thread count", "[gpu][precompile]") {
  using rex::gpu::PrecompileThreadCount;
  CHECK(PrecompileThreadCount(-2, 16) == 13);
  CHECK(PrecompileThreadCount(-2, 3) == 1);
  CHECK(PrecompileThreadCount(-2, 0) == 1);
  CHECK(PrecompileThreadCount(-1, 16) == 16);
  CHECK(PrecompileThreadCount(0, 16) == 8);
  CHECK(PrecompileThreadCount(0, 1) == 1);
  CHECK(PrecompileThreadCount(4, 16) == 4);
  CHECK(PrecompileThreadCount(64, 16) == 16);
}

REX_TEST_CASE("gpu.precompile_priority maps 0 to 5 onto thread priorities", "[gpu][precompile]") {
  using rex::gpu::PrecompileThreadPriority;
  using rex::platform::ThreadPriority;
  CHECK(PrecompileThreadPriority(0) == ThreadPriority::kLowest);
  CHECK(PrecompileThreadPriority(2) == ThreadPriority::kBelowNormal);
  CHECK(PrecompileThreadPriority(3) == ThreadPriority::kNormal);
  CHECK(PrecompileThreadPriority(4) == ThreadPriority::kAboveNormal);
  CHECK(PrecompileThreadPriority(5) == ThreadPriority::kHighest);
  CHECK(PrecompileThreadPriority(99) == ThreadPriority::kHighest);
  CHECK(PrecompileThreadPriority(-5) == ThreadPriority::kLowest);
}

// --- Source registry ---------------------------------------------------------------------------

REX_TEST_CASE("pre-compile sources are taken once and the listener hears each add",
              "[gpu][precompile]") {
  (void)rex::gpu::TakePrecompileSources();
  int heard = 0;
  {
    auto guard = rex::gpu::SetPrecompileListener([&] { ++heard; });
    rex::gpu::PrecompileSource source;
    source.name = "test";
    source.shaders.push_back({rex::xenos::ShaderType::kPixel, {1, 2, 3}});
    rex::gpu::AddPrecompileSource(std::move(source));
    CHECK(heard == 1);
    auto taken = rex::gpu::TakePrecompileSources();
    REQUIRE(taken.size() == 1);
    CHECK(taken[0].name == "test");
    CHECK(taken[0].shaders[0].ucode.size() == 3);
    CHECK(rex::gpu::TakePrecompileSources().empty());
  }
  rex::gpu::AddPrecompileSource({});
  CHECK(heard == 1);  // the listener's guard is gone
  (void)rex::gpu::TakePrecompileSources();
  rex::gpu::SetPrecompileLabel("OpenHoD");
  CHECK(rex::gpu::GetPrecompileLabel() == "OpenHoD");
  rex::gpu::SetPrecompileLabel("");
}

// --- Overlay -------------------------------------------------------------------------------------

REX_TEST_CASE("the native overlay draws a progress line with its bar top-left", "[gpu][precompile]") {
  rex::ui::native::NoticeBoard notices;
  rex::ui::native::NativeOverlay overlay({}, notices);
  ProgressBoard& board = ProgressBoard::Get();
  board.Clear();
  const auto now = std::chrono::steady_clock::now();
  CHECK(overlay.BuildFrame(1280, 720, now) == nullptr);

  auto top_left_extent = [](const rex::NativeOverlayFrame& frame) {
    rex::f32 max_x = 0.0f, max_y = 0.0f;
    for (const auto& v : frame.vertices) {
      max_x = std::max(max_x, v.x);
      max_y = std::max(max_y, v.y);
    }
    return std::pair{max_x, max_y};
  };

  board.Set("shaders", "OpenHoD: pre-compiling shaders 0/10 - 0%", 0.0f);
  const rex::NativeOverlayFrame* frame = overlay.BuildFrame(1280, 720, now);
  REQUIRE(frame != nullptr);
  const size_t vertices_empty_bar = frame->vertices.size();
  const auto [x0, y0] = top_left_extent(*frame);
  CHECK(x0 < 640.0f);
  CHECK(y0 < 120.0f);

  // Half done: the filled part of the bar is one more rectangle.
  board.Set("shaders", "OpenHoD: pre-compiling shaders 0/10 - 0%", 0.5f);
  frame = overlay.BuildFrame(1280, 720, now);
  REQUIRE(frame != nullptr);
  CHECK(frame->vertices.size() == vertices_empty_bar + 4);

  // The done line has no bar at all.
  board.Finish("shaders", "OpenHoD: pre-compiling shaders 0/10 - 0%", 8.0, now);
  frame = overlay.BuildFrame(1280, 720, now);
  REQUIRE(frame != nullptr);
  CHECK(frame->vertices.size() == vertices_empty_bar - 4);

  board.Clear();
  CHECK(overlay.BuildFrame(1280, 720, now) == nullptr);
}
