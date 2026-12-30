/**
 * @file        tests/unit/kernel/relocatable_module_test.cpp
 * @brief       Modules whose recompiled library runs at the base the registry picks
 *
 * @copyright   Copyright (c) 2026 Tom Clay <tomc@tctechstuff.com>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#include "rex_test.h"

#include <algorithm>
#include <array>
#include <chrono>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <random>
#include <set>
#include <string>
#include <vector>

#include <rex/filesystem/xex.h>
#include <rex/kernel/function_dispatcher.h>
#include <rex/kernel/heap.h>
#include <rex/kernel/module.h>
#include <rex/kernel/object/module_object.h>
#include <rex/kernel/object/object_table.h>
#include <rex/kernel/thread_state.h>
#include <rex/kernel/title_runtime.h>
#include <rex/kernel/types/xex.h>
#include <rex/platform/process.h>
#include <rex/ppc/recompiled_code.h>

#include "base/xex_builder.h"
#include "kernel/kernel_fixture.h"
#include "kernel/title_state.h"
#include "modules/relocatable.h"
#include "pe/pe_image.h"

using rex::test::Caller;
using rex::test::KernelFixture;
using namespace rex::test::relocatable;

namespace {

constexpr u32 kAddedLow = 0x80100000;
constexpr u32 kSmallPages = 0x34000000; /**< In the heap with 4 KiB pages. */
constexpr u32 kSmallPagesSize = 0x0C000000;
constexpr u32 kAddedHigh = 0x8015FFFF; /**< Room for one module of 0x20000 + 0x40000 bytes. */
constexpr u32 kReserve = rex::kernel::kMemoryAllocationReserve;
constexpr u32 kReadWrite = rex::kernel::kMemoryProtectRead | rex::kernel::kMemoryProtectWrite;

u32 ValueOf(u32 index) {
  return 0x51000000 + index;
}

std::string FileName(u32 index) {
  return "r" + std::to_string(index) + ".xex";
}

std::string GuestPath(u32 index) {
  return "game:\\" + FileName(index);
}

std::vector<u8> BuildImage(u32 value) {
  std::vector<u8> image(kImageSize, 0);
  auto* dos = reinterpret_cast<IMAGE_DOS_HEADER*>(image.data());
  dos->e_magic = IMAGE_DOS_SIGNATURE;
  dos->e_cblp = 0x90;
  dos->e_lfanew = 0x80;
  auto* nt = reinterpret_cast<IMAGE_NT_HEADERS32*>(image.data() + 0x80);
  nt->Signature = IMAGE_NT_SIGNATURE;
  nt->FileHeader.Machine = IMAGE_FILE_MACHINE_POWERPCBE;
  nt->FileHeader.NumberOfSections = 1;
  nt->FileHeader.SizeOfOptionalHeader = IMAGE_SIZEOF_NT_OPTIONAL_HEADER;
  nt->FileHeader.Characteristics = IMAGE_FILE_32BIT_MACHINE;
  nt->OptionalHeader.Magic = IMAGE_NT_OPTIONAL_HDR32_MAGIC;
  nt->OptionalHeader.Subsystem = IMAGE_SUBSYSTEM_XBOX;
  nt->OptionalHeader.SizeOfHeaders = 0x1000;
  auto* section = reinterpret_cast<IMAGE_SECTION_HEADER*>(image.data() + 0x80 + 24 +
                                                          IMAGE_SIZEOF_NT_OPTIONAL_HEADER);
  std::memcpy(section->Name, ".text", 5);
  section->VirtualAddress = 0x1000;
  section->Misc.VirtualSize = 0x200;
  section->Characteristics = rex::filesystem::kPESectionMemoryExecute;
  rex::test::PutBE32(image, kPointerOffset, kBuiltBase + kValueOffset);
  rex::test::PutBE32(image, kValueOffset, value);
  return image;
}

