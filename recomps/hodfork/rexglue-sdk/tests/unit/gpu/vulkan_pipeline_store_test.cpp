/**
 * @file        tests/unit/gpu/vulkan_pipeline_store_test.cpp
 * @brief       The compiled Vulkan pipelines kept between starts (OpenHoD fork): the file, the
 *              store around a VkPipelineCache with a made-up driver, and the pre-compile's threads
 *              and progress.
 */

#include "rex_test.h"

#include <atomic>
#include <chrono>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <string>
#include <thread>
#include <vector>

#include <rex/gpu/start_progress.h>
#include <rex/progress_board.h>

#include "gpu/xenos/pipeline/shader/stored_ucode.h"
#include "gpu/xenos/precompile_workers.h"
#include "gpu/xenos/side_by_side.h"
#include "gpu/xenos/vulkan/pipeline_store.h"
#include "gpu/xenos/vulkan/pipeline_store_file.h"

using namespace std::chrono_literals;
using rex::ProgressBoard;
using rex::u32;
using rex::u8;
using rex::gpu::PrecompileProgress;
using rex::gpu::PrecompileWorkers;
using rex::gpu::vulkan::PipelineStore;
using rex::gpu::vulkan::PipelineStoreDevice;
namespace psf = rex::gpu::vulkan::pipeline_store_file;

namespace {

/** A driver with one pipeline cache whose data is `content`. */
struct FakeDriver {
  static inline std::vector<u8> content;
  static inline bool refuse_data = false;
  static inline bool refuse_all = false;
  /** Bytes other threads add after each size query. */
  static inline size_t grow = 0;
  static inline u32 alive = 0;

  static void Reset() {
    content.clear();
    refuse_data = refuse_all = false;
    grow = 0;
    alive = 0;
  }

  static VKAPI_ATTR VkResult VKAPI_CALL Create(VkDevice, const VkPipelineCacheCreateInfo* info,
                                               const VkAllocationCallbacks*,
                                               VkPipelineCache* cache) {
    if (refuse_all || (refuse_data && info->initialDataSize)) {
      return VK_ERROR_INITIALIZATION_FAILED;
    }
    const auto* data = static_cast<const u8*>(info->pInitialData);
    content.assign(data, data + info->initialDataSize);
    ++alive;
    *cache = reinterpret_cast<VkPipelineCache>(static_cast<uintptr_t>(0x1234));
    return VK_SUCCESS;
  }
  static VKAPI_ATTR void VKAPI_CALL Destroy(VkDevice, VkPipelineCache,
                                            const VkAllocationCallbacks*) {
    --alive;
  }
  static VKAPI_ATTR VkResult VKAPI_CALL GetData(VkDevice, VkPipelineCache, size_t* size,
                                                void* data) {
    if (!data) {
      *size = content.size();
      content.resize(content.size() + grow, 0xEE);
      return VK_SUCCESS;
    }
    const bool fits = *size >= content.size();
    *size = std::min(*size, content.size());
    std::memcpy(data, content.data(), *size);
    return fits ? VK_SUCCESS : VK_INCOMPLETE;
  }

