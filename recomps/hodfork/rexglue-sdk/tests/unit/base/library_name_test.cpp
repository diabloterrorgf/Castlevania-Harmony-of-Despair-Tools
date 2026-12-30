/**
 * @file        tests/unit/base/library_name_test.cpp
 *
 * @copyright   Copyright (c) 2026 Tom Clay <tomc@tctechstuff.com>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#include "rex_test.h"

#include <filesystem>
#include <format>
#include <string>
#include <system_error>

#include <rex/platform.h>
#include <rex/platform/dynlib.h>
#include <rex/platform/file.h>
#include <rex/string/text.h>

#include "base/library_name.h"
#include "temp_folder.h"

#if REX_PLATFORM_WIN32
#include "base/platform_win.h"
#endif

namespace {

#if REX_PLATFORM_WIN32
constexpr std::string_view kPrefix = "";
constexpr std::string_view kSuffix = ".dll";
#elif REX_PLATFORM_MAC
constexpr std::string_view kPrefix = "lib";
constexpr std::string_view kSuffix = ".dylib";
#else
constexpr std::string_view kPrefix = "lib";
constexpr std::string_view kSuffix = ".so";
#endif

/** The expected file name, with `folders` in front of the prefix. */
std::string Expected(std::string_view folders, std::string_view name) {
  return std::string(folders) + std::string(kPrefix) + std::string(name) + std::string(kSuffix);
}

}  // namespace

REX_TEST_CASE("A library's prefix goes in front of its file name, not of its folders",
              "[base][module]") {
  using rex::detail::LibraryFileName;
  CHECK(LibraryFileName("example").generic_string() == Expected("", "example"));
  CHECK(LibraryFileName("modules/example").generic_string() == Expected("modules/", "example"));
  CHECK(LibraryFileName("/data/my mods/example_1.2").generic_string() ==
        Expected("/data/my mods/", "example_1.2"));
  CHECK(LibraryFileName("/example").generic_string() == Expected("/", "example"));
}

REX_TEST_CASE("A library loads by its full path", "[base][module]") {
  const std::filesystem::path file =
      rex::platform::GetExecutableFolder() / rex::detail::ModuleFileName("rexmod-test-unwind");
  // The name as a caller gives it: without prefix and extension.
  std::string stem = file.stem().string();
  REQUIRE(stem.starts_with(kPrefix));
  stem.erase(0, kPrefix.size());
  const std::string name = (file.parent_path() / stem).string();

  rex::platform::DynamicLibrary library;
  REQUIRE(library.LoadNamed(name, rex::platform::SymbolResolution::kImmediate));
  CHECK(library.GetRawSymbol("ReXUnwindThrow") != nullptr);
  CHECK_FALSE(library.LoadNamed(name + "-missing", rex::platform::SymbolResolution::kImmediate));
  CHECK_FALSE(library.GetLastError().empty());
}

REX_TEST_CASE("A library loads from a folder with letters of any language", "[base][module]") {
  const std::filesystem::path source =
      rex::platform::GetExecutableFolder() / rex::detail::ModuleFileName("rexmod-test-unwind");
  rex::test::TempFolder folder("rex_letters_");
  // Letters no single ANSI code page holds together.
  const std::filesystem::path deep = folder.path / u8"J\u00F6rg \uAE40 [PC] \u65E5\u672C";
  std::filesystem::create_directories(deep);
  const std::string name = rex::string::PathToUTF8(deep / u8"\u00E9");
  const std::filesystem::path file = rex::detail::LibraryFileName(name);
  CHECK(file.parent_path() == deep);
  std::filesystem::copy_file(source, file);
  {
    rex::platform::DynamicLibrary library;
    REQUIRE(library.LoadNamed(name, rex::platform::SymbolResolution::kImmediate));
    CHECK(library.GetRawSymbol("ReXUnwindThrow") != nullptr);
  }
}

#if REX_PLATFORM_WIN32
REX_TEST_CASE("A library loads from a path of any length, as one module", "[base][module]") {
  using rex::platform::DynamicLibrary;
  const std::filesystem::path source =
      rex::platform::GetExecutableFolder() / rex::detail::ModuleFileName("rexmod-test-unwind");
  const std::filesystem::path root =
      std::filesystem::temp_directory_path() / std::format("rex_long_{}", GetCurrentProcessId());
  // The test itself reaches the files with the prefix: this process is not long path aware.
  const auto prefixed = [](std::filesystem::path path) {
    return std::filesystem::path(LR"(\\?\)" + path.make_preferred().native());
  };
  struct Cleanup {
    std::filesystem::path folder;
    ~Cleanup() {
      std::error_code ec;
      std::filesystem::remove_all(folder, ec);
    }
  } cleanup{prefixed(root)};
  REQUIRE(root.native().size() < 150);
  std::filesystem::create_directory(prefixed(root));

  // Around the two limits, 251 for a library with a manifest and 260 for a file, and far past them.
  for (const size_t length : {200, 239, 240, 250, 251, 259, 260, 264, 300, 400}) {
    INFO("path length " << length);
    std::filesystem::path folder = root;
    while (length - folder.native().size() > 110) {
      folder /= std::wstring(50, L'd');
      std::filesystem::create_directory(prefixed(folder));
    }
    const std::wstring name(length - folder.native().size() - 5, L'x');
    const std::filesystem::path file = folder / (name + L".dll");
    REQUIRE(file.native().size() == length);
    std::filesystem::copy_file(source, prefixed(file));

    DynamicLibrary attached;
    CHECK_FALSE(attached.Attach(file));
    DynamicLibrary library;
    const bool loaded = library.Load(file);
    INFO(library.GetLastError());
    REQUIRE(loaded);
    void* const symbol = library.GetRawSymbol("ReXUnwindThrow");
    REQUIRE(symbol != nullptr);
    // Without an embedded manifest the loader has no limit, and this test would prove nothing.
    HMODULE module = nullptr;
    REQUIRE(GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS |
                                   GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                               static_cast<LPCWSTR>(symbol), &module));
    CHECK(FindResourceW(module, MAKEINTRESOURCEW(2), MAKEINTRESOURCEW(24)) != nullptr);

    // Every way to write the path is the same module.
    const std::filesystem::path spellings[] = {file, file.generic_wstring(), prefixed(file),
                                               folder / "." / ".." / folder.filename() /
                                                   file.filename()};
    for (const std::filesystem::path& spelling : spellings) {
      INFO(spelling.string());
      DynamicLibrary again;
      CHECK(again.Load(spelling));
      CHECK(again.GetRawSymbol("ReXUnwindThrow") == symbol);
      CHECK(attached.Attach(spelling));
      CHECK(attached.GetRawSymbol("ReXUnwindThrow") == symbol);
    }
    CHECK(attached.Attach(file.filename()));
    CHECK(attached.GetRawSymbol("ReXUnwindThrow") == symbol);

    // Nothing keeps it loaded, under any name.
    attached.Close();
    library.Close();
    CHECK_FALSE(attached.Attach(file));
    CHECK_FALSE(library.Load(folder / "missing.dll"));
    CHECK_FALSE(library.GetLastError().empty());

    // The same when the first load is by another spelling.
    REQUIRE(library.Load(prefixed(file)));
    CHECK(attached.Attach(file));
    CHECK(attached.GetRawSymbol("ReXUnwindThrow") == library.GetRawSymbol("ReXUnwindThrow"));
  }
}
#endif