std::vector<u8> BuildFile(u32 value, u8 digest_first = 0) {
  rex::test::XEXSpec spec;
  spec.load_address = kBuiltBase;
  spec.entry_point = 0;
  spec.page_size_4kb = false;
  spec.image = BuildImage(value);
  if (digest_first != 0) {
    for (size_t i = 0; i < spec.section_digest.size(); ++i) {
      spec.section_digest[i] = static_cast<u8>(digest_first + i);
    }
  }
  return rex::test::BuildXEX(spec);
}

void WriteFile(const std::filesystem::path& path, std::span<const u8> bytes) {
  std::ofstream out(path, std::ios::binary);
  out.write(reinterpret_cast<const char*>(bytes.data()),
            static_cast<std::streamsize>(bytes.size()));
}

/**
 * One copy of the test library per module: the host loads each file as a library of its own. The
 * name holds a random number of the process: tests run beside each other, and a copy written over a
 * library another process has loaded makes that process crash.
 */
class LibraryCopies {
 public:
  explicit LibraryCopies(u32 count, const char* library = REX_TEST_RELOCATABLE_PATH) {
    const std::filesystem::path source = library;
    for (u32 index = 0; index < count; ++index) {
      const auto copy =
          source.parent_path() /
          (source.stem().string() + Suffix(index) + source.extension().string());
      std::filesystem::copy_file(source, copy, std::filesystem::copy_options::overwrite_existing);
      copies_.push_back(copy);
    }
  }
  ~LibraryCopies() {
    for (const auto& copy : copies_) {
      std::error_code ignored;
      std::filesystem::remove(copy, ignored);
    }
  }

  static std::string Name(u32 index, const char* library = REX_TEST_RELOCATABLE_NAME) {
    return std::string(library) + Suffix(index);
  }

 private:
  static std::string Suffix(u32 index) {
    static const u32 process = std::random_device{}();
    return "-" + std::to_string(process) + "-" + std::to_string(index);
  }

  std::vector<std::filesystem::path> copies_;
};

/** Writes the module files r0.xex to r(count - 1).xex. */
auto PopulateModules(u32 count) {
  return [count](const std::filesystem::path& root) {
    for (u32 index = 0; index < count; ++index) {
      WriteFile(root / FileName(index), BuildFile(ValueOf(index)));
    }
  };
}

void RegisterModules(rex::kernel::TitleRuntime& runtime, u32 count) {
  for (u32 index = 0; index < count; ++index) {
    runtime.GetModuleRegistry().RegisterRecompiledModule(
        FileName(index).c_str(), GuestPath(index).c_str(), LibraryCopies::Name(index).c_str());
  }
}

u32 BaseOf(rex::kernel::TitleRuntime& runtime, rex::kernel::X_HANDLE handle) {
  auto module = runtime.GetObjectTable().Get<rex::kernel::ModuleObject>(handle);
  REQUIRE(module);
  return module->GetXEX()->GetBaseAddress();
}

u32 Call(rex::kernel::TitleRuntime& runtime, rex::kernel::X_HANDLE handle) {
  u64 args[1] = {0};
  return static_cast<u32>(StateOf(runtime).GetFunctionDispatcher()->Execute(
      rex::kernel::ThreadState::Get(), BaseOf(runtime, handle) + kFunctionOffset, args, 0));
}

bool IsFree(rex::kernel::TitleRuntime& runtime, u32 address) {
  rex::kernel::HeapAllocation info{};
  REQUIRE(StateOf(runtime).GetAddressSpace()->LookupHeap(address)->QueryRegionInfo(address, &info));
  return info.state == 0;
}

}  // namespace