  static PipelineStoreDevice Device() { return {VK_NULL_HANDLE, Create, Destroy, GetData}; }
};

std::vector<u8> Bytes(std::string_view text) { return {text.begin(), text.end()}; }

psf::Key TestKey() {
  psf::Key key;
  key.build = psf::BuildHash("build-1");
  key.vendor_id = 0x10DE;
  key.device_id = 0x2684;
  key.driver_version = 7;
  key.cache_uuid.fill(0xAB);
  return key;
}

struct TempFolder {
  std::filesystem::path path =
      std::filesystem::temp_directory_path() /
      ("rex_pipeline_store_" +
       std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
  ~TempFolder() {
    std::error_code ec;
    std::filesystem::remove_all(path, ec);
  }
};

psf::ParseResult ParseResultOf(const std::vector<u8>& file, const psf::Key& key) {
  std::span<const u8> data;
  return psf::Parse(file, key, data);
}

std::vector<u8> ReadFile(const std::filesystem::path& path) {
  std::ifstream in(path, std::ios::binary);
  return {std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>()};
}

}  // namespace

REX_TEST_CASE("the pipeline store file gives back its data to the same build, card and driver",
              "[gpu][precompile]") {
  const auto data = Bytes("the driver's data");
  const auto file = psf::Make(TestKey(), data);
  std::span<const u8> parsed;
  REQUIRE(psf::Parse(file, TestKey(), parsed) == psf::ParseResult::kOk);
  CHECK(std::vector<u8>(parsed.begin(), parsed.end()) == data);
}

REX_TEST_CASE("the pipeline store file says why it cannot be used", "[gpu][precompile]") {
  using enum psf::ParseResult;
  const auto file = psf::Make(TestKey(), Bytes("the driver's data"));

  psf::Key key = TestKey();
  key.build = psf::BuildHash("build-2");
  CHECK(ParseResultOf(file, key) == kOtherBuild);
  key = TestKey();
  key.vendor_id = 0x1002;
  CHECK(ParseResultOf(file, key) == kOtherDevice);
  key = TestKey();
  key.device_id ^= 1;
  CHECK(ParseResultOf(file, key) == kOtherDevice);
  key = TestKey();
  key.driver_version = 8;
  CHECK(ParseResultOf(file, key) == kOtherDriver);
  key = TestKey();
  key.cache_uuid[15] ^= 1;
  CHECK(ParseResultOf(file, key) == kOtherDriver);

  auto damaged = file;
  damaged.back() ^= 0x40;
  CHECK(ParseResultOf(damaged, TestKey()) == kDamaged);
  auto cut = file;
  cut.pop_back();
  CHECK(ParseResultOf(cut, TestKey()) == kDamaged);
  auto longer = file;
  longer.push_back(0);
  CHECK(ParseResultOf(longer, TestKey()) == kDamaged);
  auto other_version = file;
  other_version[4] ^= 0x80;
  CHECK(ParseResultOf(other_version, TestKey()) == kNotAStore);
  CHECK(ParseResultOf(std::vector<u8>(file.begin(), file.begin() + 20), TestKey()) == kNotAStore);
  CHECK(ParseResultOf({}, TestKey()) == kNotAStore);
}

REX_TEST_CASE("the pipeline store keeps the driver's data for the next start",
              "[gpu][precompile]") {
  FakeDriver::Reset();
  TempFolder folder;
  const auto path = folder.path / "local" / "test.vk.pcache";
  {
    PipelineStore store;
    CHECK(store.Get() == VK_NULL_HANDLE);
    REQUIRE(store.Open(FakeDriver::Device(), path, TestKey()));
    CHECK(FakeDriver::content.empty());
    CHECK(store.Get() != VK_NULL_HANDLE);
    FakeDriver::content = Bytes("two pipelines");
    CHECK(store.NoteCreated(false));
    CHECK_FALSE(store.NoteCreated(false));  // dirty already
    CHECK_FALSE(store.NoteCreated(true));
    CHECK(store.GetBuilt() == 2);
    CHECK(store.GetHits() == 1);
  }
  CHECK(FakeDriver::alive == 0);
  CHECK_FALSE(std::filesystem::exists(path.string() + ".tmp"));

  FakeDriver::Reset();
  {
    PipelineStore store;
    REQUIRE(store.Open(FakeDriver::Device(), path, TestKey()));
    CHECK(FakeDriver::content == Bytes("two pipelines"));
    // Nothing new: the file stays as it is.
    const auto before = std::filesystem::last_write_time(path);
    std::this_thread::sleep_for(20ms);
    store.Close();
    CHECK(std::filesystem::last_write_time(path) == before);
  }
}

REX_TEST_CASE("the pipeline store starts empty when its file cannot be used and replaces it",
              "[gpu][precompile]") {
  FakeDriver::Reset();
  TempFolder folder;
  const auto path = folder.path / "test.vk.pcache";
  std::filesystem::create_directories(folder.path);
  psf::Key old_driver = TestKey();
  old_driver.driver_version = 6;
  std::vector<u8> file;
  SECTION("another driver") { file = psf::Make(old_driver, Bytes("old")); }
  SECTION("damaged") {
    file = psf::Make(TestKey(), Bytes("old"));
    file.back() ^= 1;
  }
  SECTION("refused by the driver") {
    file = psf::Make(TestKey(), Bytes("old"));
    FakeDriver::refuse_data = true;
  }
  std::ofstream(path, std::ios::binary)
      .write(reinterpret_cast<const char*>(file.data()), static_cast<std::streamsize>(file.size()));

  PipelineStore store;
  REQUIRE(store.Open(FakeDriver::Device(), path, TestKey()));
  CHECK(FakeDriver::content.empty());
  FakeDriver::content = Bytes("new");
  store.Close();
  CHECK(ReadFile(path) == psf::Make(TestKey(), Bytes("new")));
}

REX_TEST_CASE("without a driver cache there is no pipeline store", "[gpu][precompile]") {
  FakeDriver::Reset();
  FakeDriver::refuse_all = true;
  TempFolder folder;
  PipelineStore store;
  CHECK_FALSE(store.Open(FakeDriver::Device(), folder.path / "test.vk.pcache", TestKey()));
  CHECK_FALSE(store.IsOpen());
  CHECK(store.Get() == VK_NULL_HANDLE);
  store.Save();
  store.Close();
  CHECK_FALSE(std::filesystem::exists(folder.path));
}

REX_TEST_CASE("the pipeline store saves data that grows while it is read", "[gpu][precompile]") {
  FakeDriver::Reset();
  TempFolder folder;
  const auto path = folder.path / "test.vk.pcache";
  PipelineStore store;
  REQUIRE(store.Open(FakeDriver::Device(), path, TestKey()));
  FakeDriver::content.assign(1000, 0x11);
  // More than the room to spare on the second try, less than on the third.
  SECTION("a little") { FakeDriver::grow = 100; }
  SECTION("more than the room of every try") { FakeDriver::grow = 10'000'000; }
  store.Save();
  const auto file = ReadFile(path);
  std::span<const u8> data;
  REQUIRE(psf::Parse(file, TestKey(), data) == psf::ParseResult::kOk);
  CHECK(data.size() >= 1000);
  CHECK(data[0] == 0x11);
  FakeDriver::grow = 0;
}

REX_TEST_CASE("a changed pipeline store is due 30 seconds after the last save",
              "[gpu][precompile]") {
  FakeDriver::Reset();
  TempFolder folder;
  PipelineStore store;
  CHECK_FALSE(store.TimeUntilSave().has_value());
  REQUIRE(store.Open(FakeDriver::Device(), folder.path / "test.vk.pcache", TestKey()));
  CHECK_FALSE(store.TimeUntilSave().has_value());
  CHECK(store.MarkDirty());
  const auto now = PipelineStore::Clock::now();
  REQUIRE(store.TimeUntilSave(now).has_value());
  CHECK(*store.TimeUntilSave(now) > 25s);
  CHECK(*store.TimeUntilSave(now) <= 30s);
  CHECK(*store.TimeUntilSave(now + 31s) == 0s);
  FakeDriver::content = Bytes("x");
  store.Save();
  CHECK_FALSE(store.TimeUntilSave().has_value());
}

REX_TEST_CASE("shaders stored before a damaged count are kept and the count takes no memory",
              "[gpu][precompile]") {
  TempFolder folder;
  std::filesystem::create_directories(folder.path);
  const auto path = folder.path / "test.xsh";
  // As the Vulkan storage load reads them: a count, then as many words.
  const u32 words[] = {2, 0x11, 0x22, 0x7FFFFFFF, 0x33};
  std::ofstream(path, std::ios::binary)
      .write(reinterpret_cast<const char*>(words), sizeof(words));
  std::fstream file(path, std::ios::binary | std::ios::in | std::ios::out);
  const rex::u64 size = std::filesystem::file_size(path);
  rex::u64 offset = 0;
  std::vector<u32> ucode;
  u32 count = 0;
  REQUIRE(rex::platform::ReadStorageFile(file, &count, sizeof(count)) == sizeof(count));
  offset += sizeof(count);
  REQUIRE(rex::gpu::ReadStoredUcode(file, size - offset, count, ucode));
  CHECK(ucode == std::vector<u32>{0x11, 0x22});
  offset += count * sizeof(u32);
  REQUIRE(rex::platform::ReadStorageFile(file, &count, sizeof(count)) == sizeof(count));
  offset += sizeof(count);
  CHECK_FALSE(rex::gpu::ReadStoredUcode(file, size - offset, count, ucode));
  CHECK(ucode.capacity() < 1024);
}

REX_TEST_CASE("the pre-compile threads build every item once and Hold waits for the running ones",
              "[gpu][precompile]") {
  std::atomic<u32> started{0};
  std::atomic<u32> finished{0};
  std::atomic<bool> gate{false};
  PrecompileWorkers<u32> workers([&](const u32&) {
    ++started;
    while (!gate) {
      std::this_thread::sleep_for(1ms);
    }
    ++finished;
  });
  CHECK(workers.Hold().empty());
  workers.Push({1, 2, 3, 4, 5}, 2, 0);
  while (started < 2) {
    std::this_thread::sleep_for(1ms);
  }
  std::thread opener([&] {
    std::this_thread::sleep_for(20ms);
    gate = true;
  });
  const std::vector<u32> held = workers.Hold();
  CHECK(finished == 2);
  CHECK(held == std::vector<u32>{3, 4, 5});
  opener.join();
  workers.Push(held, 2, 0);
  while (finished < 5) {
    std::this_thread::sleep_for(1ms);
  }
  CHECK(workers.Hold().empty());
  CHECK(started == 5);
  workers.Stop();
  // Usable again.
  workers.Push({6}, 1, 0);
  while (finished < 6) {
    std::this_thread::sleep_for(1ms);
  }
}

REX_TEST_CASE("stopping the pre-compile threads drops what is queued", "[gpu][precompile]") {
  std::atomic<u32> built{0};
  std::atomic<bool> gate{false};
  PrecompileWorkers<u32> workers([&](const u32&) {
    ++built;
    while (!gate) {
      std::this_thread::sleep_for(1ms);
    }
  });
  workers.Push({1, 2, 3}, 1, 0);
  while (built < 1) {
    std::this_thread::sleep_for(1ms);
  }
  std::thread opener([&] {
    std::this_thread::sleep_for(20ms);
    gate = true;
  });
  workers.Stop();
  opener.join();
  CHECK(built == 1);
}

REX_TEST_CASE("the pre-compile progress shows a bar until the last pipeline is done",
              "[gpu][precompile]") {
  ProgressBoard& board = ProgressBoard::Get();
  board.Clear();
  PrecompileProgress progress;
  const auto t0 = PrecompileProgress::Clock::now();
  progress.Add(3, true, t0);
  auto lines = board.Snapshot(t0);
  REQUIRE(lines.size() == 1);
  CHECK(lines[0].text.ends_with("pre-compiling shaders 0/3 - 0%"));
  CHECK_FALSE(progress.Done(1, 1, t0 + 200ms).has_value());
  progress.Add(1, true, t0 + 300ms);
  CHECK(board.Snapshot(t0 + 300ms)[0].text.ends_with("pre-compiling shaders 1/4 - 25%"));
  CHECK_FALSE(progress.Done(2, 0, t0 + 400ms).has_value());
  const auto result = progress.Done(1, 1, t0 + 500ms);
  REQUIRE(result.has_value());
  CHECK(result->total == 4);
  CHECK(result->loaded == 2);
  CHECK(result->milliseconds == 500);
  lines = board.Snapshot(t0 + 600ms);
  REQUIRE(lines.size() == 1);
  CHECK(lines[0].text.ends_with("shaders pre-compiled (4)"));
  CHECK(lines[0].fraction < 0.0f);
  CHECK(board.Snapshot(t0 + 9s).empty());

  // Late ones of a finished run do not count; the next Add starts over.
  CHECK_FALSE(progress.Done(1, 0, t0 + 10s).has_value());
  progress.Add(2, false, t0 + 10s);
  CHECK(board.Snapshot(t0 + 10s).empty());  // overlay off
  CHECK(progress.Done(2, 0, t0 + 11s)->total == 2);

  progress.Add(2, true);
  CHECK(board.HasContent());
  progress.Reset();
  CHECK_FALSE(board.HasContent());
  CHECK_FALSE(progress.Done(1, 0).has_value());
}

REX_TEST_CASE("Work side by side: each item once, all done at the return", "[gpu][pipeline_store]") {
  for (const u32 threads : {0u, 1u, 4u, 64u}) {
    for (const size_t count : {size_t{0}, size_t{1}, size_t{3}, size_t{500}}) {
      std::vector<std::atomic<u32>> done(count);
      rex::gpu::RunSideBySide(count, threads, "side by side", [&](size_t i) {
        if (i % 50 == 0) {
          std::this_thread::sleep_for(1ms);
        }
        done[i].fetch_add(1);
      });
      u32 wrong = 0;
      for (const auto& times : done) {
        wrong += times.load() != 1;
      }
      CHECK(wrong == 0);
    }
  }
}

REX_TEST_CASE("The start's progress: counts, its total, and a second start", "[gpu][pipeline_store]") {
  rex::gpu::BeginStartProgress(false);
  auto progress = rex::gpu::GetStartProgress();
  CHECK(progress.done == 0);
  CHECK(progress.total == 0);
  CHECK_FALSE(progress.stored);
  CHECK_FALSE(progress.finished);
  rex::gpu::SetStartProgressTotal(40);
  rex::gpu::RunSideBySide(40, 4, "progress", [](size_t) { rex::gpu::AddStartProgress(); });
  rex::gpu::EndStartProgress();
  progress = rex::gpu::GetStartProgress();
  CHECK(progress.done == 40);
  CHECK(progress.total == 40);
  CHECK(progress.finished);
  rex::gpu::BeginStartProgress(true);
  progress = rex::gpu::GetStartProgress();
  CHECK(progress.done == 0);
  CHECK(progress.total == 0);
  CHECK(progress.stored);
  CHECK_FALSE(progress.finished);
}

REX_TEST_CASE("A store says whether an earlier start left it something", "[gpu][pipeline_store]") {
  FakeDriver::Reset();
  const auto path = std::filesystem::temp_directory_path() / "rex_fixed_pipelines_test.pcache";
  std::error_code ec;
  std::filesystem::remove(path, ec);
  const PipelineStoreDevice device{VK_NULL_HANDLE, FakeDriver::Create, FakeDriver::Destroy,
                                   FakeDriver::GetData};
  const psf::Key key{};
  {
    PipelineStore store;
    REQUIRE(store.Open(device, path, key));
    CHECK_FALSE(store.WasLoaded());
    FakeDriver::content = {1, 2, 3, 4};
  }
  PipelineStore store;
  REQUIRE(store.Open(device, path, key));
  CHECK(store.WasLoaded());
  store.Close();
  CHECK_FALSE(store.WasLoaded());
  std::filesystem::remove(path, ec);
}
