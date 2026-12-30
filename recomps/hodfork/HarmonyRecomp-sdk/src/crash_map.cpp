// harmonyrecomp - names crash frames from a linker map. See crash_map.h.

#include "crash_map.h"

#include <cstring>

namespace harmony::crashmap {
namespace {

bool IsHex(char c) {
  return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F');
}

unsigned HexValue(char c) {
  if (c >= '0' && c <= '9') return static_cast<unsigned>(c - '0');
  if (c >= 'a' && c <= 'f') return static_cast<unsigned>(c - 'a' + 10);
  return static_cast<unsigned>(c - 'A' + 10);
}

bool IsSpace(char c) { return c == ' ' || c == '\t'; }

bool IsEnd(char c) { return c == 0 || c == '\r' || c == '\n'; }

/** Reads exactly `digits` hex digits at p; false when any is missing or more follow. */
bool ReadHexExact(const char* p, int digits, uint64_t* value) {
  uint64_t v = 0;
  for (int i = 0; i < digits; ++i) {
    if (!IsHex(p[i])) return false;
    v = (v << 4) | HexValue(p[i]);
  }
  if (IsHex(p[digits])) return false;
  *value = v;
  return true;
}

void CopyCut(char* dst, size_t dst_size, const char* src, size_t len) {
  if (dst_size == 0) return;
  if (len >= dst_size) len = dst_size - 1;
  std::memcpy(dst, src, len);
  dst[len] = 0;
}

/**
 * Reads one line into buf (cut to buf_size - 1; the rest of a longer line is skipped). False at the end of the
 * file with nothing read.
 */
bool ReadLine(std::FILE* f, char* buf, size_t buf_size) {
  if (!std::fgets(buf, static_cast<int>(buf_size), f)) return false;
  size_t n = std::strlen(buf);
  if (n > 0 && buf[n - 1] == '\n') {
    buf[--n] = 0;
    if (n > 0 && buf[n - 1] == '\r') buf[--n] = 0;
    return true;
  }
  // Cut: skip the rest of the line.
  int c = 0;
  while ((c = std::fgetc(f)) != EOF && c != '\n') {
  }
  return true;
}

}  // namespace

bool ParseTimestamp(const char* line, uint32_t* stamp) {
  static const char kKey[] = "Timestamp is";
  const char* p = line;
  while (IsSpace(*p)) ++p;
  if (std::strncmp(p, kKey, sizeof(kKey) - 1) != 0) return false;
  p += sizeof(kKey) - 1;
  while (IsSpace(*p)) ++p;
  uint32_t v = 0;
  int digits = 0;
  while (IsHex(*p) && digits < 8) {
    v = (v << 4) | HexValue(*p++);
    ++digits;
  }
  if (digits == 0 || (!IsEnd(*p) && !IsSpace(*p))) return false;
  *stamp = v;
  return true;
}

bool ParsePreferredBase(const char* line, uint64_t* base) {
  static const char kKey[] = "Preferred load address is";
  const char* p = line;
  while (IsSpace(*p)) ++p;
  if (std::strncmp(p, kKey, sizeof(kKey) - 1) != 0) return false;
  p += sizeof(kKey) - 1;
  while (IsSpace(*p)) ++p;
  uint64_t v = 0;
  int digits = 0;
  while (IsHex(*p) && digits < 16) {
    v = (v << 4) | HexValue(*p++);
    ++digits;
  }
  if (digits == 0 || (!IsEnd(*p) && !IsSpace(*p))) return false;
  *base = v;
  return true;
}

bool ParseSymbolLine(const char* line, const char** name, size_t* name_len, uint64_t* rva_base,
                     const char** object, size_t* object_len) {
  const char* p = line;
  while (IsSpace(*p)) ++p;
  // "SSSS:OOOOOOOO"
  uint64_t section = 0, offset = 0;
  if (!ReadHexExact(p, 4, &section) || p[4] != ':') return false;
  if (!ReadHexExact(p + 5, 8, &offset)) return false;
  p += 13;
  if (!IsSpace(*p)) return false;
  while (IsSpace(*p)) ++p;
  // the name: one word
  const char* n = p;
  while (!IsEnd(*p) && !IsSpace(*p)) ++p;
  if (p == n || !IsSpace(*p)) return false;
  const size_t nl = static_cast<size_t>(p - n);
  while (IsSpace(*p)) ++p;
  // the Rva+Base column: 16 hex digits
  uint64_t value = 0;
  if (!ReadHexExact(p, 16, &value)) return false;
  p += 16;
  if (!IsEnd(*p) && !IsSpace(*p)) return false;
  // optional flags ("f", "i") then the object: the last word
  const char* obj = p;
  size_t ol = 0;
  while (!IsEnd(*p)) {
    while (IsSpace(*p)) ++p;
    if (IsEnd(*p)) break;
    const char* w = p;
    while (!IsEnd(*p) && !IsSpace(*p)) ++p;
    obj = w;
    ol = static_cast<size_t>(p - w);
  }
  *name = n;
  *name_len = nl;
  *rva_base = value;
  *object = obj;
  *object_len = ol;
  return true;
}

size_t Resolve(std::FILE* map, const uint64_t* offsets, size_t count, FrameName* out) {
  // Static: the crash handler runs on a thread whose stack may be nearly used up. The caller serializes reports.
  static char line[4096];
  for (size_t i = 0; i < count; ++i) out[i] = FrameName{};
  if (!map || count == 0) return 0;
  uint64_t preferred = kDefaultPreferredBase;
  bool symbols_started = false;
  while (ReadLine(map, line, sizeof(line))) {
    const char* name = nullptr;
    const char* object = nullptr;
    size_t name_len = 0, object_len = 0;
    uint64_t value = 0;
    if (!ParseSymbolLine(line, &name, &name_len, &value, &object, &object_len)) {
      // The base comes before the symbols; a later line of that wording is not the header.
      uint64_t base = 0;
      if (!symbols_started && ParsePreferredBase(line, &base)) preferred = base;
      continue;
    }
    symbols_started = true;
    if (value < preferred) continue;  // absolute symbols (0000:...)
    const uint64_t rva = value - preferred;
    for (size_t i = 0; i < count; ++i) {
      if (rva > offsets[i]) continue;
      FrameName& f = out[i];
      if (f.found && f.symbol_rva >= rva) continue;
      f.found = true;
      f.symbol_rva = rva;
      CopyCut(f.name, sizeof(f.name), name, name_len);
      CopyCut(f.object, sizeof(f.object), object, object_len);
    }
  }
  size_t named = 0;
  for (size_t i = 0; i < count; ++i) named += out[i].found ? 1 : 0;
  return named;
}

bool GuestFunctionOf(const char* name, uint32_t* guest_address) {
  if (!name) return false;
  static const char kImp[] = "__imp__";
  if (std::strncmp(name, kImp, sizeof(kImp) - 1) == 0) name += sizeof(kImp) - 1;
  if (std::strncmp(name, "sub_", 4) != 0) return false;
  uint64_t v = 0;
  if (!ReadHexExact(name + 4, 8, &v) || name[12] != 0) return false;
  *guest_address = static_cast<uint32_t>(v);
  return true;
}

bool IsRecompiledObject(const char* object) {
  if (!object) return false;
  const char* r = std::strstr(object, "_recomp.");
  if (!r) return false;
  const size_t len = std::strlen(object);
  static const char kTail[] = ".cpp.obj";
  return len >= sizeof(kTail) - 1 && std::strcmp(object + len - (sizeof(kTail) - 1), kTail) == 0;
}

}  // namespace harmony::crashmap