REX_TEST_CASE("relocatable modules: 320 at once over several rounds, beside a fixed module",
              "[kernel][module][relocatable]") {
  constexpr u32 kCount = 320;
  constexpr u32 kFixedBase = 0x8E000000;
  LibraryCopies copies(kCount);
  KernelFixture fixture([](const std::filesystem::path& root) {
    PopulateModules(kCount)(root);
    // The section digest the recompiled test DLL "a" was built with (REX_TEST_DIGEST_FIRST).
    WriteFile(root / "a.xex", BuildFile(0, 0x21));
  });
  fixture.RunOnGuestThread(
      [](Caller& c) {
        auto& runtime = c.GetRuntime();
        auto& modules = runtime.GetModuleRegistry();
        RegisterModules(runtime, kCount);
        modules.AddModuleRange(kSmallPages, kSmallPages + kSmallPagesSize - 1);
        modules.RegisterRecompiledModule("a", "game:\\a.xex", REX_TEST_RECOMPILED_A_NAME);
        auto fixed = modules.LoadUserModule("game:\\a.xex");
        REQUIRE(fixed);
        CHECK(BaseOf(runtime, *fixed) == kFixedBase);

        for (u32 round = 0; round < 4; ++round) {
          std::vector<rex::kernel::X_HANDLE> loaded(kCount);
          std::set<u32> bases;
          for (u32 step = 0; step < kCount; ++step) {
            // Another order in each round, so a module gets another base than before.
            const u32 index = (step * 7 + round * 101) % kCount;
            auto module = modules.LoadUserModule(GuestPath(index));
            REQUIRE(module);
            loaded[index] = *module;
            bases.insert(BaseOf(runtime, *module));
          }
          REQUIRE(bases.size() == kCount);
          for (u32 index = 0; index < kCount; ++index) {
            REQUIRE(Call(runtime, loaded[index]) == ValueOf(index));
          }
          // A stage change that keeps every third module.
          for (u32 index = 0; index < kCount; ++index) {
            if (index % 3) {
              modules.UnloadUserModule(loaded[index]);
            }
          }
          for (u32 index = 0; index < kCount; ++index) {
            if (index % 3) {
              auto module = modules.LoadUserModule(GuestPath(index));
              REQUIRE(module);
              loaded[index] = *module;
            }
          }
          for (u32 index = 0; index < kCount; ++index) {
            REQUIRE(Call(runtime, loaded[index]) == ValueOf(index));
          }
          u64 args[1] = {0};
          CHECK(static_cast<u32>(StateOf(runtime).GetFunctionDispatcher()->Execute(
                    rex::kernel::ThreadState::Get(), kFixedBase + 0x100, args, 0)) == 0xA1);
          for (u32 index = 0; index < kCount; ++index) {
            modules.UnloadUserModule(loaded[index]);
          }
          // Nothing stays behind: the whole range is free again.
          CHECK(*bases.rbegin() < kSmallPages + kSmallPagesSize);
          rex::kernel::HeapAllocation info{};
          REQUIRE(StateOf(runtime)
                      .GetAddressSpace()
                      ->LookupHeap(kSmallPages)
                      ->QueryRegionInfo(kSmallPages, &info));
          CHECK(info.state == 0);
          CHECK(info.region_size == kSmallPagesSize);
        }
        modules.UnloadUserModule(*fixed);
      },
      std::chrono::seconds(180));
}

