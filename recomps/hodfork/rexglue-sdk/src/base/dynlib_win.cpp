#include <rex/platform.h>
#include <rex/platform/dynlib.h>

static_assert(REX_PLATFORM_WIN32, "This file is Windows-only");

#include <cstring>
#include <span>
#include <string>
#include <string_view>
#include <system_error>

#include "platform_win.h"

namespace rex::platform {

namespace {

/**
 * Returns the path in the form the Windows loader takes at any length.
 *
 * For a library with an embedded manifest, which every linked library has, the loader also forms
 * the path with ".Manifest" behind it and refuses the library when that has 260 characters or
 * more. Marking the process as long path aware does not lift this limit, the \\?\ prefix does. A
 * library is one module under both forms, for LoadLibraryW and for GetModuleHandleExW.
 */
std::filesystem::path LoaderPath(const std::filesystem::path& path) {
  constexpr size_t kLongestPlainPath = 239;
  // A file name alone or a relative path is searched for, which the prefix would turn off.
  if (!path.is_absolute()) {
    return path;
  }
  // The prefix also turns off the parsing of "/", "." and "..", so that is done here.
  std::error_code ec;
  const std::filesystem::path full = std::filesystem::absolute(path, ec);
  const std::wstring& text = full.native();
  if (ec || text.starts_with(LR"(\\?\)") || text.starts_with(LR"(\\.\)")) {
    return path;
  }
  if (text.size() <= kLongestPlainPath) {
    return path.native().size() <= kLongestPlainPath ? path : full;
  }
  if (text.starts_with(LR"(\\)")) {
    return LR"(\\?\UNC\)" + text.substr(2);
  }
  return LR"(\\?\)" + text;
}

}  // namespace

DynamicLibrary::~DynamicLibrary() {
  Close();
}

DynamicLibrary::DynamicLibrary(DynamicLibrary&& other) noexcept
    : handle_(other.handle_), last_error_(std::move(other.last_error_)) {
  other.handle_ = nullptr;
}

DynamicLibrary& DynamicLibrary::operator=(DynamicLibrary&& other) noexcept {
  if (this != &other) {
    Close();
    handle_ = other.handle_;
    last_error_ = std::move(other.last_error_);
    other.handle_ = nullptr;
  }
  return *this;
}

bool DynamicLibrary::Load(const std::filesystem::path& path, SymbolResolution /*mode*/) {
  // Windows resolves all imports at load time, so mode has no effect.
  Close();
  const std::filesystem::path loader_path = LoaderPath(path);
  handle_ = static_cast<void*>(LoadLibraryW(loader_path.c_str()));
  if (!handle_) {
    DWORD code = ::GetLastError();
    char* text = nullptr;
    DWORD length = FormatMessageA(
        FORMAT_MESSAGE_ALLOCATE_BUFFER | FORMAT_MESSAGE_FROM_SYSTEM | FORMAT_MESSAGE_IGNORE_INSERTS,
        nullptr, code, 0, reinterpret_cast<char*>(&text), 0, nullptr);
    if (length && text) {
      last_error_.assign(text, length);
      while (!last_error_.empty() && (last_error_.back() == '\n' || last_error_.back() == '\r')) {
        last_error_.pop_back();
      }
      LocalFree(text);
    } else {
      last_error_ = "error " + std::to_string(code);
    }
    return false;
  }
  last_error_.clear();
  return true;
}

bool DynamicLibrary::Attach(const std::filesystem::path& path) {
  Close();
  HMODULE module = nullptr;
  const std::filesystem::path loader_path = LoaderPath(path);
  if (!GetModuleHandleExW(0, loader_path.c_str(), &module)) {
    last_error_ = "error " + std::to_string(::GetLastError());
    return false;
  }
  handle_ = static_cast<void*>(module);
  last_error_.clear();
  return true;
}

void DynamicLibrary::Close() {
  if (handle_) {
    FreeLibrary(static_cast<HMODULE>(handle_));
    handle_ = nullptr;
  }
}

void* DynamicLibrary::GetRawSymbol(const char* name) const {
  if (!handle_)
    return nullptr;
  return reinterpret_cast<void*>(GetProcAddress(static_cast<HMODULE>(handle_), name));
}

std::span<const u8> FindImageSection(const void* image, std::string_view name) {
  const auto* base = static_cast<const u8*>(image);
  const auto* dos = static_cast<const IMAGE_DOS_HEADER*>(image);
  const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS*>(base + dos->e_lfanew);
  const std::span sections(IMAGE_FIRST_SECTION(nt), nt->FileHeader.NumberOfSections);
  for (const IMAGE_SECTION_HEADER& section : sections) {
    const auto* text = reinterpret_cast<const char*>(section.Name);
    if (std::string_view(text, strnlen(text, IMAGE_SIZEOF_SHORT_NAME)) == name) {
      return {base + section.VirtualAddress, section.Misc.VirtualSize};
    }
  }
  return {};
}

}  // namespace rex::platform
