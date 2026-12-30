// openhod: which build of a library this process runs. hodmods/modules.txt names the SDK library build its modules were
// made for (modules.h); the tools read the same value from the library's file (HoD Tools: tools/hodlib/modulelib.py).
//
//   Windows          the PE header's TimeDateStamp and SizeOfImage
//   Linux, Android   the GNU build id the linker wrote into the library, as "id:" + lower-case hex
//   macOS, iOS       nothing yet: no list matches, so no module is added
#pragma once

#include <cstddef>
#include <cstdint>
#include <cstring>
#include <string>

#if defined(_WIN32)
#ifndef NOMINMAX
#define NOMINMAX
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#elif defined(__linux__)
#include <link.h>
#endif

namespace hod::platform {

struct LibraryBuild {
  uint32_t time_stamp = 0, image_size = 0;  // Windows
  std::string id;                           // "id:<hex>"; "" when the library has none or isn't loaded
};

// The build id in an ELF PT_NOTE segment's bytes, as "id:<hex>"; "" when it holds none.
inline std::string BuildIdInNotes(const uint8_t* p, size_t size, size_t align) {
  align = align == 8 ? 8 : 4;
  const auto up = [align](size_t v) { return (v + align - 1) & ~(align - 1); };
  size_t at = 0;
  while (size >= 12 && at <= size - 12) {
    uint32_t head[3];  // name size, value size, type
    std::memcpy(head, p + at, 12);
    if (head[0] > size || head[1] > size) return "";
    const size_t value = up(at + 12 + head[0]);
    if (value > size || head[1] > size - value) return "";
    if (head[2] == 3 /* NT_GNU_BUILD_ID */ && head[0] == 4 && !std::memcmp(p + at + 12, "GNU", 4) && head[1]) {
      static const char kHex[] = "0123456789abcdef";
      std::string out = "id:";
      for (size_t i = 0; i < head[1]; ++i) {
        out += kHex[p[value + i] >> 4];
        out += kHex[p[value + i] & 15];
      }
      return out;
    }
    at = up(value + head[1]);
  }
  return "";
}

// The build of the loaded library `file_name` ("rexkernel.dll", "librexkernel.so").
inline LibraryBuild LoadedLibraryBuild(const char* file_name) {
  LibraryBuild out;
#if defined(_WIN32)
  if (auto* m = reinterpret_cast<const BYTE*>(GetModuleHandleA(file_name))) {
    const auto* nt =
        reinterpret_cast<const IMAGE_NT_HEADERS*>(m + reinterpret_cast<const IMAGE_DOS_HEADER*>(m)->e_lfanew);
    out.time_stamp = nt->FileHeader.TimeDateStamp;
    out.image_size = nt->OptionalHeader.SizeOfImage;
  }
#elif defined(__linux__)
  struct Look {
    const char* name;
    std::string id;
  } look{file_name, ""};
  dl_iterate_phdr(
      [](dl_phdr_info* info, size_t, void* user) -> int {
        auto& l = *static_cast<Look*>(user);
        const char* path = info->dlpi_name ? info->dlpi_name : "";
        const char* slash = std::strrchr(path, '/');
        if (std::strcmp(slash ? slash + 1 : path, l.name)) return 0;
        for (int i = 0; i < info->dlpi_phnum && l.id.empty(); ++i) {
          const auto& h = info->dlpi_phdr[i];
          if (h.p_type != PT_NOTE) continue;
          l.id = BuildIdInNotes(reinterpret_cast<const uint8_t*>(info->dlpi_addr + h.p_vaddr), h.p_memsz, h.p_align);
        }
        return 1;
      },
      &look);
  out.id = look.id;
#else
  (void)file_name;
#endif
  return out;
}

}  // namespace hod::platform