REX_TEST_CASE("relocatable modules: no module is placed over memory in use in another view",
              "[kernel][module][relocatable]") {
  constexpr u32 kCount = 48;
  constexpr u32 kTitleSize = 0x01000000; /**< Stands for the title's images. */
  constexpr u32 kMirrorBlock = 0x91200000; /**< Allocated in the other heap: bytes of 0x81200000. */
  constexpr u32 kMirrorSize = 0x41000;
  constexpr u32 kRangeHigh = 0x82FFFFFF;
  LibraryCopies copies(kCount);
  KernelFixture fixture(PopulateModules(kCount));
  fixture.RunOnGuestThread([](Caller& c) {
    auto& runtime = c.GetRuntime();
    auto& modules = runtime.GetModuleRegistry();
    auto* memory = StateOf(runtime).GetAddressSpace();
    RegisterModules(runtime, kCount);
    struct Used {
      u32 address;
      u32 size;
    };
    constexpr std::array<Used, 2> kUsed{{{kAddedLow, kTitleSize}, {kMirrorBlock, kMirrorSize}}};
    for (const Used& used : kUsed) {
      REQUIRE(memory->LookupHeap(used.address)
                  ->AllocFixed(used.address, used.size, 0x10000,
                               kReserve | rex::kernel::kMemoryAllocationCommit, kReadWrite));
      std::memset(memory->TranslateVirtual<u8*>(used.address), 0xA5, used.size);
    }
    for (const bool with_range : {false, true}) {
      CAPTURE(with_range);
      if (with_range) {
        for (const u32 refused : {0x92000000u, 0xA4000000u, 0xC4000000u, 0xE4000000u}) {
          modules.AddModuleRange(refused, refused + 0x00FFFFFF);
        }
        modules.AddModuleRange(kAddedLow, kRangeHigh);
      }
      std::vector<rex::kernel::X_HANDLE> loaded;
      for (u32 index = 0; index < kCount; ++index) {
        auto module = modules.LoadUserModule(GuestPath(index));
        REQUIRE(module);
        loaded.push_back(*module);
        const u32 base = BaseOf(runtime, *module);
        if (with_range) {
          CHECK(base >= kAddedLow + kTitleSize);
          CHECK(base <= kRangeHigh);
        } else {
          CHECK(base < 0x70000000);
        }
      }
      for (const Used& used : kUsed) {
        const auto* bytes = memory->TranslateVirtual<const u8*>(used.address);
        CHECK(std::all_of(bytes, bytes + used.size, [](u8 byte) { return byte == 0xA5; }));
      }
      for (u32 index = 0; index < kCount; ++index) {
        CHECK(Call(runtime, loaded[index]) == ValueOf(index));
      }
      for (const auto handle : loaded) {
        modules.UnloadUserModule(handle);
      }
    }
    for (const Used& used : kUsed) {
      memory->LookupHeap(used.address)->Release(used.address);
    }
  });
}

REX_TEST_CASE("relocatable modules: the image is protected by its own page size",
              "[kernel][module][relocatable]") {
  LibraryCopies copies(1);
  KernelFixture fixture(PopulateModules(1));
  fixture.RunOnGuestThread([](Caller& c) {
    auto& runtime = c.GetRuntime();
    RegisterModules(runtime, 1);
    runtime.GetModuleRegistry().AddModuleRange(kSmallPages, kSmallPages + 0x5FFFF);
    auto module = runtime.GetModuleRegistry().LoadUserModule(GuestPath(0));
    REQUIRE(module);
    const u32 base = BaseOf(runtime, *module);
    CHECK(base == kSmallPages);
    auto* heap = StateOf(runtime).GetAddressSpace()->LookupHeap(base);
    for (const u32 offset : {0u, 0x1000u, kImageSize - 0x1000u}) {
      u32 protect = 0;
      REQUIRE(heap->QueryProtect(base + offset, &protect));
      CHECK((protect & kReadWrite) == rex::kernel::kMemoryProtectRead);
    }
    runtime.GetModuleRegistry().UnloadUserModule(*module);
  });
}

REX_TEST_CASE("modules: bytes of the file past its page list are loaded too", "[kernel][module]") {
  constexpr u32 kTail = 0x54414C21;
  KernelFixture fixture([](const std::filesystem::path& root) {
    rex::test::XEXSpec spec;
    spec.load_address = kBuiltBase;
    spec.entry_point = 0;
    spec.page_size_4kb = false;
    spec.image = BuildImage(0);
    spec.image.resize(2 * kImageSize);
    rex::test::PutBE32(spec.image, kImageSize + 0x40, kTail);
    std::vector<u8> file = rex::test::BuildXEX(spec);
    // The page list covers the first page only, as in a module a tool appended data to.
    const u32 security = rex::memory::load_and_swap<u32>(file.data() + 0x10);
    rex::test::PutBE32(file, security + 0x184, (1 << 4) | rex::kernel::kXEXSectionCode);
    WriteFile(root / "tail.xex", file);
  });
  fixture.RunOnGuestThread([](Caller& c) {
    auto& runtime = c.GetRuntime();
    auto module = runtime.GetModuleRegistry().LoadUserModule("game:\\tail.xex");
    REQUIRE(module);
    REQUIRE(BaseOf(runtime, *module) == kBuiltBase);
    CHECK(rex::memory::load_and_swap<u32>(StateOf(runtime).GetAddressSpace()->TranslateVirtual(
              kBuiltBase + kImageSize + 0x40)) == kTail);
    runtime.GetModuleRegistry().UnloadUserModule(*module);
  });
}

REX_TEST_CASE("relocatable modules: a file the library was not built for is refused",
              "[kernel][module][relocatable]") {
  LibraryCopies copies(2);
  KernelFixture fixture([](const std::filesystem::path& root) {
    auto longer = BuildFile(ValueOf(0));
    longer.resize(longer.size() + 4);
    WriteFile(root / FileName(0), longer);
    WriteFile(root / FileName(1), BuildFile(ValueOf(1)));
  });
  fixture.RunOnGuestThread([](Caller& c) {
    auto& runtime = c.GetRuntime();
    auto& modules = runtime.GetModuleRegistry();
    RegisterModules(runtime, 2);
    modules.AddModuleRange(kAddedLow, kAddedHigh);
    CHECK_FALSE(modules.LoadUserModule(GuestPath(0)));
    CHECK(IsFree(runtime, kAddedLow));

    // The key is free again: the same module is refused for its file once more, not as loaded.
    CHECK_FALSE(modules.LoadUserModule(GuestPath(0)));
    auto other = modules.LoadUserModule(GuestPath(1));
    REQUIRE(other);
    CHECK(BaseOf(runtime, *other) == kAddedLow);
    CHECK(Call(runtime, *other) == ValueOf(1));
    modules.UnloadUserModule(*other);
  });
}

REX_TEST_CASE("relocatable modules: one library serves one loaded module at a time",
              "[kernel][module][relocatable]") {
  LibraryCopies copies(1);
  KernelFixture fixture(PopulateModules(2));
  fixture.RunOnGuestThread([](Caller& c) {
    auto& runtime = c.GetRuntime();
    auto& modules = runtime.GetModuleRegistry();
    for (u32 index = 0; index < 2; ++index) {
      modules.RegisterRecompiledModule("r", GuestPath(index).c_str(),
                                       LibraryCopies::Name(0).c_str());
    }
    auto first = modules.LoadUserModule(GuestPath(0));
    REQUIRE(first);
    CHECK_FALSE(modules.LoadUserModule(GuestPath(1)));
    CHECK(Call(runtime, *first) == ValueOf(0));
    modules.UnloadUserModule(*first);

    auto second = modules.LoadUserModule(GuestPath(1));
    REQUIRE(second);
    CHECK(Call(runtime, *second) == ValueOf(1));
    modules.UnloadUserModule(*second);
  });
}

REX_TEST_CASE("relocatable modules: the shared range follows a full added range",
              "[kernel][module][relocatable]") {
  LibraryCopies copies(4);
  KernelFixture fixture(PopulateModules(4));
  fixture.RunOnGuestThread([](Caller& c) {
    auto& runtime = c.GetRuntime();
    auto& modules = runtime.GetModuleRegistry();
    auto* memory = StateOf(runtime).GetAddressSpace();
    RegisterModules(runtime, 4);
    modules.AddModuleRange(kAddedLow + 0x10, kAddedLow + 0xFFFF);  // (no whole block: not used)
    modules.AddModuleRange(kAddedLow, kAddedHigh);
    std::array<rex::kernel::X_HANDLE, 2> loaded{};
    for (u32 index = 0; index < 2; ++index) {
      auto module = modules.LoadUserModule(GuestPath(index));
      REQUIRE(module);
      loaded[index] = *module;
      CHECK(Call(runtime, *module) == ValueOf(index));
    }
    CHECK(BaseOf(runtime, loaded[0]) == kAddedLow);
    const u32 shared = BaseOf(runtime, loaded[1]);
    CHECK(shared >= 0x6F000000);
    CHECK(shared + kImageSize <= 0x70000000);

    // With the shared range full too, the load fails and the loaded modules stay.
    std::vector<u32> fill;
    auto* heap = memory->LookupHeap(shared);
    for (u32 size = 0x10000000; size >= 0x10000; size /= 2) {
      u32 address = 0;
      while (heap->AllocRange(0x40000000, 0x6FFF0000, size, 0x10000, kReserve, kReadWrite, false,
                              &address)) {
        fill.push_back(address);
      }
    }
    auto refused = modules.LoadUserModule(GuestPath(2));
    CHECK_FALSE(refused);
    CHECK(Call(runtime, loaded[0]) == ValueOf(0));
    CHECK(Call(runtime, loaded[1]) == ValueOf(1));

    const u32 out = c.Alloc(4);
    CHECK(c.Kernel("XexLoadImage", {c.AllocString(GuestPath(3)), 8, 0, out}) != 0);
    CHECK(c.Load32(out) == 0);
    for (const u32 address : fill) {
      heap->Release(address);
    }
    CHECK(c.Kernel("XexLoadImage", {c.AllocString(GuestPath(3)), 8, 0, out}) == 0);
    CHECK(c.Kernel("XexUnloadImage", {c.Load32(out)}) == 0);
    for (const auto handle : loaded) {
      modules.UnloadUserModule(handle);
    }
  });
}

REX_TEST_CASE("XexUnloadImage of the null module a failed load gave returns an error",
              "[kernel][module]") {
  KernelFixture fixture;
  fixture.RunOnGuestThread([](Caller& c) { CHECK(c.Kernel("XexUnloadImage", {0}) != 0); });
}

REX_TEST_CASE("recompiled code: any number of ranges can be registered", "[ppc][recompiled]") {
  constexpr size_t kRanges = 1000;
  constexpr size_t kSize = 16;
  const std::vector<u8> code(kRanges * kSize * 2);
  const auto range = [&](size_t index) {
    return std::span(code).subspan(index * kSize * 2, kSize);
  };
  const auto address = [&](size_t index) { return reinterpret_cast<u64>(range(index).data()); };
  for (size_t index = 0; index < kRanges; ++index) {
    rex::ppc::AddRecompiledCode(range(index));
  }
  rex::ppc::AddRecompiledCode(range(700));
  for (size_t index = 0; index < kRanges; ++index) {
    REQUIRE(rex::ppc::IsRecompiledCode(address(index)));
    REQUIRE(rex::ppc::IsRecompiledCode(address(index) + kSize - 1));
    REQUIRE_FALSE(rex::ppc::IsRecompiledCode(address(index) + kSize));
  }
  for (size_t index = 0; index < kRanges; ++index) {
    rex::ppc::RemoveRecompiledCode(range(index));
    REQUIRE(rex::ppc::IsRecompiledCode(address(index)) == (index == 700));
  }
  rex::ppc::RemoveRecompiledCode(range(700));
  CHECK_FALSE(rex::ppc::IsRecompiledCode(address(700)));
}

REX_TEST_CASE("movable modules: each at its own base while that is free, moved when it is taken",
              "[kernel][module][relocatable]") {
  constexpr u32 kCount = 4;
  LibraryCopies copies(kCount, REX_TEST_MOVABLE_PATH);
  KernelFixture fixture(PopulateModules(kCount));
  fixture.RunOnGuestThread([](Caller& c) {
    auto& runtime = c.GetRuntime();
    auto& modules = runtime.GetModuleRegistry();
    for (u32 index = 0; index < kCount; ++index) {
      modules.RegisterRecompiledModule(
          FileName(index).c_str(), GuestPath(index).c_str(),
          LibraryCopies::Name(index, REX_TEST_MOVABLE_NAME).c_str());
    }
    modules.AddModuleRange(kSmallPages, kSmallPages + kSmallPagesSize - 1);
    const auto load = [&](u32 index) {
      auto module = modules.LoadUserModule(GuestPath(index));
      REQUIRE(module);
      return *module;
    };
    for (u32 round = 0; round < 2 * kCount; ++round) {
      CAPTURE(round);
      const u32 first = round % kCount;
      std::array<rex::kernel::X_HANDLE, kCount> loaded{};
      for (u32 step = 0; step < kCount; ++step) {
        const u32 index = (first + step) % kCount;
        loaded[index] = load(index);
        CHECK((BaseOf(runtime, loaded[index]) == kBuiltBase) == (step == 0));
      }
      for (u32 index = 0; index < kCount; ++index) {
        CHECK(Call(runtime, loaded[index]) == ValueOf(index));
      }
      // The next one to load gets the free base, although it was elsewhere before.
      const u32 next = (first + 1) % kCount;
      modules.UnloadUserModule(loaded[first]);
      CHECK(IsFree(runtime, kBuiltBase));
      modules.UnloadUserModule(loaded[next]);
      loaded[next] = load(next);
      CHECK(BaseOf(runtime, loaded[next]) == kBuiltBase);
      CHECK(Call(runtime, loaded[next]) == ValueOf(next));
      loaded[first] = load(first);
      CHECK(BaseOf(runtime, loaded[first]) != kBuiltBase);
      for (u32 index = 0; index < kCount; ++index) {
        CHECK(Call(runtime, loaded[index]) == ValueOf(index));
        modules.UnloadUserModule(loaded[index]);
      }
      CHECK(IsFree(runtime, kBuiltBase));
      CHECK(IsFree(runtime, kBuiltBase + kImageSize));
      CHECK(IsFree(runtime, kSmallPages));
    }
  });
}

REX_TEST_CASE("movable modules: another file is refused and leaves no memory behind",
              "[kernel][module][relocatable]") {
  LibraryCopies copies(2, REX_TEST_MOVABLE_PATH);
  KernelFixture fixture([](const std::filesystem::path& root) {
    WriteFile(root / FileName(0), BuildFile(ValueOf(0)));
    auto longer = BuildFile(ValueOf(1));
    longer.resize(longer.size() + 0x1000);
    WriteFile(root / FileName(1), longer);
  });
  fixture.RunOnGuestThread([](Caller& c) {
    auto& runtime = c.GetRuntime();
    auto& modules = runtime.GetModuleRegistry();
    for (u32 index = 0; index < 2; ++index) {
      modules.RegisterRecompiledModule(
          FileName(index).c_str(), GuestPath(index).c_str(),
          LibraryCopies::Name(index, REX_TEST_MOVABLE_NAME).c_str());
    }
    modules.AddModuleRange(kSmallPages, kSmallPages + kSmallPagesSize - 1);
    auto first = modules.LoadUserModule(GuestPath(0));
    REQUIRE(first);
    CHECK_FALSE(modules.LoadUserModule(GuestPath(1)));
    CHECK(IsFree(runtime, kSmallPages));
    CHECK(Call(runtime, *first) == ValueOf(0));
    modules.UnloadUserModule(*first);
    CHECK(IsFree(runtime, kBuiltBase));
  });
}

/**
 * Real modules: REX_TEST_MOVABLE_MODULES holds "<module file>|<library name>" for each, separated by
 * semicolons, all built for one image base. Every pair is loaded together.
 */
REX_TEST_CASE("movable modules: real ones, two at a time, word for word",
              "[.][kernel][module][movable_real]") {
  const auto listed = rex::platform::GetEnvironmentValue("REX_TEST_MOVABLE_MODULES");
  if (!listed) {
    SKIP("REX_TEST_MOVABLE_MODULES isn't set");
  }
  std::vector<std::pair<std::filesystem::path, std::string>> real;
  std::string_view rest = *listed;
  while (!rest.empty()) {
    const auto entry = rest.substr(0, rest.find(';'));
    const auto bar = entry.find('|');
    REQUIRE(bar != std::string_view::npos);
    real.emplace_back(std::filesystem::path(entry.substr(0, bar)), entry.substr(bar + 1));
    rest.remove_prefix(std::min(rest.size(), entry.size() + 1));
  }
  KernelFixture fixture([&](const std::filesystem::path& root) {
    for (u32 index = 0; index < real.size(); ++index) {
      std::filesystem::copy_file(real[index].first, root / FileName(index));
    }
  });
  fixture.RunOnGuestThread(
      [&](Caller& c) {
        auto& runtime = c.GetRuntime();
        auto& modules = runtime.GetModuleRegistry();
        auto* memory = StateOf(runtime).GetAddressSpace();
        modules.AddModuleRange(kSmallPages, kSmallPages + kSmallPagesSize - 1);
        // Without their start code, which needs more of a title than this fixture has.
        const auto load = [&](u32 index) {
          auto module = modules.LoadUserModule(GuestPath(index), /*call_entry=*/false);
          REQUIRE(module);
          return *module;
        };
        const auto words = [&](rex::kernel::X_HANDLE handle) {
          auto module = runtime.GetObjectTable().Get<rex::kernel::ModuleObject>(handle);
          std::vector<u32> out(module->GetXEX()->GetImageSize() / 4);
          const u8* image = memory->TranslateVirtual<const u8*>(BaseOf(runtime, handle));
          for (size_t i = 0; i < out.size(); ++i) {
            out[i] = rex::memory::load_and_swap<u32>(image + 4 * i);
          }
          return out;
        };
        for (u32 index = 0; index < real.size(); ++index) {
          modules.RegisterRecompiledModule(FileName(index).c_str(), GuestPath(index).c_str(),
                                           real[index].second.c_str());
        }
        for (u32 first = 0; first < real.size(); ++first) {
          for (u32 second = 0; second < real.size(); ++second) {
            if (first == second) {
              continue;
            }
            CAPTURE(first, second);
            const auto alone = load(second);
            const u32 home = BaseOf(runtime, alone);
            const std::vector<u32> at_home = words(alone);
            modules.UnloadUserModule(alone, false);

            const auto one = load(first);
            const std::vector<u32> before = words(one);
            const auto two = load(second);
            const u32 base = BaseOf(runtime, two);
            CHECK(BaseOf(runtime, one) == home);
            REQUIRE(base != home);
            const std::vector<u32> moved = words(two);
            REQUIRE(moved.size() == at_home.size());
            u32 changed = 0;
            u32 wrong = 0;
            for (size_t i = 0; i < moved.size(); ++i) {
              // A whole address, or the immediate of a lis or addis.
              if (moved[i] != at_home[i]) {
                const u32 by = moved[i] - at_home[i];
                ++changed;
                wrong += by != base - home && by != (base - home) >> 16 &&
                         (by & 0xFFFF) != (base - home) >> 16;
              }
            }
            CHECK(wrong == 0);
            CHECK(changed > 1000);
            CHECK((words(one) == before));
            modules.UnloadUserModule(two, false);
            modules.UnloadUserModule(one, false);
            CHECK(IsFree(runtime, home));
            CHECK(IsFree(runtime, kSmallPages));
          }
        }
      },
      std::chrono::seconds(300));
}
